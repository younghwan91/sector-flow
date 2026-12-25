# sector-flow 구조

코드가 어떻게 이어져 있는지를 적은 참조 문서다. 사용법은 [가이드](docs/guide.md), 코드 줄 근거(`파일:줄`)가 붙은 그림은
[구조 그림](docs/architecture/README.md), 수식은 [docs/formulas.md](docs/formulas.md) 가 정본이다. 이 문서와 그 셋이 어긋나면 그 셋이 맞다.
화면의 숫자는 동시기 관측이다. 섹터 지표를 앞날 수익률의 근거로 소개하지 않는다(검정 결과는 `docs/validation/`).

## 1. 한눈에

sector-flow 는 코스피·코스닥 종목의 투자자별 순매매를 섹터 × 주체 × 구간으로 모아 리포트 폴더 하나(`payload.json` 과 HTML
페이지)를 짓고, 그 폴더를 터미널 화면(`sw-flow`·`sw-ledger`)과 웹 페이지로 보여 준다. 운영 배치는 수집하지 않는다 — 외부 저장소
quant-airflow 가 적재한 DB 를 읽기 전용으로 읽는다. 알파 심사·전략은 swing-it 소관이고 여기는 관측만 한다.

들어오는 길은 셋이고, 셋 다 같은 생성기(`scripts/sector_flow.py`)와 같은 페이지·화면 코드를 지난다.

| 입구 | 입력 | 산출 | DB |
|---|---|---|---|
| 일일 배치 `scripts/daily_report.sh` | TimescaleDB `kr_quant`(읽기 전용, `KR_QUANT_DB`) | `reports/<기준일>/` 전체와 `latest` 링크 | 필요 |
| BYO 수집 `sector-flow-collect` → `sector-flow-byo map` | 본인 증권사 REST 키 → 로컬 sqlite | 수급만 페이로드, `map.html`(Playwright 가 있으면 카드) | 불요(sqlite) |
| 합성 데모 `sector-flow-demo`·`sw-flow --demo` | 난수로 지은 sqlite(`src/sectorflow/demo.py`) | 데모 리포트 폴더, 공개 랜딩 `_site/` | 불요 |

화면(`sw-flow`·`sw-ledger`)은 표준 라이브러리만 쓰고 리포트 폴더의 파일만 읽는다. pandas 는 리포트 생성에, psycopg2(`--extra pg`)는
Postgres 접속에만 쓴다. BYO 수집기(`src/sectorflow/collect/`)는 일일 배치와 별개다.

## 2. 데이터 흐름

### 2.1 일일 배치 — `scripts/daily_report.sh`

```text
[quant-airflow (외부 저장소)]  daily_collection(평일 16:00 시작) · daily_finalize(다음날 06:30~07:25, 확정치로 덮음)
        │ 적재
        ▼
[TimescaleDB kr_quant]  supply_demand · daily_bars · daily_bars_adjusted · daily_bars_raw · stocks ·
        │               sector_index · shares_outstanding_history · corporate_actions        (SELECT 전용)
        │
크론 ── cron_run.sh <잡 이름> -- timeout -k 2m 40m daily_report.sh >> reports/cron.log
        │                  (0 이 아니면 꼬리 30줄을 quant-airflow alert.sh 로 보내고 종료코드를 그대로 돌려준다)
        │
        ├─ 0. 준비      _env.sh   uv 찾기(KR_QUANT_UV), .env → 없으면 옆 quant-airflow/.env 를 불러 쓴다
        │               _ledger.sh  EXIT 트랩이 reports/events.jsonl 에 결말 한 줄을 덧붙인다
        │               flock -n reports/.report.lock — 못 잡으면 75
        │               하루 넘은 <기준일>.building.N 은 지우고, 끊긴 <기준일>.replaced.N 은 제자리로 되돌린다
        ├─ 1. 기준일    ASOF = max(date) FROM supply_demand
        │               재구성(KR_QUANT_ASOF)은 그날 이하 — 그날이 아니면 휴장(3), 일봉·업종지수만 있으면 수집 공백(1)
        ├─ 2. 건너뛰기  numbers.html 이 있고 VERIFY_FAILED.txt 가 없으면 0 으로 끝낸다. 예외:
        │                 KR_QUANT_FORCE=1 · 확정 재생성 · 늦은 수집(GATE.txt 의 수집 행 수 ≠ completeness_gate.py --fill-only)
        │               확정 모드(KR_QUANT_FINAL=1)·재구성은 finalize_done.py --asof 가 Airflow 작업 기록으로 확정을 확인한다
        ├─ 3. 관문      completeness_gate.py --asof — 막히면 <기준일>/INCOMPLETE.txt 만 남기고 75(지난 날이면 1)
        ├─ 4. 짓기      <기준일>.building.<pid> 안에서
        │                 GATE.txt                         관문 출력(시장별 판정, 수집 행 수)
        │                 sector_flow.py --days 260 --json payload.json --asof <기준일> [--final] [--rebuilt]
        │                                                  확정이면 final_diff.json · final_diff.txt 도
        │                 sector_flow.py --from-json payload.json --html viewer.html
        │                 sector_numbers.py --payload payload.json --html numbers.html
        ├─ 5. 검증      verify_report.py --dir <짓는 폴더> --db-check --asof <기준일> → VERIFY.txt (CLAIMS.txt)
        │               실패 → VERIFY_FAILED.txt, numbers.html·viewer.html 머리에 경고 띠
        ├─ 6. 부속      실패해도 게시하고 VERIFY.txt 끝에 적은 뒤 75 로 끝난다. 단계마다 상한(KR_QUANT_*_TIMEOUT)
        │                 sector_map.py → map.html → verify_report.py --layers M → VERIFY_MAP.txt (걸리면 map.html 삭제)
        │                 map_card.py (Playwright Chromium) → map.png · map_wide.png
        │                 digest.py (KR_QUANT_DIGEST 가 0 이 아닐 때) → digest.md · digest.json · digest_card.html · digest.png
        │                   → verify_report.py --layers X → VERIFY_DIGEST.txt (걸리면 글·카드 삭제)
        │                 FINAL.txt (확정) · REBUILT.txt (재구성 — commit 전체 sha, finalize 상태)
        │                 trust_page.py --root <루트> --build <짓는 폴더> --asof <기준일> → trust.html · validation/
        ├─ 7. 비켜 두기 새 판이 검증에 걸렸고 지금 게시본은 통과본이면 → reports/.rejected/<기준일>.<시각>.<pid>, 종료 1
        └─ 8. 게시      시그널을 무시하는 서브셸에서
                          <기준일> → <기준일>.replaced.<pid> → 삭제 (재구성은 reports/.archive/<기준일>.<시각>)
                          <기준일>.building.<pid> → <기준일>
                          reports/.latest.<pid> 링크를 mv -T 로 latest 에 원자 교체 (재구성은 latest 를 뒤로 돌리지 않는다)
        │
        ▼
[reports/<기준일>/ + latest] ──▶ sw-flow · sw-ledger       (기본 reports/latest)
                             ──▶ serve_reports.py          (Tailscale 주소:8765, 읽기 전용, /healthz, payload.json·cron.log 는 안 내보낸다)
```

- **지난 기준일 재구성.** `scripts/rebuild_history.py` 가 날마다 `KR_QUANT_ASOF`·`KR_QUANT_REPORTS`·`KR_QUANT_CODE_REV`·
  `KR_QUANT_REBUILD_ORIGIN` 을 넣어 `daily_report.sh` 를 오래된 날부터 부른다(직전 대비 `change` 가 직전 폴더를 읽는다).
  origin/main 의 깨끗한 체크아웃에서만 돈다.
- **네이버 시장값 대조.** `KR_QUANT_KRX_TRUTH=1` 일 때만 `sector_flow.py` 가 `scripts/krx_truth.py` 를 importlib 로 읽어 페이로드
  `today.krx_truth` 에 오차 % 만 싣는다. 기본 꺼짐이고 크론 줄에 넣지 않는다.
- **20:30 신선도 점검.** `scripts/freshness_check.sh` → `scripts/freshness_check.py` 가 `latest`·KRX 달력·전 거래일 `FINAL.txt`·
  운영 사건 원장·웹 프로브·배포 지연(받아 둔 origin/main 과의 차)·알림 웹훅을 보고, 깨끗하면 `HEARTBEAT_URL` 로 하트비트를 보낸다.

### 2.2 BYO 수집 — 본인 키 → sqlite → 지도

```text
본인 증권사 키 (환경변수, 또는 --env-file / SECTORFLOW_ENV_FILE 이 가리키는 파일)
        │
sector-flow-collect [--broker kiwoom|kis|ls|toss|db|nh] [--busy-file <toml>] <서브커맨드> --db data/byo.db
        │
        ├─ universe              ka10099 (키움) / 증권사별 목록 TR      → stocks (+ sector_source)
        ├─ backfill --map-only   종목별 일별 투자자 순매매(기본 120거래일) → supply_demand          [지도 전용, TR 2개]
        ├─ backfill              위 + 일봉·수정주가 이벤트·업종지수·상장주식수(키움)
        │                          → daily_bars · daily_bars_adjusted · daily_bars_raw · corporate_actions ·
        │                            sector_index · shares_outstanding_history
        ├─ daily [--map-only]    종목마다 마지막 저장일 → 오늘 (끝날은 krx_calendar.py, 20:00 KST 전이면 오늘 제외)
        ├─ sectors --csv         자기 섹터 표(code,sector) → stocks.sector (sector_source = csv:<이름>, 호출 없음)
        ├─ reseed                저장된 스냅숏·기업행동으로 주식수 시드 다시 만들기 (호출 없음)
        ├─ dart-shares           OpenDART 분기 발행주식총수 → shares_outstanding_history · shares_provenance · dart_fetch
        ├─ equiv                 다른 증권사 sqlite 와 키움 sqlite 대조 (호출 없음)
        └─ smoke                 TR 을 한 번씩 불러 응답 모양만 찍는다
             모든 실행: collect_runs (호출 수·행 수·실패), collect_done (기준일별 끝난 종목 → --resume)
             운영 창(--busy-file)에 들어서면 요청을 보내지 않고 75 로 멈춘다
        │
        ▼  sqlite (storage.SCHEMA 그대로 + BYO 표, PRAGMA user_version)
sector-flow-byo map --db data/byo.db --out data/map [--days 260] [--asof] [--no-card]
        ├─ sector_flow.py --db <sqlite> --flows-only --json payload.json   (수익률·시총 없이 수급만)
        ├─ sector_map.py --payload payload.json --html map.html            (설치본은 원격 글꼴을 뗀 템플릿)
        └─ map_card.py --dir <out>  → map.png                               (Playwright 가 있을 때만, 실패해도 지도는 남는다)
```

지도 전용 수집은 수익률·시총이 없어 수치표·터미널 화면을 짓지 않는다. 증권사별 TR·검증 현황은 `docs/byo/brokers.md`,
순서와 호출 수는 `docs/byo/quickstart.md` 다. 키움 밖 다섯 어댑터는 미검증이다.

### 2.3 합성 데모와 공개 랜딩

```text
sector-flow-demo --out <폴더>   /   sw-flow --demo (캐시: $XDG_CACHE_HOME/sector-flow/demo)
  demo.py  난수 sqlite('가상' 섹터·가상 종목) ─▶ 배치와 같은 명령을 같은 순서로
     sector_flow.py --asof <직전 거래일> --final     직전 폴더(change 블록의 비교 대상)
     sector_flow.py (잠정 사본 DB)                   잠정 판(잠정 → 확정 비교 대상)
     sector_flow.py --final --json payload.json      확정 판
     sector_flow.py --from-json → viewer.html · sector_numbers.py → numbers.html · sector_map.py → map.html
     DEMO.txt 표식, FINAL.txt 머리에 데모 표지

main push ─▶ .github/workflows/pages.yml
     uv sync --locked --extra dev
     site/build.py --out _site
        받는 조건 셋: DEMO.txt 표식 · payload "demo": true · 섹터 이름이 전부 '가상' 으로 시작
        싣는 것: site/index.html, 데모 map.html, 원장(docs/SCREENSHOTS.md)의 그림을 바이트 그대로,
                 날짜 영구 링크 d/<날짜>/ (그날까지 자른 지도 · caption 글 초안 · 날짜 카드 og:image)
     pytest tests/test_public_surface.py tests/test_site.py   데모 표지 · 벤더 업종명 · 추적 스크립트 · 원장 대조
     GitHub Pages 배포 (배포 스텝만 실패하면 경고로 남기고 잡은 초록)
```

README·문서의 그림도 같은 데모로 찍는다 — `scripts/demo_shots.py`(화면·웹), `scripts/social_preview.py`(소셜 미리보기),
`scripts/day_cards.py`(날짜 카드), `scripts/map_video.py`(타임랩스 GIF). 원장은 `docs/SCREENSHOTS.md` 다.

## 3. 모듈 의존성·호출 그래프

### 3.1 콘솔 진입점 (`pyproject.toml` `[project.scripts]`)

| 명령 | 함수 | 하는 일 |
|---|---|---|
| `sector-flow`, `sw-flow` | `sectorflow.tui.flow_app:main` | 섹터 자금흐름 화면(`--demo`, `--dir`) |
| `sw-ledger` | `sectorflow.tui.ledger_app:main` | 자금 원장 화면 |
| `sector-flow-payload` | `sectorflow.report_cli:payload` | `scripts/sector_flow.py` 를 runpy 로 |
| `sector-flow-numbers` | `sectorflow.report_cli:numbers` | `scripts/sector_numbers.py` |
| `sector-flow-gate` | `sectorflow.report_cli:gate` | `scripts/completeness_gate.py` |
| `sector-flow-verify` | `sectorflow.report_cli:verify` | `scripts/verify_report.py` |
| `sector-flow-demo` | `sectorflow.demo:main` | 합성 데모 폴더 |
| `sector-flow-collect` | `sectorflow.collect.run:main` | BYO 수집기 |
| `sector-flow-byo` | `sectorflow.byo:main` | BYO sqlite → 수급만 페이로드 → `map.html` |
| `sector-flow-caption` | `sectorflow.caption:main` | 하루 지도 글 초안을 표준 출력에(보내는 기능 없음) |

wheel 은 `src/sectorflow` 만 싣는다. 그래서 생성기 여섯(`sector_flow.py`·`sector_numbers.py`·`completeness_gate.py`·
`verify_report.py`·`sector_map.py`·`krx_calendar.py`)을 `sectorflow/_scripts/` 로 복사하고, 템플릿은 빌드 훅(`hatch_build.py`)이
원격 글꼴을 뗀 사본으로 싣는다. `report_cli.script_path` 가 설치본의 `_scripts` 를 먼저, 없으면 레포의 `scripts/` 를 찾는다.
`scripts/krx_truth.py` 는 일부러 싣지 않는다.

### 3.2 패키지 `src/sectorflow/`

```text
sectorflow
├── basis              자료 범위·데모 표지·%ile 문턱·라벨 상수·공유 길이   (내부 의존 없음)
├── settings           환경변수 설정(ReportSettings·CollectSettings)       (내부 의존 없음)
├── schema             payload.json TypedDict(주석 전용, 실행 검사 없음)  (내부 의존 없음)
├── wording            금칙어 표 — 모든 산출물이 같이 쓴다                 (내부 의존 없음)
├── josa               조사 고르기                                        (내부 의존 없음)
├── sector_override    마스터가 비운 섹터 보정                            (내부 의존 없음)
├── storage            kr_quant·sqlite 읽기 정문, SCHEMA                  → settings · psycopg2(선택) · pandas · numpy (지연)
├── summary            '오늘 한 장' 사실 문장                             → basis
├── flowmap            지도 데이터(주체 ↔ 섹터 이분 그래프)               → summary, basis, josa
├── caption            지도 글 초안                                       → flowmap, summary, basis, josa, wording, demo(지연)
├── report_cli         생성기 진입점(runpy)                               → _scripts/ 또는 scripts/
├── demo               합성 데모                                          → basis, storage, report_cli ⇒ sector_flow.py · sector_numbers.py · sector_map.py
├── byo                BYO 지도 한 명령                                   → report_cli ⇒ sector_flow.py --flows-only · sector_map.py · map_card.py
├── offline_templates  설치본 템플릿에서 원격 글꼴 떼기                   ← hatch_build.py
├── tui
│   ├── flow_view      순수 렌더(curses 없음)                             → summary, basis
│   ├── flow_app       curses·키 입력                                     → flow_view, basis, demo.ensure(지연)
│   ├── ledger_view    순수 렌더                                          → flow_view, basis
│   └── ledger_app     curses·키 입력                                     → flow_app, flow_view, ledger_view, demo.ensure(지연)
└── collect
    ├── auth           키 로드·로그 마스킹
    ├── kiwoom         키움 REST 클라이언트(urllib, 읽기 전용 TR 목록)    → auth
    ├── busy           같은 앱키를 쓰는 다른 프로그램의 운영 창(toml)     → kiwoom
    ├── fetch          TR 응답 → storage.SCHEMA 행                        → storage, kiwoom
    ├── write          sqlite 기록 + BYO 원장 표                          → storage
    ├── shares         상장주식수 시드                                    → storage, write(지연)
    ├── dart           OpenDART 발행주식총수 이력                         → auth, kiwoom, shares·write(지연)
    ├── equiv          동등성 대조                                        → settings, storage, write, pandas, brokers(지연)
    ├── run            CLI                                                → auth, busy, dart, fetch, kiwoom, settings, shares, write, brokers,
    │                                                                       report_cli(krx_calendar.py), equiv(지연)
    └── brokers        등록부 BROKERS · CAPABILITIES · venue_of
        ├── base       Capability · Settings · Broker · 수급 행           → storage
        ├── http       공통 HTTP 세션(허용 경로·속도·호출 상한·재시도)    → auth, kiwoom
        ├── kiwoom     기준 어댑터(기존 클라이언트를 감싼다)              → collect.kiwoom, fetch, auth, base, storage
        ├── ls · db · toss                                                → http, base, auth, fetch
        └── kis · nh                                                      → http, base, auth
```

화면 렌더(`*_view.py`)는 순수함수라 curses 없이 시험하고, curses 는 `*_app.py` 에만 있다.

### 3.3 `scripts/` 호출 그래프

`scripts/` 는 패키지가 아니다. 스크립트끼리는 `sys.path` 에 `scripts/` 를 넣어 import 하거나 importlib·서브프로세스로 부른다.

```text
daily_report.sh ─┬─ _env.sh · _ledger.sh
                 ├─ (인라인 파이썬) storage.connect — 기준일
                 ├─ finalize_done.py · completeness_gate.py
                 ├─ sector_flow.py ─── storage, basis, sector_override, collect.brokers(지연), krx_truth.py(importlib, 선택)
                 ├─ sector_numbers.py ─ basis, templates/sector_numbers.html
                 ├─ verify_report.py ── storage, sector_override, summary, basis, josa, wording,
                 │                      tui.flow_view · flow_app · ledger_view · ledger_app (층마다 지연), node(W 층)
                 ├─ sector_map.py ───── basis, flowmap, templates/sector_map.html
                 ├─ map_card.py ─────── Playwright, digest.py 의 Chromium 도우미(importlib)
                 ├─ digest.py ───────── basis, summary, wording, templates/digest_card.html, Playwright
                 └─ trust_page.py ───── wording, templates/trust.html, 운영 사건 원장
cron_run.sh ─────── _ledger.sh, quant-airflow alert.sh (SECTOR_FLOW_ALERT)
freshness_check.sh ─ _env.sh ⇒ freshness_check.py ─ krx_calendar, ops_ledger, completeness_gate(지연), storage
serve.sh ────────── _ledger.sh ⇒ serve_reports.py (표준 라이브러리만)
rebuild_history.py ─ daily_report.sh (날마다 서브프로세스)
ops_ledger.py ───── krx_calendar
ledger_numbers.py ─ tui.ledger_view
verify_merge.py ─── memcap, tests/mutations.toml, tui.flow_app · flow_view, demo
mutation_sample.py ─ memcap
demo_shots.py · social_preview.py · day_cards.py ─ demo, basis, caption, Playwright (Pillow)
site/build.py ───── demo, caption, basis, sector_map.py
```

## 4. 외부 인터페이스 명세

### 4.1 외부 API·호스트

호스트는 코드에 적힌 그대로다. 키·토큰은 `collect/auth.py` 가 화면·로그에서 가린다.

| 상대 | 호스트 | 쓰는 곳 | 무엇을 | 켜는 조건 |
|---|---|---|---|---|
| 키움 REST | `api.kiwoom.com` | `src/sectorflow/collect/kiwoom.py` | 토큰 `/oauth2/token`, TR `ka10099`·`ka10059`·`ka10001`·`ka10081`·`ka20006`·`ka20003`(시세·수급만, 주문·계좌 경로 없음) | BYO 기본 증권사 |
| 한국투자 KIS | `openapi.koreainvestment.com:9443` | `src/sectorflow/collect/brokers/kis.py` | `FHPTJ04160001` 종목별 투자자매매동향(일별) | `--broker kis`, 미검증 |
| LS증권 | `openapi.ls-sec.co.kr:8080` | `src/sectorflow/collect/brokers/ls.py` | `t1702` 외인기관종목별동향 | `--broker ls` + 약관 동의 플래그, 미검증 |
| 토스증권 | `openapi.tossinvest.com` | `src/sectorflow/collect/brokers/toss.py` | 투자자별 매매동향·일봉·종목 목록 | `--broker toss`, 미검증, KRX+NXT 통합 |
| DB증권 | `openapi.dbsec.co.kr:8443` | `src/sectorflow/collect/brokers/db.py` | `DAYSTOCKTJJ` 일별종목별투자자 | `--broker db`, 미검증, 기관계만 |
| NH투자증권 PLUG | `api.nhplug.com:8443` | `src/sectorflow/collect/brokers/nh.py` | `currentInvestor` | `--broker nh`, 미검증, 기관계만 |
| OpenDART | `opendart.fss.or.kr` | `src/sectorflow/collect/dart.py` | 분기 발행주식총수 | `dart-shares` + `DART_API_KEY` |
| 네이버 증권 | `m.stock.naver.com` | `scripts/krx_truth.py` | 시장 단위 주체별 순매수(내부 대조, 페이로드엔 오차 % 만) | `KR_QUANT_KRX_TRUTH=1`, 기본 꺼짐 |
| KRX 정보데이터시스템 | `data.krx.co.kr` | `scripts/krx_truth.py` | 받는 코드만 남아 있다(익명 조회는 거부됨) | `KR_QUANT_KRX_TRUTH_SOURCE=krx` |
| Airflow 작업 기록 | 네트워크 아님 — 로컬 로그 폴더 | `scripts/finalize_done.py` | `daily_finalize` 태스크 마지막 시도의 종료·창·실패율 | 확정 모드·재구성 |
| 알림 웹훅 | `ALERT_WEBHOOK_URL` 의 값 | quant-airflow `alert.sh`(`scripts/cron_run.sh`·`scripts/serve.sh` 가 부른다), `scripts/freshness_check.py`(GET 프로브) | 0 아닌 종료의 꼬리 | 설정하면 |
| 하트비트 | `HEARTBEAT_URL` 의 값 | `scripts/freshness_check.py` | 점검이 깨끗한 날 한 번 | 설정하면 |
| Google Fonts | `fonts.googleapis.com` · `fonts.gstatic.com` | `scripts/templates/` | 웹 페이지 글꼴(보는 브라우저가 부른다). 설치본 템플릿은 떼어 낸다 | 늘 |

배치 쪽 Playwright Chromium(`map_card.py`·`digest.py`)은 `UV_OFFLINE=1`·판 고정(`playwright==1.48.0`)으로 돌고 로컬 파일만 연다.

### 4.2 데이터베이스

**kr_quant(TimescaleDB, 읽기 전용).** 접속은 `storage.connect` 하나다 — `postgresql://`·`postgres://` 로 시작하면 psycopg2
(접속 10초, 세션 `statement_timeout` 10분), 그 밖은 sqlite 경로로 열고 `storage.SCHEMA` 를 만든다(기본 `data/sector_flow.db`).
스키마 정본은 quant-airflow 저장소의 schema 문서다.

| 표 | 키 | 읽는 열 | 함정 |
|---|---|---|---|
| `supply_demand` | (code, date) | close, flu_rt, acc_trde_qty, 주체 11열(individual · foreign_ · institution · fnnc_invt · insrnc · invtrt · bank · penfnd_etc · samo_fund · natn · etc_corp), source | 주체 열은 금액이 아니라 순매매 **수량**이다(× 종가는 근사). `flu_rt` 는 등락률 × 100 이고 2026-09-14 부터 이어 곱할 수 없다. 네 주체 합 ≈ 0 이라 etc_corp 를 빼면 안 된다. 0 은 "0 또는 미보고", NULL 은 모름. 기준일 = 이 표의 max(date) |
| `daily_bars` | (code, date) | open·high·low·close·volume·trade_value | `trade_value` 단위는 백만원. 키움 수정주가라 시총에 쓰지 않는다. 2026-09-14 이후 고가·저가·종가·거래량은 애프터마켓 포함 통합값(시가만 정규장) |
| `daily_bars_adjusted` | (code, date) | close | 수익률의 원천(같은 표 안의 종가 비). 하루 수익률은 전일 20:00 → 당일 20:00 이고 KRX 지수(정규장)와 갈린다 |
| `daily_bars_raw` | (code, date) | close | 시총 가격 — `supply_demand.close` 가 없을 때 |
| `shares_outstanding_history` | (code, date) | shares_outstanding | as-of 스냅샷 뒤의 분할·병합·감자를 다시 센다(`storage.market_cap_asof_bulk`) |
| `corporate_actions` | code, date | upd_stkpc_tp, upd_rt | 8 분할 · 16 병합 · 64 감자만 주식수를 다시 센다 |
| `stocks` | code | name, market, sector, kind | 이력이 없다 — 재구성도 지금 마스터를 쓴다. 빈 섹터 일부는 `src/sectorflow/sector_override.py` 가 덮는다 |
| `sector_index` | (code, date) | 업종지수 일봉 | KRX 종합지수(정규장) 대조용 |

수급·일봉·지수는 모두 KRX 단독이다(넥스트레이드 체결 없음, `sectorflow.basis.DATA_BASIS`). 우선주·리츠 등 일부 코드가 수급·일봉
표에 없어 시장 합계는 시장 전체가 아니다.

**BYO sqlite.** `src/sectorflow/collect/write.py` 가 `storage.SCHEMA` 를 그대로 쓰고(리포트 코드는 스키마를 몰라도 된다) 리포트가
읽지 않는 표만 더한다. Postgres DSN 에는 쓰기를 거부한다.

| 표·열 | 뜻 |
|---|---|
| `collect_runs` | 실행 원장 — 종류·기준일·TR별 호출 수·행 수·실패·메모 |
| `collect_done` | (code, asof) 끝난 종목 — `backfill --resume` 이 건너뛴다 |
| `dart_fetch` | (code, bsns_year, reprt_code) DART 조회 원장 — status·보통주 수·기준일·접수번호 |
| `shares_provenance` | 주식수 행의 출처(`kiwoom` 스냅숏 · `seed` 역산 · `dart`) |
| `stocks.sector_source` | 섹터 출처(`kiwoom` · 증권사 이름 · `csv:<이름>`) — 사용자 표는 증권사 목록이 덮지 않는다 |
| `PRAGMA user_version` | 스키마 판(전진 마이그레이션만) |

### 4.3 로컬 파일 배치

리포트 루트는 `KR_QUANT_REPORTS`(기본 `<저장소>/reports`, gitignore)다. 폴더 이름은 실행일이 아니라 데이터 기준일이다.

| 경로(루트 기준) | 만드는 곳 | 뜻 |
|---|---|---|
| `<기준일>/payload.json` | `sector_flow.py` | 모든 화면·페이지의 원천. 웹으로 내보내지 않는다 |
| `<기준일>/viewer.html` · `numbers.html` | `sector_flow.py --from-json` · `sector_numbers.py` | 흐름 뷰어 · 수치표(`sw-flow` 는 `numbers.html` 이 있어야 뜬다) |
| `<기준일>/GATE.txt` | 관문 출력 | 시장별 판정과 `수집 행 수` 줄 — 저녁 재시도·신선도 점검이 견준다 |
| `<기준일>/VERIFY.txt` · `VERIFY_FAILED.txt` · `CLAIMS.txt` | `verify_report.py` | 검증 결과(요약 줄 `검사 N건 · 실패 M건`) · 걸린 판 표식 · 문서 주장 어긋남(실패 아님) |
| `<기준일>/map.html` · `VERIFY_MAP.txt` · `map.png` · `map_wide.png` | `sector_map.py` · M 층 · `map_card.py` | 수급 지도와 공유 카드 |
| `<기준일>/digest.md` · `digest.json` · `digest_card.html` · `digest.png` · `VERIFY_DIGEST.txt` | `digest.py` · X 층 | 다이제스트(폴더에만 쓴다, 밖으로 보내는 길 없음) |
| `<기준일>/trust.html` · `validation/` | `trust_page.py` | 검증·품질 페이지와 근거 문서 사본 |
| `<기준일>/FINAL.txt` · `final_diff.json` · `final_diff.txt` | 확정 모드 | 확정치로 지었다는 표식과 잠정 → 확정 변경 |
| `<기준일>/REBUILT.txt` | 재구성 | `commit:` 전체 sha, `finalize: verified·unverified·pending` |
| `<기준일>/INCOMPLETE.txt` | 관문 막힘 | 이것만 있는 폴더 = 수집 미완이라 안 지었다(`latest` 유지) |
| `<기준일>/DEMO.txt` | `demo.py` | 데모 폴더 표식(실데이터 폴더엔 없다) |
| `latest` | 게시 단계 | 마지막 게시 폴더로 가는 심볼릭 링크 |
| `.report.lock` | `daily_report.sh` | flock 잠금 — 손으로 배포할 때(`git pull --ff-only`)도 이 잠금을 잡는다 |
| `<기준일>.building.<pid>` · `<기준일>.replaced.<pid>` · `.latest.<pid>` · `.asof_err.*` | `daily_report.sh` | 짓는 중·바꿔 끼우는 중 임시물 — 다음 실행이 하루 지난 것을 치운다 |
| `.rejected/<기준일>.<시각>.<pid>/` | `daily_report.sh` | 검증에 걸려 게시하지 않은 판(진단용) |
| `.archive/<기준일>.<시각>/` | 재구성 | 바꿔 끼운 옛 게시본(지우지 않는다) |
| `events.jsonl`(`.2`, `.3` …) | `scripts/_ledger.sh` | 운영 사건 원장 — 추가만, 50MB 넘으면 다음 번호(`SF_LEDGER_MAX_BYTES`) |
| `cron.log` · `serve.log` | 크론 리다이렉트 | 5MB 넘으면 `cron_run.sh` 가 `.1` 로 넘긴다 |
| `.serve.lock` · `.serve.pid` · `.serve.misses` · `.serve.restarts` | `serve.sh` · `serve_reports.py` | 웹 서버 단일 실행·대답 없음 횟수·재시작 연속 |

그 밖: `data/`(로컬·BYO sqlite 기본 자리, gitignore), `$XDG_CACHE_HOME/sector-flow/demo`(데모 캐시), `_site/`(랜딩 빌드, 커밋 안 함),
`.env`(커밋 안 함, 없으면 옆 quant-airflow 의 `.env`).

### 4.4 환경변수

비밀 값은 적지 않는다. "읽는 곳" 은 이름을 직접 읽는 파일이다. 파이썬이 읽는 `KR_QUANT_DB`·`KR_QUANT_REPORTS`·`KR_QUANT_AIRFLOW_LOGS`·
`KR_QUANT_CODE_REV`·`KR_QUANT_KRX_TRUTH(_SOURCE)`·`SECTORFLOW_ENV_FILE`·`SECTORFLOW_BUSY_FILE` 의 해석·기본은 `src/sectorflow/settings.py`
(`ReportSettings`·`CollectSettings`, 머리말에 변수 → 필드 → 기본 → 같이 읽는 셸 표)가 정본이다 — 호출부는 전과 같은 자리에서
`from_env()` 를 부른다(import 때 읽지 않는다). 옮기지 않은 읽기와 그 이유는 `docs/superpowers/specs/2026-12-07-typed-configs-and-schemas.md`.

| 이름 | 기본 | 읽는 곳 | 뜻 |
|---|---|---|---|
| `KR_QUANT_DB` | 없음(→ 빈 로컬 sqlite `data/sector_flow.db`) | `src/sectorflow/settings.py`(← `storage.db_default`·`scripts/sector_flow.py`·`scripts/sector_numbers.py`·`scripts/freshness_check.py`·`collect/equiv.py`), `scripts/daily_report.sh`, `scripts/verify_report.py` | kr_quant 접속 문자열(`postgresql://…`) 또는 sqlite 경로 |
| `KR_QUANT_REPORTS` | `<저장소>/reports` | `scripts/daily_report.sh`, `scripts/freshness_check.py`, `src/sectorflow/settings.py`(← `scripts/ops_ledger.py`) (`scripts/rebuild_history.py` 가 넣는다) | 리포트 루트. `.env` 에 적지 않는다 — 웹 서버(`serve.sh`)와 크론 래퍼(`cron_run.sh`)는 늘 `<저장소>/reports` 를 본다 |
| `KR_QUANT_REPORT_DAYS` | `260` | `scripts/daily_report.sh` | 페이로드 거래일 수(`--days`) |
| `KR_QUANT_FORCE` | 빈 값 | `scripts/daily_report.sh` | `1` 이면 같은 기준일도 다시 짓는다. 완전성 관문은 못 끈다 |
| `KR_QUANT_FINAL` | 빈 값 | `scripts/daily_report.sh` | 확정 모드(화~토 08:20·10:20 크론이 `1`) |
| `KR_QUANT_ASOF` | 빈 값 | `scripts/daily_report.sh` | 지난 기준일 재구성(YYYY-MM-DD) |
| `KR_QUANT_REBUILD_ORIGIN` | 빈 값 | `scripts/daily_report.sh` (`scripts/rebuild_history.py` 가 넣는다) | `REBUILT.txt` 의 원본 위치 |
| `KR_QUANT_CODE_REV` | `git rev-parse HEAD` | `scripts/daily_report.sh`, `src/sectorflow/settings.py`(← `scripts/rebuild_history.py`) | `REBUILT.txt`·원장에 적는 커밋 |
| `KR_QUANT_TRUST_ROOT` | 리포트 루트 | `scripts/daily_report.sh` | `trust_page.py` 가 읽는 운영 루트(재구성을 옆 루트에 지을 때) |
| `KR_QUANT_DIGEST` | `1` | `scripts/daily_report.sh` | `0` 이면 다이제스트를 짓지 않는다 |
| `KR_QUANT_MAP_TIMEOUT` · `KR_QUANT_MAP_VERIFY_TIMEOUT` · `KR_QUANT_MAP_CARD_TIMEOUT` | `2m` · `2m` · `3m` | `scripts/daily_report.sh` | 지도·지도 검증·카드 단계 상한 |
| `KR_QUANT_DIGEST_TIMEOUT` · `KR_QUANT_DIGEST_VERIFY_TIMEOUT` · `KR_QUANT_TRUST_TIMEOUT` | `5m` · `5m` · `5m` | `scripts/daily_report.sh` | 다이제스트·다이제스트 검증·검증 페이지 단계 상한 |
| `KR_QUANT_KRX_TRUTH` | 꺼짐 | `src/sectorflow/settings.py`(← `scripts/sector_flow.py`·`scripts/krx_truth.py`) — 정확히 `1` 만 켜짐 | `1` 이면 네이버 시장값 대조(소유자 승인 뒤에만, `docs/runbook.md`) |
| `KR_QUANT_KRX_TRUTH_SOURCE` | `naver` | `src/sectorflow/settings.py`(← `scripts/krx_truth.py`) — 빈 값도 `naver` | 대조 출처 |
| `KR_QUANT_AIRFLOW_LOGS` | 옆 quant-airflow 체크아웃의 `logs` | `src/sectorflow/settings.py`(← `scripts/finalize_done.py`) — 빈 값은 빈 값 그대로 | Airflow 작업 기록 폴더 |
| `KR_QUANT_UV` | PATH 의 `uv`, 없으면 `~/.local/bin/uv` | `scripts/_env.sh` | 크론에서 쓸 uv 경로 |
| `ALERT_WEBHOOK_URL` | 없음 | quant-airflow `alert.sh`, `scripts/freshness_check.py` | 알림 웹훅(비었거나 죽었으면 20:30 점검이 75) |
| `HEARTBEAT_URL` | 없음 | `scripts/freshness_check.py` | 외부 감시 하트비트 |
| `SECTOR_FLOW_HEARTBEAT_ONLY` | 빈 값 | `scripts/freshness_check.py` | `1` 이면 빈 웹훅을 정상으로 본다(하트비트만 쓸 때) |
| `SECTOR_FLOW_ALERT` | `<저장소>/../quant-airflow/scripts/alert.sh` | `scripts/cron_run.sh`, `scripts/serve.sh`, `scripts/freshness_check.py` | 알림 스크립트 경로 |
| `SECTOR_FLOW_KILL_STREAK` | 빈 값 | `scripts/cron_run.sh` | 웹 서버 KILL(137) 알림을 재시작 연속 횟수로 솎는 파일 |
| `SECTOR_FLOW_HOST` · `SECTOR_FLOW_PORT` | Tailscale IPv4 · `8765` | `scripts/serve.sh` | 웹 서버 주소 |
| `SF_LEDGER_MAX_BYTES` | 50MB | `scripts/_ledger.sh` | 원장 파일 하나의 상한 |
| `SECTOR_FLOW_MEM_LIMIT_MB` | 프로세스당 6GiB | `scripts/memcap.py` (CI 는 `3000`) | pytest·변이 프로세스 메모리 상한 |
| `SECTOR_FLOW_TREE_LIMIT_MB` · `SECTOR_FLOW_TREE_LOG` | 프로세스 상한 × 2 · 내부 | `scripts/memcap.py` | 프로세스 트리 합 상한 · 감시자 기록 |
| `VERIFY_MERGE_BASELINE` | 내부 | `scripts/verify_merge.py` | 기준선 결과 파일(하네스가 자식에게 넘긴다) |
| `SF_WEB_SMOKE_REQUIRED` | 빈 값 | `tests/test_web_smoke.py` | `1` 이면 Playwright 가 없을 때 건너뛰지 않고 실패(주간 워크플로) |
| `SF_CHROMIUM` · `PLAYWRIGHT_BROWSERS_PATH` · `FFMPEG` | 없음 | `scripts/web_smoke.py` · `scripts/digest.py`·`scripts/map_video.py` · `scripts/map_video.py` | 브라우저·ffmpeg 위치 |
| `KIWOOM_APP_KEY` · `KIWOOM_APP_SECRET` | 없음 | `src/sectorflow/collect/auth.py` | BYO 키움 키 |
| `KIS_APP_KEY` · `KIS_APP_SECRET` | 없음 | `src/sectorflow/collect/brokers/kis.py` | 한국투자 키 |
| `LS_APP_KEY` · `LS_APP_SECRET` | 없음 | `src/sectorflow/collect/brokers/ls.py` | LS증권 키 |
| `TOSS_CLIENT_ID` · `TOSS_CLIENT_SECRET` | 없음 | `src/sectorflow/collect/brokers/toss.py` | 토스증권 키 |
| `DB_APP_KEY` · `DB_APP_SECRET` | 없음 | `src/sectorflow/collect/brokers/db.py` | DB증권 키 |
| `NH_APP_KEY` · `NH_APP_SECRET` | 없음 | `src/sectorflow/collect/brokers/nh.py` | NH투자증권 키 |
| `DART_API_KEY` | 없음(선택) | `src/sectorflow/collect/auth.py` | OpenDART 키(`dart-shares`) |
| `SECTORFLOW_ENV_FILE` | 없음 | `src/sectorflow/settings.py`(← `src/sectorflow/collect/run.py`) | `--env-file` 기본값(키를 담은 파일) |
| `SECTORFLOW_BUSY_FILE` | 없음 | `src/sectorflow/settings.py`(← `src/sectorflow/collect/run.py`) | `--busy-file` 기본값(같은 앱키 프로그램의 운영 창 toml, 예 `deploy/kiwoom_busy.*.toml`) |
| `NO_COLOR` · `ESCDELAY` · `TERM` | — | `src/sectorflow/tui/flow_app.py`(`NO_COLOR` 는 `ledger_app.py` 도) | 색 끄기 · Esc 지연(앱이 짧게 둔다, 사용자가 정하면 따른다) · 터미널 종류 |
| `KQ_AMBIGUOUS_WIDE` | 빈 값 | `src/sectorflow/tui/flow_view.py` | `1` 이면 폭이 모호한 글자를 2칸으로 센다 |
| `XDG_CACHE_HOME` | `~/.cache` | `src/sectorflow/demo.py` | 데모 캐시 위치 |

배치가 스스로 넣는 값: `UV_OFFLINE=1`(부속 단계), `KR_TODAY`(인라인 파이썬에 오늘 날짜). `.env` 는 `daily_report.sh`·`freshness_check.sh` 만
스스로 읽는다(`scripts/_env.sh`). 그 밖은 `set -a; . ./.env; set +a` 로 불러온다.

## 5. 운영 일정

크론 정본은 `deploy/crontab.*` 이고 dotfiles `cron-install` 이 설치한다. 손으로 `crontab -e` 하지 않는다.

| 시각 | 잡 | 하는 일 |
|---|---|---|
| 매일 07:50 | (dotfiles) `pull-all --ci-gate` → `cron-install` | main 머리 커밋의 체크가 초록일 때만 ff 하고 크론을 다시 설치한다 — main 푸시가 곧 다음날 배포다 |
| 평일 18:10 · 19:10 | `cron_run.sh sector-flow-report` → `daily_report.sh`(상한 40분) | 잠정 리포트. 19:10 은 못 지은 날·늦은 수집의 재시도 |
| 화~토 08:20 · 10:20 | 같은 잡, `KR_QUANT_FINAL=1` | 전날을 확정치로 다시 짓는다(`FINAL.txt`). 10:20 은 재시도, 이미 확정이면 0 |
| 평일 20:30 | `cron_run.sh sector-flow-fresh` → `freshness_check.sh`(상한 10분) | 결과 점검·하트비트 |
| 5분마다 | `cron_run.sh sector-flow-web` → `serve.sh` | 웹 서버가 없거나 `/healthz` 에 대답이 없으면 다시 띄운다(코드가 바뀌면 서버가 스스로 끝난다) |
| 일요일 02:00 KST | GitHub Actions `harness-selftest` | 하네스 자기 검증·웹 스모크(실패해도 이슈만 연다) |

KRX 휴장 달력 정본은 `scripts/krx_calendar.py` 다(매년 12월 다음 해를 대조한다). 장애 대응은 `docs/runbook.md`, 게시 기한은 `docs/slo.md`.

**종료코드.** `cron_run.sh` 는 종료코드를 그대로 돌려주고, 0 이 아니면 알린다 — 75 는 경고, 그 밖은 오류다.

| 코드 | `daily_report.sh` | 그 밖 |
|---|---|---|
| 0 | 게시했거나 건너뜀(이미 있음·이미 확정·이미 재구성) | `freshness_check.py` 정상(달력의 휴장 포함) · `completeness_gate.py` 통과 · `finalize_done.py` 확정 확인 · `site/build.py` 지음 |
| 75 | 오늘 기준일 수집 미완 · 잠금 겹침 · 확정치 미확인 · 부속 산출물 실패 | `completeness_gate.py` 막힘 · `freshness_check.py` 경고(전 거래일 미확정·SLO·원장 공백·배포 지연·웹훅 없음) · `sector-flow-collect` 운영 창 진입 |
| 1 | 오류 · 검증 실패(게시는 하되 알림) · 비켜 둔 판 · **지난** 기준일 수집 미완 · DB 기준일 못 읽음 | `freshness_check.py` 오류(latest 가 오늘이 아님, 거래일인데 수급 없음) · `finalize_done.py` 확인 안 됨 |
| 2 | `KR_QUANT_ASOF` 꼴이 틀림 | `site/build.py` 데모가 아니거나 링크가 깨짐 |
| 3 | 재구성 기준일이 휴장일 | — |
| 124 · 137 | 크론 `timeout` 이 끊음 · KILL | 웹 서버 KILL 은 재시작 연속 횟수로 솎는다 |
| 127 | uv 를 못 찾음(`scripts/_env.sh`) | — |
| 129 · 130 · 143 | HUP · INT · TERM 시그널(128 + 번호) | — |

## 6. 테스트·검증 구조

| 층 | 무엇 | 어디서 |
|---|---|---|
| 리포트 자기 검증 | A·A3·B·C·D·E·F·G·H·T·W 층(배치가 저장 직후), M(지도)·X(다이제스트) 층은 부속을 지은 뒤 | `scripts/verify_report.py` |
| 단위·통합 시험 | `tests/test_*.py` — DB·네트워크 불요, 픽스처 `tests/fixtures/`, 세션 시간·메모리 상한은 `tests/conftest.py` | `uv run --extra dev pytest -q` |
| 변이 | `tests/mutations.toml` — 검사마다 그것이 막는 버그를 변이로 선언한다. 새 검사에 변이가 없으면 REJECT(증명할 수 없으면 `# mutation-exempt:`) | `scripts/verify_merge.py` 가 소스에 실제로 주입한다 |
| 화면 층 | 렌더·pty 구동(`--only render,pty`, 실 리포트가 없으면 `--demo`) | `scripts/verify_merge.py` |
| 문서 대조 | 문서의 레포 경로·링크(`tests/test_doc_paths.py`), `docs/formulas.md` 의 `파일:줄` 인용(`tests/test_docs_refs.py`, 고치기 `scripts/docs_refs.py --fix`), 금칙어(`tests/test_wording.py`), 공개 표면(`tests/test_public_surface.py`) | pytest |
| 메모리 상한 | pytest·변이 프로세스 하나당 6GiB, 트리 합 상한 | `scripts/memcap.py` |

CI(`.github/workflows/`):

| 워크플로·잡 | 언제 | 하는 일 |
|---|---|---|
| `ci.yml` `plan` | push·PR | `scripts/ci_plan.py` 가 문서만인지·파이썬 판·변이 범위를 정한다 |
| `ci.yml` `test` | PR(문서만이면 pytest 3.13 하나) | ruff, mypy, research 컴파일, 3.11 문법, pre-commit 위생 훅, pytest(3.13), 화면 층(데모), 바뀐 줄 커버리지 80%(`scripts/diff_coverage.py`) |
| `ci.yml` `mutations-pr` | PR(코드) | 직접 건드린 변이만(`--scope direct`) |
| `ci.yml` `gate` | main push(코드) | 3.11 에서 lint·mypy·화면 층·전체 변이를 잡 하나로(기준선이 전체 pytest 를 겸한다) |
| `commit-identity.yml` | push·PR | 커밋 신원 허용 목록 |
| `pages.yml` | main push | 데모 랜딩 짓기 → 공개 표면 검사 → Pages 배포(§2.3) |
| `harness-selftest.yml` | 주 1회·수동 | `verify_merge.py --self-test`, 웹 스모크(`scripts/web_smoke.py`) |
| `release.yml` | 태그 | CHANGELOG 로 릴리스 노트, `uv build`, GitHub 릴리스, PyPI(신뢰 게시) |

머지당 CI 분 상한은 80분이다(`scripts/ci_plan.py --minutes`, 넘는 변경은 `tests/test_ci_workflow.py` 가 막는다). 로컬 pre-push 는
`--scope changed` 를 돈다. 여러 브랜치를 합친 리허설은 `scripts/rehearse_merge.py`(`docs/merge-rehearsal.md`), 선언하지 않은 변이에
검사가 얼마나 무는지는 `scripts/mutation_sample.py` 가 잰다.

## 7. 디렉토리 트리

```text
sector-flow/
├── .env.example · .gitignore · CHANGELOG.md · CLAUDE.md · CODE_OF_CONDUCT.md · CONTRIBUTING.md · DISCLAIMER.md
├── LICENSE · README.md · README.en.md · SECURITY.md · pyproject.toml · uv.lock · hatch_build.py · skills-lock.json
├── .github/
│   ├── FUNDING.yml · pull_request_template.md
│   ├── ISSUE_TEMPLATE/      broker-verify.yml · bug.yml · config.yml · feature.yml
│   └── workflows/           ci.yml · commit-identity.yml · harness-selftest.yml · pages.yml · release.yml
├── deploy/
│   ├── crontab.simnode               운영 크론 정본 (cron-install 이 설치)
│   └── kiwoom_busy.simnode.toml      같은 키움 앱키를 쓰는 운영 수집의 운영 창(--busy-file)
├── docs/
│   ├── guide.md · formulas.md · runbook.md · slo.md · reading-guide.md · glossary.md · glossary.en.md
│   ├── SCREENSHOTS.md · merge-rehearsal.md
│   ├── architecture/        Archify 그림(ops-pipeline·report-build) + 문제 기록
│   ├── brand/               로고·워드마크·파비콘·소셜 미리보기·concepts/
│   ├── byo/                 quickstart.md · brokers.md · phase1/2-equivalence.md · phase3-map.md
│   ├── images/              README 그림(합성 데모), days/ 날짜 카드
│   ├── superpowers/         plans/ · specs/ (설계·계획 기록)
│   └── validation/          사전등록·결과 기록
├── research/
│   └── validation/          docs/validation 재현 스크립트(CI 밖, 문법만 검사)
├── site/
│   ├── build.py             합성 데모 → _site/ (공개 랜딩)
│   └── index.html           랜딩 원본
├── tests/
│   ├── conftest.py · hatch_stub.py · mutations.toml · fixtures/
│   └── test_*.py            단위·통합 시험
├── src/sectorflow/
│   ├── __init__.py          패키지 표지
│   ├── basis.py             자료 범위(KRX 단독)·데모 표지·%ile 문턱·라벨 상수 — 화면·웹이 같이 쓴다
│   ├── byo.py               sector-flow-byo: BYO sqlite → 수급만 페이로드 → map.html(→ 카드)
│   ├── caption.py           sector-flow-caption: 하루 지도 글 초안(표준 출력만)
│   ├── demo.py              합성 데모 리포트(sector-flow-demo, sw-flow --demo)
│   ├── flowmap.py           수급 지도 데이터 — 주체 ↔ 섹터 이분 그래프
│   ├── josa.py              조사 고르기
│   ├── offline_templates.py 설치본 템플릿에서 원격 글꼴 떼기(빌드 훅용)
│   ├── report_cli.py        생성기 콘솔 진입점(payload·numbers·gate·verify) — _scripts/ 또는 scripts/ 를 runpy
│   ├── schema.py            payload.json 모양(TypedDict, 주석 전용)
│   ├── sector_override.py   벤더 마스터가 비운 섹터 보정
│   ├── settings.py          환경변수 설정(frozen dataclass, 부르는 순간에 읽는다)
│   ├── storage.py           kr_quant·sqlite 읽기 정문, SCHEMA, 시총 as-of
│   ├── summary.py           '오늘 한 장' 사실 요약 문장(TUI·웹·다이제스트 공용)
│   ├── wording.py           금칙어 표(하나뿐인 정본)
│   ├── collect/
│   │   ├── __init__.py      BYO 수집기 패키지 설명
│   │   ├── auth.py          키 로드·로그 마스킹, KIWOOM_/DART_ 키 이름
│   │   ├── busy.py          같은 앱키 프로그램의 운영 창 판정
│   │   ├── dart.py          OpenDART 분기 발행주식총수 이력
│   │   ├── equiv.py         동등성 시험(kr_quant 조각 추출·행 대조·페이로드 대조·증권사 대조)
│   │   ├── fetch.py         TR 호출 → storage.SCHEMA 행 파싱
│   │   ├── kiwoom.py        키움 REST 읽기 전용 클라이언트(허용 TR 목록)
│   │   ├── run.py           sector-flow-collect CLI(smoke·universe·backfill·daily·sectors·equiv·reseed·dart-shares)
│   │   ├── shares.py        상장주식수 시드(역산)
│   │   ├── write.py         sqlite 기록 + BYO 원장 표·마이그레이션
│   │   └── brokers/
│   │       ├── __init__.py  등록부 BROKERS·CAPABILITIES·venue_of
│   │       ├── base.py      Capability·Settings·Broker·수급 행 공통형
│   │       ├── http.py      키움 밖 어댑터 공통 HTTP 세션(허용 경로·속도·상한·재시도)
│   │       ├── kiwoom.py    키움 어댑터(기준)
│   │       ├── kis.py       한국투자 KIS(미검증)
│   │       ├── ls.py        LS증권(미검증, 약관 동의 필요)
│   │       ├── toss.py      토스증권(미검증, KRX+NXT 통합)
│   │       ├── db.py        DB증권(미검증, 기관계만)
│   │       └── nh.py        NH투자증권 PLUG(미검증, 기관계만)
│   └── tui/
│       ├── __init__.py
│       ├── flow_app.py      sw-flow curses·키 입력
│       ├── flow_view.py     sw-flow 순수 렌더(열 정의·증거 표지·도움말)
│       ├── ledger_app.py    sw-ledger curses·키 입력
│       └── ledger_view.py   sw-ledger 순수 렌더(원장·전개·동시성·한계)
└── scripts/
    ├── _env.sh              공용 머리말 — uv 찾기·.env 불러오기
    ├── _ledger.sh           운영 사건 원장(events.jsonl) 쓰기 도우미
    ├── ci_plan.py           CI 가 돌릴 범위(문서만·파이썬 판·변이 범위)와 분 예산
    ├── completeness_gate.py 수집 완전성 관문(97% 문턱) — 리포트를 짓기 전
    ├── cron_run.sh          크론 감싸개 — 0 아닌 종료 알림·로그 넘기기·원장
    ├── daily_report.sh      배치 입구 — 관문 → 생성 → 검증 → 부속 → latest 교체
    ├── day_cards.py         랜딩 날짜 영구 링크 카드(합성 데모)
    ├── demo_shots.py        README 그림을 합성 데모로 다시 찍기 + 원장 sha
    ├── diff_coverage.py     바뀐 줄 커버리지 관문(CI)
    ├── digest.py            오늘의 수급 다이제스트 글·카드(폴더에만)
    ├── docs_refs.py         docs/formulas.md 의 파일:줄 인용 검사·--fix
    ├── finalize_done.py     daily_finalize 확정 여부(Airflow 작업 기록)
    ├── freshness_check.py   20:30 신선도 점검 본체
    ├── freshness_check.sh   크론용 감싸개(_env.sh)
    ├── krx_calendar.py      KRX 휴장 달력 정본
    ├── krx_truth.py         네이버 시장값 대조(내부 전용, 기본 꺼짐)
    ├── ledger_numbers.py    자금 원장 설계 문서 §3 실측 재현
    ├── map_card.py          map.html → map.png·map_wide.png 공유 카드
    ├── map_video.py         수급 지도 타임랩스 → MP4·GIF(배치 밖)
    ├── memcap.py            pytest·변이 프로세스 메모리 상한
    ├── mutation_sample.py   선언 안 한 무작위 변이 표본으로 검사 강도 재기
    ├── ops_ledger.py        운영 사건 원장 형식 정본·통계·SLO·errata
    ├── rebuild_history.py   지난 기준일 여러 날 재구성(daily_report.sh 를 날마다)
    ├── rehearse_merge.py    대기 브랜치를 임시 클론에 차례로 합쳐 전체 관문
    ├── sector_flow.py       DB → payload.json (+ --from-json 으로 viewer.html)
    ├── sector_map.py        payload → map.html 수급 지도
    ├── sector_numbers.py    payload → numbers.html 수치표
    ├── seed_revisions.py    잠정 → 확정 수정 폭의 시드(아카이브 대 재구성)
    ├── serve.sh             웹 서버를 안 떠 있으면 띄운다(5분 크론)
    ├── serve_reports.py     읽기 전용 리포트 웹 서버(표준 라이브러리, /healthz)
    ├── social_preview.py    GitHub 소셜 미리보기(합성 데모)
    ├── trust_page.py        검증·품질 페이지 trust.html
    ├── verify_merge.py      머지 게이트 — 렌더·pty·변이 주입·--self-test
    ├── verify_report.py     리포트 자기 검증(A~H·T·W·X·M 층)
    ├── web_smoke.py         Playwright 로 웹 페이지를 폭 1440·390 에서 열어 보기
    └── templates/           digest_card.html · sector_flow.html · sector_map.html · sector_numbers.html · trust.html
```

# src/sectorflow/demo.py

역할 — DB·받은 리포트 폴더 없이 화면을 처음 띄워 보게 하는 **합성 데모 리포트** 생성기다. 씨앗 고정 난수로 sqlite 를 그 자리에서 만들고, 배치와 같은 생성기(`scripts/sector_flow.py` → `scripts/sector_numbers.py`, 그리고 `scripts/sector_map.py`)에 태워 실 리포트와 같은 형식의 폴더를 짓는다. 숫자·이름은 전부 난수이고(섹터는 `가상` 머리, 종목 코드는 KRX 에 없는 `Z` 머리), 데모 표지는 파일 이름이 아니라 **데이터 안**(`payload.json`·`numbers.html`·`viewer.html` 의 `"demo": true`, 웹 맨 위 띠, 제목 `[합성 데모]`)에 박는다. 콘솔 명령 `sector-flow-demo`(pyproject `[project.scripts]`)의 진입점이고, `sw-flow --demo`·`sw-ledger --demo`·`sector-flow-caption --demo`·`site/build.py`·`scripts/day_cards.py`·`scripts/verify_merge.py --demo` 가 같은 `ensure` 를 부른다. 공개 표면(README 그림·랜딩)이 합성 데모만 쓰는 저장소 원칙의 뿌리다.

## 공개 인터페이스

상수

| 이름 | 뜻 |
|---|---|
| `SECTORS` | `가상소재` … `가상섬유` 12개 섹터 이름 |
| `THIN_SECTOR` | `"가상소형"` — 종목이 적은 얇은 섹터(화면의 `~` 표시를 보이려고) |
| `N_PER_MARKET`, `N_THIN` | 시장당 종목 수 10, 얇은 섹터 3 |
| `ASOF`, `DB_DAYS`, `REPORT_DAYS` | 고정 기준일 2026-10-30, DB 거래일 275, 리포트 거래일 260 |
| `SEED` | 난수 씨앗 |
| `MARKER` | `"DEMO.txt"` — 폴더 표식(지문 줄 포함) |
| `BLOCK_STOCKS`, `UNJUDGED_STOCK`, `RIGHTS_STOCKS`, `CONCENTRATED_SECTOR` | 표지(분봉 밖 큰 거래·판정 못 함·권리락·거래대금 집중)를 일부러 만들 종목·섹터 |
| `TRUTH_NOISE`, `TRUTH_LABEL`, `TRUTH_ROWS` | 합성 네이버 대조 값의 시장별 차이·표시 문구·행 이름 |
| `BANNER` | 웹 맨 위 sticky 띠 HTML(+ `scroll-margin-top` 보정) |
| `LIST_LINK` | 데모에서 지우는 "기준일 목록" 링크 |
| `TRUST_RESULTS`, `TRUST_LIMITS` | 데모 안내 페이지의 검증 결과 요지·알려진 한계 |

함수

| 시그니처 | 뜻 |
|---|---|
| `build_db(path, seed=SEED) -> None` | 씨앗 고정 합성 sqlite. 4주체 수량 합 = 0, 기관 세부 합 = 기관 |
| `trust_page() -> str` | 데모의 검증·품질 안내 HTML |
| `provisional_db(db, path) -> None` | 잠정 사본 — 기준일 일부 종목의 기관 수량을 바꾼다(항등식 유지) |
| `attach_synthetic_truth(payload, out) -> None` | 합성 네이버 대조 칩 값을 페이로드에 붙이고 `krx_truth.json` 을 쓴다 |
| `write_report(db, out) -> None` | 직전일(확정) → 잠정 → 확정 순으로 생성기를 돌려 `out` 에 리포트를 짓는다 |
| `default_dir() -> Path` | `$XDG_CACHE_HOME/sector-flow/demo`(없으면 `~/.cache/...`) |
| `ensure(out=None, *, force=False) -> str` | 데모 폴더 경로. 없거나 지문이 다르면 옆에 지어 바꿔 낀다 |
| `main() -> None` | CLI `sector-flow-demo` |

CLI 옵션(`main`)

| 옵션 | 뜻 |
|---|---|
| `--out 폴더` | 만들 폴더(기본 `default_dir()`) |
| `--force` | 지문이 같아도 다시 짓는다 |

표준 출력은 경로 한 줄, 안내는 표준 오류다. 비공개: `_weekdays`, `_script_or_none`, `_fingerprint`, `_run`, `_stamp`, `_is_current`.

## 데이터 흐름

입력 — 없음(씨앗·상수뿐). 환경 변수 `XDG_CACHE_HOME`(기본 폴더), 자식 프로세스에는 `KR_QUANT_DB` 를 **지운** 환경을 넘긴다. 읽는 파일은 이 모듈·`flowmap.py`·생성기 스크립트와 `templates/sector_*.html`(지문용), 그리고 생성기가 쓴 `payload.json`·`numbers.html`·`viewer.html`·`map.html`·`final_diff.txt`.

`ensure` 의 순서:

1. 대상 폴더 결정(`out` 또는 `default_dir()`). `force` 가 아니고 `_is_current` 면 바로 경로를 돌려준다(`DEMO.txt` 에 지금 `_fingerprint()` 가 있고 `numbers.html`·`payload.json` 이 있는가).
2. 대상이 비어 있지 않은데 `DEMO.txt` 가 없으면 `SystemExit` — 실 리포트 폴더를 덮지 않는다.
3. 형제 임시 폴더 `<이름>.building.XXXX` 를 만들고 그 안에서:
   - `build_db` — `storage.init_db` 스키마에 `daily_bars_adjusted.high/low`, `delisted_stocks`, `minute_bars`, `regular_close`(빈 표)를 더한 뒤, 275 평일 × (12 섹터 × 2 시장 × 10 + 얇은 섹터 × 2 × 3) 종목의 `stocks`, `supply_demand`(수량, `individual = −(inst + forgn + etc)`, 기관 세부 6종 합 = 기관), `daily_bars`(`trade_value` 백만원), `daily_bars_raw`, `daily_bars_adjusted`, `shares_outstanding_history`, `sector_index`(종합 001·101 + 섹터별 업종지수), `minute_bars`(기준일만), `corporate_actions`(권리락 2종목)를 넣는다.
   - `write_report` — 임시 `reports/` 루트에 직전 거래일 폴더(확정)를 `sector_flow.py --asof 직전일 --final` 로, 기준일 잠정본을 `provisional_db` 사본으로 `sector_flow.py`(잠정)로, 최종본을 원 DB 로 `sector_flow.py --final --json out/payload.json` 로 짓는다(직전일·잠정 폴더가 있어야 `change`·`final_diff` 가 생긴다). 이어서 `attach_synthetic_truth` → `payload.json` 다시 쓰기 → `FINAL.txt`(데모 고지 + `final_diff.txt`) → `sector_flow.py --from-json --html viewer.html` → `sector_numbers.py --payload --html numbers.html` → `_stamp`.
   - `_stamp` — `payload["demo"] = True`, 두 HTML 의 `const D = {` 줄에 `"demo": true` 를 끼우고, 첫 `</style>` 뒤에 `BANNER`, `<title>` 앞에 `[합성 데모]`, `../latest/trust.html` 링크를 폴더 안 `trust.html` 로, `LIST_LINK` 제거. 넷 중 하나라도 못 박으면 `SystemExit`. `trust.html` 을 쓰고, `sector_map.py` 가 있으면 지도를 지어 제목에 표지를 박는다(`"demo":true` 확인). 마지막에 `DEMO.txt`(고지 + `fingerprint:`).
   - `demo.db` 를 지우고 권한을 0755 로.
4. 대상이 있으면 `rmtree` 후 임시 폴더를 `rename` 으로 바꿔 낀다. `finally` 가 남은 임시 폴더를 지운다.

출력 — 폴더 하나: `payload.json`, `viewer.html`, `numbers.html`, `map.html`(생성기가 있을 때), `trust.html`, `krx_truth.json`, `FINAL.txt`, `final_diff.txt`·`final_diff.json`(생성기가 쓰면), `DEMO.txt`. `main` 은 경로를 표준 출력에, 안내를 표준 오류에 찍는다.

```
SEED --> build_db --> demo.db (sqlite, 합성)
                        |
                        +--> provisional_db --> provisional.db
                        v
write_report:  sector_flow.py (직전일 --final) --> tmp/reports/<직전일>/payload.json
               sector_flow.py (잠정 DB)        --> tmp/reports/<기준일>/payload.json
               sector_flow.py (--final)        --> out/payload.json
               attach_synthetic_truth          --> payload.today.krx_truth, out/krx_truth.json
               sector_flow.py --from-json      --> out/viewer.html
               sector_numbers.py               --> out/numbers.html
               _stamp: demo 표지 + BANNER + trust.html + sector_map.py --> out/map.html
                        + DEMO.txt (fingerprint)
ensure: <이름>.building.XXXX 에 짓고 rmtree(대상) + rename 으로 바꿔 낀다
```

## 호출 관계

호출하는 쪽(확인한 것):

- 콘솔 명령 `sector-flow-demo = "sectorflow.demo:main"`(pyproject).
- `src/sectorflow/tui/flow_app.py`·`src/sectorflow/tui/ledger_app.py` 의 `--demo`(`tests/test_demo.py` 의 `test_flow_demo_flag_opens_the_demo_folder`·`test_cli_demo_flag_runs_end_to_end` 가 그 길을 본다).
- `src/sectorflow/caption.py` 의 `main --demo` → `demo.ensure()`.
- `site/build.py` 의 `main`(데모 폴더를 주지 않으면 임시 폴더에 `ensure`).
- `scripts/day_cards.py` 의 `main`(`--demo-dir` 가 없으면 `ensure()`).
- `scripts/verify_merge.py` 의 `build_demo`(`python -c "... ensure(sys.argv[1], force=True)"`, 화면 층 `--demo`).
- 검사: `tests/test_demo.py`(전반), `tests/test_flowmap.py`·`tests/test_byo_map.py`(`build_db`, `REPORT_DAYS` 로 데모 DB 픽스처), `tests/test_flows_only.py`(머리말에 따르면 합성 데모 DB 로 수급만 페이로드를 본다 — `tests/test_byo_map.py` 가 그 파일의 `map_only_db` 를 가져다 쓴다).

부르는 쪽: `sectorflow.storage`(`connect`, `init_db`), `sectorflow.report_cli.script_path`, `sectorflow.basis.DEMO_NOTICE`, 자식 프로세스로 `scripts/sector_flow.py`·`scripts/sector_numbers.py`·`scripts/sector_map.py`.

## 불변식·단위·경계

- 항등식 — 행마다 `individual + foreign_ + institution + etc_corp = 0`, `institution = Σ기관 세부 6종`(`det[0]` 이 반올림 잔차를 받는다). `provisional_db` 는 `institution`·`fnnc_invt` 에 같은 값을 더하고 `individual` 에서 빼므로 둘 다 유지된다(`test_demo_identities_hold_after_the_provisional_edit`).
- 단위 — `supply_demand` 의 주체 열은 **수량**, `daily_bars.trade_value` 는 **백만원**(`qty * close / 1e6` 반올림)으로 실 DB 와 같은 함정을 그대로 재현한다. `attach_synthetic_truth` 의 `M["net"][a]["v"]` 와 `M["tv"]` 는 페이로드 단위(억원)이고, `krx_truth.json` 의 `rows` 는 원(`off * 1e8`)이다.
- 결정성 — `random.Random(SEED)` 하나로 모든 값을 뽑는다. 호출 순서가 바뀌면 숫자가 바뀌지만 같은 코드면 같은 DB 다(`test_db_is_deterministic`). 거래일은 `_weekdays` 의 평일 달력이고 휴장일은 없다(합성).
- 코드 형식 — `Z{섹터 2자리}{시장 1자리}{종목 2자리}` 6글자. `provisional_db` 는 `substr(code, 6, 1)` 로 종목 번호 끝자리 3·7 을 고르므로 이 형식에 묶여 있다.
- 실데이터 차단 — `_run` 이 자식 환경에서 `KR_QUANT_DB` 를 지운다(`test_demo_module_never_reads_a_real_db_env`). 이름은 `가상` 머리, 코드는 `Z` 머리(`test_demo_has_no_real_name_or_code`).
- 덮어쓰기 경계 — 비어 있지 않고 `DEMO.txt` 가 없는 폴더는 건드리지 않는다(`test_ensure_never_overwrites_a_folder_that_is_not_a_demo`).
- 지문 — `_fingerprint` 는 이 파일·`flowmap.py`·생성기 셋과 그 템플릿(`sector_*.html`)의 sha256 앞 16자리다. 생성기가 없으면(설치본 가정) 그 항목을 건너뛴다.
- 날짜·시간대 — 고정 `ASOF`. 오늘 날짜를 읽지 않는다(그래서 "며칠 지난 리포트" 경고가 데모에 뜨지 않는다 — `test_fixed_date_demo_does_not_warn_about_age`).

## 오류 처리와 종료 코드

- `_run` — 자식이 0 이 아니면 `SystemExit("합성 데모를 만들지 못했다 — <스크립트> 실패(rc=…)" + stderr 꼬리 2000자)`. `timeout=600` 을 넘으면 `subprocess.TimeoutExpired` 가 그대로 올라간다(메시지 변환 없음).
- `_stamp` — 템플릿 형식이 바뀌어 표지를 못 박으면 `SystemExit`. 지도 표지를 못 박아도 `SystemExit`.
- `ensure` — 남의 폴더면 `SystemExit`. 짓다 실패하면 `finally` 가 임시 폴더를 지우고 예외를 올린다. 이때 기존 대상 폴더는 그대로 남는다(지우는 것은 성공 직전이다).
- `_script_or_none` — `script_path` 의 `SystemExit` 를 None 으로 바꾼다(그 산출물만 빠진다).
- `main` — 종료 코드는 정상 0, `SystemExit("메시지")` 면 1(파이썬 관례), argparse 오류 2. 재시도는 없다.

## 심층 리뷰

1. **[Medium] `_fingerprint` — 지문이 생성기가 실제로 기대는 코드를 다 덮지 않아, 캐시된 데모가 낡은 형식으로 남는다.** 지문은 `demo.py`·`flowmap.py`·`sector_flow.py`·`sector_numbers.py`·`sector_map.py`·`templates/sector_*.html` 만 해시한다. 그런데 `scripts/sector_flow.py` 는 `sectorflow.basis`(`DATA_BASIS` 등 표지 글), `sectorflow.sector_override`, `sectorflow.storage`(`market_cap_asof_bulk`, `read_supply_demand` 등)를 임포트하고, `sector_map.py` 는 `flowmap` 을 거쳐 `summary`·`josa`·`basis` 를 쓴다. 예컨대 `basis.DEMO_NOTICE` 나 `storage` 의 시총 계산을 고친 판을 설치해도 `~/.cache/sector-flow/demo` 의 지문은 그대로라 `sw-flow --demo` 사용자는 옛 고지·옛 숫자를 본다. `verify_merge.build_demo`(`force=True`)와 `site/build.py`(새 임시 폴더)는 영향이 없고, 기본 캐시를 쓰는 진입점만 낡는다. 제안: `sectorflow` 패키지의 `*.py` 전체(또는 패키지 버전 + 생성기 해시)를 지문에 넣는다.

2. **[Low] `_script_or_none` · `_stamp` 주석 — 설치본에 지도 생성기가 없다는 설명이 지금 패키징과 어긋난다.** 두 곳 모두 "설치본(wheel)에는 웹 전용 생성기(`sector_map.py`)가 없다" 고 적지만, `pyproject.toml` 의 `force-include` 가 `scripts/sector_map.py` 를 `sectorflow/_scripts/sector_map.py` 로 싣고(주석: "`sector-flow-byo map` 이 부른다"), 템플릿은 빌드 훅이 싣는다고 적혀 있다. 동작은 맞다(있으면 쓰고 없으면 건너뛴다). 다만 주석이 낡아 다음 수정자가 "설치본 데모에는 지도가 없다" 고 오해한다. 제안: 주석을 "생성기가 없는 옛 설치본이면" 으로 고친다. `test_installed_copy_without_the_map_generator_still_fingerprints` 의 머리말도 같다.

3. **[Low] `ensure` — 동시 실행에 잠금이 없다.** 두 터미널에서 동시에 `sw-flow --demo` 를 치면(첫 실행은 수십 초) 둘 다 짓고, 앞선 쪽이 `rename` 한 뒤 뒤쪽이 `shutil.rmtree(target)` → `build.rename(target)` 을 한다. 그 사이 첫 프로세스의 화면이 폴더를 읽으면 사라진 폴더를 본다. 또 `rmtree` 와 `rename` 사이에 다른 쪽이 먼저 `rename` 하면 비어 있지 않은 대상 때문에 `OSError` 가 나 트레이스백으로 끝난다. 제안: 대상 옆 잠금 파일(`fcntl.flock`)을 쥐고 다시 `_is_current` 를 본 뒤 짓는다.

4. **[Low] `ensure` — 바꿔 끼우기가 원자적이지 않다.** `rmtree(target)` 와 `rename` 사이에는 대상이 없다. `rmtree` 가 도중에 실패(권한·열린 파일)하면 반쯤 지운 옛 데모가 남고 새 판은 `finally` 에서 지워진다. 제안: 옛 폴더를 먼저 `<이름>.old.N` 으로 `rename` 하고, 새 폴더를 `rename` 한 뒤 옛 것을 지운다(배치 `scripts/daily_report.sh` 의 바꿔 끼우기와 같은 순서).

5. **[Low] `_run` — 시간 초과가 사람용 메시지로 바뀌지 않는다.** `subprocess.TimeoutExpired` 는 잡지 않아 트레이스백이 그대로 나온다. 같은 함수의 다른 실패는 "합성 데모를 만들지 못했다" 로 정리하므로 일관되지 않다. 제안: `TimeoutExpired` 도 같은 `SystemExit` 꼴로 바꾼다.

6. **[Low] `_is_current` — 현재 판 판정이 파일 둘만 본다.** 지문 줄과 `numbers.html`·`payload.json` 만 있으면 현재로 본다. 사용자가 `viewer.html`·`map.html`·`trust.html` 을 지웠거나 이전 판이 지도 없이(생성기 없음) 지어졌다가 나중에 생성기가 생긴 경우는 지문이 바뀌므로 다시 짓지만, 앞의 경우(파일 삭제)는 그대로 깨진 데모를 연다. 제안: `_stamp` 가 쓰는 파일 목록을 상수로 두고 그 전부를 본다.

7. **[Low] `build_db` — 스키마 확장을 `ALTER TABLE ... ADD COLUMN` 으로 한다.** `storage.init_db` 의 스키마가 나중에 `daily_bars_adjusted.high/low` 를 갖게 되면 `duplicate column` 으로 데모 생성이 죽는다. `tests/test_demo.py` 가 곧바로 빨개지므로 조용한 실패는 아니다. 제안: `PRAGMA table_info` 로 있는지 보고 더한다.

8. **[Info] `attach_synthetic_truth` — `scripts/krx_truth.py` 의 `compare` 공식 사본이다.** 머리말이 밝힌 의도된 중복이다(그 스크립트는 설치본에 일부러 없다). 공식이 갈리면 검증기가 `krx_truth.json` 으로 다시 세어 `test_demo_report_passes_the_same_verifier_as_a_real_report` 가 잡는다. 문턱(`gate_share = 0.002`, 경고 5.0%)이 사본에 숫자로 박혀 있어 원본 상수를 바꾸면 이 사본도 같이 바꿔야 한다.

9. **[Info] `trust_page` / `TRUST_RESULTS` — 실 페이지 판정 글자의 사본이다.** 검사(`test_demo_links_stay_inside_the_folder_and_the_trust_page_gives_the_grounds`)는 판정 글자가 `scripts/trust_page.py` 의 `VALIDATION` 에 있는 값의 부분집합인지만 보고 "왜" 문장은 대조하지 않는다. 문구는 `page_hits` 로 금칙어 검사를 받는다. 제안: 가능하면 `trust_page.VALIDATION` 에서 이 표를 생성한다(설치본에 없으면 지금 사본으로 떨어진다).

10. **[Info] `_stamp` — 표지 삽입이 정규식 1회 치환에 기댄다.** 첫 `</style>` 뒤를 본문 시작으로 보는 가정은 템플릿에 `<body>` 가 없다는 주석에 묶여 있다. 못 박으면 `SystemExit` 로 멈추므로(fail-closed) 조용히 표지 없는 데모가 나갈 길은 없다. 잘 설계된 부분이다.

11. **[Info] 보안·성능** — 자식 환경에서 `KR_QUANT_DB` 를 지워 실 DB 접근을 막는다. 자식은 `sys.executable` 로 띄우고 인자는 경로뿐이라 셸 주입 표면이 없다. 생성은 수십 초(주로 `sector_flow.py` 세 번)이고, 같은 지문이면 캐시를 쓴다.

## 테스트 커버리지

- `tests/test_demo.py` — 모듈 범위 픽스처 `built` 가 `build_db` → `write_report` 를 한 번 돌린다. 실 검증기 통과(`test_demo_report_passes_the_same_verifier_as_a_real_report`), 화면 숫자 잘림(`test_no_screen_cuts_a_number_mid_digit`), 실명 부재(`test_demo_has_no_real_name_or_code`), 표지 전부(`test_demo_shows_every_mark_a_customer_can_meet`), 잠정 사본 항등식, 링크·안내 페이지, 제목·띠, 지도 존재(`test_demo_has_map`), 결정성(`test_db_is_deterministic`), 남의 폴더 보호, 지문 재생성(`test_ensure_rebuilds_when_the_generator_changed`), CLI 끝까지(`test_cli_demo_flag_runs_end_to_end`), `KR_QUANT_DB` 제거, 생성기 없는 설치본 지문.
- `tests/test_flowmap.py`·`tests/test_byo_map.py` — `build_db` 를 픽스처로 쓴다.
- 빈 곳: 지문이 `sectorflow` 의 다른 모듈 변경을 놓치는 것(심층 리뷰 1), 동시 `ensure`(심층 리뷰 3), 바꿔 끼우기 도중 실패(심층 리뷰 4), `_run` 시간 초과(심층 리뷰 5)를 보는 검사가 없다.

## 개선 제안

1. 지문에 `sectorflow` 패키지 소스 전체를 넣는다(심층 리뷰 1).
2. `ensure` 에 잠금과 rename 우선 바꿔 끼우기를 넣는다(심층 리뷰 3·4).
3. 낡은 "설치본에 지도 생성기 없음" 주석을 고친다(심층 리뷰 2).
4. `_run` 의 시간 초과를 메시지로 바꾸고, `_is_current` 가 산출물 전부를 보게 한다(심층 리뷰 5·6).
5. `build_db` 의 스키마 확장을 멱등으로 만든다(심층 리뷰 7).

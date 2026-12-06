# scripts/daily_report.sh

역할 — 섹터 자금흐름 일일 리포트의 **오케스트레이터**다. 크론(평일 18:10·19:10, 화~토 08:20·10:20 확정 모드)과 손 실행·재구성(`scripts/rebuild_history.py`)이 같은 명령으로 부른다. DB 에서 데이터 기준일을 읽고, 건너뛸지·확정으로 지을지·다시 지을지를 정한 뒤, 완전성 관문(`scripts/completeness_gate.py`)을 통과하면 `<기준일>.building.<pid>` 옆 폴더에 페이로드·뷰어·수치표를 짓고 자기 검증(`scripts/verify_report.py`)과 부속 산출물(수급 지도·지도 카드·다이제스트·검증 페이지)을 붙인 다음, 시그널에 끊기지 않는 구간에서 `<기준일>` 폴더와 `latest` 링크를 바꿔 끼운다. 몇 번을 돌려도 안전한(멱등) 것이 설계 목표이며, 실행마다 결말 한 줄을 운영 원장(`reports/events.jsonl`)에 남긴다. 폴더 이름은 실행일이 아니라 데이터 기준일이다.

## 공개 인터페이스

인자는 받지 않는다. 모두 환경 변수다.

| 환경 변수 | 기본값 | 뜻 |
|---|---|---|
| `KR_QUANT_REPORTS` | `<저장소>/reports` | 리포트 루트(`OUT_ROOT`) |
| `KR_QUANT_REPORT_DAYS` | 260 | `sector_flow.py --days` |
| `KR_QUANT_FORCE` | 비어 있음 | 이미 있는 리포트를 다시 짓는다(관문은 못 끈다) |
| `KR_QUANT_FINAL` | 비어 있음 | 확정 모드 — `finalize_done.py` 확인 뒤 확정치로 다시 짓는다 |
| `KR_QUANT_ASOF` | 비어 있음 | 재구성 기준일(YYYY-MM-DD) |
| `KR_QUANT_CODE_REV` | `git rev-parse HEAD` | `REBUILT.txt`·원장에 적을 코드 sha |
| `KR_QUANT_REBUILD_ORIGIN` | 비어 있음 | `REBUILT.txt` 에 적을 원본 위치 |
| `KR_QUANT_TRUST_ROOT` | `OUT_ROOT` | 검증 페이지가 읽을 운영 루트 |
| `KR_QUANT_DIGEST` | 1 | 0 이면 다이제스트를 짓지 않는다 |
| `KR_QUANT_MAP_TIMEOUT`·`KR_QUANT_MAP_VERIFY_TIMEOUT`·`KR_QUANT_MAP_CARD_TIMEOUT`·`KR_QUANT_DIGEST_TIMEOUT`·`KR_QUANT_DIGEST_VERIFY_TIMEOUT`·`KR_QUANT_TRUST_TIMEOUT` | 2m·2m·3m·5m·5m·5m | 부속 단계 상한 |
| `KR_QUANT_DB` 등 | `.env` | `scripts/_env.sh` 가 불러온다 |
| `KR_QUANT_UV` | PATH 의 uv | `scripts/_env.sh` |
| `KR_QUANT_AIRFLOW_LOGS` | — | `finalize_done.py` 로 그대로 간다 |

종료코드

| 코드 | 뜻 |
|---|---|
| 0 | 게시했거나 건너뜀(이미 있음·이미 확정·이미 재구성) |
| 75 | 오늘 기준일 수집 미완 · 확정치 미확인(잠정 유지 또는 잠정으로 지음) · 다른 실행과 겹쳐 잠금 실패 · 부속 산출물만 실패 |
| 1 | DB 오류·빈 표·검증 실패(게시는 함)·새 판이 검증에 걸려 게시본 유지(`.rejected`)·**지난** 기준일 수집 미완·재구성 수집 미완·재구성 날 수집 공백 |
| 2 | `KR_QUANT_ASOF` 형식 오류 |
| 3 | 재구성 기준일이 휴장일 |
| 127 | uv 를 못 찾음(`_env.sh`) |
| 129·130·143 | HUP·INT·TERM 으로 끝남(트랩이 128+번호로 낸다) |
| 그 밖 | 하위 단계(파이썬)의 종료코드 그대로(`set -e`) |

산출물(폴더 `<OUT_ROOT>/<기준일>/`): `payload.json`·`viewer.html`·`numbers.html`·`GATE.txt`·`VERIFY.txt`(실패면 `VERIFY_FAILED.txt` 와 HTML 머리 경고 띠)·`map.html`·`VERIFY_MAP.txt`·`map.png`·`map_wide.png`·`digest.md`·`digest.json`·`digest_card.html`·`digest.png`·`VERIFY_DIGEST.txt`·`trust.html`·`FINAL.txt`·`final_diff.txt`·`final_diff.json`·`REBUILT.txt`, 미완이면 `INCOMPLETE.txt` 만. 루트에 `latest` 링크·`.report.lock`·`events.jsonl`·`.archive/`·`.rejected/`.

## 데이터 흐름

```
REPO 유도 -> cd -> . _env.sh (UV, UVR, .env) -> . _ledger.sh (있으면)
EXIT 트랩(_dr_event: 짓던 폴더 지우기 + 원장 한 줄), HUP/INT/TERM 트랩(128+n)
flock -n .report.lock  --실패--> 75 (locked)
끊긴 실행 청소: 하루 지난 *.building.* 지움, *.replaced.* 는 제자리가 비면 되돌림
KR_QUANT_ASOF 형식 검사 --실패--> 2
ASOF = max(date) FROM supply_demand [WHERE date <= KR_QUANT_ASOF]   (stderr 는 디스크 임시 파일, 접속 문자열 가림)
  DB 실패 -> 1 ; 날짜 꼴 아님(빈 표) -> 1
재구성인데 ASOF != KR_QUANT_ASOF:
  그날 sector_index + daily_bars 행 > 0 -> 1 (수집 공백) ; 아니면 3 (휴장)
DEST = OUT_ROOT/ASOF, TODAY = KST 오늘
결정 단계:
  재구성: 이미 REBUILT+numbers+(FINAL 또는 unverified)+검증 통과+FORCE 없음 -> 0 건너뜀
          finalize_done --asof -> 0: FINAL_OK ; 창 밖: unverified ; 그 밖: pending(FINAL_UNCONFIRMED)
  FINAL.txt 있음: FINAL_OK ; 확정 모드·FORCE 없음·검증 통과면 0 건너뜀
  확정 모드: finalize_done -> 0: FINAL_OK+다시 짓기
                            1: numbers 있음 -> 75 (잠정 유지) ; 없음 -> 잠정으로 짓고 75
  저녁 재시도(기준일 = 오늘, 잠정, GATE.txt 있음): completeness_gate --fill-only 와 GATE.txt 지문이 다르면 LATE_FILL
  이미 numbers 있고 검증 통과·FORCE·FINAL_REBUILD·LATE_FILL 모두 없음 -> 0 건너뜀
완전성 관문 completeness_gate --asof ASOF
  75 -> (numbers 없으면) INCOMPLETE.txt ; 재구성 1 / 지난 날 1 / 오늘 75
  그 밖 0 아님 -> 그 코드
BUILD = DEST.building.$$ 에 짓기:
  GATE.txt
  sector_flow.py --days --json payload.json --asof ASOF [--final] [--rebuilt [--finalize-unverified]]
  sector_flow.py --from-json payload.json --html viewer.html
  sector_numbers.py --payload payload.json --html numbers.html
  verify_report.py --dir BUILD --db-check --asof ASOF > VERIFY.txt
     실패 -> VERIFY_FAILED.txt + 두 HTML 의 <header> 앞 경고 띠, VERIFY_RC=1
  원장용 요약(검사 N · 실패 M, final_diff.json 의 n_changed)
  부속(각자 상한, 실패해도 게시, SIDE_FAIL 에 기록):
     sector_map.py -> map.html -> verify_report --layers M (걸리면 map.html 삭제)
     map_card.py (통과한 지도만) -> map.png, map_wide.png
     digest.py (KR_QUANT_DIGEST != 0) -> verify_report --layers X (걸리면 글·카드 삭제)
  FINAL.txt (+ final_diff.txt), 재구성이면 REBUILT.txt(commit, finalize 상태, 원본 위치)
  trust_page.py --root TRUST_ROOT --build BUILD --asof ASOF
  SIDE_FAIL 이 있으면 VERIFY.txt 끝에 한 줄
새 판 검증 실패 + 게시본 통과 -> BUILD 를 .rejected/ASOF.<시각>.<pid> 로 옮기고 1
바꿔 끼우기(시그널 무시 서브셸, 받은 시그널은 미뤘다가 끝에 128+n):
  DEST 있음: mv DEST -> DEST.replaced.$$ ; mv BUILD -> DEST ; 재구성이면 옛 것을 .archive 로, 아니면 삭제
  DEST 없음: mv BUILD -> DEST
  latest 이동(재구성은 뒤로 돌리지 않음): 옆 링크를 만들고 mv -Tf 로 원자 교체
원장 결말(published/final/rebuilt, payload sha256)
종료: 검증 실패 1 ; 확정 미확인 75 ; 부속만 실패 75 ; 그 밖 0
```

DB 에서 직접 읽는 것은 두 조각의 인라인 파이썬뿐이다 — `supply_demand` 의 `max(date)`(재구성이면 그날 이하)와, 재구성 날 휴장 판별용 `sector_index`·`daily_bars` 의 그날 행 수. 나머지 DB 읽기는 하위 스크립트가 한다.

## 호출 관계

부르는 쪽

- 크론 정본(deploy 폴더의 crontab 파일) — 네 줄 모두 `scripts/cron_run.sh sector-flow-report -- timeout -k 2m 40m …/daily_report.sh`, 확정 두 줄은 `KR_QUANT_FINAL=1`.
- `scripts/rebuild_history.py` — 날마다 `KR_QUANT_ASOF`·`KR_QUANT_REPORTS`·`KR_QUANT_CODE_REV`(·`KR_QUANT_FORCE`·`KR_QUANT_REBUILD_ORIGIN`·`KR_QUANT_TRUST_ROOT`)로 부르고 출력을 날짜별 로그로 받는다.
- 사람 — `KR_QUANT_FORCE=1`, `KR_QUANT_FINAL=1`, `KR_QUANT_ASOF=…` 손 실행(스크립트가 안내 문구로 이 명령을 알려 준다).
- 시험 — `tests/test_daily_report_flow.py`(임시 레포에 복사하고 무거운 단계를 가짜로 바꿔 제어 흐름 전체), `tests/test_rebuild_history.py`(진짜 스크립트로 재구성), `tests/test_ops_ledger.py`(원장 줄·트랩 변수), `tests/test_runbook.py`(알림 문구가 런북에 있는지).

부르는 것

- 셸: `scripts/_env.sh`, `scripts/_ledger.sh`(있으면).
- 파이썬(모두 `uv run --quiet --extra pg`): `scripts/finalize_done.py`, `scripts/completeness_gate.py`, `scripts/sector_flow.py`, `scripts/sector_numbers.py`, `scripts/verify_report.py`(기본·M·X 층), `scripts/sector_map.py`, `scripts/map_card.py`·`scripts/digest.py`(playwright 판 고정, 오프라인), `scripts/trust_page.py`, 인라인 `sectorflow.storage`.
- 도구: `flock`, `timeout`, `find`, `mktemp`, `sed`(GNU 문법), `grep`, `sha256sum`, `git`, `ln`, `mv -T`.

## 불변식·단위·경계

- **한 루트에 한 실행** — `reports/.report.lock` 을 fd 9 로 잡고 자식도 물려받는다. 잠금 안에서는 남은 `.building.*`·`.replaced.*` 가 끊긴 실행의 것이라고 본다.
- **언제나 옆에 짓고 마지막에 옮긴다** — 게시 폴더는 다 지은 판으로만 바뀐다. 중간에 죽으면 EXIT 트랩이 짓던 폴더를 지운다.
- **읽기는 관문이 본 기준일 이하** — 모든 하위 단계에 `--asof "$ASOF"` 를 준다. 관문과 빌드 사이에 다음 거래일 행이 들어와도 섞이지 않는다.
- **표시 파일은 그 폴더의 판을 말한다** — `FINAL.txt`·`REBUILT.txt`·`VERIFY_FAILED.txt`. 검증에 걸린 새 판은 통과한 게시본을 밀어내지 못하고 `.rejected/` 로 간다.
- **확정은 확인한 뒤에만** — `finalize_done.py` 가 0 일 때만 `--final`·`FINAL.txt`. 이미 `FINAL.txt` 가 있는 날은 재시도·강제 재생성도 확정으로 짓는다(잠정으로 내리지 않는다).
- **재구성은 `latest` 를 뒤로 돌리지 않고** 옛 게시본을 지우지 않는다(`.archive/`).
- **관문은 못 끈다** — `KR_QUANT_FORCE` 는 건너뛰기만 끈다.
- 날짜: `TODAY` 는 KST(`TZ=Asia/Seoul`), 비교는 ISO 문자열 사전순. 재구성 창 판정은 `finalize_done.WINDOW_DAYS` 를 KST 오늘에서 뺀다.
- 임시 파일은 리포트 루트(디스크)에, 0600, 하루 지난 것은 쓸어 낸다.
- 부속 단계는 배경으로 띄워 `wait` 한다 — 안쪽 `timeout` 이 자기 프로세스 그룹을 만들어 바깥 TERM 이 닿지 않으므로, 트랩이 직접 넘긴다.

## 오류 처리와 종료 코드

- `set -euo pipefail` — 하위 단계 실패는 그 코드로 즉시 끝나고 EXIT 트랩이 짓던 폴더를 지우며 원장에 `outcome: error` 를 남긴다.
- 첫 DB 읽기 실패만 따로 잡아 이유(꼬리 10줄)를 접속 문자열을 가려 찍고 1 로 끝난다.
- 시그널: HUP·INT·TERM 은 부속 단계를 끊고 128+n 으로 끝난다(EXIT 트랩이 그 코드를 원장에 적는다). 바꿔 끼우기 구간에서는 시그널을 무시하는 서브셸에서 `mv` 를 하고, 그 사이 받은 시그널은 기록했다가 원장 결말을 적은 뒤 그 번호로 끝낸다.
- 부속 산출물 실패는 게시를 막지 않고 끝에서 75 로 알린다. 검증 실패는 게시하되(경고 띠) 1 로 알린다 — 같은 기준일이면 다음 크론이 다시 짓는다.
- 재시도 자체는 없다 — 크론이 같은 명령을 다시 부르는 것이 재시도다.

## 심층 리뷰

1. **[Medium] 끊긴 실행 청소 — `.replaced.N`(그날의 유일한 사본) 되돌리기에도 "하루 지난 것만" 조건이 걸린다.** 청소 `find` 는 `\( -name '*.building.*' -o -name '*.replaced.*' \) -mtime +0` 으로 두 패턴 모두에 나이 조건을 건다. 바꿔 끼우기 서브셸은 시그널은 무시하지만 KILL·OOM 은 막을 수 없고, `set -e` 서브셸 안에서 두 번째 `mv` 가 실패해도(권한·디스크) 끝난다. 그때 `<기준일>` 은 `<기준일>.replaced.N` 으로 옮겨진 채 비고, `latest` 가 끊긴다. 더 나쁘게, 두 번째 `mv` 실패 경로에서는 부모 셸의 EXIT 트랩이 아직 `BUILD` 가 설정된 상태라 다 지은 새 판까지 지운다. 다음 실행은 잠금을 잡았으니 `.replaced.N` 이 고아임을 알지만, 폴더 mtime 은 그 판을 지은 시각이라 같은 날 지은 판이면 하루가 지나기 전까지 되돌리지 않는다. 그 사이 다음 실행은 `<기준일>` 이 없다고 보고 새로 짓는다 — 관문이 막는 날(지난 기준일의 확정 재시도 등)에는 짓지도 못해 그날 폴더 없이 하루를 보낸다. 시험(`test_stale_build_and_replaced_folders_are_swept_under_the_lock`)은 이틀 묵은 고아만 본다. 제안: 잠금을 쥔 뒤의 `.replaced.*` 는 나이와 무관하게 제자리가 비었으면 즉시 되돌린다(`.building.*` 의 나이 조건은 진단용으로 두어도 된다). 바꿔 끼우기 서브셸이 실패로 끝나면 트랩이 `BUILD` 를 지우기 전에 `$OLD` 를 제자리로 되돌리는 복구 한 단계를 둔다.

2. **[Medium] 접속 문자열 가리기가 첫 DB 읽기에만 걸린다.** 스크립트는 "libpq 가 접속 문자열을 되읊을 수 있어 비밀번호 자리는 가린다" 는 전제로 기준일 조회의 stderr 를 임시 파일로 받아 `sed` 로 가린 뒤 꼬리만 보여 준다(시험도 가짜 psycopg2 오류에 비밀번호를 넣어 이를 확인한다). 그러나 재구성 휴장 판별(`OTHER_ROWS`), `completeness_gate.py`, `sector_flow.py`, `verify_report.py --db-check` 의 stderr 는 그대로 흘러 크론 로그로 가고, `scripts/cron_run.sh` 는 그 꼬리 30줄을 알림 웹훅으로 보낸다. 실패 장면: 기준일을 읽은 직후 DB 가 재시작되어 관문이 접속 오류로 죽으면, 같은 전제에 따라 접속 문자열이 담긴 역추적이 외부 알림 채널에 실린다. 제안: DB 를 타는 단계를 모두 같은 가림 필터(예: `2> >(sed -E 's#://[^@ ]*@#://***@#g' >&2)`)로 감싸거나, 더 근본적으로 `scripts/cron_run.sh` 가 알림으로 보내기 전에 꼬리를 한 번 가린다(모든 잡에 적용된다).

3. **[Low] `_bounded` — 끝난 단계의 PID 를 지우지 않는다.** `BOUNDED_PID` 는 `wait` 가 끝난 뒤에도 남는다. 마지막 부속 단계(검증 페이지) 뒤 바꿔 끼우기가 끝나고 `_signal_traps` 를 다시 건 다음 TERM 이 오면 `_bounded_stop` 이 이미 죽은 PID 에 `kill -TERM` 을 보낸다. 그 PID 가 같은 사용자의 다른 프로세스로 재사용됐으면 그 프로세스가 끊긴다. 가능성은 낮다. 제안: `_bounded` 의 `wait` 뒤에 `BOUNDED_PID=""` 를 둔다(종료코드는 지역 변수로 받아 돌려준다).

4. **[Low] 재구성 휴장 판별 조각(`OTHER_ROWS`)의 실패가 이유 없이 끝난다.** 첫 조회와 달리 이 조각은 실패를 잡지 않아 `set -e` 로 파이썬 종료코드와 원문 stderr(가림 없음, 위 2)만 남긴다. 제안: 첫 조회와 같은 틀(임시 파일·가림·안내 문구)로 감싼다.

5. **[Low] `.rejected/`·`.archive/` 가 쌓이기만 한다.** 걸린 판은 진단용으로 두고 "다 보면 지운다" 고 안내하지만, 손으로 지우지 않으면 리포트 한 벌(수 MB)씩 계속 쌓인다. 재구성 아카이브도 같다. 제안: 신선도 점검이 크기·개수를 원장 경고로 알리거나, 일정 기간이 지난 걸린 판을 청소 단계에서 지운다(아카이브는 원본 보존 목적이라 남긴다).

6. **[Low] 검증 실패 경고 띠 — `<header>` 가 없으면 조용히 빠진다.** `sed -i '0,/<header>/s//…/'` 는 GNU sed 문법이고, 템플릿에서 `<header>` 가 사라지면 아무 일도 하지 않는다. 브라우저만 보는 사람이 검증 실패를 모르게 된다. 제안: 치환 뒤 `grep -q VERIFY_FAILED.txt` 로 띠가 들어갔는지 확인하고, 없으면 `VERIFY.txt` 끝과 stderr 에 적는다. 템플릿 쪽 시험이 `<header>` 존재를 못박으면 더 좋다.

7. **[Info] 재구성 rc 75 의 표시** — 재구성에서 확정치를 확인하지 못하면 잠정으로 짓고 75 로 끝난다. `scripts/rebuild_history.py` 는 `REBUILT.txt` 가 있으므로 그날을 "재구성" 상태로 적되 rc 로 문제 건수에 넣는다 — 표에서 상태와 rc 를 함께 봐야 뜻이 맞는다(그쪽 리뷰 참조).

8. **[Info] 결과 목록 출력** — 끝의 `ls -lh | awk '{print $9, $5}'` 는 이름에 공백이 있는 파일을 자른다. 산출물 이름에 공백이 없어 지금은 문제없다.

9. **[Info] 깨끗한 면**
   - 잠금 실패를 0 이 아니라 75 로 알려, 확정 모드가 밀린 날이 조용히 잠정으로 남지 않게 한다.
   - 바꿔 끼우기 구간의 시그널 미루기와 `latest` 의 원자 교체(옆 링크 + `mv -Tf`)가 크론 timeout 에 폴더가 사라지는 사고를 막는다(시험이 그룹째 TERM 으로 재현한다).
   - 트랩이 읽는 변수(`BUILD`)를 트랩을 걸기 전에 비워, 환경에서 물려받은 값을 지우는 사고를 막는다.
   - 빈 표가 `reports/None` 폴더를 만들지 않게 기준일 꼴을 검사한다.
   - 부속 단계마다 상한·오프라인·판 고정이 있고 실패가 게시를 막지 않되 75 로 드러난다.
   - 원장 JSON 은 이 스크립트가 만든 값(날짜·숫자·열거형·sha)만 싣고 문자열은 `sf_q` 로 감싼다 — 주입 경로가 없다.

## 테스트 커버리지

`tests/test_daily_report_flow.py` 가 제어 흐름을 넓게 덮는다(임시 레포, 가짜 uv·무거운 단계, 진짜 관문·확정 판정·셸).

- 수집 미완: 오늘 75·`latest` 유지, 지난 날 1, `cron_run.sh` 를 거쳐 오류 알림, 다음 실행이 다시 짓기, 미완 안내 문구(오늘·지난 날).
- 건너뛰기·강제: 재실행 건너뛰기, 강제 재생성도 관문은 못 끈다, 지난 날 건너뛰기 안내.
- 검증: 실패 게시·알림·재시도, HTML 경고 띠, 새 판 실패 시 통과 게시본 유지(잠정·확정·재구성 각각), 기준일 묶기(`--asof` 전달).
- DB·환경: 빈 표, 빈 DB, 접속 실패 이유와 비밀번호 가림(첫 조회), 접속 정보 없음, uv 없음, `/tmp` 사용 불가.
- 확정 모드: 확정 다시 짓기·이미 확정 건너뛰기, 미확인 75(잠정 유지·잠정으로 짓기), 태스크 누락, 기준일 전 실행 불인정, 확정 재시도가 잠정으로 내리지 않음, 겹친 실행 75.
- 재구성: 확정 의미·원본 보존·`latest` 유지·이어서 돌기·휴장 3, 관문이 재구성 기준일을 봄, 미확인 잠정, 수집 공백 1, 창 밖 unverified, 전체 sha.
- 부속: 검증 페이지(폴더 안·표시 파일 뒤·실패 75), 다이제스트(기본 켜짐·실패·X 층·끄기), 지도(짓기·실패·M 층·카드).
- 운영: 부속 단계 중 크론 timeout(트랩·원장 rc 143·자식 정리), 바꿔 끼우기 중 그룹 TERM(폴더·`latest` 보존, 원장 published/143), 끊긴 실행 폴더 청소(하루 지난 것만, 고아 `.replaced` 되돌림), 저녁 재시도의 늦은 수집, 오래된 `.asof_err` 청소.
- `tests/test_rebuild_history.py` 가 진짜 스크립트로 재구성 순서·휴장·관문 막힘을 본다.

빈 곳

- 하루가 안 된 고아 `.replaced`(심층 리뷰 1)와 두 번째 `mv` 실패 경로를 보는 시험이 없다.
- 첫 조회 밖 DB 단계의 접속 문자열 가림(2)과 `OTHER_ROWS` 실패 문구(4)를 보는 시험이 없다.
- `BOUNDED_PID` 재사용(3), `<header>` 없는 템플릿(6)이 비어 있다.

## 개선 제안

1. 잠금 안에서는 고아 `.replaced.*` 를 나이와 무관하게 되돌리고, 바꿔 끼우기 실패 시 옛 판을 제자리로 돌리는 복구를 둔다. 시험 둘을 붙인다.
2. 알림으로 나가는 모든 꼬리에서 접속 문자열을 가린다(`scripts/cron_run.sh` 한 곳 또는 DB 단계 전부).
3. `_bounded` 뒤 `BOUNDED_PID` 를 비운다.
4. `OTHER_ROWS` 조각을 첫 조회와 같은 오류 틀로 감싼다.
5. `.rejected/` 보존 기한을 정하고 점검·청소에 넣는다.
6. 경고 띠 삽입을 확인하고, 실패하면 드러낸다.

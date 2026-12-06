# 타입 있는 설정과 입출력 스키마 — 설계

*2026-12-07 · PR 7(`refactor/typed-configs-and-schemas`, 바탕 `refactor/type-hints-and-docstrings`) · 끝 기준: 아래 §4 불변식을
지키며 `src/sectorflow/settings.py`·`src/sectorflow/schema.py`·공유 상수가 서고, 검사(`tests/test_settings.py`·`tests/test_schema.py`)와
변이가 CI 에서 초록이다.*

## 0. 한 줄

환경변수 해석은 흩어진 `os.environ.get(...)` 대신 **frozen dataclass 하나**가 정하고, `payload.json` 의 모양은 **`TypedDict`** 로
못 박고, 여러 모듈이 따로 적던 길이·문턱은 **`sectorflow.basis` 한 곳**에서 가져온다. 리포트 바이트·종료코드·기본값·환경변수를
읽는 순간은 하나도 바뀌지 않는다.

## 1. 목표 · 비목표

**목표**
1. 파이썬이 읽는 운영 변수(`KR_QUANT_*`, BYO 의 `SECTORFLOW_*_FILE`)의 이름·해석·기본을 한 파일에서 읽을 수 있다.
2. `payload.json` 최상위와 `today` 블록에 어떤 키가 늘 있고 어떤 키가 조건부인지가 코드로 적히고, 생산자와 어긋나면 검사가 빨개진다.
3. 같은 값을 따로 적던 상수(얇은 섹터 10종목, 되돌아보기 260일, 기본 거래일 260일)가 한 값을 import 한다.

**비목표**
- 실행 중 검증(pydantic·`__post_init__` 검사). 생산 경로에 검사를 더하면 그 자체가 동작 변경이다 — 지금 검증은 검증기(`scripts/verify_report.py`)가 한다.
- 새 의존성. pydantic 을 들이면 `uv lock` 으로 잠금 파일을 다시 지어야 하고(로컬 연산 금지 규칙), 공개 설치본(wheel)의 의존성이 는다.
  화면(`sw-flow`)은 표준 라이브러리만 쓴다는 약속(`ARCHITECTURE.md` §1)과도 맞지 않는다. 표준 라이브러리 `dataclasses`·`typing.TypedDict` 로 충분하다.
- 스크린샷 감시 경로(`src/sectorflow/tui/`, `src/sectorflow/demo.py`, `src/sectorflow/flowmap.py`, `src/sectorflow/caption.py`,
  `scripts/templates/` 등) 수정. 그 안의 환경 읽기·상수 사본은 그대로 두고 아래 §5.3 에 적는다.

## 2. 인벤토리

### 2.1 파이썬의 환경변수 읽기 (`src/`, `scripts/*.py`)

| 변수 | 읽던 곳(해석) | 같이 읽는 셸 | 이번 |
|---|---|---|---|
| `KR_QUANT_DB` | `storage.db_default`(`get() or 로컬 sqlite`), `scripts/sector_flow.py` `--db`(`get() or db_default()`), `scripts/freshness_check.py`(`a.db or get() or db_default()` 두 곳), `collect/equiv.py` `--dsn`·`scripts/sector_numbers.py` `--db`(`get(k, "")`), `scripts/verify_report.py` `--db`(`get()`) | `scripts/_env.sh`(있는지), `scripts/daily_report.sh` 인라인 파이썬 | 옮김(검증기 제외) |
| `KR_QUANT_REPORTS` | `scripts/ops_ledger.py`·`scripts/freshness_check.py` `--root`(`get() or <저장소>/reports`) | `scripts/daily_report.sh` | `ops_ledger` 만 |
| `KR_QUANT_AIRFLOW_LOGS` | `scripts/finalize_done.py` `--logs`(`get(k, DEFAULT_LOGS)` — **빈 값 유지**) | — | 옮김 |
| `KR_QUANT_CODE_REV` | `scripts/rebuild_history.py`(`get() or "?"`, git 이 없을 때만) | `scripts/daily_report.sh` | 옮김 |
| `KR_QUANT_KRX_TRUTH` | `scripts/sector_flow.py`·`scripts/krx_truth.py`(`== "1"`) | — | 옮김 |
| `KR_QUANT_KRX_TRUTH_SOURCE` | `scripts/krx_truth.py`(`get() or "naver"`) | — | 옮김 |
| `SECTORFLOW_ENV_FILE`·`SECTORFLOW_BUSY_FILE` | `collect/run.py` `--env-file`·`--busy-file`(`get()`) | — | 옮김 |
| `ALERT_WEBHOOK_URL`·`HEARTBEAT_URL`·`SECTOR_FLOW_HEARTBEAT_ONLY`·`SECTOR_FLOW_ALERT` | `scripts/freshness_check.py` `alert_value`·`cron_env`(크론 사본 표지 → 환경 → `.env` 줄) | quant-airflow `alert.sh`, `scripts/cron_run.sh` | 안 옮김 §5.2 |
| 증권사 키(`KIWOOM_APP_KEY` 등)·`DART_API_KEY` | `collect/auth.py`(이름을 인자로 받아 읽는다) | — | 안 옮김 §5.2 |
| `SECTOR_FLOW_MEM_LIMIT_MB`·`SECTOR_FLOW_TREE_*` | `scripts/memcap.py` | CI 워크플로 | 안 옮김 §5.2 |
| `VERIFY_MERGE_BASELINE`, `SF_CHROMIUM`, `PLAYWRIGHT_BROWSERS_PATH`, `FFMPEG` | `scripts/verify_merge.py`, `scripts/web_smoke.py`, `scripts/digest.py`, `scripts/map_video.py` | — | 안 옮김 §5.2 |
| `NO_COLOR`·`ESCDELAY`·`KQ_AMBIGUOUS_WIDE`·`XDG_CACHE_HOME` | 화면·데모 | — | 감시 경로 §5.3 |

환경을 **복사해 자식에게 넘기는** 자리(`scripts/rebuild_history.py`·`scripts/verify_merge.py`·`scripts/rehearse_merge.py`·
`scripts/demo_shots.py`·`scripts/mutation_sample.py`·`scripts/krx_truth.py` CLI)는 읽기가 아니라 대상이 아니다.

셸만 읽는 변수(`KR_QUANT_REPORT_DAYS`·`KR_QUANT_FORCE`·`KR_QUANT_FINAL`·`KR_QUANT_ASOF`·`KR_QUANT_REBUILD_ORIGIN`·`KR_QUANT_TRUST_ROOT`·
`KR_QUANT_DIGEST`·`*_TIMEOUT`·`KR_QUANT_UV`·`SF_LEDGER_MAX_BYTES`·`SECTOR_FLOW_HOST/PORT`·`SECTOR_FLOW_KILL_STREAK`)는 파이썬
설정이 아니다. 기본값은 `${X:-기본}` 그대로 두고 표만 `ARCHITECTURE.md` §4.4 에 있다.

### 2.2 이름 없는 도메인 숫자·겹친 상수

| 값 | 있던 곳 | 판단 |
|---|---|---|
| 얇은 섹터 10종목 | `summary.MIN_MEMBERS`, `sector_flow.STREAK_MIN_MEMBERS`, `sector_numbers.MIN_NAMES`, 검증기 `A3_MIN_NAMES`, 화면 `flow_view.THIN_MIN`, 웹 `const THIN_MIN` | 앞 셋 → `basis.THIN_MIN_MEMBERS`. 검증기·화면·웹은 사본 유지 + 대조 검사 |
| 1년 되돌아보기 260일 | `sector_flow.TODAY_LOOKBACK`, `sector_numbers.PCT_LOOKBACK`, 검증기 `VT_LOOKBACK`·`A3_PCT_LOOKBACK` | 앞 둘 → `basis.LOOKBACK_DAYS`. 검증기는 사본 유지 + 대조 |
| 기본 거래일 260일 | `sector_flow.DEFAULT_DAYS`, `byo.DEFAULT_DAYS`, `sector_numbers` `--days default=260`, 셸 `KR_QUANT_REPORT_DAYS:-260` | 파이썬 셋 → `basis.REPORT_DAYS`. 셸은 사본 유지 + 대조 |
| 원 → 억원 `1e8` | `sector_flow.EOK`, `krx_truth.EOK`(독립 사본), `collect/equiv.py` 맨 숫자 두 곳, 검증기 맨 숫자 여럿 | `equiv` 에 `EOK` 이름만 붙인다. 검증기는 그대로(§5.2) |
| 백만원 → 원 `1e6` | `sector_flow.approx_gap`(주석·변이 앵커 있음), 검증기 | 그대로 — 주석이 단위를 적었고 변이가 그 줄을 지킨다 |
| 시간 상한 | `storage.PG_*`, `completeness_gate.STATEMENT_TIMEOUT`, `freshness_check.PROBE_TIMEOUT` 등 | 이미 이름이 있다. `freshness_check` 의 `timeout=20`·`'15s'` 는 감시 스크립트라 손대지 않는다 |

1년 되돌아보기와 기본 거래일은 지금 같은 260 이지만 뜻이 달라 이름을 둘로 둔다(페이로드를 길게 지어도 백분위 창은 1년이다).

### 2.3 입출력 구조

| 구조 | 생산자 | 이번 |
|---|---|---|
| `payload.json` 최상위 | `sector_flow.build_payload`(늘) + `main`(확정·재구성·대조) + 데모 `_stamp`(`demo`) | `Payload` |
| `payload.json` `today` | `today_block`·`streak_block`·`day_change_block`·`concentration_block` + `market_context` + `krx_truth.attach` | `TodayBlock`·`MarketToday(Full)`·`RecentBlock` |
| 수급만 페이로드 | `build_flows_payload`(`FLOWS_ONLY_KEYS`) | `FlowsOnlyPayload` |
| `final_diff.json`·`krx_truth.json`·`digest.json` | 확정 비교·네이버 대조·다이제스트 | 나중(§5.1) |
| `reports/events.jsonl` | `scripts/_ledger.sh`·`scripts/ops_ledger.py` | 나중(§5.1) — 셸이 쓰는 줄이라 스키마가 두 언어에 걸친다 |

## 3. 설계

### 3.1 `src/sectorflow/settings.py`

- `ReportSettings`(`db`·`reports`·`airflow_logs`·`code_rev`·`krx_truth`·`krx_truth_source`)와 `CollectSettings`(`env_file`·`busy_file`),
  둘 다 `@dataclass(frozen=True)`. 읽은 순간의 값이라 고칠 수 없다.
- `from_env(environ: Mapping[str, str] | None = None)` — `None` 이면 **부르는 순간의** `os.environ`. 기본 인자에 `os.environ` 을
  박지 않는 이유: 정의 시점의 객체를 붙잡아 두면 누가 `os.environ` 을 갈아 끼웠을 때 옛 객체를 읽는다. 명시한 mapping 은
  검사와 `krx_truth.attach(env=…)` 가 쓴다.
- **경로·문자열은 날것(`str | None`)** 이다. 호출부마다 기본이 다르고(`or ""`·`or 로컬 sqlite`·`or <저장소>/reports`), 그 기본이
  저장소 위치에 달려 있어 이 모듈이 알 수 없다. `KR_QUANT_AIRFLOW_LOGS` 는 빈 값을 '정의 안 됨' 과 달리 다룬다(`get(k, 기본)`) —
  날것이라야 그 구분이 남는다. 켜고 끄는 값(`krx_truth`: 정확히 `"1"`)과 저장소와 무관한 기본(`krx_truth_source`: `naver`)만 여기서 정한다.
- `db` 는 `repr=False` — 접속 문자열에 암호가 든다. 설정을 찍어도 새지 않는다.
- import 할 때 아무것도 읽지 않는다. 모듈 수준 상수는 `DEFAULT_KRX_TRUTH_SOURCE` 하나다.

### 3.2 `src/sectorflow/schema.py`

- `TypedDict` 를 필수/선택 두 단으로 짠다: `_PayloadRequired`(`build_payload` 가 늘 싣는 키) → `Payload(total=False)`(조건부 키).
  `NotRequired` 대신 `total=False` 하위 클래스를 쓰는 이유: `from __future__ import annotations` 와 섞이면 3.11 에서 `NotRequired`
  판정이 문자열 주석을 못 읽는다. 이 꼴은 버전과 무관하게 `__required_keys__`·`__optional_keys__` 가 맞다.
- 수급만 페이로드와 전체 페이로드가 같이 싣는 몫은 `_FlowCore` 로 묶는다.
- 깊은 칸(섹터 × 주체 배열의 안쪽, 종목 창 집계, 연속·들고 남 블록)은 `dict[str, Any]` 로 둔다 — 정의의 정본은 `docs/formulas.md`.
- **주석 전용.** 생산 경로에 실행 검증을 넣지 않는다. 대신 `tests/test_schema.py` 가 합성 종목 표로 `build_payload` 를 돌려 필수
  키가 정확히 같은지, `main`·`market_context`·데모·`krx_truth` 가 붙이는 키가 스키마에 있는지 본다. 생산자가 키를 더하거나 빼면 빨개진다.
- 주석을 다는 곳: `sector_flow` 의 `build_payload`·`build_flows_payload`·`today_block` 반환, `market_context`·`_attach_krx_truth`·
  `change_block`·`final_diff_block`·`revision_stats`·`final_diff_text` 의 페이로드 인자, `sector_numbers.load_payload` 반환.
  `today` 가 아직 없는 페이로드를 받는 함수(`_mkeys`·`today_block` 의 `P` 등)는 `dict[str, Any]` 로 둔다 — `Payload` 라고 쓰면 거짓이다.

### 3.3 공유 상수 — `sectorflow.basis`

`REPORT_DAYS`·`LOOKBACK_DAYS`·`THIN_MIN_MEMBERS` 를 `basis` 에 두고, 옛 이름(`DEFAULT_DAYS`·`TODAY_LOOKBACK`·`PCT_LOOKBACK`·
`STREAK_MIN_MEMBERS`·`MIN_NAMES`·`MIN_MEMBERS`)은 그 값을 가리키는 별칭으로 남긴다 — 문서 인용·변이 앵커·검사가 그 이름을 쓴다.
`basis` 는 이미 `PCT_HI`·`PCT_LO` 를 "한 곳" 으로 두는 모듈이고 내부 의존이 없다. `src/` 는 `scripts/` 를 import 하지 않으므로 정본은 `src` 쪽이어야 한다.

**일부러 남기는 사본**과 그 대조(`tests/test_settings.py::test_shared_lengths_and_thresholds_have_one_value_everywhere`):
검증기(`VT_LOOKBACK`·`A3_PCT_LOOKBACK`·`A3_MIN_NAMES` — 생산자 상수를 읽지 않는 것이 검증의 뜻이다), 화면 `flow_view.THIN_MIN`
(감시 경로), 셸 `KR_QUANT_REPORT_DAYS:-260`. 웹 `const THIN_MIN` 은 기존 `tests/test_viewer_page.py` 가 화면과 대조한다.

## 4. 불변식

1. **리포트 바이트 동일.** 모든 상수는 같은 값(260·260·10·`1e8`)을 이름으로 가리킬 뿐이다. 스키마는 주석이라 실행에 닿지 않는다.
   `json.dumps` 에 들어가는 값·키·순서가 그대로다.
2. **기본값·해석 동일.** 호출부별로:
   - `storage.db_default`: `get() or 경로` → `from_env().db or 경로` — 같은 식.
   - `sector_flow` `--db`: `get() or db_default()` → `db_default()` — `db_default` 가 이미 `get() or 경로` 라 값이 같다.
   - `freshness_check` 두 곳: `a.db or get() or str(db_default())` → `a.db or db_default()` — 같은 이유. 둘 다 원래 `try` 안이라 실패 처리도 같다.
   - `equiv` `--dsn`·`sector_numbers` `--db`: `get(k, "")` → `from_env().db or ""` — 정의 안 됨·빈 값 모두 `""`.
   - `finalize_done` `--logs`: `get(k, DEFAULT_LOGS)` → `DEFAULT_LOGS if logs is None else logs` — 빈 값은 빈 값.
   - `rebuild_history`: `get() or "?"` → `from_env().code_rev or "?"`. `ops_ledger` `--root`: `get() or …` → `from_env().reports or …`.
   - `KR_QUANT_KRX_TRUTH`: `== "1"` 그대로. `KR_QUANT_KRX_TRUTH_SOURCE`: `get() or "naver"` 그대로.
   - `collect/run.py`: `get()` 두 번 → `CollectSettings.from_env()` 한 번 뒤 두 필드.
   - `sector_numbers` `--days`·`byo` `DEFAULT_DAYS`: `260` → `REPORT_DAYS`(260). 도움말 글자도 같다.
3. **읽는 순간 동일.** 모든 `from_env()` 는 옛 `os.environ.get` 이 있던 그 줄(argparse 기본값을 정하는 줄, 함수 안)에서 부른다.
   모듈 수준에서 읽거나 캐시하지 않는다 — 검사들이 import 뒤에 `monkeypatch.setenv` 를 한다. 차이 둘은 같은 함수 호출 안이다:
   `collect/run.py` 는 두 변수를 `ArgumentParser` 를 만든 바로 뒤 한 번에 읽고(옛: 두 `add_argument` 줄), `krx_truth._attach` 는
   `KR_QUANT_KRX_TRUTH_SOURCE` 를 스위치와 같이 함수 머리에서 읽는다(옛: 받기 직전). 그 사이에 환경을 바꾸는 코드가 없다.
4. **종료코드 동일.** 정상 설치(`uv run`, wheel)에서는 `sectorflow` 가 늘 import 된다 — `daily_report.sh` 가 `finalize_done.py` 를
   부르기 전에 이미 인라인 파이썬으로 `sectorflow.storage` 를 import 한다. 표준 라이브러리만 쓰던 스크립트(`finalize_done`·
   `rebuild_history`·`ops_ledger`)는 `main`/해당 함수 안에서만 `sectorflow.settings` 를 import 해 모듈 머리는 그대로다.
   **`freshness_check` 의 `--root` 는 옮기지 않았다** — 20:30 감시는 패키지가 깨진 날에도 알림 통로까지 봐야 하므로 `main` 머리에
   새 import 를 두지 않는다(DB 줄은 원래 `try` 안이라 `db_default()` 로 줄였다).
5. **문서 인용 줄 고정.** `docs/formulas.md` 가 인용하는 `scripts/sector_flow.py`·`scripts/sector_numbers.py`·`src/sectorflow/storage.py`
   에서는 줄 수가 늘거나 줄지 않게 바꿨다(새 import 한 줄마다 같은 파일 머리에서 한 줄을 합쳤다). 인용 기호는 그대로 그 줄에 있다.

## 5. 지금 옮긴 것 · 나중 · 범위 밖

### 5.1 나중

- `final_diff.json`·`krx_truth.json`·`digest.json`·`events.jsonl` 의 `TypedDict`. `events.jsonl` 은 셸(`scripts/_ledger.sh`)도 쓰므로
  스키마를 셸 쪽 검사와 같이 설계한다.
- `scripts/daily_report.sh` 인라인 파이썬의 `os.environ.get("KR_QUANT_DB") or db_default()` → `db_default()` — 셸 파일이고 값은 이미 같다.
- 페이로드 소비자(`scripts/sector_numbers.py` 안쪽 함수, `scripts/digest.py`, `scripts/trust_page.py`, `src/sectorflow/summary.py`)의
  `P: dict[str, Any]` 를 `Payload` 로 — 이번엔 생산자와 그 바로 옆만 했다.
- 타입 검사기(mypy·pyright)를 CI 에 붙이면 주석이 실제로 검사된다. 그 전까지 스키마를 지키는 것은 `tests/test_schema.py` 다.

### 5.2 범위 밖(의도)

- **증권사 키·DART 키**(`collect/auth.py`): 비밀 값이라 쓰는 자리에서 읽고 객체에 담지 않는다. 이름도 증권사 등록부가 인자로 준다.
- **알림 통로**(`freshness_check.alert_value`·`cron_env`): quant-airflow `alert.sh` 의 해석(크론 사본 표지, 정의된 빈 값, `.env` 줄의
  따옴표 떼기)을 그대로 흉내 내는 코드다. 환경만 보는 설정 객체로 옮기면 그 흉내가 갈라진다.
- **메모리 상한**(`scripts/memcap.py`): pytest 가 패키지를 읽기 전에 도는 하네스다.
- **검증기**(`scripts/verify_report.py` `--db`, `VT_*`·`A3_*`, 맨 `1e8`): 생산자 코드를 import 하지 않는 것이 검증기의 뜻이다.
- **도구 경로**(`SF_CHROMIUM`·`PLAYWRIGHT_BROWSERS_PATH`·`FFMPEG`·`VERIFY_MERGE_BASELINE`): 개발 도구라 운영 설정이 아니다.

### 5.3 스크린샷 감시 경로(손대지 않음)

`src/sectorflow/tui/flow_app.py`·`ledger_app.py`(`NO_COLOR`·`ESCDELAY`), `src/sectorflow/tui/flow_view.py`(`KQ_AMBIGUOUS_WIDE`, `THIN_MIN`),
`src/sectorflow/demo.py`(`XDG_CACHE_HOME`, 생성기 환경에서 `KR_QUANT_DB` 빼기), `scripts/map_video.py`(`FFMPEG`·`PLAYWRIGHT_BROWSERS_PATH`),
`scripts/templates/sector_flow.html`(`const THIN_MIN`). 고치면 그림을 다시 찍어야 한다(`docs/SCREENSHOTS.md`). 값 대조는 검사가 한다.

## 6. 이행 순서

1. `settings.py`·`schema.py`·`basis` 공유 상수를 더한다(아무도 안 쓰면 동작 무변).
2. `src/` 호출부(`storage`·`collect/equiv`·`collect/run`)를 옮긴다.
3. 패키지를 이미 import 하는 스크립트(`sector_flow`·`sector_numbers`·`krx_truth`)를 옮긴다.
4. 표준 라이브러리만 쓰던 스크립트(`finalize_done`·`rebuild_history`·`ops_ledger`)는 함수 안 import 로 옮긴다.
5. 옮긴 줄에 걸린 변이 앵커(`tests/mutations.toml`)와 `docs/formulas.md` 의 상수 표기를 고치고, `ARCHITECTURE.md` §4.4 가 이 파일을 가리키게 한다.
6. 새 검사마다 변이를 단다: 해석 규칙 뒤집기(`== "1"` → `bool`, 빈 값 → `None`, 다른 변수 읽기, `repr` 노출, frozen 해제,
   import 시점 고정), 스키마에서 키 빼기, 공유 상수와 사본 어긋나기.

## 7. 확인

리포트를 로컬에서 다시 짓는 확인은 하지 않았다(이 작업은 로컬 연산 금지 규칙 아래에서 했다). 바이트 동일은 §4.2 의 식 대응으로
보이고, CI 의 기존 검사(`tests/test_payload_today.py`·`tests/test_pipeline_e2e.py`·`tests/test_packaging.py` 의 wheel 리포트 등)와
새 검사가 실제 실행으로 받친다.

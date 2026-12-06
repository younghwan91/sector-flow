# src/sectorflow/storage.py

역할 — kr_quant(TimescaleDB) 또는 로컬·BYO sqlite 를 여는 **읽기 정문**이다. 접속(`connect`)과 시간 상한, 수급 패널 읽기(`read_supply_demand`)와 그 생존편향 방지 검사, 최근 거래일(`recent_dates`), 그리고 리포트 전체의 시총 정의(`market_cap_asof_bulk` — 원 종가 × 그 시점 상장주식수, 스냅샷 뒤 분할·병합·감자 보정)와 권리락 표지(`rights_pending`)를 담는다. swing-it 의 같은 모듈에서 복사한 **독립 사본**이며 공유 라이브러리로 묶지 않는 것이 의도다(원본이 고쳐져도 여기로 오지 않는다). 스키마(`SCHEMA`)는 시험·BYO 용 sqlite 에만 쓰이고, 운영 DB 의 스키마는 quant-airflow 소관이다.

## 공개 인터페이스

### 상수

- `INVESTOR_COLUMNS: dict[str, str]` — `supply_demand` 의 주체 칸 11개 → 키움 ka10059 필드 이름. 순서가 sqlite 삽입 칸 순서다.
- `SCHEMA: str` — sqlite DDL(`stocks`·`supply_demand`·`daily_bars`·`sector_index`·`shares_outstanding_history`·`daily_bars_raw`·`daily_bars_adjusted`·`corporate_actions`, 인덱스 포함).
- `PG_CONNECT_TIMEOUT_S = 10` — Postgres 접속 대기 상한(초).
- `PG_STATEMENT_TIMEOUT_MS = 600000` — Postgres 세션 문장 상한(10분).
- `SUPPLY_TABLE = "supply_demand"`, `INSTITUTION_DETAIL_COLS`(기관 세부 7종), `NAVER_SUPPLY_COLS`(네이버 폐지 백필이 채우는 칸), `KIWOOM_ONLY_SUPPLY_COLS`(`individual`·`etc_corp`·기관 세부).
- `SHARE_EVENTS = 8 | 16 | 64` — 주식수를 다시 세는 수정주가 이벤트(분할·병합·감자). 권리락(256)은 넣지 않는다.
- `RIGHTS_PENDING_RT = -10.0`, `RIGHTS_PENDING_DAYS = 100`, `RIGHTS_CAUGHT_UP = 1.05` — 권리락 표지 문턱.

### 함수

- `db_default() -> str` — 환경 `KR_QUANT_DB`, 없으면 `default_db_path()` 문자열. `.env` 를 스스로 읽지 않는다.
- `default_db_path() -> Path` — `<저장소>/data/sector_flow.db`.
- `connect(db_path=None) -> 연결` — `postgresql://`·`postgres://` 로 시작하면 psycopg2(접속 10초, 세션 `statement_timeout` 10분), 아니면 sqlite 파일(폴더를 만들고 `init_db` 로 스키마 적용, `sqlite3.Row`).
- `init_db(con)` — sqlite 에 `SCHEMA` 적용.
- `_is_pg(con) -> bool` — sqlite 연결이 아니면 참(플레이스홀더 `%s`·`?` 선택에 쓴다). 밑줄이지만 여러 스크립트가 import 한다.
- `read_supply_demand(con, *, cols=None, start=None, end=None, sources=None, require_delisted=True, allow_individual_survivorship=False) -> DataFrame` — 수급 패널.
- `recent_dates(con, n, asof=None) -> list[str]` — 모든 소스의 날짜에서 최근 `n` 거래일(오름차순).
- `_assert_supply_has_delisted(con, df, *, start, end)` — 구간 안에 수급이 있는 폐지 종목이 결과에도 있는지.
- `rights_pending(con, codes, asof) -> {code: {"date", "rt"}}` — 큰 권리락 뒤 신주가 아직 상장주식수에 안 들어온 종목.
- `market_cap_asof_bulk(con, df) -> Series` — `(code, date)` 여럿의 그날 시총(원).

## 데이터 흐름

### `connect`

```
db_path 문자열이 postgresql:// 또는 postgres:// 로 시작?
  예  -> psycopg2.connect(dsn, connect_timeout=10)
         SET statement_timeout = 600000 ; commit
         -> 연결(자동 커밋 꺼짐)
  아니오 -> Path(db_path) 또는 default_db_path()
         -> 부모 폴더 mkdir -> sqlite3.connect -> row_factory = Row
         -> init_db(SCHEMA, CREATE TABLE IF NOT EXISTS) -> 연결
```

### `read_supply_demand`

1. 요청 칸(`cols`, 기본 `code`·`date`·`individual`·`foreign_`·`institution`) 중 키움 전용 칸이 있고 `require_delisted` 가 참이며 `allow_individual_survivorship` 가 거짓이면 `AssertionError`.
2. `SELECT <칸> FROM supply_demand [WHERE date >= ? AND date <= ? AND source IN (...)]` — 칸 이름은 호출자가 준 튜플을 그대로 잇고, 값은 바인딩한다.
3. `require_delisted` 면 `_assert_supply_has_delisted` — 같은 구간의 `source = 'naver'` 코드가 하나라도 결과에 있어야 한다.
4. 반환: pandas DataFrame(날짜는 드라이버가 준 형식 — Postgres 는 `date` 객체, sqlite 는 문자열).

### `market_cap_asof_bulk(con, df)` — 그날 시총(원)

```
입력 df: code, date(문자열 또는 tz 없는 날짜)
  |
  v
wanted = ISO 날짜 꼴(YYYY-MM-DD) 문자열만, 정렬
가격 1순위: supply_demand.close (source='kiwoom', code IN, date IN) -> |close|
가격 2순위: daily_bars_raw.close (같은 조건)                        -> |close|
주식수:     shares_outstanding_history (code IN, date <= 가장 늦은 wanted)
이벤트:     corporate_actions          (code IN, date <= 가장 늦은 wanted)
  |
  v
px = 1순위, 없거나 <= 0 이면 2순위
merge_asof(by=code, backward): 각 (code, date) 에 그 날 이하 최신 주식수 스냅샷(s_date)
이벤트 = (upd_stkpc_tp & SHARE_EVENTS) != 0, upd_rt 있음, != 0, > -100
C(x) = Σ_{이벤트일 <= x} −ln(1 + upd_rt/100)   (종목별 누적)
factor = exp(C(date) − C(s_date))               (스냅샷 뒤 이벤트만큼 주식수 보정)
shares <= 0 -> NaN
cap = px × shares × factor   (원, df.index 에 맞춘 Series)
```

### `rights_pending(con, codes, asof)`

1. `corporate_actions` 에서 그 종목들의 `date <= asof` 행 → `upd_stkpc_tp & 256`(권리락)이고 `upd_rt <= −10` 이며 `asof − 이벤트일 <= 100일` 인 것.
2. 그 종목들의 주식수 이력(`date <= asof`, 양수만).
3. 이벤트마다: 이벤트일 전 마지막 주식수가 있고, 이벤트일 이후 마지막 주식수가 없거나 그 1.05배 미만이면 "아직 안 따라옴" → `{date, rt}`(한 종목에 여럿이면 가장 늦은 것).

### 읽는 환경

- `KR_QUANT_DB`(`db_default`). `.env` 는 읽지 않는다 — 셸 쪽(`scripts/_env.sh`)이 불러 준다.

### 쓰는 것

- Postgres 에는 아무것도 쓰지 않는다(세션 `SET` 만).
- sqlite 경로에서는 파일·폴더를 만들고 스키마를 적용한다(`CREATE TABLE IF NOT EXISTS`).

## 호출 관계

부르는 쪽(파일을 읽어 확인한 것)

- `scripts/sector_flow.py` — `connect`·`db_default`·`recent_dates`·`read_supply_demand`(키움 소스·생존편향 감수 명시·폐지 검사 끔)·`market_cap_asof_bulk`·`rights_pending`·`_is_pg`.
- `scripts/completeness_gate.py` — `_is_pg`·`connect`·`db_default`·`market_cap_asof_bulk`·`read_supply_demand`·`recent_dates`.
- `scripts/daily_report.sh` — 셸 안의 파이썬 조각 둘이 `connect`·`db_default`·`_is_pg` 로 기준일(`max(date)`)과 휴장 판별 행 수를 읽는다.
- `tests/test_sector_flow_cap.py` — `connect`·`market_cap_asof_bulk`·`recent_dates`.
- 이 리뷰는 전문 검색 없이 파일을 읽어 확인했다 — 검증기(`scripts/verify_report.py` 의 DB 층)·BYO 수집기·다른 스크립트가 더 부를 수 있다.

부르는 것

- `psycopg2`(선택 의존성, Postgres 일 때만 지연 import), `sqlite3`, pandas·numpy(함수 안에서 지연 import).

## 불변식·단위·경계

- **시총 = 원 종가 × 그 시점 상장주식수**(원). `daily_bars` 는 키움 수정주가라 쓰지 않는다 — 과거가 병합 배수로 부푼다. 가격은 `supply_demand.close` 먼저(기준일 저녁에도 있다), 없으면 `daily_bars_raw`.
- **앞을 보지 않는다** — 주식수·이벤트는 물어본 가장 늦은 날 이하만 읽고, 조인도 모두 backward 다. 그래서 지난 기준일 재구성에서 그 뒤 행이 들어오지 않는다.
- **이벤트 배율** — 분할·병합·감자만. 가격이 `(1 + upd_rt/100)` 배로 바뀐 만큼 주식수는 그 역수로 바뀐다고 본다. `upd_rt <= −100` 은 로그가 정의되지 않아 버린다. 같은 날의 스냅샷과 이벤트는 "스냅샷이 이미 이벤트를 반영했다" 로 본다(backward 조인이 같은 날을 포함하므로).
- **권리락은 값을 고치지 않는다** — 유상·무상이 섞인 가격 배율이라 주식수 배율이 아니고 신주 상장이 늦다. 값은 그대로 두고 `rights_pending` 이 표지만 단다.
- **수급 칸은 수량**이다. 네이버 폐지 백필은 외국인·기관만 있고 나머지는 NULL(0 은 "순매매 없음", NULL 은 "모름").
- **생존편향 검사** — 키움 전용 칸을 쓰면서 폐지 종목을 담으려 하면 시끄럽게 실패한다(`AssertionError`). `assert` 문이 아니라 `raise` 라 `python -O` 에서도 산다.
- **`recent_dates` 는 모든 소스**의 날짜에서 고른다 — 소스를 좁히면 그 소스 행이 없는 날을 건너뛰어 직전 날을 기준일로 착각한다.
- **상한** — Postgres 접속 10초, 문장 10분(세션 SET 후 commit 해야 남는다 — `options=` 로 넘기면 DSN 의 기존 options 를 덮어 쓰지 않는다).
- 결측 — 가격·주식수가 없으면 시총 `NaN`. 주식수 0 이하도 `NaN`. 입력이 비면 빈 Series.

## 오류 처리와 종료 코드

- 라이브러리라 종료코드를 내지 않는다. 예외를 호출자에게 넘긴다.
- `psycopg2.OperationalError` — 접속 실패·10초 초과. 문장 10분 초과는 `QueryCanceled`.
- `AssertionError` — 생존편향 정책 위반(`read_supply_demand`)·폐지 종목 누락(`_assert_supply_has_delisted`).
- `TypeError` — `market_cap_asof_bulk` 에 시간대가 붙은 날짜 칸. 날짜가 아닌 문자열은 `pd.to_datetime` 이 바로 예외를 던진다.
- 재시도는 없다.

## 심층 리뷰

1. **[Medium] `connect` — Postgres 접두가 아닌 모든 문자열을 sqlite 경로로 보고 그 자리에 빈 DB 를 만든다.** 판별은 소문자 `postgresql://`·`postgres://` 두 접두뿐이다. SQLAlchemy 꼴(`postgresql+psycopg2://…`), 대문자 스킴, libpq 키워드 꼴(`host=… dbname=…`), 공백이 앞에 붙은 값, 빈 문자열은 모두 sqlite 로 간다. 그러면 `mkdir`·`sqlite3.connect`·`init_db` 가 그 이름의 파일(빈 문자열이면 `data/sector_flow.db`)을 만들고 빈 표를 깐다. 실패 장면: `.env` 의 `KR_QUANT_DB` 를 SQLAlchemy 꼴로 바꾸면 일일 배치는 접속 오류가 아니라 "기준일이 없다 — supply_demand 가 비었다" 로 끝나고, 현재 폴더에 `postgresql+psycopg2:` 로 시작하는 이상한 파일·폴더가 남는다. 모듈 머리말의 "DB 는 읽기만 한다" 와도 어긋난다(파일을 쓴다). 제안: `"://" in db_path` 인데 지원 접두가 아니면 `ValueError`, 운영 경로(일일 배치·관문)는 sqlite 를 열 때 파일이 이미 있어야 하게(`mode=ro` URI 또는 `exists()` 검사) 하고 스키마 적용은 시험·BYO 가 명시적으로 부른다.

2. **[Low] `connect` — 읽기 전용을 DB 수준에서 걸지 않는다.** Postgres 연결은 자동 커밋이 꺼진 일반 세션이다. 모든 호출자가 SELECT 만 하므로 지금은 문제가 없지만, 실수로 쓰기 SQL 이 들어오면 막을 장치가 없고 배치 내내 트랜잭션이 열린 채("idle in transaction") 남는다. 제안: `con.set_session(readonly=True, autocommit=True)` 로 읽기 전용·자동 커밋을 걸어 쓰기를 서버가 거절하게 하고, `statement_timeout` SET 의 commit 도 필요 없게 한다.

3. **[Low] `market_cap_asof_bulk` — ISO 꼴이 아닌 날짜 문자열은 예외 없이 NaN 이 된다.** `pd.to_datetime(date_strs)` 는 `2026-01-02 00:00:00` 같은 시각 붙은 문자열도 받아들이지만, 가격 조회용 `wanted` 는 `YYYY-MM-DD` 와 정확히 맞는 것만 남긴다. 그 행들은 가격이 없어 시총이 조용히 `NaN` 이다. 지금 호출자는 모두 날짜를 `astype(str)` 로 바꾼 ISO 문자열을 넘기므로 운영에서는 닿지 않는다. 실패 장면: 새 호출자가 시각이 붙은 문자열을 넘기면 시총이 전부 비고, 관문이 "시총 종목수 부족" 으로 리포트를 막는다(원인이 호출자 형식인데 수집 미완처럼 보인다). 제안: 입력을 `pd.to_datetime(...).dt.strftime("%Y-%m-%d")` 로 정규화하거나, ISO 꼴이 아닌 값이 있으면 `ValueError`.

4. **[Low] `market_cap_asof_bulk`·`rights_pending` — 같은 날의 스냅샷과 이벤트 순서를 가정한다.** `_c_at("s_date")` 는 backward 조인이라 이벤트일 = 스냅샷일이면 그 이벤트가 스냅샷에 이미 반영됐다고 본다(보정하지 않는다). 수집기가 그날 주식수를 이벤트 반영 **전** 값으로 찍으면 그 종목의 시총이 이벤트 배율만큼(병합이면 수 배) 어긋난다. `rights_pending` 도 `s >= d` 를 "이후" 로 센다. 코드만으로는 어느 쪽이 맞는지 정할 수 없고 quant-airflow 수집 시점에 달렸다. 제안: 실측 한 건(이벤트일 당일 스냅샷)을 확인해 가정을 주석에 못박고, 시험 픽스처에 같은 날 경우를 넣는다.

5. **[Low] `rights_pending` — 커서를 닫지 않는다.** Postgres 커서를 `with` 없이 만든다(`_assert_supply_has_delisted` 는 `with` 를 쓴다). 연결을 곧 닫으므로 새는 것은 없지만 두 함수의 습관이 다르다.

6. **[Info] `read_supply_demand` — 칸 이름을 문자열로 잇는다.** `cols` 는 호출자 인자이고 그대로 `SELECT` 에 들어간다. 지금 호출자는 모두 상수 튜플이라 주입 위험은 없다. 외부 입력이 들어올 길이 생기면 `INVESTOR_COLUMNS`·알려진 칸 집합으로 거르는 한 줄이 필요하다.

7. **[Info] 정책 위반에 `AssertionError` 를 쓴다** — 호출자가 일반 `except Exception` 으로 잡을 수는 있지만 "프로그래머 오류" 의미가 섞인다. 전용 예외(`SurvivorshipError(ValueError)`)면 의도가 더 분명하다. 동작상 문제는 아니다.

8. **[Info] 바인딩 파라미터 수** — `market_cap_asof_bulk` 는 전 종목 코드와 모든 날짜를 `IN (...)` 파라미터로 넘긴다. 일일 배치 규모(수천 종목 + 수백 날짜)는 Postgres·최근 sqlite(변수 상한 32766)에서 문제없다. 종목이 수만으로 늘면 sqlite 에서 상한에 닿는다.

9. **[Info] 독립 사본** — swing-it 원본과 자동으로 맞춰지지 않는다. 시총 정의를 바꿀 때 양쪽을 같이 본다는 머리말 규칙을 지키는 장치(대조 시험·체크섬)는 이 레포에 없다. 의도된 선택이라 결함은 아니다.

10. **[Info] 깨끗한 면** — 모든 값이 바인딩 파라미터이고 테이블 이름은 모듈 상수다. 접속 상한(10초·10분)이 클라이언트·서버 양쪽에서 매달림을 끊는다. 앞을 보지 않는 조인이 재구성 계약(`tests/test_rebuild_asof.py`)의 바탕이다.

## 테스트 커버리지

- `tests/test_sector_flow_cap.py` — 합성 sqlite 의 엣지(주식수 없음·마지막 0주·미래 주식수만·거래정지·상폐·빈 달)로 `market_cap_asof_bulk` 를 거친 섹터 시총이 옛 경로와 바이트 동일한지.
- `tests/test_pipeline_e2e.py` — 머리말이 적는 함정(10:1 병합 + 늦은 주식수 스냅샷 등)을 DB 에 넣고, 이벤트 배율 누락 변이가 이름 붙은 검사를 빨갛게 만드는지(`tests/mutations.toml`).
- `tests/test_rebuild_asof.py` — 기준일 뒤 주식수·이벤트·원 종가 행이 더 든 DB 에서도 결과가 같은지(앞을 보지 않음).
- `tests/test_completeness_gate.py`·`tests/test_daily_report_flow.py` — `connect`(sqlite)·`recent_dates`·`read_supply_demand`·`market_cap_asof_bulk` 를 관문 경로로 간접 사용.
- 이 리뷰는 전문 검색 없이 확인했다 — `read_supply_demand` 의 정책 예외·`rights_pending` 을 직접 겨누는 시험이 다른 파일에 있을 수 있다.

빈 곳

- `connect` 의 Postgres 경로(상한 SET)·지원하지 않는 접두 처리(심층 리뷰 1)를 보는 시험이 없다.
- ISO 꼴이 아닌 날짜 입력(3)·같은 날 스냅샷·이벤트(4)를 못박은 시험이 없다.

## 개선 제안

1. `connect` 에서 지원하지 않는 스킴을 거절하고, 운영 경로의 sqlite 는 없는 파일을 만들지 않게 한다.
2. Postgres 세션을 읽기 전용·자동 커밋으로 연다.
3. `market_cap_asof_bulk` 입력 날짜를 정규화하거나 형식 오류를 예외로 낸다.
4. 같은 날 스냅샷·이벤트의 순서 가정을 실측으로 확인해 주석과 시험에 남긴다.
5. 커서 관리를 `with` 로 통일한다.

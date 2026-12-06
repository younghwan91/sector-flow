# scripts/completeness_gate.py

역할 — 일일 리포트를 **짓기 전에** 기준일 수집이 충분히 들어왔는지 시장별로 판정하는 관문이다. 리포트와 같은 유니버스(키움 수급 ∩ `stocks`)에서 기준일의 수급 종목수·시총이 잡히는 종목수·조정 종가가 있는 종목수·시총 합을 직전 거래일들의 중앙값과 견주고, 하나라도 문턱(`MIN_COVERAGE`)에 못 미치면 75(나중에 다시)로 끝난다. 판정 끝에 "수집 행 수" 지문 한 줄을 찍어 `scripts/daily_report.sh` 가 게시 폴더의 `GATE.txt` 로 남기고, 그날 저녁 재시도와 20:30 신선도 점검이 그 줄을 다시 재서 게시 뒤 수집이 더 들어왔는지 본다. 통과는 "수집이 끝났다" 가 아니라 "문턱 이상 들어왔다" 는 뜻이다.

## 공개 인터페이스

### CLI (`main(argv=None) -> int`)

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--asof YYYY-MM-DD` | (필수) | 판정할 기준일 |
| `--db` | `storage.db_default()`(환경 `KR_QUANT_DB`, 없으면 저장소 sqlite) | 접속 정보 |
| `--fill-only` | 끔 | 판정 없이 수집 행 수 줄만 찍고 0 으로 끝난다 |

### 상수

- `MIN_COVERAGE = 0.97` — 기준 대비 문턱(포함).
- `BASELINE_DAYS = 5` — 기준(중앙값)에 쓰는 직전 거래일 수.
- `EX_INCOMPLETE = 75` — sysexits 의 EX_TEMPFAIL.
- `STATEMENT_TIMEOUT = "120s"` — 이 스크립트의 Postgres 문장 상한.
- `FILL_MARK = "수집 행 수"` — 지문 줄 머리(셸 `grep` 과 `scripts/freshness_check.py` 가 같은 글로 찾는다).

### 함수

- `read_counts(con, asof) -> dict[시장, dict[날짜, (수급 종목수, 시총 종목수, 시총 합, 조정 종가 종목수)]]` — DB 를 읽는다.
- `evaluate(counts, asof) -> (통과 여부, 판정 줄 목록)` — 순수 함수.
- `fill_line(con, asof) -> str` — `"수집 행 수 <기준일>: 수급 N · 조정 종가 M"`.

## 데이터 흐름

### 읽는 것

| 원천 | 칸 | 조건 |
|---|---|---|
| `supply_demand`(via `storage.recent_dates`) | `date` | 모든 소스의 날짜에서 기준일 이하 최근 `BASELINE_DAYS + 1` 거래일 |
| `supply_demand`(via `storage.read_supply_demand`) | `code`·`date`·`close`·`institution` | 그 구간, `source = 'kiwoom'`, 폐지 종목 검사 끔 |
| `stocks` | `code`·`market` | 전부 |
| `storage.market_cap_asof_bulk` | 원 종가 × 그 시점 상장주식수 | 종목·날짜마다(원) |
| `daily_bars_adjusted` | `code`·`date` | 그 구간, `close > 0` |
| `supply_demand`(지문) | 행 수 | `date = 기준일`, `institution`·`close` 가 NOT NULL, **소스 무관** |
| `daily_bars_adjusted`(지문) | 행 수 | `date = 기준일`, `close > 0` |

### 처리 순서

```
connect(--db)
  |-- --fill-only --> fill_line --> print --> exit 0
  v
read_counts:
  (pg) SET statement_timeout = 120s
  dates = recent_dates(BASELINE_DAYS + 1, asof)
  sd = read_supply_demand(kiwoom, 구간) -> close·institution NULL 행 버림
  inner join stocks(code, market)
  cap = market_cap_asof_bulk -> has_cap = cap > 0
  has_adj = (code, date) in daily_bars_adjusted(close > 0)
  groupby(market, date) -> (n, n_cap, cap_sum, n_adj)
  (stocks 의 시장마다 빈 dict 로 시작 — 행이 하나도 없는 시장도 남는다)
fill = fill_line
con.close()
  v
evaluate(counts, asof): 시장마다
  prior = 기준일 앞 날짜 중 마지막 BASELINE_DAYS 개
  base_n = median(prior 수급 종목수), base_cap = median(prior 시총 종목수)
  FAIL 조건: prior 없음 | n < base_n x 0.97 | n_cap < base_cap x 0.97
            | cap_sum <= 0 | n_adj < n x 0.97
  v
표준 출력: 머리 한 줄, 시장별 [PASS]/[FAIL] 줄, 수집 행 수 줄
종료코드: 통과 0, 미완 75, 그 밖 예외 1
```

### 쓰는 것

- 표준 출력만. 파일을 쓰지 않는다. `scripts/daily_report.sh` 가 이 출력 전체를 `GATE.txt` 로, 미완이면 `INCOMPLETE.txt` 끝에 붙인다.

## 호출 관계

부르는 쪽

- `scripts/daily_report.sh` — 짓기 전 `--asof "$ASOF"`(판정), 저녁 재시도 판단 때 `--asof "$ASOF" --fill-only`(지문만). 75 를 받으면 수집 미완 흐름(`INCOMPLETE.txt`, 오늘이면 75 · 지난 날·재구성이면 1), 그 밖의 0 아닌 값은 관문 오류로 그 코드 그대로 끝난다.
- `scripts/freshness_check.py` — 이 모듈을 import 하지 않고 `FILL_MARK` 를 같은 글로 따로 들고 있다(무거운 import 를 피하려고). 같은 글인지는 `tests/test_freshness_check.py` 가 맞춘다고 그 파일 주석이 적는다.
- `tests/test_completeness_gate.py` — importlib 로 읽어 `evaluate`·`read_counts`·`fill_line`·`main` 을 부른다. `tests/test_daily_report_flow.py`·`tests/test_rebuild_history.py` 는 진짜 관문을 sqlite 로 태운다.

부르는 것

- `sectorflow.storage` — `_is_pg`·`connect`·`db_default`·`market_cap_asof_bulk`·`read_supply_demand`·`recent_dates`.
- pandas(`read_sql_query`), `statistics.median`.

## 불변식·단위·경계

- **유니버스가 리포트와 같다** — 키움 소스 ∩ `stocks` 마스터, 그리고 `close`·`institution` 이 둘 다 있는 행만 센다. 지문(`fill_line`)은 일부러 소스를 가리지 않는다(관문이 아니라 "그 뒤에 무엇이 바뀌었나" 의 지문이라서).
- **기준은 중앙값** — 전 거래일 하나만 보면 이틀 연속 부분 수집이 서로를 통과시킨다. 기준에는 그 시장에 행이 있는 날만 들어가므로, 구간 안에 키움 행이 없는 날(다른 소스만 있는 날)이 있으면 실제 기준 일수가 `BASELINE_DAYS` 보다 적을 수 있다.
- **문턱은 포함** — `n >= base × 0.97` 이면 통과(`<` 로 실패를 가른다). `base` 가 소수(.5)일 수 있다.
- **시총 단위** — 원. 판정은 `cap_sum > 0` 과 시총이 잡힌 종목 **수**만 본다(금액 크기는 보지 않는다).
- **조정 종가 문턱의 분모는 그날 수급 종목수**다(기준 중앙값이 아니다). 그날 수급이 0 이면 이 검사는 건너뛴다 — 그 경우는 앞의 종목수 검사가 잡는다.
- **3·4 원소 호환** — `evaluate` 는 `(n, n_cap, cap_sum)` 세 원소 튜플도 받는다(조정 종가 검사를 건너뛴다). 시험의 픽스처가 이 꼴이다.
- **시장 목록** — `stocks` 에 있는 모든 `market` 값이 판정 대상이다. 행이 한 번도 없는 시장도 빈 dict 로 남아 `FAIL` 이 된다(시험이 이를 못박는다).
- 날짜는 문자열(`YYYY-MM-DD`)로 다룬다. 시간대 처리는 없다.

## 오류 처리와 종료 코드

- 0 = 모든 시장 통과, 75(`EX_INCOMPLETE`) = 한 시장이라도 미완, 그 밖 = 예외(접속 실패·SQL 오류 등, 파이썬 기본 1).
- `counts` 가 비면(`recent_dates` 가 빈 목록) `[FAIL] 시장 목록이 비었다` 로 75 다 — 빈 DB 를 "오류" 가 아니라 "나중에 다시" 로 말한다. 일일 배치는 그 앞에서 기준일을 못 읽으면 1 로 끝나므로 운영 경로에서는 닿지 않는다.
- Postgres 면 세션 `statement_timeout` 을 120초로 다시 건다(`storage.connect` 의 10분보다 좁다). 재시도는 없다 — 다음 크론이 재시도다.
- `main` 은 `try/finally` 로 연결을 닫는다. `--fill-only` 는 판정을 하지 않으므로 늘 0 이다(접속 실패만 1).

## 심층 리뷰

1. **[Medium] `read_counts`·`evaluate` — `stocks` 에 수급이 없는 시장 이름이 하나라도 생기면 모든 리포트가 막힌다.** `read_counts` 는 `stocks` 의 모든 `market` 값을 빈 dict 로 시작하고, `evaluate` 는 그 시장을 "직전 거래일 행이 없어 비교할 수 없다 · 시총 합이 0" 으로 실패시킨다. `tests/test_completeness_gate.py` 의 `test_market_with_no_rows_stays_in_the_counts_as_an_empty_market` 이 이를 일부러 못박았다 — 시장이 통째로 빠진 날을 놓치지 않으려는 선택이다. 대가는 가용성이다. 실패 장면: 벤더 마스터가 새 시장 라벨(키움 수급이 오지 않는 시장·ETF 류 구분 등)을 가진 행을 하나 넣으면 그날부터 매일 18:10·19:10 이 75, 다음날 08:20 이 1 로 끝나고 `latest` 가 멈춘다. `KR_QUANT_FORCE` 로도 관문을 못 끈다. 원인은 판정 줄에 그 시장 이름으로 찍히므로 진단은 쉽지만 고칠 길은 코드뿐이다. 제안: 판정 대상 시장을 "직전 `BASELINE_DAYS` 거래일 중 한 번이라도 행이 있던 시장" 으로 잡고, 기준 구간 내내 행이 없는 시장은 `[SKIP]` 줄로 적는다. 시장이 통째로 빠진 날은 기준에 그 시장이 있으므로 여전히 실패한다.

2. **[Low] `main` — 빈 DB·잘못 가리킨 DB 를 75(경고)로 보고한다.** `--db` 기본값은 `db_default()` 라 `KR_QUANT_DB` 가 비면 저장소 sqlite 경로로 풀리고, `storage.connect` 가 그 파일과 빈 스키마를 만든다. 이때 `recent_dates` 가 비어 `evaluate` 가 "시장 목록이 비었다" 로 75 를 낸다. 실패 장면: 손으로 관문만 돌렸는데 환경을 안 불러왔으면, 접속 정보 문제인데 "수집 미완, 재시도하면 된다" 로 읽힌다. 제안: `counts` 가 비면 1(오류)로 끝내고 "기준일 이하 수급 날짜가 없다 — 접속 정보를 확인하라" 를 찍는다.

3. **[Low] `read_counts` — 기준 일수가 조용히 줄 수 있다.** 날짜는 모든 소스에서 고르지만(`recent_dates` 의 의도) 행은 키움만 센다. 구간 안에 키움 행이 없고 다른 소스 행만 있는 날이 있으면 그 날은 `by_date` 에 없어 `prior` 가 4일 이하가 된다. 중앙값은 여전히 서지만 판정 줄은 "직전 5거래일 중앙값" 이라고 말한다. 제안: `prior` 의 실제 길이를 판정 줄에 적고, 3일 미만이면 경고한다.

4. **[Info] `fill_line` — 소스 무관 지문이라 다른 소스 행이 들어와도 다시 짓는다.** 기준일에 네이버 백필 행이 들어오면 수급 행 수가 바뀌어 저녁 재시도가 리포트를 다시 짓는다. 리포트 숫자는 같으므로 해는 없고 비용(수 분)만 든다. 의도된 넓은 지문으로 보인다.

5. **[Info] SQL** — 테이블·칸 이름은 상수, 값은 바인딩 파라미터, `statement_timeout` 은 모듈 상수 문자열이다. 주입 위험이 없다. `# noqa: S608` 이 붙은 두 줄도 같은 모양이다.

6. **[Info] 성능** — 6거래일 × 전 종목의 시총(`market_cap_asof_bulk`)과 조정 종가 키 집합을 만든다. `has_adj` 를 파이썬 리스트 컴프리헨션으로 만드는데 행 수가 수만이라 문제없다.

7. **[Info] 깨끗한 면** — 판정이 순수 함수(`evaluate`)로 분리돼 DB 없이 시험되고, 판정 줄이 시장 이름과 수치를 함께 적어 알림 본문만으로 원인을 읽을 수 있다. 연결은 `finally` 에서 닫힌다.

## 테스트 커버리지

`tests/test_completeness_gate.py` 가 이 파일 전체를 덮는다.

- 판정(`evaluate`): 온전한 날 통과, 사고 모양(한 시장 거의 비고 시총 0) 실패와 시장 이름 표기, 종목수만 줄어든 경우, 문턱 경계(포함), 실측 최저 수준 통과, 시총 종목수 부족, 시총 합 0, 그날 시장 통째 없음, 부분 수집 이틀 연속, 직전 행 없음.
- DB 경로(`read_counts`, sqlite): 유니버스·판정, 행 하나짜리 날, 키움 아닌 행 제외, NULL 행 제외, 기준일 이하 최근 날짜만, 행이 없는 시장이 빈 dict 로 남는 것, 조정 종가 누락 차단.
- `main`: 종료코드 0·75, `fill_line` 지문(값이 빠진 행을 안 센다)과 `--fill-only` 출력이 판정 출력의 끝줄과 같은 것.
- 배치 배선은 `tests/test_daily_report_flow.py`(미완 → 75·`INCOMPLETE.txt`, 지난 날 → 1, 강제 재생성도 관문은 못 끈다, 저녁 재시도의 지문 비교)가 진짜 관문으로 본다.

빈 곳

- Postgres 경로(`statement_timeout` SET)는 시험되지 않는다(sqlite 만).
- 빈 DB 가 75 로 보고되는 동작(심층 리뷰 2)과 기준 일수가 줄어드는 경우(3)를 못박은 시험이 없다.

## 개선 제안

1. 판정 대상 시장을 기준 구간에 행이 있던 시장으로 좁히고, 나머지는 `[SKIP]` 으로 적는다(시장 통째 누락은 여전히 실패).
2. `counts` 가 비면 75 가 아니라 1 로 끝내 접속·설정 문제를 오류로 알린다.
3. 판정 줄에 실제 기준 일수를 적고, 너무 적으면 경고한다.
4. Postgres 경로의 세션 설정을 덮는 작은 시험(가짜 커서로 실행 문장 확인)을 붙인다.

# src/sectorflow/collect/equiv.py

역할 — BYO 수집 결과가 운영 데이터(kr_quant)와 같은 리포트를 내는지 재는 동등성 시험 도구다. 세 가지 일을 한다. ① `slice`: kr_quant 에서 고른 섹터의 종목 전부와 그 업종지수를 **읽기만** 해 같은 `storage.SCHEMA` 의 sqlite 로 옮긴다 — 리포트 코드(`scripts/sector_flow.py`)에 종목 필터를 넣지 않고 같은 코드 경로로 두 리포트를 만들게 한다. ② `rowdiff`·`compare`: 두 sqlite 의 원 표를 (code, date)로 맞대거나 두 페이로드의 수급·수익률·수치표(`scripts/sector_numbers.py` 의 `build`)를 대조한다. ③ `broker_equiv`(Phase 6b): 다른 증권사 어댑터로 받은 sqlite 를 키움 sqlite 와 맞대 일치 여부·칸 수·최대 상대오차만 낸다 — 실데이터 숫자가 없어 공개 이슈에 붙일 수 있다. 앞의 둘은 `python -m sectorflow.collect.equiv` 로, 셋째는 `sector-flow-collect equiv`(`src/sectorflow/collect/run.py` 의 `cmd_equiv`)로 부른다. 결과 기록은 `docs/byo/phase1-equivalence.md`·`docs/byo/phase3-map.md` 에 있다.

## 공개 인터페이스

상수

| 이름 | 값 | 뜻 |
|---|---|---|
| `INDEX_TOTALS` | `("001", "101")` | 종합지수 코드(조각에 늘 포함) |
| `SD_COLS` | code·date·close·flu_rt·acc_trde_qty·11주체·source | 수급 열 |
| `FLOW_KEYS` | `("indiv","forgn","inst","etc","tv")` | 페이로드 `flows` 의 주체 키 |
| `DETAIL_KEYS` | 기관 세부 6개 | 페이로드 `detail` 키 |
| `WINDOWS` | `(1, 5, 20, 60, 120, 260)` | 창 길이(거래일) |
| `REL_FLOOR_EOK` | 1.0 | 상대오차 분모 하한[억원] |
| `ANY_END_WINDOWS` | `WINDOWS` 와 같다 | 모든 끝날 창 |
| `ALL_MARKETS` | `"전체"` | 시장 합 칸 이름 |
| `BROKER_BAR` | 0.005 | 섹터 합 상대오차 바(0.5%) |
| `BROKER_WINDOWS` | `(5, 20, 60, 120)` | 섹터 합 창 |
| `BROKER_EQUIV_KEYS` | 12개 | `broker_equiv` 출력 키(실데이터 숫자 없음) |

함수

- `slice_kr_quant(dsn, out, sectors, start, end, *, force=False) -> dict` — kr_quant → sqlite 조각. 수급·일봉·조정·무수정·업종지수는 `[start, end]`, 주식수·기업행동은 `end` 이하 전부.
- `rowdiff(a_db, b_db, *, start=None) -> dict` — 표별 a 에만·b 에만·양쪽 행 수, 열별 불일치 행 수·최대 절대차·가장 나쁜 칸·날짜 8개.
- `flows_table(A, B) -> list[dict]` — 시장×섹터×주체: 일별 최대 절대차[억], L1 상대오차, 창별 합의 최대 상대오차.
- `ret_table(A, B, key) -> list[dict]` — 섹터 일별 수익률(`ret`·`iret`)의 최대 차[%p]와 창별 누적 차.
- `ret_any_end(A, B, key="ret", windows=ANY_END_WINDOWS, *, first=None, last=None) -> dict` — 창 길이마다 모든 끝날의 누적 수익률 차 최대값과 그 칸.
- `leaf_diff(a, b, path="", out=None) -> list` — 두 JSON 의 잎을 경로별로 대조.
- `summarize_leaves(diffs) -> list[dict]` — 경로 무리별 개수·최대 절대·상대차.
- `numbers_of(payload) -> dict` — `scripts/sector_numbers.py` 의 `build` 를 동적으로 불러 수치표 값을 만든다.
- `restrict(full, sectors) -> dict` — 전체 페이로드에서 그 섹터 칸만.
- `compare(a, b) -> dict` — 위 대조 전부를 한 결과로.
- `broker_equiv(db, against, broker, *, sectors=None, bar=BROKER_BAR) -> dict` — 증권사 어댑터 대조.
- `main(argv=None) -> int` — `slice`·`rowdiff`·`compare` 서브커맨드.
- 내부: `_val`(Decimal·날짜 정규화), `_frame`(sqlite → DataFrame), `_rel`, `_maxrec`, `_cell_series`, `_group`, `_scripts_dir`, `_sources`.

CLI(`python -m sectorflow.collect.equiv`)

- `slice --dsn(기본 환경변수 KR_QUANT_DB) --sectors "A,B" [--like SQLITE] [--start] [--end] --out SQLITE [--force]` — `--like` 를 주면 그 sqlite 의 수급 날짜 범위를 쓴다.
- `rowdiff A B [--start YYYY-MM-DD]`
- `compare A.json B.json [--full FULL.json] [--out OUT.json]`

## 데이터 흐름

`slice`

```
DSN 확인(postgres:// 또는 postgresql://) -> connect(dsn)   (storage.connect: 접속 10초, statement_timeout 10분)
--out 이 있으면 --force 없이는 SystemExit, 있으면 지우고 open_db(out)
SELECT stocks WHERE sector = ANY(sectors) -> INSERT
copy(supply_demand / daily_bars / daily_bars_adjusted / daily_bars_raw, [start, end])
copy(shares_outstanding_history / corporate_actions, date <= end)
SELECT DISTINCT 업종 코드 (이름이 섹터와 같거나 001/101) -> copy(sector_index, [start, end])
commit -> {표: 행 수, index_codes}
```

`broker_equiv`

```
CAPABILITIES[broker] -> cap
_sources(db) == {broker} 이어야, _sources(against) == {"kiwoom"} 이어야 (아니면 SystemExit)
actors = INVESTOR_COLUMNS 중 cap.actors
cap.venue != 키움 venue -> verdict "판정 불가"(note: 거래소 기준 다름)
a, b = supply_demand(code, date, close, actors) ; meta = against 의 stocks(code, market, sector)
m = a ⋈ b on (code, date) ⋈ meta on code   (sectors 를 주면 그 섹터만)
칸: 주체마다 양쪽 non-null 인 행의 수량 동치 개수
섹터 합: 주체마다 금액[억] = 수량 x |각자 종가| / 1e8
         (market, sector, date) 합 + 마지막 w 날짜 합(w in 5,20,60,120)
         _rel(a, b) (분모 1억 미만 제외) 의 최댓값 = worst
verdict = worst <= 0.005 ? "일치" : "불일치"
```

`compare`: `dates_equal`, 기간, `n_by_sector`, `flows_table`, `ret_table`(ret·iret), `ret_any_end`, 페이로드 잎 요약, 수치표 잎 요약(실패 시 `numbers_error`). `--full` 이면 조각과 전체 유니버스의 같은 섹터 칸을 대조(조각 추출의 검산).

단위: 페이로드의 수급 값은 억원(리포트 단위), `ret`·`iret` 은 %. `broker_equiv` 의 금액은 수량(주) × 원 종가(원) / 1e8 = 억원이다.

출력: stdout JSON(`compare` 는 앞 20,000자만 — 전체는 `--out`), 조각 sqlite 파일. `broker_equiv` 의 결과는 `run.cmd_equiv` 가 `BROKER_EQUIV_KEYS` 만 골라 찍는다.

## 호출 관계

부르는 곳

- `src/sectorflow/collect/run.py` — `cmd_equiv` 가 함수 안에서 `broker_equiv`·`BROKER_EQUIV_KEYS` 를 import 한다(pandas 를 그 명령에서만 끌어온다).
- 손 실행 `python -m sectorflow.collect.equiv` — 문서 `docs/byo/phase1-equivalence.md`·`docs/byo/phase3-map.md`.
- `.github/ISSUE_TEMPLATE/broker-verify.yml` 이 `sector-flow-collect equiv` 출력을 붙이게 한다.
- 테스트: `tests/test_collect_equiv.py`, `tests/test_collect_broker_equiv.py`.

부르는 것: `sectorflow.storage.connect`·`INVESTOR_COLUMNS`, `write.open_db`, `brokers.CAPABILITIES`(함수 안 import), `scripts/sector_numbers.py`(설치본은 `sectorflow/_scripts` 사본), pandas.

## 불변식·단위·경계

- kr_quant 는 읽기만 한다 — `slice_kr_quant` 는 SELECT 만 보내고, 연결은 `storage.connect` 의 시간 제한을 받는다.
- 조각은 고른 섹터의 종목을 **전부** 담는다. 그래서 조각 리포트의 섹터 합은 전체 유니버스 리포트의 그 섹터 값과 같아야 하고, `--full` 대조가 그것을 확인한다.
- 주식수·기업행동은 날짜로 앞을 자르지 않는다 — as-of 조회가 구간 앞의 행을 쓴다. 뒤는 `end` 이하만(미래 행을 보지 않게).
- 상대오차 분모 게이트: `_rel` 은 분모 절댓값이 1억 미만이면 `None` 을 돌려 비교에서 뺀다. `broker_equiv` 도 같은 게이트를 쓴다.
- 결측: `ret_any_end` 는 `None` 을 0 수익으로 센다 — 한쪽만 결측이면 그 차가 드러난다. `_cell_series` 의 시장 합은 분모(전일 시총 가중치 합)가 0 이면 0.0 이다.
- `broker_equiv` 출력에는 수급·가격 숫자가 없다: 일치 여부, 칸 수, 날짜·종목 **개수**, 최대 상대오차, 바.
- 거래소 기준이 다르면(토스 KRX+NXT) 숫자가 같을 수 없으므로 판정하지 않는다.

## 오류 처리와 종료 코드

- `main`: `slice` 에서 DSN 이 Postgres 가 아니면 `SystemExit`, `--out` 이 있고 `--force` 가 없으면 `SystemExit`. 나머지는 0.
- `broker_equiv`: 모르는 어댑터·출처 불일치는 `SystemExit`. 판정 불가는 예외가 아니라 결과(`verdict`)로 돌려주고, `run.cmd_equiv` 가 0/1/2 로 바꾼다.
- `compare`: 수치표 대조가 죽어도(`numbers_of` 예외) 페이로드 대조는 남기고 `numbers_error` 에 적는다.
- `_scripts_dir`: `sector_numbers.py` 를 못 찾으면 `FileNotFoundError`.

## 심층 리뷰

1. [Low] `rowdiff` — `--start` 값을 SQL 문자열에 그대로 끼운다(`f" WHERE date >= '{start}'"`). 로컬 sqlite 를 사용자 자신이 읽는 도구라 피해 범위는 자기 파일뿐이지만, 따옴표가 든 값은 쿼리를 깨뜨린다. 제안: `pd.read_sql_query(sql, con, params=(start,))` 로 넘긴다.

2. [Low] `flows_table`·`ret_table` — 두 페이로드의 날짜 배열을 **위치로** 맞댄다(`zip(a, b)`). `compare` 는 `dates_equal` 을 결과에 적지만 날짜가 다를 때도 위치 대조를 그대로 한다. 시나리오: BYO 쪽이 하루를 더 가지면 모든 일별 차가 한 칸씩 밀려 큰 차이로 보고되고, 원인이 데이터가 아니라 정렬이라는 것이 결과에서 바로 보이지 않는다. 제안: 날짜가 다르면 공통 날짜로 맞춘 뒤 대조하거나, 대조를 건너뛰고 날짜 차이만 보고한다.

3. [Low] `flows_table` — 한 칸의 배열이 비면 `max(range(0), …)` 이 `ValueError` 를 던져 `compare` 전체가 멈춘다(수치표 대조와 달리 감싸지 않았다). 날짜가 0인 페이로드에서만 나므로 드물다. 제안: 빈 배열은 건너뛴다.

4. [Low] `slice_kr_quant` — 예외가 나면 `dst`·`src` 연결이 닫히지 않고 반쯤 찬 조각 파일이 남는다. 다음 실행은 `--force` 없이는 그 파일 때문에 멈추므로 사용자가 알아챌 수는 있다. 제안: `try/finally` 로 닫고, 실패하면 조각 파일을 지운다.

5. [Info] `broker_equiv` — 판정은 섹터 합 상대오차만 본다. 칸 단위 불일치(`cells.differ`)가 있어도 섹터 합이 0.5% 안이면 "일치" 다. docstring 이 그렇게 정의하고, 지도는 섹터 합만 쓰므로 목적에 맞다. 이슈를 읽는 사람이 `differ` 를 같이 보도록 양식에 적어 두면 좋다.

6. [Info] `broker_equiv` — 섹터는 `against`(키움) 쪽 `stocks` 에서만 가져와 내부 조인한다. 키움 sqlite 에 없는 종목은 말없이 빠진다. `codes` 개수가 출력에 있어 크기는 보인다.

7. [Info] `main` 의 `compare` — stdout 에 JSON 앞 20,000자만 찍어 긴 결과는 잘린(파싱되지 않는) JSON 이 된다. `--out` 에 전체가 있으므로 사람용 미리보기로는 괜찮다.

8. [Info] `_cell_series` — 분모 0 인 날을 0.0 으로 둔다. docstring 이 `scripts/sector_numbers.py` 의 시장 합 식과 같다고 하므로 대조 목적에 맞다.

보안: `slice_kr_quant` 의 SQL 은 표·열 이름이 상수이고 값은 psycopg2 자리표시자다. 운영 DB 에는 SELECT 만 보낸다. `broker_equiv` 출력 키를 상수 튜플로 묶어 실데이터 숫자가 새지 않게 한 것은 공개 레포의 데이터 이용 범위 원칙(`CLAUDE.md`)과 맞는다.

## 테스트 커버리지

- `tests/test_collect_equiv.py` — `ret_any_end`(창·범위), `ret_table`, `leaf_diff`, `flows_table`, `summarize_leaves`, `rowdiff`, `restrict`, `slice` 의 덮어쓰기 거부.
- `tests/test_collect_broker_equiv.py` — `broker_equiv` 의 일치·불일치·판정 불가(겹침 없음·분모 미달)·거래소 기준 다름·출처 불일치(`main(["equiv"])` 경유).

빈 곳: `slice_kr_quant` 의 실제 복사(Postgres 가 필요해 시험하지 않는다), 날짜가 다른 두 페이로드의 `compare`(2번), 빈 배열(3번), `numbers_of` 실패 경로.

## 개선 제안

1. 날짜가 다를 때의 위치 대조를 막는다(2번).
2. `rowdiff` 의 SQL 을 자리표시자로 바꾼다(1번).
3. `slice_kr_quant` 의 연결 정리와 실패 시 파일 삭제(4번).
4. `flows_table` 의 빈 배열 처리(3번).

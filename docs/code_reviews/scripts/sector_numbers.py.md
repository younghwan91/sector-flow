# scripts/sector_numbers.py

역할 — `scripts/sector_flow.py` 가 만든 페이로드를 **고정 창(5·20·60·120거래일) × 시장(전체·거래소·코스닥)** 블록으로 집계해 정적 수치표 `numbers.html` 을 짓는다. 같은 파일이 TUI(`sw-flow`)의 유일한 입력이기도 해서, 블록 표 외에 종목 집계(`names`)·오늘 블록·직전 대비·잠정→확정·수정 폭을 페이로드에서 그대로 건네 싣는다. 집계 로직은 두 벌 두지 않는다는 원칙으로 페이로드를 다시 계산하지 않고 재사용하며, 일일 배치에서는 늘 `--payload` 로 이미 지은 JSON 을 읽는다. 블록마다 시총 대비 순매수(가속)·미실현 변위(x)·포텐셜(U)·일률(P)·풀림 속도·가속(ẋ·ẍ)·선정 점수(G)를 함께 계산하는데, 이 탐색 지표들은 저장소 검정에서 앞날 수익률과의 관계가 확인되지 않았거나 판정 불가였고 화면은 탐색 모드(`e`, 기본 꺼짐)에서만 보인다.

## 공개 인터페이스

### CLI (`main`)

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--html PATH` | (필수) | 쓸 수치표 HTML |
| `--payload PATH` | 없음 | 재사용할 `sector_flow` 페이로드 JSON |
| `--db` | 환경 `KR_QUANT_DB`, 없으면 빈 문자열 | `--payload` 를 못 쓸 때 `sector_flow.py` 에 넘길 접속 정보 |
| `--days` | 260 | 같은 경우 `sector_flow.py --days` |

수급만 페이로드(`flows_only`)를 받으면 `FLOWS_ONLY_NOTICE` 로 멈춘다(빈 표를 조용히 내지 않는다).

### 상수

- `WINDOWS` — `((5, "5일"), (20, "20일"), (60, "60일"), (120, "120일"))`.
- `SPARK_SEGS`(8) — 스파크라인 비겹침 조각 수.
- `PCT_LOOKBACK`(260) — 1년 백분위 되돌아보기(거래일).
- `MIN_NAMES`(10) — 이보다 적은 종목이 거래된 섹터는 `thin`.

### 함수

- `load_payload(db, days, cached=None) -> dict` — `cached` 파일이 있으면 읽고, 없으면 `sector_flow.py` 를 하위 프로세스로 불러 임시 파일에 지은 뒤 읽는다.
- `_daily(P, markets, sec, key) -> list[float]` — 시장을 합친 (섹터, 주체) 일별 배열.
- `rolling_pct(ser, win) -> float | None` — 롤링 `win` 일 합의 1년 분포에서 현재값의 midrank 백분위.
- `spark_segs(ser, i0, i1, k=SPARK_SEGS) -> list[float]` — 구간을 비겹침 조각 합으로 나눈다(합 보존).
- `zsum(t)` — |합| < 1e-6 이면 +0.0(상쇄된 합의 부호 잔차 제거).
- `agg(P, markets, sec, i0, i1) -> dict` — 구간의 4주체·거래대금 합, 시총, 가속(`inst / cap × 100`), 자체 바구니 기하 누적 수익률.
- `drivers(P, markets, sec, i0, i1, win=None, k=3) -> dict` — 섹터 종목을 창 순매수 금액 순으로 줄세운 매수·매도 상위와 종목 수.
- `power(P, markets, sec, i0, i1)` — 구간을 반으로 갈라 `W = 가속 × 수익률` 의 변화율.
- `release(P, markets, sec, i0, i1) -> (segs, cut)` — 구간을 길이가 같은 세 조각(가장 오래된 `n % 3` 일 버림)으로 나눈 (가속, 수익률).
- `names_count(P, markets, sec, win) -> int` — 그 창에 1행이라도 있는 종목 수(드릴다운 목록 길이와 같은 집합).
- `build(P) -> dict` — 블록 표와 종합 축(`combined`)을 짓는다.

## 데이터 흐름

### 읽는 것

- `--payload` JSON(일일 배치) — `dates`·`markets`·`sectors`·`flows`(억)·`ret`(%)·`retw`(억, 전일 시총 가중합)·`cap`(기간말 섹터 시총, 억)·`names`(종목 창 집계)·`n_by_sector`·`finalized`·`final` 과 그대로 건넬 키 `today`·`change`·`change_reason`·`final_diff`·`final_diff_reason`·`revision_stats`·`rebuilt`·`finalize_unverified`.
- `--payload` 가 없거나 그 파일이 없을 때만: 하위 프로세스 `sector_flow.py --db … --days … --json <임시>`(그쪽이 DB 를 읽는다).
- `scripts/templates/sector_numbers.html` — `__DATA__`·`BASIS_SHORT_SLOT`·`BASIS_SLOT` 자리.
- `sectorflow.basis` — `DATA_BASIS`·`DATA_BASIS_SHORT`·`FLOWS_ONLY_NOTICE`.

### 처리 순서

```
--payload 있음 ---------------------------> json.load
--payload 없음/파일 없음 -> subprocess sector_flow.py --json tmp -> json.load -> tmp 삭제
        |
        v
flows_only ? -> SystemExit(FLOWS_ONLY_NOTICE)
        |
        v
build(P):
  for (창 win) in WINDOWS (win <= N 인 것만):
    for 시장 키 in (전체, 거래소, 코스닥):
      rows = agg(섹터마다)                       # 합·시총·가속·수익률
      n_all = names_count(창)  -> thin = n_all < MIN_NAMES
      pct1y = rolling_pct(주체별), spark = spark_segs(주체별)
      OLS(가속 -> 수익률, thin 제외, n > 2) -> k, b, t
      exp, x, U(k > 0 일 때만), P = power, (xdot, xddot) = release
      top = drivers(창)
      G = 관문(not thin, a > 0, x > 0, xddot > 0) 통과 섹터의 세 순위 평균
      blocks["win|시장"] = {from, to, k, b, t, rows}
  combined[시장] = G 가 나온 창들의 G 평균 (두 창 이상일 때)
        |
        v
템플릿 치환: __DATA__ <- json(</ 이스케이프), 슬롯 <- 자료 범위 표지
        |
        v
numbers.html, 표준 출력 "wrote … (asof …, blocks N)"
```

### 핵심 변환

1. **구간 합** — `agg` 의 `s(key)` 가 시장 배열 구간 합을 더한 뒤 `zsum` 으로 0 근방 잔차를 지운다.
2. **구간 수익률** — 날마다 시장들을 가로질러 `Σ(ret × retw) / Σretw` 를 내고 기하로 누적한다. 가중치가 0 인 날은 0% 다. 유효한 날이 하나도 없으면 `None`.
3. **가속(`accel`)** — `inst / cap × 100`(%p). 시총이 없으면 `None`(0 으로 적지 않는다).
4. **횡단면 적합** — 얇지 않고 수익률·시총이 있는 섹터로 절편 포함 OLS(`slope`·`icpt`·`tstat`). `exp = slope × a + icpt`, `x = exp − ret`, `U = ½·slope·x²`(slope > 0 일 때만, 아니면 결측).
5. **ẋ·ẍ** — `release` 의 세 조각 x 로 중앙차분: `xdot = −(x₃ − x₁) / (2Δ)`, `xddot = −(x₃ − 2x₂ + x₁) / Δ²`.
6. **G** — 관문을 통과한 섹터들의 가속·x·ẍ 각 축 midrank 순위([0, 1])의 평균. 통과가 하나면 0.5. `G_pass` 는 `G is not None` 에서 파생.
7. **종합 축** — 창별 G 의 등가중 평균. `seen`(판정 가능했던 창)과 `pass_n`(통과 창)을 따로 세고 `G_pass = seen > 0 and pass_n == seen`.

### 쓰는 것

- `numbers.html` — `const D = {...}` 한 줄에 `asof`·`finalized`·`final`·`dates`(처음·끝)·`blocks`·`combined`·`names`·`n_by_sector` 와 건넨 키들.
- 표준 출력 한 줄. 종료코드: 정상 0, 수급만 페이로드 1(`SystemExit` 문자열), 하위 프로세스 실패 1(`CalledProcessError`), argparse 2.

## 호출 관계

부르는 쪽

- `scripts/daily_report.sh` — `--payload "$BUILD/payload.json" --html "$BUILD/numbers.html"`.
- 시험 — `tests/test_pipeline_e2e.py`(일일 배치와 같은 명령으로 실제 수치표를 지어 검증기에 넘긴다), `tests/test_flows_only.py`(수급만 페이로드에서 멈추는지). `tests/test_daily_report_flow.py` 는 이 스크립트를 가짜로 바꿔 배선만 본다.
- 소비자 — TUI 는 `numbers.html` 의 데이터 줄 하나만 읽는다. `scripts/verify_report.py` 의 A·A3·C·E·W 층이 이 표를 다시 계산·대조한다. 문서 정의는 `docs/formulas.md`.

부르는 것

- `sectorflow.basis`(표지 문자열), 하위 프로세스로 `scripts/sector_flow.py`, 표준 라이브러리(json·subprocess·tempfile).

## 불변식·단위·경계

- 금액은 억원, 수익률은 %, 가속·x 는 %p 다. 시총(`cap`)은 페이로드의 **기간말** 섹터 시총이며 모든 창이 같은 분모를 쓴다(창이 모두 기준일에서 끝나므로 맞다). 다만 `power`·`release` 의 앞쪽 조각도 같은 기간말 시총으로 나눈다.
- 블록은 `win > N` 이면 만들지 않는다. `release` 는 구간이 9일 미만이면 `(None, None)` — 5일 창에는 ẋ·ẍ·G 가 없다. 종합 축은 G 가 나온 창이 둘 이상일 때만.
- 분모 게이트 — `accel` 은 시총 0 이면 결측, `U` 는 `slope ≤ 0` 이면 결측, `rolling_pct` 는 창 합이 둘 미만이면 결측. 얇은 섹터(`thin`)는 적합·G 에서 빠지지만 x·exp 는 적합한 직선으로 계속 낸다.
- 백분위는 midrank·자기 자신 포함으로, `sector_flow.day_pct` 와 같은 정의다(다만 반올림은 다르다 — 심층 리뷰 5).
- `spark_segs` 의 조각 합의 총합은 구간 합과 같다(경계가 정수 나눗셈으로 겹치지 않는다).
- 종목 목록(`drivers`)은 절대 순매수 금액 순이다. 시총 대비(`a`)는 참고 열.
- 시간대·날짜 처리는 없다 — 날짜는 페이로드 배열 색인으로만 다룬다.

## 오류 처리와 종료 코드

- 수급만 페이로드 → `SystemExit(FLOWS_ONLY_NOTICE)`(1).
- 하위 프로세스 실패 → `subprocess.run(check=True)` 가 `CalledProcessError` 를 던진다(1). 그때 임시 파일은 지워지지 않는다.
- 페이로드 키가 빠졌으면 `KeyError`(1) — 형식 검사는 하지 않는다. 일일 배치는 `set -e` 라 그 종료코드로 멈추고 짓던 폴더를 지운다.
- 재시도·타임아웃은 없다.

## 심층 리뷰

1. **[Medium] `load_payload` — `--payload` 경로가 틀리면 조용히 페이로드를 새로 짓는다.** `if cached and os.path.exists(cached)` 가 거짓이면 오류 대신 `sector_flow.py` 를 하위 프로세스로 부른다. `--db` 기본값은 환경 `KR_QUANT_DB` 이고 없으면 빈 문자열인데, 빈 문자열은 `storage.connect` 에서 저장소 기본 sqlite(`data/sector_flow.db`)로 풀려 그 파일과 빈 스키마를 만든다. 실패 장면 둘: (가) 오타 난 `--payload` 에 `KR_QUANT_DB` 가 설정돼 있으면 DB 를 수 분 읽어 **지금** 기준일의 새 페이로드로 수치표를 지어, 사용자가 의도한 페이로드와 다른 날짜의 표가 나온다. (나) 환경이 비어 있으면 빈 sqlite 파일을 만들고 "supply_demand 에 데이터가 없다" 로 끝나 원인(경로 오타)을 숨긴다. 제안: `cached` 를 줬는데 파일이 없으면 즉시 오류로 끝내고, 새로 짓는 길은 `--payload` 를 아예 주지 않았을 때만 연다.

2. **[Low] `load_payload` — 실패 시 임시 파일이 남고, 시스템 임시 폴더를 쓴다.** `NamedTemporaryFile(delete=False)` 로 만든 파일은 하위 프로세스가 실패하면(`check=True` 예외) 지워지지 않는다. 또 저장소의 다른 배치 경로는 사용자 할당량 tmpfs 가 차서 죽은 사고 뒤 임시 파일을 디스크(리포트 루트)에 만들도록 바꿨는데, 여기는 여전히 기본 임시 폴더다. 제안: `try/finally` 로 지우고 `dir=` 를 출력 폴더로 준다.

3. **[Low] `build` — 적합할 섹터가 둘 이하이면 기울기·절편을 0 으로 두고 x 를 그대로 낸다.** `n > 2` 가 아니면 `slope = icpt = tstat = 0.0` 이고, 아래 루프는 `exp = 0`, `x = −ret` 을 모든 행에 적는다. 블록의 `k`·`b`·`t` 도 0.0 으로 실려 "적합했는데 기울기가 0" 과 "적합하지 못했다" 가 구별되지 않는다. 실패 장면: 코스닥 단독 120일 블록처럼 얇지 않은 섹터가 둘뿐인 날, 표의 미실현 칸이 회귀 없이 −수익률로 채워진다(U·ẋ·ẍ·G 는 `slope` 가 0 이라 결측으로 빠지므로 점수는 안 붙는다). 제안: 적합 불가면 `exp`·`x` 를 `None`, `k`·`b`·`t` 를 `None` 으로 두고 화면이 "적합 불가" 를 적게 한다.

4. **[Low] `build` — `tstat` 이 NaN 이면 데이터 줄에 `NaN` 이 실린다.** `sxx == 0` 이거나 `sse == 0` 이면 `se` 가 NaN·0 이 되어 `tstat = nan` 이고 `round(nan, 2)` 도 NaN 이다. `json.dumps` 는 기본적으로 `NaN` 을 그대로 쓰는데, 이는 JSON 표준 밖이다. 지금 소비자(브라우저의 JS 리터럴, 파이썬 `json.loads`)는 받아들이지만, 엄격한 파서(`JSON.parse`·다른 언어의 디코더)로 읽는 순간 깨진다. 제안: NaN 을 `None` 으로 바꾸고 `json.dumps(..., allow_nan=False)` 로 회귀를 막는다.

5. **[Low] `rolling_pct` — 동률 판정이 부동소수 잔차에 흔들린다.** 창 합을 누적합의 차(`pre[i + win] − pre[i]`)로 구하고 반올림 없이 `==` 로 비교한다. 같은 참값의 두 창 합이 마지막 비트에서 갈리면 동률이 아니라 위아래로 갈려 midrank 가 반 칸씩 움직인다. 같은 저장소의 `sector_flow._series` 는 바로 이 이유로 소수 2자리로 맞춘 뒤 백분위를 잰다고 적어 두었다. 0 이 이어지는 구간처럼 같은 접두합끼리의 차는 정확히 0 이라 가장 흔한 경우는 안전하다. 제안: `sums` 를 소수 2자리로 반올림한 뒤 비교한다(검증기 A3 층과 같은 규칙으로).

6. **[Info] 쓰지 않는 인자·별칭** — `drivers` 의 `i0`·`i1` 은 쓰이지 않는다(창 집계를 `names` 에서 읽으므로). `agg` 의 `cap_idx` 는 `cap` 과 같은 값의 별칭이다. 읽는 사람에게 "다른 분모" 로 보이므로 하나로 모으거나 왜 두 이름인지 적는다.

7. **[Info] 성능** — 블록마다 섹터마다 `names_count` 와 `drivers` 가 전 종목을 훑고, `power`(두 번)·`release`(세 번)가 `agg` 를 다시 부른다. 4창 × 3시장 × 수십 섹터 × 수천 종목으로 백만 단위 반복이라 지금은 1초 안팎이다. 종목을 (시장, 섹터)별로 한 번 색인해 두면 선형으로 준다.

8. **[Info] 템플릿 치환 순서** — 데이터(`__DATA__`)를 먼저 넣고 문서 전체에 슬롯 치환을 건다. 데이터 안에 슬롯 글자가 있으면 데이터가 바뀐다(가능성은 낮다). 슬롯을 먼저 치환하면 사라진다. `</` 이스케이프는 `sector_flow.script_json` 과 같은 수준이라 같은 제안(`<` 전체 이스케이프)이 적용된다.

9. **[Info] 탐색 지표의 지위** — `build` 의 주석은 x 가 −수익률과 강하게 얽혀 있고 G 가 평균회귀형 화면이라고 스스로 적는다. 코드는 값을 계산만 하고 판정 문구를 내지 않으며, 화면 노출은 탐색 모드로 묶여 있다. 이 파일에서 그 지위를 바꾸는 코드는 없다 — 깨끗하다.

10. **[Info] 보안** — DB 를 직접 열지 않고, 파일 쓰기는 `--html` 한 곳(실패 시 임시 파일 하나)이다. 하위 프로세스는 `sys.executable` 과 고정 스크립트 경로로 부르고 셸을 거치지 않는다.

## 테스트 커버리지

- `tests/test_pipeline_e2e.py` — 합성 sqlite 로 실제 `sector_flow` → `sector_numbers` → `verify_report --db-check` 를 돌려 실패 0 을 본다. 이 과정에서 `build` 의 블록·종합 축이 검증기 층(A·A3·C)에 대조된다. `tests/mutations.toml` 의 ẍ 부호 같은 변이가 여기서 잡힌다.
- `tests/test_flows_only.py` — 수급만 페이로드면 수치표가 멈춘다.
- `tests/test_daily_report_flow.py` — 가짜로 바꿔 배선(폴더 안에 짓기·중간 실패 시 재시도)만 본다.
- 이 리뷰는 전문 검색 없이 파일을 읽어 확인했다 — 다른 시험이 개별 함수(`rolling_pct`·`spark_segs`·`release`)를 직접 부를 수 있다.

빈 곳

- `load_payload` 의 경로 오타 폴백(심층 리뷰 1)과 임시 파일 정리(2)를 보는 시험이 없다.
- 적합 불가 블록(3)·NaN `t`(4)·부동소수 동률(5)을 못박은 시험이 없다.

## 개선 제안

1. `--payload` 를 줬는데 파일이 없으면 오류로 끝낸다. 하위 프로세스 폴백은 `--payload` 가 없을 때만.
2. 적합 불가 블록의 `exp`·`x`·`k`·`b`·`t` 를 결측으로 내고, NaN 을 `None` 으로 바꿔 `allow_nan=False` 로 쓴다.
3. `rolling_pct` 의 창 합을 소수 2자리로 반올림해 `sector_flow.day_pct` 와 동률 규칙을 맞춘다.
4. `load_payload` 의 임시 파일을 `try/finally` 로 지우고 디스크 쪽 폴더에 만든다.
5. 쓰지 않는 인자·별칭을 정리하고, (시장, 섹터)별 종목 색인으로 반복을 줄인다.

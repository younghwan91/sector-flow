# scripts/verify_report.py

일일 리포트의 자기 검증기다. `scripts/daily_report.sh` 가 짓는 폴더(`<기준일>.building.<pid>`)에 `payload.json`·`numbers.html`·`viewer.html` 이 생긴 직후, 바꿔 끼우기 **전에** 한 번 전 층을 돌리고(`--db-check --asof <기준일>`), 수급 지도(`map.html`)와 다이제스트(`digest.md`·`digest.json`)를 지은 뒤 각각 `--layers M`·`--layers X` 로 다시 부른다. 검증은 층(layer)으로 나뉜다 — A(회귀 항등식)·A2(A 보강, `layer_a` 안에서 호출)·A3(파생 열 독립 재계산)·B(데이터 온전성, DB 대조 포함)·C(HTML 표 구조)·D(부류 — 같은 집합·시점·파라미터인가)·E(TUI 렌더 글자)·G(원장 화면)·H(키·푸터·폭)·T(오늘 블록·잠정→확정·수정 폭)·W(node 로 그린 웹 페이지)·F(DB 원자료에서 독립 재집계)·X(다이제스트)·M(수급 지도). 결과는 stdout 한 줄씩(`[OK  ]`·`[FAIL]`·`[CLAIM]`·`[WARN]`)이고, 배치가 그것을 `VERIFY.txt`(실패면 `VERIFY_FAILED.txt` 사본)·`VERIFY_MAP.txt`·`VERIFY_DIGEST.txt` 로 남긴다. 수치 결함(FAIL)만 종료코드 1 을 만들고, 도움말·한계 절이 인용하는 실측 주장의 어긋남(CLAIM)은 `CLAIMS.txt` 에, 사람이 봐야 할 상태(WARN)는 VERIFY.txt 의 `[WARN]` 줄로만 남긴다. 표준 라이브러리 위에서 돌고, F·B 의 DB 대조만 `sectorflow.storage.connect` 를 쓰며, W 는 `node` 실행 파일을 요구한다.

## 공개 인터페이스

### CLI (`main`)

```
python scripts/verify_report.py --dir <리포트 폴더> [--db-check] [--db <접속>] [--layers A,A3,...] [--asof YYYY-MM-DD]
```

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--dir` | 필수 | 리포트 폴더. `numbers.html`·`payload.json` 이 반드시 있어야 한다(없으면 층에 들어가기 전에 트레이스백으로 끝난다). |
| `--db-check` | 꺼짐 | B 층의 DB 대조와 F 층 전체를 켠다. 켰는데 접속정보가 없으면 F 에 실패 한 줄(`--db-check 인데 DB 접속정보가 있는가`)을 적는다. |
| `--db` | 환경변수 `KR_QUANT_DB` | DB 접속 문자열(psycopg2 DSN 또는 sqlite 경로 — `storage.connect` 가 가른다). |
| `--layers` | 빈 값 = 전 층 | 쉼표로 고른 층만 돈다. 허용 이름은 `LAYERS` = A·A3·B·C·D·E·G·H·T·W·F·X·M. 모르는 이름은 argparse 오류(종료 2). 고르면 첫 줄에 `부분 검증 — 층 … 만 돈다` 를 찍는다. |
| `--asof` | 없음 | 배치가 관문을 통과시킨 기준일. B 층이 DB 최신일 대신 이 날을 기준으로 보고, 표 전체 검사(중복·OHLC·주식수)도 그 이하 행만 본다. |

층 실행 순서는 A → A3 → B → C → D → E → G → H → T → W → F → X → M 이다(`main` 의 `go` 호출 순). F 는 `--db-check` 와 접속정보가 둘 다 있을 때만, X·M 은 산출물이 있거나 `--layers` 로 명시했을 때만 의미 있게 돈다.

### 집계·보고

| 기호 | 꼴 | 뜻 |
|---|---|---|
| `FAILS` | `list[str]` | 실패한 검사 `"층/이름"` 목록. 비어 있지 않으면 종료 1. |
| `CHECKS` | `int` | 실행한 검사 수(`chk`·`claim` 이 센다. `warn` 은 안 센다). |
| `CLAIMS` | `list[str]` | 문서 주장 어긋남 목록 — 종료코드에 영향 없음. |
| `WARNS` | `list[str]` | 경고 목록 — 종료코드에 영향 없음. |
| `chk(layer, name, ok, detail="")` | → None | 검사 한 줄 출력, 실패면 `FAILS` 에 넣는다. |
| `claim(layer, name, ok, detail="")` | → None | 실측 주장 검사. 어긋나면 `[CLAIM]` 출력과 `CLAIMS` 기록. |
| `warn(layer, name, detail="")` | → None | `[WARN]` 출력과 `WARNS` 기록. |
| `run_layer(layer, fn, *args)` | → None | 층 하나를 돌리고 예외를 잡아 `검사가 끝까지 돌았는가` 실패로 적는다(트레이스백은 stdout). |
| `write_claims(d)` | → None | `CLAIMS` 가 있으면 `<d>/CLAIMS.txt` 를 쓰고, 없으면 옛 파일을 지운다. |
| `LAYERS` | `tuple[str]` | `--layers` 가 받는 층 이름. |
| `REPORT_DIR` | `str \| None` | `main` 이 채우는 검증 대상 폴더(옆 기준일 VERIFY.txt 를 셀 때만 쓴다). |

### 수치 도구

| 기호 | 뜻 |
|---|---|
| `ols(xs, ys)` | 절편 포함 단순회귀 → (기울기, 절편, t, R²). `sxx==0` 이면 기울기 0, `n<=2` 면 t 는 NaN. |
| `_spearman(a, b)` | 동률 중간순위 Spearman ρ. 분산 0 이면 NaN. |
| `TOL_EXACT`=1e-9 · `TOL_FIT`=1e-8 | 항등식·재적합 허용오차. |
| `TOL_FLOW`=0.011 · `TOL_CAP`=0.11 · `TOL_RET`=0.0011 | 페이로드 반올림 자릿수(유량 0.01억·시총 0.1억·수익률 0.001%)에서 유도한 **절대** 허용오차. |

### 층 함수

| 함수 | 꼴 | 층 |
|---|---|---|
| `layer_a(D)` | D = `numbers.html` 에 심은 `const D` | A, 끝에서 `layer_a2(D)` 호출 |
| `layer_a2(D)` | | A(보강) |
| `layer_a3(D, P)` | P = `payload.json` | A3 |
| `layer_b(payload, db, asof=None)` · `check_market_presence(payload)` · `check_trade_value_units(cur, day=None, ph="%s")` | | B |
| `layer_c(D, html)` | | C |
| `layer_d(D, P, html)` | | D (`html` 인자는 쓰지 않는다) |
| `layer_e(D)` | | E |
| `layer_g(P, D)` · `comove_table(mo, windows, min_n, actors)` | | G |
| `layer_h(D, P)` | | H |
| `layer_t(P, folder=None)` | | T |
| `layer_w(D, P, folder)` | | W |
| `layer_f(P, db)` | | F |
| `layer_x(P, d, required)` · `digest_mismatches(P, F, md)` | | X |
| `layer_m(P, html, required=False)` · `map_mismatches(P, html)` · `map_data_of(html)` | | M |

다른 모듈이 import 해 쓰는 공개 도구: `external_skip_streak(folder, asof, skip_mark=VF_SKIP_MARK, done_mark="외부 참값:")`(옆 기준일 폴더의 VERIFY.txt 에서 연속 SKIP 수), `cap_index_jumps(caps, levels)`(시총/지수 비의 하루 변화 목록), 그리고 표지 문자열 `VF_SKIP_MARK`·`VF_SKIP_STREAK_MARK`·`VF_CAP_INDEX_MARK`·`VT_SKIP_MARK`·`VT_SKIP_STREAK_MARK`·`VT_DONE_MARK`(`scripts/freshness_check.py` 가 같은 글을 찾는다고 코드 주석이 적는다).

### 층별 상수(정의의 독립 사본)

producer 상수를 import 하지 않고 여기 따로 적는 것이 이 파일의 원칙이다(같은 버그를 두 번 통과시키지 않으려고). 주요 사본:

- A3: `A3_MIN_NAMES`=10(얇은 섹터 문턱), `A3_PCT_LOOKBACK`=260, `A3_TOL_REL`=1e-9.
- B: `MIN_LAST_DAY_TV_RATIO`=0.5, `TV_UNIT_BAND`=(0.8, 1.25).
- G: `LEDGER_WIDTHS`=(48, 51, 71, 79, 80, 119, 120, 199).
- F: `VF_KRX`(거래소 001·코스닥 101), `VF_UNIVERSE_GAP_MAX`=6.0, `VF_REGULAR_TOL`=0.1, `VF_CAP_INDEX_JUMP`=3.0, `VF_RIGHTS_RT`=−10.0·`VF_RIGHTS_DAYS`=100·`VF_RIGHTS_CAUGHT_UP`=1.05, `VF_SKIP_WARN`=3·`VF_SKIP_SCAN`=10, `VF_BLOCK_OFF_MIN`=0.5·`VF_BLOCK_SHARE_MIN`=0.01·`VF_BLOCK_MIN_COVER`=0.95.
- T: `VT_LOOKBACK`=260, `VT_MIN_LIVE`=0.25, `VT_DETAIL`, `VT_FD_ACTORS`·`VT_FD_WINS`=(1, 5)·`VT_FD_TOL`=0.05, `VT_EXT_HI`/`VT_EXT_LO`=95/5, `VT_EXT_SLACK`=0.1, `VT_KST`=+9h, `VT_STK_*`(종목 층: 누적 80%·허용 0.5·행 상한 200·최소 6종목), `VT_REV_DAYS`=20·`VT_REV_GATE`=0.02·`VT_TOP_N`=3·`VT_TOP_MIN`=6·`VT_SEED_DIR`=`.revision_seed`·`VT_SEED_LABEL`, `VT_STRIP_ACTORS`·`VT_RECENT_DAYS`=20, `VT_STREAK_EPS`=0.01·`VT_STREAK_MIN`=10, `VT_DAY_HI`/`VT_DAY_LO`=95/5·`VT_DAY_FLIP_SHARE`=0.02, `VT_CONC_SHARE`=0.20·`VT_CONC_TOP`=2, `VT_KRX_MIN_TV_SHARE`=0.002·`VT_KRX_WARN`=5.0·`VT_KRX_ROWS`·`VT_KRX_LEAK_KEYS`, 검사 이름 상수 `VT_CHECK_*`.
- W: `W_COLS_DEFAULT`·`W_COLS_EXPLORE`(웹 본표 열 명세), node 하네스·프로브 문자열 `_W_HARNESS`·`_W_PROBE_NUMBERS`·`_W_PROBE_VIEWER`·`_W_PROBE_VIEWER_FULL`·`_W_PROBE_VIEWER_SUM`.
- H: `_KEY_WORDS`, `_HANGUL`, `_CURSOR_FIELDS`, `_MOVE_KEYS`, 두벌식 자판 `_DUBEOL`·`_COMPAT_TO_JAMO`, 합성 페이로드 `_synth_flow()`.
- X: `VX_EXCLUDED`=("(미분류)",), `VX_MARKET`="전체", `VX_NET`, `VX_CAPS`=(4, 2, 1, 0)·`VX_RANKS`=(3, 2, 1), `VX_CHECKS`.
- M: `VM_ACTORS`·`VM_RESID`·`VM_NODES`·`VM_LABEL`, `VM_WINDOWS`=(1, 5, 20, 60, 120), `VM_EPS`=1e-9, `VM_STREAM_TOP`=10·`VM_STREAM_N`=120·`VM_STREAM_TOL`=0.06, `VM_LINK_KEYS`, `VM_CHECKS`.

## 데이터 흐름

### 전체 그림

```
reports/<기준일>.building.<pid>/
  numbers.html --(정규식 const D = {...};)--> D (표 블록·종합·종목·오늘)
  payload.json ---------------------------->  P (일별 배열·시총·종목 창 집계·today·change·final_diff)
  viewer.html, map.html, digest.md/json, krx_truth.json (있으면)
  ../<직전 거래일>/payload.json, ../<같은 기준일>/payload.json (옆 폴더, T 층)
  ../<여러 기준일>/VERIFY.txt, FINAL.txt, final_diff.json, ../.revision_seed/*.json (T 층)
        |
        v
  A  D 블록 행의 회귀 항등식 ----------------+
  A2 G·종합 G·추이 조각·U 부호 규약 --------+
  A3 P 일별 배열 -> 행 값 다시 셈 ------------+
  B  P 형태·4주체 합·커버리지 (+DB) ---------+
  C  numbers.html 스크립트 구조 -------------+
  D  키 등록·분모 시점/집합·종목 수 ---------+--> chk/claim/warn --> stdout
  E  flow_view 로 그린 글자 -----------------+                      |
  G  ledger_view 로 그린 글자·P 재집계 ------+                      v
  H  handle_key·푸터·폭·높이 ----------------+          FAILS 있으면 종료 1, 없으면 0
  T  today·change·final_diff·revision_stats -+          CLAIMS 있으면 CLAIMS.txt
  W  node 로 그린 웹 DOM --------------------+
  F  DB 원자료 SQL 재집계 (--db-check) ------+
  X  digest.md·digest.json ------------------+
  M  map.html 의 const D --------------------+
```

### 입력

- `numbers.html` — `main` 이 `const D = (\{.*?\});\n` 을 비탐욕 정규식으로 꺼내 `json.loads` 한다. 키: `blocks`(`"<창>|<시장>"` → `rows`·`k`·`b`·`t`), `combined`(시장 → `windows`·`rows`), `names`, `today`, `final`·`finalize_unverified` 등. C 층은 같은 HTML 의 스크립트 원문(`const COLS=[…]`, `getElementById("tbl")`·`("ctbl")` 구간)을 정규식으로 읽는다.
- `payload.json` — `dates`, `markets`, `sectors`, `flows[시장][섹터][inst|forgn|indiv|etc|tv]`(억원, 소수 2자리), `detail[시장][섹터][fnnc_invt|invtrt|penfnd_etc…]`, `cap[시장][섹터]`(기간말 시총, 억원), `cap_by_month[시장][섹터][YYYY-MM]`, `ret`·`retw`(섹터 일별 수익률 %·전일 시총 가중), `iret`(업종지수 — 화면은 안 쓴다), `names[코드]`(`market`·`sector`·`cap`·`cap_pending`·`win[창][inst…ret]`), `n_by_sector`, `finalized`·`final`·`finalize_unverified`·`rebuilt`, `today`(`date`·`lookback`·`sectors`·`market`·`krx_index`·`streaks`·`recent`·`day_change`·`concentration`·`block_suspects`·`krx_truth`), `change`·`change_reason`, `final_diff`·`final_diff_reason`, `revision_stats`, `sector_override.fp`, `demo`.
- DB(F·B, 읽기 전용): `supply_demand`(`individual`·`foreign_`·`institution`·`etc_corp`·기관 세부 열·`acc_trde_qty` 는 **수량**, `close` 는 원 종가 — 금액은 `수량 × |close|` 로 만든다), `stocks`(현재 마스터: `market`·`sector`), `delisted_stocks`, `daily_bars`(`volume`, `trade_value` 는 **백만원**, `source`), `daily_bars_adjusted`(`close` — 수익률), `daily_bars_raw`(`close` — 시총의 원 종가 대체), `shares_outstanding_history`, `corporate_actions`(`upd_stkpc_tp` 비트 8·16·64 분할·병합·감자, 256 권리락, `upd_rt`), `sector_index`(코드 001·101 종합지수 `close`·`trade_value`), `regular_close`(`close`·`src`), `minute_bars`(`ts`·`volume`).
- 환경: `KR_QUANT_DB`(기본 접속), `PATH`(node 탐색, 없으면 `/usr/bin/node`), `KQ_AMBIGUOUS_WIDE` 는 직접 읽지 않고 H 층이 `FV.AMBIGUOUS_WIDE` 를 켰다 끈다.

### 층별 처리

**A — 수식(`layer_a`).** 블록마다 `exp` 가 있는 행이 8개 이상인 블록만 본다. 얇지 않은 행(`thin` 아님)으로 `ols(a_idx, ret)` 를 전정밀도로 다시 적합해 (k, b, t) 를 얻고, 전 행에서 항등식 `a_idx = inst/cap_idx×100`, `exp = k·a + b`, `x = exp − ret`, `x = −(ret − (k·a + b))`, `U = ½·k·x²`(모든 행에 U 가 있을 때만), OLS 잔차 합 0·잔차 ⊥ a, 표의 k·b·t 와 재적합의 반올림 편차를 잰다. 허용오차는 반올림 폭의 절반(k·b 5e-4, t 5e-3) 또는 `TOL_FIT`. 추가로 k>0 인데 U<0 인 행, G∉[0,1], `G_pass ≠ (a>0 ∧ x>0 ∧ ẍ>0)`, 얇은 섹터에 G 부여를 개별 실패로 적고, 검사한 블록이 8개 미만이면 실패다. 중앙차분 공식(x=t²)의 해석 검산 두 줄도 여기 있다.

**A2 — A 보강(`layer_a2`).** ① 포텐셜 부호 규약: 표의 k≤0 블록에는 U 가 없어야 하고, k>0 블록은 U 가 모든 행에 있고 음수가 없으며 ρ(|x|, U) > 0.9999. ② 적합 표본(얇지 않은 행)의 Σx = 0(척도 = max|x|×행 수 대비 1e-9). ③ `pct1y` ∈ [0,100] 이고 네 주체가 다 같은 행이 `0.5 × 27 × 블록 수` 미만. ④ 추이 조각 수 = min(8, 창), Σ조각 ≈ 그 주체 임펄스(조각 0.1억 반올림 → 허용 0.05×조각 수). ⑤ G 가 있는 섹터 집합 = 세 관문(a>0·x>0·ẍ>0, 얇지 않음)을 통과한 집합, 단독 통과면 G=0.5, 둘 이상이면 G = (rank(a)+rank(x)+rank(ẍ))/3 이고 rank 는 동률 중간순위 pos/(N−1). ⑥ 종합 G: 창별 G(소수 3자리 반올림)가 `per` 와 같고, 종합 G = 그 산술평균. ⑦ 종합 `*`: `seen`(얇지 않고 a·x·ẍ 가 다 있는 창 수)·`pass_n`(G 가 나온 창 수)·`G_pass = seen>0 ∧ pass_n==seen`.

**A3 — 파생 열 독립 재계산(`layer_a3`).** `sector_numbers` 를 부르지 않고 P 의 일별 배열에서 블록마다(창 ≤ 거래일 수, 시장이 `전체`·개별 시장) 다시 셈한다. 행마다: 네 주체·tv 임펄스 = 창 안 일별 합, 시총 = 시장별 `cap` 합, 가속 = inst/cap×100(시총 없으면 결측), 구간 수익률 = 날마다 시장 합친 `ret×retw / Σretw` 를 기하로 이은 값(하루도 없으면 None), `pct1y` = 롤링 창 합의 최근 260일 분포에서 오늘 값의 중간순위 백분위(허용 0.05 = 소수 1자리 반올림 절반), 얇은 섹터 = 그 창에 집계가 있는 종목 수 < 10. 블록 적합(얇지 않고 수익률·시총이 있는 행, 3행 이상)으로 t 를 다시 내 표의 t 와 견주고(허용 5e-3), 그 (k, b) 를 조각에 적용해 dW/dt(구간 반으로 나눠 (W_뒤 − W_앞)/뒤 반 거래일수, W = 가속 × 수익률)와 ẋ·ẍ(길이 Δ = 창//3 의 같은 세 조각, 가장 오래된 나머지 날은 버림, x = (k·a+b) − Δv, ẋ = −(x₃−x₁)/2Δ, ẍ = −(x₃−2x₂+x₁)/Δ²)를 다시 낸다. 창<9 이거나 k=0 이면 ẋ·ẍ 는 결측이어야 한다. 비교는 `cmp` 가 모으고, **검사 이름마다 비교가 0 건이면 실패**다.

**B — 데이터(`layer_b`).** 파일만으로: 거래일 ≥ 60, 날짜 오름차순·중복 없음, `finalized` 가 bool, 모든 `flows` 배열 길이 = 거래일 수, `check_market_presence`(시장마다 기준일 시총 합 > 0, 기준일 거래대금 ≥ 직전 5일 중앙값 × 0.5), 4주체 순매수 전 기간 합 |Σ| < 거래대금 합의 1%, 섹터 시총 커버리지(시총이 있는 (시장, 섹터) 수 ≥ 섹터 수), 업종지수 커버리지(60% 미만이면 WARN — 화면이 `iret` 을 안 쓴다), 종목이 `(미분류)` 를 뺀 전 섹터를 덮음, 종목 창 집계 존재, 화면이 그리는 종목 키(inst·forgn·indiv·etc·tv·invtrt·penfnd_etc·ret)가 다 있음, invtrt·penfnd_etc 가 0 이 아닌 종목이 20% 이상, 종목 구간 수익률 ∈ [−100, 1e6), (시장, 섹터)별 종목 수 = `n_by_sector`. `--db-check` 면 DB 에서: 기준일 = DB 최신일(또는 `--asof` 이하 마지막 수급일 = `--asof` = 페이로드 끝날), `supply_demand`·`daily_bars_adjusted` 의 (code, date) 중복 0, 주식수 ≤ 0 행 0, OHLC 불변식(close>0, low≤close≤high) 위반 0 — `--asof` 면 모두 그날 이하만 — 그리고 `check_trade_value_units`: 기준일 키움 수급 ⋈ 일봉에서 Σ(acc_trde_qty × |close|)/1e6 ÷ Σtrade_value(백만원) 이 [0.8, 1.25] 안인가(단위 착오는 10³ 배라 넓은 띠로 충분하다는 설계).

**C — 계산(`layer_c`).** `numbers.html` 스크립트에서 `const COLS=[…]` 의 열 키 집합 = 본표 셀 함수(`k:()=>`) 키 집합, 종합표(`ctbl`)의 고정 헤더 수 = 고정 `x.append(` 수, 창 루프가 정확히 하나, 템플릿 자리표(`__DATA__`·`__BASIS__`) 없음, 블록마다 섹터 중복 없음, 주요 수치 키(inst·accel·ret·exp·x·U·P·xdot·xddot·G)에 Inf/NaN 없음(블록별 줄과 전 블록 합계 줄).

**D — 부류(`layer_d`).** ⓪ 첫 블록에 화면이 그리는 키(`RENDERED_KEYS`)가 어느 행에든 있는가(블록 구조가 같다는 가정으로 하나만 본다). ① `cap_by_month` 가 페이로드 전 구간의 월을 덮는가(없으면 실패). ② 업종지수가 있는 (시장, 섹터)에 시총도 있는가. ③ 표의 `a_idx` = `inst/cap_idx×100`(절대오차 1e-9). ④ 같은 시장의 다른 창 블록이 inst 열까지 똑같지 않은가(→ 심층 리뷰 1: 이 검사는 실제로 아무 쌍도 비교하지 않는다). ⑤ 표의 `n_all` = 그 시장(들)·섹터에서 그 창 집계가 있는 종목 수(드릴다운 목록 길이), 10 문턱을 사이에 두고 뒤집힌 수도 detail 에 적는다. ⑥ 시총이 없는(상장이 끊긴) 종목의 inst 가 가속을 오염시키는 폭 < 1%p.

**E — 화면(`layer_e`).** `sectorflow.tui.flow_view` 를 import 해 폭 80·120·200(`view_width` = 터미널−1) × 창 × 시장(최대 3)마다 `table_lines` 로 그린 줄의 표시 폭이 정확히 그 폭인가, 텍스트 열을 뺀 칸마다 그려진 글자(한글 2칸을 세어 `span_at` 구간에서 꺼냄)가 열 정의 `c.fn(r, st)` 가 내는 문자열과 같은가를 본다. 첫·중간·끝 행에서 드릴다운(`names_lines`, 실제 렌더 경로의 `fit_names`)도 같은 방식으로, 헤더·상세 줄 폭도 본다. 이어서 종목 누적[%] 단조증가·끝 100, 상대수익 = 종목 수익률 − 섹터 표 수익률, 종목 시총대비 = 페이로드 그 종목 칸의 순매수 ÷ cap × 100(창×주체×섹터, `cap_pending` 종목은 두 칸 글자가 `CAP_PENDING_MARK` 로 끝나야), 전 종목 화면(`all_picks`)의 곱 = 섹터G × 종목선정·내림차순·섹터G = 섹터 표 값·종목선정 = 드릴다운 값·관문 탈락 섹터 종목 없음, 조합 수 하한(30·60)을 본다.

**G — 원장 화면(`layer_g`).** `ledger_view.Model(P)` 의 행 값을 **페이로드에서 직접 더한** 값과 견준다: 시장×구간×주체×섹터마다 네 주체 합·잔여(−Σ4주체)·절대크기·잔여몫(Σ|일별 잔여|/gross×100, gross < `_MIN_RATIO_GROSS` 면 결측)·최대일몫(max|x|/Σ|x|×100, 같은 게이트). 종목이 있는데 행이 없으면 실패. `LEDGER_WIDTHS` 8종 폭마다 원장·전개·동시성·헤더 줄 폭, 원장 열 글자(`fmt_amt`·잔여몫·최대일몫·`!` 표지·종목 수), 전개 열(누적·눈금)과 스파크라인(점 개수 = `downsample` 길이, 끝점 = 구간 마지막 날 누적, 레벨 ±1·±2 = 값/최대 비율 ±0.5 경계, 부호 = 중앙선 위아래), 눈금 ≥ |누적|, 동시성 행렬 칸(`heat_cell`·대각 `heat_diag`)과 행 평균, 색 지시 위치가 부호 글자 위인가를 본다. ③ 원장 ↔ flow: 같은 (창, 시장, 섹터)의 네 주체 값 차 ≤ `TOL_FLOW`, 종목 수 일치. ④ `comove_table` 로 시장×구간×주체의 관측·널 음수쌍 비율을 재서, 빈 조합이 없는가(FAIL), 도움말·한계에 끼우지 못한 자리표(`COMOVE_TOKENS`)가 없는가(FAIL), 범위 문자열이 오늘 실측을 덮는가(FAIL), "개인·외국인·기관은 널보다 음수쌍이 드물다"(CLAIM, 관측 ≥ 널−3 이면 어긋남), 한계 §5 의 최악 칸 수치가 렌더 글에 있는가(CLAIM).

**H — 화면·키(`layer_h`).** 12개 화면(flow 7: 섹터 표·드릴다운·탐색 섹터 표·탐색 드릴다운·종합·전 종목·도움말, ledger 5: 원장·전개·동시성·한계·도움말)마다 `_live` 로 **실제로 듣는 키**(키를 태워 상태 필드가 바뀌거나 앱이 끝나면 듣는다; 출발 커서는 0·min(3, 끝−1)·끝)를 구하고, 푸터 단계 문자열을 `_advertised` 로 파싱한 **적힌 키**와 맞춘다. 검사: 푸터 단계 단조(넓은 단계 ⊇ 좁은 단계, 길이 비증가), 적혔는데 안 듣는 키 없음(정렬이 없는 화면의 s·r 은 `INERT` 예외 — 그 화면이 헤더·힌트에 정렬 없음/순서 고정을 스스로 적어야 함), 듣는 키가 도움말 키 절에 다 있음, 두벌식 자모(호환·첫가끝)가 같은 일을 함, 자모 정규화와 도움말의 한영 안내, q·Esc·? 의 뜻이 화면마다 같음, g·Home/G·End 가 처음/끝(목록이 빈 날은 찬 구간·시장을 찾아 잰다, 처음=끝이면 못 본 화면으로 적음), t 는 탐색 모드에서만 전 종목을 여닫음, w·m·a 가 도움말 밖에서 다 들음, 구간·시장·주체·정렬을 바꿔도 커서가 범위 안, 폭 40~200 × 5화면 × (기본·AMBIGUOUS_WIDE) 줄 폭과 힌트·푸터 넘침, 높이 1~60 배치(`layout`·`screen`), 도움말 마지막 줄 위치 표시, 원장 스크롤이 끝을 지나 쌓이지 않음, 전 종목 화면의 곱·섹터G·종목선정 글자를 **열 정의가 아니라 여기서 따로 셈한 값**과 대조, 전 종목 제목이 잘리지 않음, 합성 페이로드 5종(`_synth_flow`)에서 그리기·키 처리가 안 죽음.

**T — 오늘(`layer_t`).** `today` 존재·기준일 = 끝날·lookback = min(n, 260). 시장 키(전체·개별)×섹터(그 시장에 종목이 있는 섹터 = 칸 집합)×주체(inst·invtrt·penfnd_etc·invpen·forgn·indiv)마다 1일 값 = `_vt_series` 마지막 칸(허용 0.006), 백분위 = `_vt_pct`(최근 260일, 0 아닌 날이 25% 미만이면 결측, 정렬+이분 탐색 중간순위, 허용 0.051), 거래대금·수익률(마지막 날 ret×retw 재가중, 허용 0.002). 시장 합계 = 섹터 마지막 칸 합(허용 0.006×섹터 수+0.011)과 그 백분위(동률 한 칸 여유), 시장 수익률 1·20일 = 섹터 ret×retw 재가중의 기하누적(허용 0.02), 종목 1일 기관 합 ≈ 섹터 마지막 칸. 직전 대비(`change`): 비었으면 이유가 있어야 하고, 옆 폴더에 직전 리포트가 있는데 덮어쓰기 지문이 같으면 비면 안 됨. 있으면 `prev_date` = 끝에서 둘째 날, 오늘 20일 순위(`_vt_ranks`) 재계산, 옆 직전 리포트가 있으면 그 순위·상위 5 들고 남도 재계산. 확정 리포트는 `final_diff` 또는 사유가 있어야 하고, `final_diff.changed`·`market_totals` 의 확정값이 페이로드에서 다시 나와야 하며(`VT_CHECK_VALUES`), `cells_1d` 가 있으면 `_vt_fd_self` 가 기록 안팎의 정합을 본다. 이어 아래 보조 검사를 차례로 부른다.

- `_vt_final_vs_provisional` — 옆 폴더 `<루트>/<기준일>/payload.json`(바꿔 끼우기 전의 게시본)을 잠정으로 읽어 `_vt_final_diff` 로 바뀐 칸·칸 수·시장 합계·1일 칸·극단 들고 남을 다시 세고(`VT_CHECK_RECOUNT`·`VT_CHECK_EXT`), 종목(기관상위) 층(`_vt_stock_final_check`), 견준 리포트의 지위·생성 시각(`VT_CHECK_BASE`, 생성 시각 = 그 payload.json 의 KST mtime), `final_diff.json` = 페이로드의 `final_diff`. 옆 폴더가 이미 확정이면 `_vt_inherited` 가 "확정끼리 견주지 않고 믿을 만한 첫 확정의 기록을 이었는가"(`VT_CHECK_RETRY_*`)를 본다 — 첫 기록의 신뢰는 `_vt_failed_record_why`(옆 `VERIFY_FAILED.txt` 의 `[OK  ]`/`[FAIL]` 줄 파싱)와 `_vt_fd_self` 로 가린다.
- `_vt_revision_check` — `revision_stats` 를 옆 기준일 폴더들(`FINAL.txt` 있고 `VERIFY_FAILED.txt` 없는 폴더의 `final_diff.json` 또는 payload 의 `final_diff`, 없으면 `.revision_seed/<날>.json`)에서 최근 20일까지 모아 날짜·칸 수·상대 수정 폭 중앙값·부호 뒤집힘·상위 3 유지율·시드 표지·종목 층 집계를 다시 센다.
- `_vt_streak_check` — 시장 합계·섹터(미분류·종목 10 미만 제외)의 연속 순매매(부호는 |값| ≥ 1% × 그날 섹터 gross 일 때만), 연속 일수·누적·1년 백분위·같은 길이 이상 연속 횟수, 최장 섹터.
- `_vt_rarity_check` — 시장 일별 배열(종목에서 모은 값) ≈ 섹터 합, 같은 방향 순위·더 큰 날 거리, 최근 20일 섹터 배열.
- `_vt_day_change_check` — 극단 지속 일수(날마다 그날까지의 분포로 다시 잰 보이는 정수 ≥95·≤5 연속), 화면 극단 목록(`FV.today_extremes`) = 같은 규칙으로 센 섹터, 어제와 부호가 바뀐 섹터(크기 문턱 2%·얇은 섹터 제외).
- `_vt_concentration_check` — 거래대금 집중(시장 거래대금의 20% 이상 섹터, 상위 2 종목, 몫, 상위를 뺀 주체 값).
- `_vt_krx_truth` — `krx_truth.json`(네이버 공표 행, 원) ↔ `today.krx_truth`(오차만): 기준일, 공표 수치가 페이로드에 새지 않았는가(`VT_KRX_LEAK_KEYS`), 주체 칸 오차%·부호 반대·시장 합계 오차·칩(`hot`) 판정을 다시 셈. 블록이 skip 이면 SKIP 과 연속 횟수, 3회째부터 WARN.

**W — 웹(`layer_w`).** `node` 가 없으면 "환경" 실패 한 줄을 적고 끝난다. `_w_wording` 이 `numbers.html`·`viewer.html` 의 글(심은 데이터 줄 제외)을 `wording.rendered_page_hits` 로 본다. `_w_run` 이 임시 폴더에 하네스·프로브 JS 를 쓰고 `node h.js <page> <probe>` 를 300초 상한으로 돌려 최소 DOM 에 그린 결과(JSON)를 받는다. 수치표: 창×시장×탐색(닫힘·열림)마다 본표 열 키 = `W_COLS_DEFAULT`(+탐색 열), 칸 글자 = 페이로드 값을 이 파일의 표시 반올림(`_w_rhu` — 0.5 는 0 에서 먼 쪽, `_w_A`·`_w_P`·`_w_N0`·`_w_PI`·`_w_pc`)으로 만든 글자, 정렬(가속 내림차순·얇은 섹터 맨 아래, 동률이 있으면 생략), 증거 표지 = `FV.evidence_at`, 같은 칸의 TUI 글자(ASCII `-` 를 숫자 앞에서만 U+2212 로 바꾸는 `_w_minus`). '오늘' 패널: 시장 4주체 칩, 상위/하위 섹터와 종목 꼬리표, 극단 목록, 잠정 표지, 시장·KRX 지수 수익률 토큰, 연속 순매매·수정 폭 줄, 기관 세부·부호 바뀜·거래대금 집중 — 페이로드와 TUI 첫 화면 함수 둘 다와 맞춘다. `_w_oneday` 는 '오늘 한 장'과 뷰어 '오늘 한눈에'를 `sectorflow.summary` 의 문장·줄과 맞춘다. 뷰어 1일 종목 목록(|inst| 상위 6섹터, 매수·매도 각 6종목 금액·투신·연기금·시총대비, 같은 금액끼리 순서 무시), `_w_viewer_full` 은 프리셋 창×시장×주체마다 KPI 카드·랭킹 막대·전체 표(`_w_viewer_expect` 가 페이로드에서 다시 셈)·종목 층 표지(`FV.name_evidence`)와 TUI 드릴다운 헤더 표지를 본다.

**F — 독립 재계산(`layer_f`).** `scripts/` 함수를 부르지 않고 SQL 로 다시 집계한다(섹터 덮어쓰기 표 `sector_override.sector_sql` 만 producer 와 공유 — "표는 사실이지 계산이 아니다"). ① (시장, 섹터, 날짜)×(4주체·tv) = Σ(수량 × |close|)/1e8 억원, 키움 소스·구간 [첫날, 기준일]. ② 기관 세부 열 같은 방식. ③ 섹터 시총(구간말) = Σ(원 종가 × 그날 주식수)/1e8 — 원 종가는 `supply_demand.close`, 없으면 `daily_bars_raw`, 주식수는 그날 이하 최신 스냅샷에 그 뒤 분할·병합·감자 이벤트를 `1/(1+upd_rt/100)` 로 되감는다. ③-2 종목 시총. ③-3 월별 섹터 시총(각 월 마지막 거래일 합)과 마지막 달 = 구간말. ③-4 권리락 신주 미반영 표지(권리락 비율 ≤ −10%, 100일 이내, 그 뒤 주식수가 1.05배 미만으로만 늘었으면 표지). ④ 섹터 일별 수익률 = Σ(조정 종가 비 수익률 × 전일 시총)/Σ전일 시총, 가중합. ⑤ 종목 창별 집계(7값)와 구간 수익률(조정 종가 일별 수익률의 기하누적, 결측일 0). ⑥ 유니버스 밖(마스터에 없는) 종목 비중 < 20%. ⑦ 원장 구간 합계(창마다 SQL 합, 허용 `TOL_FLOW × W`). ⑧ 한계 §7 의 세 주장(상장폐지로 빠진 거래대금 < 1%, 빠진 금액은 거래소가 큼, 빠진 종목 수는 코스닥이 많음 — 모두 CLAIM), `_f_universe_gap`(KRX 종합 거래대금 대비 유니버스 밖 몫 < 6%, CLAIM), `_f_today_context`(KRX 지수 1·20일 수익률, 금액 근사 오차 = |종가 환산 − VWAP 환산|/VWAP 환산 × 100 의 시장·섹터 최대, `_f_block_suspects` 분봉 밖 거래 목록, 확정·창 밖 재구성이면 전 거래일 자체 바구니를 `regular_close` 로 재서 KRX 지수와 ±0.1%p — 준비율 90% 미만이면 SKIP·연속 WARN), `_f_cap_index_ratio`(시장 시총 ÷ 종합지수의 기준일 하루 변화가 ±3% 를 넘으면 WARN), 섹터 덮어쓰기 표의 종목이 마스터에서 아직 비어 있는가(CLAIM).

**X — 다이제스트(`layer_x` → `digest_mismatches`).** `digest.json`(사실)·`digest.md`(글)를 읽어 기준일·지위(`basis.status_label`), '한눈에' 요약 = `summary.summary_texts` 와 글의 `- ` 줄, 시장 4주체 줄, 가장 큰 주체 = `FV.dominant_of` 이자 |금액| 최대, 섹터 상·하위(금액 순·이름순, 하위는 상위와 겹치지 않음, 글이 3→2→1 로 줄여도 받음), 1년%ile 극단(보이는 정수 ≥95·≤5, 며칠째는 `day_change`, 화면 목록과도 같음, 글은 `VX_CAPS` 어느 판이든), 부호 바뀐 섹터 = `today.day_change.flips`, 20일 상위 변동 = `payload.change` 를 본다. 다이제스트가 없으면 `--layers X` 일 때만 실패, 전 층 실행에서는 건너뛴다.

**M — 수급 지도(`layer_m` → `map_mismatches`).** `map_data_of` 가 `map.html` 의 `const D = {…};` 한 줄(`<\/` 를 되돌림)을 꺼낸다. 창 = `VM_WINDOWS` 중 거래일 이하, 시장 = 전체+개별, 기준일·데모 표지가 페이로드와 같은가. 시장×창마다 `_vm_sums` 가 일별 배열(None 은 0)에서 섹터→주체(4주체·잔여·기관 세부·기관 기타) 창 합을 다시 세고, `_vm_exchange` 가 보기 1 의 섹터 집합(보이는 것 + 꼬리 = 간선 있는 섹터, 겹침 없음), 넘긴·넘겨받은 금액, 섹터 보존식(Σ넘긴 = Σ넘겨받은), 왼쪽·오른쪽 주체 합 = gross, 꼬리 합과 꼬리가 보이는 섹터보다 크지 않음을, `_vm_actor` 가 보기 2(주체별)와 순매수 합계 보존을, `_vm_headline` 이 머리글(가장 큰 순매도·순매수 주체 = `summary.dominant`, |간선| 큰 순 사실)을, 타임랩스 프레임은 그날 하루 값을, `_vm_stream` 이 시간 흐름 띠(구간 Σ|값| 상위 10 + '기타' 합, 허용 0.06)를, `_vm_no_links` 가 섹터→섹터·주체→주체 구조가 데이터 어디에도 없음을, `_vm_text` 가 글(데이터 줄 밖 템플릿 글 + 라벨·머리글)의 금칙어·지도용 피할 말(`wording.map_hits`)을 본다. 지도가 없으면 `--layers M` 일 때만 실패.

### 출력

- stdout: 층 머리 줄, 검사 줄(`  [OK  ] 층 · 이름   detail`, `[FAIL]`, `[OK   ]`/`[CLAIM]`, `[WARN]`), SKIP·정보 줄, 예외 트레이스백(`run_layer`), 끝에 `검사 N건 · 실패 M건 · 문서 주장 어긋남 K건`, 경고 요약, `실패 목록: …` 또는 `전부 통과`. 배치는 stdout+stderr 를 통째로 `VERIFY.txt` 등에 리디렉트하고, 요약 줄의 숫자를 운영 원장(`verify_checks`·`verify_fails`)에 싣는다.
- 파일: `<dir>/CLAIMS.txt`(쓰기 또는 지우기, `write_claims`). 그 밖에는 임시 폴더(W 하네스)만 쓴다.
- 종료코드: 아래 절.

## 호출 관계

**이 파일을 부르는 쪽**

- `scripts/daily_report.sh` — 짓는 폴더에서 세 번: ① `verify_report.py --dir "$BUILD" --db-check --asof "$ASOF" > VERIFY.txt 2>&1`(상한 없음 — 크론 줄의 바깥 timeout 40분만), 실패면 `VERIFY_FAILED.txt` 사본과 두 HTML 머리의 ⚠ 띠, 이미 통과한 게시본이 있으면 새 판을 `.rejected/` 로 비킨다. ② 지도를 지은 뒤 `--layers M > VERIFY_MAP.txt`(상한 `KR_QUANT_MAP_VERIFY_TIMEOUT` 기본 2분), 걸리면 `map.html` 을 지운다. ③ 다이제스트를 지은 뒤 `--layers X > VERIFY_DIGEST.txt`(상한 `KR_QUANT_DIGEST_VERIFY_TIMEOUT` 기본 5분), 걸리면 글·카드를 지운다. `scripts/rebuild_history.py` 는 `daily_report.sh` 를 `KR_QUANT_ASOF` 로 불러 같은 경로를 탄다.
- `scripts/freshness_check.py` — 전 거래일 VERIFY.txt 에서 이 파일이 남긴 표지 글(외부 참값 연속 SKIP 등)을 찾는다(코드 주석과 `tests/test_freshness_check.py` 가 그 짝을 말한다).
- `scripts/trust_page.py` — 머리말에 따르면 VERIFY.txt 요약(통과/전체·문서 주장 어긋남)과 검증 층 목록을 읽는다.
- `scripts/digest.py` — 직접 부르지 않고, 머리말에서 X 층이 글을 다시 맞춘다고 적는다.
- 시험: `tests/test_verify_report.py`·`tests/test_payload_today.py` 가 `importlib` 로 모듈을 올려 층 함수를 직접 부르고, `tests/test_verify_report.py` 한 시험은 `--layers M` 으로 CLI 를 subprocess 로 돌린다. `scripts/verify_merge.py` 가 `tests/mutations.toml` 의 변이를 주입해 이 파일의 검사가 무는지 본다(코드 주석이 변이 `verify-market-*-blind` 를 언급한다).

**이 파일이 부르는 쪽**

- `sectorflow.storage.connect`(B·F), `sectorflow.sector_override.sector_sql`·`SECTOR_OVERRIDE`(F).
- `sectorflow.tui.flow_view`(E·G·H·T·W·X — 렌더 함수·열 정의·`evidence_at`·`today_extremes`·`dominant_of`·`banner_actors` 등), `sectorflow.tui.ledger_view`(G·H·F⑦ — `Model`·`ledger_lines`·`downsample`·`render_text`·`comove_claims` 결과), `sectorflow.tui.flow_app`·`sectorflow.tui.ledger_app`(H — `handle_key`·`_key`·`hint_text`·`layout`·자모 표).
- `sectorflow.summary`(W·X·M — 요약 문장·`fmt_big`·`dominant`), `sectorflow.basis.status_label`(X), `sectorflow.josa.josa`(M), `sectorflow.wording.rendered_page_hits`·`map_hits`(W·M).
- 외부 프로세스: `node`(W, `subprocess.run`, 300초 상한).
- 표준 라이브러리 `curses`(H — 키 상수만, 화면을 열지 않는다).

E·G·H·W 는 **화면 코드를 import 해** 그 렌더 결과를 파싱한다. 값의 정답은 페이로드에서 따로 세지만, 열 정의(`c.fn`)를 기대치로 쓰는 E 층 대조처럼 일부 검사는 화면 코드와 같은 함수를 쓴다(E 머리말이 그 한계를 알고, 시총대비·전 종목 곱은 따로 센 값과 다시 맞춘다).

## 불변식·단위·경계

- **금액 단위는 억원.** 페이로드 유량·시총은 억원이고, F 는 `수량 × |close|`(원) / 1e8 로 맞춘다. `daily_bars.trade_value` 는 백만원이라 `check_trade_value_units` 는 Σ(수량×종가)/1e6 을 Σtrade_value 와 견주고, `_f_today_context` 의 VWAP 환산은 `tv × 1e6 / volume` 이다. `supply_demand` 주체 열은 수량이며 `close` 는 부호가 붙어 올 수 있어 `abs(close)` 를 쓴다.
- **수익률은 조정 종가 비.** `flu_rt` 를 쓰지 않는다(애프터마켓 통합 뒤 이어 곱할 수 없다는 레포 함정). 시총은 원 종가 × as-of 주식수이고 `daily_bars`(수정주가)를 쓰지 않는다. 섹터 일별 수익률 가중은 **전일** 시총이라 첫날은 가중이 빈 섹터가 있고, 그래서 `min_n` 이 `시장 수 × (n−1)` 이다.
- **허용오차는 절대값.** 반올림 자릿수에서 유도한 `TOL_FLOW`·`TOL_CAP`·`TOL_RET` 와 각 검사의 0.006·0.011·0.051 류 값을 쓰고 상대오차를 쓰지 않는다(0 근처 칸 때문 — 머리말). 예외적으로 A3 는 같은 입력·같은 정의의 덧셈 순서 차이라 `1e-9 × (1+|값|)` 을 쓴다.
- **반올림값으로 검산하지 않는다.** A 는 표의 k(소수 3자리) 대신 전정밀도 재적합 k 로 항등식을 보고, 표의 k·b·t 는 별도의 "반올림 편차" 검사로 본다.
- **표시 반올림은 0.5 를 0 에서 먼 쪽으로.** `_w_rhu`·`_vx_rhu`·`_vt_visible` 이 `floor(|v|·10^nd + 0.5 + 1e-9)` 꼴로 따로 적는다. 극단 판정은 "보이는 정수"(소수 1자리 반올림 뒤 다시 정수 반올림) 기준이다.
- **분모 게이트.** 원장 잔여몫·최대일몫은 분모 < `LV._MIN_RATIO_GROSS`(머리말상 1억)면 결측이어야 한다(값이 있으면 실패). 네이버 대조는 시장 거래대금 × 0.2% 게이트, 집중·부호 바뀜은 그날 gross 의 20%·2%, 연속 순매매는 |값| ≥ 1% × gross, 시총이 없으면 가속·%p 는 결측(— 표기)이다.
- **얇은 섹터.** 창 안 거래 종목 10 미만 — A3(`A3_MIN_NAMES`), D⑤(`< 10` 리터럴), W(`cnt < 10` 리터럴)에 세 번 적혀 있다. 적합 표본에서 빠지고 G 를 받지 않는다.
- **빈 비교는 실패.** A3·F(`cmp_abs` 의 `min_n`)·G·W·E 의 여러 검사는 비교 칸이 0 이면 실패로 만든다 — "본 것이 없는데 초록" 을 막는 이 파일의 핵심 규율이다. 다만 T 의 `_vt_ranks` 가 None 이면 `continue` 로 조용히 넘어가는 곳처럼 이 규율이 빠진 검사도 있다(심층 리뷰 9).
- **날짜.** 모든 날짜는 ISO 문자열 비교(`<`·정렬)다. 옆 기준일 폴더는 `\d{4}-\d{2}-\d{2}` 정확 일치만 센다(`.building.N`·`.replaced.N`·`.archive` 제외). 파일 생성 시각은 mtime + 9시간을 UTC 로 포맷한 KST(`_vt_kst_mtime`, 한국은 서머타임이 없어 고정 오프셋이 맞다). `_f_block_suspects` 의 분봉 구간은 `[기준일, 다음 날)` 의 `ts` 비교다.
- **None·NaN.** 일별 배열의 None 은 대부분 0 으로 더한다(`series`·`_vt_series`·`_vm_span`). C 는 float 칸의 Inf/NaN 을 실패로, A 의 t 는 한쪽만 유한하면 실패로 본다. `_spearman`·`ols` 는 분산 0 에서 NaN 을 돌려주고, A2 는 `not (rho > 0.9999)` 로 NaN 도 실패로 잡는다.
- **`--asof` 경계.** B 의 표 전체 검사와 기준일 판정은 그날 이하만 본다. F 는 페이로드의 `dates[0]`~`dates[-1]` 구간으로만 읽어 자연히 그날 이하다(단 `stocks`·`shares_outstanding_history`·`corporate_actions` 는 전체를 읽고 코드에서 날짜로 거른다).
- **KRX 단독 자료.** 이 파일은 NXT 를 다루지 않는다. `_f_today_context` 의 외부 참값은 정규장 종가(`regular_close`) 바구니를 KRX 지수와 맞춰, 통합 종가 기반 화면 수익률과 지수가 같은 날 갈리는 문제를 피한다.

## 오류 처리와 종료 코드

- **종료코드.** `FAILS` 가 비었으면 0, 하나라도 있으면 1. CLAIM·WARN 은 영향이 없다. argparse 오류(필수 `--dir` 없음, 모르는 층)는 2. 이 파일은 75 를 내지 않는다 — 75 는 `daily_report.sh` 가 부속 산출물 실패·확정 미확인에 쓰는 값이다.
- **층 격리.** 각 층은 `run_layer` 안에서 돈다. 예외가 나면 트레이스백을 stdout 에 찍고 `<층>/검사가 끝까지 돌았는가` 실패를 더한 뒤 다음 층으로 간다. 따라서 한 층 중간의 예외는 그 층의 **나머지 검사를 통째로 건너뛰게** 한다(심층 리뷰 4·5).
- **층 밖 예외.** `main` 의 머리(`numbers.html`·`payload.json` 열기, `const D` 정규식, `json.loads`)는 `run_layer` 밖이라 실패하면 트레이스백으로 끝나고(종료 1) 요약 줄이 없다. 배치 원장의 `verify_checks` 가 null 이 된다.
- **DB 오류.** `_f_universe_gap`·`_f_block_suspects` 는 표가 없는 DB(시험 sqlite·BYO)에서 예외를 잡아 롤백하고 SKIP/skip 판정으로 간다. 나머지 SQL 예외는 층 예외로 올라간다. 연결은 정상 경로에서만 `close()` 하고 예외 경로에서는 닫지 않는다(프로세스가 짧아 실제 피해는 작다). DB 접속·문장 상한은 `storage.connect` 의 설정(레포 규칙상 접속 10초·문장 10분)을 따른다.
- **외부 대조 SKIP.** 정규장 종가가 준비 안 됐거나(준비율 90% 미만), 재구성에서 그 뒤 폐지 종목이 끼거나, 네이버 대조 블록이 skip 이면 실패가 아니라 SKIP 줄이다. 확정 리포트 기준으로 연속 3회부터 WARN(`external_skip_streak` 가 옆 폴더 10개까지 거슬러 센다, 대조 줄이 있는 폴더에서 멈춘다).
- **node.** 없으면 W 는 환경 실패 한 줄로 끝난다(그려 보지 않은 채 초록을 내지 않는다). node 비정상 종료는 stderr 마지막 줄로 `RuntimeError`, 300초 초과는 `TimeoutExpired` — 둘 다 W 층 예외로 기록된다.
- **부분 실행.** `--layers` 를 주면 첫 줄에 부분 검증임을 적는다. `--db-check` 인데 DB 가 없으면 F 실패를 먼저 적는다.

## 심층 리뷰

1. **[High] `layer_d` ④ "창이 다르면 값도 다른가" 는 아무 쌍도 비교하지 않는다.** `keys = sorted(D["blocks"])` 는 `"<창>|<시장>"` 문자열을 사전순으로 정렬해 창이 먼저 묶인다(예: `120|거래소`, `120|전체`, `120|코스닥`, `20|거래소`, …). 그런데 루프는 **인접한 두 키의 시장이 같을 때만** 견주고 아니면 `continue` 한다. 시장이 셋(전체·거래소·코스닥)인 정상 리포트에서 인접 키는 언제나 시장이 다르므로(같은 창 안에서는 시장이 다르고, 창 경계에서는 코스닥 → 거래소다) `same` 은 늘 비고 검사는 늘 `[OK  ]` 다. 시나리오: producer 가 창 인자를 계산에 넘기지 않아 5·20·60·120일 블록의 inst 열이 모두 같아져도(머리말이 실제 사례로 든 "민감도 격자" 부류) 이 줄은 초록이다. 시장이 하나뿐인 페이로드에서만 동작한다. 고칠 길: 키를 `(시장, int(창))` 으로 파싱해 시장별로 묶고 창 숫자 순으로 인접 쌍을 견준다. 비교한 쌍 수를 detail 에 적고 0 이면 실패로 만든다(이 파일의 "빈 비교는 실패" 규율). `tests/mutations.toml` 에 "창을 무시하는" 변이를 짝지어 죽은 검사가 다시 생기지 않게 한다.

2. **[Medium] 부분 실행(`--layers M`·`--layers X`)이 전 층 실행의 `CLAIMS.txt` 를 지운다.** `main` 은 `want` 와 무관하게 끝에서 `write_claims(d)` 를 부르고, `write_claims` 는 `CLAIMS` 가 비었으면 옛 `CLAIMS.txt` 를 지운다. 배치 순서는 전 층 검증(G·F 의 CLAIM 을 써서 `CLAIMS.txt` 생성) → 지도 → `--layers M` → 다이제스트 → `--layers X` 다. M·X 층은 CLAIM 을 내지 않으므로 지도나 다이제스트가 만들어지는 평소 날(둘 다 기본 켜짐)마다 `CLAIMS.txt` 가 지워진 채 게시된다. `claim` 머리말이 약속하는 "같은 폴더의 CLAIMS.txt 에만 적는다" 가 운영에서 성립하지 않는다(`[CLAIM]` 줄 자체는 VERIFY.txt 에 남아 있어 정보가 완전히 사라지지는 않는다). 고칠 길: `write_claims` 를 전 층 실행(`not want`)에서만 부르거나, CLAIM 을 낼 수 있는 층(G·F)이 이번 실행에 포함됐을 때만 쓰기·지우기를 한다. 시험: 같은 폴더에 전 층 → `--layers M` 순서로 돌려 `CLAIMS.txt` 가 남는지 본다.

3. **[Medium] `layer_a` 의 항등식 최대오차가 한쪽 방향만 본다.** `upd(key, v)` 는 `abs(v)` 를 쌓지만 호출부가 `v = max(r[...] − 정의 for r in rows)` — 부호 있는 최대값을 넘긴다. 그래서 `a = 임펄스/시총×100`, `예상Δv = k·a + b`, `x = 예상 − 실제`, `x = −(OLS 잔차)`, `U = ½·k·x²` 다섯 줄은 **음의 어긋남이 한 행에만 있고 다른 행이 정확하면** 최대값이 0 이 되어 통과한다. 시나리오: 얇은 섹터 한 행의 U 가 정의보다 작게 실리면(그 행은 Σx=0 표본에도 안 들어간다) A 의 U 줄은 초록이고, A2 의 Spearman 검사도 순서가 안 바뀌면 지나간다. a_idx 는 D③ 이 `abs` 로 따로 보고, exp 의 음의 어긋남은 `x = 예상 − 실제` 쪽의 양의 어긋남으로 드러나 일부는 교차로 잡히지만, U 와 x(얇은 행)는 빈틈이다. 고칠 길: `max(abs(…) for r in rows)` 로 바꾼다. 음의 어긋남 하나를 주입하는 변이를 짝짓는다.

4. **[Medium] `layer_f` ⑧ 생존편향 몫에서 0 나눗셈이면 F 층 뒤쪽이 통째로 빠진다.** `tot_tv = Σout / Σins[m][0]`, `share[m] = out[m][1] / ins[m][0]`, `tot_inst = … / Σins[m][1]` 에 분모 가드가 없다. 그 구간 키움 수급 ⋈ 마스터가 비거나(`ins` 빈 사전) 어느 시장의 합이 0 이면 `ZeroDivisionError` 가 나고, `run_layer` 가 F 를 실패로 적는 것까지는 맞지만 그 뒤의 `_f_today_context`(KRX 지수·근사 오차·분봉 밖 거래·외부 참값), `_f_cap_index_ratio`, 섹터 덮어쓰기 CLAIM 이 **돌지 않는다.** `float(r[1])` 도 SUM 이 NULL 이면 `TypeError` 다. 원인 하나가 무관한 검사 여럿을 지운다. 고칠 길: 분모가 0 이면 해당 CLAIM 을 "잴 수 없음" 으로 적고 계속 간다. 더 넓게는 F 의 하위 절(①~⑧, today·cap-index)을 각각 작은 `run_layer` 단위로 감싼다.

5. **[Low] 그 밖의 층 중단 지점.** `layer_b` 는 4주체 합 검사의 detail f-string 에서 `imb/tv*100` 을 계산해 거래대금 합이 0 이면 `ZeroDivisionError` 로 B 의 나머지(커버리지·종목·DB 대조)가 빠진다. `layer_g` 는 눈금 칸을 `float(cells(…).replace(",", ""))` 로 바로 바꿔, 칸이 잘리거나 `—` 이면 `ValueError` 로 G 의 ③ 원장↔flow 대조와 ④ 실측 주장 검사가 빠진다. `layer_t` 의 `F["tol"]` 은 키가 없으면 `KeyError` 다. 셋 다 "값이 이상하다" 를 "검사가 죽었다" 로 바꾸고 이웃 검사를 지운다. 고칠 길: detail 계산을 가드하고(`tv and imb/tv*100`), 파싱 실패는 그 칸의 불일치로 적는다.

6. **[Low] 잠정 리포트의 "생성 시각" 을 파일 mtime 으로 정한다.** `_vt_kst_mtime(spath)` 가 견준 잠정 `payload.json` 의 mtime 을 `base_built` 의 정답으로 삼고(`VT_CHECK_BASE`·`VT_CHECK_RETRY_FIRST`), `_vt_usable` 은 그 날짜 앞 10자리가 기준일과 같을 때만 수정 폭 표본으로 쓴다. 디스크 복구·폴더 복사(`cp` 기본, mtime 을 안 지키는 동기화)로 mtime 이 바뀌면 확정 재시도의 검증이 실패하거나, 그날이 수정 폭 집계에서 조용히 빠진다. 고칠 길: producer 가 페이로드 안에 생성 시각을 싣게 하고 검증기는 그 값을 옆 폴더 payload 에서 읽는다(mtime 은 보조).

7. **[Low] VERIFY_FAILED.txt 를 다시 파싱하는 신뢰 판정이 출력 형식에 묶여 있다.** `_vt_failed_record_why` 는 `chk` 가 찍는 `[OK  ]`·`[FAIL]` 과 `T · ` 접두, 세 칸 공백 구분, `N건` 꼴 detail 을 정규식으로 다시 읽는다. `chk` 의 출력 형식이나 `VT_CHECK_VALUES` 의 detail 꼴을 바꾸면 "첫 확정 기록을 믿어도 되는가" 판정이 조용히 바뀐다(통과 흔적을 못 찾아 늘 불신 → 재시도가 늘 실패). 고칠 길: 출력 형식을 상수 하나로 묶고, 그 형식으로 쓴 줄을 이 파서가 되읽는 왕복 시험을 둔다.

8. **[Low] 하드코딩된 크기 가정.** A2 ③ 의 문턱 `0.5 × 27 × 블록 수` 는 섹터 27개를 가정한다(섹터 표가 바뀌거나 BYO 지도처럼 섹터가 적으면 문턱이 어긋난다 — 실제 행 수 합을 써야 한다). `layer_a` 의 "검사한 블록 수 ≥ 8" 과 블록당 8행 하한, E 의 조합 하한 30·60, G 의 200 도 같은 부류다. 얇은 섹터 문턱 10 은 세 곳(`A3_MIN_NAMES`, D⑤ 리터럴, W 리터럴)에 따로 있다. 독립 사본이라는 설계는 존중하되 이 파일 안에서는 한 상수를 쓰는 편이 낫다.

9. **[Low] 조용한 통과가 남은 자리.** T 의 직전 대비 순위 검사는 `_vt_ranks` 가 None(어느 섹터든 계열이 20일보다 짧음)이면 `continue` 해서 비교 0 건이어도 `[OK  ]` 다. W 의 본표 순서 검사는 정렬 키에 동률이 하나라도 있으면 블록 전체의 순서 검사를 건너뛴다. D⓪ 은 첫 블록만 본다. 이 파일이 다른 곳에서 지키는 "비교 0 건이면 실패" 와 어긋난다. 고칠 길: 비교 수를 detail 에 적고, 0 이면 실패 또는 명시적 SKIP 줄로 바꾼다. 동률 블록은 동률 쌍만 빼고 순서를 본다.

10. **[Low] 죽은 코드와 어긋난 머리 주석.** `layer_c` 안의 `_cells(table_id)` 는 정의만 있고 불리지 않는다. `layer_d(D, P, html)` 의 `html` 은 쓰이지 않는다. `# ── C. 계산` 구획 주석이 `layer_d` 바로 위에 있고 `layer_c` 는 G 뒤에 있어, 파일 순서가 층 이름 순서와 다르다. `layer_f` ⑥ 주석은 레포에 없는 GUARDRAILS 문서(§4.1)를 가리킨다. 모듈 독스트링의 층 목록에 A2·C 순서와 X·M 이후 추가된 층의 배선(`LAYERS`)이 맞는지 사람이 따로 맞춰야 한다. 고칠 길: `_cells` 와 `html` 인자를 지우고, 구획 주석을 실제 함수 위로 옮기고, 없는 문서 참조를 `docs/formulas.md` 등 있는 문서로 바꾼다.

11. **[Low] 자원 처리.** `json.load(open(…))`·`open(…).read()` 를 여러 곳(main, T 의 옆 폴더 payload·final_diff.json·시드, X, W 하네스 파일 쓰기)에서 컨텍스트 관리자 없이 쓴다 — CPython 에선 즉시 닫히지만 `-W error::ResourceWarning` 환경이나 다른 구현에서는 경고·누수다. DB 연결(B·F)은 예외 경로에서 닫히지 않는다. 층마다 `sys.path.insert(0, …/src)` 를 반복해 같은 경로가 여러 번 쌓인다. 고칠 길: `with` 로 바꾸고, `connect` 를 `try/finally` 로 감싸고, 경로 삽입은 모듈 머리에서 한 번만 한다.

12. **[Low] `main` 의 머리가 층 격리 밖이다.** `numbers.html`·`payload.json` 중 하나가 없거나 `const D` 줄이 없으면 층에 들어가기 전에 트레이스백으로 끝나 요약 줄(`검사 N건 · 실패 M건`)이 없다. 배치는 종료 1 로 실패를 알지만 원장의 검사 수가 null 이 되고, VERIFY_FAILED.txt 에 실패 목록 대신 트레이스백만 남는다. `--layers M`·`X` 만 돌릴 때도 `numbers.html` 을 파싱하고, 전 층 실행은 쓰지 않을 `map.html` 을 미리 읽는다. 고칠 길: 입력 읽기를 `chk("입력", …)` 로 감싸 요약 줄을 늘 찍고, 층이 필요로 하는 입력만 늦게 읽는다.

13. **[Info] 전역 가변 상태.** `FAILS`·`CHECKS`·`CLAIMS`·`WARNS`·`REPORT_DIR` 는 모듈 전역이고, H 층은 `FV.AMBIGUOUS_WIDE` 를 바꿨다가 `finally` 로 되돌린다(올바르다). 시험은 `importlib` 로 모듈을 새로 올리거나 `FAILS.clear()` 로 버티지만 `CHECKS`·`CLAIMS`·`WARNS` 는 안 지운다. 한 프로세스에서 두 리포트를 검증하는 도구(예: 일괄 재검증)를 만들면 결과가 섞인다. 고칠 길: 결과 수집기를 객체로 만들어 층에 넘긴다.

14. **[Info] W 하네스의 실행 격리.** `_W_HARNESS` 는 페이지 스크립트를 `vm.runInContext` 로 돌린다. `vm` 은 보안 경계가 아니다(컨텍스트 안 코드가 생성자 체인으로 호스트 `process` 에 닿을 수 있다). 지금은 이 레포가 지은 페이지만 돌리므로 실제 피해는 없지만, 페이지에 심는 종목·섹터 이름(벤더 자료)이 스크립트로 해석되지 않게 하는 이스케이프는 producer 쪽 책임으로 남는다. 페이지 스크립트는 첫 `<script>` 부터 마지막 `</script>` 까지를 탐욕 정규식으로 잡아, 템플릿에 스크립트 블록이 둘 이상 생기면 그 사이 HTML 까지 JS 로 해석하려 해 W 가 예외로 끝난다. 다른 보안 측면은 깨끗하다 — SQL 은 값마다 자리표(`ph`)를 쓰고 f-string 에 끼우는 것은 상수 표 이름·자리표 개수뿐이며, 셸을 거치지 않는 `subprocess.run` 목록 인자만 쓴다.

15. **[Info] 성능.** H 층의 폭 전수(161폭 × 5화면 × 2환경)와 높이 전수, G 층의 8폭 × 시장 × 구간 × 주체 렌더, T 의 `_vt_extreme_days`(극단 칸마다 날마다 정렬 — 칸당 O(n² log n), 머리 주석대로 끝이 극단인 칸만 돈다), W 의 node 실행 최대 4회(각 300초 상한)가 비용의 대부분이다. 전 층 실행에는 배치 쪽 상한이 따로 없고 크론 줄의 40분 상한만 걸린다. 지금 크기에서 문제라는 증거는 이 리뷰 범위에 없다.

16. **[Info] 설계상의 트레이드오프(결함 아님).** E 층의 숫자 열 대조는 맞출 값을 열 정의 `c.fn` 에서 얻으므로 "열 정의 자체가 틀린" 결함은 못 잡는다 — 이 파일은 그 빈틈을 E 의 시총대비 재계산, H 의 전 종목 곱 따로 셈, W 의 페이로드 직접 반올림으로 메운다. F 는 섹터 덮어쓰기 표를 producer 와 공유하는데, 그 표가 사실 목록이라 계산 경로의 독립성은 유지된다. `--db-check` 없이 도는 A~E·G·H·T·W 는 머리말이 밝히듯 페이로드 안의 정합만 본다.

## 테스트 커버리지

이 리뷰는 검색 도구 없이 시험 파일을 직접 열어 확인했다. 확인한 범위:

- `tests/test_verify_report.py` — H 층(`layer_h`)의 g·Home/G·End 검사가 짧은 목록에서 조용하고 끝이 한 칸 모자라면 여전히 무는지, 커서 범위 검사의 출발점, 못 본 화면 표기, `_live`·`_key_ints` 의 출발 커서 규칙; B 층의 `check_market_presence`(정상·빈 시장·조용한 날)와 `layer_b`(DB 없이 — 업종지수 커버리지가 WARN 이고 FAIL 이 아님); `comove_table` 의 빈 시장 처리; `run_layer` 의 예외 격리; M 층 전반(`map_mismatches` 가 지은 지도에서 초록이고 flowmap 을 부르지 않음, 칸·보존식·꼬리·주체별 보기·타임랩스·머리글·구조·피할 말·시간 흐름 띠 변조를 잡음, `--layers M` CLI 의 지도 유무별 종료코드).
- `tests/test_payload_today.py` — 머리말대로 `build_payload` 결과를 T 층이 따로 다시 세어 맞추는지와, 값을 틀리게 바꾸면 T 가 빨개지는지 본다.
- `tests/test_freshness_check.py` — 코드 주석상 이 파일의 SKIP 표지 글과 짝을 맞춘다.
- `scripts/verify_merge.py` + `tests/mutations.toml` — 선언된 변이를 주입해 검사가 무는지 본다(이 파일의 어느 검사에 변이가 선언돼 있는지는 이 리뷰에서 전수 확인하지 못했다).

빈틈(위 파일들에서 직접 부르는 시험을 찾지 못한 것):

- **D 층 ④** — 심층 리뷰 1 의 죽은 검사는 시험이 있었다면 드러났을 부류다. 3시장 블록 페이로드에서 창이 다른 블록의 inst 를 같게 만들어 실패가 나는지 보는 시험이 필요하다.
- **A 층 한쪽 방향 최대오차**(심층 리뷰 3) — 음의 어긋남 하나를 주입하는 시험.
- **부분 실행과 `CLAIMS.txt`**(심층 리뷰 2) — 전 층 → `--layers M` 순서 시험.
- A·A2·A3·C·E·G 층의 개별 검사, W 층(node 필요), F 층(DB 필요 — sqlite 픽스처로 `supply_demand`·`stocks`·`daily_bars*`·`shares_outstanding_history`·`corporate_actions`·`sector_index` 최소 스키마를 깔면 CI 에서 돌릴 수 있다), X 층 `digest_mismatches`(`tests/test_digest.py` 가 다이제스트 쪽을 시험하지만 이 리뷰가 연 앞부분에서는 검증기를 올리지 않았다).
- 층 중단 경로(심층 리뷰 4·5)와 `main` 머리의 입력 결손(심층 리뷰 12).

## 개선 제안

1. **D 층 ④ 를 살린다**(심층 리뷰 1) — 시장별로 묶어 창 숫자 순으로 견주고, 비교 쌍 수 0 이면 실패. 변이 하나를 `tests/mutations.toml` 에 더한다.
2. **`write_claims` 를 전 층 실행에서만** 부른다(심층 리뷰 2) — 배치가 매일 `CLAIMS.txt` 를 잃는 문제를 닫는다. 왕복 시험을 둔다.
3. **A 층 항등식을 `max(abs(…))` 로** 고친다(심층 리뷰 3) — 한 줄 수정이고, 음의 어긋남 변이로 고정한다.
4. **F 층을 하위 절 단위로 격리**하고 ⑧ 의 분모를 가드한다(심층 리뷰 4) — 한 절의 예외가 외부 참값·근사 오차 대조를 지우지 않게 한다. B·G·T 의 detail·파싱 예외도 같은 방식으로(심층 리뷰 5).
5. **"비교 0 건이면 실패" 규율을 남은 자리까지** 넓힌다(심층 리뷰 9) — T 순위, W 순서, D⓪.
6. **잠정 리포트 생성 시각을 페이로드에 싣는다**(심층 리뷰 6) — mtime 의존을 없앤다.
7. **입력 읽기를 층 격리 안으로** 옮기고 요약 줄을 늘 찍는다(심층 리뷰 12).
8. **상수 정리** — 얇은 섹터 10, 섹터 수 27 가정, 출력 형식 문자열을 이 파일 안에서 한 곳씩으로(심층 리뷰 7·8).
9. **정리 작업** — 죽은 `_cells`·쓰이지 않는 `html` 인자 삭제, 구획 주석 위치, 없는 문서 참조 교체, `with`·`try/finally`·경로 삽입 한 번(심층 리뷰 10·11).
10. **F 층 sqlite 픽스처 시험** — DB 없이 CI 에서 독립 재계산 경로(단위 환산·전일 가중·주식수 되감기)를 고정한다.

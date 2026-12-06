# src/sectorflow/tui/flow_view.py

역할 — 섹터 자금흐름 TUI(`sw-flow`)의 **순수 렌더 계층**이다. curses 를 import 하지 않고, 리포트 페이로드(`numbers.html` 안의 `const D`)와 화면 상태(`State`)를 받아 "정확히 폭 W 칸인 문자열 행 목록"과 색칠 좌표(시작 표시칸, 폭, 역할)를 돌려준다. 그리기와 키 입력은 `src/sectorflow/tui/flow_app.py` 가 맡고, 여기는 "무엇을 그릴지"만 정한다. 같은 폭 계산·폭 단계 고르기·도움말 렌더·힌트바 자르기·열 자르기 규칙을 자금 원장 화면(`src/sectorflow/tui/ledger_view.py`)이 재사용하므로, 이 파일은 두 TUI 의 공용 표시 규칙의 정본이기도 하다. 첫 화면("오늘의 수급") 문장은 `src/sectorflow/summary.py` 와, 값 표시 규칙(반올림·지위 라벨·수익률 라벨)은 `src/sectorflow/basis.py` 와 공유해 웹 두 장·다이제스트와 같은 글자를 내도록 짜여 있다. 파일은 약 3,600줄이고 그중 1/3 가까이가 설계 근거를 적은 주석·독스트링과 도움말 본문(`HELP`)이다.

## 공개 인터페이스

### 재수출(basis 에서 가져와 이 모듈 이름으로도 읽힌다)

- `BASIS_HELP`, `DATA_BASIS_SHORT`, `DEMO_MARK`, `NOT_TESTED_NOTE`, `PCT_HI`, `PCT_LO`, `RET_LABEL`, `RET_LABEL_PROV`, `RET_LABEL_PROV_SHORT`, `RET_LABEL_SHORT`, `pct_int`, `ret_label`, `rhu`, `status_label`, `truth_gap_label` — 정의는 `src/sectorflow/basis.py`. `flow_app` 은 `ret_label` 을 여기서 가져간다.

### 폭 계산과 자르기

- `AMBIGUOUS_WIDE: bool` — 환경변수 `KQ_AMBIGUOUS_WIDE` 가 비어 있지 않고 `0/false/no/off` 가 아니면 참. East Asian Width 'A' 글자를 2칸으로 센다. **import 시점에 한 번** 읽는다.
- `cell_width(ch: str) -> int` — 한 글자의 표시 폭. EAW 'W'·'F' 는 2, 'A' 는 `AMBIGUOUS_WIDE` 일 때 2, 나머지 1.
- `cell_len(text: str) -> int` — 표시 칸 수의 합.
- `tier_for(tiers: tuple[str, ...], width: int) -> str` — 폭에 온전히 들어가는 가장 긴 단계, 없으면 마지막 단계.
- `clip(text: str, width: int) -> str` — 넘치면 말줄임표(`…`)를 붙여 자른다(이름 열 전용).
- `pad(text: str, width: int, right: bool = False) -> str` — 표시 폭 기준으로 채우고, 넘치면 소리 없이 자른다.
- `view_width(term_width: int) -> int` — 터미널 폭 − 1(curses 오른쪽 아래 칸 문제). 최소 1.
- `fit_widths(widths: list[int], total: int) -> int` — 열 사이 공백 1칸을 세어 온전히 들어가는 열 개수. 첫 열은 늘 남긴다.
- `span_at(widths: list[int], i: int) -> tuple[int, int]` — i 번째 열의 (시작 표시칸, 폭).
- `col_span(cols: list[Col], header: str) -> tuple[int, int] | None` — 헤더 이름으로 열 좌표.
- `color_spans(line: str) -> list[tuple[int, int, str]]` — 색칠 구간(역할 `up`·`down`·`mark`). 표시 칸 좌표.
- `is_section(line: str) -> bool` — 도움말의 구역 제목 줄(`──` 로 시작)인가.
- `scroll_mark(first: int, shown: int, total: int) -> str` — `" 1-14/27 "` 꼴 위치 표시. 다 보이면 빈 글.

### 숫자 서식

- `fmt_amt(v) -> str` — 억원 정수, 부호 필수, 천 단위 쉼표. None 은 `—`.
- `fmt_pct(v, nd: int = 2) -> str` — 부호 필수 소수 `nd` 자리.
- `fmt_conc(v) -> str` — 최근집중 표시. ±`CONC_CAP` 를 넘으면 `>999`·`<-999`.
- `fmt_big(v) -> str` — |값| 이 1조(10,000억) 이상이면 `조` 단위 소수 1자리, 아래는 `억`.
- `spark(vals, cells: int = 8) -> str` — 누적 경로 스파크라인(브라유 4단계, 0 을 범위에 넣음, 짧으면 왼쪽을 빈 브라유로 채움).

### 상수(창·주체·정렬·문턱)

- `WINDOWS = ("1", "5", "20", "60", "120", "종합")`, `ONE_DAY = "1"`, `THIN_MIN = 10`, `MARKET_ORDER = ("거래소", "코스닥")`.
- `TREND_SEGS` — 중첩 누적창을 겹치지 않는 구간(`120-60`·`60-20`·`20-5`·`5`)으로 차분하는 표. `TREND_ARROW = "->"`, `TREND_ACTORS = (("invtrt","투신"),("penfnd_etc","연기금"))`.
- `INST_ONLY` — 기관 회귀에서만 나오는 키(`exp`·`x`·`U`·`P`·`xdot`·`xddot`·`G`·`G_pass`).
- `ACTORS = (("inst","기관"),("forgn","외국인"),("indiv","개인"),("etc","기타법인"))`.
- `SORTS`(섹터 표 정렬 13종), `NAME_SORTS`(종목 목록 정렬 11종).
- `EXPLORE_WINDOWS`, `EXPLORE_SORTS`, `EXPLORE_NAME_SORTS`, `EXPLORE_COLS`, `EXPLORE_LABEL_TIERS` — 탐색 모드(`e`)에서만 닿는 자리와 표지.
- `CONC_WIN = "5"`, `CONC_MIN_DEN = 1.0`(억), `CONC_MIN_SHARE = 0.5`(%), `CONC_CAP = 999.0` — 최근집중의 분자 창·분모 하한·목록 몫 하한·표시 상한.
- `COL_INVTRT`, `COL_PENFND` — 투신·연기금 열 헤더.
- `CUM_CUT = 80.0` — 누적 기여율 가로줄 지점(%).
- `CAP_PENDING_MARK = "!"` — 권리락 신주 미반영 표지.
- `TODAY_KO`, `BANNER_WIN = "20"`, `FLIP_MIN_SHARE = 0.02`, `BANNER_ACTORS`, `CTX_WINDOWS = ("1","20")`, `MARKET_DETAIL`, `DETAIL_SHARE_MIN = 0.10`, `KRX_TRUTH_KO`, `HELP_WRAP_W = 76`, `DOMINANT_FROM`, `BANNER_STOCKS = 2`, `STREAK_KO`, `FLIP_NOTE`, `BANNER_DISCLAIMER`, `STALE_DAYS = 4`.
- `Col = namedtuple("Col", "header width right fn")` — 열 정의(헤더·폭·정렬·값 함수 `fn(r, st) -> str`).
- `SPARK`, `SPARK_EMPTY` — 스파크라인 글자(브라유, EAW 'N').
- `SORT_COL`, `NAME_SORT_COL` — 정렬키 → 헤더 이름(하이라이트용).
- `COL_PAIRS = (("참여율[%]", "거래대금[억]"),)` — 같이 있어야 뜻이 있는 열 짝.
- `DETAIL_INDENT = " "`, `TREND_COL_W = 9`, `NAMES_NOTE`.
- 증거 표지: `B_MEAS`, `B_NONE`, `B_G`, `B_X`, `B_NEG`, `BADGES`, `B_SHORT`, `EV_TESTED`, `EV_TESTED_SCORE`, `EV_MARKET`, `MARKET_NOTE`, `EV_TRUST_NOTE`, `EVIDENCE`, `NAME_EV`, `NAME_EV_COLS`, `ONE_DAY_BLANK`. 웹 템플릿(`scripts/templates/sector_numbers.html`·`scripts/templates/sector_flow.html`)의 같은 표와 검사가 대조한다.
- 도움말·힌트·푸터: `IME_NOTE`, `HELP`(최종적으로 `HELP_BODY + BASIS_HELP`), `HELP_BODY`, `HELP_TITLE_TIERS`, `HINT_DESC`, `FOOTER_TIERS`, `FOOTER_DRILL_TIERS`, `FOOTER_EXPLORE_TIERS`, `FOOTER_DRILL_EXPLORE_TIERS`, `FOOTER_ALL_TIERS`, `FOOTER_COMBINED_TIERS`, `HELP_FOOT_TIERS`, `FOOTER`, `FOOTER_DRILL`(옛 이름).

### 페이로드 해석 함수

- `segment_flows(win: dict, key: str) -> list[tuple[str, float | None]]` — 중첩 창을 겹치지 않는 구간으로 차분. 결측은 결측으로 번진다.
- `sector_actor_win(d: dict, sector: str, markets, key: str) -> dict` — 섹터의 창별(5·20·60·120) `key` 합을 종목 값에서 더한다. 이 파일 안에서는 부르지 않는다.
- `absent_row(r: dict) -> bool` — `n_all == 0` 이고 `cap` 이 없으면 참(그 시장에 종목이 없는 섹터 행).
- `cap_pending_note(d: dict, mkts: list, sector: str) -> str` — 권리락 미반영 종목 수 꼬리글.
- `reversal_flags(st: State) -> list[tuple[str, float, float]]` — 최근 5일 부호가 직전 15일과 반대인 섹터(판정 불가 라벨).
- `block_items(names: list[dict]) -> list[str]`, `block_note(d: dict) -> str | None` — 분봉 밖 거래 항목·판정 못 한 몫.
- `unclassified_count(d: dict, markets: list[str]) -> int` — `(미분류)` 종목 수.
- `today_extremes(d, market, actor) -> tuple[list[str], list[str]]` — 1년 %ile ≥95·≤5 섹터(`summary.extreme_lists` 위임).
- `day_flip_items(d, market, actor) -> list[str] | None`, `day_flip_title(d) -> list[str]` — 어제와 부호가 바뀐 섹터와 그 제목 후보.
- `market_detail_items(d, market) -> list[str] | None` — 기관 세부(금투·투신·연기금)와 분모 게이트를 건 `금투÷기관`.
- `concentration_items(d, market) -> list[str] | None` — 거래대금 집중 섹터 항목.
- `change_items(d, market, actor) -> list[str] | None`, `change_title(C: dict) -> list[str]` — 직전 리포트 대비 상위 N 의 들고 남.
- `final_diff_line(d) -> str | None`, `final_diff_help(d) -> list[tuple[str, str]]`, `final_top_changes(d, n=3) -> list[str]`, `final_extreme_changes(d, market, actors) -> list[str]` — 잠정 → 확정 변경 요약.
- `krx_truth_help(d) -> list[tuple[str, str]]` — 네이버 시장값 대조 절(기본 꺼진 기능을 켠 리포트에만).
- `help_entries(st: State) -> list[tuple[str, str]]` — `HELP_BODY` + 리포트별 절(접어서) + `BASIS_HELP`.
- `banner_actors(d, market) -> list[tuple[str, str]]`, `dominant_of(d, market) -> str | None` — 첫 화면 주체와 그날 최대 순매매 주체.
- `day_stocks(d, markets, actor) -> dict` — 섹터 → [(종목명, 그날 순매수)] 금액 큰 순.
- `sector_day_ret(d, market) -> dict` — 섹터 → 그날 수익률.
- `revision_tiers(d) -> list[str] | None`, `revision_line(d) -> str | None` — 잠정 리포트의 잠정→확정 수정 폭 줄.
- `streak_items(d, market, short=False) -> list[str] | None`, `streak_prefix(market) -> str` — 연속 순매매 줄.
- `demo_mark(d) -> str` — 합성 데모 표지(제목 줄 맨 앞).
- `elapsed_note(asof: str, today: date | None = None) -> str` — 기준일이 오늘이 아니면 경과 일수.
- `basis_line(width: int, elapsed: str = "") -> str` — 첫 화면 둘째 줄(자료 범위).
- `status_chip(d) -> str` — 지위 라벨 + `⚠ 경고` 들.
- `report_warnings(report_dir: str, asof: str) -> list[str]` — 폴더의 `VERIFY_FAILED.txt` 와 더 뒤 기준일 폴더의 `INCOMPLETE.txt` 를 읽어 경고 목록을 낸다.
- `no_report_help(prog: str) -> str`, `staleness_warning(asof, today=None) -> list[str]`, `missing_report_hint(report_dir: str) -> str` — 리포트가 없거나 묵었을 때의 안내.
- `flows_only_folder(report_dir: str) -> bool` — 폴더의 `payload.json` 이 수급만(`flows_only`)인가.

### 화면 조립 함수

- `summary_lines(st, width) -> list[str]` — 첫 화면 맨 위 사실 요약(`summary.summary_texts`).
- `banner_lines(st, width) -> list[str]` — 첫 화면 전체. `today` 가 있으면 `_banner_today`, 없으면 `_banner_20d`.
- `banner_view(st, width, height) -> list[str]` — 높이에 맞춰 제목·마지막 면책 줄을 남기고 가운데를 `st.brow` 부터 보인다. **`st.brow` 를 고쳐 쓴다.**
- `header_lines(st, width) -> list[str]` — 표 위 두 줄(제목·상태 칩, 구간·시장·주체·정렬·메타).
- `table_cols(st, width) -> list[Col]`, `table_head(header, st) -> str`, `table_lines(st, width, height) -> tuple[list[str], list[bool], int]`, `sort_span(st, width)` — 섹터 표.
- `names_cols(explore=False) -> list[Col]`, `fit_names(width, explore=False) -> list[Col]`, `name_sort_span(st)`, `names_lines(st, width) -> tuple[list[str], int]` — 종목 목록(드릴다운).
- `detail_lines(st, width) -> list[str]`, `detail_title_span(st, width)` — 표 아래 상세 패널과 그 첫 줄 이름 좌표.
- `all_cols() -> list[Col]`, `all_lines(st, width) -> tuple[list[str], int]` — 전 종목 화면(탐색 모드 `t`).
- 증거: `scope_note(days) -> str`, `name_evidence(actor, kind, window) -> str`, `name_badge(text) -> str`, `names_window(st) -> str`, `name_head(header, st) -> str`, `evidence_at(key, window, actor="inst", market=EV_MARKET) -> tuple[str, str] | None`, `sort_evidence(st, key)`, `evidence_for(header, section="sector")`.
- 도움말·힌트: `help_desc(entries, name) -> str`, `hint_desc(header) -> str`, `hint_line(head, desc, width) -> str`, `help_lines(width, offset, height, entries=None, title_tiers=HELP_TITLE_TIERS, label_w=10) -> tuple[list[str], int]`.
- 푸터: `footer_tiers(drill=False, allv=False, combined=False, explore=False) -> tuple[str, ...]`, `footer_line(width, ...) -> str`.

### `State` 클래스

`State(data: dict)` — 화면 상태. 생성자에서 `data["blocks"]` 의 키(`"<창>|<시장>"`)로 시장 목록을 만든다(`전체` → `MARKET_ORDER` 순 → 나머지 가나다순). 기본 창은 20일.

- 필드: `d`, `markets`, `wi`, `mi`, `ai`, `si`, `row`, `drill`, `allv`, `arow`, `drow`, `nsi`, `help`, `help_back`, `hrow`, `rev`, `nrev`, `explore`, `banner`, `brow`. 내부 캐시 필드 `_rows_ck/_rows_v`, `_lead_ck/_lead_v`, `_asum_ck/_asum_v`, `_trust_ck/_trust_v`, `_trustw_ck/_trustw_v`, `_picks_ck/_picks_v`, `_legacy_v` 는 `getattr` 로 지연 생성된다.
- 속성: `window`, `market`, `actor`, `sort_key`, `name_sort`, `has_today`, `sortable`, `legacy_names`.
- 상태 전이: `cycle(what: str, step: int = 1)`(`"w"`·`"m"`·`"a"`·`"s"`·`"ns"`; 탐색 전용 자리는 건너뜀, `ns` 외에는 `row = 0`), `goto_window(win: str)`, `toggle_explore()`.
- 데이터: `rows() -> list[dict]`(캐시), `effective_sort(rows) -> tuple[str, bool]`, `empty_reason() -> str`, `block_meta() -> str`, `selected() -> dict | None`, `names() -> list[dict]`(캐시 없음), `combined_windows() -> list[str]`, `trusted_recent() -> dict`, `trusted_window() -> dict`, `all_picks() -> list[dict]`(캐시).
- 클래스 상수: `SORT_FALLBACK = ("accel","flow","ret")`, `COMBINED_WIN = "20"`, `PICK_MIN_TV = 100.0`(억).

CLI 서브커맨드·argparse 옵션 — 해당 없음(라이브러리 모듈이다. CLI 는 `src/sectorflow/tui/flow_app.py`).

## 데이터 흐름

이 모듈은 DB·네트워크를 읽지 않는다. 입력은 셋이다.

1. **페이로드 dict** — `flow_app.load` 가 `reports/<기준일>/numbers.html` 의 `const D = {...};` 를 JSON 으로 읽어 넘긴다. 생산자는 `scripts/sector_flow.py`(페이로드) → `scripts/sector_numbers.py`(수치표)다. 금액은 이미 **억원**(순매매 수량 × 종가 근사, 종목 집계는 0.1억 반올림), 수익률은 %, 가속은 %p, 1년 %ile 은 0~100 이다. 이 파일은 단위를 바꾸지 않는다.
2. **환경변수** — `KQ_AMBIGUOUS_WIDE`(import 시점 한 번).
3. **파일 시스템**(경고·안내용) — `report_warnings` 가 `<폴더>/VERIFY_FAILED.txt` 존재와 형제 폴더 `<더 뒤 기준일>/INCOMPLETE.txt` 존재를, `missing_report_hint` 가 `<폴더>/INCOMPLETE.txt` 내용을, `flows_only_folder` 가 `<폴더>/payload.json` 의 `flows_only` 를 읽는다.

읽는 페이로드 키(주요):

- `asof`, `demo`, `final`, `finalized`, `finalize_unverified`, `rebuilt`, `report_warnings`(앱이 덧붙임), `n_by_sector[시장]["(미분류)"]`.
- `blocks["<창>|<시장>"]` = `{from, to, k, t, rows: [...]}`. 행 키: `sector`, `n_all`, `thin`, `cap`, `cap_idx`, `inst`·`forgn`·`indiv`·`etc`(억), `pct1y[주체]`, `spark[주체]`, `ret`(%), `tv`, `x`, `xddot`, `P`, `G`, `G_pass`.
- `combined[시장]` = `{windows, rows: [{..., per, pass_n}]}`.
- `names[코드]` = `{name, sector, market, cap, cap_pending, win: {"1"|"5"|"20"|"60"|"120": {inst, forgn, indiv, etc, tv, invtrt, penfnd_etc, ret}}}`.
- `today` = `{date, lookback, sectors[시장][섹터]{주체: {v, pct}, invpen, tv, ret}, market[시장]{net{주체:{v,pct}}, ret{"1","20"}, approx_gap{pct, sector_max}}, krx_index, block_suspects, krx_truth, day_change, concentration, streaks, approx_gap_warn}`.
- `change`, `change_reason`, `final_diff`, `final_diff_reason`, `revision_stats`.

변환 순서(섹터 표 한 프레임):

```
payload dict ──► State(d)
                   │  cycle / goto_window / toggle_explore  (키 처리는 flow_app)
                   ▼
State.rows()  캐시 키 = (wi, mi, ai, si, rev)
   └─ _rows_uncached()
        ├─ 종합 창: combined[시장].rows + _leads() + _actor_sums()  (정렬 없음)
        ├─ 1일 창: _today_rows()  ← today.sectors[시장], names[*].win["1"] 개수, 5일 블록 cap_idx
        └─ 그 밖:  blocks["창|시장"].rows
        → absent_row 제외 → _project(r)  (선택 주체로 flow·accel·pct·spark·top·trust5·trustw)
        → effective_sort()  (키가 전멸이면 accel→flow→ret 폴백)
        → 정렬 키 (thin, 값 없음, ±값)  : 얇은 섹터·결측은 늘 맨 뒤
   ▼
header_lines / table_lines / detail_lines / sort_span / footer_line
   └─ table_cols → _fit(fit_widths) → Col.fn → pad → 정확히 width 칸
   ▼
문자열 행 목록 + color_spans 좌표 ──► flow_app 이 curses 로 그림
```

드릴다운(`names()`): 선택 섹터 → `names` 전수 순회(시장·섹터·창 필터) → 행마다 `flow`·`tv`·`cap`·`part`(= flow ÷ tv × 100)·`a`(= flow ÷ cap × 100)·`invtrt`·`penfnd`·`conc`(`_conc`: 5일 ÷ 이 창 × 100)·`ret`·`rrel`(종목 − 섹터 수익률) → `_gate_conc`(목록 Σ|순매수| 의 0.5% 미만이면 최근집중을 비움) → `_attach_pick`(관문 셋 + 네 순위 평균, 탐색 점수) → `NAME_SORTS` 로 정렬(기본 |순매수| 내림차순, 역순은 부호 오름차순, 결측은 늘 맨 뒤) → `_attach_cum`(순매수 절댓값 정렬에서만 누적 몫과 80% 가로줄).

전 종목(`all_picks`): `rows()` 의 각 섹터에 `G` 가 있으면 `row` 를 잠시 그 섹터로 옮겨 `names()` 를 만들고, `pick` 이 있는 종목만 `both = G × pick` 로 모아 내림차순. 끝나면 `row`·`drill` 을 `finally` 에서 되돌린다.

첫 화면(`banner_lines`): 제목(`_banner_title`) → 자료 범위·경과(`basis_line`·`elapsed_note`) → 사실 요약(`summary_lines`) → `_banner_today`(시장 4주체 순매수와 %ile · 기관 세부 · 경고 칩 · 달라진 것 · 시장 맥락 수익률 · 미분류 · 잠정 수정 폭 · 연속 · 거래대금 집중 · 섹터 상위·하위 3 · 극단) 또는 `_banner_20d` → 최근 5일 부호 반전 목록과 판정하지 않는다는 주석 → 면책 줄(`BANNER_DISCLAIMER`). `banner_view` 가 높이에 맞춰 잘라 제목·면책을 늘 남긴다.

출력: 문자열 목록(각 줄 정확히 `width` 칸), 색칠 좌표, 정수(헤더 줄 수·도움말 전체 줄 수). 파일을 쓰지 않고 표준 출력에도 쓰지 않는다. 종료 코드 — 해당 없음.

## 호출 관계

이 리뷰는 셸·검색 도구 없이 파일을 직접 읽어 확인한 범위만 적는다.

부르는 쪽:

- `src/sectorflow/tui/flow_app.py` — 표·드릴다운·전 종목·도움말·첫 화면·힌트·푸터 렌더 함수 전부와 `State`, `view_width`, `flows_only_folder`, `missing_report_hint`, `no_report_help`, `report_warnings`, `staleness_warning` 을 import 한다.
- `src/sectorflow/tui/ledger_view.py` — `HELP_TITLE_TIERS`, `MARKET_ORDER`, `cell_len`, `cell_width`, `fit_widths`, `fmt_amt`, `help_desc`, `demo_mark`, `help_lines`, `hint_line`, `missing_report_hint`, `no_report_help`, `pad`, `report_warnings`, `scroll_mark`, `staleness_warning`, `status_chip`, `tier_for` 를 재사용한다.
- `src/sectorflow/tui/ledger_app.py` — `color_spans`, `is_section`.
- `scripts/verify_report.py` — 독스트링이 E 층(그려진 글자 = 열 정의가 내는 값, 폭 80·120·200), H 층(듣는 키와 적힌 키), W 층(웹 칸을 TUI 와 대조)을 말하고, `tests/mutations.toml` 의 H 층 항목(전 종목 끝 키·커서 범위)이 이 화면 상태를 다룬다.
- `scripts/demo_shots.py` — tmux 160×45 에서 `sw-flow` 프로세스를 띄워 README 그림을 찍는다(프로세스 수준 호출).
- `scripts/verify_merge.py` — `--only render,pty` 로 이 모듈을 덮는 검사를 돌리고 `tests/mutations.toml` 의 변이를 주입한다.
- 검사: `tests/test_tui_flow_view.py`, `tests/test_tui_user_facing.py`, `tests/test_tui_smoke.py`, `tests/test_tui_ledger_view.py`(공용 규칙 대조), `tests/test_viewer_page.py`(`NAME_EV` 대조, 독스트링 기준).
- `src/sectorflow/summary.py` 는 주석에서 `flow_view.DOMINANT_FROM` 과 같은 넷이라고만 적고 import 하지 않는다(의존 방향은 flow_view → summary).

부르는 것:

- `sectorflow.summary`: `sector_rank`, `extreme_lists`, `dominant`, `summary_texts`.
- `sectorflow.basis`: 위 재수출 목록.
- 표준 라이브러리: `json`, `os`, `re`, `unicodedata`, `collections.namedtuple`, `datetime.date`.

## 불변식·단위·경계

- **모든 렌더 함수의 출력 줄은 정확히 `width` 표시 칸이다.** `pad` 가 마지막에 채우거나 자른다. 숫자가 자릿수 중간에서 잘리는 것을 막으려고 열은 `fit_widths` 로 **열 경계에서** 떨어뜨리고, 목록 줄은 `_items_line`(항목 경계, `외 N`)·`_fold_items`(항목 경계에서 접기)·`_wrap_words`(공백에서 접기)로 다룬다. 문구는 `tier_for`·`_first_fitting` 으로 단계별로 줄인다.
- **폭은 표시 칸이다.** 한글 2칸, U+2212 1칸, 'A' 글자는 `AMBIGUOUS_WIDE` 일 때만 2칸. 색칠 좌표(`color_spans`·`col_span`·`detail_title_span`)도 표시 칸이다.
- **`view_width` 의 −1 은 앱 한 곳에서만 뺀다.** `fit_names` 의 `width` 는 이미 뷰 폭이다.
- **결측은 0 이 아니다.** `segment_flows`·`_sector_trusted`(값이 하나도 없는 섹터는 키 자체가 없음)·정렬(결측은 역순에서도 맨 뒤)·`_conc`(분모 1억 미만·5일·1일 창이면 None)가 이 규칙을 따른다. 예외는 심층 리뷰 1번.
- **분모 게이트**: 최근집중(`CONC_MIN_DEN` 1억 절대 하한 + `CONC_MIN_SHARE` 목록 몫 0.5%), 금투÷기관(`DETAIL_SHARE_MIN` 4주체 Σ|금액| 의 10%), 부호 반전(`FLIP_MIN_SHARE` 목록 Σ|5일| 의 2%), 선정점수 관문(누적 80% 안·순매수 > 0·투신 ≥ 0·연기금 ≥ 0·거래대금 ≥ 100억·세 값이 다 있음·후보 2개 이상). 참여율(`part`)은 `tv` 가 참일 때만 계산하고, 열 단계에서 `COL_PAIRS` 로 거래대금 열과 함께만 보인다.
- **얇은 섹터**(`thin`, 10종목 미만)는 정렬과 무관하게 맨 아래이고 글자 표지 `~` 를 단다(색에만 싣지 않는다). 1일 창은 블록이 없어 `THIN_MIN` 으로 직접 센다.
- **주체 일관성**: `_project` 가 한 행의 `flow`·`accel`·`pct`·`spark`·`top` 을 모두 선택 주체에서 꺼낸다. 기관 회귀값(`INST_ONLY`)은 주체를 바꿔도 기관 기준이고, 탐색 모드 헤더 줄이 그 사실을 적는다.
- **종합 창의 대표 창은 20일**(`COMBINED_WIN`)이다. 견인주·4주체 합·상대수익 기준선·드릴다운 목록이 모두 20일을 본다.
- **캐시 키는 값을 바꾸는 상태 전부**여야 한다: `rows()`·`all_picks()` 는 `(wi, mi, ai, si, rev)`, `_leads` 는 `(창, 시장, 주체)`, `_actor_sums` 는 `(20, 시장)`, `trusted_recent` 는 `mi`, `trusted_window` 는 `(mi, 창)`. 페이로드 `d` 는 State 수명 동안 바뀌지 않는다고 가정한다.
- **반올림**: 표시 반올림은 `rhu`(0.5 는 0 에서 먼 쪽, 웹 JS 와 같은 연산). `_sector_trusted` 는 합의 이진 잔차를 백만분의 1억 아래에서 지운다(`+0`·`-0` 갈림 방지). `fmt_amt` 의 부호는 반올림 전 원값에서 읽으므로 −0.3억은 `-0` 으로 적힌다(방향을 남기는 의도로 읽힌다).
- **날짜·시간대**: `elapsed_note`·`staleness_warning` 은 `date.today()`(실행 호스트의 지역 날짜)와 `asof`(KST 거래일 ISO 문자열)의 달력일 차이를 센다. `report_warnings` 는 폴더 이름을 ISO 문자열 비교(`n > asof`)로 가른다 — `YYYY-MM-DD` 형식이라 사전순 = 시간순이다.
- **None/빈 값**: 렌더 함수 대부분이 `.get(...) or {}` 로 방어해 옛 리포트(필드 없음)에서도 `—` 로 남는다. `legacy_names` 는 "키가 아예 없음"과 "값이 0"을 가른다. NaN 은 다루지 않는다 — 페이로드는 JSON 이라 NaN 이 오면 `json.loads` 가 받아들이지만(파이썬 기본) 비교·정렬 결과는 정의되지 않는다. 생산자가 NaN 을 싣지 않는다는 전제에 기댄다.
- **탐색 모드 격리**: `explore` 가 꺼져 있으면 `cycle` 이 탐색 전용 창·정렬을 건너뛰고, `table_cols`·`names_cols` 가 `EXPLORE_COLS` 를 빼고, `toggle_explore` 가 끌 때 탐색 자리에서 기본 자리로 되돌린다. 섹터 지표·점수는 앞날 증거가 없거나 판정 불가라는 검정 결과(`docs/validation/2026-11-08-results.md`, `docs/validation/2026-11-08-usefulness-results.md`)를 증거 표지가 따라 적는다.

## 오류 처리와 종료 코드

- 이 모듈은 예외를 일으키도록 설계된 곳이 거의 없다. 명시적으로 잡는 것은 셋이다: `elapsed_note`·`staleness_warning` 의 `ValueError`(기준일 파싱 실패 → 빈 결과), `report_warnings` 의 `os.listdir` `OSError`(→ 형제 폴더 검사 생략), `flows_only_folder` 의 `OSError`·`ValueError`(→ False).
- `missing_report_hint` 는 `INCOMPLETE.txt` 를 열고 읽는 데서 예외를 잡지 않는다(심층 리뷰 7번).
- 대괄호 접근으로 페이로드 계약에 의존하는 자리가 있다: `State.__init__` 의 `data["blocks"]`·`k.split("|")[1]`, `_rows_uncached`·`block_meta`·`_actor_sums` 의 `self.d["blocks"]`, `header_lines` 의 `d['asof']`, `_gap_chips` 의 `row['total_pct']`·`g['pct']`·`sm['sector']`, `concentration_items` 의 `r['top']`·`t['name']`·`r['market_share_pct']`, `_stock_detail_lines` 의 `cp['date']`·`cp['rt']`, `final_diff_help` 의 `t['market']` 등. `flow_app.load` 가 `asof`·`blocks` 만 문 앞에서 검사하므로 나머지 계약이 깨지면 curses 안에서 예외가 난다.
- 상태를 바꾸는 렌더 함수: `banner_view` 는 `st.brow` 를 범위 안으로 고쳐 쓰고, `all_picks` 는 `row` 를 잠시 바꾼 뒤 `try/finally` 로 되돌린다. 부분 실패 시에도 `row`·`drill` 은 복원된다.
- 종료 코드 — 해당 없음(라이브러리). 종료는 `flow_app` 이 정한다.

## 심층 리뷰

1. **[Medium] `State.names` — 주체 값이 없는 종목의 시총대비가 `0` 으로 채워진다.**
   같은 dict 안에서 `part` 는 `(v / tv * 100) if (tv and v is not None) else None` 으로 결측을 지키는데, `a` 는 `((v or 0) / cap * 100) if cap else None` 이라 `v` 가 None 이어도 시총만 있으면 `0.0` 이 된다. 이 저장소의 규칙(0 은 "0 또는 미보고", None 은 "모름" — 값이 없는 것은 작은 값이 아니다)과 어긋난다.
   실패 시나리오: 어떤 종목의 그 창 `win[w]` 에 선택 주체 키가 없거나 null 인 페이로드(예: 특정 주체 수집이 빠진 종목). 드릴다운의 `시총대비[%p]` 칸에 `+0.00` 이 찍히고, `a` 로 정렬하면 이 행이 "값 없음"으로 맨 뒤에 가지 않고 0 근처 종목들 사이에 섞인다. `순매수[억]` 칸은 `—` 인데 옆 칸은 `+0.00` 이라 한 행이 두 말을 한다.
   제안: `"a": (v / cap * 100) if (cap and v is not None) else None`. `tests/test_tui_flow_view.py` 에 주체 값이 None 인 종목의 `a` 가 None 이고 정렬에서 맨 뒤인지 보는 검사와 `tests/mutations.toml` 변이(`v or 0` 되살리기)를 같이 넣는다.

2. **[Low] `_wrap_help` — 세 줄 이상으로 접히는 항목의 들여쓰기가 계단처럼 커진다.**
   접을 때마다 `lead` 를 정하는 식이 `lead + "  " if not out[-1][1].startswith(lead + "  ") else lead` 다. `out[-1]` 은 방금 넣은 `lead + cur` 이고 `cur` 는 `desc.split()` 으로 이은 낱말이라 공백으로 시작하지 않으므로, 이 판정은 접을 때마다 참이 된다. 첫 이어지는 줄에 두 칸, 그다음 줄에 네 칸, … 이 붙는다. 의도는 "이어지는 줄에 두 칸을 한 번만 더한다"로 읽힌다.
   실패 시나리오: `final_diff_reason`·`krx_truth.reason`·`krx_truth.label` 처럼 길이를 모르는 글이 76칸 기준으로 세 줄 이상이면 셋째 줄부터 두 칸씩 더 밀린다. 극단적으로 긴 글에서는 `lead` 가 계속 커져 한 줄에 낱말 하나만 남고, 결국 `help_lines` 의 `pad` 가 오른쪽을 자른다.
   제안: 원래 들여쓰기 `lead0` 를 루프 밖에 두고, 이어지는 줄은 늘 `lead0 + "  "` 을 쓴다. 세 줄 이상 접히는 입력으로 모든 이어지는 줄의 들여쓰기가 같은지 보는 검사를 단다.

3. **[Low] `name_sort_span` — 실제로 그려진 열이 아니라 자르기 전 열 목록에서 좌표를 낸다.**
   `sort_span` 은 `_fit(table_cols(st, width), width)` 에서 찾는데, `name_sort_span(st)` 은 폭을 받지 않고 `names_cols(st.explore)` 전체에서 찾는다. 화면은 `fit_names(width, ...)` 로 폭을 넘는 열을 떨어뜨리고 `COL_PAIRS` 짝이 깨지면 `참여율[%]` 도 뺀다.
   실패 시나리오: 좁은 터미널에서 `참여율` 정렬(`part`)이나 `시총` 정렬을 고르면 그 열이 화면에 없는데도 앱(`flow_app._draw`)이 헤더 줄의 빈칸 구간을 정렬 색으로 칠한다. 사용자는 아무 헤더도 없는 자리에 색 띠를 본다. 좌표가 화면 폭을 넘으면 `chgat` 이 `curses.error` 를 내고 조용히 삼켜진다.
   제안: `name_sort_span(st, width)` 로 바꿔 `col_span(fit_names(width, st.explore), header)` 를 쓴다. 정렬 열이 잘린 폭에서 None 을 내는지 보는 검사를 단다.

4. **[Low] `combined` 페이로드 방어가 함수마다 다르다.**
   `combined_windows` 는 `(self.d.get("combined") or {})` 로 null 을 견디지만 `empty_reason`·`_rows_uncached`·`block_meta`·`table_cols` 는 `self.d.get("combined", {}).get(...)` 이다. 키가 있고 값이 `null` 이면 `None.get` 으로 `AttributeError` 가 난다.
   실패 시나리오: 생산자가 종합을 못 만든 날 `"combined": null` 을 싣는 쪽으로 바뀌면, 탐색 모드에서 종합 창으로 가는 순간 TUI 가 curses 안에서 트레이스백으로 죽는다. 지금 생산자가 늘 dict 를 싣는지는 이 리뷰에서 확인하지 않았다.
   제안: 한 곳(`State` 의 작은 헬퍼, 예: `_combined()`)에서 `(self.d.get("combined") or {}).get(self.market)` 로 읽고 네 자리가 그것을 쓴다.

5. **[Low] `final_diff_help` — 반올림 규칙이 저장소 정본(`rhu`)과 다르다.**
   변경 목록의 `old`·`new`·`diff` 를 `f"{v:+,.2f}"` 로 적는다. `src/sectorflow/basis.py` 의 `rhu` 독스트링이 바로 이 서식(이진 표현을 따라 반올림)이 웹·다이제스트와 끝자리가 갈린 원인이라고 적어 둔 것이다.
   실패 시나리오: 차이가 소수 셋째 자리 `5` 로 끝나는 칸(예: 0.125억)에서 TUI 도움말과 다른 표면의 같은 칸이 끝자리 하나 다르게 보인다. 값 결함은 아니지만 "같은 숫자는 한 규칙"이라는 저장소 원칙을 깬다.
   제안: `f"{rhu(v, 2):+,.2f}"` 처럼 `rhu` 를 먼저 거친다. `fmt_pct(v, 2)` 는 쉼표가 없으므로 쉼표가 필요하면 작은 헬퍼를 둔다.

6. **[Low] `missing_report_hint` — 안내 파일을 읽는 데서 예외를 잡지 않는다.**
   `INCOMPLETE.txt` 가 있으면 `open(..., encoding="utf-8")` 로 읽는데 `UnicodeDecodeError`·`PermissionError` 를 잡지 않는다. 이 함수는 `flow_app.load` 와 `ledger_view` 쪽 로더가 `SystemExit` 메시지를 **조립하는 도중**에 부른다.
   실패 시나리오: 손으로 고친 안내 파일이 UTF-8 이 아니거나 권한이 없으면, "리포트를 찾을 수 없다" 안내 대신 생 트레이스백이 나온다. 같은 로더가 `numbers.html` 의 `UnicodeDecodeError` 는 일부러 문장으로 바꿔 두었으므로 규율이 어긋난다.
   제안: `(OSError, UnicodeDecodeError)` 를 잡아 `"\n  수집 미완 표지(INCOMPLETE.txt)가 있으나 읽지 못했다"` 같은 한 줄을 낸다.

7. **[Low] 성능 — `State.names` 는 캐시가 없고 한 프레임·한 키에 여러 번 돈다.**
   `names()` 는 부를 때마다 `names` 전체(수천 종목)를 훑고, 관문·점수·정렬·누적을 다시 한다. 드릴다운 한 프레임에서 `names_lines`·`detail_title_span`·`_stock_detail_lines` 가 각각 부르고, 키 처리에서 `flow_app.handle_key`(`m = len(st.names())`)와 `_keep_selection`(앞뒤 두 번)이 또 부른다. `rows()`·`all_picks()` 는 같은 이유로 이미 캐시를 갖고 있다. 이 밖에 `cell_width` 는 글자마다 `unicodedata.east_asian_width` 를 부르고, `_wrap_words` 는 공백 후보마다 앞부분 전체의 `cell_len` 을 다시 센다(줄 길이에 대해 제곱).
   실패 시나리오: 느린 SSH 호스트에서 드릴다운 커서 이동마다 같은 계산이 4~6번 반복돼 반응이 둔해진다. 정확성 문제는 아니다.
   제안: `names()` 에 `(wi, mi, ai, row 의 섹터, nsi, nrev)` 키 캐시를 두거나, 관문·점수까지의 결과를 `(wi, mi, ai, 섹터)` 로 캐시하고 정렬만 매번 한다. `cell_width` 에 `functools.lru_cache` 를 붙이는 것도 값싸다(`AMBIGUOUS_WIDE` 가 import 시점 상수라 캐시가 안전하다 — 검사가 이 값을 바꿔 가며 부른다면 캐시 무효화가 필요하므로 검사 쪽을 먼저 확인한다).

8. **[Low] `elapsed_note`·`staleness_warning` — 실행 호스트의 지역 날짜를 쓴다.**
   `date.today()` 는 호스트 시간대의 날짜다. 기준일은 KST 거래일이다.
   실패 시나리오: 호스트가 UTC 이면 KST 오전 0~9시 사이에 날짜가 하루 이르게 잡혀 `N일 전` 이 하루 적게 나오고, `STALE_DAYS` 경고가 하루 늦게 뜬다(예: 월요일 아침에 금요일 리포트를 보면 3일 전이 아니라 2일 전).
   제안: `datetime.now(ZoneInfo("Asia/Seoul")).date()` 를 기본값으로 쓴다(`zoneinfo` 는 표준 라이브러리라 stdlib 전용 원칙을 깨지 않는다).

9. **[Info] `State._today_rows` — 종목 수 세기와 1일 목록의 판정이 미묘하게 다르다.**
   `_today_rows` 는 `ONE_DAY in (nm.get("win") or {})`(키 존재)로 세고, `names()` 는 `if not w: continue`(값이 참)로 거른다. 독스트링은 "Enter 로 여는 1일 목록의 길이와 같다"고 말한다. `win["1"]` 이 빈 dict 인 종목이 있으면 종목[수] 칸이 목록보다 크다. 지금 생산자가 빈 dict 를 싣는지는 확인하지 않았다. 같은 판정 함수 하나를 두 곳이 쓰면 사라지는 차이다.

10. **[Info] 낡은 독스트링·주석.**
    `names()` 독스트링은 "시총 대비 순매수(%p) 큰 순"이라 적지만 기본 정렬은 |순매수| 내림차순(`NAME_SORTS` 첫 항목 `flow`)이다. `rows()` 독스트링의 "미실현 막대의 최댓값"은 막대가 숫자 열로 바뀐 뒤 남은 말이다. 이 파일의 주석은 대체로 최신이지만, 이 두 곳은 읽는 사람을 옛 동작으로 이끈다.

11. **[Info] 죽은 코드·쓰이지 않는 인자.**
    `table_lines(st, width, height)` 의 `height` 는 쓰이지 않는다(앱이 `rows_avail + 1` 을 넘기지만 전 행을 만든다). `table_cols(st, width)` 의 `width` 도 쓰이지 않는다(독스트링이 의도라고 밝힌다). `_ranked_line` 마지막 `return pad(prefix, width)` 는 단계 목록의 마지막이 `k == 0` 이라 닿지 않는다. `State.__init__` 의 `WINDOWS.index("20") if "20" in WINDOWS else 0` 의 조건은 늘 참이다. `sector_actor_win` 은 이 파일 안에서 부르지 않는다.

12. **[Info] 가독성 — 이름의 이중 쓰임과 우회 import.**
    - `HELP` 를 정의한 뒤 `HELP_BODY = _with_evidence(HELP)`, `HELP = HELP_BODY + BASIS_HELP` 로 같은 이름을 다시 묶는다. 모듈을 위에서부터 읽는 사람은 `HELP` 가 날 문구 목록이라고 생각하기 쉽다. 날 목록을 `_HELP_SRC` 처럼 따로 부르면 혼동이 사라진다.
    - `_NUM = __import__("re").compile(...)` — `re` 는 이미 맨 위에서 import 했다.
    - `trusted_recent` 이 `CONC_WIN`(최근집중의 분자 창)을 "5일 열"의 창으로 빌려 쓴다. 한쪽 상수를 바꾸면 다른 열의 뜻이 조용히 바뀐다. `TRUST_RECENT_WIN = "5"` 처럼 따로 두는 편이 안전하다.
    - `day_stocks` 는 `ONE_DAY` 대신 문자열 `"1"` 을 쓴다.
    - `_banner_today` 는 `revision_line(d)` 로 있는지 본 뒤 `revision_tiers(d)` 를 다시 계산한다.

13. **[Info] `trusted_window` — 1일 창에서 섹터마다 출처가 갈릴 수 있다.**
    1일 창은 `today.sectors[시장][섹터].invpen.v` 로 덮어쓰되 그 값이 None 인 섹터는 종목 합(0.1억 반올림의 합)이 남는다. 같은 열 안에서 두 출처가 섞인다. 독스트링이 지적한 반올림 갈림(첫 화면과 1억 차이)이 그 섹터에서만 되살아난다. 값이 None 이면 열도 결측으로 두는 편이 "같은 숫자는 한 출처" 원칙에 맞다.

14. **[Info] `cell_width` — 폭 0 글자를 1칸으로 센다.**
    결합 문자(EAW 'N' 이지만 표시 폭 0)·폭 0 공백·제어 문자를 1칸으로 센다. 종목명은 벤더 마스터에서 오므로 이런 글자가 들어오면 그 행이 밀린다. 지금 데이터에서 일어나는지 확인하지 않았다. `unicodedata.combining(ch)` 이 0 이 아니거나 범주가 `Mn`·`Me`·`Cf` 면 0 을 돌려주는 분기를 더하면 막힌다(기본값 바이트 동일성은 검사로 확인해야 한다).

15. **정확성 — 확인했고 문제없는 자리.**
    - `_attach_pick` 의 모집단 경계(80% 를 처음 넘긴 행 포함)와 `_attach_cum` 의 가로줄이 같은 정렬·같은 총량을 쓴다. 동률은 두 쪽 모두 안정 정렬이라 같은 순서다. `_rank` 의 분모 `len(vals) - 1` 은 후보가 2개 이상일 때만 불리므로 0 이 되지 않는다.
    - `_wrap_words` 는 매번 `cut > len(indent)` 이라 문자열이 줄어 반드시 끝난다.
    - `banner_view` 의 스크롤 하한과 `flow_app.banner_key` 의 끝 판정이 같은 식(`len(body) - room`)이다.
    - `rows()` 캐시 키는 정렬 결과를 바꾸는 상태를 모두 담는다. `explore` 는 `toggle_explore` 가 `si`·`wi` 를 고쳐 키에 반영되므로 따로 넣지 않아도 된다.

16. **보안·동시성.**
    네트워크·셸·DB 를 부르지 않는다. 파일 읽기는 사용자가 준 리포트 폴더와 그 부모 폴더 목록(`os.listdir`)뿐이고 쓰기는 없다. 배치가 폴더를 통째로 바꿔 끼우는 동안 `report_warnings` 가 형제 폴더를 볼 수 있으나, 존재 여부만 보므로 일관성 문제는 경고 한 줄의 유무에 그친다. 단일 스레드 앱이라 `all_picks` 의 임시 상태 변경은 경쟁이 없다.

## 테스트 커버리지

검사 이름은 `tests/mutations.toml` 의 guard 목록과 각 검사 파일 머리를 읽어 확인했다(전수 검색은 하지 않았다).

- `tests/test_tui_flow_view.py` — 표 행 폭 불변식(창 × 시장 × 폭), 통과 마커·소수점 정렬, 전 조합 렌더, 빈 데이터, 서식(`fmt_amt`·`fmt_pct`), U+2212 폭, `color_spans` 좌표·날짜 비오염, 도움말이 그려지는 모든 열을 설명하는지, 헤더가 열 폭에 잘리지 않는지, 도움말 라벨 정렬·폭 80, `is_section`, 푸터 단계, `tier_for` 공용화, `fit_widths`·`span_at`(변이 `fit-widths-*`·`span-at-*`), 원장과 같은 자르기 규칙, `AMBIGUOUS_WIDE` 켬·끔, 주체 전환 시 파생 칸 전부가 따라가는지(`actor-mixing`), 종목 정렬 방향, 정렬 폴백 표지, 전 종목 끝 키, `report_warnings`, 상태 칩, 투신+연기금 5일 열, 종합 4주체 출처.
- `tests/test_tui_user_facing.py` — 선정점수 정렬·최근집중 관문 순서, 순매수 역순, 종목 패널, 창·주체·시장 키에서 섹터 유지, 위치 표시, 헤더가 숫자를 자르지 않음, 종합 푸터, 통과 분모, 순매도 상위에 매수 종목이 끼지 않음, 4주체 줄이 선택 주체를 남김, 묵은 리포트 경고, 종목 없는 섹터 제외, 빈 종합의 이유.
- `tests/test_tui_smoke.py` — pty 에서 실제 curses 경로(이 모듈은 간접으로 지난다).
- `tests/test_tui_ledger_view.py` — 원장 화면이 같은 폭·자르기·도움말 렌더 규칙을 쓰는지(공용 함수 회귀).
- `tests/test_viewer_page.py`, `tests/test_report_pages.py` — 웹 표의 증거 표지·문턱이 이 모듈 상수와 같은지(독스트링 기준).

눈에 띄는 공백:

- 주체 값이 None 인 종목의 `a`(심층 리뷰 1번).
- 세 줄 이상 접히는 `_wrap_help` 입력(2번).
- 좁은 폭에서 정렬 열이 잘렸을 때 `name_sort_span`(3번).
- `combined: null` 페이로드(4번), `final_diff_help` 의 경계 반올림(5번), 읽을 수 없는 `INCOMPLETE.txt`(6번).
- `elapsed_note` 의 시간대 경계(8번) — 지금은 `today` 인자로 날짜를 주입하는 검사만 가능하고 기본값 경로는 시간대에 기댄다.

## 개선 제안

1. `State.names` 의 `a` 를 결측 보존으로 고치고 검사·변이를 단다(1번). 저장소 규칙 위반이라 가장 먼저다.
2. `name_sort_span` 에 폭을 받아 `fit_names` 결과에서 좌표를 내게 한다(3번). `flow_app._draw` 의 호출부도 함께 바꾼다.
3. `_wrap_help` 의 이어지는 줄 들여쓰기를 고정한다(2번).
4. 페이로드 `combined` 읽기를 한 헬퍼로 모으고, `flow_app.load` 의 문 앞 검사를 대괄호로 집는 키 전부로 넓힌다(4번·오류 처리 절). 원장 로더가 이미 같은 처방을 했다(`tests/mutations.toml` 의 `ledger-load-guard-narrower-than-bracket-access`).
5. `final_diff_help` 의 숫자를 `rhu` 로 거친다(5번), `missing_report_hint` 의 읽기 예외를 문장으로 바꾼다(6번).
6. `names()` 캐시와 `cell_width` 캐시로 드릴다운 반응을 줄인다(7번).
7. 날짜 계산을 KST 고정으로 바꾼다(8번).
8. 낡은 독스트링·죽은 인자·`HELP` 이중 묶기·`__import__("re")`·`CONC_WIN` 차용을 정리한다(10~12번). 동작 변화가 없으므로 렌더 바이트 동일성을 검사로 확인한 뒤 한 커밋으로 묶는다.

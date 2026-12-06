# src/sectorflow/tui/ledger_view.py

자금 원장 TUI(`sw-ledger`)의 순수 렌더 층이다. curses 를 import 하지 않고, 리포트 폴더의 `payload.json` 을 읽어 (날짜, 시장, 섹터, 주체) 순매수를 주체 × 섹터 이분 그래프의 인접행렬(원장), 섹터별 누적 경로(전개), 섹터쌍 상관 히트맵과 순환이동 널(동시성), 그리고 이 화면이 주장하지 않는 것(한계) 네 화면의 문자열 행으로 바꾼다. 화면 그리기·키 입력은 `src/sectorflow/tui/ledger_app.py` 가 하고, 폭 계산(`cell_width`·`cell_len`·`pad`)·단계 고르기(`tier_for`)·도움말 렌더(`help_lines`)·시장 순서(`MARKET_ORDER`)는 `src/sectorflow/tui/flow_view.py` 의 것을 다시 쓴다. 설계 근거는 `docs/superpowers/specs/2026-08-29-money-flow-ledger.md` 이고, 섹터 → 섹터·주체 → 주체 흐름은 주변합으로 식별되지 않아 그리지 않는다는 원칙이 파일 전체를 지배한다. 표준 라이브러리만 쓴다.

## 공개 인터페이스

상수(화면 정의)

| 이름 | 뜻 |
|---|---|
| `ACTORS` | 4주체 `(키, 화면 이름)` — 개인·외국인·기관·기타법인 순. 표 금액 열 순서이자 `a` 순환 순서다. |
| `ACTOR_KEYS` | `ACTORS` 의 키만 — `("indiv", "forgn", "inst", "etc")`. |
| `WINDOWS` | 구간 `(5, 20, 60, 120, 260)` 거래일. 1일 창은 일부러 없다. |
| `VIEWS` | 화면 `ledger`·`timeline`·`comove`·`limits`(원장·전개·동시성·한계). |
| `SORTS` | 정렬 `abs`·`actor`·`name`·`spike`·`n`. |
| `BANNER_TIERS`, `BANNER` | 최하단 '관측/미관측' 배너의 폭 단계와 가장 긴 단계. |
| `SPARK_SIGNED`, `SPARK` | 0 을 세로 가운데 고정한 부호 스파크라인 글자(브라유 5단계)와 그 글자 모음. |
| `BLOCK_FULL`, `BLOCK_L`, `BLOCK_R` | 반칸 발산 막대 글자(브라유). |
| `THIN_N` | 얇은 섹터 문턱 10종목. |
| `SPIKE_MARK_MULT` | 최대일몫이 균등의 몇 배를 넘으면 `!` 를 붙이나(3). |
| `LEDGER_MIN_W`, `TIMELINE_MIN_W` | 원장(71)·전개(48)의 최소 폭. |
| `LEDGER_NARROW_TIERS`, `TIMELINE_NARROW_TIERS`, `NARROW_ALSO_TIERS`, `NARROW_ALSO_NO_TIMELINE_TIERS` | 폭이 모자랄 때의 안내 문구 단계. |
| `TIMELINE_NOTE_TIERS` | 전개 둘째 헤더 줄(가운데가 0 이라는 읽는 법). |
| `HEAT_RAMP`, `HEAT_UNDEF` | 히트맵 세기 글자(브라유 점 개수)와 '잴 수 없음' 칸(` ?`). |
| `COMOVE_LEGEND_TIERS` | 히트맵 범례 세 줄의 폭 단계. |
| `LIMITS` | 한계 화면 본문(자리표 `{C3}` 등 포함). |
| `COMOVE_TOKENS` | 한계·도움말에 오늘 잰 값을 끼울 자리표 다섯. |
| `HELP_LABEL_W` | 도움말 라벨 열 폭(12). |
| `LEDGER_HELP` | 원장 도움말 `(이름, 설명)` 목록 + `BASIS_HELP`. |
| `HELP_FOOT_TIERS` | 도움말 푸터 단계. |
| `LEDGER_HINT_DESC` | 힌트바 전용 짧은 열 설명. |
| `HINT_COMOVE_TIERS`, `HINT_LIMITS_TIERS` | 동시성·한계 화면 힌트바. |
| `STATUS_INDENT` | 상태줄 들여쓰기(상태줄과 강조 좌표가 같이 본다). |
| `FOOTER_TIERS`, `FOOTER`, `FOOTER_LABELLED`, `FOOTER_KEYS` | 키 안내 푸터 단계와 기준 단계. |
| `BOTTOM_GAP`, `GAP_MIN_BODY` | 표와 하단 세 줄 사이 여백과, 여백을 두고도 남아야 할 본문 줄 수. |

함수

| 시그니처 | 뜻 |
|---|---|
| `banner_for(width: int) -> str` | 그 폭에 온전히 들어가는 가장 긴 배너. |
| `load(report_dir: str) -> dict` | `payload.json` 을 읽고 형식을 문 앞에서 검사, `report_warnings` 를 붙여 돌려준다. 실패는 `SystemExit`. |
| `residual(cell: dict, i: int) -> float` | `−Σ(4주체)` — 싣지 않는 주체의 순매수 추정치. |
| `spark_scale(values) -> float` | 스파크라인 끝 칸의 값 = 그려지는 점들의 `max|v|`. |
| `spark(values) -> str` | 누적 경로를 부호 스파크라인으로. |
| `downsample(values, n) -> list` | 묶음마다 끝점을 뽑아 `n` 점으로 줄인다(정수 산술). |
| `signed_bar(value, scale, half) -> str` | 0 을 가운데 둔 반칸 해상도 막대, 폭은 늘 `2*half`. |
| `neg_frac(values) -> float or None` | 음의 상관 쌍 비율, nan 은 분자·분모에서 뺀다. |
| `Model(data)` | 화면 상태 + 파생 계열(아래). |
| `header_lines(mo, width) -> list[str]` | 맨 위 두 줄(날짜·지위 칩, 화면·구간·시장·주체·정렬). |
| `ledger_cols() -> list` | 원장 표 전체 열 정의(우선순위 순서). |
| `narrow_also(width) -> str` | 좁은 화면에서도 되는 것 안내. |
| `bar_label(actor_ko, width) -> str` | 막대 열 머리(`−`… 주체 …`+`), 정확히 `width` 칸. |
| `ledger_lines(mo, width) -> (lines, thin, nh)` | 원장 화면 행·얇은섹터 표시·머리 줄 수. |
| `timeline_cols() -> list` | 전개 표 열 정의. |
| `timeline_lines(mo, width) -> (lines, thin, nh)` | 전개 화면. |
| `heat_level(c) -> int` | 상관을 −5..+5 등급으로. |
| `heat_cell(c) -> str` | 히트맵 한 칸(부호 글자 + 세기 글자). |
| `heat_diag() -> str` | 대각선 칸(비운다). |
| `comove_verdict_tiers(obs, nul) -> tuple` | 동시성 판정줄의 폭 단계. |
| `comove_outliers(keys, mean, n=4, thin=frozenset()) -> tuple` | 평균상관이 낮은 섹터를 적는 한 줄의 단계(얇은 섹터 제외). |
| `comove_lines(mo, width) -> (lines, marks, head)` | 동시성 화면과 색칠 지시 `(y, x, w, level)`. |
| `wrap_cells(text, width) -> list[str]` | 표시 칸 기준 줄바꿈(들여쓰기 유지). |
| `comove_claims(mo) -> dict` | 자리표 → 오늘 잰 범위 글자. |
| `limits_text(mo=None) -> list[str]` | `LIMITS` 에 잰 값을 끼운 것. |
| `ledger_help(mo=None) -> list` | `LEDGER_HELP` 에 잰 값을 끼운 것. |
| `limits_body(width, mo=None) -> list[str]` | 한계 본문(줄바꿈 적용) — curses 와 `--dump` 공용. |
| `limits_lines(width, top, height, mo=None) -> (lines, total)` | 한계 본문 중 보이는 창. |
| `help_body(width, offset=0, height=10**6, mo=None)` | 도움말 본문 — `flow_view.help_lines` 를 그대로 쓴다. |
| `help_total() -> int` | 도움말 항목 수(스크롤 하한). |
| `help_screen(mo, width, height) -> list[str]` | 전면 도움말, 정확히 `height` 줄. |
| `hint_desc(header) -> str` | 힌트바 열 설명(짧은 표 → 도움말 폴백). |
| `hint_text(mo, width) -> str` | 힌트바 한 줄. |
| `visible_columns(mo, width) -> set[str]` | 지금 폭에서 실제로 그려지는 열 이름. |
| `status_title_span(mo, width)` | 상태줄 섹터 이름의 (시작 칸, 폭) 또는 None. |
| `status_line(mo, width) -> str` | 커서 행에서 표로는 안 보이는 값을 우선순위대로. |
| `footer_line(width) -> str` | 가장 자세한 푸터. |
| `banner_footer(width, mark="") -> str` | 마지막 줄(배너 + 푸터 + 위치표시). |
| `bottom_gap(height) -> int` | 하단 여백 줄 수(자리가 없으면 0). |
| `screen(mo, width, height) -> dict` | 화면 하나 — `lines`·`thin`·`head`·`top_head`·`marks`·`total`·`cursor`·`hint_y`·`status_y`·`banner_y`. |
| `render_text(mo, width=100) -> str` | 색 없는 평문 덤프(네 화면 + 도움말 + 배너). |

`Model` 의 공개 면

- 상태: `wi`·`mi`·`ai`·`si`·`vi`(구간·시장·주체·정렬·화면 색인), `row`(원장·전개 커서), `crow`(동시성 스크롤), `hrow`(한계 스크롤), `detrend`(β제거), `help`·`help_row`.
- 속성: `window`(구간, 페이로드 날짜 수로 상한), `market`, `actor`, `actor_ko`, `view`, `sort_key`, `has_cursor`(원장·전개만), `sortable`(= `has_cursor`), `scroll_attr`(`row`·`crow`·`hrow` 중 하나).
- 메서드: `cycle(what, step=1)`, `daily(sector, key)`, `n_stocks(sector)`, `cap(sector)`, `uniform_spike()`, `rows()`, `selected()`, `corr_matrix()`, `corr_means()`, `null_neg_frac()`, `obs_neg_frac()`, `comove_ranges()`.

이 모듈에는 CLI 가 없다(CLI 는 `ledger_app.main`).

## 데이터 흐름

입력은 리포트 폴더의 `payload.json` 하나다. DB 에 붙지 않는다.

- 읽는 키: `dates`(거래일 목록), `sectors`, `markets`, `flows[시장][섹터][주체]`(날짜축 목록, 단위 억원 — 순매매 수량 × 그날 종가의 근사), `cap[시장][섹터]`(섹터 시총), `n_by_sector[시장][섹터]`(페이로드 전 구간에 거래된 종목 수), `names[코드]`(`market`·`sector`·`win[창]`), `demo`, `flows_only`, 그리고 `status_chip`·`demo_mark` 가 보는 지위 키(`final` 등).
- 환경 변수는 직접 읽지 않는다. 폭 계산이 `flow_view` 를 통해 `KQ_AMBIGUOUS_WIDE` 의 영향을 받는다.

처리 순서

```
payload.json
  -> load: JSON 파싱, 최상위 dict 확인, flows_only 거절,
           필수 키 6개(dates sectors markets flows cap n_by_sector) 확인,
           markets 와 flows 대조, report_warnings 부착(데모는 staleness 생략)
  -> Model(data): 시장 순서 고정(전체 + MARKET_ORDER + 나머지 가나다),
                  기본 구간 20, 기본 주체 기관
  -> daily(sector, key): 고른 시장(전체면 모든 시장)의 칸을 날짜별로 더함
                         key == resid 면 residual 의 합
  -> rows(): 섹터마다 4주체 일별 [-w:] 를 한 번 뽑아
             합계, resid = -Σ, abs = Σ|주체|,
             resid_pct = Σ_i |Σ주체_i| / Σ|일별| * 100   (gross >= 1억일 때만)
             spike     = max|고른 주체 일별| / Σ|고른 주체 일별| * 100 (같은 하한)
             정렬 후 얇은 섹터를 맨 아래로(안정 정렬)
  -> 화면별 렌더
       ledger_lines   : _fit(ledger_cols) 로 열 경계에서 자르고 남는 폭에 signed_bar
       timeline_lines : 누적 경로 -> downsample -> spark, 눈금 = spark_scale(그려지는 점)
       comove_lines   : _norm_series(일별 / 섹터 시총 * 100) [-> _detrended]
                        -> _corr_ordered_of(위 삼각 상관, 평균상관 내림차순)
                        -> null_neg_frac(순환이동 20회, 씨앗 11) 과 obs_neg_frac 대조
       limits_lines   : LIMITS 에 comove_ranges 로 잰 범위를 끼우고 wrap_cells
  -> screen(): 헤더 + 본문 창(스크롤 되돌려 적기) + 힌트 + 상태줄 + 배너/푸터
               색칠 지시를 최종 화면 좌표로, 강조 표기 ** 제거 후 재패딩
  -> render_text(): 네 화면 + 도움말 + 배너를 평문 한 덩어리로
```

출력은 문자열 목록과 dict 뿐이다. 파일을 쓰지 않고, 표준 출력에도 직접 쓰지 않는다(덤프 출력은 `ledger_app.main` 이 한다). 모듈 수준 상태는 상관 메모 둘(`_CORR_MEMO`·`_NULL_MEMO`, 각 256개 LRU)이다.

## 호출 관계

부르는 쪽(직접 연 파일로 확인한 것)

- `src/sectorflow/tui/ledger_app.py` — `Model`·`help_total`·`load`·`render_text`·`screen`·`status_title_span`.
- `scripts/ledger_numbers.py` — 설계 문서 실측을 재현하는 스크립트. `ACTOR_KEYS`·`_corr`·`load`·`neg_frac` 를 가져다 같은 자로 잰다(밑줄 이름을 모듈 밖에서 쓴다).
- `tests/test_tui_ledger_view.py`, `tests/test_tui_ledger_app.py`, `tests/test_data_basis.py`(`HELP_LABEL_W`·`help_total`·`ledger_help`), `tests/test_wording.py`(이 파일의 문자열 상수를 금칙어 검사 대상으로 파싱).
- 모듈 주석에 따르면 `scripts/verify_report.py` 의 G 층(판정 문구·범위 대조)과 H 층(키·화면 검사)이 높이·화면·키마다 새 `Model` 을 만들어 이 모듈을 돌린다. 메모(`_CORR_MEMO`)가 그 일일 검증 시간을 줄이려고 생겼다.
- 렌더·pty 검증은 `scripts/verify_merge.py --only render,pty` 가 한다(저장소 `CLAUDE.md`).

부르는 것

- `sectorflow.basis` — `BASIS_HELP`(도움말 끝 자료 범위 절), `FLOWS_ONLY_NOTICE`.
- `sectorflow.tui.flow_view` — `HELP_TITLE_TIERS`, `MARKET_ORDER`, `cell_len`, `cell_width`, `fit_widths`, `fmt_amt`, `help_desc`, `demo_mark`, `help_lines`, `hint_line`, `missing_report_hint`, `no_report_help`, `pad`, `report_warnings`, `scroll_mark`, `staleness_warning`, `status_chip`, `tier_for`.
- 표준 라이브러리 `json`·`math`·`operator`·`os`·`random`·`array`·`collections.OrderedDict`.

## 불변식·단위·경계

- 단위: `flows`·`cap` 금액은 억원이다. 표의 금액 열은 억 단위 정수(`fmt_amt`, `basis.rhu` 반올림), 비율 열은 %(소수 1자리, 파이썬 `:.1f`), 동시성 정규화 계열은 섹터 시총 대비 %p 다. 금액이 순매매 **수량 × 종가**의 근사라는 사실은 `LIMITS` §4 와 도움말이 적는다(저장소 `CLAUDE.md` 데이터 함정과 같다).
- 잔여는 `−Σ4주체` 로 별도 열이다. 4주체에 안분하지 않는다(`residual` 독스트링, 설계 §2.3). 테스트가 이 항등식을 본다.
- 분모 게이트: `resid_pct`·`spike` 는 분모(구간 gross)가 `_MIN_RATIO_GROSS`(1억) 미만이면 `None` → 화면 `—`. 문턱은 억 단위 정수 표에서 분모를 이루는 금액이 하나도 안 보이는 자리로 잡았다. 상관은 구간이 `_MIN_CORR_N`(20일) 미만이면 내지 않는다.
- 분산 0 인 계열의 상관은 `nan`(화면 `?`)이고 `neg_frac`·평균·정렬에서 명시적으로 뺀다. `_corr_ordered_of` 는 nan 평균 섹터를 정렬 키에서 맨 뒤로 보낸다.
- 스파크라인 0 은 세로 가운데 고정이고, 눈금은 그려지는 점(`downsample` 결과)으로 잰다. `downsample` 은 정수 산술이라 마지막 묶음의 끝점이 늘 구간의 마지막 날이다.
- 폭: 모든 글자 폭은 `flow_view.cell_width` 를 지난다. 그림 글자는 전부 브라유(EAW 'N')라 `KQ_AMBIGUOUS_WIDE` 와 무관하게 1칸이다. 표는 `_fit`(= `flow_view.fit_widths`)으로 **열 경계에서** 떨어뜨리고, 원장은 4주체 + 잔여를 다 담지 못하는 폭(71 미만)에서 표 대신 안내를 낸다.
- 얇은 섹터는 `n_stocks < THIN_N` 이며 `~` 글자 열로 표시하고 어느 정렬에서도 맨 아래다(안정 정렬 두 번).
- `n_stocks` 는 '그 구간에 거래된 종목 수'다. `names[코드].win` 에 그 창 키가 있으면 창별로, 없으면(260일·창 상한으로 줄어든 구간) 그 시장의 이름을 다 센다. `names` 가 없는 페이로드만 `n_by_sector` 로 떨어진다.
- 상태 자리: `row`·`crow`·`hrow` 는 화면마다 따로 든다. `screen()` 이 매 프레임 범위로 되돌려 적는다(끝을 지난 PgDn·`G`=10**6 이 쌓이지 않게).
- 날짜: 날짜는 페이로드 문자열 그대로이고 시간대 처리는 없다. `header_lines` 는 `dates[len − window]` 부터 `dates[-1]` 까지를 적는다.
- 캐시 키: `rows()` 는 `(시장, 구간, 정렬, 주체)`, `_corr_ordered` 는 `(시장, 주체, 구간, detrend)`, 모듈 메모는 계열 값의 비트(`array('d').tobytes()`)다. 페이로드가 바뀌면 키가 빗나갈 뿐 낡은 값을 돌려줄 수 없다.
- 순환이동 널은 `random.Random(11)` 로 결정적이다. 같은 페이로드면 같은 판정줄이 나온다.

## 오류 처리와 종료 코드

- `load` 는 모든 형식 오류를 `SystemExit(메시지)` 로 바꾼다 — 파일 없음(`no_report_help`·`missing_report_hint` 안내 포함), JSON 깨짐(행·칸), UTF-8 아님, 최상위가 dict 아님, `flows_only` 페이로드(`FLOWS_ONLY_NOTICE`), 필수 키 결측, `markets` 와 `flows` 불일치. 문자열을 주는 `SystemExit` 이라 프로세스 종료 코드는 1 이다. curses 에 들어가기 전에 막는 것이 목적이다.
- 그 밖의 렌더 함수는 예외를 잡지 않는다. 결측은 대부분 `.get` 과 `None`→`—` 로 흡수한다.
- `comove_ranges` 는 상태(시장·구간·주체·β제거)를 돌려 가며 재고 `finally` 로 되돌린다.
- `render_text` 는 `mo.vi` 를 돌린 뒤 되돌리지만 `try/finally` 가 아니다(심층 리뷰 9).
- 재시도·타임아웃은 없다(로컬 파일 하나만 읽는다).

## 심층 리뷰

1. [Medium] `heat_level`·`COMOVE_LEGEND_TIERS`·`LEDGER_HELP`('칸' 항목) — 범례가 말하는 세기 경계와 실제 등급 경계가 0.05 어긋난다. `heat_level` 은 `round(c * 5 / 0.5)` = `round(10c)` 라 등급 k 는 |r| 가 대략 (k − 0.5)/10 이상일 때 시작한다. 그래서 |r| 0.06 이 `⡀`, 0.16 이 `⣀`, 0.46 이 `⣿` 로 그려진다. 범례는 "0.1↑ ⡀ · 0.2↑ ⣀ · … · 0.5↑ ⣿ (0.5 에서 포화)", 도움말은 "0.5 이상이 ⣿" 라고 적는다. 반면 같은 범례의 "빈칸 = |r| 0.05 미만" 은 반올림 경계와 맞는다 — 한 범례 안에서 두 경계 규칙이 섞여 있다. 실패 장면: 사용자가 `⣿` 를 보고 |r| ≥ 0.5 라고 역산하지만 실제 값은 0.45~0.5 일 수 있다. 이 모듈이 스스로 세운 원칙("글자에서 r 을 역산할 수 있어야 범례다")을 어긴다. 또 파이썬 `round` 는 은행가 반올림이라 정확히 .5 경계(이진 표현상 드물다)에서 짝수 쪽으로 간다. 제안: 등급을 `min(5, floor(|c| * 10))`(0.1 단위 바닥)으로 바꾸고 빈칸 문턱을 0.1 로 맞추거나, 지금 식을 유지하고 범례·도움말을 "0.05↑ ⡀ · 0.15↑ ⣀ · … · 0.45↑ ⣿" 로 고친다. 어느 쪽이든 경계값 테스트(0.049·0.051·0.149·0.151·0.449·0.451)를 넣고 `tests/mutations.toml` 에 변이를 단다.

2. [Medium] `Model._daily`·`residual` — `flows` 날짜축 목록에 `null` 이 있으면 `sum(...)` 이 `TypeError` 로 curses 안에서 죽는다. 같은 페이로드를 읽는 `sectorflow.flowmap.window_sums`(`_span`)는 `None` 을 건너뛰도록 짜여 있고 `tests/test_flowmap.py` 의 손 페이로드에도 `None` 이 들어 있다. 즉 페이로드 계약 쪽에서는 결측 칸이 허용되는 것으로 읽히는데 원장만 그 계약을 받지 않는다. `load` 의 문 앞 검사는 키 존재만 보고 목록 원소·길이(`len(dates)` 와 같은지)는 보지 않으므로 막지 못한다. 실패 장면: 어떤 섹터·주체 하루가 `null` 인 페이로드로 `sw-ledger` 를 열면 첫 `rows()` 에서 생 트레이스백이 나고 터미널 상태가 망가질 수 있다. 제안: `load` 에서 `flows[m][s][a]` 가 모두 길이 `len(dates)` 의 수(또는 None)인지 검사해 `SystemExit` 으로 안내하거나, `_daily`·`residual` 이 `None` 을 0 으로 세는 `flowmap` 규칙을 따르게 하되 그 사실을 화면 각주에 남긴다(0 과 미보고를 구별하지 않는다는 저장소 규칙과 같다).

3. [Low] `screen`·`ledger_lines`·`timeline_lines` — 폭이 최소 폭보다 좁아 표 대신 안내 세 줄(`nh = 3`)을 낼 때도 원장·전개는 `has_cursor` 가 참이라 `cursor = len(head_lines) + nh + (row − top)` 가 계산된다. 이 값은 안내 바로 아래의 **빈 패딩 줄**을 가리키고, `ledger_app._draw` 는 그 줄을 선택색으로 칠한다. 동시에 `status_line` 은 보이지 않는 `rows()[0]` 의 섹터 이름과 값을 적는다. 이 모듈이 `has_cursor` 를 만든 이유("화면이 없는 선택을 보고했다")와 같은 부류의 어긋남이다. 실패 장면: 폭 60 터미널의 원장 화면에서 안내 아래에 빈 반전 띠가 생기고 상태줄이 어떤 섹터를 이름까지 대는데 그 행은 화면 어디에도 없다. 제안: `ledger_lines`·`timeline_lines` 가 표를 안 그린 경우를 반환값으로 알리고(예: `thin` 이 전부 False 이고 `nh == len(lines)`), 그때 `screen` 이 `cursor=None` 으로 두고 `status_line` 은 비우거나 "표 없음" 을 적게 한다.

4. [Low] `wrap_cells` — 이어지는 줄의 들여쓰기(`lead`) 폭이 `width` 이상이면 낱말 쪼개기 루프(`while ... > width`)가 끝나지 않는다. `cut` 이 `lead` 의 공백만 담고 `ln = lead + ln[len(cut):]` 가 줄을 줄이지 못하기 때문이다. 지금 `LIMITS` 의 들여쓰기는 3칸이고 `width < 8` 은 앞에서 막으므로 오늘은 닿지 않는 잠재 결함이다. 또 `width < 8` 이면 `[text[:1]]` 로 문장 전체를 한 글자로 버린다. 실패 장면: 누군가 `LIMITS` 에 들여쓰기 8칸 이상 문단을 넣고 폭 8~10 에서 한계 화면을 열면 TUI 가 멈춘다. 제안: `lead` 를 `min(cell_len(lead), width // 2)` 로 자르고, 쪼개기 루프에 "진척이 없으면 한 글자라도 소비" 가드를 둔다.

5. [Low] `comove_verdict_tiers` — `nul` 이 `None` 이면 `float("nan")` 을 `:.0f` 로 찍어 "널 nan%" 이 화면에 나간다. 현재 `comove_lines` 는 `obs is None` 일 때 먼저 돌아가고, 순환이동은 분산을 바꾸지 않아 nan 패턴이 관측과 같으므로 실제로는 닿지 않는다. 그러나 함수 단독으로는 계약이 열려 있다. 제안: `nul is None` 이면 "널 —" 을 적는 분기를 둔다.

6. [Low] `comove_verdict_tiers` — 판정 문턱이 고정 3%p(`obs < nul − 0.03`)다. 널 분포의 퍼짐(순환이동 20번의 표준편차)을 쓰지 않으므로 섹터 수·구간 길이에 따라 같은 3%p 의 무게가 달라진다. 판정이 아니라 "다르지 않다/드물다" 두 문구 사이 고르기라 영향은 작지만, 검정 수준이 화면에 적히지 않는다. 제안: 널 20개 값의 분위(예: 5%)와 비교하거나, 최소한 문턱을 상수로 빼서 도움말이 그 값을 적게 한다.

7. [Low] `_CORR_MEMO`·`_corr_ordered_of` — 메모가 돌려주는 `(keys, m, mean)` 의 목록·dict 는 여러 `Model` 이 **같은 객체**를 공유한다. 지금 부르는 쪽은 읽기만 하지만, 한 곳이라도 `keys.sort()`·`m[i][j] = …` 를 하면 다른 모델의 화면이 조용히 바뀐다. 또 메모 키가 계열 전체의 바이트(27섹터 × 260일 × 8바이트 ≈ 56KB)라 256개를 채우면 키만 십수 MB 다. 장시간 뜬 TUI 에서는 시장·구간·주체·β제거 120조합이 상한이라 문제되지 않는다. 제안: 메모 값은 튜플·불변 구조로 돌려주고(`tuple(keys)`), 키는 바이트 대신 `hashlib.blake2b(bytes).digest()` 로 줄인다.

8. [Low] `Model.cap`·`Model._count_names` — `float(self.d["cap"].get(m, {}).get(sector, 0.0))` 는 값이 `null` 이면 `TypeError` 다. `n_by_sector` 도 `int(...)` 로 같은 위험이 있다. `load` 는 이 두 키가 비어 있지 않은지만 본다. 2번과 같은 부류의 문 앞 검사 누락이다. 제안: 2번 검사에 `cap`·`n_by_sector` 값 타입 확인을 묶는다.

9. [Low] `render_text` — `mo.vi` 를 바꿔 가며 그리고 끝에서 되돌리지만 `try/finally` 가 아니다. 렌더 중 예외가 나면 모델이 마지막 화면 색인으로 남는다. 덤프는 프로세스를 끝내므로 지금은 무해하지만, 같은 모델로 여러 번 덤프하는 검증 코드에서는 다음 호출의 시작 화면이 달라진다. 제안: `comove_ranges` 처럼 `finally` 로 되돌린다.

10. [Low] `load` — 페이로드 경로는 `os.path.expanduser(report_dir)` 로 풀지만 `report_warnings(report_dir, …)`·`missing_report_hint(report_dir)` 에는 풀지 않은 원래 문자열을 넘긴다. 셸이 `~` 를 풀지 않는 인용 경로(`--dir '~/x'`)에서 경고 판정이 다른 경로를 볼 수 있다. 제안: 함수 첫 줄에서 한 번 풀어 세 곳에 같은 값을 쓴다.

11. [Info] `ledger_lines`·`timeline_lines`·`comove_outliers` — 비율 열(`:.1f`)·눈금(`:,.0f`)·평균(`:+.0f`)은 파이썬 서식(이진 표현·은행가 반올림)을 쓰고 금액 열만 `basis.rhu` 를 쓴다. 이 열들은 웹에 짝이 없어 화면끼리 갈리지는 않지만, 같은 저장소가 반올림을 한 곳(`basis.rhu`)으로 모은 원칙과는 다르다. 경계 .5 에서 TUI 끼리도 다른 화면과 1 차이 날 수 있다. 제안: 비율도 `rhu(v, 1)` 을 거쳐 찍는다.

12. [Info] 성능 — `rows()` 는 섹터마다 4주체 일별을 한 번만 뽑고, 상관은 위 삼각만 재고 거울로 채우며, 메모가 모델을 넘어 재사용된다. `obs_neg_frac` 은 구간 검사를 먼저 해 헛계산을 막는다. `comove_ranges` 는 한계·도움말을 처음 열 때 한 번 돈다. 동시성 경로의 순수 파이썬 상관은 27섹터에서 충분하지만 섹터 수가 크게 늘면 O(S²·T) 가 그대로 드러난다.

13. [Info] 가독성 — 2,000줄 가운데 상당 부분이 회귀 이력을 담은 주석이다. 결정의 이유를 남기는 장점이 크지만, 실측치를 문자열 상수(`LIMITS`·`LEDGER_HELP`)에 박은 문단은 데이터가 움직이면 낡는다. 동시성 범위는 이미 `comove_claims` 로 리포트에서 재도록 바뀌었고, 잔여·생존편향 문단은 아직 고정 숫자다(모듈 주석이 F 층이 매일 다시 잰다고 적는다). 같은 방식(자리표 + 잰 값)으로 옮길 후보다.

보안 측면에서는 로컬 JSON 하나만 읽고 실행·네트워크·파일 쓰기가 없어 공격면이 없다. 동시성(스레드) 측면에서는 단일 스레드 curses 루프 전제이며 모듈 메모에 잠금이 없다 — 지금 구조에서는 문제가 없다.

## 테스트 커버리지

전문 검색 도구 없이 직접 연 파일로 확인한 범위다.

- `tests/test_tui_ledger_view.py` — 합성 페이로드로 표시 폭 불변식, 잔여 항등식(4주체 합의 부호를 뒤집은 값 = 잔여 열), 부호가 색이 아니라 글자에 있다는 규칙, `ledger_cols`·`_fit`·`downsample`·`spark`·`signed_bar`·`heat_cell`·`heat_level`·`screen`·`status_line`·`render_text`·`load` 등을 직접 부른다. 모듈 주석에 따르면 `_dev` 경로를 옛 상관 식과 비트 비교한다.
- `tests/test_tui_ledger_app.py` — 가짜 스크린으로 `screen` 의 색칠 좌표·하단 줄·키 배선을 본다(`HEAT_RAMP`·`VIEWS`·`Model`·`heat_cell`·`screen`).
- `tests/test_data_basis.py` — 원장 도움말에 자료 범위 표지가 폭 80 에서 잘리지 않고 실리는지, `help_lines` 의 전체 줄 수가 `help_total()` 과 같은지.
- `tests/test_wording.py` — 이 파일의 문자열 상수(독스트링 제외)에 금칙어가 없는지.
- `tests/mutations.toml` 이 이 파일에 변이를 주입한다(`scripts/verify_merge.py`).

눈에 띄는 빈틈

- 히트맵 범례와 `heat_level` 경계의 일치(리뷰 1)를 대조하는 검사가 없다.
- `flows`·`cap` 에 `null`·짧은 목록이 든 페이로드(리뷰 2·8)에 대한 `load` 거절 검사가 없다.
- 최소 폭 미만에서 커서·상태줄이 보이지 않는 행을 가리키지 않는지(리뷰 3)를 보는 검사가 없다.
- `wrap_cells` 의 깊은 들여쓰기·좁은 폭 종료성(리뷰 4).

## 개선 제안

1. 히트맵 등급과 범례·도움말의 경계를 하나로 맞추고 경계값 테스트와 변이를 단다(리뷰 1).
2. `load` 의 문 앞 검사를 원소 수준으로 넓힌다 — `flows` 목록 길이 = `len(dates)`, 원소는 수 또는 None, `cap`·`n_by_sector` 값은 수. 아니면 `flowmap` 처럼 None 을 0 으로 세는 규칙을 명시한다(리뷰 2·8).
3. 표를 그리지 않는 폭에서는 커서와 상태줄 선택을 끈다(리뷰 3).
4. `wrap_cells` 에 진척 가드를 넣는다(리뷰 4).
5. 메모 값을 불변 구조로 바꾸고 키를 해시로 줄인다(리뷰 7).
6. 비율 열 반올림을 `basis.rhu` 로 통일한다(리뷰 11).
7. `render_text` 상태 복원을 `finally` 로, `load` 의 경로 풀기를 한 번으로(리뷰 9·10).
8. 고정 실측치 문단을 자리표 방식으로 옮겨 리포트를 열 때 재게 한다(리뷰 13).

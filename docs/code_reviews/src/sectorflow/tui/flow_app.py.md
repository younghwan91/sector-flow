# src/sectorflow/tui/flow_app.py

역할 — 섹터 자금흐름 TUI(`sw-flow`, 같은 진입점 `sector-flow`)의 **curses 계층과 진입점**이다. 리포트 폴더의 `numbers.html` 에 심긴 페이로드(`const D = {...};`)를 읽어 `State`(`src/sectorflow/tui/flow_view.py`)를 만들고, 첫 화면("오늘의 수급") → 섹터 표 → 드릴다운 → 전 종목(탐색 모드) → 도움말 사이를 키로 오간다. 무엇을 그릴지는 전부 `flow_view` 의 순수 함수가 정하고, 이 파일은 색 고르기·세로 배치(`layout`)·키 처리(`handle_key`·`banner_key`)·입력 정규화(한글 자모 → ASCII)·환경 점검(`terminal_problem`)만 한다. `layout`·`handle_key`·`banner_key`·`leave_banner`·`normalize_key`·`hint_text`·`help_foot`·`terminal_problem` 은 curses 화면 없이 부를 수 있는 순수 함수라 검사가 상태를 직접 본다. 자금 원장 앱(`src/sectorflow/tui/ledger_app.py`)이 기본 폴더·색 상수·자모 표·`normalize_key`·`run_curses` 를 여기서 가져가므로, 두 앱의 공용 실행 규칙의 정본이기도 하다. DB 에 접속하지 않는다.

## 공개 인터페이스

### CLI

`pyproject.toml` 의 `[project.scripts]` 가 `sw-flow`·`sector-flow` 둘 다 `sectorflow.tui.flow_app:main` 에 묶는다. `python -m` 이 아니라 직접 실행해도 `if __name__ == "__main__": main()` 이 돈다.

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--dir DIR` | `DEFAULT_DIR`(이 파일에서 세 단계 위 폴더 + `reports/latest`) | 리포트 폴더. 그 안의 `numbers.html` 을 읽는다. |
| `--demo` | 꺼짐 | `sectorflow.demo.ensure()` 로 합성 데모 폴더를 (없으면) 짓고 그 폴더를 연다. 실데이터가 아니다. `--dir` 보다 앞선다. |
| `-h`, `--help` | — | argparse 기본 도움말. |

### 함수

- `main() -> None` — 로케일 설정 → argparse → `--demo` 면 데모 폴더 → `load` → `run_curses(_loop, data)`.
- `load(report_dir: str) -> dict` — `numbers.html` 을 읽고 `const D` JSON 을 꺼내 `asof`·`blocks` 를 검사하고 `report_warnings` 키를 덧붙여 돌려준다. 실패는 전부 문장으로 된 `SystemExit`.
- `layout(h: int, drill: bool = False) -> Layout` — 세로 배치. 그리는 쪽과 PgUp/PgDn 이 같은 함수를 본다.
- `hint_text(st: State, width: int = 200) -> str` — 힌트바(정렬 중인 열의 뜻 + 증거 표지).
- `help_foot(hrow: int, shown: int, total: int, width: int) -> str` — 도움말 마지막 줄(키 안내 + 위치, 위치가 먼저 자리를 잡는다).
- `pad_footer(text: str, width: int) -> str` — `flow_view.pad` 의 얇은 감쌈.
- `normalize_key(k) -> int` — `get_wch` 결과(int 또는 한 글자)를 int 로. 한글 자모는 `JAMO_TO_ASCII` 로 두벌식 같은 자리의 ASCII 로 바꾼다.
- `handle_key(st: State, k: int, page: int = 10, help_page: int = 10) -> bool` — 표 쪽 키 하나를 상태에 적용. 계속이면 True, 종료면 False.
- `banner_key(st: State, k: int, width: int, height: int) -> bool` — 첫 화면의 키(넘치면 스크롤, 그 밖은 닫기).
- `leave_banner(st: State, k: int) -> bool` — 첫 화면을 닫으면서 표에서도 듣는 키(`BANNER_FORWARD`)는 `handle_key` 로 넘긴다. `-1`·`q` 는 False.
- `terminal_problem(term: str, stdin_tty: bool, stdout_tty: bool, encoding: str) -> str | None` — 화면을 못 그리는 이유(TERM 비었음·dumb, 비 TTY, 비 UTF-8). 두 앱이 같이 쓴다.
- `run_curses(fn, *args) -> None` — 환경 점검 → `ESCDELAY` 기본 200ms → `curses.wrapper`. `curses.error` 는 문장으로 된 `SystemExit`.

내부(밑줄) 함수: `_dim_attr`, `_sel_attr`, `_row_attr(col, sel, thin=False)`, `_init_colors(scr=None) -> bool`, `_put(scr, y, line, base, colored, selected=False)`, `_hl_span`, `_hl_sort`, `_help_desc(header)`, `_draw(scr, st)`, `_draw_detail`, `_draw_hint_and_footer`, `_keep_selection(st, change)`, `_toggle_rev(st)`, `_read_key(scr) -> int`, `_draw_banner(scr, st)`, `_loop(scr, data)`. 검사(`tests/test_tui_user_facing.py`)는 `_draw` 를 직접 import 한다.

### 상수

- `DEFAULT_DIR: str`, `_REPO_ROOT: Path` — `Path(__file__).resolve().parents[3]`.
- 색쌍 번호 `C_AMBER, C_UP, C_DOWN, C_HEAD, C_DIM, C_SEL, C_MARK, C_SORT, C_BODY = range(1, 10)`.
- 256색 팔레트 `RICH_BG=16`, `RICH_AMBER=214`, `RICH_BODY=252`, `RICH_UP=203`, `RICH_DOWN=80`, `RICH_DIM=240`, `RICH_MARK=220`, `RICH_SEL_BG=238`, `RICH_SEL_FG=253`, `RICH_SORT_BG=24`, `RICH_SORT_FG=231`. 원장 앱이 일부를 가져간다. 상승·매수 빨강, 하락·매도 청록(국내 관행)이다.
- 모듈 상태 `_COLORED`, `_RICH` — 색 사용 여부(curses 창 객체에 속성을 붙일 수 없어 모듈 전역에 둔다).
- `DETAIL_MIN_H = 10`, `DETAIL_GAP = 1`, `GAP_MIN_ROWS = 3`, `Layout = namedtuple("Layout", "head rows gap detail hint_y foot_y")`.
- `_EXTRA_COL`, `HINT_COMBINED_TIERS`, `HINT_ALL_TIERS` — 힌트바 문구.
- `JAMO_TO_ASCII` — 호환 자모(U+31xx)·첫가끝 자모(U+11xx) → ASCII 키.
- `BANNER_SCROLL`(첫 화면 스크롤 키 → 걸음), `BANNER_FORWARD`(첫 화면을 닫으며 표에도 넘기는 키 `? 1 w W m M a A s S r e F1`).

## 데이터 흐름

입력:

- **환경변수**: `TERM`(점검·오류 문구), `NO_COLOR`(비어 있지 않으면 색 끔), `ESCDELAY`(없으면 200 으로 **이 프로세스 환경에 설정**), 로케일(`locale.setlocale(LC_ALL, "")` 로 사용자 환경을 따른 뒤 `nl_langinfo(CODESET)` 로 UTF-8 점검), `KQ_AMBIGUOUS_WIDE`(간접, `flow_view` 가 import 때 읽음).
- **파일**: `<dir>/numbers.html`(UTF-8 HTML, 그 안의 `const D = {...};` 한 줄), 없을 때 `<dir>/payload.json`(`flows_only` 판정, `flow_view.flows_only_folder`)과 `<dir>/INCOMPLETE.txt`(`flow_view.missing_report_hint`), 경고용 `<dir>/VERIFY_FAILED.txt` 와 형제 기준일 폴더의 `INCOMPLETE.txt`(`flow_view.report_warnings`).
- **`--demo`**: `sectorflow.demo.ensure()` 가 합성 데모 폴더 경로를 준다(처음 한 번 짓는다, pandas 사용).
- **키보드**: `scr.get_wch()` — 특수키는 int, 글자는 한 글자 문자열.

처리:

```
main
 ├─ locale.setlocale(LC_ALL, "")        실패해도 계속
 ├─ argparse  --dir / --demo
 ├─ demo.ensure()  (--demo 일 때)
 ├─ load(dir)
 │    numbers.html 없음 ─► flows_only 면 SystemExit(FLOWS_ONLY_NOTICE)
 │                      └► 그 밖  SystemExit(찾을 수 없음 + no_report_help + missing_report_hint)
 │    UTF-8 아님 ─► SystemExit
 │    정규식 const D = {...};\n  ─► 못 찾음 SystemExit
 │    json.loads ─► 깨짐 SystemExit(행·칸)
 │    asof, blocks 없음 ─► SystemExit(있는 키 목록)
 │    d["report_warnings"] = staleness_warning(asof)(데모 제외) + report_warnings(dir, asof)
 └─ run_curses(_loop, d)
      terminal_problem(TERM, isatty, isatty, CODESET) ─► 문제 있으면 SystemExit
      ESCDELAY 기본 200
      curses.wrapper(_loop)  ─► curses.error 면 SystemExit
           _loop: curs_set(0) 시도, _init_colors, State(d), banner = True
             반복:
               banner 이면  _draw_banner → _read_key → banner_key → (닫히면 leave_banner → handle_key)
               아니면       _draw → _read_key → layout(h).rows 로 page 계산 → handle_key
               False 이면 끝
```

`_draw` 의 갈래:

1. **도움말**(`st.help`): `help_lines(w, hrow, h-1, help_entries(st))` 를 그리고 마지막 줄에 `help_foot`. 첫 줄은 헤더 띠, 구역 제목(`is_section`)은 앰버.
2. **전 종목**(`st.allv and not st.drill`): `header_lines` 의 `layout.head` 줄 → `all_lines`(머리 3줄 + 본문) 를 `arow` 중심으로 잘라 그림 → 힌트·푸터.
3. **드릴다운**(`st.drill`): `names_lines`(머리 3줄) 를 `drow` 중심으로 → 열 이름 줄에 정렬 하이라이트(`name_sort_span`) → 종목 패널(`detail_lines` 의 드릴 갈래) → 힌트·푸터.
4. **섹터 표**: `table_lines` 의 헤더 + `row` 중심 본문 → 헤더에 정렬 하이라이트(`sort_span`) → 상세 패널(표 바로 아래, 한 줄 띄움) → 힌트·푸터.

모든 줄은 `view_width(w)`(= 터미널 폭 − 1) 칸으로 만들어지고, `_put` 이 `addstr` 한 뒤 `color_spans` 구간만 `chgat` 으로 부호색을 덧칠한다(선택행은 덧칠하지 않는다).

출력: 터미널 화면(curses). 파일을 쓰지 않는다. 표준 출력·표준 오류에는 `SystemExit` 메시지만 나간다.

종료 코드:

- 0 — `q`(도움말 밖), 첫 화면의 `q`, 입력 오류(`-1`, 터미널이 사라짐), 키 읽기 중 Ctrl-C.
- 1 — 모든 `SystemExit("문장")`(리포트 없음·형식 오류·UTF-8 아님·터미널 문제·curses 오류). 파이썬이 문자열을 표준 오류로 쓰고 1 로 끝낸다.
- 그 밖 — 키 읽기 밖(그리기 도중)의 Ctrl-C 는 잡지 않아 트레이스백과 함께 끝난다(심층 리뷰 6번).
- 배치 규약의 75(나중에 다시)는 쓰지 않는다 — 대화형 앱이다.

## 호출 관계

부르는 쪽(파일을 직접 읽어 확인한 범위):

- 콘솔 진입점 `sw-flow`·`sector-flow` → `main`(`pyproject.toml`).
- `src/sectorflow/tui/ledger_app.py` — `DEFAULT_DIR`, `JAMO_TO_ASCII`, `RICH_AMBER`·`RICH_BG`·`RICH_BODY`·`RICH_DIM`·`RICH_DOWN`·`RICH_SEL_BG`·`RICH_SEL_FG`·`RICH_UP`, `normalize_key`, `run_curses`.
- `scripts/demo_shots.py` — tmux 160×45 에서 `sw-flow` 를 프로세스로 띄워 README 그림(`docs/SCREENSHOTS.md` 원장)을 찍는다. 키 순서 `x`·`Enter`·`e`·`w` 를 보낸다.
- `scripts/verify_report.py` — H 층(듣는 키와 적힌 키)이 이 파일의 키 처리 결과를 본다(`tests/mutations.toml` 의 `allv-end-stops-one-short`·`verify-end-check-assumes-five-rows` 항목 기준).
- `scripts/verify_merge.py` — `--only render,pty` 와 변이 주입으로 이 파일의 검사가 살아 있는지 본다.
- 검사: `tests/test_tui_user_facing.py`(`_draw`, `handle_key`, `leave_banner`, `load`, `terminal_problem` 직접 import), `tests/test_tui_smoke.py`(pty 로 실제 실행), `tests/test_tui_flow_view.py`(`HINT_COMBINED_TIERS`, 전 종목 끝 키), `tests/test_tui_ledger_app.py`(공용 자모 표·`normalize_key` 경유).

부르는 것:

- `sectorflow.tui.flow_view` — 렌더·상태 전부(import 목록은 파일 머리), `pad`(`pad_footer` 안에서 지연 import).
- `sectorflow.basis.FLOWS_ONLY_NOTICE`.
- `sectorflow.demo.ensure`(`--demo` 일 때만 지연 import — 화면만 볼 때 pandas 를 안 부르려는 것).
- 표준 라이브러리 `argparse`, `curses`, `json`, `locale`, `os`, `re`, `sys`, `collections.namedtuple`, `pathlib.Path`.

## 불변식·단위·경계

- **오른쪽 아래 칸 금지**: 모든 그리기 폭은 `view_width(w)` 다. 이 −1 은 이 파일에서 한 번만 빼고 뷰 함수에는 이미 뺀 폭을 넘긴다.
- **좌표는 뷰가 낸다**: 정렬 하이라이트·상세 패널 이름 강조·색칠 구간의 (시작 표시칸, 폭)을 앱이 문자열에서 다시 계산하지 않는다(`sort_span`·`name_sort_span`·`detail_title_span`·`color_spans`).
- **세로 배치 우선순위**: 자리가 모자라면 여백 → 맨 위 헤더 → 상세 패널 순으로 버린다. 표는 최소 1행, 여백을 두려면 최소 `GAP_MIN_ROWS` 행. `h < 5` 면 힌트바가 없다(`hint_y = -1`). `h < DETAIL_MIN_H` 면 상세 패널이 없다. 드릴다운 패널은 늘 4줄(투신·연기금 두 줄을 다 보이려고).
- **스크롤 계약**: 화면 첫 행 `first = clamp(커서 − 보이는 행/2, 0, 전체 − 보이는 행)`. PgUp/PgDn 걸음은 `layout(h, st.drill).rows`, 도움말은 `h − 2`(그려지는 본문 줄 수와 같다). 도움말 스크롤 하한 `total − help_page` 를 폭 80 으로 센 `total` 로 잡는다 — 도움말 본문 줄 수가 폭과 무관하도록 `flow_view.HELP_WRAP_W` 가 접기 폭을 고정한다.
- **키 규약**: `-1`(입력 실패) → 종료, `KEY_RESIZE` → 무시(다시 그림), `ESC`(27) → 종료가 아님(느린 SSH 에서 방향키가 쪼개져 온다), 도움말 안의 `q` → 닫기만, 첫 화면의 Enter·방향키 → 닫기만(맨 윗줄 섹터로 드릴다운되지 않게). 종합 창에서 `s`·`r` 은 아무 일도 안 한다(`State.sortable`). `t` 는 탐색 모드에서만 듣는다.
- **커서 유지**: `w`·`m`·`a`·`r`·`e`·`1` 은 `_keep_selection` 으로 보던 섹터(와 드릴다운이면 종목 코드)를 다시 찾는다. `s` 는 새 순서의 맨 위로 간다.
- **한글 입력**: 두벌식 자리 대응만 한다. Shift 로 다른 자모가 나오는 자리는 `ㅂㅈㄷㄱㅅ`(+모음 `ㅐ`)뿐이라 한글 상태의 대문자 역방향은 `W` 만 구분된다(`ㄲ`→`R` 도 매핑돼 있으나 앱이 `R` 을 듣지 않는다). 완성형 음절은 바꾸지 않는다.
- **색**: 색은 이미 글자로 적힌 것(부호 `+`·`-`, `~`, `*`)을 빨리 찾게 할 뿐이고 색에만 싣는 정보는 없다. `NO_COLOR` 가 비어 있지 않으면 색을 안 쓴다. 256색 초기화가 실패하면 8색으로 내려간다.
- **단위**: 이 파일은 숫자를 계산하지 않는다(단위는 `flow_view` 문서 참조). 페이로드에 덧붙이는 `report_warnings` 는 문자열 목록이다.
- **경계값**: `page`·`help_page` 는 최소 1로 고정한다. 커서는 `[0, 목록 길이 − 1]` 로 자른다(빈 목록은 길이 1 로 보고 0).

## 오류 처리와 종료 코드

- `load` 는 문서 수준 오류를 모두 문장으로 된 `SystemExit` 로 바꾼다: 파일 없음(수급만 폴더면 그 안내), `UnicodeDecodeError`, 정규식 불일치, `json.JSONDecodeError`(행·칸 포함), 필수 키(`asof`·`blocks`) 없음. `open` 의 `OSError`(권한·폴더를 파일로 줌 등)는 잡지 않는다(심층 리뷰 5번).
- `terminal_problem` 이 curses 를 띄우기 전에 TERM·TTY·인코딩을 본다. `run_curses` 는 `curses.wrapper` 의 `curses.error` 를 문장으로 바꾼다. `curses.wrapper` 는 예외가 나도 터미널을 원래대로 돌려놓는다.
- `_read_key` 는 `get_wch` 의 `curses.error` 를 `-1` 로 바꾸고, `handle_key`·`leave_banner` 가 `-1` 을 종료로 처리한다 — 끊긴 SSH 세션에서 100% CPU 로 도는 것을 막는다.
- `_init_colors` 는 256색 `init_pair` 실패를 잡아 8색으로 내려가고, `bkgd` 실패도 삼킨다. `_put`·`_hl_span` 은 화면 밖 좌표의 `curses.error` 를 삼킨다(그 줄·그 색만 빠진다). `curs_set(0)` 실패도 삼킨다(vt100 류).
- `KeyboardInterrupt` 는 키 읽기 순간에만 잡혀 조용히 끝난다. 그리기 도중의 Ctrl-C 는 잡지 않는다.
- 재시도·타임아웃 — 해당 없음(로컬 파일 한 번 읽기, 대화형 루프).
- 종료 코드는 데이터 흐름 절에 적었다(0·1·잡지 않은 인터럽트).

## 심층 리뷰

1. **[Medium] 모듈 머리 `import curses` — Windows 에서 진입점이 생 트레이스백으로 죽는다.**
   `curses` 를 모듈 맨 위에서 import 한다. 표준 Windows 파이썬에는 `_curses` 가 없어 `sw-flow`·`sector-flow` 를 부르는 순간 `ModuleNotFoundError: No module named '_curses'` 트레이스백이 난다. `run_curses` 의 `locale.nl_langinfo` 도 Windows 에 없다. 이 레포는 공개 레포이고 README 첫머리가 `uvx --from git+... sw-flow --demo` 한 줄 실행을 안내하는데, 운영체제 조건은 적지 않는다(`pyproject.toml` 에도 플랫폼 표지가 없다). 이 저장소가 TERM·TTY·로케일 문제를 전부 문장으로 바꿔 온 규율(`terminal_problem`)이 이 자리에서만 빠져 있다.
   실패 시나리오: Windows PowerShell 에서 README 의 한 줄을 그대로 실행한 사용자가 할 일을 알려 주는 문장 대신 import 트레이스백을 본다.
   제안: `main` 안에서 `try: import curses` 를 하거나 `terminal_problem` 에 `sys.platform == "win32"` 갈래를 더해 "WSL 이나 Linux/macOS 터미널에서 실행하라 — 웹 데모는 브라우저로" 같은 문장으로 끝낸다. 원장 앱도 이 모듈을 import 하므로 같이 고쳐진다. README Quick start 에 한 줄 조건을 적는다. 검사는 `curses` import 를 막은 하위 프로세스로 `main` 을 불러 트레이스백이 아니라 문장이 나오는지 본다.

2. **[Low] `_draw`(전 종목 갈래)와 `layout` — 머리 줄 수가 서로 다르다.**
   `layout(h, drill)` 은 드릴다운이 아니면 표 머리를 1줄(`nhead = 1`)로 셈해 `rows` 를 낸다. 그런데 전 종목 화면(`all_lines`)은 제목·증거 주석·열 이름의 **3줄** 머리를 갖는다. `_draw` 는 `rows_avail` 만큼 본문을 자르고, 넘치는 줄은 `top + i >= limit` 에서 끊는다.
   실패 시나리오: 높이 5~9 인 터미널(상세 패널이 없어 남는 줄이 없다)에서 본문 마지막 2행이 그려지지 않는다. 예를 들어 높이 9 에서 `rows_avail = 4` 인데 실제로는 본문 2행만 보인다. `G`·`End` 로 목록 끝에 서면 선택행이 잘린 두 줄 안에 있어 화면에 선택이 없고, 위치 표시(`scroll_mark`)는 보이지 않는 두 행까지 보인다고 적는다(이 저장소가 "잘린 숫자는 다른 숫자" 로 막아 온 부류다). 높이 10 이상에서는 반대로 그리지도 않는 상세 패널 자리(3~4줄)와 여백만큼 본문이 짧아지고 PgDn 걸음도 그만큼 작다.
   제안: `layout(h, drill=False, allv=False)` 로 받아 전 종목이면 `nhead = 3`, `detail = 0` 으로 셈한다. `handle_key` 의 `page` 계산(`_loop`)도 같은 인자를 넘긴다. 높이 6~9 에서 끝 키 뒤 선택행이 그려지는지 보는 검사를 `tests/test_tui_user_facing.py` 의 `_draw` 검사 옆에 단다.

3. **[Low] `DEFAULT_DIR` — 설치본에서는 저장소 루트가 아닌 곳을 가리킨다.**
   `Path(__file__).resolve().parents[3]` 은 `src/sectorflow/tui/flow_app.py` 체크아웃에서만 저장소 루트다. wheel·`uv tool install`·`uvx` 설치본에서는 `.../site-packages/sectorflow/tui/flow_app.py` 라 세 단계 위가 `site-packages` 의 부모(예: `lib/python3.11`)가 된다.
   실패 시나리오: 설치본 사용자가 `--dir` 없이 `sw-flow` 를 부르면 "리포트를 찾을 수 없다: .../lib/python3.11/reports/latest/numbers.html" 이 뜬다. 안내(`no_report_help`)가 `--demo`·`--dir` 을 알려 주므로 막히지는 않지만, 경로가 사용자가 만든 적 없는 곳이라 혼란스럽다. 원장 앱도 같은 기본값을 쓴다.
   제안: `_REPO_ROOT / "pyproject.toml"` 이 있을 때만 그 경로를 기본으로 쓰고, 아니면 현재 폴더의 `reports/latest` 를 쓰거나 기본값 없이 "폴더를 `--dir` 로 주라" 는 안내로 끝낸다.

4. **[Low] `_keep_selection` — 드릴다운 중 다른 시장·창으로 옮겼을 때 보던 섹터가 없으면 조용히 다른 섹터를 연다.**
   `change()` 안의 `State.cycle` 이 `row = 0` 으로 되돌린 뒤, 새 `rows()` 에서 같은 섹터를 못 찾으면 `row` 가 0 에 남는다. 드릴다운은 그대로 켜져 있으므로 목록이 새 표의 첫 섹터 종목으로 바뀐다.
   실패 시나리오: 거래소에만 있는 섹터의 종목 목록을 보다가 `m` 으로 코스닥으로 옮기면(그 섹터는 `absent_row` 라 빠진다) 화면이 코스닥 표 맨 위 섹터의 종목 목록이 된다. 제목 줄이 섹터 이름을 적으므로 숨지는 않지만, 사용자는 "같은 섹터를 다른 시장에서 본다" 고 믿고 키를 눌렀다. 1일 창으로 가는 `1` 키(그날 집계에 없는 섹터)에서도 같다.
   제안: 섹터를 못 찾았고 `st.drill` 이면 드릴다운을 닫거나(`st.drill = False`), 섹터 표 첫 행으로 간다는 사실을 힌트바 한 줄로 적는다. 키 하나 뒤의 상태를 보는 검사로 고정한다.

5. **[Low] `load` — 파일 열기의 `OSError` 를 잡지 않는다.**
   `UnicodeDecodeError` 는 문장으로 바꾸지만 `PermissionError`·`IsADirectoryError` 등 `OSError` 는 잡지 않는다. `os.path.exists` 를 통과한 뒤 읽기에서만 나는 오류다. 같은 메시지 조립 경로의 `missing_report_hint`(`flow_view`)도 읽기 예외를 잡지 않는다.
   실패 시나리오: 다른 사용자 소유의 리포트 폴더를 `--dir` 로 열면 문장 대신 트레이스백이 나온다.
   제안: `except OSError as e: raise SystemExit(f"{path} 를 읽지 못했다: {e.strerror}") from None`.

6. **[Low] `_loop` — 그리기 도중의 Ctrl-C 가 트레이스백으로 끝난다.**
   `KeyboardInterrupt` 는 `_read_key` 를 감싼 `try` 에서만 잡힌다. 첫 진입의 `all_picks`(섹터마다 `names()` 전수)나 첫 화면 조립처럼 시간이 드는 그리기 중에 Ctrl-C 를 누르면 `curses.wrapper` 가 터미널을 되돌린 뒤 트레이스백이 그대로 나온다.
   실패 시나리오: 느린 호스트에서 화면이 늦게 뜨자 Ctrl-C 로 나간 사용자가 트레이스백을 본다. 동작은 끝나므로 해는 작다.
   제안: `run_curses` 에서 `curses.wrapper` 호출을 `except KeyboardInterrupt: raise SystemExit(130)` 으로 감싸 조용히 끝낸다.

7. **[Info] 전 종목 화면에서 `1` 키는 커서(`arow`)를 0 으로 되돌리지 않는다.**
   전 종목 갈래의 `w`·`m`·`a` 는 `arow = 0` 으로 되돌리지만, `1` 은 그 갈래보다 앞의 공통 분기에서 `_keep_selection(st, lambda: st.goto_window(ONE_DAY))` 로 처리돼 `arow` 를 건드리지 않는다. 1일 창에는 섹터 G 가 없어 전 종목 목록이 비므로 지금은 빈 목록 안내만 보이고 해가 없다. 다음 `w` 가 0 으로 되돌린다. 갈래마다 커서 초기화 규칙이 다르다는 점만 남는다.

8. **[Info] 성능 — 키 하나에 같은 계산을 여러 번 한다.**
   도움말 안의 키마다 `help_lines(80, 0, 10**6, help_entries(st))` 로 전체 도움말을 만들어 줄 수만 센다. `banner_key` 는 `banner_lines` 를 두 번 만들고 `banner_view` 로 한 번 더 만든다. `_keep_selection` 은 드릴다운이 아니어도 `st.names()` 를 앞뒤로 부른다. 드릴다운의 `handle_key` 도 `len(st.names())` 를 센다. 대화형 규모에서는 문제가 아니지만 `flow_view` 문서 7번(캐시 없는 `names()`)과 합쳐지면 느린 호스트에서 키 반응이 둔해진다. 도움말 `total` 은 `State` 에 캐시해도 된다(리포트 절은 State 수명 동안 바뀌지 않는다).

9. **[Info] `hint_text` — 잘림 판정을 결과 문자열의 `…` 유무로 한다.**
   후보마다 `hint_line` 결과에 `…` 가 있으면 잘렸다고 본다. 열 설명 자체에 `…` 가 들어 있으면 늘 마지막(가장 짧은) 후보로 떨어진다. 지금 `HINT_DESC` 에는 `…` 가 없으므로 해는 없다. `hint_line` 이 잘렸는지를 함께 돌려주면 문자열 검사가 필요 없다.

10. **[Info] 가독성·작은 정리 거리.**
    - `pad_footer` 가 부를 때마다 함수 안에서 `from sectorflow.tui.flow_view import pad` 를 한다. 순환 import 이유가 없으므로(이미 같은 모듈에서 여러 이름을 import 한다) 머리 import 에 넣으면 된다.
    - `_help_desc` 는 `hint_desc` 를 그대로 부르는 한 줄 감쌈이다.
    - `JAMO_TO_ASCII` 의 `"ㄲ": "R"`·`"ᄁ": "R"` 은 앱이 `R` 을 듣지 않아 효과가 없다(`flow_view.IME_NOTE` 가 이 사실을 적는다). 원장 앱이 같은 표를 확장해 쓰므로 지우기 전에 원장이 `R` 을 듣는지 확인해야 한다.
    - `load` 가 페이로드 dict 에 `report_warnings` 키를 직접 끼워 넣는다. 페이로드 키와 앱 상태가 한 이름 공간에 섞여, 생산자가 같은 이름의 키를 싣게 되면 조용히 덮인다. `State` 의 필드로 따로 두는 편이 안전하다.
    - `load` 의 정규식 `const D = (\{.*?\});\n` 은 짧은 일치(non-greedy)라 JSON 본문 안에 `});` 와 줄바꿈이 이어지면 거기서 끊긴다. `json.dumps` 기본 출력은 문자열 안 줄바꿈을 `\n` 으로 이스케이프하고 들여쓰기를 하지 않으므로 지금은 안전하다. 생산자(`scripts/sector_numbers.py`) 쪽 형식과 짝지은 검사가 이 전제를 지킨다는 점을 주석에 남겨 두면 좋다.

11. **정확성 — 확인했고 문제없는 자리.**
    - 도움말 스크롤: 그려지는 본문 줄 수(`help_lines` 의 `height - 1` = `h - 2`)와 `help_page`(`h - 2`)와 `help_foot` 의 `shown`(`h - 2`)이 같다.
    - 첫 화면 스크롤: `banner_key` 의 끝 판정과 `flow_view.banner_view` 의 하한이 같은 식이고, `banner_view` 를 한 번 불러 `brow` 를 하한에 맞춘다.
    - 섹터 표·드릴다운의 머리 줄 수는 `layout` 의 `nhead`(1·3)와 `table_lines`·`names_lines` 가 돌려주는 값(1·3)이 같다(전 종목만 어긋난다 — 2번).
    - `_row_attr` 가 세 갈래의 선택·얇음·본문 바탕을 한 곳에서 정하고, `_put` 은 선택행에 부호색을 덧칠하지 않아 선택 띠에 구멍이 생기지 않는다.
    - `_read_key` 의 `-1` 정규화와 `handle_key` 의 `-1` 종료가 짝을 이뤄 끊긴 세션이 돌지 않는다(`tests/mutations.toml` 의 `ssh-zombie` 가 지킨다).

12. **보안.**
    네트워크·셸·DB 를 쓰지 않는다. 읽는 파일은 사용자가 준 폴더의 리포트뿐이고 쓰기는 없다. 페이로드 문자열(종목명 등)은 `addstr` 로 그리는데, ncurses 는 제어 문자를 `^[` 같은 표기로 바꿔 그리므로 이스케이프 시퀀스가 터미널로 그대로 흘러가지 않는다. 다만 그 표기는 두 칸이고 `cell_width` 는 한 칸으로 세므로 그 행의 폭이 어긋날 수 있다(생산자가 이름을 정제한다는 전제). `ESCDELAY` 를 `os.environ` 에 설정하는 것은 이 프로세스와 자식 프로세스에만 미친다(자식을 띄우지 않는다).

## 테스트 커버리지

검사 이름은 `tests/mutations.toml` 의 guard 목록과 검사 파일 머리를 읽어 확인했다(전수 검색은 하지 않았다).

- `tests/test_tui_smoke.py` — pty 에서 실제 curses 경로: 터미널이 사라지면 끝남(`ssh-zombie`), ESC 단독이 종료가 아님(`esc-quits`), 리사이즈가 도움말을 닫지 않음(`resize-closes-help`).
- `tests/test_tui_user_facing.py` — `handle_key` 로 창·시장·주체 키에서 섹터 유지(`window-key-loses-sector`·`market-key-loses-sector`), 정렬 키는 맨 위로(`sort-key-keeps-row`), 드릴다운 종목 패널이 그려짐(`drill-panel-not-drawn`, `_draw` 직접 호출), 첫 화면 `q`(`banner-swallows-q`), `terminal_problem`(`no-tty-check`·`no-locale-check`), curses 실패가 문장(`curses-error-traceback`), `load` 의 비 UTF-8 안내(`flow-load-decode-traceback`).
- `tests/test_tui_flow_view.py` — 전 종목 끝 키가 진짜 마지막 행에 섬(`allv-end-stops-one-short`), 힌트·푸터 폭 단계(`HINT_COMBINED_TIERS`).
- `tests/test_tui_ledger_app.py` — 공용 자모 표·`normalize_key` 를 원장 쪽에서 본다.
- `tests/test_verify_report.py` — 검증 H 층의 끝 키·커서 범위 판정.

눈에 띄는 공백:

- Windows(또는 `_curses` 없음) 경로의 안내(심층 리뷰 1번).
- 전 종목 화면의 세로 배치(2번) — 높이 6~9 에서 선택행·위치 표시.
- 설치본에서의 `DEFAULT_DIR`(3번).
- 드릴다운 중 섹터가 사라지는 시장·창 이동(4번).
- `load` 의 `OSError`(5번), 그리기 중 인터럽트(6번).
- `_init_colors` 의 256색 실패 → 8색 대체 경로와 `NO_COLOR` 는 원장 쪽(`ledger-ignores-no-color`)만 변이로 지키고, 이 파일 쪽 변이는 확인한 범위에 없다.

## 개선 제안

1. `curses` 가 없는 플랫폼을 `terminal_problem` 수준의 문장으로 끝내고 README Quick start 에 조건을 적는다(1번). 공개 진입점의 첫 경험이라 가장 먼저다.
2. `layout` 이 전 종목 화면의 머리 3줄·패널 없음을 알게 한다(2번). `_loop` 의 PgUp/PgDn 걸음도 같은 값을 쓰게 한다.
3. 드릴다운 중 섹터를 잃으면 드릴다운을 닫거나 그 사실을 적는다(4번).
4. `DEFAULT_DIR` 을 체크아웃일 때만 저장소 기준으로 두고 설치본에서는 안내로 끝낸다(3번).
5. `load` 의 `OSError`, 그리기 중 Ctrl-C 를 문장·조용한 종료로 바꾼다(5·6번).
6. 도움말 `total`·첫 화면 줄 목록을 `State` 에 캐시하고, `pad_footer`·`_help_desc` 같은 얇은 감쌈과 `report_warnings` 키 끼워 넣기를 정리한다(8·10번).

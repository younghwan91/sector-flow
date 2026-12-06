# src/sectorflow/tui/ledger_app.py

자금 원장 TUI(`sw-ledger`)의 앱 층이다. 무엇을 그릴지는 전부 `src/sectorflow/tui/ledger_view.py` 의 `screen()` 이 정하고, 이 파일은 curses 초기화·색쌍 배정·한 프레임 그리기·키 입력 해석·CLI(`--dir`·`--demo`·`--dump`·`--width`)만 맡는다. `sw-flow`(`src/sectorflow/tui/flow_app.py`)와 나란히 사는 같은 제품이라 기본 리포트 경로·팔레트·키 정규화·한글 자모 대응표·curses 실행 래퍼를 `flow_app` 에서 가져온다. `pyproject.toml` 의 콘솔 진입점 `sw-ledger = "sectorflow.tui.ledger_app:main"` 이 여기를 가리킨다. 표준 라이브러리(`curses`·`argparse`·`locale`)만 쓴다.

## 공개 인터페이스

CLI — `sw-ledger [옵션]`

| 옵션 | 기본값 | 뜻 |
|---|---|---|
| `--dir` | `flow_app.DEFAULT_DIR` | 리포트 폴더(그 안의 `payload.json` 을 연다). |
| `--demo` | 꺼짐 | 합성 데모 폴더(`sectorflow.demo.ensure()`)로 띄운다. 실데이터가 아니고 DB 가 필요 없다. 주면 `--dir` 은 무시된다. |
| `--dump` | 꺼짐 | 색 없는 평문을 표준 출력에 찍고 끝낸다(`ledger_view.render_text`). |
| `--width` | 100 | `--dump` 의 폭. 1 미만이면 `argparse` 오류(종료 코드 2). |

키(본 화면)

| 키 | 동작 |
|---|---|
| `↑` `↓` `j` `k` | 지금 화면의 자리(`Model.scroll_attr`: 원장·전개는 커서 `row`, 동시성은 `crow`, 한계는 `hrow`)를 한 칸. |
| `PgDn` `Space` / `PgUp` | 한 화면(`page = 높이 − 6`). |
| `g` `Home` / `G` `End` | 처음 / 끝(10**6 을 넣고 `screen()` 이 잘라 되돌려 적는다). |
| `v` / `V` | 화면 순환(원장·전개·동시성·한계) / 역방향. 자리를 지우지 않는다. |
| `w` `W`, `m` `M`, `a` `A` | 구간·시장·주체 순환. 보던 섹터에 머문다(`_keep_row`). |
| `s` `S` | 정렬 순환 — `Model.sortable`(원장·전개)일 때만. |
| `d` | β제거 토글(동시성 화면에서 보인다). |
| `?` `F1` | 전면 도움말 열기. |
| `q` | 종료. `Esc` 는 종료가 아니다. |

키(도움말 안)

`↑↓ j k`·`PgDn Space PgUp`·`g Home G End` 로 스크롤, `q`·`Esc`·`?`·`Enter` 로 닫기만 한다(종료하지 않는다).

모듈 수준 이름

| 이름 | 뜻 |
|---|---|
| `C_HEAD`, `C_POS`, `C_NEG`, `C_DIM`, `C_SEL`, `C_BAN`, `C_BODY`, `C_AMBER` | 색쌍 번호 1~8. |
| `C_HEAT` | 히트맵 색쌍 기준(10). 등급 lv 의 쌍은 `C_HEAT + 5 + lv`. |
| `HEAT_256` | 256색 발산 팔레트(음수 파랑 ← → 양수 빨강, 국내 관행). |
| `LEDGER_JAMO` | `flow_app.JAMO_TO_ASCII` + 원장 전용 `ㅍ→v`·`ㅇ→d`(호환 자모·첫소리 자모 둘 다). |
| `LEDGER_JAMO_KEY(ch: str) -> int` | 한 글자를 `_key` 가 아는 정수 키로. 대문자로 시작하지만 함수다. |
| `main() -> None` | CLI 진입점. |

내부 함수: `_init_colors(scr=None) -> int`, `_dim_attr()`, `_sel_attr()`, `_heat_attr(level)`, `_put(scr, y, line, attr)`, `_hl_span(scr, y, span, attr)`, `_colorize_amounts(scr, y, line)`, `_draw(scr, mo)`, `_keep_row(mo, change)`, `_key(mo, ch, page) -> bool`, `_read_key(scr) -> int`, `_loop(scr, mo)`.

## 데이터 흐름

```
argv
  -> main: locale.setlocale(LC_ALL, "")   (get_wch 가 한글을 한 글자로 주게)
           argparse -> --width 검사
           --demo 면 sectorflow.demo.ensure() 가 지은 폴더로 --dir 대체
  -> ledger_view.load(dir) -> Model(payload)
  -> --dump : render_text(mo, width) -> stdout (BrokenPipe 는 조용히 /dev/null 로 돌림)
  -> 아니면 flow_app.run_curses(_loop, mo)
        _loop: curs_set(0) -> _init_colors(scr) -> keypad(True)
          반복: _draw(scr, mo)
                  screen(mo, 폭-1, 높이) 한 번
                  도움말이면 위·아래 끝 줄 띠, 구역 제목 앰버, 나머지 본문색
                  아니면 행마다 속성(선택행 / 맨 위 헤더 / 표 머리 첫 줄 / 나머지 머리 /
                        얇은 섹터 / 본문) -> 동시성 외 화면은 color_spans 로 부호색 덧칠
                        -> marks(최종 좌표) 에 히트맵 색 -> 힌트·상태줄·배너
                _read_key: get_wch -> 자모 대응/normalize_key -> int
                -1(터미널 소실) 이면 종료, KEY_RESIZE 면 다시 그림
                _key(mo, ch, page) 가 False 면 종료
```

- 읽는 것: 리포트 폴더의 `payload.json`(실제 읽기는 `ledger_view.load`), 환경 변수 `NO_COLOR`(비어 있지 않으면 색을 안 쓴다), 로케일 환경(`LANG`·`LC_*`, `setlocale` 경유), 터미널 능력(`curses.has_colors`·`COLORS`·`COLOR_PAIRS`).
- 쓰는 것: 터미널 화면, `--dump` 일 때 표준 출력. 파일은 쓰지 않는다.
- 종료 코드: 정상 0, `argparse` 오류 2, `load` 의 `SystemExit(메시지)` 는 1.

## 호출 관계

부르는 쪽

- 콘솔 진입점 `sw-ledger`(`pyproject.toml` `[project.scripts]`), `python -m` 경로(`if __name__ == "__main__"`).
- `tests/test_tui_ledger_app.py` — 가짜 스크린으로 `_draw`·`_key`·`main` 배선을 본다(`import sectorflow.tui.ledger_app as app`).
- 렌더·pty 검증 `scripts/verify_merge.py --only render,pty`(저장소 `CLAUDE.md`)와 `scripts/verify_report.py` 의 화면 검사가 `sw-ledger` 를 돌린다고 모듈 주석·`tests/test_verify_report.py` 머리말이 적는다.

부르는 것

- `sectorflow.tui.flow_app` — `DEFAULT_DIR`, `JAMO_TO_ASCII`, `RICH_*` 색 번호 8개, `normalize_key`, `run_curses`.
- `sectorflow.tui.flow_view` — `color_spans`(부호값 위치), `is_section`(도움말 구역 제목 판정).
- `sectorflow.tui.ledger_view` — `Model`, `help_total`, `load`, `render_text`, `screen`, `status_title_span`.
- `sectorflow.demo.ensure`(`--demo` 일 때만 늦게 import — 화면만 볼 때 pandas 를 안 부르게).

## 불변식·단위·경계

- 좌표 계약: `screen()` 이 돌려준 `marks` 의 y 는 **최종 화면 좌표**다. `_draw` 는 더하지 않는다. `hint_y`·`status_y`·`banner_y` 도 그대로 쓴다.
- 폭: `_draw` 는 `getmaxyx()` 의 폭에서 1을 빼서 넘긴다 — 오른쪽 아래 끝 칸 쓰기 실패를 피한다. `_put` 은 그래도 나는 `curses.error` 를 삼킨다.
- 색: 색으로만 전하는 정보는 없다. 얇은 섹터 `~`, 최대일몫 `!`, 히트맵 부호는 글자라 8색·`NO_COLOR`·`--dump` 에서도 남는다. 256색이면 바탕을 검정으로 박고(밝은 테마 대비), 8색이면 노랑·흰색·`A_DIM` 으로 대신한다.
- 선택행 속성은 256색에서 은은한 바탕 + 굵게, 무색에서 반전이다. 선택행에는 부호색 덧칠을 하지 않는다.
- 키 경계: 도움말이 열려 있으면 모든 키를 먼저 가로챈다. 도움말 스크롤 하한은 `help_total() − page`(항목 수 기준, 0 미만이면 0)다. 본 화면 스크롤 값은 키가 상한 없이 올리고 `screen()` 이 매 프레임 범위로 되돌려 적는다.
- 한글 키: `get_wch` 가 준 한 글자 문자열이 자모면 두벌식 같은 자리의 ASCII 로 바꾼다. Shift 로 다른 자모가 나오는 자리는 `ㅂㅈㄷㄱㅅ` 뿐이라 `V`·`M`·`A`·`S` 역방향은 한글 상태에서 소문자 동작으로 떨어진다(도움말이 적는다).
- 시간대·날짜 처리는 없다.

## 오류 처리와 종료 코드

- `_init_colors`: 256색 초기화 중 `curses.error` 면 8색으로 내려간다. 8색 분기의 `init_pair` 는 감싸지 않는다(리뷰 3). `bkgd` 실패는 삼킨다.
- `_put`·`_hl_span`·`_colorize_amounts`·히트맵 `chgat` 은 `curses.error` 를 삼킨다(화면 밖 좌표·마지막 칸).
- `_read_key`: `get_wch` 의 `curses.error` 를 -1 로 바꾸고, `_loop` 는 -1 이면 즉시 끝낸다 — SSH 끊김·창 닫힘에서 100% CPU 로 도는 좀비를 막는 장치다. `KeyboardInterrupt` 는 키를 기다리는 동안만 잡아 조용히 끝낸다.
- `main`: `--width < 1` 이면 `ap.error`(종료 2). `load` 실패는 `SystemExit(메시지)`(종료 1). `--dump` 의 `BrokenPipeError`(예: `| head`)는 표준 출력을 `/dev/null` 로 돌려 종료 시 플러시가 다시 터지지 않게 한다.
- 재시도·타임아웃은 없다.

## 심층 리뷰

1. [Low] `_key`(도움말 분기) — 스크롤 하한 `bottom = help_total() − page` 의 `page` 는 `_loop` 가 넘기는 `높이 − 6` 이다. 그런데 `ledger_view.help_screen` 은 제목 1줄과 푸터 1줄만 쓰므로 한 화면에 보이는 항목은 `높이 − 2` 다. 그래서 `G`·`End`·연속 PgDn 은 마지막 항목이 화면 맨 아래에 닿은 뒤에도 4줄 더 내려가 화면 아래에 빈 줄 넷이 남는다. 실패 장면: 높이 30 에서 도움말 끝으로 가면 마지막 항목 아래에 빈 줄이 남고, 그만큼 앞 항목이 화면 위로 밀려나 한 화면에 보이는 양이 줄어든다(`help_lines` 가 오프셋을 따로 되돌리지 않는다는 전제 — `help_screen` 은 모자란 줄을 빈 줄로 채운다). 제안: 도움말 분기에서는 `page` 대신 `screen()` 이 쓰는 본문 높이(`높이 − 2`)를 쓰거나, `help_screen` 이 `help_row` 를 `max(0, total − (height − 2))` 로 되돌려 적게 한다(본 화면이 `screen()` 에서 하는 것과 같은 규율).

2. [Low] `_draw`·`ledger_view.screen` — 원장·전개가 최소 폭 미만이라 표 대신 안내를 낼 때도 `cursor` 가 계산되어 안내 아래 빈 패딩 줄이 선택색으로 칠해진다(원인은 뷰 층, `docs/code_reviews/src/sectorflow/tui/ledger_view.py.md` 리뷰 3). 앱은 받은 좌표를 그대로 쓰므로 여기서 고칠 일은 아니지만, 화면에서 보이는 결과는 이 파일의 `_sel_attr` 이 만든다.

3. [Low] `_init_colors` — 8색 분기의 `curses.init_pair` 호출은 `try` 밖이다. `has_colors()` 는 참인데 `COLOR_PAIRS` 가 9 미만인 터미널(드물다)에서는 `curses.error` 가 그대로 올라가 앱이 뜨지 않는다. 256색 분기는 같은 실패를 잡아 내려가는데 마지막 단계에는 떨어질 곳이 없다. 제안: 8색 분기도 감싸서 실패하면 `_COLORS = 0`(무색)으로 떨어진다.

4. [Low] `_loop` — `KeyboardInterrupt` 는 `_read_key` 대기 중에만 잡는다. `_draw` 안(동시성 첫 계산, 한계·도움말 첫 열람의 `comove_ranges`)에서 Ctrl-C 를 누르면 예외가 `run_curses` 로 올라간다. 그 뒤 처리(터미널 복원·메시지)는 `flow_app.run_curses` 에 달려 있다. 제안: `_loop` 전체를 `try/except KeyboardInterrupt: return` 으로 감싸 두 지점의 동작을 같게 한다.

5. [Low] `main` — `--demo` 와 `--dir` 을 같이 주면 `--dir` 을 말없이 버린다. 실데이터 폴더를 보려던 사용자가 데모 표지를 놓치면 합성 숫자를 실데이터로 읽을 수 있다(제목 줄의 `[합성 데모]` 표지가 이를 막는 마지막 장치다). 제안: 둘을 상호 배타 그룹으로 묶는다(`flow_app` 과 같이 맞춘다).

6. [Low] `main` — `--width` 에 상한이 없다. `--width 100000` 이면 모든 줄이 십만 칸 공백으로 패딩되어 덤프가 수십 MB 가 된다. 사용자가 일부러 주는 값이라 위험은 작다. 제안: 합리적 상한(예: 1000)을 둔다.

7. [Info] `LEDGER_JAMO_KEY` — 함수인데 상수처럼 대문자 이름이다. 읽는 사람이 dict 로 오인하기 쉽다. 제안: `ledger_jamo_key` 로 바꾸고 옛 이름은 별칭으로 남긴다.

8. [Info] `_keep_row` — 정렬(`s`)과 β제거(`d`)는 `_keep_row` 를 거치지 않는다. `s` 는 `Model.cycle` 이 커서를 0 으로 되돌리는 것이 의도(새 순서의 맨 위)로 보이고, `d` 는 원장 행 순서를 바꾸지 않아 문제가 없다. 동작은 일관되지만 도움말에 "정렬을 바꾸면 맨 위로" 라는 문장은 없다.

9. [Info] 색 판정 단일화 — 부호값 위치(`color_spans`)·구역 제목(`is_section`)·팔레트(`RICH_*`)를 `flow_view`·`flow_app` 한 곳에서 가져와 두 앱이 갈라지지 않게 한 구조는 좋다. 좌표는 뷰가 내고 앱은 칠하기만 한다는 계약(`marks`·`status_title_span`)도 일관된다.

보안: 입력은 로컬 JSON 과 키보드뿐이고 셸·네트워크·파일 쓰기가 없다. 동시성: 단일 스레드 이벤트 루프다.

## 테스트 커버리지

- `tests/test_tui_ledger_app.py` — 가짜 스크린(`addstr`·`chgat` 기록)으로 히트맵 색 좌표가 부호 글자와 같은 칸인지, 하단 줄이 폭 80 에서 키를 잃지 않는지, `v`·`a`·`d`·↑↓ 가 실제로 상태를 바꾸는지, `--dump` 가 `--width` 를 따르는지 본다(모듈 머리말).
- `tests/test_tui_ledger_view.py` 는 뷰 층만 본다.
- 실제 터미널 pty 스모크는 `scripts/verify_merge.py` 의 pty 단계가 한다.

빈틈

- 도움말 스크롤 하한과 보이는 줄 수의 일치(리뷰 1).
- `NO_COLOR`·8색·색쌍 부족 터미널의 `_init_colors` 경로(리뷰 3)를 가짜 curses 로 보는 검사.
- `--demo` 와 `--dir` 동시 지정(리뷰 5).

## 개선 제안

1. 도움말 스크롤 하한을 실제 보이는 높이로 계산한다(리뷰 1).
2. 8색 초기화 실패도 무색으로 떨어지게 감싼다(리뷰 3).
3. Ctrl-C 처리를 루프 전체로 넓힌다(리뷰 4).
4. `--demo`·`--dir` 을 상호 배타로 묶는다(리뷰 5).
5. 함수 이름 `LEDGER_JAMO_KEY` 를 소문자로 바꾼다(리뷰 7).

# scripts/map_card.py

역할 — 수급 지도 공유 카드 촬영기다. 리포트 폴더의 `map.html` 을 Chromium(Playwright)으로 카드 배치(`map.html?card=tall|wide`)로 열어 `map.png`(1080×1350)·`map_wide.png`(1200×675)를 찍는다. 카드의 모양(정지·입자 없음·조작 없음·단위·근사·출처 줄·데모 표지)은 페이지 자신이 그리고, 이 스크립트는 열어서 검사하고 찍을 뿐이다. 네트워크는 쓰지 않는다(파일 밖 요청은 막는다). 카드는 폴더 안의 파일이며 밖으로 보내는 기능은 없다. 일일 배치의 부속 산출물, BYO 명령의 선택 단계, 날짜 카드 촬영기(`scripts/day_cards.py`)의 촬영 엔진으로 쓰인다. Chromium 찾기·시간 상한·넘침 측정은 다이제스트 카드와 같은 것을 `scripts/digest.py` 에서 빌려 쓴다.

## 공개 인터페이스

| 이름 | 시그니처·값 | 뜻 |
|---|---|---|
| `CARDS` | `(("tall", "map.png", 1080, 1350), ("wide", "map_wide.png", 1200, 675))` | (`?card=` 값, 파일, 폭, 높이) |
| `OUTPUTS` | `("map.png", "map_wide.png")` | 지우고 쓰는 파일들 |
| `READY_JS` | JS 문자열 | 두 프레임 뒤 카드 모드면 `#svg .node` 개수, 아니면 −1 |
| `NODES_OUTSIDE_JS` | JS 문자열 | SVG 상자 밖으로 나간 노드 수 |
| `CardError(RuntimeError)` | 클래스 | 카드를 찍지 않았다(이유가 메시지) |
| `NoBrowser(CardError)` | 클래스 | Playwright·Chromium 이 없다(환경 사정, 종료 2) |
| `shoot(html: Path, out: Path) -> list[str]` | | 카드마다 열어 `out` 에 찍고 찍은 파일 이름들을 돌려준다. 하나라도 못 찍으면 `CardError` |
| `main(argv=None) -> int` | | CLI |

비공개: `_digest()` — `scripts/digest.py` 를 `spec_from_file_location` 으로 불러 `RENDER_TIMEOUT_MS`, `_cached_chromium`, `FONTS_READY_JS`, `CONTENT_EXTENT_JS` 를 쓴다.

CLI

```
uv run --with 'playwright==1.48.0' python scripts/map_card.py --dir <폴더> [--out <폴더>]
```

| 옵션 | 필수 | 뜻 |
|---|---|---|
| `--dir` | 예 | `map.html` 이 있는 리포트 폴더 |
| `--out` | 아니오 | 카드를 쓸 폴더(기본 `--dir`). 게시된 폴더에서 밖으로 쓸 때 |

## 데이터 흐름

입력 — `--dir/map.html`(정적 HTML, 데이터가 `const D = …` 로 심겨 있다), `scripts/digest.py` 의 상수·JS. 환경 변수는 직접 읽지 않는다(Playwright 가 자기 변수를 읽는다).

순서(`main`):

1. `out = --out 또는 --dir`. `--out` 없이 `--dir` 의 실제 이름(`resolve().name`)이 `\d{4}-\d{2}-\d{2}` 이면 "게시된 폴더에는 쓰지 않는다" 를 표준 오류에 찍고 2.
2. `out.mkdir(parents=True, exist_ok=True)` 후 `clear()` — `OUTPUTS` 를 지운다(옛 카드가 오늘 것처럼 남지 않게).
3. `map.html` 이 파일이 아니면 `CardError` → 1.
4. `shoot(html, out)`:
   - `playwright.sync_api` 임포트 실패 → `NoBrowser`.
   - `chromium.launch(timeout=RENDER_TIMEOUT_MS)`. 실패하면 `_cached_chromium()` 경로로 다시 띄우고, 그것도 없으면 `NoBrowser`.
   - 카드마다: 새 페이지(뷰포트 폭×높이, DPR 1, `reduced_motion="reduce"`) → `pageerror` 수집 → `page.route("**/*")` 로 `file:` 만 통과 → `goto(file://…/map.html?card=<mode>, wait_until="load")` → `FONTS_READY_JS` → `READY_JS`. 페이지 예외가 있으면, 카드 모드를 모르면(−1), 노드가 0 이면, `NODES_OUTSIDE_JS` 가 0 이 아니면, `CONTENT_EXTENT_JS` 가 뷰포트를 1px 넘게 넘치면 `CardError`. 통과하면 (0,0,w,h) 로 잘라 `out/<파일>` 에 스크린샷.
   - `finally: browser.close()`.
5. `NoBrowser` → 2(옛 카드는 이미 지운 상태), 그 밖의 모든 예외 → `clear()` 후 1, 성공 → 표준 출력 `[map_card] <out>: map.png · map_wide.png`, 0.

출력 — `out/map.png`, `out/map_wide.png`(둘 다이거나 둘 다 없거나), 표준 출력·오류 한 줄.

```
--dir/map.html
     |
 [게시 폴더 이름? -> 2]   [clear(): map.png, map_wide.png 삭제]
     v
 sync_playwright -> chromium.launch (실패 -> digest._cached_chromium -> 실패면 NoBrowser=2)
     |
     +-- for (tall|wide):
     |      goto file://...map.html?card=mode  (file: 만 허용)
     |      FONTS_READY -> READY(노드 수) -> 예외/모드/빈 그림/노드 밖/넘침 검사
     |      screenshot clip 0,0,w,h -> out/<파일>
     v
 성공 0 | CardError 등 -> clear() 후 1
```

## 호출 관계

호출하는 쪽:

- `scripts/daily_report.sh` — 지도 검증(M 층)을 통과한 지도만 `UV_OFFLINE=1 _bounded 3m … --with 'playwright==1.48.0' python scripts/map_card.py --dir "$BUILD"`. `$BUILD` 는 `<기준일>.building.<pid>` 라 게시 폴더 거절에 걸리지 않는다. 실패는 `SIDE_FAIL` → 75 경고.
- `src/sectorflow/byo.py` — `card()` 가 `CARD_SCRIPT` 로 `--dir out` 을 넘긴다(체크아웃에서만; wheel 에는 이 파일이 실리지 않는다).
- `scripts/day_cards.py` — `_load("map_card")` 로 불러 `shoot` 을 날마다 부르고 `NoBrowser`·`CardError` 로 종료 코드를 가른다.
- 검사: `tests/test_map_card.py`(모듈 직접 로드), `tests/test_day_cards.py`(가짜 촬영기로 대체), `tests/test_byo_map.py`(가짜 생성기 파일로 대체).
- `scripts/day_cards.py` 의 `WATCHED` 가 이 파일을 감시 경로로 갖는다.

부르는 쪽: `playwright.sync_api`(선택 의존성), `scripts/digest.py`(파일 경로로 로드).

## 불변식·단위·경계

- 원자성(약한 형태) — 정상 경로에서는 둘 다 찍거나, 실패하면 `clear()` 로 둘 다 지운다. 시작할 때도 지운다. 그래서 "옛 카드가 오늘 것처럼 남는" 일은 예외가 파이썬까지 올라오는 실패에서는 없다(시그널 종료는 심층 리뷰 3).
- 네트워크 차단 — `file:` 로 시작하지 않는 요청은 `abort()`. 글꼴은 시스템 글꼴로 떨어진다.
- 크기 — 뷰포트 = 카드 크기, DPR 1, 스크린샷 `clip` 으로 정확히 그 크기. 넘침 허용 오차 1px.
- 빈 카드 금지 — 노드 0 이면 찍지 않는다. 카드 모드를 모르는 옛 `map.html` 이면(−1) 찍지 않는다.
- 게시 폴더 보호 — `--out` 이 없을 때만, 폴더 이름이 날짜 꼴이면 거절한다. `--out` 을 주면 검사하지 않는다(명시한 쓰기).
- 시간 상한 — 브라우저 띄우기·이동·기본 대기·스크린샷 모두 `digest.RENDER_TIMEOUT_MS`.

## 오류 처리와 종료 코드

| 코드 | 경우 |
|---|---|
| 0 | 두 카드를 찍었다 |
| 1 | `map.html` 없음, 페이지 예외, 카드 모드 모름, 빈 그림, 노드가 그림 밖, 내용 넘침, 그 밖의 브라우저 예외(시간 초과 포함) — 찍던 카드는 지운다 |
| 2 | Playwright·Chromium 없음(`NoBrowser`), 또는 `--out` 없이 날짜 이름 폴더(게시 폴더) |
| 2 | argparse 오류 |

재시도는 없다(기본 Chromium 실패 시 캐시된 Chromium 으로 한 번 더 띄우는 것뿐). `browser.close()` 는 `finally` 에서 늘 부른다.

## 심층 리뷰

1. **[Low] `main` — 종료 코드 2 가 세 가지 뜻을 진다.** 머리말은 "2 Playwright·Chromium 이 없다" 만 적지만, 게시 폴더 거절도 2 를 돌려주고(`test_card_refuses_a_published_folder_and_clears_stale_cards` 가 이것을 못박는다), argparse 오류도 2 다. 호출자(`src/sectorflow/byo.py` 의 `card`)는 rc 만 보고 "생성기가 2 로 끝났다" 고 적어, 날짜 이름 폴더를 쓴 BYO 사용자는 원인을 알 수 없다. 배치에서는 `$BUILD` 이름 때문에 거절이 일어나지 않아 영향이 없다. 제안: 거절에 다른 코드(예: 3)를 주고 머리말의 종료 코드 표를 고친다.

2. **[Low] `main` — 잘못된 `--dir` 에도 폴더를 만든다.** `out = d` 일 때 `out.mkdir(parents=True, exist_ok=True)` 가 `map.html` 존재 확인보다 먼저 돈다. `--dir` 를 잘못 치면 빈 폴더(필요하면 부모까지)가 생기고 1 로 끝난다. 제안: `html.is_file()` 확인을 `mkdir` 앞으로 옮기거나, `--out` 을 준 경우에만 만든다.

3. **[Low] `shoot` — 시그널로 끊기면 반쪽 카드 세트가 남을 수 있다.** 카드는 최종 이름으로 바로 쓴다. 배치의 `_bounded 3m` 이 TERM 을 보내면 파이썬 기본 처리로 즉시 끝나 `except`·`clear()` 가 돌지 않는다. 첫 카드(`map.png`)를 찍은 뒤 둘째 카드에서 멈춰 상한에 걸리면 `map.png` 만 남은 폴더가 `SIDE_FAIL` 경고와 함께 게시된다. 남은 `map.png` 는 그날 지도로 찍은 것이라 숫자가 틀리지는 않지만, "둘 다 아니면 없음" 이라는 약속은 깨진다. 제안: 임시 이름(`.map.png.tmp`)에 찍고 둘 다 성공하면 `os.replace`, 또는 SIGTERM 을 예외로 바꾸는 처리기.

4. **[Low] `shoot` — 페이지 예외를 한 번만 확인한다.** `errors` 는 `READY_JS` 직후에만 본다. 넘침 측정이나 스크린샷 사이에 난 `pageerror` 는 카드를 막지 못한다. 그림을 다 그린 뒤라 영향은 작다. 제안: 스크린샷 직전에 한 번 더 확인한다.

5. **[Info] `_digest` — 부를 때마다 `scripts/digest.py` 를 새로 실행한다.** `shoot` 한 번에 한 번이지만, `scripts/day_cards.py` 는 날마다 `shoot` 을 불러 같은 모듈을 날짜 수만큼 다시 실행하고 Chromium 도 날마다 새로 띄운다. 수 초 단위라 기능 문제는 아니다. 제안: `functools.cache` 와 브라우저 재사용(여러 HTML 을 한 브라우저로)을 고려한다.

6. **[Info] `shoot` — 페이지는 성공 경로에서만 닫는다.** 예외가 나면 `page.close()` 를 건너뛰지만 `finally: browser.close()` 가 함께 정리하므로 누수는 없다.

7. **[Info] 보안** — `page.route` 로 `file:` 밖 요청을 모두 끊어 외부로 나가는 요청이 없다. 입력 HTML 은 이 저장소 생성기가 만든 것이다. 출력은 지정 폴더 안의 두 파일뿐이다.

8. **[Info] 설계** — 카드 배치를 페이지에 두고 이 스크립트는 검사·촬영만 하는 분리는 좋다. 넘침 검사가 SVG 노드 상자(`NODES_OUTSIDE_JS`)를 따로 보는 것은 SVG 가 자기 상자 밖을 잘라 그리는 특성 때문이고, 주석이 그 이유를 적는다.

## 테스트 커버리지

- `tests/test_map_card.py` — 브라우저 없이: 카드 꼬리 문구·출처 분기(`test_card_has_basis_line`), 게시 폴더 거절과 옛 카드 지우기(지도 없음·브라우저 없음 모두, `test_card_refuses_a_published_folder_and_clears_stale_cards`), 가짜 Playwright 로 `shoot`·`main` 의 모든 분기(노드 −1·0, 노드 밖, 넘침, 기본 Chromium 실패 후 캐시 경로; `test_shoot_and_main_with_fake_playwright`). 브라우저가 있으면: 실제 PNG 크기(`test_card_sizes`), 카드 배치의 정지·표지(`test_card_layout_is_still_and_carries_its_labels`) — Playwright 가 없으면 건너뛰고 `SF_WEB_SMOKE_REQUIRED=1` 이면 실패한다.
- `tests/test_day_cards.py`·`tests/test_byo_map.py` — 이 모듈을 가짜로 바꿔 호출자 쪽 분기만 본다.
- 빈 곳: 시그널 종료 시 반쪽 세트(심층 리뷰 3), 잘못된 `--dir` 의 폴더 생성(심층 리뷰 2), 게시 폴더 거절과 브라우저 없음의 코드 구분(심층 리뷰 1)은 검사가 없다.

## 개선 제안

1. 게시 폴더 거절에 별도 종료 코드를 주고 머리말을 고친다(심층 리뷰 1).
2. 임시 이름에 찍고 둘 다 성공하면 바꿔 끼운다(심층 리뷰 3).
3. `map.html` 확인을 폴더 생성보다 앞에 둔다(심층 리뷰 2).
4. 날짜 카드처럼 여러 장을 찍는 호출자를 위해 브라우저·`digest` 모듈 재사용 경로를 둔다(심층 리뷰 5).

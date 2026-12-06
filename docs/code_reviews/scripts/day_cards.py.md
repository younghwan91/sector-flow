# scripts/day_cards.py

역할 — 공개 랜딩의 날짜 영구 링크(`d/<날짜>/`)용 공유 카드를 **합성 데모**로 찍는 손 도구다. 데모 페이로드의 마지막 `sectorflow.caption.PERMALINK_DAYS` 거래일마다 그날까지 자른 페이로드(`caption.upto`)로 지도를 짓고(`scripts/sector_map.py`), 배치의 공유 카드와 같은 길(`scripts/map_card.py` 의 `?card=wide`)로 찍어 128색으로 줄인 PNG 를 docs/images/days/ 아래 `<날짜>.png` 로 남긴다. 그다음 스크린샷 원장 `docs/SCREENSHOTS.md` 의 `<!-- day-cards -->` 표를 HEAD sha 로 다시 쓴다. 랜딩 빌드(`site/build.py`)가 이 PNG 를 바이트 그대로 싣고(`og:image`), `tests/test_screenshots_fresh.py` 가 감시 경로 변경 뒤 재촬영을 요구한다. 실데이터 카드는 배치가 리포트 폴더 안에 짓고(`map_wide.png`) 공개하지 않는다 — 이 도구는 데모 페이로드만 받는다.

## 공개 인터페이스

| 이름 | 시그니처·값 | 뜻 |
|---|---|---|
| `REPO` | 경로 | 저장소 뿌리 |
| `OUT` | `REPO/docs/images/days` | 카드 폴더 |
| `MANIFEST` | `REPO/docs/SCREENSHOTS.md` | 스크린샷 원장 |
| `COLORS` | `128` | 양자화 색 수(지도 그라데이션) |
| `WATCHED` | 7개 경로 튜플 | 카드가 기대는 코드 — 원장 행의 감시 경로 |
| `days(payload) -> list[str]` | | 마지막 `PERMALINK_DAYS` 날짜 |
| `shoot(payload, out) -> list[Path]` | | 날마다 지도를 짓고 넓은 카드를 찍어 `out/<날짜>.png` 로, 쓴 파일들 |
| `manifest_rows(names, watched, sha) -> str` | | 원장 표의 행들(이미지 × 감시 경로) |
| `stamp(text, names, sha) -> str` | | 원장 텍스트의 날짜 카드 표를 다시 쓴다(표가 정확히 하나가 아니면 `SystemExit`) |
| `main(argv=None) -> int` | | CLI |

비공개: `_load(name)`(`functools.cache` 로 `scripts/<name>.py` 를 한 번만 로드), `_git(*args)`, `_TABLE`(표 머리 + 행들 정규식).

`WATCHED` 의 내용: `scripts/day_cards.py`, `scripts/map_card.py`, `scripts/templates/sector_map.html`, `scripts/sector_map.py`, `src/sectorflow/flowmap.py`, `src/sectorflow/caption.py`, `src/sectorflow/demo.py`.

CLI

```
uv run --with 'playwright==1.48.0' --with pillow python scripts/day_cards.py [--demo-dir <폴더>]
```

| 옵션 | 필수 | 뜻 |
|---|---|---|
| `--demo-dir` | 아니오 | 이미 만든 합성 데모 폴더. 없으면 `sectorflow.demo.ensure()` 의 기본 데모 폴더 |

## 데이터 흐름

1. `_git("status", "--porcelain", "--", *WATCHED)` — 감시 경로에 커밋 안 한 변경이 있으면 표준 오류에 목록을 찍고 2(카드가 HEAD 화면이 아니게 되므로).
2. `import PIL` 실패 → 2.
3. 데모 폴더 = `--demo-dir` 또는 `demo.ensure()`. `payload.json` 을 읽어 `"demo"` 가 `True` 가 아니면 2.
4. `card = _load("map_card")`. `OUT/*.png` 를 **모두 지운다**.
5. `shoot(payload, OUT)`:
   - `sector_map` 모듈과 템플릿을 읽고 `OUT` 을 만든다. 시스템 임시 폴더에 `day-cards.XXXX` 를 만든다.
   - `days(payload)` 의 날마다: `tmp/<날짜>/map.html` = `sm.render(sm.build_map_data(caption.upto(payload, day)), template)` → `card.shoot(map.html, tmp/<날짜>)` → `Image.open(map_wide.png).convert("RGB").quantize(colors=128, method=MEDIANCUT).save(OUT/<날짜>.png, optimize=True)` → 크기 한 줄 출력.
   - `finally` 에서 임시 폴더를 지운다.
6. `NoBrowser` → 2, `CardError` → 1(둘 다 원장은 그대로).
7. 원장 `MANIFEST` 를 `stamp(…, [쓴 파일 이름], _git("rev-parse", "HEAD"))` 로 다시 쓰고 `wrote SCREENSHOTS.md`, 0.

출력 — docs/images/days/ 아래 `<날짜>.png` 들, `docs/SCREENSHOTS.md` 의 날짜 카드 표(이미지 수 × 감시 경로 7개 행, 찍은 커밋 sha), 표준 출력의 파일별 바이트 수.

```
git status -- WATCHED (더러우면 2) -> PIL 있나(없으면 2) -> demo payload (demo:true 아니면 2)
      |
      v
 OUT/*.png 전부 삭제
      |
      v
 for day in 마지막 PERMALINK_DAYS:
     caption.upto(payload, day) -> flowmap.build_map_data -> sector_map.render -> tmp/day/map.html
     map_card.shoot(tmp/day/map.html) -> tmp/day/map_wide.png (+ map.png)
     PIL quantize(128) -> OUT/day.png
      |
      v
 SCREENSHOTS.md 의 day-cards 표 = 파일 x WATCHED, sha = HEAD
```

## 호출 관계

- 호출하는 쪽: 사람이 손으로 돈다(머리말의 명령). CI·크론에서 부르지 않는다. 검사 `tests/test_day_cards.py` 가 가짜 Pillow·가짜 촬영기·임시 원장으로 `main`·`stamp` 를 부른다.
- 산출물을 쓰는 쪽: `site/build.py` 의 `day_pages`(`images/days/<날짜>.png` 가 있으면 `d/<날짜>/card.png` 로 싣고 `og:image` 로), `tests/test_screenshots_fresh.py`(원장 행의 sha 와 감시 경로 트리 대조).
- 부르는 쪽: `sectorflow.caption`(`PERMALINK_DAYS`, `upto`), `sectorflow.demo.ensure`, `scripts/sector_map.py`(`render`, `build_map_data`, `TEMPLATE`), `scripts/map_card.py`(`shoot`, `NoBrowser`, `CardError`), Pillow, `git`.

## 불변식·단위·경계

- 데모만 — 페이로드의 `"demo"` 가 정확히 `True` 여야 한다. 실데이터 카드를 공개 경로에 둘 길을 막는다.
- HEAD 화면만 — 감시 경로가 깨끗해야 찍고, 원장 sha 는 HEAD 다. 이 둘이 함께여야 "이 카드는 이 커밋의 화면" 이 참이 된다.
- 그날까지 자른 지도 — `caption.upto` 가 날짜축 배열을 그날까지 자르고 지도용 키만 남긴다(`today`·`change` 처럼 그날 배치가 계산한 값은 버린다). 그래서 카드의 `asof` 는 그날이다(`test_shoots_the_last_days_each_cut_to_its_date_and_restamps_the_ledger`).
- 모듈 정체성 — `_load` 가 캐시되어 `main` 의 `card.NoBrowser` 와 `shoot` 안에서 올라오는 예외가 같은 클래스다. 캐시가 없으면 같은 파일을 두 번 로드해 `except` 가 빗나간다.
- 원장 표 형식 — `<!-- day-cards -->` 바로 뒤의 머리줄·구분줄이 글자 그대로 맞아야 한다. 정확히 한 번 맞지 않으면 `SystemExit`.

## 오류 처리와 종료 코드

| 코드 | 경우 |
|---|---|
| 0 | 다 찍고 원장을 고쳤다 |
| 1 | `CardError`(넘침·빈 그림·페이지 예외 등) — 원장 그대로 |
| 2 | 감시 경로가 더럽다 · Pillow 없음 · 데모 페이로드가 아님 · `NoBrowser` |
| 1(트레이스백) | `CardError` 계열이 아닌 예외(Playwright 시간 초과, Pillow 오류, `git` 실패의 `CalledProcessError`, `stamp` 의 `SystemExit` 메시지) |

`_git` 은 `check=True` 라 `git` 이 없거나 저장소가 아니면 `CalledProcessError` 로 끝난다.

## 심층 리뷰

1. **[Medium] `main` — 찍기 전에 커밋된 카드를 지워, 실패하면 빈 폴더와 낡은 원장이 남는다.** `for old in OUT.glob("*.png"): old.unlink()` 가 `shoot` 보다 먼저 돈다. 셋째 날에서 `CardError`·`NoBrowser` 가 나면 앞 두 장만 새로 있고 나머지는 사라진 채 1 또는 2 로 끝나며, 원장은 옛 이미지 이름을 그대로 가리킨다. Playwright 시간 초과처럼 `CardError` 가 아닌 예외면 트레이스백으로 끝나 상태가 같다. 이 상태로 랜딩을 지으면 `site/build.py` 는 카드가 없는 날을 소셜 미리보기로 조용히 대체한다. git 으로 되돌릴 수는 있지만 도구가 "찍지 않았다" 고만 말해 사용자가 작업 트리 손상을 모를 수 있다. `test_browser_trouble_is_2_and_a_bad_card_is_1_and_the_ledger_stays` 는 원장만 보고 PNG 는 보지 않는다. 제안: 임시 폴더에 다 찍은 뒤 성공하면 `OUT` 을 통째로 바꿔 끼우고, 실패하면 `OUT` 을 건드리지 않는다.

2. **[Low] `WATCHED` — 카드 화면이 기대는 코드 일부가 감시 경로에 없다.** 카드의 글과 숫자는 `sectorflow.basis`(`DATA_BASIS_SHORT`, `DEMO_NOTICE` 꼬리 줄), `sectorflow.summary`(`fmt_big`, `dominant`), `sectorflow.josa` 와 데모 숫자를 만드는 `scripts/sector_flow.py`, 카드 준비 판정에 쓰는 `scripts/digest.py`(`FONTS_READY_JS`, `CONTENT_EXTENT_JS`)에 달려 있다. 이 파일들이 바뀌어도 `tests/test_screenshots_fresh.py` 는 재촬영을 요구하지 않아 공개 카드가 지금 화면과 어긋난 채 남을 수 있다. 제안: 감시 경로에 이 파일들(또는 `src/sectorflow` 전체)을 더하고, `demo_shots.py` 원장과 같은 기준으로 맞춘다.

3. **[Low] `main` — 감시 경로 검사가 찍는 동안의 변경을 막지 못한다.** 깨끗함을 확인한 뒤 찍는 데 수십 초가 걸리고, 원장 sha 는 맨 끝에 `rev-parse HEAD` 로 다시 읽는다. 그 사이 다른 터미널에서 커밋하면 카드는 이전 HEAD 의 화면인데 원장은 새 HEAD 를 적는다. 손 도구라 드문 일이다. 제안: 시작할 때 sha 를 한 번 읽어 그 값을 쓰고, 끝에서 HEAD 가 바뀌었으면 원장을 고치지 않고 멈춘다.

4. **[Low] `shoot` — 날마다 Chromium 을 새로 띄우고 `digest.py` 를 다시 실행한다.** `map_card.shoot` 이 호출마다 브라우저를 띄우고 `_digest()` 로 모듈을 다시 실행하므로 `PERMALINK_DAYS`(5)번 반복된다. 기능 문제는 아니고 수십 초가 더 든다.

5. **[Info] `stamp` — 표 정규식이 머리줄 글자에 묶여 있다.** 원장의 표 머리(`| 이미지 | 감시 경로 | 찍은 커밋 |`)를 사람이 고치면 `SystemExit` 로 멈춘다(fail-closed). `test_stamp_refuses_a_ledger_without_the_table` 가 이 동작을 본다.

6. **[Info] 보안·공개 표면** — 데모 표지 검사(`payload["demo"] is True`)가 이 도구의 핵심 관문이다. `--demo-dir` 로 실 리포트 폴더를 주면 거절한다(`test_refuses_a_real_payload`). 다만 표지 하나만 본다 — `site/build.py` 의 `demo_problems` 는 `DEMO.txt` 표식·`가상` 섹터 이름까지 세 겹으로 본다. 제안: 같은 `demo_problems` 를 불러 관문을 하나로 맞춘다.

## 테스트 커버리지

- `tests/test_day_cards.py` — 가짜 Pillow·가짜 `map_card`·임시 `OUT`·임시 원장으로: 마지막 5일을 그날까지 자른 지도로 찍고 옛 카드를 지우고 원장을 다시 쓴다(`test_shoots_the_last_days_each_cut_to_its_date_and_restamps_the_ledger`), 더러운 감시 경로 거절(`test_refuses_uncommitted_screen_code`), 실데이터 페이로드 거절(`test_refuses_a_real_payload`), 브라우저 사정 2·카드 결함 1 과 원장 보존(`test_browser_trouble_is_2_and_a_bad_card_is_1_and_the_ledger_stays`), 표 없는 원장 거절(`test_stamp_refuses_a_ledger_without_the_table`).
- `tests/test_screenshots_fresh.py` — 원장 행의 sha 와 감시 경로 트리를 대조(이 도구의 산출물 신선도).
- 빈 곳: 실패 시 `OUT` 의 PNG 가 지워지는 것(심층 리뷰 1), `CardError` 가 아닌 예외 경로, 실제 Pillow·Chromium 으로 찍는 경로는 검사가 없다(브라우저 없는 CI 에서는 돌 수 없다).

## 개선 제안

1. 임시 폴더에 다 찍고 성공하면 바꿔 끼운다 — 실패 시 커밋된 카드를 보존한다(심층 리뷰 1).
2. 감시 경로에 카드가 기대는 모듈·스크립트를 더한다(심층 리뷰 2).
3. 시작 시 sha 를 고정하고 끝에서 바뀌었으면 멈춘다(심층 리뷰 3).
4. 데모 판정을 `site/build.py` 의 `demo_problems` 와 공유한다(심층 리뷰 6).

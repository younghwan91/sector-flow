# site/build.py

역할 — 공개 랜딩(GitHub Pages)을 짓는 빌드 스크립트다. **합성 데모 폴더만** 받아 `_site/` 에 랜딩(`site/index.html` 그대로), 데모 지도(`map.html`, `scripts/sector_map.py`), README 와 같은 데모 그림(map-demo.gif·map-demo.png), 링크 미리보기 그림(docs/brand/social-preview.png), 그리고 날짜 영구 링크 `d/<날짜>/`(그날까지 자른 지도, 게시용 글 초안, 그날 카드)와 목록 `d/` 를 쓴다. 실데이터 폴더는 표식(`DEMO.txt`)·페이로드 `"demo": true`·섹터 이름 전부 `가상` 머리, 세 겹 관문으로 막는다. 랜딩과 날짜 쪽이 가리키는 상대 경로가 사이트 안에 다 있는지도 본다. 생성물은 커밋하지 않는다(`_site/` 는 gitignore). `.github/workflows/pages.yml` 이 main 푸시마다 이 스크립트로 짓고, `tests/test_public_surface.py`·`tests/test_site.py` 로 검사한 뒤 배포한다.

## 공개 인터페이스

상수

| 이름 | 뜻 |
|---|---|
| `REPO`, `SITE` | 저장소 뿌리, `REPO/site` |
| `IMAGES` | `("map-demo.gif", "map-demo.png")` — 랜딩에 바이트 그대로 싣는 데모 그림 |
| `URL` | 공개 랜딩의 절대 주소(링크 미리보기는 상대 경로를 못 읽는다) |
| `PREVIEW` | docs/brand/social-preview.png 경로(1280×640) |
| `DAYS_DIR` | `"days"` — 날짜 카드 폴더 이름 |
| `DEMO_PREFIX` | `"가상"` — 데모 섹터 이름 머리 |
| `MARKER` | `"DEMO.txt"` — 데모 폴더 표식 |
| `BUILT` | `".sector-flow-site"` — 이 도구가 지은 폴더 표식 |
| `_LOCAL_REF` | `href`·`src`·`srcset` 의 상대 경로(`#`·`:` 없는 것) 정규식 |

함수

| 시그니처 | 뜻 |
|---|---|
| `demo_problems(folder: Path) -> list[str]` | 공개할 수 없는 까닭들(비면 통과) |
| `local_refs(html: str) -> list[str]` | HTML 의 상대 경로(외부·쪽 안 링크·`./`·`/`·`../` 제외, 폴더는 `index.html` 로) |
| `permalink(day: str) -> str` | `URL + "d/<날짜>/"` |
| `day_pages(payload, images, sm) -> dict[str, bytes]` | 날짜 쪽 파일들과 목록 쪽 |
| `build(demo_dir, out, *, images=REPO/docs/images, preview=PREVIEW) -> list[str]` | `out` 을 새로 짓고 쓴 파일 이름(정렬)을 돌려준다. 문제가 있으면 `SystemExit`(이때 `out` 은 그대로) |
| `main(argv=None) -> int` | CLI |

비공개: `_caption()`(`sectorflow.caption` 지연 임포트), `_meta(...)`(og·twitter 메타 태그), `_page(head, body, title)`(날짜 쪽 HTML 골격 + 데모 띠·고지), `_sector_map()`(`scripts/sector_map.py` 를 파일 경로로 로드), `_DAY_CSS`.

CLI

```
uv run python site/build.py [--demo <데모 폴더>] [--out <폴더>]
```

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--demo` | 없음 | `sector-flow-demo --out` 으로 지은 데모 폴더. 없으면 임시 폴더에 `demo.ensure` 로 새로 짓고 끝나면 지운다 |
| `--out` | `REPO/_site` | 지을 폴더 |

## 데이터 흐름

입력 — 데모 폴더의 `DEMO.txt`·`payload.json`, `site/index.html`, `scripts/sector_map.py` 와 그 템플릿, `images`(기본 docs/images 폴더: `IMAGES` 둘과 `days/<날짜>.png`), `preview`. 네트워크·환경 변수는 쓰지 않는다.

`build` 순서:

1. `demo_problems(demo_dir)` — 표식 없음, 페이로드 못 읽음, `demo` 가 `True` 가 아님, 섹터 없음, `가상` 으로 시작하지 않는 섹터 — 하나라도 있으면 `SystemExit`(메시지에 까닭들).
2. `out` 이 있고 비어 있지 않은데 `BUILT` 표식이 없으면 `SystemExit`(남의 폴더를 지우지 않는다).
3. 메모리에 파일 표 `files: 이름 → 바이트` 를 짓는다:
   - `index.html` = `site/index.html`.
   - `map.html` = `sm.render(sm.build_map_data(payload), 템플릿)`.
   - `IMAGES` 둘, `PREVIEW.name`.
   - `day_pages(payload, images, sm)` — `caption.PERMALINK_DAYS` 일마다 `cap.upto(payload, day)` → `cap.caption(P, url=permalink(day), today=False)`(글 초안, 지도 낱말 검사 포함) → 카드가 있으면 `d/<날짜>/card.png` 와 그 주소를 `og:image` 로, 없으면 소셜 미리보기 → `d/<날짜>/index.html`(`_meta` + `_page`) → `d/<날짜>/map.html`(그날까지 자른 지도). 끝에 `d/index.html` 목록(최근 날 먼저).
4. 링크 검사 — `local_refs(landing)` 중 `files` 에 없는 것이 있으면 `SystemExit`. 날짜 쪽마다 `local_refs` + `href="../…"` 를 그 쪽 폴더 기준으로 `normpath` 해서 `files` 에 없으면 `SystemExit`.
5. 쓰기 — `out.parent`(있으면) 안에 `<out이름>.building.XXXX` 임시 폴더를 만들고 모든 파일과 `BUILT` 표식을 쓴 뒤 권한 0755 → `out` 이 있으면 `rmtree` → `shutil.move(stage, out)`. `finally` 가 남은 임시 폴더를 지운다.
6. 정렬한 파일 이름 목록을 돌려준다.

출력 — `out/` 아래 `index.html`, `map.html`, `map-demo.gif`, `map-demo.png`, `social-preview.png`, `d/index.html`, `d/<날짜>/index.html`, `d/<날짜>/map.html`, (카드가 있으면) `d/<날짜>/card.png`, `.sector-flow-site`. `main` 은 표준 출력에 `wrote <out>: <파일들>`, 실패는 표준 오류에 `site/build.py: <까닭>`.

```
demo 폴더 --demo_problems (DEMO.txt, demo:true, 가상 섹터)--> 거절이면 exit 2
   |
   +-- payload.json --+--> sector_map.render(build_map_data(P))          -> map.html
   |                  +--> day_pages: caption.upto(P, day)
   |                         -> caption.caption(..)  (글 초안, map_hits 검사)
   |                         -> og:image = days/<날짜>.png 있으면 그것, 없으면 social-preview
   |                         -> d/<날짜>/index.html, d/<날짜>/map.html, d/index.html
   +-- site/index.html, IMAGES, PREVIEW (바이트 그대로)
   v
 링크 검사(landing + 날짜 쪽) --없는 파일--> exit 2
   v
 stage = <out>.building.XXXX 에 쓰기 -> rmtree(out) -> move(stage, out)
```

## 호출 관계

- 호출하는 쪽: `.github/workflows/pages.yml` 의 "Build demo site" 스텝(`uv run --no-sync python site/build.py --out _site`, 데모는 이 코드로 새로 짓는다) → 이어서 "Public surface check" 가 `tests/test_public_surface.py tests/test_site.py` 를 돈다. 검사 `tests/test_site.py` 가 `spec_from_file_location` 으로 불러 `build`·`main`·`local_refs`·`IMAGES`·`PREVIEW`·`DAYS_DIR`·`SITE` 를 쓴다. 저장소 `CLAUDE.md` 의 공개 랜딩 절이 이 흐름을 적는다.
- 산출물을 읽는 쪽: GitHub Pages, `tests/test_public_surface.py`(머리말에 따르면 `_site/` 까지 본다).
- 부르는 쪽: `sectorflow.demo.ensure`(main, 데모 폴더를 주지 않았을 때), `scripts/sector_map.py`(`render`, `build_map_data`, `TEMPLATE`), `sectorflow.caption`(`PERMALINK_DAYS`, `upto`, `caption`), `sectorflow.basis`(`DEMO_MARK`, `DEMO_NOTICE`), `html.escape`.
- 입력을 만드는 쪽: `scripts/day_cards.py`(날짜 카드), `scripts/social_preview.py`(소셜 미리보기), `scripts/demo_shots.py`·`scripts/map_video.py`(데모 그림·GIF, 머리말 기준).

## 불변식·단위·경계

- 공개 관문 — 세 조건(표식·`demo` 참·`가상` 섹터)을 **모두** 만족해야 짓는다. 실패하면 아무것도 쓰지 않는다(`test_build_refuses_anything_but_a_demo`).
- 남의 폴더 보호 — 비어 있지 않은 `out` 은 `BUILT` 표식이 있을 때만 바꾼다(`test_build_will_not_wipe_a_folder_it_did_not_make`). 자기 폴더는 통째로 바꾼다(옛 파일이 남지 않는다 — `test_build_replaces_its_own_previous_output`).
- 링크 무결성 — 랜딩과 날짜 쪽의 상대 경로가 사이트 안에 다 있어야 한다. 정규식은 `#`·`:` 가 든 값(외부 주소·`data:`·쪽 안 링크)을 빼고, 랜딩에서는 `/`·`../` 시작 경로를 빼며, 날짜 쪽에서는 `../` 를 따로 모아 본다.
- 날짜 범위 — 마지막 `PERMALINK_DAYS` 거래일(`caption` 과 `scripts/day_cards.py` 가 같은 상수를 쓴다). 그날까지 자른 페이로드라 날짜 쪽 지도의 `asof` 는 그날이다.
- 링크 미리보기 — `og:image` 는 늘 절대 주소 PNG. 카드가 없는 날은 소셜 미리보기(1280×640), 있는 날은 카드(1200×675).
- 문자열 이스케이프 — 제목·설명·대체 글·글 초안·`<h1>` 날짜는 `html.escape`. 목록·다른 날 링크의 날짜(`d`)와 메타의 `url` 은 이스케이프하지 않는다(심층 리뷰 4).
- 날짜·시간대 — 페이로드 날짜 문자열을 그대로 쓴다.

## 오류 처리와 종료 코드

| 코드 | 경우 |
|---|---|
| 0 | 지었다 |
| 2 | `build` 의 `SystemExit` — 데모가 아님, 남의 폴더, 랜딩·날짜 쪽의 깨진 링크(아무것도 안 남긴다) |
| 1(트레이스백) | `build` 안의 다른 예외 — 데모 그림·미리보기 파일 없음(`FileNotFoundError`), `out` 이 파일(`NotADirectoryError`), `caption.CaptionError`(그날 순매수·순매도가 없음 또는 피할 말), 쓰기 오류 |
| 1 | `demo.ensure` 의 `SystemExit("…")`(데모를 짓지 못함 — `main` 의 안쪽 `try` 밖에서 난다) |
| 2 | argparse 오류 |

임시 데모 폴더(`keep`)는 `finally` 에서 지운다. 재시도는 없다. Pages 워크플로에서는 짓기 실패가 잡을 빨갛게 한다(배포 스텝만 경고로 둔다).

## 심층 리뷰

1. **[Low] `build` — 머리말의 "종료코드 2 … 아무것도 안 남김" 밖의 실패가 트레이스백으로 끝난다.** `main` 은 `SystemExit` 만 잡는다. `IMAGES` 그림이나 `PREVIEW` 가 없으면 `(images / name).read_bytes()` 의 `FileNotFoundError`, 어느 날짜에 순매수·순매도가 하나도 없거나 글에 피할 말이 들어가면 `caption.caption` 의 `CaptionError` 가 그대로 올라와 종료 1 이 된다. 쓰기 전에 나므로 `out` 은 그대로라 안전 면의 문제는 없지만, Pages 로그에서 "공개 관문 거절" 과 "입력 누락" 을 같은 꼴로 읽을 수 없다. 제안: 입력 파일 존재와 `CaptionError` 를 `SystemExit` 로 바꿔 까닭을 한 줄로 낸다.

2. **[Low] `build` — `out` 바꿔 끼우기가 원자적이지 않다.** `shutil.rmtree(out)` 다음 `shutil.move(stage, out)` 이다. `out.parent` 가 없을 때는 임시 폴더가 시스템 임시 폴더에 생기고(`dir=None`), `move` 는 파일 시스템을 건너 복사·삭제로 떨어진다. 복사 도중 실패하면 옛 `out` 은 이미 지워졌고 새 `out` 은 반쯤이다. CI 에서는 매번 새로 짓는 폴더라 영향이 작다. 제안: `out.parent` 를 먼저 만들고 그 안에 임시 폴더를 둬 늘 같은 파일 시스템 안의 `rename` 이 되게 하고, 옛 폴더는 `rename` 으로 비켜 둔 뒤 지운다.

3. **[Low] `_LOCAL_REF` / `local_refs` — 경로 해석이 단순해 거짓 실패가 난다.** `srcset="a.png 1x, b.png 2x"` 는 공백·쉼표가 든 문자열 하나로 잡혀 "없는 파일" 이 된다. `map.html?card=wide` 처럼 질의가 붙은 링크도 `?` 째 잡혀 없는 파일이 된다. 둘 다 짓기를 멈추는 쪽(fail-closed)이라 안전하지만, 랜딩에 반응형 그림이나 카드 링크를 넣는 순간 이유를 찾기 어렵다. 제안: `srcset` 은 쉼표로 나눠 첫 토큰만, 경로는 `urllib.parse.urlsplit(...).path` 로 자른다.

4. **[Low] `day_pages` / `build` — 페이로드 날짜를 경로·마크업에 검증 없이 쓴다.** `d/{day}/…` 파일 이름과 `<a href="{d}/">{d}</a>` 는 페이로드 `dates` 를 그대로 쓴다. `demo_problems` 는 날짜 꼴을 보지 않으므로, 손으로 만든 "데모" 폴더의 날짜에 `../` 가 들어 있으면 `(stage / name).parent.mkdir` 가 임시 폴더 밖에 파일을 쓸 수 있고, `<`·`"` 가 들어 있으면 마크업이 깨진다. 입력은 이 저장소가 지은 데모이고 Pages 는 데모를 새로 지으므로 실제 위험은 낮다(자기 손으로 만든 입력). 제안: `demo_problems` 에 날짜 꼴(`\d{4}-\d{2}-\d{2}`) 검사를 더한다.

5. **[Low] `demo_problems` — 종목 이름은 보지 않는다.** 관문은 섹터 이름만 `가상` 머리인지 본다. 페이로드의 `names`(종목 이름)나 다른 문자열이 실명이어도 표식과 `demo` 키만 있으면 통과한다. 지도에는 종목 이름이 쓰이지 않아 지금 공개 표면에는 영향이 없다. 다만 나중에 날짜 쪽이 종목을 싣게 되면 관문이 얇아진다. 제안: `names` 가 있으면 `가상` 머리·`Z` 코드까지 본다(`tests/test_demo.py` 의 `test_demo_has_no_real_name_or_code` 와 같은 규칙).

6. **[Info] `_caption` — `sys.path.insert` 를 부를 때마다 반복한다.** 모듈 머리에서 이미 `REPO/src` 를 넣었으므로 중복 삽입이다. 해는 없고 읽는 이를 헷갈리게 할 뿐이다.

7. **[Info] 글 초안의 낱말 검사** — `caption.caption` 이 `wording.map_hits` 에 걸리면 `CaptionError` 로 멈추므로, 날짜 쪽의 글은 지도 낱말 규칙을 지나야만 나간다. 랜딩 원문(`site/index.html`)의 낱말은 이 스크립트가 아니라 `tests/test_site.py` 가 본다(배포 전에 같은 워크플로가 돈다).

8. **[Info] 보안·공개 표면** — 데모를 Pages 워크플로 안에서 이 코드로 새로 짓고 `--demo` 를 쓰지 않으므로, 러너에 있는 다른 폴더를 실을 길이 없다. 메타 태그의 주소는 상수다. 스크립트·추적 코드는 넣지 않는다(`_page` 에 `<script>` 가 없다).

## 테스트 커버리지

- `tests/test_site.py` — 데모 폴더로 짓기와 파일 목록(`test_build_makes_the_site_from_a_demo_folder`), 세 가지 거절(`test_build_refuses_anything_but_a_demo` — 표식 없음·`demo` 아님·실 업종명, 종료 2 와 `out` 없음), 남의 폴더 보호(`test_build_will_not_wipe_a_folder_it_did_not_make`), 자기 폴더 교체(`test_build_replaces_its_own_previous_output`), 깨진 랜딩 링크(`test_build_fails_on_a_dead_landing_link`), `local_refs` 규칙(`test_local_refs_skip_external_and_in_page_links`), 링크 미리보기(`test_landing_link_preview_shows_the_map_picture`), 날짜 쪽 카드·글·지도·링크(`test_day_permalinks_carry_their_own_card_and_caption`). 랜딩 원문의 표지·낱말·스크립트 없음·고지도 같은 파일이 본다.
- `tests/test_public_surface.py` — Pages 워크플로에서 지은 `_site/` 를 본다(머리말 기준).
- 빈 곳: 입력 그림 누락·`CaptionError` 의 종료 꼴(심층 리뷰 1), 바꿔 끼우기 도중 실패(심층 리뷰 2), `srcset` 여러 후보·질의 문자열(심층 리뷰 3), 날짜 꼴 검증(심층 리뷰 4)은 검사가 없다.

## 개선 제안

1. 입력 누락·글 초안 실패를 `SystemExit` 로 정리한다(심층 리뷰 1).
2. 같은 파일 시스템의 rename 으로 바꿔 끼운다(심층 리뷰 2).
3. 링크 해석에 `srcset`·질의 문자열을 처리한다(심층 리뷰 3).
4. 데모 관문에 날짜 꼴·종목 이름 검사를 더하고, 같은 판정을 `scripts/day_cards.py` 와 공유한다(심층 리뷰 4·5).

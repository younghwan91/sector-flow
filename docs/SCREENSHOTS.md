# 스크린샷 원장

README 가 쓰는 `docs/images` 그림(`*.png`, 타임랩스 `map-demo.gif`)이 **어느 코드로 찍혔나**를 적는다 — 찍을 때 감시 경로의
git 객체 번호(내용의 해시, 스쿼시 머지 뒤에도 같다)다. `tests/test_screenshots_fresh.py` 가 이 표와 지금 HEAD 의 번호를 비교해, 화면 코드가 바뀌었는데 그림이 그대로면
`스크린샷 재촬영` 으로 실패한다. 날짜가 아니라 내용을 비교한다 — 화면과 무관한 커밋으로는 울지 않는다.

그림은 전부 **합성 데모**다(실종목·실숫자 없음, 제목 줄과 웹 맨 위에 `[합성 데모]`). 다시 찍는 법:

```
uv run --with playwright --with pillow --with imageio-ffmpeg python scripts/demo_shots.py
```

감시 경로를 커밋한 뒤 돌린다 — 도구가 그림 8장과 GIF 하나를 찍고 이 표를 HEAD 로 고친다. 터미널은 tmux 160×45
`capture-pane -e` → ANSI → HTML → Chromium(128색), 웹은 Chromium 1440·390(DPR 2, 64색)이고 그림당 약 150KB 안이다(폰 그림은 요약 문장과 시장 4주체까지라 길다).
GIF 는 `scripts/map_video.py`(가짜 시계로 타임랩스를 30fps 로 찍어 ffmpeg 로 960폭·15fps·128색)라 ffmpeg 가 있어야 하고(없으면 아무것도
찍기 전에 멈춘다), 기준일로 끝나는 마지막 11거래일 8초, 4MB 안이다(`tests/test_map_video.py`).

| 이미지 | 감시 경로 | git 객체 |
|---|---|---|
| docs/images/kqflow-today.png | src/sectorflow/tui/ | b1eff7cef1bc8d3cd9bdbaaf7f480172fc14e776 |
| docs/images/kqflow-today.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/kqflow-table.png | src/sectorflow/tui/ | b1eff7cef1bc8d3cd9bdbaaf7f480172fc14e776 |
| docs/images/kqflow-table.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/kqflow-names.png | src/sectorflow/tui/ | b1eff7cef1bc8d3cd9bdbaaf7f480172fc14e776 |
| docs/images/kqflow-names.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/kqflow-combined.png | src/sectorflow/tui/ | b1eff7cef1bc8d3cd9bdbaaf7f480172fc14e776 |
| docs/images/kqflow-combined.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/kqledger-table.png | src/sectorflow/tui/ | b1eff7cef1bc8d3cd9bdbaaf7f480172fc14e776 |
| docs/images/kqledger-table.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/web-today.png | scripts/templates/ | 6804e30e1638c30fe34966cd42af16eb0d881874 |
| docs/images/web-today.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/web-today-mobile.png | scripts/templates/ | 6804e30e1638c30fe34966cd42af16eb0d881874 |
| docs/images/web-today-mobile.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/map-demo.png | scripts/templates/ | 6804e30e1638c30fe34966cd42af16eb0d881874 |
| docs/images/map-demo.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/map-demo.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/map-demo.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/map-demo.gif | scripts/templates/ | 6804e30e1638c30fe34966cd42af16eb0d881874 |
| docs/images/map-demo.gif | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/map-demo.gif | scripts/map_video.py | a857186246676776c821a7a6233a101cc9b83faa |
| docs/images/map-demo.gif | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/map-demo.gif | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |

## 날짜 카드

공개 랜딩의 날짜 영구 링크(`d/<날짜>/`)가 링크 미리보기(`og:image`)로 쓰는 카드 `docs/images/days/<날짜>.png`(1200×675)다.
합성 데모의 마지막 5거래일마다 그날까지 자른 지도를 배치 카드와 같은 길(`scripts/map_card.py`, `?card=wide`)로 찍는다(128색).
`demo_shots.py` 는 이 표를 건드리지 않는다. 감시 경로를 커밋한 뒤:

```
uv run --with 'playwright==1.48.0' --with pillow python scripts/day_cards.py
```

<!-- day-cards -->
| 이미지 | 감시 경로 | git 객체 |
|---|---|---|
| docs/images/days/2026-10-26.png | scripts/day_cards.py | d69b757529ff38ff02bd5d0dec7ce702c562bfde |
| docs/images/days/2026-10-26.png | scripts/map_card.py | 6f04f0ee1e0e5876d092d604413f7669af9e5bdc |
| docs/images/days/2026-10-26.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/images/days/2026-10-26.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/days/2026-10-26.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/days/2026-10-26.png | src/sectorflow/caption.py | f8ecef03deba72d02954489d7ce2d13cc77f6a94 |
| docs/images/days/2026-10-26.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/days/2026-10-27.png | scripts/day_cards.py | d69b757529ff38ff02bd5d0dec7ce702c562bfde |
| docs/images/days/2026-10-27.png | scripts/map_card.py | 6f04f0ee1e0e5876d092d604413f7669af9e5bdc |
| docs/images/days/2026-10-27.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/images/days/2026-10-27.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/days/2026-10-27.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/days/2026-10-27.png | src/sectorflow/caption.py | f8ecef03deba72d02954489d7ce2d13cc77f6a94 |
| docs/images/days/2026-10-27.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/days/2026-10-28.png | scripts/day_cards.py | d69b757529ff38ff02bd5d0dec7ce702c562bfde |
| docs/images/days/2026-10-28.png | scripts/map_card.py | 6f04f0ee1e0e5876d092d604413f7669af9e5bdc |
| docs/images/days/2026-10-28.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/images/days/2026-10-28.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/days/2026-10-28.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/days/2026-10-28.png | src/sectorflow/caption.py | f8ecef03deba72d02954489d7ce2d13cc77f6a94 |
| docs/images/days/2026-10-28.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/days/2026-10-29.png | scripts/day_cards.py | d69b757529ff38ff02bd5d0dec7ce702c562bfde |
| docs/images/days/2026-10-29.png | scripts/map_card.py | 6f04f0ee1e0e5876d092d604413f7669af9e5bdc |
| docs/images/days/2026-10-29.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/images/days/2026-10-29.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/days/2026-10-29.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/days/2026-10-29.png | src/sectorflow/caption.py | f8ecef03deba72d02954489d7ce2d13cc77f6a94 |
| docs/images/days/2026-10-29.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/images/days/2026-10-30.png | scripts/day_cards.py | d69b757529ff38ff02bd5d0dec7ce702c562bfde |
| docs/images/days/2026-10-30.png | scripts/map_card.py | 6f04f0ee1e0e5876d092d604413f7669af9e5bdc |
| docs/images/days/2026-10-30.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/images/days/2026-10-30.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/images/days/2026-10-30.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/images/days/2026-10-30.png | src/sectorflow/caption.py | f8ecef03deba72d02954489d7ce2d13cc77f6a94 |
| docs/images/days/2026-10-30.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |

## 소셜 미리보기

`docs/brand/social-preview.png`(1280×640, GitHub 레포 링크 카드)는 따로 찍는다 — 지도 페이지·데모·워드마크·브랜드 가이드(한 줄 소개)가
바뀌면 위 표처럼 `스크린샷 재촬영` 으로 실패한다. 합성 데모 지도의 그림 칸(Chromium 900폭, DPR 2)을 워드마크·한 줄 소개 옆에 놓고
색을 줄이지 않는다(1MB 안, `tests/test_social_preview.py`). 레포 설정에 올리는 것은 소유자가 웹에서 한다(Settings → Social preview).

```
uv run --with playwright --with pillow python scripts/social_preview.py
```

| 이미지 | 감시 경로 | git 객체 |
|---|---|---|
| docs/brand/social-preview.png | scripts/social_preview.py | 941721450f11dd6eaf5fc369bd47b338a14ce2aa |
| docs/brand/social-preview.png | scripts/templates/sector_map.html | bd95121322f98688f0d83ec628e9ca93273ae80d |
| docs/brand/social-preview.png | scripts/sector_map.py | b4a34ae616e0d3dda17a51a3733e5c75606caafd |
| docs/brand/social-preview.png | src/sectorflow/flowmap.py | 230770169ac3fd0319919523709a577da1df3cb1 |
| docs/brand/social-preview.png | src/sectorflow/demo.py | db49ad2deb8d138195d9996e1158c93898e47ca6 |
| docs/brand/social-preview.png | docs/brand/wordmark-dark.svg | ec5e8319b926c4a25610b01e25218c384f9eafd8 |
| docs/brand/social-preview.png | docs/brand/README.md | 03f76c7e19546ae663616bd1a6b4846506e9d979 |

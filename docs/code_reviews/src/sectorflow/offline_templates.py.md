# src/sectorflow/offline_templates.py

설치본(wheel)에 싣는 웹 템플릿이 열릴 때 밖으로 나가는 요청을 하지 않게 하는 규칙 모음이다(BYO 설계 §4.2 "텔레메트리·제3자 네트워크 금지"). 저장소의 `scripts/templates/*.html` 은 서버에서 보는 페이지라 원격 글꼴(`<link>`)을 그대로 두고, wheel 빌드 훅(저장소 루트 `hatch_build.py` 의 `OfflineTemplates`)이 이 모듈의 `strip_remote` 로 그 `<link>`·CSS `@import url(http…)` 를 뗀 사본을 만들어 싣는다. 떼고 난 뒤 `remote_urls` 가 남은 원격 주소를 찾으면 빌드를 실패시킨다(#130 전에는 꼴을 나열한 `AUTO_FETCH` 정규식이었다 — 아래 리뷰는 그때 기준이다). 어느 템플릿을 싣고(`TEMPLATES`) 어느 것을 싣지 않는지(`WEB_ONLY_TEMPLATES`)도 여기서 정한다. 표준 라이브러리(`re`)만 쓴다.

## 공개 인터페이스

| 이름 | 뜻 |
|---|---|
| `TEMPLATES` | wheel 에 싣는 템플릿 파일 이름 — `sector_flow.html`, `sector_numbers.html`, `sector_map.html`. |
| `WEB_ONLY_TEMPLATES` | wheel 에 싣지 않는 운영 서버 웹 전용 템플릿 — `digest_card.html`, `trust.html`(그리는 `scripts/digest.py`·`scripts/trust_page.py` 가 설치본에 없다). |
| `remote_urls(html: str) -> list[str]` | 원격 주소(스킴 붙은 주소 전부, 점 든 호스트의 `//host`)를 모두 찾고 `<a>` 태그의 `href` 값과 W3C 네임스페이스 이름만 뺀 목록. 비었으면 오프라인이다(#130 에서 `AUTO_FETCH` 를 대신했다). |
| `strip_remote(html: str) -> str` | 원격 `<link …href="http(s)://…">`(뒤 공백·줄바꿈 하나 포함)와 CSS `@import url(http(s)://…);` 를 지운 문자열. |

내부: `_REMOTE_LINK`, `_CSS_IMPORT`, `_REMOTE_URL`, `_ANCHOR_TAG`·`_ANCHOR_HREF`, `_NAMESPACE`(정규식). CLI 는 없다.

## 데이터 흐름

```
(빌드 때) hatch_build.OfflineTemplates.initialize(version, build_data)
  wheel 이 아니거나 editable 이면 아무것도 안 함
  for name in TEMPLATES:
      src = scripts/templates/<name> 읽기(UTF-8)
      out = strip_remote(src)
            1) _REMOTE_LINK: <link ... href="http(s)://..."> 삭제
            2) _CSS_IMPORT : @import url("http(s)://...") ; 삭제
      AUTO_FETCH.search(out) 가 있으면 RuntimeError (빌드 실패)
      임시 폴더 sf-templates-*/<name> 에 쓰기
      force_include[임시경로] = sectorflow/_scripts/templates/<name>
  finalize: 임시 폴더 삭제
```

- 읽는 것: `scripts/templates/` 의 HTML(빌드 훅이 읽는다). 이 모듈 자체는 문자열만 받는다.
- 쓰는 것: 없음(훅이 임시 파일을 쓴다).
- 남겨 두는 것: 사용자가 눌러야 열리는 `<a href>` 와 SVG 네임스페이스(`xmlns`) — 자동 요청이 아니다.

## 호출 관계

부르는 쪽(직접 연 파일로 확인)

- `hatch_build.py` — `_offline_module` 이 이 파일을 경로로 직접 읽어(`importlib.util.spec_from_file_location`) `TEMPLATES`·`strip_remote`·`AUTO_FETCH` 를 쓴다. 빌드 환경에서 패키지가 아직 설치되지 않았기 때문이다.
- `tests/test_packaging.py` — `TEMPLATES`·`WEB_ONLY_TEMPLATES` 가 서로소이고 합쳐서 `scripts/templates/*.html` 전부와 같은지, 훅이 만든 사본에 `AUTO_FETCH` 가 없고 글꼴 호스트가 없는지, `strip_remote` 가 클릭 링크·`xmlns` 를 남기는지, 진짜 wheel 로 지은 `numbers.html`·`viewer.html`·`map.html` 에 `AUTO_FETCH` 가 없는지 본다.
- `pyproject.toml` 의 주석이 이 모듈을 가리킨다(템플릿은 force-include 가 아니라 훅이 싣는다).

부르는 것: 표준 라이브러리 `re`.

## 불변식·단위·경계

- 저장소 템플릿은 하나도 빠짐없이 `TEMPLATES` 또는 `WEB_ONLY_TEMPLATES` 중 정확히 한쪽에 있어야 한다(테스트가 강제). 새 템플릿을 넣으면 어느 쪽인지 정해야 한다.
- 실린 사본에는 `AUTO_FETCH` 에 걸리는 것이 없어야 한다(훅이 빌드를 막는다).
- 저장소 파일은 바꾸지 않는다. 편집 설치(editable)에서는 훅이 아무것도 하지 않고, 그때는 `report_cli` 가 저장소 `scripts/` 를 돌린다 — 그 경우 원격 글꼴이 그대로 남는다(편집 설치는 개발자 용도라는 전제).
- 글꼴은 CSS 의 다음 후보(시스템 글꼴)로 떨어진다.

## 오류 처리와 종료 코드

- 이 모듈은 예외를 던지지 않는다. 빌드 실패(`RuntimeError`)는 훅이 낸다.
- 종료 코드 없음.

## 심층 리뷰

1. [Medium] `AUTO_FETCH`·`_CSS_IMPORT` — 탐지에 사각이 있어 '빌드가 막아 준다' 는 안전망이 일부 경로를 놓친다. 정규식을 읽어 확인한 것들이다.
   - CSS `@import "https://…";`(문자열 꼴, `url(` 없음) — `_CSS_IMPORT` 도 `AUTO_FETCH` 도 `url\(` 를 요구하므로 떼지도 잡지도 못한다.
   - 프로토콜 상대 주소 `//host/…`(`<script src="//…">`, `url(//…)`) — 모든 패턴이 `https?://` 를 요구한다. `file://` 로 연 페이지에서는 실패하지만 로컬 웹 서버로 띄우면 http 로 나간다.
   - 따옴표 없는 속성(`<script src=https://…>`) — `AUTO_FETCH` 의 태그 패턴은 `["']` 를 요구한다.
   - 목록 밖 태그·속성 — `<object data=…>`, SVG `<image href=…>`·`<use href=…>`, `srcset`, `<meta http-equiv="refresh" content="…url=…">`, 그리고 JS 의 `fetch("https://…")`·`new Image().src = "https://…"`·`import("https://…")`.
   실패 장면: 템플릿 작성자가 글꼴을 `@import "https://…"` 꼴로 바꾸거나 CDN 스크립트를 `//cdn…` 으로 넣으면 빌드가 초록으로 지나가고, 설치본 사용자가 리포트를 열 때마다 제3자 호스트로 요청이 나간다 — 설계 §4.2 위반이 조용히 출시된다. `tests/test_packaging.py` 의 호스트 허용 목록 검사는 `.py` 파일만 보므로 템플릿의 JS 문자열 주소는 잡지 않는다. 제안: 탐지를 '자동 요청 꼴 나열' 대신 '절대·프로토콜 상대 주소가 있으면 무조건 실패, 허용 목록(`<a href>`·`xmlns`·문서 안내 링크)만 예외' 로 뒤집는다. 예: `(?:https?:)?//[A-Za-z0-9.-]+` 를 모두 찾은 뒤 `<a\s[^>]*href=` 안과 `xmlns=` 값만 빼고 하나라도 남으면 실패. 사각 하나마다 `tests/mutations.toml` 변이(템플릿에 해당 꼴 주입)를 단다.

2. [Low] `_REMOTE_LINK` — `<link` 태그 안의 `href` 가 원격이면 `rel` 과 무관하게 지운다. 글꼴·preconnect 외에 원격 아이콘·manifest 링크도 사라지는데, 오프라인 목적에는 맞는 동작이다. 다만 `[^>]*` 가 속성 값 안의 `>` 를 만나면 태그 중간에서 끊겨 일부 조각이 남을 수 있다(속성 값에 `>` 가 드문 만큼 실제 위험은 낮다). 남은 조각이 원격 주소를 담으면 1번 탐지가 잡아 빌드를 막으므로 닫힌 쪽 실패다.

3. [Low] `strip_remote` — CSS 안의 `url(https://…)`(예: `@font-face { src: url(https://…) }`)는 떼지 않고 `AUTO_FETCH` 로 탐지만 한다. 그런 템플릿이 생기면 빌드가 실패하고 작성자는 `strip_remote` 를 고치라는 메시지를 받는다(훅의 메시지). 의도된 '닫힌 쪽' 설계이며, 1번이 고쳐지면 같은 틀 안에서 다뤄진다.

4. [Info] 범위 — 이 검사는 wheel 에 싣는 템플릿만 본다. 실린 파이썬 코드(`scripts/sector_flow.py` 등)가 HTML 에 끼워 넣는 문자열(예: 자리표시 치환 결과)에 원격 주소가 있으면 빌드 시점에는 보이지 않는다. `tests/test_packaging.py::test_built_wheel_makes_a_report_from_its_own_copy` 가 진짜 wheel 로 지은 페이지를 `AUTO_FETCH` 로 다시 보므로 일부는 닫혀 있다 — 다만 1번의 사각은 거기서도 그대로다.

5. [Info] 구조 — 싣는 목록과 웹 전용 목록을 명시적으로 나누고 테스트로 전수를 강제한 것은 좋은 설계다. 새 템플릿이 '정하지 않은 채' 들어올 수 없다.

보안 측면의 주된 관심사는 1번(프라이버시·제3자 요청)이다. 성능·동시성: 해당 없음.

## 테스트 커버리지

- `tests/test_packaging.py` — `test_report_entry_points_ship_their_script_and_templates`(목록 전수·서로소), `test_hook_ships_offline_templates`(훅 흉내로 만든 사본에 `AUTO_FETCH`·글꼴 호스트 없음, 임시 폴더 정리), `test_strip_remote_keeps_clickable_links`(`<link>` preconnect·`@import url` 제거, `<a href>`·`xmlns` 유지), `test_built_wheel_makes_a_report_from_its_own_copy`·`test_built_wheel_draws_a_byo_map_from_its_own_copy`(진짜 wheel 산출 페이지의 `AUTO_FETCH` 부재).

빈틈

- 리뷰 1의 사각 꼴(`@import "…"`, `//host`, 따옴표 없는 속성, `srcset`·`object`·SVG `image`·JS `fetch`)을 넣었을 때 탐지가 실패하는지 보는 테스트가 없다. 지금 테스트는 '현재 템플릿이 깨끗하다' 만 보장하고 '탐지기가 충분하다' 는 보장하지 않는다.

## 개선 제안

1. 탐지를 허용 목록 방식으로 뒤집고 사각 꼴마다 음성 테스트와 변이를 단다(리뷰 1).
2. `_CSS_IMPORT` 가 문자열 꼴 `@import "…"` 도 떼게 넓힌다(리뷰 1의 첫 항목).
3. `strip_remote` 결과에 대한 최종 판정은 훅만 하지 말고 이 모듈에 `assert_offline(html)` 같은 함수로 두어 생성기(설치본에서 페이지를 짓는 코드)도 같은 검사를 거치게 한다(리뷰 4).

"""설치본(wheel) 템플릿은 밖으로 나가는 요청을 하지 않는다 — BYO 설계 §4.2 "텔레메트리·제3자 네트워크 금지".

레포의 ``scripts/templates/*.html`` 은 Google Fonts 를 불러온다(서버에서 보는 웹 페이지라 그대로 둔다). wheel 빌드
때(``hatch_build.py``) 그 ``<link>`` 만 떼어 낸 사본을 싣는다. 글꼴은 CSS 의 다음 후보(시스템 글꼴)로 떨어진다.

남겨 두는 것: 사용자가 눌러야 열리는 ``<a href>`` 링크(문서 안내)와 SVG·XML 네임스페이스 이름(``xmlns`` 값,
``createElementNS`` 의 첫 인자) — 둘 다 자동 요청이 아니다.

탐지(:func:`remote_urls`)는 "자동 요청의 꼴" 을 나열하지 않고 거꾸로 간다 — 원격 주소를 **모두** 찾은 뒤 위 둘만
빼고, 하나라도 남으면 위반이다. 꼴을 나열하던 옛 정규식은 ``@import "https://…"``·``//host``·따옴표 없는 속성·
``srcset``·``<object>``·SVG ``<image>``·JS ``fetch(`` 를 놓쳤다(#130).
"""

from __future__ import annotations

import re

#: wheel 에 싣는 템플릿 — 파일 하나씩 적는다(새 템플릿은 여기와 ``tests/test_packaging.py`` 에서 판단을 받는다).
TEMPLATES = ("sector_flow.html", "sector_numbers.html", "sector_map.html")
#: wheel 에 **안** 싣는 템플릿 — 운영 서버의 웹 전용 페이지다. 그걸 그리는 ``digest.py``·``trust_page.py`` 는 설치본에 없다.
WEB_ONLY_TEMPLATES = ("digest_card.html", "trust.html")

_REMOTE_LINK = re.compile(r"<link\b[^>]*\bhref=[\"']https?://[^>]*>\s*\n?", re.I)
_CSS_IMPORT = re.compile(r"@import\s+url\(\s*[\"']?https?://[^)]*\)\s*;?", re.I)

#: 원격 주소 — 스킴이 붙은 주소 전부, 또는 점이 든 호스트를 가진 프로토콜 상대 주소(``//cdn.example``, 로컬 웹
#: 서버로 열면 http 로 나간다). 프로토콜 상대 갈래가 점 든 호스트를 요구하는 것은 JS 주석(``//설명``)과 가르려고다.
_REMOTE_URL = re.compile(
    r"(?:https?|wss?)://[^\s\"'<>()`]*"
    r"|//[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", re.I)
#: 허용 1 — ``<a …>`` 태그의 ``href`` 값(눌러야 열린다). 같은 태그의 다른 속성(``style`` 의 ``url(…)`` 등)은 그대로 본다.
_ANCHOR_TAG = re.compile(r"<a\b[^>]*>", re.I)
_ANCHOR_HREF = re.compile(r"(\shref\s*=\s*)(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
#: 허용 2 — 네임스페이스 이름. 따옴표로 닫힌 정확한 값만 뺀다(그 뒤에 경로가 붙으면 주소로 본다).
#: ``/{2}`` 로 적는 것은 설치본 코드의 목적지 호스트를 긁는 검사(``tests/test_packaging.py``)가 이름을 목적지로 읽지 않게다.
_NAMESPACE = re.compile(r"http:/{2}www\.w3\.org/(?:2000/svg|1999/xlink|1999/xhtml)(?=[\"'])")


def strip_remote(html: str) -> str:
    """원격 ``<link>``(글꼴·preconnect)와 CSS ``@import url(http…)`` 를 뗀다.

    Args:
        html: 템플릿 HTML 전문.

    Returns:
        원격 ``<link>`` 와 ``@import`` 를 뗀 HTML.
    """
    return _CSS_IMPORT.sub("", _REMOTE_LINK.sub("", html))


def remote_urls(html: str) -> list[str]:
    """열 때 밖으로 나갈 수 있는 원격 주소를 모두 찾는다. ``<a href>`` 값과 네임스페이스 이름은 뺀다.

    Args:
        html: 검사할 HTML 전문(보통 :func:`strip_remote` 를 거친 사본이나 그 사본으로 지은 페이지).

    Returns:
        찾은 주소 문자열 목록(나온 순서). 비었으면 오프라인이다.
    """
    masked = _ANCHOR_TAG.sub(lambda m: _ANCHOR_HREF.sub(r'\1""', m.group(0)), html)
    masked = _NAMESPACE.sub("", masked)
    return [m.group(0) for m in _REMOTE_URL.finditer(masked)]

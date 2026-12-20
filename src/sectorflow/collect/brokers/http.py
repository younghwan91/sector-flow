"""키움 밖 어댑터의 공통 HTTP 세션 — 표준 라이브러리만(``urllib``). 허용 경로·속도·호출 상한·운영 창·재시도.

키움 클라이언트(:mod:`..kiwoom`)와 같은 원칙을 증권사마다 다시 쓰지 않으려고 한 곳에 둔다:

- **허용 경로**(``allowed``, 경로에 ``{symbol}`` 자리가 있으면 영숫자 사이에만 ``.``·``-`` 가 오는 한 마디 — ``..``·``.`` 은 아니다) 밖의 (메서드, 경로)는 요청 전에 :class:`ForbiddenPath` — 주문·계좌 경로는 어느 어댑터 목록에도 없다
  (``tests/test_collect_broker_http.py`` 가 정적으로도 본다).
- **속도**: 요청 사이 최소 간격(``rate`` req/s)과 모든 요청 합의 (횟수, 창[초]) 상한(``limits``). 창이 차면 가장 오래된
  전송이 창을 벗어날 때까지 기다린다.
- **호출 상한**(``max_calls``) — 넘으면 :class:`..kiwoom.CallBudgetExceeded`. 토큰 발급도 센다.
- **운영 창**(``guard``) — 요청 직전마다 부른다(:mod:`..busy`).
- **재시도**: 어댑터가 준 ``rate_limited(status, body)`` 가 참이거나, 통신 오류·502·503·504 면 선형 백오프로 합쳐서 ``max_retries`` 번
  (키움 클라이언트와 같은 규칙 — :data:`..kiwoom.NET_ERRORS`). 토큰 발급(``idempotent=False``)은 서버에 닿지 않은 실패만 다시 보낸다.

토큰 발급·갱신과 응답 해석은 증권사마다 달라 어댑터가 한다. 키·토큰은 :func:`..auth.mask` 로 가린 뒤에만 메시지에 싣는다.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, deque
from typing import Any, Callable

from ..auth import mask
from ..kiwoom import GATEWAY_STATUSES, NET_ERRORS, CallBudgetExceeded, sent_nothing

#: ``transport(method, url, headers, body, timeout) -> (status, response_headers, json_body)``.
#: GET 이면 ``body`` 를 쿼리 문자열로, POST 면 JSON 본문(폼 머리면 폼)으로 보낸다.
HttpTransport = Callable[[str, str, dict, dict, float], "tuple[int, dict[str, str], dict]"]


class BrokerError(RuntimeError):
    """증권사 응답 오류 — 메시지는 ``"<증권사> <요청 칸> <코드>: <설명>"``.

    Attributes:
        broker: 어댑터 이름.
        what: 원장의 요청 칸 이름.
        code: 증권사 오류 코드 또는 HTTP 상태.
    """

    def __init__(self, broker: str, what: str, code: object, message: str) -> None:
        """오류를 만든다.

        Args:
            broker: 어댑터 이름.
            what: 원장의 요청 칸 이름.
            code: 증권사 오류 코드 또는 HTTP 상태.
            message: 설명(키·토큰은 가린 뒤).
        """
        self.broker, self.what, self.code = broker, what, code
        super().__init__(f"{broker} {what} {code}: {message}")


class ForbiddenPath(BrokerError):
    """허용 목록 밖의 경로 — 요청을 보내지 않았다."""


class BrokerAuthError(BrokerError):
    """토큰을 받지 못했거나, 다시 받은 토큰도 거절됐다 — 키·권한 문제라 다음 종목에서도 같다.

    종목 하나의 실패가 아니다. 수집 고리(``run.py``)는 이것을 종목 실패로 적고 넘어가지 않고 실행을 멈춘다 — 넘어가면
    종목마다 토큰 발급을 다시 요청한다(한국투자는 분당 1회 제한, NH 는 발급마다 보안 알림).
    """


def is_form(headers: dict[str, str]) -> bool:
    """본문을 폼(``application/x-www-form-urlencoded``)으로 보내나 — LS 토큰 발급이 그렇다.

    Args:
        headers: 요청 머리.

    Returns:
        ``content-type`` 이 폼이면 True.
    """
    return any(k.lower() == "content-type" and str(v).startswith("application/x-www-form-urlencoded")
               for k, v in headers.items())


def urllib_transport(method: str, url: str, headers: dict[str, str], body: dict[str, Any],
                     timeout: float) -> tuple[int, dict[str, str], dict[str, Any]]:
    """기본 전송. 4xx/5xx 도 예외 대신 ``(status, headers, body)`` 로 돌려준다.

    Args:
        method: HTTP 메서드(``"GET"``·``"POST"``).
        url: 전체 주소.
        headers: 요청 머리.
        body: GET 이면 쿼리, 아니면 JSON(폼 머리면 폼) 본문.
        timeout: 제한 시간(초).

    Returns:
        (HTTP 상태, 소문자 키의 응답 머리, JSON 본문). 본문이 JSON 이 아니면 ``{"_raw": 앞 200자}``,
        목록이면 ``{"_list": 목록}``.
    """
    data = None
    if method == "GET":
        if body:
            url = url + "?" + urllib.parse.urlencode(body)
    elif is_form(headers):
        data = urllib.parse.urlencode(body).encode("utf-8")
    else:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — 어댑터의 고정 https 호스트
            raw, status, hdrs = resp.read(), resp.status, dict(resp.headers.items())
    except urllib.error.HTTPError as e:
        raw, status, hdrs = e.read() or b"", e.code, dict(e.headers.items()) if e.headers else {}
    try:
        parsed = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        parsed = {"_raw": raw[:200].decode("utf-8", "replace")}
    return status, {k.lower(): v for k, v in hdrs.items()}, parsed if isinstance(parsed, dict) else {"_list": parsed}


#: 허용 경로의 자리표시 한 마디 — 종목 심볼(``005930``·``0101N0``).
_SLOT = re.compile(r"\{[a-z_]+\}")


def path_allowed(allowed: "frozenset[tuple[str, str]]", method: str, path: str) -> bool:
    """``(method, path)`` 가 허용 목록에 있나 — 정확히 같거나, 자리표시(``{symbol}``)를 한 마디로 채운 꼴.

    Args:
        allowed: 허용 ``(메서드, 경로)`` 목록.
        method: 요청 메서드.
        path: 요청 경로.

    Returns:
        허용이면 True.
    """
    if (method, path) in allowed:
        return True
    for m, tpl in allowed:
        if m != method or "{" not in tpl:
            continue
        parts = _SLOT.split(tpl)
        # 점·하이픈은 영숫자 사이에만 — ``..``·``.`` 은 경로를 거슬러 올라가는 마디라 한 마디가 아니다(AUDIT L-11).
        rx = "^" + "[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*".join(re.escape(p) for p in parts) + "$"
        if re.fullmatch(rx, path):
            return True
    return False


class HttpSession:
    """증권사 REST 세션 하나의 전송 회계.

    Args:
        broker: 어댑터 이름(메시지용).
        base_url: ``https://…`` 호스트.
        allowed: 부를 수 있는 ``(메서드, 경로)`` 전부.
        rate: 요청 사이 최소 간격의 역수[req/s] — 어댑터의 보수적 기본값. ``None`` 이면 간격 없이 ``limits`` 만.
        limits: 모든 요청 합의 (횟수, 창[초]) 상한 — 증권사가 공지한 값.
        max_calls: 이 세션의 총 호출 상한(토큰 발급 포함). ``None`` 이면 무제한.
        secrets: 메시지에서 가릴 값(앱키·시크릿) — 토큰은 :meth:`hide` 로 더한다.
        guard: 요청 직전마다 부르는 운영 창 검사.
        notice: 30초 이상 기다릴 때 알릴 한 줄을 받는 함수.
        transport: 전송 함수. None 이면 :func:`urllib_transport`.
        max_retries: 속도 제한·통신 오류·502·503·504 재시도 횟수(합쳐서).
        backoff: 선형 백오프 단위(초) — n 번째 재시도 전에 ``backoff × n`` 초 쉰다.
        timeout: 요청 하나의 제한 시간(초).
        clock: 단조 시계(테스트가 바꿔 끼운다).
        sleep: 기다리는 함수(테스트가 바꿔 끼운다).

    Attributes:
        calls: 요청 칸 이름별 요청 수(토큰 발급 포함).
        retries: 요청 칸 이름별 재시도 수.
        reissues: 토큰을 다시 받은 횟수(어댑터가 센다).
    """

    def __init__(self, broker: str, base_url: str, *, allowed: "frozenset[tuple[str, str]]",
                 limits: "tuple[tuple[int, float], ...]", rate: "float | None" = None, max_calls: "int | None" = None,
                 guard: "Callable[[], None] | None" = None, notice: "Callable[[str], None] | None" = None,
                 transport: "HttpTransport | None" = None, max_retries: int = 5, backoff: float = 1.1,
                 timeout: float = 30.0, secrets: tuple[str, ...] = (),
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        """세션을 만든다. 인자는 클래스 설명을 본다."""
        self.broker, self.base_url = broker, base_url.rstrip("/")
        self.allowed, self.limits = frozenset(allowed), tuple(limits)
        self.min_interval = 1.0 / rate if rate else 0.0
        self.max_calls, self.max_retries, self.backoff, self.timeout = max_calls, max_retries, backoff, timeout
        self._guard, self._notice = guard, notice
        self._transport = transport or urllib_transport
        self._clock, self._sleep = clock, sleep
        self._secrets = [s for s in secrets if s]
        self._sent: deque[float] = deque(maxlen=max((n for n, _ in self.limits), default=1))
        self.calls: Counter[str] = Counter()
        self.retries: Counter[str] = Counter()
        self.reissues = 0

    def __repr__(self) -> str:  # 키·토큰을 싣지 않는다
        """키·토큰 없이 어댑터 이름과 요청 수만 적는다.

        Returns:
            ``HttpSession(<증권사>, calls=<수>)``.
        """
        return f"HttpSession({self.broker}, calls={self.total_calls})"

    @property
    def total_calls(self) -> int:
        """이 세션의 요청 수 합(토큰 발급 포함).

        Returns:
            :attr:`calls` 의 합.
        """
        return sum(self.calls.values())

    def hide(self, secret: str) -> None:
        """메시지에서 가릴 값을 더한다(새 토큰).

        Args:
            secret: 가릴 값. 비면 무시한다.
        """
        if secret:
            self._secrets.append(secret)

    def masked(self, text: object) -> str:
        """메시지용 글 — 키·토큰을 가리고 300자로 자른다.

        Args:
            text: 가릴 글(응답 본문 등).

        Returns:
            가리고 자른 글.
        """
        return mask(text, *self._secrets)[:300]

    def _throttle(self) -> None:
        """최소 간격과 (횟수, 창) 상한을 지키도록 필요한 만큼 기다린다. 30초 이상이면 먼저 알린다."""
        now = self._clock()
        wait = self.min_interval - (now - self._sent[-1]) if self._sent and self.min_interval else 0.0
        for n, span in self.limits:
            if len(self._sent) >= n:
                wait = max(wait, self._sent[-n] + span - now)
        if wait > 0:
            if self._notice is not None and wait >= 30.0:
                self._notice(f"⏳ {self.broker} 호출 상한 — {wait:.0f}초 기다린다")
            self._sleep(wait)

    def _spend(self, what: str) -> None:
        """요청 하나를 센다 — 운영 창 검사, 호출 상한 확인 뒤 ``calls`` 와 전송 시각을 적는다.

        Args:
            what: 원장의 요청 칸 이름.

        Raises:
            CallBudgetExceeded: 호출 상한에 닿았을 때.
        """
        if self._guard is not None:
            self._guard()
        if self.max_calls is not None and self.total_calls >= self.max_calls:
            raise CallBudgetExceeded(f"호출 상한 {self.max_calls} 에 닿았다({dict(self.calls)})")
        self.calls[what] += 1
        self._sent.append(self._clock())

    def _wait_to_retry(self, what: str, attempt: int) -> None:
        """재시도 하나 — ``retries`` 에 적고 선형 백오프로 쉰다. 다시 보낼 때도 간격·창·호출 상한·운영 창을 지난다.

        Args:
            what: 원장의 요청 칸 이름.
            attempt: 몇 번째 재시도인가(1부터).
        """
        self.retries[what] += 1
        self._sleep(self.backoff * attempt)

    def send(self, method: str, path: str, headers: dict[str, str], body: dict[str, Any], *, what: str,
             rate_limited: "Callable[[int, dict[str, Any]], bool] | None" = None, idempotent: bool = True
             ) -> "tuple[int, dict[str, str], dict[str, Any]]":
        """요청 하나 — 허용 경로 확인 → (속도 제한·통신 오류·게이트웨이 오류면 재시도하며) 보낸다. ``what`` 은 원장의 호출 칸 이름.

        재시도는 합쳐서 ``max_retries`` 번이고, 한 번 한 번이 호출 상한에 센다. 통신 오류(:data:`..kiwoom.NET_ERRORS`)와
        502·503·504(:data:`..kiwoom.GATEWAY_STATUSES`)는 ``idempotent`` 요청만 다시 보낸다. 토큰 발급(``idempotent=False``)은
        서버에 닿지 않은 실패(:func:`..kiwoom.sent_nothing`)만 다시 보낸다 — 닿았을 수 있는 발급을 되풀이하면 토큰 요청이 는다.

        Args:
            method: HTTP 메서드.
            path: ``base_url`` 뒤의 경로.
            headers: 요청 머리.
            body: GET 이면 쿼리, 아니면 본문.
            what: 원장의 호출 칸 이름.
            rate_limited: ``(status, body)`` 가 속도 제한 응답인지 가르는 함수. None 이면 속도 제한으로는 재시도하지 않는다.
            idempotent: 같은 요청을 다시 보내도 되나 — 조회는 참, 토큰 발급은 거짓.

        Returns:
            (HTTP 상태, 응답 머리, JSON 본문).

        Raises:
            ForbiddenPath: 허용 목록 밖의 경로일 때(요청을 보내지 않는다).
            CallBudgetExceeded: 호출 상한에 닿았을 때.
            BrokerError: 재시도를 다 써도 통신 오류일 때 — 코드 ``net``, 메시지는 예외 이름뿐(주소·키를 싣지 않는다).
        """
        if not path_allowed(self.allowed, method, path):
            raise ForbiddenPath(self.broker, what, "-", f"허용 목록 밖의 경로 {method} {path} — 시세·수급 조회만 부른다")
        attempt = 0
        while True:
            self._throttle()
            self._spend(what)
            try:
                status, rh, data = self._transport(method, self.base_url + path, headers, body, self.timeout)
            except NET_ERRORS as e:
                if (idempotent or sent_nothing(e)) and attempt < self.max_retries:
                    attempt += 1
                    self._wait_to_retry(what, attempt)
                    continue
                raise BrokerError(self.broker, what, "net", type(e).__name__) from None
            if idempotent and status in GATEWAY_STATUSES and attempt < self.max_retries:
                attempt += 1
                self._wait_to_retry(what, attempt)
                continue
            if rate_limited is not None and rate_limited(status, data) and attempt < self.max_retries:
                attempt += 1
                self._wait_to_retry(what, attempt)
                continue
            return status, rh, data


class SessionAccounting:
    """어댑터의 호출 회계를 그 :class:`HttpSession`(``self.http``)에 맡긴다 — 원장(``collect_runs``)이 읽는 네 값과 ``repr``.

    Attributes:
        http: 전송 회계를 맡은 HTTP 세션.
    """

    http: HttpSession

    def __repr__(self) -> str:
        """키·토큰 없이 요청 수만 적는다.

        Returns:
            ``<클래스 이름>(calls=<수>)``.
        """
        return f"{type(self).__name__}(calls={self.total_calls})"

    @property
    def calls(self) -> Counter[str]:
        """요청 칸 이름별 요청 수.

        Returns:
            HTTP 세션의 ``calls``.
        """
        return self.http.calls

    @property
    def retries(self) -> Counter[str]:
        """요청 칸 이름별 재시도 수.

        Returns:
            HTTP 세션의 ``retries``.
        """
        return self.http.retries

    @property
    def reissues(self) -> int:
        """토큰을 다시 받은 횟수.

        Returns:
            HTTP 세션의 ``reissues``.
        """
        return self.http.reissues

    @property
    def total_calls(self) -> int:
        """이 세션의 요청 수 합(토큰 발급 포함).

        Returns:
            HTTP 세션의 ``total_calls``.
        """
        return self.http.total_calls

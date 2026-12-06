"""증권사 공통 HTTP 세션(``sectorflow.collect.brokers.http``)의 가장자리 — 재시도·백오프·호출 상한·운영 창·허용 경로·시간 제한·전송 실패.

네트워크는 쓰지 않는다 — 세션에는 가짜 ``transport`` 를, ``urllib_transport`` 에는 가짜 ``urlopen`` 을 끼운다. 잠도 자지 않는다(``sleep`` 주입).
"""
from __future__ import annotations

import io
import urllib.error
import urllib.request

import pytest

from sectorflow.collect.brokers import http as H
from sectorflow.collect.kiwoom import BusyWindow, CallBudgetExceeded

ALLOWED = frozenset({("GET", "/q"), ("GET", "/s/{symbol}/daily"), ("GET", "/v1.0/{symbol}")})


class Fake:
    """가짜 전송 — 보낸 것을 적고, 정해 둔 답을 차례로(마지막 답은 되풀이) 돌려준다."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, method, url, headers, body, timeout):
        self.sent.append((method, url, timeout))
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def _session(fake, slept, **kw):
    kw.setdefault("limits", ((100, 1.0),))
    return H.HttpSession("x", "https://h/", allowed=ALLOWED, transport=fake, clock=lambda: 0.0,
                         sleep=slept.append, **kw)


def _always(status, body):
    return True


def test_rate_limited_replies_retry_with_linear_backoff_then_give_up():
    fake, slept = Fake((429, {}, {"m": "busy"})), []
    s = _session(fake, slept, max_retries=2, backoff=1.5)
    status, _h, body = s.send("GET", "/q", {}, {}, what="q", rate_limited=lambda st, b: st == 429)
    assert status == 429 and body == {"m": "busy"}
    assert len(fake.sent) == 3 and slept == [1.5, 3.0] and s.retries["q"] == 2 and s.calls["q"] == 3


def test_retry_stops_at_the_first_good_reply_and_zero_retries_means_one_send():
    fake, slept = Fake((429, {}, {}), (200, {}, {"ok": 1})), []
    s = _session(fake, slept, backoff=1.1)
    assert s.send("GET", "/q", {}, {}, what="q", rate_limited=lambda st, b: st == 429)[2] == {"ok": 1}
    assert slept == [1.1] and s.retries["q"] == 1
    fake0, slept0 = Fake((429, {}, {})), []
    assert _session(fake0, slept0, max_retries=0).send("GET", "/q", {}, {}, what="q", rate_limited=_always)[0] == 429
    assert len(fake0.sent) == 1 and slept0 == []


def test_retries_spend_the_call_budget():
    fake, slept = Fake((429, {}, {})), []
    s = _session(fake, slept, max_calls=2)
    with pytest.raises(CallBudgetExceeded):
        s.send("GET", "/q", {}, {}, what="q", rate_limited=_always)
    assert len(fake.sent) == 2 and s.total_calls == 2


def test_busy_guard_and_forbidden_path_stop_before_anything_is_sent_or_counted():
    fake, slept = Fake((200, {}, {})), []

    def guard():
        raise BusyWindow("운영 창")
    s = _session(fake, slept, guard=guard)
    with pytest.raises(BusyWindow):
        s.send("GET", "/q", {}, {}, what="q")
    with pytest.raises(H.ForbiddenPath):
        s.send("POST", "/q", {}, {}, what="q")
    assert fake.sent == [] and s.total_calls == 0


@pytest.mark.parametrize("method,path,ok", [
    ("GET", "/s/005930/daily", True),
    ("GET", "/s/0101N0/daily", True),
    ("GET", "/s/A.B-1/daily", True),
    ("GET", "/s//daily", False),               # 빈 자리
    ("GET", "/s/00/59/daily", False),          # 두 마디
    ("GET", "/s/005930/daily/x", False),
    ("GET", "/s/%2F/daily", False),
    ("GET", "/s/../daily", False),             # 한 단계 위로 — 한 마디가 아니다(AUDIT L-11)
    ("GET", "/s/./daily", False),
    ("GET", "/s/a..b/daily", False),           # 점·하이픈은 영숫자 사이에만
    ("GET", "/s/-x/daily", False),
    ("GET", "/s/x./daily", False),
    ("POST", "/s/005930/daily", False),        # 메서드가 다르다
    ("GET", "/v1.0/005930", True),
    ("GET", "/v1X0/005930", False),            # 틀의 '.' 은 글자 그대로다
    ("GET", "/q", True),
    ("GET", "/q/", False),
    ("GET", "", False),
])
def test_path_allowed_fills_a_slot_with_exactly_one_segment(method, path, ok):
    assert H.path_allowed(ALLOWED, method, path) is ok


def test_session_timeout_reaches_the_transport():
    fake, slept = Fake((200, {}, {})), []
    _session(fake, slept, timeout=7.5).send("GET", "/q", {}, {}, what="q")
    assert fake.sent == [("GET", "https://h/q", 7.5)]


def test_window_limit_waits_for_the_oldest_send_and_announces_long_waits():
    t, slept, said = {"now": 0.0}, [], []

    def sleep(sec):
        slept.append(sec)
        t["now"] += sec
    s = H.HttpSession("x", "https://h", allowed=ALLOWED, limits=((2, 40.0),), transport=Fake((200, {}, {})),
                      clock=lambda: t["now"], sleep=sleep, notice=said.append)
    for _ in range(3):
        s.send("GET", "/q", {}, {}, what="q")
    assert slept == [40.0] and len(said) == 1 and "40초" in said[0]


class _Resp(io.BytesIO):
    status, headers = 200, {"X-A": "1"}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize("raw,want", [
    (b"", {}),
    (b"[1, 2]", {"_list": [1, 2]}),
    (b"<html>gateway</html>", {"_raw": "<html>gateway</html>"}),
    (b"\xff\xfe", {"_raw": "��"}),
])
def test_urllib_transport_never_raises_on_odd_bodies(monkeypatch, raw, want):
    seen = {}

    def urlopen(req, timeout):
        seen["timeout"] = timeout
        return _Resp(raw)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert H.urllib_transport("GET", "https://h/q", {}, {}, 4.0) + (seen["timeout"],) == (200, {"x-a": "1"}, want, 4.0)


def test_urllib_transport_returns_http_errors_and_raises_network_failures(monkeypatch):
    def http_error(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 503, "busy", {"Retry-After": "2"}, io.BytesIO(b'{"rt_cd": "1"}'))
    monkeypatch.setattr(urllib.request, "urlopen", http_error)
    assert H.urllib_transport("POST", "https://h/p", {}, {"a": 1}, 5) == (503, {"retry-after": "2"}, {"rt_cd": "1"})

    def down(req, timeout):
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(urllib.request, "urlopen", down)
    with pytest.raises(urllib.error.URLError):
        H.urllib_transport("GET", "https://h/q", {}, {}, 5)

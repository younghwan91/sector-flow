"""증권사 어댑터 구조(``sectorflow.collect.brokers``) — 키움을 첫 어댑터로 옮겨도 동작·호출이 바이트째 같은가.

지키는 것: 등록부 이름 · 어댑터마다 능력(주체·거래소·검증 여부·약관 한 줄) · 키움 어댑터로 옮기기 **전에** 기록한 가짜 전송
기록(요청 URL·헤더·본문 순서 그대로)과 sqlite 내용이 옮긴 뒤와 같다(``tests/fixtures/brokers/kiwoom_golden.json``).

기록은 옮기기 전 코드(a0d69e9)에서 ``SECTORFLOW_WRITE_GOLDEN=1`` 로 한 번 썼다. 다시 쓰는 것은 동작을 바꾸기로 정했을 때뿐이다 —
다시 쓰면 이 검사는 그 커밋의 동작을 새 기준으로 삼는다.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import sqlite3
import urllib.error
from pathlib import Path

import pytest

from sectorflow.collect import kiwoom as K
from sectorflow.collect import run as R
from sectorflow.collect.brokers.http import BrokerError
from sectorflow.collect.kiwoom import CallBudgetExceeded
from tests import test_collect_backfill as TB
from tests import test_collect_daily as TD
from tests import test_collect_universe as TU

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "brokers" / "kiwoom_golden.json"


class Recorder:
    """가짜 서버 앞에 서서 요청을 순서대로 적는다."""

    def __init__(self, inner):
        self.inner, self.log = inner, []

    def __call__(self, url, headers, body, timeout):
        self.log.append([url, dict(sorted(headers.items())), body])
        return self.inner(url, headers, body, timeout)


def _patch(monkeypatch, rec: Recorder, now: str) -> None:
    def client(args, only=None):
        return K.KiwoomRest("k", "s", transport=rec, rate=None, max_calls=args.max_calls,
                            sleep=lambda s: None, only=only)
    monkeypatch.setattr(R, "_client", client)
    monkeypatch.setattr(R, "_now_kst", lambda: TD.kst(now))
    monkeypatch.setattr(R, "_today", lambda: TD.kst(now).strftime("%Y%m%d"))


#: 기록에서 빼는 칸 — 벽시계 시각이라 실행마다 다르다. 그리고 기록 뒤에 더한 열(그 열의 검사는 따로 있다):
#: ``stocks.sector_source``(Task 56, ``test_sector_source_*``).
_CLOCK = {"collect_runs": ("started_at", "finished_at"), "collect_done": ("done_at",), "stocks": ("sector_source",)}


def _dump(db: Path) -> dict:
    con = sqlite3.connect(db)
    out = {}
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                            "ORDER BY name"):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
        keep = [c for c in cols if c not in _CLOCK.get(t, ())]
        rows = con.execute(f"SELECT {','.join(keep)} FROM {t}").fetchall()
        out[t] = {"cols": keep, "rows": sorted([list(r) for r in rows], key=json.dumps)}
    con.close()
    return out


def _scenarios(tmp_path: Path, monkeypatch) -> dict:
    """기존 가짜 서버 넷으로 명령 다섯을 돌린 기록 — 요청 순서와 끝난 sqlite."""
    out: dict = {}

    def run(name, fake, now, argv, db, seed=None):
        rec = Recorder(fake)
        _patch(monkeypatch, rec, now)
        if seed is not None:
            seed(db)
        rc = R.main([argv[0], "--db", str(db), *argv[1:]])
        out[name] = {"rc": rc, "requests": rec.log, "db": _dump(db)}

    with monkeypatch.context() as m:
        m.setattr(TD, "TRUTH", TD.CAL.trading_days("2026-01-02", "2026-12-30")[0])
        run("backfill", TB.FakeKiwoom(), "2026-11-07 10:00", ["backfill", "--sectors", "운송/창고", "--days", "30"],
            tmp_path / "a.db")
        run("backfill-map", TD.FakeServer(), "2026-11-20 21:00", ["backfill", "--map-only", "--sectors", "운송/창고"],
            tmp_path / "b.db")
        run("daily", TD.FakeServer(), "2026-11-20 21:00", ["daily"], tmp_path / "c.db", seed=TD._seed)
        run("daily-map", TD.FakeServer(), "2026-11-20 21:00", ["daily", "--map-only"], tmp_path / "d.db",
            seed=TD._seed)
    rec = Recorder(TU.FakeList())
    monkeypatch.setattr(R, "_client", lambda args: K.KiwoomRest("k", "s", transport=rec, rate=None,
                                                                 max_calls=args.max_calls, sleep=lambda s: None))
    db = tmp_path / "e.db"
    out["universe"] = {"rc": R.main(["universe", "--db", str(db)]), "requests": rec.log, "db": _dump(db)}
    return json.loads(json.dumps(out, ensure_ascii=False))


def test_kiwoom_adapter_byte_identical(tmp_path, monkeypatch):
    got = _scenarios(tmp_path, monkeypatch)
    if os.environ.get("SECTORFLOW_WRITE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=0, sort_keys=True) + "\n", "utf-8")
        pytest.skip("기록을 새로 썼다")
    want = json.loads(GOLDEN.read_text("utf-8"))
    assert sorted(got) == sorted(want)
    for name in want:
        assert got[name]["rc"] == want[name]["rc"] == 0, name
        assert got[name]["requests"] == want[name]["requests"], f"{name}: 요청 순서·헤더·본문이 바뀌었다"
        assert got[name]["db"] == want[name]["db"], f"{name}: sqlite 내용이 바뀌었다"
    assert sum(len(v["requests"]) for v in want.values()) > 40, "기록이 거의 비었다 — 시나리오가 헛돈다"


# ── 등록부·능력 ────────────────────────────────────────────────────────────
#: 계획(Phase 6b)의 어댑터 이름 — 등록부는 이 안에서만 는다.
PLANNED = ("kiwoom", "kis", "ls", "toss", "db", "nh")


def test_broker_registry_names(monkeypatch):
    from sectorflow.collect.brokers import BROKERS, CAPABILITIES, DEFAULT, Broker, Settings
    assert list(BROKERS)[0] == DEFAULT == "kiwoom"
    assert list(BROKERS) == list(PLANNED), "계획의 어댑터 여섯이 그 순서로 다 있다"
    assert set(CAPABILITIES) == set(BROKERS)
    import importlib
    for name in BROKERS:                         # 어댑터 모듈마다 키 이름이 다르다 — 가짜 값만 둔다
        mod = importlib.import_module(f"sectorflow.collect.brokers.{name}")
        monkeypatch.setenv(mod.KEY_ENV, "k")
        monkeypatch.setenv(mod.SECRET_ENV, "s")
    for name, make in BROKERS.items():
        b = make(Settings(transport=lambda *a: (500, {}, {}), accepted_terms=frozenset(BROKERS)))
        assert isinstance(b, Broker) and b.name == name and b.capability is CAPABILITIES[name], name
        assert b.total_calls == 0, "만들기만 해서는 부르지 않는다"


@pytest.mark.parametrize("name", [n for n in PLANNED if n != "kiwoom"])
def test_every_adapter_reports_a_refused_token_as_an_auth_error(monkeypatch, name):
    """토큰 발급 실패는 종목 하나가 아니라 키·권한 문제다 — 수집 고리가 실행을 멈추도록 ``BrokerAuthError`` 로 올린다(#124).
    한국투자·NH 만이 아니다: 토스·LS·DB 도 만료 전 갱신이 종목 고리 안에서 실패하면 종목마다 다시 요청한다."""
    import importlib
    from sectorflow.collect.brokers import BROKERS, Settings
    from sectorflow.collect.brokers.http import BrokerAuthError
    mod = importlib.import_module(f"sectorflow.collect.brokers.{name}")
    monkeypatch.setenv(mod.KEY_ENV, "k")
    monkeypatch.setenv(mod.SECRET_ENV, "s")
    sent: list[str] = []

    def refuse(method, url, headers, body, timeout):
        sent.append(url)
        return 401, {}, {}
    b = BROKERS[name](Settings(transport=refuse, accepted_terms=frozenset(BROKERS)))
    with pytest.raises(BrokerAuthError):
        b.investor_daily("000120", "2026-11-20", "2026-11-20", days=1)
    assert len(sent) == 1, "발급이 거절되면 다시 보내지 않는다"


# ── 공용 세션의 통신 오류·게이트웨이 재시도(#126) ─────────────────────────────
class Flaky:
    """정해 둔 답을 차례로(마지막 답은 되풀이) 돌려주는 증권사 전송. 답이 예외면 던진다(통신 오류)."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, method, url, headers, body, timeout):
        self.sent.append(url)
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, BaseException):
            raise r
        return r


def _session(fake, slept, **kw):
    from sectorflow.collect.brokers.http import HttpSession
    return HttpSession("kis", "https://broker.invalid:9443", allowed=frozenset({("GET", "/q"), ("POST", "/token")}),
                       limits=((100, 1.0),), transport=fake, clock=lambda: 0.0, sleep=slept.append,
                       secrets=("APPKEY-1",), **kw)


def test_session_retries_network_errors_then_returns_the_reply():
    reset = urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
    fake, slept = Flaky(reset, http.client.RemoteDisconnected("closed"), (200, {}, {"ok": 1})), []
    s = _session(fake, slept, backoff=1.0)
    assert s.send("GET", "/q", {}, {}, what="q")[2] == {"ok": 1}
    assert slept == [1.0, 2.0] and s.retries["q"] == 2 and s.calls["q"] == 3


def test_session_retries_gateway_errors_but_not_a_plain_500():
    fake, slept = Flaky((503, {}, {}), (503, {}, {}), (200, {}, {"ok": 1})), []
    s = _session(fake, slept, backoff=1.0)
    assert s.send("GET", "/q", {}, {}, what="q")[2] == {"ok": 1} and s.retries["q"] == 2
    fake500 = Flaky((500, {}, {"rt_cd": "1", "msg_cd": "EGW00123"}), (200, {}, {}))   # 한국투자 업무 오류는 500 본문
    s500 = _session(fake500, [])
    assert s500.send("GET", "/q", {}, {}, what="q")[0] == 500 and len(fake500.sent) == 1


def test_session_network_down_ends_as_net_without_the_url_or_key_and_within_budget():
    down = urllib.error.URLError("https://broker.invalid:9443/q?appkey=APPKEY-1")
    fake, slept = Flaky(down), []
    s = _session(fake, slept, max_retries=2, backoff=0.0)
    with pytest.raises(BrokerError) as e:
        s.send("GET", "/q", {}, {}, what="q")
    assert e.value.code == "net" and "URLError" in str(e.value) and len(fake.sent) == 3
    assert "broker.invalid" not in str(e.value) and "APPKEY-1" not in str(e.value)
    capped = Flaky(down)
    with pytest.raises(CallBudgetExceeded):
        _session(capped, [], max_calls=2, backoff=0.0).send("GET", "/q", {}, {}, what="q")
    assert len(capped.sent) == 2, "재시도도 호출 상한 안에서만"


def test_session_resends_a_token_request_only_when_nothing_reached_the_server():
    """토큰 발급(``idempotent=False``)은 되풀이하면 발급 요청이 는다(한국투자 분당 1회, NH 보안 알림)."""
    dns = urllib.error.URLError(socket.gaierror(-2, "Name or service not known"))
    fake = Flaky(dns, (200, {}, {"access_token": "T"}))
    s = _session(fake, [], backoff=0.0)
    assert s.send("POST", "/token", {}, {}, what="token", idempotent=False)[0] == 200 and s.retries["token"] == 1
    late = Flaky(TimeoutError("timed out"), (200, {}, {"access_token": "T"}))
    with pytest.raises(BrokerError, match="net"):
        _session(late, [], backoff=0.0).send("POST", "/token", {}, {}, what="token", idempotent=False)
    assert len(late.sent) == 1
    busy = Flaky((503, {}, {}), (200, {}, {"access_token": "T"}))
    assert _session(busy, [], backoff=0.0).send("POST", "/token", {}, {}, what="token", idempotent=False)[0] == 503
    assert len(busy.sent) == 1


def test_kiwoom_is_the_full_verified_krx_reference():
    from sectorflow.collect.brokers import CAPABILITIES
    from sectorflow.storage import INVESTOR_COLUMNS
    cap = CAPABILITIES["kiwoom"]
    assert cap.actors == frozenset(INVESTOR_COLUMNS) and cap.missing == ()
    assert (cap.venue, cap.verified) == ("KRX", True)


def test_capability_rejects_unknown_actors_venues_and_multiline_notes():
    from sectorflow.collect.brokers.base import Capability
    ok = dict(actors=frozenset({"individual"}), venue="KRX", verified=False, terms_note="한 줄")
    assert Capability(**ok).missing[0] == "foreign_"
    for bad in ({"actors": frozenset({"etc_fnnc"})}, {"venue": "NXT"}, {"terms_note": "두\n줄"}, {"terms_note": " "}):
        with pytest.raises(ValueError):
            Capability(**{**ok, **bad})


def test_sd_row_leaves_missing_actors_unknown_not_zero():
    from sectorflow.collect.brokers.base import SD_FIELDS, sd_row, sd_tuple
    r = sd_row("000120", "2026-11-20", close=1000, flu_rt=None, acc_trde_qty=None,
               actors={"individual": -3, "institution": 0}, source="x")
    assert r["institution"] == 0 and r["foreign_"] is None and r["etc_corp"] is None
    assert sd_tuple(r) == tuple(r[k] for k in SD_FIELDS) and len(SD_FIELDS) == 17
    with pytest.raises(ValueError):
        sd_row("000120", "2026-11-20", close=1, flu_rt=None, acc_trde_qty=None, actors={"etc_fnnc": 1}, source="x")


def test_other_brokers_only_collect_for_the_map():
    import argparse
    R._require_map_only(argparse.Namespace(broker="kiwoom"), False)
    R._require_map_only(argparse.Namespace(broker="kis"), True)
    with pytest.raises(SystemExit, match="--map-only"):
        R._require_map_only(argparse.Namespace(broker="kis"), False)


def test_verification_table_matches_the_capabilities():
    """``docs/byo/brokers.md`` §6.2 검증 현황 표가 등록부의 어댑터 전부를 적고, 상태가 ``Capability.verified`` 와 같다."""
    import re
    from pathlib import Path

    from sectorflow.collect.brokers import BROKERS, CAPABILITIES
    text = (Path(__file__).resolve().parent.parent / "docs/byo/brokers.md").read_text("utf-8")
    table = text.split("## 6.2 검증 현황", 1)[1].split("\n## ", 1)[0]
    rows = dict(re.findall(r"^\| `(\w+)` \| ([^|]+?) \|", table, re.M))
    assert list(rows) == list(BROKERS), "표가 등록부의 어댑터를 그 순서로 다 적지 않았다"
    for name, state in rows.items():
        want = "기준" if name == "kiwoom" else ("검증" if CAPABILITIES[name].verified else "미검증")
        assert state.strip() == want, (name, state)


@pytest.mark.parametrize("name", [n for n in PLANNED if n != "kiwoom"])
def test_http_adapters_report_the_session_accounting(monkeypatch, name):
    """HTTP 어댑터의 호출 회계는 세션 것 그대로다 — 원장이 읽는 ``calls``·``retries``·``reissues``·``total_calls`` 와 키 없는 ``repr``."""
    import importlib
    from sectorflow.collect.brokers import BROKERS, Settings
    from sectorflow.collect.brokers.http import BrokerAuthError
    mod = importlib.import_module(f"sectorflow.collect.brokers.{name}")
    monkeypatch.setenv(mod.KEY_ENV, "appk")
    monkeypatch.setenv(mod.SECRET_ENV, "apps")
    b = BROKERS[name](Settings(transport=lambda *a: (401, {}, {}), accepted_terms=frozenset(BROKERS)))
    with pytest.raises(BrokerAuthError):
        b.investor_daily("000120", "2026-11-20", "2026-11-20", days=1)
    assert b.calls is b.http.calls and b.retries is b.http.retries
    assert (b.reissues, b.total_calls, sum(b.calls.values())) == (b.http.reissues, b.http.total_calls, 1)
    assert repr(b) == f"{type(b).__name__}(calls=1)"
    assert "appk" not in repr(b) and "apps" not in repr(b)

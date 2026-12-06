"""상장주식수 시드 — 키움 키 하나로 과거 시총 가중치를 만든다(설계 §3 대안 B).

ka10001 은 **현재** 상장주식수만 준다. 이력이 없으면 ``market_cap_asof_bulk`` 가 과거 날짜에 NaN 을 내고
섹터 수익률이 조용히 0 이 된다(``scripts/sector_flow.py`` ``if w else 0.0``). 그래서 현재 주식수에 구간 안의
분할·병합·감자(``storage.SHARE_EVENTS``)를 **거꾸로** 적용해 구간 첫날 행 하나를 만든다.

``market_cap_asof_bulk`` 는 주식수 행 ``s`` 뒤의 이벤트를 ``주식수(t) = 주식수(s) × exp(C(t) − C(s))``,
``C(x) = Σ_{이벤트일 ≤ x} −ln(1 + upd_rt/100)`` 로 앞으로 다시 곱한다. 시드를

    ``seed = 현재 × exp(C(시드일) − C(스냅숏일))``

로 두면 그 식이 스냅숏일에 정확히 현재 주식수로 돌아온다(왕복 항등 — ``tests/test_collect_shares.py``).

못 잡는 것: 유상증자·CB 전환·자사주 소각처럼 수정주가 이벤트가 아닌 주식수 변화. 그 차이가 시총 가중치 오차가
된다(동등성 문서에 크기를 적는다). 그 대안이 DART ``stockTotqySttus`` 분기 시점값이다(:mod:`.dart`, 선택).
DART 행이 있으면 시드는 그 행이 덮지 못한 앞 구간에만 남고, 가장 이른 실측 행(DART·키움)에서 거꾸로 센다.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from sectorflow.storage import SHARE_EVENTS

if TYPE_CHECKING:
    import sqlite3


def _share_event(tp: str, rt: "float | None") -> bool:
    """주식수를 바꾸는 수정주가 이벤트(분할·병합·감자)인가.

    Args:
        tp: 키움 ``upd_stkpc_tp`` 비트 문자열(정수로 읽는다).
        rt: 수정비율 ``upd_rt``(%). ``None``·0·-100 이하는 이벤트로 보지 않는다.

    Returns:
        ``SHARE_EVENTS`` 비트가 서고 비율이 쓸 만하면 참. ``tp`` 가 정수가 아니면 거짓.
    """
    try:
        bits = int(str(tp).strip())
    except ValueError:
        return False
    return bool(bits & SHARE_EVENTS) and rt is not None and rt != 0 and rt > -100


def _c_at(events: list[tuple[str, str, "float | None"]], day: str) -> float:
    """``C(day)`` — ``day`` 이하 이벤트의 −ln(1+upd_rt/100) 합. ``events`` = (date, tp, upd_rt).

    Args:
        events: ``(date, upd_stkpc_tp, upd_rt)`` 목록. 날짜는 ISO 문자열.
        day: 기준일(ISO 문자열). 이 날 이하의 이벤트만 센다.

    Returns:
        누적 로그 합 ``C(day)``.
    """
    return sum(-math.log1p(rt / 100.0) for d, tp, rt in events
               if d <= day and _share_event(tp, rt))


def seed_rows(code: str, current: int, snapshot_date: str, seed_date: str,
              events: list[tuple[str, str, "float | None"]]) -> list[tuple[str, str, int]]:
    """``[(code, seed_date, 시드 주식수), (code, snapshot_date, 현재 주식수)]``.

    시드일이 스냅숏일 이상이면 현재 행 하나만 돌려준다.

    Args:
        code: 종목코드.
        current: 스냅숏일의 상장주식수(주).
        snapshot_date: 현재 주식수의 기준일(ISO 문자열).
        seed_date: 시드 행을 둘 날(ISO 문자열, 보통 첫 수급일).
        events: ``(date, upd_stkpc_tp, upd_rt)`` 수정주가 이벤트 목록.

    Returns:
        ``(code, date, 주식수)`` 행 목록. 시드 행이 있으면 앞에 온다.
    """
    rows = [(code, snapshot_date, int(current))]
    if seed_date >= snapshot_date:
        return rows
    seed = current * math.exp(_c_at(events, seed_date) - _c_at(events, snapshot_date))
    return [(code, seed_date, int(round(seed)))] + rows


def reseed(con: sqlite3.Connection, codes: "list[str] | None" = None) -> int:
    """저장된 실측 행·``corporate_actions``·첫 수급일로 시드 행을 다시 만든다(키움 호출 없음).

    기준(anchor)은 시드가 아닌 행(``kiwoom`` 스냅숏·``dart`` 분기값) 가운데 **가장 이른 것**이다 — 시드일에서
    가까울수록 그 사이 못 보는 유상증자·소각이 적다. 그 행이 이미 첫 수급일 이하이면 시드를 쓰지 않는다
    (실측 행이 덮는 구간을 시드가 가로채면 안 된다). 옛 시드 행은 지우고 새로 쓴다(멱등).
    Returns: 쓴 시드 행 수.

    Args:
        con: BYO sqlite 연결. 끝에 커밋한다.
        codes: 다시 만들 종목코드. ``None`` 이면 시드가 아닌 주식수 행이 있는 전 종목.
    """
    from . import write

    if codes is None:
        codes = [r[0] for r in con.execute(
            "SELECT DISTINCT code FROM shares_provenance WHERE source <> 'seed'").fetchall()]
    n = 0
    for code in codes:
        old = [r[0] for r in con.execute(
            "SELECT date FROM shares_provenance WHERE code = ? AND source = 'seed'", (code,)).fetchall()]
        for d in old:
            con.execute("DELETE FROM shares_outstanding_history WHERE code = ? AND date = ?", (code, d))
            con.execute("DELETE FROM shares_provenance WHERE code = ? AND date = ?", (code, d))
        anchor = con.execute(
            "SELECT h.date, h.shares_outstanding FROM shares_outstanding_history h JOIN shares_provenance p "
            "USING (code, date) WHERE code = ? AND p.source <> 'seed' ORDER BY h.date LIMIT 1",
            (code,)).fetchone()
        first = con.execute("SELECT min(date) FROM supply_demand WHERE code = ?", (code,)).fetchone()[0]
        if anchor is None or first is None:   # 실측이 첫날 이하면 seed_rows 가 시드를 내지 않는다
            continue
        events = [(str(d), str(tp), rt) for d, tp, rt in con.execute(
            "SELECT date, upd_stkpc_tp, upd_rt FROM corporate_actions WHERE code = ?", (code,)).fetchall()]
        *seed, _ = seed_rows(code, int(anchor[1]), str(anchor[0]), str(first), events)
        n += write.upsert_shares(con, seed, "seed")
    con.commit()
    return n

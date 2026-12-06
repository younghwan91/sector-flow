#!/usr/bin/env python
"""완전성 관문 — 기준일 수집이 끝났나. 리포트를 만들기 **전에** 본다.

2026-10-27 사고: ``daily_collection`` 이 18:47 까지 도는 날 18:10 리포트가 그 중간을 읽었다.
코스닥 거래대금 1,099억(다음 리포트 59,125억의 1.9%), 코스닥 시총 0 인 채 ``latest`` 가 됐고,
다음 실행은 기준일이 달라 그날을 다시 만들지 않았다. 기준일은 ``max(date)`` 라 행 하나로도 바뀌고,
``finalized`` 는 시계만 본다. 마지막 날을 종목 10%로 줄여도 DB 밖 검사 113개가 통과했다.

규칙 — **시장별로** 다음을 전부 만족해야 통과한다(리포트와 같은 유니버스: 키움 수급 ∩ ``stocks``).

* 수급 종목수 ≥ 기준의 :data:`MIN_COVERAGE`
* 시총이 잡히는 종목수(원 종가 × 상장주식수, ``storage.market_cap_asof_bulk``) ≥ 기준의 :data:`MIN_COVERAGE`
* 기준일 조정 종가(``daily_bars_adjusted``)가 있는 종목수 ≥ 그날 수급 종목수의 :data:`MIN_COVERAGE` —
  섹터 수익률의 원천이다. ``daily_price_adjust``(수집 뒤 16:55~)가 안 끝난 저녁엔 그날 행이 없다
* 시총 합 > 0 · 그날 행이 있음

기준은 직전 :data:`BASELINE_DAYS` 거래일 **중앙값**이다. 전 거래일 하나만 보면 이틀 연속 부분
수집이 서로를 통과시킨다. 거래대금은 쓰지 않는다 — 하루에 몇 배씩 움직이는 측정값이라 문턱을
못 잡는다. 종목수는 상장·폐지로만 움직인다.

문턱 97%: 2025-09~2026-11 의 279거래일에서 이 값의 시장별 최저가 99.1%(2026-11-02 거래소
796/803)이고 그다음이 99.8% 다. 90% 로 두면 코스닥 180종목이 빠진 날이 통과한다. 97% 면 빠지는
종목이 거래소 24·코스닥 54 이내이고, 실측 최저와도 2%p 간격이 있어 거짓 차단이 없다.
막혀도 비용은 다음 재시도까지 지연뿐이고 ``latest`` 는 전날 것이 남는다.

통과는 "수집이 끝났다" 가 아니라 "97% 이상 들어왔다" 다. 그래서 판정 끝에 **수집 행 수**(:func:`fill_line` — 그날 값이 찬
수급 행·조정 종가 행)를 한 줄 더 찍고, daily_report.sh 가 그 출력을 게시 폴더의 ``GATE.txt`` 로 남긴다. 그날 저녁 재시도
(19:10)는 리포트가 이미 있어도 이 줄만 다시 재서(``--fill-only``) 달라졌으면 다시 만들고, 20:30 신선도 점검은 그 뒤에도
달라졌으면 경고한다 — 18:10 에 98% 로 통과한 리포트가 나머지 수집이 끝난 뒤에도 그대로 latest 로 남던 틈이다.

종료코드 0 = 통과, :data:`EX_INCOMPLETE` = 미완(재시도 대상), 그 밖 = 오류(접속 실패 등).
"""

from __future__ import annotations

import argparse
import statistics
import sys
import warnings
from typing import Any

import pandas as pd

from sectorflow.storage import (
    _is_pg,
    connect,
    db_default,
    market_cap_asof_bulk,
    read_supply_demand,
    recent_dates,
)

# pandas 는 psycopg2 연결을 "검증 안 된 DBAPI" 라며 read_sql 마다 UserWarning 을 낸다. 동작엔 문제가 없는데
# 크론 로그를 덮어 진짜 경고를 묻는다(2026-11 cron.log 에 1,491줄). 이 메시지만 끈다 — 크론의 전역 -W 는 다른 경고까지 끈다.
warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy", category=UserWarning)

MIN_COVERAGE = 0.97
BASELINE_DAYS = 5
#: sysexits 의 EX_TEMPFAIL — "나중에 다시 하면 된다".
EX_INCOMPLETE = 75
STATEMENT_TIMEOUT = "120s"
#: 수집 행 수 줄의 머리 — daily_report.sh(``grep``)와 freshness_check.py 가 이 글로 찾는다.
FILL_MARK = "수집 행 수"


def read_counts(con: Any, asof: str) -> dict[str, dict[str, tuple[int, int, float, int]]]:
    """시장 → 날짜 → (수급 종목수, 시총 있는 종목수, 시총 합, 조정 종가 있는 종목수). 기준일과 직전 거래일들.

    날짜는 ``sector_flow.load`` 와 같은 :func:`recent_dates` 로 고른다. 키움 행이 없는 날도 "빈 날"로
    남아야 한다.

    Args:
        con: :func:`sectorflow.storage.connect` 가 연 연결(sqlite 또는 Postgres).
        asof: 기준일 ``YYYY-MM-DD``.

    Returns:
        ``{시장: {날짜: (수급 종목수, 시총 있는 종목수, 시총 합[원], 조정 종가 있는 종목수)}}``. 날짜가 하나도 없으면 빈 dict,
        수급 행이 없으면 시장마다 빈 dict.
    """
    if _is_pg(con):
        con.cursor().execute(f"SET statement_timeout = '{STATEMENT_TIMEOUT}'")
    dates = recent_dates(con, BASELINE_DAYS + 1, asof=asof)
    if not dates:
        return {}
    sd = read_supply_demand(con, cols=("code", "date", "close", "institution"),
                            start=dates[0], end=dates[-1], sources=("kiwoom",),
                            require_delisted=False)
    meta = pd.read_sql_query("SELECT code, market FROM stocks", con)
    out: dict = {m: {} for m in meta["market"].dropna().unique()}
    # institution·close 가 NULL 인 행은 그날 수급이 아직 없는 행이다 — 세면 빈 칸이 찬 것으로 보인다.
    df = sd.dropna(subset=["close", "institution"]).merge(meta, on="code", how="inner")
    if df.empty:
        return out
    df["date"] = df["date"].astype(str)
    df["cap"] = market_cap_asof_bulk(con, df).to_numpy()
    df["has_cap"] = df["cap"].fillna(0) > 0
    ph = "%s" if _is_pg(con) else "?"
    adj = pd.read_sql_query(
        f"SELECT code, date FROM daily_bars_adjusted WHERE date >= {ph} AND date <= {ph} AND close > 0",
        con, params=[dates[0], dates[-1]])
    adj_keys = set(zip(adj["code"], adj["date"].astype(str)))
    df["has_adj"] = [(c, d) in adj_keys for c, d in zip(df["code"], df["date"])]
    for (market, date), g in df.groupby(["market", "date"]):
        out[market][date] = (len(g), int(g["has_cap"].sum()), float(g["cap"].fillna(0).sum()),
                             int(g["has_adj"].sum()))
    return out


def evaluate(counts: dict[str, dict[str, tuple[float, ...]]], asof: str) -> tuple[bool, list[str]]:
    """(통과 여부, 시장별 판정 줄). 순수 함수 — DB 를 안 탄다.

    Args:
        counts: :func:`read_counts` 의 결과. 튜플의 넷째 값(조정 종가 종목수)이 없으면 그 검사를 건너뛴다.
        asof: 기준일 ``YYYY-MM-DD``.

    Returns:
        ``(통과 여부, 시장별 [PASS]/[FAIL] 줄 목록)``.
    """
    lines, ok = [], True
    if not counts:
        return False, [f"[FAIL] {asof} 시장 목록이 비었다 — 비교할 수 없다"]
    for market, by_date in sorted(counts.items()):
        prior = sorted(d for d in by_date if d < asof)[-BASELINE_DAYS:]
        n, n_cap, cap_sum, *rest = by_date.get(asof, (0, 0, 0.0, 0))
        n_adj = rest[0] if rest else None
        why = []
        if not prior:
            why.append("직전 거래일 행이 없어 비교할 수 없다")
            base_n = base_cap = 0
        else:
            base_n = statistics.median(by_date[d][0] for d in prior)
            base_cap = statistics.median(by_date[d][1] for d in prior)
            if n < base_n * MIN_COVERAGE:
                why.append(f"수급 종목수 {n}/{base_n:.0f} < {MIN_COVERAGE:.0%}")
            if n_cap < base_cap * MIN_COVERAGE:
                why.append(f"시총 종목수 {n_cap}/{base_cap:.0f} < {MIN_COVERAGE:.0%}")
        if cap_sum <= 0:
            why.append("시총 합이 0 이다")
        if n_adj is not None and n and n_adj < n * MIN_COVERAGE:
            why.append(f"조정 종가 {n_adj}/{n} < {MIN_COVERAGE:.0%}(daily_price_adjust 가 아직 안 돌았다)")
        if why:
            ok = False
            lines.append(f"[FAIL] {market}: " + " · ".join(why))
        else:
            lines.append(f"[PASS] {market}: 수급 {n}/{base_n:.0f} · 시총 {n_cap}/{base_cap:.0f}")
    return ok, lines


def fill_line(con: Any, asof: str) -> str:
    """그날 값이 찬 행 수 한 줄 — 수급(``institution``·``close`` 가 있는 행, 출처 무관)과 조정 종가(``close > 0``).

    관문 판정이 아니라 지문이다. 같은 기준일에 이 줄이 바뀌었으면 리포트를 만든 뒤 수집이 더 들어온(또는 고쳐진) 것이다.
    수급의 빈 행은 나중에 값이 채워지므로(행 수가 아니라 값이 늘어난다) 값이 찬 행만 센다.

    Args:
        con: :func:`sectorflow.storage.connect` 가 연 연결(sqlite 또는 Postgres).
        asof: 기준일 ``YYYY-MM-DD``.

    Returns:
        ``"수집 행 수 <기준일>: 수급 N · 조정 종가 M"`` 꼴의 한 줄(:data:`FILL_MARK` 로 시작).
    """
    cur = con.cursor()
    if _is_pg(con):
        cur.execute(f"SET statement_timeout = '{STATEMENT_TIMEOUT}'")
    ph = "%s" if _is_pg(con) else "?"
    cur.execute(f"SELECT count(*) FROM supply_demand WHERE date = {ph} "  # noqa: S608
                "AND institution IS NOT NULL AND close IS NOT NULL", (asof,))
    sd = int(cur.fetchone()[0])
    cur.execute(f"SELECT count(*) FROM daily_bars_adjusted WHERE date = {ph} AND close > 0", (asof,))  # noqa: S608
    adj = int(cur.fetchone()[0])
    return f"{FILL_MARK} {asof}: 수급 {sd} · 조정 종가 {adj}"


def main(argv: list[str] | None = None) -> int:
    """명령줄 진입점 — 시장별 판정과 수집 행 수 줄을 찍는다.

    Args:
        argv: 명령줄 인자. ``None`` 이면 ``sys.argv[1:]``.

    Returns:
        종료코드. 0 = 통과(또는 ``--fill-only``), :data:`EX_INCOMPLETE` = 미완.

    Raises:
        SystemExit: 인자가 잘못되면 ``argparse`` 가 낸다.
    """
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--asof", required=True, help="검사할 기준일(YYYY-MM-DD)")
    ap.add_argument("--db", default=None)
    ap.add_argument("--fill-only", action="store_true",
                    help="판정 없이 수집 행 수 줄만 찍는다(daily_report.sh 의 저녁 재시도가 게시본의 GATE.txt 와 견준다)")
    a = ap.parse_args(argv)

    con = connect(a.db or db_default())
    try:
        if a.fill_only:
            print(fill_line(con, a.asof))
            return 0
        counts = read_counts(con, a.asof)
        fill = fill_line(con, a.asof)
    finally:
        con.close()
    ok, lines = evaluate(counts, a.asof)
    print(f"완전성 관문 — 기준일 {a.asof} · 기준 직전 {BASELINE_DAYS}거래일 중앙값 · "
          f"문턱 {MIN_COVERAGE:.0%}")
    for ln in lines:
        print("  " + ln)
    print(fill)
    return 0 if ok else EX_INCOMPLETE


if __name__ == "__main__":
    sys.exit(main())

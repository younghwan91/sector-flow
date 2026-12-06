#!/usr/bin/env python3
"""오늘의 수급 다이제스트 — 리포트 폴더의 ``payload.json`` 하나로 짧은 글·카드 이미지·구조화 사실을 낸다.

산출(같은 리포트 폴더에):

* ``digest.md``   — 뉴스레터·텔레그램에 붙일 한국어 글(``MAX_CHARS`` 자 이하, 고정 면책 꼬리 포함).
* ``digest.json`` — 글과 카드가 쓴 사실 그대로(뒤에 붙일 API·뉴스레터 도구용).
* ``digest.png``  — 1080×1350 카드. ``scripts/templates/digest_card.html`` 을 Playwright Chromium 으로 찍는다.
  Playwright 가 없으면 건너뛴다(``--png auto``). ``digest_card.html`` 은 늘 남긴다.

**보내지 않는다.** 네트워크를 쓰지 않고 폴더에 파일만 쓴다. 게시는 사람이 정한다 — 그리고 KRX·키움 자료의
재배포 권리와 유사투자자문업 해당 여부 문의(비공개 초안)에 답을 받기 전에는 **밖에 게시하지 않는다.**
자료는 키움증권 계좌 보유자 API 로 받은 한국거래소 자료이고, 재배포 허락은 아직 확인되지 않았다.

화면 배너(``flow_view.banner_lines``)와 같은 원칙이다 — 페이로드 ``today``·``change``·``final_diff`` 의
값을 옮길 뿐 점수·순위 판정·추천을 싣지 않는다. 섹터 수급 지표는 앞날 수익률과의 관계를 검정했고 증거가
없었다(docs/validation/). 그래서 본문에 권유처럼 읽히는 말이 들어가면 **만들지 않는다**
(:func:`check_compliance` — 금칙어가 하나라도 있으면 세 파일 모두 안 쓰고, 옛 산출물도 지운다).

``flow_view`` 를 import 하지 않는다 — 화면 코드와 엮이면 화면을 고칠 때마다 이 글이 같이 흔들린다. 값의 지위·수익률 라벨·
반올림·자료 범위·1년 %ile 극단 판정(보이는 정수 ≥95·≤5)은 화면과 같은 ``sectorflow.basis`` 를, 섹터 순위·극단 목록·
가장 큰 주체는 화면과 같은 ``sectorflow.summary`` 를 쓴다 — 여기서 다시 정하지 않는다(글이 화면과 다른 섹터를 싣으면 둘 중
하나가 거짓이다. 2026-11-18 글은 규칙이 따로라 출판/매체복제 95 를 실었고 웹·TUI 목록은 뺐다). 만든 글은 검증기 X 층
(``verify_report.py --layers X``)이 페이로드·화면 목록과 다시 맞춘다.

``(미분류)``(벤더가 섹터를 안 준 종목 묶음)는 목록에 싣지 않는다 — 섹터가 아니다. ``digest.json`` 의
``excluded`` 에 남긴다.

사용::

    python scripts/digest.py --dir reports/2026-11-06.building.123   # 짓는 폴더에 md·json·카드 html, 되면 png(배치가 쓴다)
    python scripts/digest.py --dir reports/latest --out /tmp/digest-out   # 게시된 리포트는 밖으로

게시된 기준일 폴더(``<날짜>`` 이름, ``latest`` 링크 포함)에는 쓰지 않는다 — 쓸 곳(``--out``, 없으면 ``--dir``)이 그 폴더나
그 안이면 2 로 끝난다(:func:`published_folder`). 그 폴더는 배치가 통째로 바꿔 끼우는 단위라, 파일 하나를 고쳐 쓰면
VERIFY·원장 기록과 어긋난다.
"""

from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from sectorflow.basis import DATA_BASIS_SHORT, NOT_TESTED_NOTE, ret_label, rhu, status_label, truth_gap_label
from sectorflow.basis import PCT_HI, PCT_LO, pct_int as _pct_int  # 극단 문턱·보이는 정수 — 화면과 같은 한 곳
from sectorflow.summary import NOT_SAID_SHORT, dominant, extreme_lists, sector_rank, summary_items
from sectorflow.wording import BANNED, banned_hits  # noqa: F401 — 금칙어 표의 정본(모든 산출물이 같이 쓴다)

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "templates" / "digest_card.html"

#: 글이 다루는 시장 — 거래소+코스닥 합.
MARKET = "전체"
#: 시장 순매수 줄의 4주체. 합 ≈ 0 이라 하나도 빼지 않는다.
NET_ACTORS = (("inst", "기관"), ("forgn", "외국인"), ("indiv", "개인"), ("etc", "기타법인"))
#: 시장 줄 아래 적는 기관 세부 — 화면 ``flow_view.MARKET_DETAIL`` 과 같다.
MARKET_DETAIL = (("fnnc_invt", "금투"), ("invtrt", "투신"), ("penfnd_etc", "연기금"))
#: `금투÷기관` 몫의 분모 게이트 — 화면 ``flow_view.DETAIL_SHARE_MIN`` 과 같은 값.
DETAIL_SHARE_MIN = 0.10
#: 섹터 상·하위를 늘 적는 주체 — 기관 총액과 그 안에서 금투와 구분해 적는 투신+연기금(CLAUDE.md 수급 신뢰 순서).
SECTOR_ACTORS = (("inst", "기관"), ("invpen", "투신+연기금"))
KO = {"inst": "기관", "invtrt": "투신", "penfnd_etc": "연기금", "invpen": "투신+연기금",
      "forgn": "외국인", "indiv": "개인", "etc": "기타법인"}
TOP_N = 3
#: 목록에서 빼는 묶음 — 섹터가 아니다.
EXCLUDED_SECTORS = ("(미분류)",)
#: 글 길이 상한(문자 수, 줄바꿈 포함) — 뉴스레터 한 화면. 기관 세부·부호 바뀜·거래대금 집중이 들어와 1200 에서 올렸고,
#: 맨 위 '한눈에' 요약(화면 '오늘 한 장' 과 같은 문장, 넉 줄 ≈ 400자)이 들어와 1500 에서 올렸다.
MAX_CHARS = 1900
#: 길이가 넘치면 극단 목록을 이 개수까지 차례로 줄인다(0 = 개수만). 그래도 넘치면 만들지 않는다.
EXTREME_CAPS = (4, 2, 1, 0)
#: 카드 크기(px) — 인스타그램 세로·텔레그램 미리보기 비율 4:5.
CARD_W, CARD_H = 1080, 1350
#: 카드 맨 위 '한눈에' 에 싣는 요약 문장 수 — 웹 '오늘 한 장'·TUI 첫 화면과 같은 문장의 앞 셋(가장 큰 주체 → 가장 긴 연속 →
#: 평소 범위 밖 칸, 연속이 없는 날은 어제와 바뀐 섹터까지). 어느 판에서도 줄이지 않는다 — 카드가 답하는 "그래서 뭐?" 다.
CARD_SUMMARY_N = 3
#: 카드가 넘치면 (극단 목록 개수, 연속 줄 꼴, 섹터 상·하위 개수, 20일 변동 줄) 순으로 줄여 다시 찍는다 — 글의
#: :data:`TRIM_LADDER` 와 같은 원리. 극단 목록 ``None`` 은 그 칸을 통째로 뺀다(요약의 '평소 범위 밖' 줄이 같은 사실을 말한다),
#: 상·하위 ``0`` 은 섹터 칸을 뺀다(거래대금 집중 줄은 상·하위 2 이상에서만). **마지막 판은 크기가 자료에 달린 칸을 하나도 갖지 않는다** — 머리·요약·
#: 시장 순매수·수익률·값의 지위·경고·꼬리만 남아 어느 날이든 카드 안에 든다. 예전 마지막 판은 극단·부호 바뀜 줄(주체마다)과
#: 집중·잠정 안내를 다 안고 1350px 에 딱 붙어 있어, 잠정 리포트(안내가 한 줄 더 길다)에서는 늘 넘쳐 카드를 못 찍었다(2026-11-13).
CARD_LADDER = ((2, "full", 3, True), (2, "full", 2, False), (None, "nosector", 2, False), (None, "none", 2, False),
               (None, "none", 1, False), (None, "none", 0, False))

#: 고정 꼬리 — 금칙어 검사에서 빠지는 유일한 글. 바꾸면 테스트가 정확한 문자열로 잡는다.
DISCLAIMER = ("이 글은 수급 사실 요약이며 투자 판단·추천이 아니다. "
              f"섹터 20·60일 수급 지표는 앞날 수익률과의 관계를 검정했고 증거가 없다. {NOT_TESTED_NOTE}.")
SOURCE = ("자료: 한국거래소 투자자별 매매동향·지수(키움증권 API로 수집). "
          "금액은 순매수 수량×종가 근사, 섹터 구분·수익률은 자체 계산.")
FOOTER = f"---\n{DISCLAIMER}\n{SOURCE}"

_WEEKDAY = "월화수목금토일"


class DigestError(RuntimeError):
    """다이제스트를 만들지 않는다 — 이유를 사람에게 그대로 보인다."""


class CardOverflow(DigestError):
    """카드 내용이 카드 크기를 넘친다 — 줄인 판으로 다시 찍는다."""


# ─────────────────────────────────────────────────────────── 사실 모으기

def pct_int(p: float | None) -> "int | None":
    """보이는 백분위 — 화면과 같은 ``basis.pct_int``(0.5 는 올림). 글·카드가 이 값을 적는다. 값이 없으면 None.

    Args:
        p: 1년 일별 %ile(0~100). 없으면 ``None``.

    Returns:
        보이는 정수 %ile. 값이 없으면 ``None``.
    """
    return None if p is None else _pct_int(p)


def _fact(x: dict[str, Any] | None) -> tuple[float | None, float | None]:
    """페이로드 사실 칸 ``{"v", "pct"}`` 을 둘로 푼다.

    Args:
        x: 사실 칸(금액 ``v`` 는 억원, ``pct`` 는 1년 %ile). 없으면 ``None``.

    Returns:
        ``(v, pct)`` — 없는 값은 ``None``.
    """
    x = x or {}
    return x.get("v"), x.get("pct")


def _sectors_only(names: list[str]) -> list[str]:
    """섹터가 아닌 묶음(:data:`EXCLUDED_SECTORS`)을 뺀다.

    Args:
        names: 섹터 이름 목록.

    Returns:
        순서를 지킨 섹터 이름 목록.
    """
    return [s for s in names if s not in EXCLUDED_SECTORS]


def collect(P: dict) -> dict:
    """페이로드에서 글·카드가 쓸 사실을 뽑는다 — 계산하지 않고 옮긴다(정렬·문턱 비교만).

    Args:
        P: 리포트 ``payload.json`` 을 읽은 딕셔너리.

    Returns:
        글·카드·``digest.json`` 이 쓰는 사실 딕셔너리(금액은 억원).

    Raises:
        DigestError: ``today`` 블록이나 ``today.market`` 의 :data:`MARKET` 이 없을 때.
    """
    T = P.get("today")
    if not T:
        raise DigestError("페이로드에 'today' 블록이 없다(옛 형식) — KR_QUANT_FORCE=1 로 리포트를 다시 만들어라")
    asof = T.get("date") or (P.get("dates") or [None])[-1]
    M = (T.get("market") or {}).get(MARKET)
    if not M:
        raise DigestError(f"today.market 에 '{MARKET}' 이 없다")
    net = M.get("net") or {}

    dom = dominant(net)            # 화면·요약 문장과 같은 함수 — 같으면 키가 큰 쪽(한 글 안에서 두 주체가 갈리지 않게)
    DC = T.get("day_change") or {}
    actors = list(SECTOR_ACTORS)
    if dom and dom not in dict(actors):
        actors.append((dom, KO[dom]))
    sectors = []
    for a, ko in actors:
        ranked = sector_rank(P, MARKET, a, exclude=EXCLUDED_SECTORS)
        # (섹터, 보이는 %ile, 그 극단에 며칠째) — 화면 극단 목록과 같은 함수. 며칠째는 옛 리포트면 None.
        hi, lo = extreme_lists(P, MARKET, a, exclude=EXCLUDED_SECTORS)
        flips = None
        if DC.get("prev_date"):
            flips = [[f["sector"], f["prev"], f["now"]] for f in ((DC.get("flips") or {}).get(MARKET) or {}).get(a) or []
                     if f["sector"] not in EXCLUDED_SECTORS]
        top = ranked[:TOP_N]
        # 섹터가 6개 미만인 날 같은 섹터가 상위와 하위에 함께 서지 않게 — 하위는 상위에 없는 것만.
        bottom = [t for t in ranked[::-1] if t not in top][:TOP_N]
        sectors.append({
            "actor": a, "ko": ko, "dominant": a == dom,
            "top": [list(t) for t in top],
            "bottom": [list(t) for t in bottom],
            "hi": [list(t) for t in hi], "lo": [list(t) for t in lo], "flips": flips,
        })

    detail = None
    if "fnnc_invt" in net:
        detail = {"items": [{"ko": ko, "v": _fact(net.get(k))[0], "pct": _fact(net.get(k))[1]} for k, ko in MARKET_DETAIL]}
        inst, fi = _fact(net.get("inst"))[0], _fact(net.get("fnnc_invt"))[0]
        gross = sum(abs(_fact(net.get(a))[0] or 0.0) for a, _ko in NET_ACTORS)
        detail["fi_share_pct"] = (fi / inst * 100.0 if inst and fi is not None and abs(inst) >= DETAIL_SHARE_MIN * gross
                                  else None)

    conc = []
    for r in ((T.get("concentration") or {}).get("markets") or {}).get(MARKET) or []:
        conc.append({"sector": r["sector"], "market_share_pct": r["market_share_pct"], "top": [t["name"] for t in r["top"]],
                     "top_share_pct": r["top_share_pct"],
                     "rest": [{"ko": ko, "v": (r.get("rest") or {}).get(a)} for a, ko in actors]})

    idx = T.get("krx_index") or {}
    rets = []
    for m in P.get("markets") or []:
        own = ((T.get("market") or {}).get(m) or {}).get("ret") or {}
        k = idx.get(m) or {}
        rets.append({"market": m, "index_name": k.get("name"),
                     "index": {w: (k.get("ret") or {}).get(w) for w in ("1", "20")},
                     "basket": {w: own.get(w) for w in ("1", "20")}})

    warn = T.get("approx_gap_warn", 5.0)
    gaps = []
    # 네이버 시장값 기준 차이가 판정의 기준이다. 종가↔VWAP 환산 차는 내부 자료끼리의 값이라 따로 적는다.
    kt = T.get("krx_truth") or {}
    if kt.get("status") == "ok":
        for m, row in (kt.get("markets") or {}).items():
            if row.get("hot"):
                gaps.append({"market": m, "pct": row["total_pct"], "label": truth_gap_label(kt)})
    for m in [MARKET, *(P.get("markets") or [])]:
        g = ((T.get("market") or {}).get(m) or {}).get("approx_gap")
        if g and g.get("pct") is not None and g["pct"] > warn:
            gaps.append({"market": m, "pct": g["pct"], "label": "종가·VWAP 환산 차 큼"})

    # 이름을 다 적는다 — 화면 첫 줄과 같은 글자(flow_view.block_items).
    bs = T.get("block_suspects") or {}
    blocks = []
    if bs.get("status") == "ok":
        for m in P.get("markets") or []:
            names = (bs.get("markets") or {}).get(m) or []
            if names:
                blocks.append({"market": m, "names": [f"{x['name']} 분봉 밖 {rhu(x['off_pct'], 0):.0f}%" for x in names]})

    C = P.get("change")
    change = {"prev_date": None, "window": 20, "top_n": 5, "actors": [],
              "reason": P.get("change_reason") or ("비교 못 함" if not C else None)}
    if C:
        change.update(prev_date=C.get("prev_date"), window=C.get("window", 20), top_n=C.get("top_n", 5))
        for a, ko in SECTOR_ACTORS:
            t = ((C.get("top") or {}).get(MARKET) or {}).get(a) or {}
            ok = t.get("entered") is not None and t.get("exited") is not None
            change["actors"].append({"actor": a, "ko": ko,
                                     "entered": _sectors_only(t["entered"]) if ok else None,
                                     "exited": _sectors_only(t["exited"]) if ok else None})

    streak = None
    S = T.get("streaks")
    if isinstance(S, dict) and dom:
        mkt_f = ((S.get("market") or {}).get(MARKET) or {}).get(dom)
        sec = ((S.get("longest") or {}).get(MARKET) or {}).get(dom)
        sec_f = (((S.get("sectors") or {}).get(MARKET) or {}).get(sec) or {}).get(dom) if sec else None
        if mkt_f:
            streak = {"actor": dom, "ko": KO[dom], "market": mkt_f,
                      "sector": sec, "sector_fact": sec_f}

    items = [(h, t) for _k, h, t in summary_items(P, MARKET, list(P.get("markets") or [])) or []]

    revision = None
    if not P.get("final") and not P.get("finalize_unverified"):
        R = P.get("revision_stats")
        if isinstance(R, dict):
            revision = {"n_dates": R.get("n_dates", 0), "rel_median_pct": R.get("rel_median_pct"),
                        "flips": R.get("flips", 0), "top3_keep_pct": R.get("top3_keep_pct"),
                        "seed_dates": len(((R.get("seed") or {}).get("dates")) or [])}

    final = None
    if P.get("final"):
        fd = P.get("final_diff")
        final = ({"n_changed": fd.get("n_changed", 0), "n_cells": fd.get("n_cells", 0),
                  "tol": fd.get("tol"), "reason": None} if fd
                 else {"n_changed": None, "n_cells": None, "tol": None,
                       "reason": P.get("final_diff_reason") or "이유 없음"})

    return {
        "schema": 1, "asof": asof, "status": status_label(P), "final": bool(P.get("final")),
        # 마감 값 — 확정, 또는 창 밖 재구성(확정 기록은 없지만 지난 날의 값). 잠정 안내는 이것으로 가른다.
        "closed": bool(P.get("final") or P.get("finalize_unverified")), "rebuilt": bool(P.get("rebuilt")),
        "basis": DATA_BASIS_SHORT, "ret_label": ret_label(P), "ret_label_short": ret_label(P, short=True),
        "market": MARKET, "lookback": T.get("lookback"), "detail": detail, "concentration": conc,
        "prev_date": DC.get("prev_date"), "flip_min_share": DC.get("flip_min_share"),
        "net": [{"actor": a, "ko": ko, "v": _fact(net.get(a))[0], "pct": _fact(net.get(a))[1]}
                for a, ko in NET_ACTORS],
        "dominant": dom, "returns": rets, "approx_gap": gaps, "blocks": blocks,
        "sectors": sectors, "pct_hi": PCT_HI, "pct_lo": PCT_LO,
        "streak": streak, "revision": revision,
        "change": change, "final_diff": final, "excluded": list(EXCLUDED_SECTORS),
        # 맨 위 요약 — 웹 '오늘 한 장'·TUI 첫 화면과 같은 문장(``sectorflow.summary``). 관심 섹터 줄은 웹에만 있다.
        # 카드는 굵은 머리와 나머지를 갈라 적는다(``summary_items`` 의 (머리, 나머지) — 글은 둘을 이은 한 줄).
        "summary": [h + t for h, t in items],
        "summary_items": [[h, t] for h, t in items],
    }


# ─────────────────────────────────────────────────────────── 글

def amt(v: float | None) -> str:
    """금액을 부호 붙은 정수로 적는다(`+1,234`·`-56`).

    Args:
        v: 금액(억원). 없으면 ``None``.

    Returns:
        쉼표 구분 정수 문자열. 값이 없으면 ``—``.
    """
    return "—" if v is None else ("+" if v >= 0 else "-") + f"{abs(rhu(v)):,.0f}"


def pct_tag(p: float | None) -> str:
    """1년 %ile 괄호 꼬리 — `(97)`·`(—)`.

    Args:
        p: 1년 일별 %ile. 없으면 ``None``.

    Returns:
        괄호로 싼 보이는 정수 %ile.
    """
    return "(—)" if p is None else f"({pct_int(p)})"


def ret_str(v: float | None) -> str:
    """수익률을 부호 붙은 소수 둘째 자리 %로 적는다(`+1.23%`).

    Args:
        v: 수익률(%). 없으면 ``None``.

    Returns:
        `+1.23%` 꼴 문자열. 값이 없으면 ``—``.
    """
    return "—" if v is None else ("+" if v >= 0 else "-") + f"{abs(rhu(v, 2)):.2f}%"


def fmt_big(v: float | None) -> str:
    """누적 금액 — |값| 이 1조(10,000억) 이상이면 `-4.1조`, 아래는 `-3,210억`. 화면 ``fmt_big`` 와 같은 꼴.

    Args:
        v: 누적 금액(억원). 없으면 ``None``.

    Returns:
        `조`·`억` 단위가 붙은 문자열. 값이 없으면 ``—``.
    """
    if v is None:
        return "—"
    if abs(rhu(v)) >= 10000:
        return ("+" if v >= 0 else "-") + f"{abs(rhu(v / 10000, 1)):.1f}조"
    return amt(v) + "억"


def streak_text(f: "dict | None") -> str:
    """연속 순매매 한 토막 — `7일 연속 순매도 누적 -4.1조(98)`. 화면 ``_streak_text`` 와 같은 꼴.

    Args:
        f: 연속 사실(``days``·``sign``·``sum`` 억원·``pct``). 없으면 ``None``.

    Returns:
        연속 한 토막 문자열. 연속이 없으면 `연속 없음(오늘 ≈0)`.
    """
    if not f or not f.get("days"):
        return "연속 없음(오늘 ≈0)"
    side = "순매수" if f.get("sign", 0) > 0 else "순매도"
    return f"{f['days']}일 연속 {side} 누적 {fmt_big(f.get('sum'))}{pct_tag(f.get('pct'))}"


def streak_line(F: dict, with_sector: bool = True) -> "str | None":
    """최대 순매매 주체의 연속 순매매 — 시장 합계와 최장 섹터. 옛 리포트(streaks 없음)는 None.

    Args:
        F: :func:`collect` 의 사실.
        with_sector: 최장 섹터 토막을 붙일지.

    Returns:
        연속 줄. 연속 사실이 없으면 ``None``.
    """
    st = F.get("streak")
    if not st:
        return None
    line = f"연속 순매매[일·누적(연속 길이 1년%ile)] — {st['ko']}: {streak_text(st['market'])}"
    if with_sector and st["sector"]:
        line += f" · 최장 섹터 {st['sector']} {streak_text(st['sector_fact'])}"
    return line


def revision_line(F: dict) -> "str | None":
    """잠정 다이제스트의 정직 줄 — 최근 확정일들의 잠정→확정 수정 폭. 확정이거나 기록이 없으면 그렇다고 적는다.

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        수정 폭 한 줄. ``revision`` 이 없으면(확정·창 밖 재구성) ``None``.
    """
    R = F.get("revision")
    if R is None:
        return None
    if not R["n_dates"] or R["rel_median_pct"] is None:
        return "잠정→확정 수정 폭: 아직 확정 기록이 없다"
    keep = R["top3_keep_pct"]
    return (f"최근 {R['n_dates']}일 잠정→확정: 섹터 칸 중앙 {pct_int(R['rel_median_pct'])}%,"
            f" 부호 뒤집힘 {R['flips']}회"
            + (f", 상위3 유지 {pct_int(keep)}%" if keep is not None else ""))


def detail_line(F: dict) -> "str | None":
    """기관 세부 한 줄 — `금투 +20,181(84) · 투신 … · 금투÷기관 102%`. 옛 리포트는 None.

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        기관 세부 줄. 세부가 없으면 ``None``.
    """
    D = F.get("detail")
    if not D:
        return None
    items = [f"{x['ko']} {amt(x['v'])}{pct_tag(x['pct'])}" for x in D["items"]]
    if D["fi_share_pct"] is not None:
        items.append(f"금투÷기관 {rhu(D['fi_share_pct']) + 0.0:.0f}%")
    return "기관 세부: " + " · ".join(items)


def conc_lines(F: dict) -> list[str]:
    """거래대금 집중 — 시장 거래대금 몫이 큰 섹터의 상위 종목 몫과 그 종목을 뺀 순매수(사실만).

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        섹터마다 한 줄(금액은 억원). 집중 사실이 없으면 빈 목록.
    """
    out = []
    for r in F.get("concentration") or []:
        n = len(r["top"])
        rest = " · ".join(f"{x['ko']} {amt(x['v'])}" for x in r["rest"])
        out.append(f"{r['sector']} 거래대금 시장의 {rhu(r['market_share_pct']):.0f}% · 상위{n} {'·'.join(r['top'])} "
                   f"{rhu(r['top_share_pct']):.0f}% · {n}종목 제외[억] {rest}")
    return out


def _ext_item(t: list) -> str:
    """극단 한 항목 — `전기/전자 99·신규`·`금융 97·3일째`(며칠째를 모르면 표지 없음).

    Args:
        t: ``[섹터, 보이는 %ile, 며칠째]`` — 며칠째는 모르면 ``None``.

    Returns:
        극단 항목 문자열.
    """
    n, q, days = t
    return f"{n} {q}" + ("" if not days else "·신규" if days == 1 else f"·{days}일째")


def flip_head(F: dict) -> str:
    """부호 바뀐 섹터 묶음의 머리 줄.

    Args:
        F: :func:`collect` 의 사실(``prev_date`` 가 있어야 한다).

    Returns:
        어제 날짜·목록 몫 문턱(%)을 적은 머리 줄.
    """
    share = rhu((F.get("flip_min_share") or 0.0) * 100.0)
    return f"어제({F['prev_date'][5:]})와 부호 바뀐 섹터[억, 어제→오늘, 양일 |금액| ≥ 목록의 {share:.0f}%]"


def _flip_items(s: dict) -> list[str]:
    """한 주체의 부호 바뀐 섹터를 `섹터 어제→오늘` 꼴로 적는다.

    Args:
        s: :func:`collect` 의 섹터 주체 칸(``flips`` 는 ``[섹터, 어제, 오늘]`` 억원).

    Returns:
        항목 문자열 목록. 비교가 없으면 빈 목록.
    """
    return [f"{n} {amt(a)}→{amt(b)}" for n, a, b in s["flips"] or []]


def day_label(asof: str) -> str:
    """기준일에 요일을 붙인다 — `2026-11-06(금)`.

    Args:
        asof: 기준일(ISO ``YYYY-MM-DD``).

    Returns:
        요일이 붙은 날짜. 날짜로 못 읽으면 받은 값을 문자열로 그대로.
    """
    try:
        return f"{asof}({_WEEKDAY[date.fromisoformat(asof).weekday()]})"
    except (TypeError, ValueError):
        return str(asof)


def _items(xs: list, empty: str = "없음") -> str:
    """항목을 ` · ` 로 잇는다.

    Args:
        xs: 항목 문자열 목록.
        empty: 목록이 비었을 때 적을 말.

    Returns:
        이은 문자열.
    """
    return " · ".join(xs) if xs else empty


def _capped(xs: list[str], cap: int) -> str:
    """항목을 ``cap`` 개까지 잇고 나머지는 `외 N` 으로 적는다.

    Args:
        xs: 항목 문자열 목록.
        cap: 적을 개수. 0 이면 개수만(`N곳`).

    Returns:
        이은 문자열. 목록이 비면 `없음`.
    """
    if not xs:
        return "없음"
    if cap == 0:
        return f"{len(xs)}곳"
    return " · ".join(xs[:cap]) + (f" 외 {len(xs) - cap}" if len(xs) > cap else "")


def change_phrase(a: dict, top_n: int) -> str:
    """직전 리포트 대비 상위 N 의 변동 한 구 — `상위5에 새로 든 섹터: X · 빠진 섹터: Y`.

    Args:
        a: 주체 하나의 변동(``entered``·``exited`` 섹터 목록, 비교 못 하면 ``None``).
        top_n: 상위 몇 개를 비교했는지.

    Returns:
        변동 한 구.
    """
    if a["entered"] is None:
        return "비교 없음"
    if not a["entered"] and not a["exited"]:
        return "변동 없음"
    return (f"상위{top_n}에 새로 든 섹터: {_items(a['entered'])}"
            f" · 빠진 섹터: {_items(a['exited'])}")


def body_text(F: dict, extreme_cap: int = EXTREME_CAPS[0], streak: str = "full", rank_n: int = TOP_N) -> str:
    """꼬리를 뺀 본문 — 금칙어 검사 대상. ``rank_n`` = 섹터 상·하위를 몇 개씩 적나(길이가 넘치면 줄인다).

    Args:
        F: :func:`collect` 의 사실.
        extreme_cap: 극단·부호 바뀜 목록을 몇 개까지 적나(0 = 개수만).
        streak: 연속 줄 꼴(``full``·``nosector``·``none``).
        rank_n: 섹터 상·하위를 몇 개씩 적나.

    Returns:
        줄바꿈으로 이은 본문.
    """
    L = [f"오늘의 수급 · {day_label(F['asof'])} · {F['status']}", F["basis"]]
    if not F["closed"]:
        L.append("잠정치다 — 다음 거래일 새벽 확정치로 바뀔 수 있다.")
        rl = revision_line(F)
        if rl:
            L.append(rl)
    if F.get("summary"):
        L += ["", f"{F['market']} 한눈에 — 센 값이다(점수·판정 없음)"] + [f"- {t}" for t in F["summary"]]
    L += ["", f"시장 순매수[억] · {F['market']}(거래소+코스닥) · 괄호는 1년 일별 %ile",
          "- " + " · ".join(f"{n['ko']} {amt(n['v'])}{pct_tag(n['pct'])}" for n in F["net"])]
    dl = detail_line(F)
    if dl:
        L.append("- " + dl)
    for b in F["blocks"]:
        L.append(f"- 분봉 밖 거래 큼({b['market']}): {' · '.join(b['names'])}")
    for g in F["approx_gap"]:
        L.append(f"- {g['label']}({g['market']} {rhu(g['pct'], 1):.1f}%)")
    gn = gap_note(F)
    if gn:
        L.append(f"  ※ {gn}")
    L += [f"- {ln}" for ln in conc_lines(F)]
    L += ["", f"1일 수익률 — KRX 지수(정규장 15:30) | 자체 바구니({F['ret_label_short']})"]
    for r in F["returns"]:
        L.append(f"- {r['market']}: {r['index_name'] or '지수 없음'} {ret_str(r['index']['1'])}"
                 f" | 바구니 {ret_str(r['basket']['1'])}")
    L += ["", f"오늘 섹터 순매수 상·하위 {rank_n}[억(1년%ile)]"]
    for s in F["sectors"]:
        tag = " — 최대 순매매 주체" if s["dominant"] else ""
        L.append(f"- {s['ko']}{tag}")
        L.append("  상위: " + _items([f"{n} {amt(v)}{pct_tag(p)}" for n, v, p in s["top"][:rank_n]]))
        L.append("  하위: " + _items([f"{n} {amt(v)}{pct_tag(p)}" for n, v, p in s["bottom"][:rank_n]]))
    L += ["", f"1년%ile 상단(≥{F['pct_hi']})·하단(≤{F['pct_lo']}) — 신규·N일째 = 그 극단에 며칠째"]
    for s in F["sectors"]:
        hi = [_ext_item(t) for t in s["hi"]]
        lo = [_ext_item(t) for t in s["lo"]]
        L.append(f"- {s['ko']} 상단: {_capped(hi, extreme_cap)} / 하단: {_capped(lo, extreme_cap)}")
    if F["prev_date"]:
        L += ["", flip_head(F)]
        for s in F["sectors"]:
            L.append(f"- {s['ko']}: {_capped(_flip_items(s), extreme_cap)}")
    sl = None if streak == "none" else streak_line(F, with_sector=streak == "full")
    if sl:
        L += ["", sl]
    C = F["change"]
    L.append("")
    if C["prev_date"]:
        L.append(f"{C['window']}일 순매수 상위{C['top_n']} 변동 — {C['window']}일 누적 기준, "
                 f"{C['prev_date'][5:]} 리포트 대비")
        for a in C["actors"]:
            L.append(f"- {a['ko']}: {change_phrase(a, C['top_n'])}")
    else:
        L.append(f"{C['window']}일 순매수 상위{C['top_n']} 변동({C['window']}일 누적 기준): 비교 없음 — {C['reason']}")
    fd = F["final_diff"]
    if fd is not None:
        L.append("")
        if fd["reason"]:
            L.append(f"잠정→확정 비교 없음: {fd['reason']}")
        else:
            L.append(f"잠정→확정 변경: {fd['n_changed']:,}칸 / {fd['n_cells']:,}칸"
                     f"(±{fd['tol']}억 초과, 섹터 1·5일 순매수)")
    return "\n".join(L)


#: 길이가 넘칠 때 줄이는 순서 (극단 목록 개수, 연속 줄 꼴, 섹터 상·하위 개수) — 상·하위 3→2, 극단 목록, 연속 줄의 최장 섹터 → 연속 줄 전체,
#: 마지막에 상·하위 1.
TRIM_LADDER = ((EXTREME_CAPS[0], "full", TOP_N),
               *((cap, "full", 2) for cap in EXTREME_CAPS),
               (0, "nosector", 2), (0, "none", 2), (0, "none", 1))


def compose(F: dict) -> tuple[str, str]:
    """(본문, 전문). 길이가 넘치면 :data:`TRIM_LADDER` 순으로 줄이고, 그래도 넘치면 :class:`DigestError`.

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        ``(본문, 꼬리까지 붙인 전문)`` — 전문은 :data:`MAX_CHARS` 자 이하다.

    Raises:
        DigestError: 다 줄여도 상한을 넘을 때.
    """
    for cap, streak, rank_n in TRIM_LADDER:
        body = body_text(F, cap, streak, rank_n)
        full = f"{body}\n\n{FOOTER}\n"
        if len(full) <= MAX_CHARS:
            return body, full
    raise DigestError(f"글이 {len(full)}자로 상한 {MAX_CHARS}자를 넘는다(줄일 수 있는 것을 다 줄인 뒤에도)")


def check_compliance(body: str, where: str = "digest.md") -> None:
    """금칙어가 하나라도 있으면 만들지 않는다. 꼬리(:data:`FOOTER`)는 넘기지 않는다 — 면책 문구 자체가
    "추천이 아니다" 를 말해야 하므로.

    Args:
        body: 검사할 글(꼬리를 뺀 본문이나 카드에서 보이는 글).
        where: 오류 문구에 적을 산출물 이름.

    Raises:
        DigestError: 금칙어가 하나라도 있을 때.
    """
    hits = banned_hits(body)
    if hits:
        raise DigestError(f"{where} 본문에 금칙어 {hits} — 만들지 않는다. 섹터 이름이면 사람이 확인하라")


# ─────────────────────────────────────────────────────────── 카드

def _e(x: Any) -> str:
    """HTML 이스케이프(따옴표 포함).

    Args:
        x: 적을 값(문자열로 바꾼다).

    Returns:
        이스케이프한 문자열.
    """
    return html.escape(str(x), quote=True)


def _sign(v: float | None) -> str:
    """금액 부호를 CSS 클래스 이름으로 바꾼다.

    Args:
        v: 금액(억원). 없거나 0 이면 ``flat``.

    Returns:
        ``buy``·``sell``·``flat`` 중 하나.
    """
    return "flat" if not v else ("buy" if v > 0 else "sell")


def gap_note(F: dict) -> "str | None":
    """금액 경고의 뜻 — 글·카드 공통. 표지만 있으면 '분봉 밖' 이 무엇이고 네이버 값이 무엇인지 글 안에서 알 수 없다.

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        뜻 풀이 문장. 경고가 없으면 ``None``.
    """
    naver = any(g["label"].startswith("네이버") for g in F["approx_gap"])
    parts = []
    if F["blocks"]:
        parts.append("분봉 밖 거래 = 거래량 50% 이상이 분봉 밖·금액이 시장의 1% 이상(시간외 대량매매는 추정). "
                     "시장 합계와 네이버 시장값의 차이가 정의 차이일 수 있다는 표지이고 까닭은 미확인이다.")
    if naver or F["blocks"]:
        parts.append("네이버 시장값은 KRX 원표와 대조하지 못했다.")
    return " ".join(parts) or None


def status_note(F: dict) -> "str | None":
    """값의 지위 한 줄 — 잠정이면 바뀔 수 있다는 말과 최근 수정 폭, 확정이면 잠정→확정에서 바뀐 칸 수. 카드 어느 판에도 남는다.

    Args:
        F: :func:`collect` 의 사실.

    Returns:
        지위 한 줄. 마감 값인데 확정 비교가 없으면(창 밖 재구성) ``None``.
    """
    if not F["closed"]:
        rl = revision_line(F)
        return "잠정치다 — 다음 거래일 새벽 확정치로 바뀔 수 있다." + (f" {rl}." if rl else "")
    fd = F["final_diff"]
    if fd is None:
        return None
    return (f"잠정→확정 비교 없음: {fd['reason']}" if fd["reason"] else
            f"잠정→확정 변경: {fd['n_changed']:,}칸 / {fd['n_cells']:,}칸(±{fd['tol']}억 초과)")


def card_html(F: dict, extreme_cap: "int | None" = CARD_LADDER[0][0], streak: str = CARD_LADDER[0][1],
              rank_n: int = CARD_LADDER[0][2], with_change: bool = CARD_LADDER[0][3]) -> str:
    """카드 HTML — 값은 여기서 박아 넣는다(스크립트 없음). 템플릿의 ``__KEY__`` 를 다 채워야 한다.

    ``extreme_cap`` None = 극단·부호 바뀜 칸을 뺀다, ``rank_n`` 0 = 섹터 상·하위 칸을 뺀다, 1 이하면 거래대금 집중 줄도
    뺀다(:data:`CARD_LADDER`).

    Args:
        F: :func:`collect` 의 사실.
        extreme_cap: 극단·부호 바뀜 목록 개수. ``None`` 이면 그 칸을 뺀다.
        streak: 연속 줄 꼴(``full``·``nosector``·``none``).
        rank_n: 섹터 상·하위 개수. 0 이면 섹터 칸을 뺀다.
        with_change: 20일 상위 변동 줄을 넣을지.

    Returns:
        템플릿을 다 채운 카드 HTML.

    Raises:
        DigestError: 템플릿에 못 채운 ``__KEY__`` 가 남았을 때.
    """
    vmax = max((abs(n["v"]) for n in F["net"] if n["v"] is not None), default=0.0) or 1.0
    net_rows = []
    for n in F["net"]:
        v = n["v"]
        w = 0.0 if v is None else abs(v) / vmax * 50.0
        side = "left:50%" if (v or 0) >= 0 else f"left:{50.0 - w:.2f}%"
        net_rows.append(
            f'<div class="net-row"><span class="net-ko">{_e(n["ko"])}</span>'
            f'<span class="net-track"><span class="zero"></span>'
            f'<span class="bar {_sign(v)}" style="{side};width:{w:.2f}%"></span></span>'
            f'<span class="net-v">{_e(amt(v))}</span><span class="net-p">{_e(pct_tag(n["pct"]))}</span></div>')
    ret_rows = []
    for r in F["returns"]:
        ret_rows.append(
            f'<tr><th>{_e(r["market"])}</th><td>{_e(r["index_name"] or "지수 없음")}</td>'
            f'<td class="num">{_e(ret_str(r["index"]["1"]))}</td><td class="num">{_e(ret_str(r["index"]["20"]))}</td>'
            f'<td class="num">{_e(ret_str(r["basket"]["1"]))}</td><td class="num">{_e(ret_str(r["basket"]["20"]))}</td></tr>')
    dl = detail_line(F)
    detail_row = f'<p class="detail">{_e(dl)}</p>' if dl else ""
    summary = "".join(f"<li><b>{_e(h)}</b>{_e(t)}</li>" for h, t in (F.get("summary_items") or [])[:CARD_SUMMARY_N])
    sum_sec = (f'<section class="sum"><h2>한눈에 · {_e(F["market"])}<small>센 값이다(점수·판정 없음) · 웹 수치표 \'오늘 한 장\'과 같은 문장</small></h2>'
               f'<ul class="sum">{summary}</ul><p class="notsaid"><b>이 요약이 말하지 않는 것</b> — {_e(NOT_SAID_SHORT)}</p></section>'
               if summary else "")

    sector_sec = ""
    if rank_n:
        cols = []
        for s in F["sectors"]:
            def li(rows: list[list[Any]]) -> str:
                """섹터 상·하위 목록의 ``<li>`` 들.

                Args:
                    rows: ``[섹터, 금액(억원), 1년 %ile]`` 목록.

                Returns:
                    이은 ``<li>`` HTML. 비면 `없음` 한 줄.
                """
                return "".join(
                    f'<li><i class="dot {_sign(v)}"></i><span class="sn">{_e(n)}</span>'
                    f'<span class="sv">{_e(amt(v))}</span><span class="sp">{_e(pct_tag(p))}</span></li>'
                    for n, v, p in rows) or "<li>없음</li>"
            tag = '<em class="dom">최대 순매매 주체</em>' if s["dominant"] else ""
            cols.append(f'<div class="col"><h3>{_e(s["ko"])}{tag}</h3><h4>상위 {rank_n}</h4><ol>{li(s["top"][:rank_n])}</ol>'
                        f'<h4>하위 {rank_n}</h4><ol>{li(s["bottom"][:rank_n])}</ol></div>')
        sector_sec = f'<section><h2>오늘 섹터 순매수[억(1년%ile)]</h2><div class="cols">{"".join(cols)}</div></section>'

    ext_sec = ""
    if extreme_cap is not None:
        ext = []
        for s in F["sectors"]:
            hi = _capped([_ext_item(t) for t in s["hi"]], extreme_cap)
            lo = _capped([_ext_item(t) for t in s["lo"]], extreme_cap)
            ext.append(f'<li><b>{_e(s["ko"])}</b> 상단: {_e(hi)} <span class="sep">/</span> 하단: {_e(lo)}</li>')
        if F["prev_date"]:
            ext.append(f'<li class="fh">{_e(flip_head(F))}</li>')
            for s in F["sectors"]:
                ext.append(f'<li><b>{_e(s["ko"])}</b> {_e(_capped(_flip_items(s), extreme_cap))}</li>')
        ext_sec = (f'<section><h2>1년%ile 상단(≥{F["pct_hi"]})·하단(≤{F["pct_lo"]})<small>오늘 값이 1년 일별 분포의 어디인가 · '
                   f'신규·N일째 = 그 극단에 며칠째</small></h2><ul class="facts">{"".join(ext)}</ul></section>')

    chg_sec = ""
    if with_change:
        C = F["change"]
        if C["prev_date"]:
            chg_head = f'{C["window"]}일 순매수 상위{C["top_n"]} 변동 · {C["window"]}일 누적 기준 · {C["prev_date"][5:]} 리포트 대비'
            chg = "".join(f'<li><b>{_e(a["ko"])}</b> {_e(change_phrase(a, C["top_n"]))}</li>' for a in C["actors"])
        else:
            chg_head = f'{C["window"]}일 순매수 상위{C["top_n"]} 변동 · {C["window"]}일 누적 기준'
            chg = f"<li>비교 없음 — {_e(C['reason'])}</li>"
        chg_sec = f'<section><h2>{_e(chg_head)}</h2><ul class="facts">{chg}</ul></section>'

    # 값의 지위와 경고는 어느 판에도 남는다 — 크기가 정해져 있다(경고는 시장마다 한 줄, 뜻 풀이는 고정 글).
    notes = []
    st = status_note(F)
    if st:
        notes.append(f'<p class="status">{_e(st)}</p>')
    warns = [f"⚠ 분봉 밖 거래 큼({b['market']}): {' · '.join(b['names'])}" for b in F["blocks"]]
    warns += [f"⚠ {g['label']} {g['market']} {rhu(g['pct'], 1):.1f}%" for g in F["approx_gap"]]
    if warns:
        notes.append('<p class="warns">' + "".join(f'<span class="chip warn">{_e(w)}</span>' for w in warns) + "</p>")
    gn = gap_note(F)
    if gn:
        notes.append(f"<p>{_e(gn)}</p>")
    if rank_n >= 2:                 # 섹터 상·하위가 하나로 줄면 집중 줄도 뺀다(두 줄 남짓 — 섹터 칸을 하나라도 남기려고)
        notes += [f"<p>{_e(ln)}</p>" for ln in conc_lines(F)]
    sl = None if streak == "none" else streak_line(F, with_sector=streak == "full")
    if sl:
        notes.append(f"<p>{_e(sl)}</p>")
    fill = {
        "CARD_W": str(CARD_W), "CARD_H": str(CARD_H),
        "DATE": _e(day_label(F["asof"])), "STATUS": _e(F["status"]),
        "STATUS_CLASS": "final" if F["final"] else "prov",
        "MARKET": _e(F["market"]), "NET_ROWS": "".join(net_rows) + detail_row,
        "BASIS": _e(F["basis"]), "RET_LABEL": _e(F["ret_label_short"]),
        "RET_ROWS": "".join(ret_rows), "SUMMARY_SEC": sum_sec, "SECTOR_SEC": sector_sec,
        "EXTREMES_SEC": ext_sec, "CHANGE_SEC": chg_sec, "NOTES": "".join(notes),
        "DISCLAIMER": _e(DISCLAIMER), "SOURCE": _e(SOURCE),
    }
    out = TEMPLATE.read_text("utf-8")
    for k, v in fill.items():
        out = out.replace(f"__{k}__", v)
    left = re.findall(r"__[A-Z_]+__", out)
    if left:
        raise DigestError(f"카드 템플릿에 못 채운 자리 {sorted(set(left))}")
    return out


def rung_label(rung: tuple) -> str:
    """판 하나를 사람 말로 — 줄여 다시 찍을 때 stderr 에 적는다.

    Args:
        rung: :data:`CARD_LADDER` 의 한 판 ``(극단 개수, 연속 줄 꼴, 상·하위 개수, 변동 줄)``.

    Returns:
        판 설명 문자열.
    """
    cap, st, rn, ch = rung
    return (("극단 칸 없음" if cap is None else f"극단 목록 {cap}개") + f"·연속 줄 {st}·"
            + (f"상하위 {rn}" if rn else "섹터 칸 없음") + ("" if ch else "·변동 줄 없음"))


def card_visible_text(page: str) -> str:
    """카드에서 사람이 읽는 글 — 스타일·태그를 지우고 고정 꼬리를 뺀다(금칙어 검사용).

    Args:
        page: 카드 HTML.

    Returns:
        태그를 지운 보이는 글.
    """
    t = re.sub(r"<style.*?</style>|<!--.*?-->", " ", page, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    for fixed in (DISCLAIMER, SOURCE):
        t = t.replace(fixed, " ")
    return t


def _cached_chromium() -> "str | None":
    """Playwright 판이 기대하는 브라우저가 없을 때 — 이미 받아 둔 Chromium 중 가장 새 것.

    Returns:
        Chromium 실행 파일 경로. 받아 둔 것이 없으면 ``None``.
    """
    root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.expanduser("~/.cache/ms-playwright")
    found = sorted(glob.glob(os.path.join(root, "chromium-*", "chrome-linux*", "chrome")),
                   key=lambda p: int(re.search(r"chromium-(\d+)", p).group(1)))
    return found[-1] if found else None


#: 브라우저 단계마다의 상한(ms). 배치 쪽 상한은 daily_report.sh 의 ``timeout`` 이 따로 건다.
RENDER_TIMEOUT_MS = 30_000
#: 글꼴 로딩 대기 — 5초가 지나면 있는 글꼴로 찍는다(넘침 검사가 그 결과를 다시 본다).
FONTS_READY_JS = "Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 5000))]).then(() => true)"

#: 카드 안 모든 요소의 (오른쪽 끝, 아래 끝) 최댓값 — 넘침 검사. body 의 안쪽 여백까지 포함해 잰다.
CONTENT_EXTENT_JS = """() => {
  const pb = parseFloat(getComputedStyle(document.body).paddingBottom) || 0;
  let r = 0, b = 0;
  for (const el of document.body.querySelectorAll('*')) {
    const q = el.getBoundingClientRect();
    if (q.width === 0 && q.height === 0) continue;
    r = Math.max(r, q.right); b = Math.max(b, q.bottom);
  }
  return [r, b + pb];
}"""


def check_extent(sw: float, sh: float) -> None:
    """내용 상자 끝(:data:`CONTENT_EXTENT_JS`)이 카드 밖이면 :class:`CardOverflow` — 찍지 않는다.

    Args:
        sw: 내용의 오른쪽 끝(px).
        sh: 내용의 아래 끝(px, body 아래 여백 포함).

    Raises:
        CardOverflow: 내용이 :data:`CARD_W` × :data:`CARD_H` 를 넘칠 때.
    """
    if sh > CARD_H or sw > CARD_W:
        raise CardOverflow(f"카드 내용이 {sw:.0f}×{sh:.0f}px 로 {CARD_W}×{CARD_H} 를 넘친다 — 잘린 카드를 찍지 않는다")


def render_png(html_path: Path, png_path: Path) -> None:
    """카드를 찍는다. 내용이 카드 높이를 넘치면(잘린 채 찍히면) :class:`DigestError`.

    네트워크를 쓰지 않는다 — 카드는 외부 자원이 없고(글꼴은 시스템 것), 브라우저를 받지도 않는다.

    Args:
        html_path: 찍을 카드 HTML 파일.
        png_path: PNG 를 쓸 경로.

    Raises:
        ImportError: Playwright 가 없을 때(부른 쪽이 건너뛴다).
        CardOverflow: 내용이 카드 크기를 넘칠 때.
        DigestError: Chromium 을 띄우지 못했을 때.
    """
    from playwright.sync_api import sync_playwright      # 없으면 ImportError — 부른 쪽이 건너뛴다

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(timeout=RENDER_TIMEOUT_MS)
        except Exception as e:                          # 판이 맞는 브라우저가 없다
            exe = _cached_chromium()
            if not exe:
                raise DigestError(f"Chromium 을 못 띄웠다: {type(e).__name__}") from e
            browser = p.chromium.launch(executable_path=exe, timeout=RENDER_TIMEOUT_MS)
        try:
            page = browser.new_page(viewport={"width": CARD_W, "height": CARD_H}, device_scale_factor=1)
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith("file:") else r.abort())
            page.set_default_timeout(RENDER_TIMEOUT_MS)
            page.goto(html_path.resolve().as_uri(), wait_until="load", timeout=RENDER_TIMEOUT_MS)
            # 글꼴 대기는 상한을 둔다 — fonts.ready 가 안 풀리는 환경에서 배치가 멈추면 안 된다.
            page.evaluate(FONTS_READY_JS)
            # scrollHeight 는 못 쓴다 — 카드가 html·body 를 고정 크기·overflow:hidden 으로 묶어 늘 카드 높이를
            # 돌려준다(꼬리 면책 문구가 잘린 카드가 이 검사를 통과했다). 요소마다 실제 상자 끝을 잰다.
            check_extent(*page.evaluate(CONTENT_EXTENT_JS))
            page.screenshot(path=str(png_path), clip={"x": 0, "y": 0, "width": CARD_W, "height": CARD_H},
                            timeout=RENDER_TIMEOUT_MS)
        finally:
            browser.close()


# ─────────────────────────────────────────────────────────── 실행

OUTPUTS = ("digest.md", "digest.json", "digest_card.html", "digest.png")


def build(P: dict) -> tuple[dict, str, list[str]]:
    """(사실, 글, 카드 HTML 판들) — 금칙어·길이·꼬리를 다 통과해야 돌려준다. 파일은 쓰지 않는다.

    카드 판은 극단 목록 길이·연속 줄 꼴만 다르다(:data:`CARD_LADDER`). 다 미리 검사해 둔다 — 찍다가 넘쳐
    줄인 판이 검사 없이 나가지 않게.

    Args:
        P: 리포트 ``payload.json`` 을 읽은 딕셔너리.

    Returns:
        ``(사실, 글 전문, 카드 HTML 판 목록)`` — 판은 :data:`CARD_LADDER` 순서다.

    Raises:
        DigestError: 사실이 모자라거나, 길이가 넘치거나, 금칙어가 있거나, 꼬리가 빠졌을 때.
    """
    F = collect(P)
    body, text = compose(F)
    check_compliance(body, "digest.md")
    if not text.endswith(FOOTER + "\n"):
        raise DigestError("고정 꼬리(면책·자료 출처)가 글 끝에 없다")
    pages = [card_html(F, *rung) for rung in CARD_LADDER]
    for page in pages:
        check_compliance(card_visible_text(page), "digest_card.html")
        if DISCLAIMER not in html.unescape(page):
            raise DigestError("카드에 면책 문구가 없다")
    F["text_chars"] = len(text)
    F["disclaimer"], F["source"] = DISCLAIMER, SOURCE
    return F, text, pages


def published_folder(out: Path) -> "str | None":
    """``out`` 이 게시된 기준일 폴더(``<YYYY-MM-DD>`` 이름)이거나 그 안이면 그 폴더 이름. ``latest`` 링크도 푼다.

    ``trust_page.in_published_folder`` 와 같은 규칙이다 — 그 폴더는 배치가 통째로 바꿔 끼우는 단위라 파일 하나를 고쳐
    쓰면 ``VERIFY_DIGEST.txt``·원장과 어긋난다. 예전엔 ``--out`` 이 없을 때 ``--dir`` 이름만 봐서 ``--out reports/latest`` 가
    게시본의 다이제스트를 고쳐 쓰고, 실패하면 지웠다(#128). 배치의 짓는 폴더(``<기준일>.building.<pid>``)는 이 꼴이 아니다.

    Args:
        out: 산출물을 쓸 폴더.

    Returns:
        걸린 기준일 폴더 이름, 아니면 None.
    """
    p = out.resolve()
    for part in (p, *p.parents):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part.name):
            return part.name
    return None


def main(argv: "list[str] | None" = None) -> int:
    """CLI — 리포트 폴더에서 다이제스트(md·json·카드 html·png)를 만든다.

    Args:
        argv: 명령줄 인자. ``None`` 이면 ``sys.argv[1:]`` 이다.

    Returns:
        종료 코드 — 0 성공, 1 만들지 않음(또는 ``--png require`` 실패), 2 게시된 폴더에 쓰려 했을 때.

    Raises:
        SystemExit: 인자가 잘못됐을 때(``argparse`` 가 낸다).
    """
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", required=True, help="리포트 폴더(payload.json 이 있는 곳)")
    ap.add_argument("--out", help="산출물을 쓸 폴더(기본 --dir). 읽기 전용 리포트에서 밖으로 쓸 때")
    ap.add_argument("--png", choices=("auto", "require", "skip"), default="auto",
                    help="auto = Playwright 가 없으면 건너뜀 · require = 못 찍으면 실패 · skip")
    ap.add_argument("--allow-unverified", action="store_true",
                    help="VERIFY_FAILED.txt 가 있는 폴더에서도 만든다(기본은 거부)")
    a = ap.parse_args(argv)
    d = Path(a.dir)
    out = Path(a.out) if a.out else d
    pub = published_folder(out)
    if pub:
        print(f"[digest] 게시된 폴더({pub})에는 쓰지 않는다 — --out 으로 밖에 쓰거나, "
              "그 기준일을 다시 만들어라(배치는 짓는 폴더 안에서 만든다)", file=sys.stderr)
        return 2

    def clear() -> None:
        """출력 폴더의 옛 다이제스트 산출물(:data:`OUTPUTS`)을 지운다."""
        for n in OUTPUTS:
            (out / n).unlink(missing_ok=True)

    try:
        if (d / "VERIFY_FAILED.txt").exists() and not a.allow_unverified:
            raise DigestError("자기 검증에 걸린 리포트다(VERIFY_FAILED.txt) — 다이제스트를 만들지 않는다")
        with open(d / "payload.json", encoding="utf-8") as f:
            P = json.load(f)
        F, text, pages = build(P)
    except (DigestError, OSError, ValueError) as e:
        clear()                    # 옛 다이제스트가 오늘 것처럼 남지 않게
        print(f"[digest] 만들지 않았다 — {e}", file=sys.stderr)
        return 1

    out.mkdir(parents=True, exist_ok=True)
    clear()
    (out / "digest.md").write_text(text, encoding="utf-8")
    (out / "digest_card.html").write_text(pages[0], encoding="utf-8")
    png = "건너뜀"
    if a.png != "skip":
        try:
            for i, page in enumerate(pages):
                (out / "digest_card.html").write_text(page, encoding="utf-8")
                try:
                    render_png(out / "digest_card.html", out / "digest.png")
                    break
                except CardOverflow as e:
                    if i == len(pages) - 1:
                        raise
                    print(f"[digest] {e} — {rung_label(CARD_LADDER[i + 1])} 으로 줄여 다시 찍는다", file=sys.stderr)
            png = "digest.png"
        except ImportError:
            if a.png == "require":
                print("[digest] Playwright 가 없다 — uv run --with playwright 로 돌려라", file=sys.stderr)
                clear()
                return 1
            png = "건너뜀(Playwright 없음)"
        except Exception as e:     # 카드만 못 찍었다 — 글·사실은 남긴다(require 면 실패)
            (out / "digest.png").unlink(missing_ok=True)
            print(f"[digest] 카드를 못 찍었다 — {type(e).__name__}: {e}", file=sys.stderr)
            if a.png == "require":
                clear()
                return 1
            png = "실패"
    F["png"] = png if png == "digest.png" else None
    (out / "digest.json").write_text(json.dumps(F, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"[digest] {out}: digest.md {F['text_chars']}자 · digest.json · 카드 {png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

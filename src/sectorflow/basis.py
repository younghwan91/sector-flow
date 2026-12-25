"""자료 범위 표지 — 이 리포트의 숫자가 **어느 거래소 체결**인가. 화면(TUI 도움말)과 웹(두 페이지 notes)이 이 한 곳을 쓴다.

근거(2026-11-08 실측, 읽기 전용)는 ``docs/formulas.md`` §1.0. 요약: 수급·일봉·조정 일봉은 키움 TR 을 접미사 없는
6자리 코드로 부른다(키움 규약: KRX ``005930`` · NXT ``005930_NX`` · 통합 SOR ``005930_AL``). 그래서 넥스트레이드
체결은 어디에도 없다 — NXT 가 섞였다면 2025-03 개장·확대 뒤 Σ``daily_bars.trade_value`` ÷ KRX 종합지수 거래대금
비가 계단처럼 올라야 하는데 2024-09~2026-11 내내 평평하다(코스닥 0.994~1.000, 거래소 0.960~0.975).
"""
from __future__ import annotations

import math
from typing import Any

#: 화면·웹에 그대로 나가는 한 줄. 바꾸면 TUI 도움말·웹 두 페이지가 같이 바뀐다(``tests/test_data_basis.py``).
DATA_BASIS = "자료 범위: KRX 단독(수급·거래량·종가) — 넥스트레이드(NXT) 체결 제외"

#: KRX+NXT 통합 수급(토스증권 어댑터, ``sectorflow.collect.brokers.toss``)으로 지은 BYO 지도의 표지 — :data:`DATA_BASIS` 대신.
#: KRX 단독 숫자와 같은 날 다르다. 한 sqlite 에 섞지 않는다(수집기가 거부한다).
DATA_BASIS_INTEGRATED = "자료 범위: KRX+넥스트레이드(NXT) 통합(수급) — KRX 단독 리포트와 숫자가 다르다, 외국인은 등록외국인만"
DATA_BASIS_INTEGRATED_SHORT = "자료 범위: KRX+NXT 통합"

#: 웹 템플릿의 자리표시 — ``sector_flow.py``·``sector_numbers.py`` 가 ``__DATA__`` 와 같이 갈아 끼운다.
BASIS_SLOT = "__BASIS__"

#: 첫 화면(TUI '오늘의 수급')과 웹 '오늘' 패널 머리에 붙는 짧은 표지 — 도움말·notes 까지 안 내려가도 보이게
#: (2026-11-08 리뷰 3차 D1-m5). 뜻은 :data:`DATA_BASIS` 와 같다.
DATA_BASIS_SHORT = "자료 범위: KRX 단독·NXT 제외"
#: 수치표 템플릿의 짧은 표지 자리표시 — ``sector_numbers.py`` 가 갈아 끼운다.
BASIS_SHORT_SLOT = "__BASIS_SHORT__"

#: TUI 도움말 끝에 붙는 절(``sw-flow``·``sw-ledger`` 공통). 폭 80 에서 안 잘리게 짧게 끊는다.
BASIS_HELP = [
    ("", ""),
    ("", "── 자료 범위 ──"),
    ("", "· " + DATA_BASIS),
    ("", "  키움 KRX 코드(접미사 없음) 응답이라 시장 전체 체결이 아니라 KRX 몫이다."),
    ("", "  2026-09-14~ 종가·거래량은 KRX 애프터마켓(~20:00) 포함 — NXT 가 아니다."),
]

#: 합성 데모(``sw-flow --demo``)의 상시 표지 — TUI 제목 줄 맨 앞과 웹 두 장 맨 위. 짧은 쪽이 제목 줄, 긴 쪽이 웹 띠다.
DEMO_MARK = "[합성 데모]"
DEMO_NOTICE = "합성 데모 — 난수로 만든 가짜 숫자·가짜 이름이다. 실제 시장·종목과 무관하다."

# ── 값 표시 규칙 — TUI·다이제스트가 같은 글자를 내도록 이 한 곳에 둔다(``flow_view`` 를 부르지 않는 다이제스트도 쓴다).

def rhu(v: float, nd: int = 0) -> float:
    """반올림 — 0.5 는 0 에서 먼 쪽으로. **웹 JS 의 ``RHU`` 와 같은 IEEE 연산**이다.

    파이썬 ``f"{x:.0f}"`` 는 은행가 반올림(96.5 → 96)이고 JS ``Math.round`` 는 위로(97)라, 같은 칸이
    화면 96 · 웹 97 로 갈렸다(2026-11-08 리뷰 M6). ``f"{x:+.2f}"`` 도 이진 표현을 따라 −26.415 를 −26.41 로 적어
    다이제스트만 TUI·웹(−26.42)과 달랐다. 두 언어에서 똑같이 ``floor(|v|·10ⁿ + 0.5 + 1e-6)`` 를 한다 —
    ``1e-6`` 은 1.005×100 = 100.4999… 같은 이진 잔차를 십진 의도(올림)로 되돌린다. 1e-9 로는 모자랐다: 파이썬 3.12+ 의
    ``sum`` 은 보정 합이고 JS 의 ``s+=`` 는 아니라 수백만 억의 합이 1e-8 쯤 갈리고, 딱 .5 인 합이 양쪽에서 다르게 올라
    멀쩡한 리포트가 W 층에서 막혔다(2026-12-14 거래대금 4,518,072 vs 4,518,073). 금액은 0.01 단위라 .5 에 이만큼
    가까운 다른 값은 없다.

    Args:
        v: 반올림할 값.
        nd: 소수 자릿수.

    Returns:
        ``nd`` 자리로 반올림한 값(부호는 ``v`` 를 따른다).
    """
    m = 10 ** nd
    q = math.floor(abs(v) * m + 0.5 + 1e-6) / m
    return q if v >= 0 else -q


#: 1년 %ile 극단 문턱(포함) — 위 ≥95 · 아래 ≤5. 화면·웹·다이제스트·요약·잠정→확정 들고 남이 모두 이 한 쌍과
#: :func:`pct_side` 를 쓴다(웹 JS 는 ``PCT_HI``·``PCT_LO``·``extSide`` 사본 — 검증기 W·T·X 층이 맞춘다).
PCT_HI, PCT_LO = 95, 5

# ── 생산자·수치표·요약이 같이 쓰는 길이·문턱 — 한 값을 여러 모듈이 따로 적던 것을 여기 하나로 모은다.
# 검증기(``scripts/verify_report.py`` 의 ``VT_LOOKBACK``·``A3_*``)는 일부러 import 하지 않는 독립 사본이고, 화면
# (``flow_view.THIN_MIN``)·웹 템플릿(``const THIN_MIN``)은 스크린샷 감시 경로라 사본으로 둔다 — ``tests/test_settings.py`` 가 대조한다.

#: 페이로드가 싣는 거래일 수 기본(≈1년) — ``sector_flow.py``·``sector_numbers.py`` ``--days``, BYO 지도. 셸 기본
#: ``KR_QUANT_REPORT_DAYS:-260``(``scripts/daily_report.sh``)과 같다.
REPORT_DAYS = 260
#: 1년 %ile 의 되돌아보기(거래일, 오늘 포함) — 페이로드 ``today``(``sector_flow.TODAY_LOOKBACK``)와 수치표
#: ``1년[%ile]``(``sector_numbers.PCT_LOOKBACK``)가 같은 길이를 쓴다.
LOOKBACK_DAYS = 260
#: 얇은 섹터 문턱 — 종목 수가 이보다 적으면 한두 종목이 섹터 값을 정한다. 수치표 ``MIN_NAMES``·연속
#: ``STREAK_MIN_MEMBERS``·요약 ``MIN_MEMBERS`` 가 이 값이다.
THIN_MIN_MEMBERS = 10


def pct_int(p: float) -> int:
    """1년 %ile 의 **보이는 정수** — :func:`rhu`(0.5 는 위로). 화면·웹·글이 적는 바로 그 숫자다.

    Args:
        p: 1년 %ile(0~100).

    Returns:
        화면에 적는 정수 %ile.
    """
    return int(rhu(p))


def pct_side(p: "float | None") -> "str | None":
    """1년 %ile 이 극단인가 — 보이는 정수(:func:`pct_int`)가 ≥:data:`PCT_HI` 면 ``"hi"``, ≤:data:`PCT_LO` 면 ``"lo"``.

    ``p`` 는 페이로드에 실린 값(소수 1자리)이다 — 날값을 넘기려면 먼저 ``round(p, 1)``(페이로드와 같은 반올림).
    **판정은 보이는 정수로 한다**(``docs/formulas.md`` §오늘 한 장 '극단 문턱'). 날값으로 가르면 94.8 이 화면·글에
    "95" 로 적히는데 '≥95' 목록에서는 빠진다 — 2026-11-18 다이제스트는 출판/매체복제 95 를 상단에 싣고 웹·TUI 목록은
    뺐다(규칙이 둘이었다). 경계의 0.5 는 백분위 한 칸(260일 분포에서 ≈0.38)과 비슷해 날값 쪽이 더 정확하지도 않다.

    Args:
        p: 페이로드의 1년 %ile(소수 1자리). 모르면 None.

    Returns:
        ``"hi"``·``"lo"``, 극단이 아니거나 ``p`` 가 None 이면 None.
    """
    if p is None:
        return None
    q = pct_int(p)
    return "hi" if q >= PCT_HI else "lo" if q <= PCT_LO else None


#: 수익률 라벨 — 2026-09-14 부터 일별 종가가 애프터마켓(~20:00) 포함 통합값이라 확정 리포트의 수익률은
#: "전일 20:00 → 당일 20:00" 이다(정규장 15:30 종가가 아니다). KRX 지수(정규장)와 같은 날 크게 갈릴 수 있다.
RET_LABEL = "전일 20:00→당일 20:00 (애프터마켓 포함 통합 종가)"
RET_LABEL_SHORT = "~20시 통합종가"
#: 잠정 리포트(18:10)의 마지막 날은 **수집 시각**(~16:00~18:10) 스냅숏이다 — 애프터마켓은 20:00 까지 돈다
#: (quant-airflow CLAUDE.md §3). 확정 때 바뀐다(실측 11-05 거래소 기관 +8,855 → +9,658억).
RET_LABEL_PROV = "전일 20:00→당일 수집 시각 (애프터마켓 진행 중)"
RET_LABEL_PROV_SHORT = "~수집시각 잠정"


def ret_label(d: dict[str, Any], short: bool = False) -> str:
    """이 리포트의 수익률 라벨 — 마감 값이면 ~20:00, 아니면(잠정·장중) 수집 시각까지.

    마감 값 = 확정, 또는 daily_finalize 창 밖이라 확정 기록은 없지만 두 달 지난 날의 값(재구성 ``finalize_unverified``).
    그런 날을 ``final`` 만 보고 "애프터마켓 진행 중" 이라 적으면 거짓이다.

    Args:
        d: 리포트 페이로드(``final``·``finalize_unverified`` 를 본다).
        short: True 면 짧은 라벨.

    Returns:
        수익률 라벨 한 줄.
    """
    if d.get("final") or d.get("finalize_unverified"):
        return RET_LABEL_SHORT if short else RET_LABEL
    return RET_LABEL_PROV_SHORT if short else RET_LABEL_PROV


def status_label(d: dict[str, Any]) -> str:
    """값의 지위 — 마감·확정 / 마감·확정기록없음 / 마감·잠정 / 장중·미확정, 재구성이면 꼬리표. TUI·다이제스트가 같이 쓴다.

    ``final`` 은 다음날 아침 확정치로 다시 만든 리포트에만 있다. ``finalized`` 는 시계만 본다(수집 창이 지났나) —
    값이 확정됐다는 뜻이 아니다. ``rebuilt`` 은 지난 기준일을 지금 코드·확정 데이터로 다시 만든 리포트다(그날 게시본이 아니다).

    Args:
        d: 리포트 페이로드(``final``·``finalize_unverified``·``finalized``·``rebuilt`` 를 본다).

    Returns:
        지위 라벨(재구성이면 ``·재구성`` 꼬리표가 붙는다).
    """
    base = ("마감·확정" if d.get("final") else "마감·확정기록없음" if d.get("finalize_unverified")
            else "마감·잠정" if d.get("finalized") else "장중·미확정")
    return base + "·재구성" if d.get("rebuilt") else base


def truth_gap_label(kt: "dict[str, Any] | None") -> str:
    """시장값 대조 칩의 글자 — 어느 값에 댔는지 출처를 적는다. 기본 소스는 네이버이고 KRX 원표와 같은지 확인하지 못했다.

    ``source`` 는 ``scripts/krx_truth.py`` 가 싣는다(``naver``·``krx``). TUI·다이제스트가 같이 쓴다. 웹은 같은 분기를 JS 로 적는다.

    Args:
        kt: 페이로드의 시장값 대조 블록. 없으면 None.

    Returns:
        칩에 적을 글자.
    """
    return "KRX 공표치와 차이 큼" if (kt or {}).get("source") == "krx" else "네이버 시장값과 차이 큼"


#: 첫 화면·다이제스트의 면책 — 무엇을 검정했고 무엇을 안 했는가. 하루 값·1년 %ile·연속 일수는 앞날을 검정한 적이 없다
#: (검정 범위는 ``docs/validation/`` — 섹터 20·60일 수급 지표). 1년 %ile 을 "검정함 — 증거 없음" 에 묶어 적으면
#: 검정하지 않은 것을 검정했다고 말하는 셈이다.
NOT_TESTED_NOTE = "1일 값·1년 %ile·연속 일수는 앞날 검정 안 함"

#: 수급만 페이로드(``sector_flow.py --flows-only``, ``"flows_only": true``)를 받은 수치표·TUI 가 끝내며 적는 말 —
#: 지도 전용 수집(ka10099·ka10059)에는 일봉·주식수가 없어 수익률·시총 칸을 지을 수 없다. 조용히 빈 표를 내지 않는다.
FLOWS_ONLY_NOTICE = ("수익률 없음(지도 전용 수집) — 이 폴더는 수급만이라 수치표·터미널 화면을 짓지 않는다. "
                     "map.html 을 연다. 수익률까지 보려면 sector-flow-collect backfill 을 --map-only 없이 받고 "
                     "sector-flow-payload·sector-flow-numbers 로 리포트를 짓는다(docs/byo/quickstart.md 5).")


# ── BYO 증권사·섹터 출처 표지 ───────────────────────────────────────────────
#: 어댑터 이름(``sectorflow.collect.brokers.BROKERS``·수급 행 ``source``) → 화면 이름.
BROKER_LABEL = {"kiwoom": "키움", "kis": "한국투자", "ls": "LS증권", "toss": "토스증권", "db": "DB증권", "nh": "NH투자증권"}
#: 사용자 섹터 표의 출처 머리(``sectorflow.collect.write.CSV_SOURCE`` 와 같다 — 이 모듈은 수집기를 import 하지 않는다).
CSV_SECTOR_SOURCE = "csv:"


def _sector_source_name(src: str) -> str:
    """섹터 출처 키(``csv:…``·어댑터 이름) → 화면 이름.

    Args:
        src: 섹터 출처 키.

    Returns:
        화면에 적을 출처 이름. 빈 키면 ``"출처 미기록"``.
    """
    if src.startswith(CSV_SECTOR_SOURCE):
        return f"사용자 표({src[len(CSV_SECTOR_SOURCE):]})"
    if src == "kiwoom":
        return "키움 업종명"
    if src in BROKER_LABEL:
        return f"{BROKER_LABEL[src]} 업종"
    return src or "출처 미기록"


def sector_source_label(counts: "dict[str, int] | None") -> "str | None":
    """BYO 수급만 페이로드의 ``sector_source``(출처 → 종목 수) → 지도 머리의 한 줄. 출처 기록이 없으면(배치) ``None``.

    출처가 둘 이상이면 종목 수를 붙인다 — 분류 체계가 섞였다는 뜻이라 숨기지 않는다.

    Args:
        counts: 섹터 출처 → 종목 수. 없으면 None.

    Returns:
        지도 머리의 한 줄. ``counts`` 가 비었으면 None.
    """
    if not counts:
        return None
    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(items) == 1:
        return "섹터: " + _sector_source_name(items[0][0])
    return "섹터: " + " · ".join(f"{_sector_source_name(s)} {n:,}종목" for s, n in items) + " (분류 체계 섞임)"

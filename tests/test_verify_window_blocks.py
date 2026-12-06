"""리포트 자기 검증 D 층 ④ — "창이 다르면 값도 다른가" 가 실제로 견주는가(AUDIT_MASTER H-3).

예전 판은 블록 키(``"<창>|<시장>"``)를 글자 순으로 늘어놓고 이웃끼리만 견줬다. 창마다 시장이 셋이라 이웃한 두 키는
늘 시장이 달라 비교가 한 번도 일어나지 않았다 — 창 인자가 계산에 닿지 않는 버그가 나도 늘 통과했다.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("verify_report_window", REPO / "scripts" / "verify_report.py")
VR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(VR)


def _blocks(**cols: list) -> dict:
    """``_blocks(**{"5|A": [1, 2]})`` → 블록 키마다 ``rows`` 의 ``inst`` 열."""
    return {k: {"rows": [{"inst": v} for v in vals]} for k, vals in cols.items()}


def test_same_values_in_two_windows_of_one_market_are_caught_among_three_markets():
    blocks = _blocks(**{"5|전체": [1, 2], "20|전체": [1, 2], "5|코스피": [3, 4], "20|코스피": [5, 6],
                        "5|코스닥": [7, 8], "20|코스닥": [9, 10]})
    assert VR.window_blocks_identical(blocks, 260) == ["5|전체 == 20|전체"]


def test_windows_are_ordered_by_number_not_by_text():
    blocks = _blocks(**{"120|A": [1.5], "60|A": [1.5], "5|A": [9.0]})
    assert VR.window_blocks_identical(blocks, 260) == ["60|A == 120|A"]


def test_different_values_pass():
    blocks = _blocks(**{"5|A": [1, 2], "20|A": [1, 3], "60|A": [2, 3]})
    assert VR.window_blocks_identical(blocks, 260) == []


def test_short_history_and_empty_columns_are_not_flagged():
    """자료가 큰 창보다 짧으면 두 창이 같은 날들을 센다 — 같아도 버그가 아니다. 순매수가 비었으면 견줄 것이 없다."""
    assert VR.window_blocks_identical(_blocks(**{"5|A": [1, 2], "20|A": [1, 2]}), 20) == []
    assert VR.window_blocks_identical(_blocks(**{"5|A": [None, 0], "20|A": [None, 0]}), 260) == []
    assert VR.window_blocks_identical({}, 260) == []

"""KRX 휴장 달력(``scripts/krx_calendar.py``)의 가장자리 — 거꾸로·한 날 구간, 해 넘김, ``date`` 객체, 틀린 형.

달력은 순수 표라 바깥 I/O 가 없다(파일·네트워크 실패 경우는 해당 없음).
"""
from __future__ import annotations

import importlib.util
from datetime import date, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("krx_calendar_edge", REPO / "scripts" / "krx_calendar.py")
kc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kc)


def test_trading_days_on_degenerate_ranges():
    assert kc.trading_days("2026-11-06", "2026-11-05") == ([], [])              # 거꾸로 된 구간
    assert kc.trading_days("2026-11-06", "2026-11-06") == (["2026-11-06"], [])  # 한 날 — 양 끝 포함
    assert kc.trading_days("2026-10-09", "2026-10-09") == ([], [])              # 한 날이 휴장
    assert kc.trading_days("2029-01-06", "2029-01-07") == ([], [])              # 달력 밖이어도 주말은 모르는 날이 아니다


def test_prev_trading_day_crosses_the_year_and_both_year_end_closures():
    assert kc.prev_trading_day("2027-01-04") == "2026-12-30"   # 월 → 일·토·01-01·12-31 휴장을 건넌다
    assert kc.prev_trading_day("2026-12-28") == "2026-12-24"   # 월 → 일·토·12-25 휴장을 건넌다


def test_date_objects_and_strings_agree_and_bad_input_raises():
    assert kc.is_trading_day(date(2026, 10, 9)) is False and kc.holiday_name(date(2026, 10, 9)) == "한글날"
    assert kc.prev_trading_day(date(2026, 10, 12)) == "2026-10-08"
    assert kc.trading_days(date(2026, 10, 8), "2026-10-13")[0] == ["2026-10-08", "2026-10-12", "2026-10-13"]
    assert kc.covers(date(2027, 6, 1)) and not kc.covers("2025-12-31")
    for bad in ("2026-13-01", "2026-02-30", "", "11/06/2026"):
        with pytest.raises(ValueError):
            kc.is_trading_day(bad)
    with pytest.raises(TypeError):
        kc.is_trading_day(20261106)


# mutation-exempt: xfail(strict) 감사 기록이다 — 고치면 XPASS 로 빨개져 표시를 지우게 한다
@pytest.mark.xfail(strict=True, reason="AUDIT D-01: datetime 은 date 의 하위형이라 _d 가 그대로 넘기고 "
                                       "isoformat 에 시각이 붙어 휴장을 못 찾는다 — 한글날이 거래일로 나온다")
def test_datetime_input_is_read_as_its_date():
    assert kc.is_trading_day(datetime(2026, 10, 9, 15, 0)) is False
    assert kc.prev_trading_day(datetime(2026, 10, 12, 9, 0)) == "2026-10-08"

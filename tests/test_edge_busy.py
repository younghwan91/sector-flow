"""운영 창(``sectorflow.collect.busy``)의 가장자리 — 시작 포함·끝 미포함·24:00·시간대·잘못된 설정·파일 없음·매 요청 시계.

창을 놓치면 같은 앱키로 따로 로그인해 운영 수집기의 토큰을 죽인다(8005). 그래서 경계와 설정 오류는 조용히 넘기면 안 된다.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sectorflow.collect import busy
from sectorflow.collect.kiwoom import BusyWindow


def _toml(tmp_path, body):
    f = tmp_path / "busy.toml"
    f.write_text(body, encoding="utf-8")
    return f


def _kst(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=busy.KST)


def test_start_is_inclusive_and_end_exclusive(tmp_path):
    w = busy.load(_toml(tmp_path, '[[window]]\ndays=["mon"]\nstart="06:25"\nend="07:45"\n'))
    assert busy.active(w, _kst("2026-11-09 06:24")) is None          # 2026-11-09 는 월요일
    assert busy.active(w, _kst("2026-11-09 06:25")) is w[0]
    assert busy.active(w, _kst("2026-11-09 07:44")) is w[0]
    assert busy.active(w, _kst("2026-11-09 07:45")) is None


def test_end_of_day_24_00_is_allowed_but_not_past_it(tmp_path):
    w = busy.load(_toml(tmp_path, '[[window]]\ndays=["Sunday"]\nstart="00:00"\nend="24:00"\n'))
    assert (w[0].start, w[0].end, w[0].days) == (0, 1440, frozenset({6}))
    assert busy.active(w, _kst("2026-11-15 23:59")) is w[0]          # 일요일 끝
    assert busy.active(w, _kst("2026-11-16 00:00")) is None          # 월요일 0시
    for bad in ("24:01", "-1:00", "25:00"):
        with pytest.raises(ValueError):
            busy._minutes(bad)


@pytest.mark.parametrize("body", [
    '[[window]]\ndays=[]\nstart="06:00"\nend="07:00"\n',             # 요일 없음
    '[[window]]\ndays=["mon"]\nstart="07:00"\nend="07:00"\n',        # 길이 0
    '[[window]]\ndays=["xyz"]\nstart="06:00"\nend="07:00"\n',        # 없는 요일
    '[[window]]\ndays="mon"\nstart="06:00"\nend="07:00"\n',          # 목록이 아니라 글 — 글자마다 읽혀 요일이 아니다
    '[[window]]\ndays=["mon"]\nstart="0600"\nend="07:00"\n',         # 콜론 없음
    '[[window]]\ndays=["mon"]\nstart=630\nend="07:00"\n',            # 숫자형
    '[[window]]\ndays=["mon"]\nstart="aa:00"\nend="07:00"\n',        # 숫자 아님
])
def test_malformed_windows_are_rejected(tmp_path, body):
    with pytest.raises(ValueError):
        busy.load(_toml(tmp_path, body))


def test_aware_times_are_converted_to_kst_and_naive_times_taken_as_kst(tmp_path):
    w = busy.load(_toml(tmp_path, '[[window]]\ndays=["mon"]\nstart="12:00"\nend="13:00"\n'
                                  '[[window]]\ndays=["mon"]\nstart="00:00"\nend="02:00"\n'))
    assert busy.active(w, datetime(2026, 11, 9, 3, 30, tzinfo=timezone.utc)) is w[0]    # KST 월 12:30
    assert busy.active(w, datetime(2026, 11, 9, 12, 30, tzinfo=timezone.utc)) is None   # KST 월 21:30
    assert busy.active(w, datetime(2026, 11, 8, 16, 30, tzinfo=timezone.utc)) is w[1]   # UTC 일요일 = KST 월 01:30
    assert busy.active(w, datetime(2026, 11, 9, 12, 30)) is w[0]                        # 시간대 없음 = KST


def test_missing_or_broken_file_fails_loudly_and_empty_file_means_no_windows(tmp_path):
    """경로를 줬는데 파일이 없으면 창 없음으로 넘기지 않는다 — 넘기면 운영 창 안에서 키움을 부른다."""
    with pytest.raises(FileNotFoundError):
        busy.load(tmp_path / "nope.toml")
    with pytest.raises(ValueError):                                   # tomllib.TOMLDecodeError
        busy.load(_toml(tmp_path, "[[window]\n"))
    assert busy.load(_toml(tmp_path, "")) == [] and busy.load("") == []


def test_guard_reads_the_clock_before_every_request(tmp_path):
    """시작할 때 한 번만 보면 긴 백필이 창 안으로 걸어 들어가도 계속 부른다(옛 판의 결함)."""
    w = busy.load(_toml(tmp_path, '[[window]]\ndays=["mon"]\nstart="12:00"\nend="13:00"\nwhy="매매 봇"\n'))
    times = iter([_kst("2026-11-09 11:59"), _kst("2026-11-09 12:00")])
    guard = busy.make_guard(w, now=lambda: next(times))
    guard()
    with pytest.raises(BusyWindow, match="매매 봇"):
        guard()

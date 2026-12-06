"""조사 고르기(``sectorflow.josa``)의 가장자리 — 읽을 글자 없음·끝의 공백·문장부호·한글 음절 범위 끝·숫자 0·6·틀린 형.

순수 함수라 바깥 I/O 가 없다(파일·네트워크 실패 경우는 해당 없음).
"""
from __future__ import annotations

import pytest

from sectorflow.josa import PAIRS, josa


@pytest.mark.parametrize("word", ["", "!!", " ", "()", "—"])
def test_unreadable_word_takes_the_coda_less_form(word):
    """끝소리를 못 읽으면(빈 글·기호뿐) 다섯 쌍 모두 받침 없는 쪽을 붙인다."""
    for pair, (_with, without) in PAIRS.items():
        assert josa(word, pair) == word + without, pair


def test_trailing_spaces_and_punctuation_are_skipped():
    """끝의 공백·마침표·괄호는 소리가 없다 — 그 앞 글자의 받침으로 고른다."""
    assert josa("기관 ", "이/가") == "기관 이"
    assert josa("외국인...", "은/는") == "외국인...은"
    assert josa("개인)", "은/는") == "개인)은"


def test_hangul_block_edges():
    """한글 음절 범위의 첫 글자(가, 받침 없음)·끝 글자(힣, ㅎ 받침)와 범위 밖 자모."""
    assert josa("가", "이/가") == "가가"
    assert josa("힣", "이/가") == "힣이"
    assert josa("갈", "으로/로") == "갈로" and josa("갈", "을/를") == "갈을"
    assert josa("ㄱ", "이/가") == "ㄱ가"     # 자모 ㄱ 은 음절이 아니다 — 읽을 글자 없음


@pytest.mark.parametrize("num,want", [
    ("0", "0으로"), ("6", "6으로"), ("10", "10으로"), ("7", "7로"), ("2", "2로"), ("9", "9로"), ("1.5", "1.5로"),
])
def test_digit_readings_for_euro(num, want):
    """영(ㅇ)·육(ㄱ) 뒤는 '으로', 칠(ㄹ) 뒤와 받침 없는 이·구·오 뒤는 '로'."""
    assert josa(num, "으로/로") == want


# mutation-exempt: 형 오류는 파이썬 내장(reversed)이 낸다 — 이 모듈에 주입할 분기가 없다
def test_wrong_types_raise():
    with pytest.raises(TypeError):
        josa(None, "이/가")
    with pytest.raises(TypeError):
        josa(123, "이/가")
    with pytest.raises(KeyError):
        josa("기관", "이가")

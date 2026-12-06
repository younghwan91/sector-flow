"""섹터 덮어쓰기 표(``sectorflow.sector_override``)의 가장자리 — 빈 적용·순서·지문 길이·빈 표의 SQL.

``fingerprint`` 는 두 리포트가 같은 라벨로 셌는지 견주는 데 쓴다 — 순서만 달라도 지문이 바뀌면 비교가 괜히 꺼지고,
라벨이 바뀌었는데 지문이 같으면 다른 라벨로 센 숫자를 나란히 놓는다.
"""
from __future__ import annotations

import sqlite3

import pytest

from sectorflow import sector_override as so


def test_fingerprint_of_nothing_applied_is_none():
    assert so.fingerprint({}) == "none"
    with pytest.raises(AttributeError):          # 틀린 형 — 사전이 아니면 조용히 'none' 으로 넘기지 않는다
        so.fingerprint(None)


def test_fingerprint_ignores_insertion_order_and_is_12_hex():
    a = so.fingerprint({"024110": "금융", "323410": "금융"})
    b = so.fingerprint({"323410": "금융", "024110": "금융"})
    assert a == b and len(a) == 12 and all(c in "0123456789abcdef" for c in a)


def test_fingerprint_changes_when_a_label_or_code_changes():
    assert so.fingerprint({"024110": "금융"}) != so.fingerprint({"024110": "은행"})
    assert so.fingerprint({"024110": "금융"}) != so.fingerprint({"024111": "금융"})


def test_sector_sql_without_overrides_is_plain_coalesce(monkeypatch):
    """표가 비면 CASE 없이 '비었으면 (미분류)' 만 — WHEN 없는 CASE 는 SQL 문법 오류다."""
    monkeypatch.setattr(so, "SECTOR_OVERRIDE", {})
    sql = so.sector_sql("s.c", "s.sec")
    assert sql == "coalesce(nullif(s.sec,''),'(미분류)')"
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE s(c, sec)")
    con.executemany("INSERT INTO s VALUES (?,?)", [("024110", ""), ("1", None), ("2", "화학")])
    got = [r[0] for r in con.execute(f"SELECT {sql} FROM s ORDER BY rowid")]
    assert got == ["(미분류)", "(미분류)", "화학"]

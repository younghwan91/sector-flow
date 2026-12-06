"""BYO sqlite 기록(``sectorflow.collect.write``)의 가장자리 — Postgres 거절·판 낮추지 않기·빈 묶음·0 종가·500 경계·실행 원장·열기 실패.

DB 는 ``tmp_path`` 의 sqlite 뿐이다. kr_quant 에는 닿지 않는다(접속 함수를 막아 두고 본다).
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from sectorflow.collect import write as W


def _stock(code, sector="화학"):
    return {"code": code, "name": code, "market": "KOSPI", "sector": sector, "kind": "0", "sector_source": "kiwoom"}


def test_open_db_refuses_both_postgres_prefixes_before_connecting(monkeypatch):
    monkeypatch.setattr(W, "connect", lambda p: pytest.fail(f"접속을 시도했다: {p}"))
    for dsn in ("postgres://u@h/x", "postgresql://u@h/x"):
        with pytest.raises(ValueError, match="sqlite"):
            W.open_db(dsn)


def test_open_db_never_lowers_a_newer_schema_version(tmp_path):
    """전진 마이그레이션만 — 새 판이 쓴 파일을 옛 판이 열어도 판 번호를 되돌리지 않는다."""
    db = tmp_path / "b.db"
    con = W.open_db(db)
    con.execute("PRAGMA user_version = 9")
    con.commit()
    con.close()
    assert W.open_db(db).execute("PRAGMA user_version").fetchone()[0] == 9


# mutation-exempt: 빈 묶음 가드는 최적화다 — 빼도 executemany([]) 가 0행이라 주입으로 가를 수 없다
def test_empty_batches_write_nothing(tmp_path):
    con = W.open_db(tmp_path / "b.db")
    assert W.upsert_bars(con, []) == 0 and W.upsert_supply_demand(con, []) == 0
    assert W.upsert_index(con, []) == 0 and W.upsert_shares(con, [], "seed") == 0
    assert W.upsert_stocks(con, []) == 0 and W.stored_sectors(con, []) == {}
    assert W.import_sectors(con, {}, "x") == {"updated": 0, "unknown": []}
    assert con.execute("SELECT count(*) FROM stocks").fetchone()[0] == 0


def test_import_sectors_skips_blank_sectors_and_lists_unknown_codes_sorted(tmp_path):
    con = W.open_db(tmp_path / "b.db")
    W.upsert_stocks(con, [_stock("000001"), _stock("000002")])
    got = W.import_sectors(con, {"000002": "", "000001": "소재", "999999": "x", "000000": "y"}, "mine")
    assert got == {"updated": 1, "unknown": ["000000", "999999"]}
    rows = {r[0]: (r[1], r[2]) for r in con.execute("SELECT code, sector, sector_source FROM stocks")}
    assert rows == {"000001": ("소재", "csv:mine"), "000002": ("화학", "kiwoom")}


def test_adjusted_and_raw_skip_rows_without_a_close(tmp_path):
    con = W.open_db(tmp_path / "b.db")
    rows = [("A", "2026-11-06", "1", "2", "0.5", "1.5"), ("A", "2026-11-05", 1, 1, 1, 0),
            ("A", "2026-11-04", 1, 1, 1, None)]
    assert W.upsert_adjusted(con, rows) == 1 and W.upsert_raw(con, rows) == 1
    got = [tuple(r) for r in con.execute("SELECT open, high, low, close FROM daily_bars_adjusted")]
    assert got == [(1.0, 2.0, 0.5, 1.5)]
    with pytest.raises(ValueError):                  # 틀린 형 — 숫자가 아닌 시가는 쓰기 전에 막힌다
        W.upsert_adjusted(con, [("A", "2026-11-03", "x", 1, 1, 1)])


def test_stored_sectors_reads_across_the_500_code_chunk_boundary(tmp_path):
    con = W.open_db(tmp_path / "b.db")
    codes = [f"{i:06d}" for i in range(1001)]
    con.executemany("INSERT INTO stocks(code, sector, sector_source) VALUES (?,?,?)",
                    [(c, "S" + c, "kiwoom") for c in codes])
    got = W.stored_sectors(con, iter(codes + ["999999"]))
    assert len(got) == 1001 and got["000499"] == ("S000499", "kiwoom") and got["001000"][0] == "S001000"


def test_finish_run_keeps_the_start_asof_and_writes_empty_notes(tmp_path):
    con = W.open_db(tmp_path / "b.db")
    rid = W.start_run(con, "daily", asof="2026-11-06")
    W.finish_run(con, rid, calls={"b": 2, "a": 1}, rows={}, failed=[["000001", "ka10059", "빈 응답"]], ok=False)
    r = con.execute("SELECT asof, calls, failed, ok, notes, finished_at FROM collect_runs WHERE run_id = ?",
                    (rid,)).fetchone()
    assert r["asof"] == "2026-11-06" and r["calls"] == '{"a": 1, "b": 2}' and r["ok"] == 0
    assert json.loads(r["notes"]) == [] and "빈 응답" in r["failed"] and r["finished_at"]


# mutation-exempt: 열기 실패는 파일시스템·sqlite 가 낸다 — 이 모듈엔 삼키는 분기가 없어 주입할 곳이 없다
def test_open_db_fails_loudly_when_the_file_cannot_be_opened(tmp_path, monkeypatch):
    blocker = tmp_path / "f"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(OSError):                     # 부모 자리에 파일이 있다
        W.open_db(blocker / "b.db")
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not a database " * 100)
    with pytest.raises(sqlite3.DatabaseError):
        W.open_db(junk)

    def broken(p):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(W, "connect", broken)
    with pytest.raises(sqlite3.OperationalError):
        W.open_db(tmp_path / "ok.db")

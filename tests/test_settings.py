"""환경변수 설정(``sectorflow.settings``)과 공유 길이·문턱(``sectorflow.basis``).

설정은 옛 호출부의 해석을 한 글자씩 옮긴 것이다 — 명시한 mapping 으로 ``from_env`` 를 불러 필드마다 기본·설정·경계값을
본다. 프로세스 환경은 import 뒤에 바꿔도 읽혀야 한다(검사들이 ``monkeypatch.setenv`` 를 import 뒤에 한다).
공유 상수는 일부러 import 하지 않는 사본(검증기·화면·셸)과 값이 같은지 본다. DB·네트워크 불요.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import re
from pathlib import Path

import pytest

from sectorflow import basis
from sectorflow.settings import CollectSettings, ReportSettings

REPO = Path(__file__).resolve().parent.parent

#: 가짜 접속 문자열 — 암호 자리가 ``repr`` 에 새지 않는지 본다.
FAKE_DSN = "postgresql://reader:not-a-real-pw@db.invalid:5432/kr_quant"


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── ReportSettings ─────────────────────────────────────────────────────────────

def test_report_settings_defaults_when_nothing_is_set():
    s = ReportSettings.from_env({})
    assert s == ReportSettings(db=None, reports=None, airflow_logs=None, code_rev=None,
                               krx_truth=False, krx_truth_source="naver")
    assert s.krx_truth_source == "naver"          # 막힌 KRX 가 기본이면 크론이 날마다 SKIP 이다


def test_report_values_pass_through_verbatim():
    env = {"KR_QUANT_DB": FAKE_DSN, "KR_QUANT_REPORTS": "/srv/reports", "KR_QUANT_AIRFLOW_LOGS": "/srv/airflow/logs",
           "KR_QUANT_CODE_REV": "0123abc", "KR_QUANT_KRX_TRUTH": "1", "KR_QUANT_KRX_TRUTH_SOURCE": "krx",
           "KR_QUANT_REPORT_DAYS": "120"}         # 이름이 비슷한 셸 전용 변수 — 어느 필드에도 들어가면 안 된다
    s = ReportSettings.from_env(env)
    assert (s.db, s.reports, s.airflow_logs, s.code_rev) == (FAKE_DSN, "/srv/reports", "/srv/airflow/logs", "0123abc")
    assert s.krx_truth is True and s.krx_truth_source == "krx"


def test_empty_values_are_kept_not_treated_as_unset():
    # finalize_done 은 KR_QUANT_AIRFLOW_LOGS 가 **정의 안 됐을 때만** 기본 폴더를 쓴다 — 빈 값은 빈 값이다(옛 get(k, 기본)).
    s = ReportSettings.from_env({"KR_QUANT_DB": "", "KR_QUANT_REPORTS": "", "KR_QUANT_AIRFLOW_LOGS": "",
                                 "KR_QUANT_CODE_REV": ""})
    assert s.airflow_logs == ""
    assert (s.db, s.reports, s.code_rev) == ("", "", "")


@pytest.mark.parametrize("raw, on", [("1", True), ("0", False), ("", False), ("true", False), ("yes", False),
                                     (" 1", False), ("1 ", False), ("2", False)])
def test_krx_truth_switch_is_on_only_for_exactly_one(raw, on):
    # 네이버 대조는 소유자 승인 뒤에만 켠다 — '0'·'true' 가 켜는 값이면 끈다고 적은 환경이 네이버를 부른다.
    assert ReportSettings.from_env({"KR_QUANT_KRX_TRUTH": raw}).krx_truth is on


@pytest.mark.parametrize("raw, want", [("", "naver"), ("naver", "naver"), ("krx", "krx")])
def test_krx_truth_source_falls_back_to_naver_when_empty(raw, want):
    assert ReportSettings.from_env({"KR_QUANT_KRX_TRUTH_SOURCE": raw}).krx_truth_source == want


def test_from_env_reads_the_process_environment_at_call_time(monkeypatch):
    from sectorflow.storage import db_default
    monkeypatch.delenv("KR_QUANT_DB", raising=False)
    assert ReportSettings.from_env().db is None
    assert db_default().endswith("sector_flow.db")
    monkeypatch.setenv("KR_QUANT_DB", FAKE_DSN)       # import 뒤에 바꾼 값이 보여야 한다 — 모듈 수준 캐시 금지
    assert ReportSettings.from_env().db == FAKE_DSN
    assert db_default() == FAKE_DSN
    monkeypatch.setenv("SECTORFLOW_BUSY_FILE", "busy.toml")
    assert CollectSettings.from_env().busy_file == "busy.toml"


def test_db_is_kept_out_of_repr():
    s = ReportSettings(db=FAKE_DSN, reports="/srv/reports")
    assert "not-a-real-pw" not in repr(s) and "/srv/reports" in repr(s)


def test_settings_are_frozen():
    s = ReportSettings.from_env({})
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.db = "x"  # type: ignore[misc]
    c = CollectSettings.from_env({})
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.env_file = "x"  # type: ignore[misc]


# ── CollectSettings ────────────────────────────────────────────────────────────

def test_collect_settings_read_their_own_variables():
    assert CollectSettings.from_env({}) == CollectSettings(env_file=None, busy_file=None)
    c = CollectSettings.from_env({"SECTORFLOW_ENV_FILE": "kiwoom.env", "SECTORFLOW_BUSY_FILE": "kiwoom_busy.toml"})
    assert (c.env_file, c.busy_file) == ("kiwoom.env", "kiwoom_busy.toml")


# ── 공유 길이·문턱 ──────────────────────────────────────────────────────────────

def test_shared_lengths_and_thresholds_have_one_value_everywhere():
    from sectorflow import byo, summary
    from sectorflow.tui import flow_view
    sf, sn, vr = _script("sector_flow"), _script("sector_numbers"), _script("verify_report")
    # 한 값을 import 하는 곳.
    assert sf.DEFAULT_DAYS == byo.DEFAULT_DAYS == basis.REPORT_DAYS
    assert sf.TODAY_LOOKBACK == sn.PCT_LOOKBACK == basis.LOOKBACK_DAYS
    assert sf.STREAK_MIN_MEMBERS == sn.MIN_NAMES == summary.MIN_MEMBERS == basis.THIN_MIN_MEMBERS
    # 일부러 따로 적는 사본 — 셸 기본, 독립 검증기, 스크린샷 감시 경로의 화면.
    m = re.search(r"KR_QUANT_REPORT_DAYS:-(\d+)", (REPO / "scripts/daily_report.sh").read_text("utf-8"))
    assert m and int(m.group(1)) == basis.REPORT_DAYS
    assert vr.VT_LOOKBACK == vr.A3_PCT_LOOKBACK == basis.LOOKBACK_DAYS
    assert vr.A3_MIN_NAMES == flow_view.THIN_MIN == basis.THIN_MIN_MEMBERS

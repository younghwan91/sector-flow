"""페이로드 모양(``sectorflow.schema``)이 생산자와 어긋나지 않는지.

``TypedDict`` 는 실행 중에 아무것도 검사하지 않는다 — 주석일 뿐이라 생산자가 키를 더하거나 빼도 조용하다. 그래서 여기서
못 박는다: 합성 종목 표(``load()`` 가 내는 모양)로 ``build_payload``·``build_flows_payload`` 를 돌려 나온 키가 스키마의
필수 키와 같은지, ``main``·``market_context``·데모·네이버 대조가 뒤에 붙이는 키가 스키마에 있는지 본다. DB·네트워크 불요.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sectorflow.schema import FlowsOnlyPayload, MarketTodayFull, Payload, RecentBlock, TodayBlock

REPO = Path(__file__).resolve().parent.parent


def _mod(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sf = _mod("sector_flow")


def _df(n_days: int = 40, seed: int = 3) -> tuple[pd.DataFrame, list[str], pd.DataFrame]:
    """작은 합성 종목 표 — 시장 둘, 섹터 셋, 섹터마다 세 종목."""
    rng = np.random.default_rng(seed)
    dates = [d.date().isoformat() for d in pd.bdate_range("2025-06-02", periods=n_days)]
    rows, caps = [], []
    i = 0
    for mk, secs in {"거래소": ["반도체", "금융"], "코스닥": ["반도체"]}.items():
        for sec in secs:
            for _j in range(3):
                code = f"{i:06d}"
                i += 1
                cap0 = float(rng.uniform(100, 5000))
                for t, d in enumerate(dates):
                    r = {"code": code, "date": d, "name": f"N{code}", "sector": sec, "market": mk}
                    for k in ("indiv", "forgn", "inst", "etc"):
                        r[k] = float(rng.normal(0, 10))
                    r["tv"] = float(rng.uniform(1, 100))
                    for k, _ko in sf.INST_DETAIL:
                        r[k] = float(rng.normal(0, 3))
                    r["ret"] = float(rng.normal(0.05, 2))
                    r["cap"] = cap0 * (1 + t / 1000)
                    rows.append(r)
                caps.append({"code": code, "sector": sec, "market": mk, "cap": cap0})
    df = pd.DataFrame(rows).sort_values(["code", "date"])
    df["cap_lag"] = df.groupby("code")["cap"].shift(1)
    return df, dates, pd.DataFrame(caps)


@pytest.fixture(scope="module")
def P() -> dict:
    df, dates, caps = _df()
    return json.loads(json.dumps(sf.build_payload(df, dates, caps)))   # 디스크에 쓰는 모양 그대로


def _all_keys(td: type) -> set[str]:
    return set(td.__required_keys__) | set(td.__optional_keys__)


def test_build_payload_keys_are_exactly_the_required_keys(P):
    assert set(P) == set(Payload.__required_keys__)
    assert set(P["today"]) == set(TodayBlock.__required_keys__)
    assert set(P["today"]["recent"]) == set(RecentBlock.__required_keys__)
    assert P["today"]["market"], "시장 블록이 비었다 — 아래 검사가 헛돈다"
    for mkey, block in P["today"]["market"].items():
        assert set(block) == set(MarketTodayFull.__required_keys__), mkey


def test_flows_only_payload_keys_match_the_schema():
    df, dates, _caps = _df(n_days=10)
    flows = sf.build_flows_payload(df, dates)
    assert set(flows) == set(sf.FLOWS_ONLY_KEYS) == set(FlowsOnlyPayload.__required_keys__)
    assert not FlowsOnlyPayload.__optional_keys__


def test_keys_attached_after_build_are_declared_in_the_schema():
    # main 이 조건에 따라 붙이는 최상위 키(확정·재구성·대조), market_context 가 붙이는 today 키, 데모 표지.
    top = set(re.findall(r'payload\["(\w+)"\]', inspect.getsource(sf.main)))
    top |= set(re.findall(r'payload\["(\w+)"\]', (REPO / "src/sectorflow/demo.py").read_text("utf-8")))
    assert {"change", "final_diff", "revision_stats", "rebuilt", "demo"} <= top, "정규식이 헛돈다"
    assert top <= _all_keys(Payload), f"스키마에 없는 최상위 키: {sorted(top - _all_keys(Payload))}"
    assert top - set(Payload.__required_keys__) <= set(Payload.__optional_keys__)

    today = set(re.findall(r'T\["(\w+)"\]', inspect.getsource(sf.market_context)))
    today |= set(re.findall(r'\["today"\]\["(\w+)"\]', inspect.getsource(sf._attach_krx_truth)))
    kt = _mod("krx_truth")
    today |= set(re.findall(r'\b(?:t|today)\["(\w+)"\]\s*=', inspect.getsource(kt.attach) + inspect.getsource(kt._attach)))
    assert {"krx_index", "block_suspects", "krx_truth"} <= today, "정규식이 헛돈다"
    assert today <= _all_keys(TodayBlock), f"스키마에 없는 today 키: {sorted(today - _all_keys(TodayBlock))}"
    assert set(re.findall(r'M\["(\w+)"\]', inspect.getsource(sf.market_context))) <= set(MarketTodayFull.__optional_keys__)

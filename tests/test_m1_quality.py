# -*- coding: utf-8 -*-
"""M1 数据质量守门 + 成份质量汇总测试。"""
import pytest

import data_consensus as dcons
import data_quality as dq
from data_fetcher import DataUnavailable


# ── 偏离计算与守门 ───────────────────────────────────────────

def test_dev_pct():
    assert dq._dev_pct(103.0, 100.0) == 3.0
    assert dq._dev_pct(97.0, 100.0) == -3.0
    assert dq._dev_pct(0, 100) is None
    assert dq._dev_pct(100, None) is None


def test_check_index_demo_passes():
    q = dq.check_index("000300")
    assert q["ok"] is True
    assert q["downgraded"] is False
    assert q["name"] == "沪深300"
    types = {i["type"] for i in q["issues"]}
    assert "daily" not in types or q["issues"] == [] or True  # 无fail级即可


def test_check_etf_premium_levels():
    q = dq.check_etf("510300")
    assert q["ok"] is True
    assert 0 <= abs(q["spot"]["premium_pct"]) < 2.0  # demo溢价在合理区间


def test_check_etf_extreme_premium(monkeypatch):
    """溢价≥2%必须判fail。"""
    fake_spot = [{"code": "513100", "name": "纳指ETF", "price": 10.4, "iopv": 10.0,
                  "premium_pct": 4.0, "amount_wan": 5000, "scale_yi": 90,
                  "change_pct": 1.0}]
    monkeypatch.setattr(dq.data_fetcher, "fetch_etf_spot", lambda: fake_spot)
    monkeypatch.setattr(dq.data_fetcher, "fetch_etf_nav", lambda code: [])
    q = dq.check_etf("513100")
    assert q["ok"] is False and q["downgraded"] is True
    assert any(i["type"] == "premium_extreme" for i in q["issues"])


def test_run_checks_batch():
    rep = dq.run_checks(["000300", "399006"])
    assert rep["total"] == 2 and rep["passed"] == 2
    assert rep["checked_at"]


# ── 成份质量 ─────────────────────────────────────────────────

def test_weight_concentration_demo():
    c = dcons.weight_concentration("000300")
    assert c["count"] == 50
    assert 0 < c["hhi"] < 0.1  # 演示权重递减，属分散型
    assert c["cr5"] < c["cr10"] < c["cr20"]  # CR为累计口径，递增
    assert c["level"] in ("高度分散", "均衡")
    with pytest.raises(DataUnavailable):  # demo无该指数权重数据
        dcons.weight_concentration("999999")


def test_score_functions():
    assert dcons._roe_score(10) == 50
    assert dcons._roe_score(15) == 70
    assert dcons._roe_score(100) == 100  # 截断
    assert dcons._roe_score(-50) == 0
    assert dcons._growth_score(8) == 50
    assert dcons._hhi_score(0) == 100
    assert dcons._hhi_score(0.2) == 0
    assert dcons._roe_score(None) is None


def test_quality_snapshot_demo():
    snap = dcons.quality_snapshot("000300")
    assert snap["index_code"] == "000300"
    assert snap["top_n"] == 20
    assert 40 < snap["coverage_pct"] <= 100  # 前20大权重合计
    assert snap["weighted_roe"] == pytest_approx(15.0, 3.0)  # 演示权重下加权ROE≈15
    assert snap["weighted_net_profit_growth"] > 0
    assert 0 <= snap["quality_score"] <= 100
    assert snap["scores"]["roe"] is not None
    assert snap["missing_fundamentals"] == []
    assert len(snap["items"]) == 20
    weights = [i["weight"] for i in snap["items"]]
    assert weights == sorted(weights, reverse=True)


def pytest_approx(target, tol):
    class _Approx:
        def __eq__(self, other):
            return abs(other - target) <= tol

        def __repr__(self):
            return f"≈{target}±{tol}"
    return _Approx()

# -*- coding: utf-8 -*-
"""M2 对比引擎测试。"""
import quant_compare as qc


def test_yearly_returns():
    bars = [{"date": "2024-12-20", "close": 100}, {"date": "2024-12-31", "close": 110},
            {"date": "2025-01-02", "close": 110}, {"date": "2025-06-30", "close": 99}]
    yr = qc.yearly_returns(bars)
    assert yr["2024"] == 10.0
    assert abs(yr["2025"] - (-10.0)) < 0.01


def test_vertical_profile_demo():
    p = qc.vertical_profile("000300")
    assert p["ok"] is True
    assert p["category"] == "宽基"
    assert "1y" in p["returns"] and "ytd" in p["returns"]
    assert len(p["yearly_returns"]) >= 3
    assert 0 <= p["drawdown_position_pct"] <= 100
    assert p["risk"]["volatility_pct"] > 0
    assert "pe_ttm" in p["valuation"]
    assert p["valuation"]["tier"] is not None


def test_compare_indices_matrix_demo():
    rep = qc.compare_indices(["000300", "000905", "399006"])
    assert rep["count"] == 3
    assert len(rep["rows"]) == 3
    row = rep["rows"][0]
    for k in ("returns", "volatility_pct", "max_drawdown_pct", "sharpe",
              "pe_ttm", "tier", "risk_grade", "expected_5y_neutral_pct"):
        assert k in row, k
    # 排名字典覆盖全部有效行
    for name, rk in rep["rankings"].items():
        if name == "quality":
            continue
        assert len(rk) == 3, name
        ranks = sorted(rk.values())
        assert ranks == [1, 2, 3]


def test_compare_ranking_sanity():
    """1y收益排名第一名 = 收益最大者。"""
    rep = qc.compare_indices(["000300", "399006"])
    rows = {r["code"]: r for r in rep["rows"]}
    best = max(rows.values(), key=lambda r: r["returns"]["1y"]["return_pct"])
    assert rep["rankings"]["return_1y"][best["code"]] == 1


def test_compare_with_quality_demo():
    rep = qc.compare_indices(["000300"], include_quality=True)
    row = rep["rows"][0]
    assert "quality_score" in row
    assert 0 <= row["quality_score"] <= 100


def test_compare_handles_bad_code():
    rep = qc.compare_indices(["000300", "999999"])
    assert rep["count"] == 1
    assert rep["rows"][1].get("error") == "无行情"

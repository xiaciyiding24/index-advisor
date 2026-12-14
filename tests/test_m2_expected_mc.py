# -*- coding: utf-8 -*-
"""M2 预期收益与Monte Carlo测试。"""
import numpy as np
import pytest

import quant_expected as qe
import quant_montecarlo as qmc


# ── 三因子预期收益 ───────────────────────────────────────────

def test_expected_return_structure_demo():
    r = qe.expected_return("000300")
    assert r["ok"] is True
    assert r["pe_now"] > 0
    assert r["growth"]["g_pct"] is not None and r["growth"]["source"]
    assert set(r["scenarios"]) == {"optimistic", "neutral", "pessimistic"}
    assert not r["pe_targets"]["approx"]  # demo有全历史
    for sc, data in r["scenarios"].items():
        assert data["pe_target"] > 0
        for h in ("1", "3", "5"):
            item = data[h]
            d = item["decomposition"]
            # 分解可加性（允许舍入误差）
            total = d["dividend"] + d["growth"] + d["valuation_change"]
            assert abs(total - item["expected_return_pct"]) < 0.2
    assert r["neutral_expected_5y_pct"] is not None


def test_expected_return_scenario_ordering():
    """乐观PE目标≥中性≥悲观 → 同期限预期收益单调。"""
    r = qe.expected_return("000905")
    t = r["pe_targets"]["values"]
    assert t["optimistic"] >= t["neutral"] >= t["pessimistic"]
    for h in ("1", "3", "5"):
        o = r["scenarios"]["optimistic"][h]["expected_return_pct"]
        n = r["scenarios"]["neutral"][h]["expected_return_pct"]
        p = r["scenarios"]["pessimistic"][h]["expected_return_pct"]
        assert o >= n >= p - 0.01


def test_growth_proxy_shrinkage():
    g = qe._growth_proxy("000300")
    assert g["raw_g_pct"] is not None
    assert abs(g["g_pct"] - g["raw_g_pct"] * 0.7) < 0.01  # 收缩系数


def test_expected_return_summary_sorted():
    rows = qe.expected_return_summary(["000300", "000905", "399006"])
    assert len(rows) == 3
    vals = [r["expected_5y_neutral_pct"] for r in rows]
    assert vals == sorted(vals, reverse=True)


def test_expected_return_no_pe():
    r = qe.expected_return("999999")
    assert r["ok"] is False and "reason" in r


# ── Monte Carlo ──────────────────────────────────────────────

def test_bootstrap_deterministic():
    rng = np.random.default_rng(7)
    rets = rng.normal(0.0002, 0.01, 750)
    a = qmc.block_bootstrap_terminal_returns(rets, 252, paths=500, block=20, seed=1)
    b = qmc.block_bootstrap_terminal_returns(rets, 252, paths=500, block=20, seed=1)
    assert np.array_equal(a, b)
    assert len(a) == 500
    assert np.isfinite(a).all()


def test_bootstrap_exact_horizon_truncation():
    """块拼接必须精确截断到horizon天数。"""
    rng = np.random.default_rng(3)
    rets = rng.normal(0, 0.01, 300)
    # horizon=100, block=20 → 恰好5块，与手工抽取一致
    a = qmc.block_bootstrap_terminal_returns(rets, 100, paths=200, block=20, seed=9)
    r2 = np.random.default_rng(9)
    starts = r2.integers(0, 300 - 20 + 1, size=(200, 5))
    manual = np.zeros(200)
    for j in range(5):
        for i in range(200):
            manual[i] += np.log1p(rets[starts[i, j]:starts[i, j] + 20]).sum()
    assert np.allclose(a, np.expm1(manual))


def test_bootstrap_includes_negative_days():
    """防gold-advisor教训：抽样池必须含下跌日，不允许只采正收益。"""
    import quant_montecarlo as m
    import data_fetcher as df
    bars = df.fetch_index_daily("399006")
    rets = m._daily_returns(bars)
    assert (rets < 0).sum() > 100  # 样本含大量下跌日
    terminal = qmc.block_bootstrap_terminal_returns(rets, 252, 2000, 20, 42)
    assert (terminal < 0).sum() > 0  # 分布含亏损路径


def test_mc_report_demo():
    r = qmc.mc_report("000300")
    assert r["ok"] is True
    assert r["sample_days"] > 700
    for h in ("1y", "3y", "5y"):
        s = r["horizons"][h]
        assert s["p5_pct"] < s["median_pct"] < s["p95_pct"]
        assert 0 <= s["prob_loss_pct"] <= 100
        assert 0 <= s["prob_gt10_pct"] <= 100


def test_mc_report_short_history_skip():
    r = qmc.mc_report("000300", horizons=[10])
    assert "skipped" in r["horizons"]["10y"]


def test_mc_report_insufficient():
    r = qmc.mc_report("999999")
    assert r["ok"] is False

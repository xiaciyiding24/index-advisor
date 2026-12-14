# -*- coding: utf-8 -*-
"""M4 定投/止盈信号测试。"""
import strat_signal as ss


def test_dca_signal_broad():
    s = ss.dca_signal("000300")
    assert s["ok"] is True
    assert 0 <= s["pe_percentile_main"] <= 100
    assert s["tier"] in ("极度低估", "低估", "合理", "高估", "极度高估")
    assert s["dca"]["multiple"] in (0.0, 0.5, 1.0, 1.5, 2.0)
    assert s["erp_advice"]  # 000300触发ERP


def test_dca_signal_industry():
    s = ss.dca_signal("399997")
    assert s["ok"] is True
    assert s["dca"]["action"]


def test_dca_signal_unavailable():
    s = ss.dca_signal("999999")
    assert s["ok"] is False


def test_signal_batch_sorted_by_multiple():
    rows = ss.signal_batch(["000300", "000905", "399006", "000852",
                            "399986", "399987", "399997"])
    assert len(rows) >= 5
    mults = [r["multiple"] for r in rows]
    assert mults == sorted(mults, reverse=True)


def test_take_profit_not_triggered():
    r = ss.take_profit_check("000300")
    assert r["ok"] is True
    if not r["triggered"]:
        assert r["plan"] is None
        assert "未达止盈线" in r["advice"]


def test_take_profit_plan_structure():
    """构造高分位场景验证分批结构（ monkeypatch 估值报告）。"""
    import quant_valuation
    orig = quant_valuation.valuation_report

    def fake(code):
        base = orig(code)
        base["pe_percentile"] = {"5y": 95.0}
        base["tier"] = "极度高估"
        return base

    ss.quant_valuation.valuation_report = fake
    try:
        r = ss.take_profit_check("000300")
    finally:
        ss.quant_valuation.valuation_report = orig
    assert r["triggered"] is True
    assert r["plan"] and len(r["plan"]) == 3
    assert r["plan"][0]["sell_pct"] == 0.3
    assert r["plan"][-1]["cumulative_pct"] == 1.0
    assert "分批止盈" in r["advice"]

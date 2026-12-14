# -*- coding: utf-8 -*-
"""M2 估值分位与ERP测试。"""
import quant_valuation as qv


def test_percentile_rank_known():
    # 中点秩口径：(低于数 + 0.5*相等数)/n
    assert qv.percentile_rank(list(range(1, 11)), 5) == 45.0
    assert qv.percentile_rank(list(range(1, 11)), 5.5) == 50.0
    assert qv.percentile_rank([1, 2, 3], 0) == 0.0
    assert qv.percentile_rank([1, 2, 3], 9) == 100.0
    assert qv.percentile_rank([1, 1, 1], 1) == 50.0  # 相等计0.5
    assert qv.percentile_rank([], 5) is None
    assert qv.percentile_rank([1], None) is None


def test_window_filter():
    rows = [{"date": f"{y}-06-01", "pe_ttm": y} for y in range(2005, 2027)]
    assert len(qv._window_filter(rows, 5)) == 6  # 2021..2026（含当年）
    assert len(qv._window_filter(rows, None)) == len(rows)
    assert len(qv._window_filter(rows, 0)) == len(rows)


def test_tier_labels():
    assert qv._tier_label(5) == "极度低估"
    assert qv._tier_label(20) == "低估"
    assert qv._tier_label(50) == "合理"
    assert qv._tier_label(80) == "高估"
    assert qv._tier_label(95) == "极度高估"


def test_dca_tiers():
    assert qv.dca_tier(5)["multiple"] == 2.0
    assert qv.dca_tier(20)["multiple"] == 1.5
    assert qv.dca_tier(50)["multiple"] == 1.0
    assert qv.dca_tier(80)["multiple"] == 0.5
    assert qv.dca_tier(95)["multiple"] == 0.0
    assert "停止定投" in qv.dca_tier(95)["action"]


def test_valuation_report_broad_index_demo():
    r = qv.valuation_report("000300")
    assert r["code"] == "000300" and r["name"] == "沪深300"
    assert r["pe_ttm"] and r["pe_ttm"] > 0
    assert r["div_yield"] is not None
    # 乐咕全历史口径：多窗口分位
    assert "5y" in r["pe_percentile"] and "full" in r["pe_percentile"]
    assert r["pe_percentile_source"].startswith("乐咕")
    assert 0 <= r["pe_percentile"]["full"] <= 100
    assert r["tier"] in ("极度低估", "低估", "合理", "高估", "极度高估")
    assert r["dca"]["multiple"] in (0.0, 0.5, 1.0, 1.5, 2.0)
    assert "note" in r


def test_percentile_same_source_discipline():
    """分位基准必须与历史同源（乐咕），官方PE单独展示不参与分位。"""
    r = qv.valuation_report("000300")
    assert r["pe_percentile_base"] == r["pe_lg"]
    assert r["pe_official"] is not None  # 中证官方口径保留为参考
    assert r["pe_lg"] > 0


def test_valuation_report_pb_windows():
    r = qv.valuation_report("000016")
    assert r["pb_percentile"], "宽基指数应有PB分位"
    assert r["pb_percentile_source"].startswith("乐咕")


def test_valuation_report_industry_fallback_danjuan():
    """行业指数（乐咕无全历史）→ 蛋卷快照分位兜底，来源必须标注。"""
    r = qv.valuation_report("399997")
    assert r["pe_ttm"] is not None
    assert "dj_full" in r["pe_percentile"]
    assert "蛋卷" in r["pe_percentile_source"]
    assert r["tier"] is not None


def test_erp_report_demo():
    r = qv.erp_report("000300")
    assert r["ok"] is True
    pe = r["pe_ttm"]
    assert abs(r["earnings_yield_pct"] - 100 / pe) < 0.01
    assert r["bond_10y_pct"] and 0.5 < r["bond_10y_pct"] < 8
    assert r["erp_spread_pct"] is not None
    assert r["advice"]


def test_erp_advice_branches():
    assert "极具吸引力" in qv._erp_advice(85, 4.0)
    assert "正常或加码" in qv._erp_advice(65, 3.0)
    assert "保留安全垫" in qv._erp_advice(10, -1.0)
    assert "均衡" in qv._erp_advice(50, 1.0)
    assert "分位不可得" in qv._erp_advice(None, 2.0)
    assert "缺失" in qv._erp_advice(None, None)

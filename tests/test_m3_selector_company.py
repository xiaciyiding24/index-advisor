# -*- coding: utf-8 -*-
"""M3 选基引擎与公司维度测试。"""
import etf_company as eco
import etf_selector as es


def test_select_etf_full_flow():
    r = es.select_etf("000300", top=5)
    assert r["ok"] is True
    assert r["index_name"] == "沪深300"
    assert r["candidates"] == 8
    assert len(r["rows"]) == 5
    ranks = [row["rank"] for row in r["rows"]]
    assert ranks == [1, 2, 3, 4, 5]
    top = r["rows"][0]
    assert top["pass_min_scale"] is True
    scores = top["scores"]
    for k in ("fee", "scale", "liquidity"):
        assert scores[k] is None or 0 <= scores[k] <= 100
    assert 0 <= top["composite"] <= 100
    assert top["code"] in r["recommendation"]
    assert "费率" in "；".join(top["reasons"]) or "跟踪" in "；".join(top["reasons"])


def test_select_etf_scores_weights_consistent():
    """加权分 = Σ(维度分×权重)/Σ(有效权重)。"""
    r = es.select_etf("000300", top=1)
    top = r["rows"][0]
    w = r["weights"]
    parts = []
    used = 0.0
    mapping = {"tracking": w["tracking"], "fee": w["fee"],
               "scale": w["scale"], "liquidity": w["liquidity"]}
    for k, weight in mapping.items():
        s = top["scores"].get(k)
        if s is not None:
            parts.append(s * weight)
            used += weight
    expect = round(sum(parts) / used, 1)
    assert abs(top["composite"] - expect) < 0.11


def test_select_etf_low_fee_bonus():
    """费率最低者的fee分应为100。"""
    r = es.select_etf("000300", top=8)
    fees = [row["fee_total_pct"] for row in r["rows"]]
    min_fee = min(f for f in fees if f is not None)
    for row in r["rows"]:
        if row["fee_total_pct"] == min_fee:
            assert row["scores"]["fee"] == 100.0


def test_select_etf_unknown_index():
    assert es.select_etf("999999")["ok"] is False


# ── 公司维度 ─────────────────────────────────────────────────

def test_index_companies_report():
    r = eco.index_companies_report("000300")
    assert r["ok"] is True
    assert r["companies"] > 20
    scales = [row["total_scale"] for row in r["rows"]]
    assert scales == sorted(scales, reverse=True)
    assert abs(sum(row["share_pct"] for row in r["rows"]) - 100) < 1.5
    assert r["rows"][0]["largest_code"] == "510300"  # 华泰柏瑞最大
    assert r["fee_floor_pct"] is not None and r["fee_floor_pct"] <= 0.25
    assert "费率下限" in r["note"]


def test_company_etf_profile():
    r = eco.company_etf_profile("华夏")
    assert r["ok"] is True
    assert r["etf_count"] > 100
    assert r["scale_rank"] is not None and r["scale_rank"] <= 3
    assert sum(r["category_distribution"].values()) == r["etf_count"]
    assert "产品线" in r["note"]


def test_company_etf_profile_unknown():
    r = eco.company_etf_profile("不存在的公司")
    assert r["ok"] is False

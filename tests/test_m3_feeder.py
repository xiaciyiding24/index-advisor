# -*- coding: utf-8 -*-
"""M3 联接基金测试。"""
import etf_feeder as ef


def test_find_feeders_demo():
    feeders = ef.find_feeders("000300")
    codes = {f["code"] for f in feeders}
    assert {"460300", "007339", "110020"} <= codes


def test_nav_returns_periods():
    rows = [{"date": f"d{i}", "nav": 1.0 + i * 0.001} for i in range(400)]
    r = ef.nav_returns(rows)
    assert "1m" in r and "6m" in r and "1y" in r and "all" in r
    assert r["all"] > 0
    assert "ann_all" in r and 0 < r["ann_all"] < 50


def test_feeder_report_demo():
    r = ef.feeder_report("110020")
    assert r["ok"] is True
    assert r["name"] == "易方达沪深300ETF联接A"
    assert r["returns"]["1y"] is not None
    assert r["fees"]["mgmt"] == 0.5
    assert "销售服务" not in r["fee_note"]  # A类无销售服务费
    assert r["target_etf"] and r["target_etf"]["code"] in ("510300", "510310")
    # A类且demo名录无同名C类 → ac_balance为None（不硬造）
    assert r["ac_balance"] is None


def test_feeder_drag_negative():
    """联接层额外费用 → 相对目标ETF年化损耗为负（460300与510300同净值路径）。"""
    r = ef.feeder_report("460300")
    assert r["ok"] is True
    assert r["annual_drag_vs_etf_pct"] is not None
    assert -1.0 < r["annual_drag_vs_etf_pct"] < 0


def test_ac_balance_math():
    r = ef.ac_balance({"purchase_max": 1.2}, {"sales_service": 0.4}, discount=0.1)
    assert r["ok"] is True
    assert r["purchase_net_pct"] == 0.12
    assert abs(r["balance_years"] - 0.3) < 0.001
    assert 100 <= r["balance_days"] <= 112
    assert "选C类" in r["verdict"] and "选A类" in r["verdict"]


def test_ac_balance_no_sales_service():
    r = ef.ac_balance({"purchase_max": 1.2}, {"sales_service": 0.0})
    assert r["ok"] is True and r["balance_days"] == 0
    assert "选C类" in r["verdict"]


def test_ac_balance_missing_fields():
    r = ef.ac_balance({"purchase_max": None}, None)
    assert r["ok"] is False


def test_compare_feeders_demo():
    r = ef.compare_feeders("000300")
    assert r["ok"] is True and r["count"] >= 3
    assert r["best_1y"] is not None
    assert r["cheapest"] is not None
    assert "C类" in r["note"]

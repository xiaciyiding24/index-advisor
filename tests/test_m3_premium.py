# -*- coding: utf-8 -*-
"""M3 折溢价/流动性测试。"""
import etf_premium as ep


def test_premium_report_demo():
    r = ep.premium_report("510300")
    assert r["code"] == "510300"
    assert r["premium_pct"] is not None
    assert r["level"] in ("正常", "偏离", "危险", "未知")
    assert r["history"]["sample_days"] > 500
    assert r["history"]["current_pct"] == r["premium_pct"]
    assert r["advice"]


def test_premium_level_thresholds():
    assert ep._level(0.1, 0.5, 2.0) == "正常"
    assert ep._level(-0.8, 0.5, 2.0) == "偏离"
    assert ep._level(3.5, 0.5, 2.0) == "危险"
    assert ep._level(None, 0.5, 2.0) == "未知"


def test_premium_advice_branches():
    assert "切勿" in ep._advice("危险", 3.5, 0.5, 2.0)
    assert "限价" in ep._advice("偏离", 0.8, 0.5, 2.0)
    assert "正常区间" in ep._advice("正常", 0.1, 0.5, 2.0)
    assert "不可评估" in ep._advice("未知", None, 0.5, 2.0)


def test_premium_history_consistency():
    """历史溢价均值应在±2%内（demo溢价均值回归设计）。"""
    r = ep.premium_report("510310")
    assert abs(r["history"]["mean_pct"]) < 2.0


def test_liquidity_report_demo():
    r = ep.liquidity_report("510300")
    assert r["avg_amount_wan"] > 0
    assert r["scale_yi"] > 900  # 种子目录真实规模
    assert r["annual_turnover_pct"] > 0
    assert r["level"] in ("极活跃", "活跃", "一般", "清淡", "未知")


def test_liquidity_fresh_etf():
    """规模小+成交低的品种判清淡并给提示。"""
    r = ep.liquidity_report("512500")
    if r["avg_amount_wan"] and r["avg_amount_wan"] < 1000:
        assert r["level"] == "清淡"
        assert r["note"] and "拆单" in r["note"]

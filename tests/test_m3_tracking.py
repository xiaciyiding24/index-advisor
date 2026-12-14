# -*- coding: utf-8 -*-
"""M3 跟踪误差/偏离度测试。"""
import etf_tracking as et


def test_tracking_analysis_demo():
    r = et.tracking_analysis("510300", window_days=504)
    assert r["ok"] is True
    assert r["etf_name"].startswith("沪深300ETF")
    assert r["index_code"] == "000300"
    # demo生成时配置te=1.2%，252-504日样本的估计应落在此量级
    assert 0.2 < r["te_nav_ann_pct"] < 3.0
    assert r["grade"] in ("优秀", "良好", "一般", "较差")
    # 费率拖累为负偏离主因
    assert r["decomposition"]["fee_drag_pct"] is not None
    assert r["decomposition"]["fee_drag_pct"] < 0
    assert "年化跟踪误差" in r["note"]


def test_deviation_is_cumulative_gap():
    """偏离度 = ETF净值累计收益 - 指数累计收益。"""
    r = et.tracking_analysis("510300")
    assert abs(r["deviation_pct"] - (r["nav_return_pct"] - r["index_return_pct"])) < 0.01


def test_index_auto_inferred():
    r = et.tracking_analysis("159915")
    assert r["ok"] is True
    assert r["index_code"] == "399006"


def test_unknown_etf_no_index():
    r = et.tracking_analysis("999999")
    assert r["ok"] is False and "index_code" in r["reason"] or "跟踪指数" in r["reason"]


def test_grade_thresholds():
    assert et._grade(0.3) == "优秀"
    assert et._grade(0.8) == "良好"
    assert et._grade(1.5) == "一般"
    assert et._grade(3.0) == "较差"


def test_batch_tracking():
    rows = et.batch_tracking("000300", top_n=3)
    assert len(rows) == 3
    assert rows[0]["etf_code"] == "510300"
    assert all("te_nav_ann_pct" in r for r in rows)


def test_high_fee_etf_drags_more():
    """费率拖累 ≈ -综合费率% × 年数（酒ETF费率0.6%/年）。"""
    r = et.tracking_analysis("512690")
    fee = 0.6
    expect = -fee * r["years"]
    assert abs(r["decomposition"]["fee_drag_pct"] - expect) < 0.01

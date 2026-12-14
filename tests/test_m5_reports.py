# -*- coding: utf-8 -*-
"""M5 四件套报告测试（demo数据驱动，产物落~/.index-advisor/outputs包外目录）。"""
import os

import reports_base
import reports_excel
import reports_html
import reports_md
import reports_word


def _payload():
    return reports_base.build_index_payload("000300", with_mc=True, with_backtest=True,
                                            start="2024-01-01")


def test_payload_builder():
    p = _payload()
    assert p["code"] == "000300" and p["name"] == "沪深300"
    assert p["data_quality"]["ok"] is True
    assert p["profile"]["ok"] is True
    assert p["valuation"]["tier"]
    assert p["expected"]["ok"] is True
    assert p["montecarlo"]["ok"] is True
    assert p["backtest"]["ok"] is True
    assert p["etf_selection"]["ok"] is True
    assert p["feeders"]["ok"] is True
    assert p["signal"]["ok"] is True
    assert "不构成任何投资建议" in p["disclaimer"]


def test_md_report():
    p = _payload()
    r = reports_md.generate_index_report(p, with_charts=False)
    assert r["ok"] is True and os.path.exists(r["path"])
    c = r["content"]
    for kw in ("估值与档位", "纵向画像", "未来预期收益", "Monte Carlo",
               "定投策略回测", "同指数ETF选基", "场外联接基金", "当前操作信号"):
        assert kw in c, kw
    assert r["path"].endswith(".md")
    assert str(os.path.dirname(r["path"])).endswith("outputs") or "outputs" in r["path"]


def test_compare_report_md():
    payload = reports_base.build_compare_payload(["000300", "399006"])
    r = reports_md.generate_compare_report(payload)
    assert r["ok"] is True
    assert "沪深300" in r["content"] and "创业板指" in r["content"]
    assert "收益差距分析" in r["content"]  # 双指数触发rolling


def test_plan_report_md():
    import strat_portfolio
    plan = strat_portfolio.build_plan(risk_level="balanced", capital=100000,
                                      monthly=1000, satellites=["399986"], save=False)
    r = reports_md.generate_plan_report(reports_base.build_plan_payload(plan))
    assert r["ok"] is True and "纪律规则" in r["content"]


def test_excel_report():
    r = reports_excel.generate_index_excel(_payload())
    assert r["ok"] is True and r["path"].endswith(".xlsx")
    from openpyxl import load_workbook
    wb = load_workbook(r["path"])
    assert "估值" in wb.sheetnames
    assert "ETF选基" in wb.sheetnames
    r2 = reports_excel.generate_compare_excel(
        reports_base.build_compare_payload(["000300", "000905"]))
    assert r2["ok"] is True


def test_word_report():
    r = reports_word.generate_index_docx(_payload(), chart_paths={})
    assert r["ok"] is True and r["path"].endswith(".docx") and os.path.getsize(r["path"]) > 5000
    r2 = reports_word.generate_compare_docx(
        reports_base.build_compare_payload(["000300", "000905"]))
    assert r2["ok"] is True
    import strat_portfolio
    plan = strat_portfolio.build_plan(risk_level="balanced", satellites=["399986"], save=False)
    r3 = reports_word.generate_plan_docx(reports_base.build_plan_payload(plan))
    assert r3["ok"] is True


def test_html_report():
    p = _payload()
    r = reports_html.generate_index_html(p, chart_paths={})
    assert r["ok"] is True and r["content"].startswith("<!DOCTYPE html>")
    assert "估值与档位" in r["content"]
    assert "badge" in r["content"]
    assert "<script" not in r["content"]  # 自包含无外链脚本
    r2 = reports_html.generate_compare_html(
        reports_base.build_compare_payload(["000300", "399006"]))
    assert r2["ok"] is True and "沪深300" in r2["content"]


def test_charts_generated(tmp_path):
    import reports_charts
    charts = reports_charts.make_index_charts(_payload())
    # matplotlib可用时至少产出区间收益图
    import matplotlib  # noqa: F401
    assert charts.get("returns") and os.path.exists(charts["returns"])
    assert charts.get("price") and os.path.exists(charts["price"])
    assert charts.get("drawdown") and os.path.exists(charts["drawdown"])


def test_output_paths_outside_package():
    from utils_paths import skill_root
    p = reports_base.output_path("t", "md", "000300")
    assert not str(p).startswith(str(skill_root()))
    assert "outputs" in p

# -*- coding: utf-8 -*-
"""M7 v1.1.0：账户分流组合（ETF/联接）+ PDF/PPT报告 + 质量守门。"""
import os

import pytest

import reports_base
import reports_qa
import strat_portfolio as sp


# ──────────────────────────────────────────── 账户分流

def _fund_plan(**kw):
    kw.setdefault("satellites", ["399986", "399987"])
    kw.setdefault("save", False)
    return sp.build_plan(account_type="fund", capital=100000, monthly=1000, **kw)


def test_stock_plan_marks_etf_instrument():
    plan = sp.build_plan(risk_level="balanced", satellites=["399986"], save=False)
    assert plan["account_type"] == "stock"
    assert "股票账户" in plan["account_label"]
    for p in plan["positions"]:
        assert p["instrument_type"] == "etf"
        assert p["etf_code"]
    assert "account" in plan["rules"]


def test_fund_plan_core_uses_feeder():
    plan = _fund_plan()
    assert plan["account_type"] == "fund"
    assert "无需股票账户" in plan["account_label"]
    core = [p for p in plan["positions"] if p["role"] == "core"][0]
    assert core["instrument_type"] == "feeder"
    # 沪深300 demo联接族：460300(A)/007339(C)，默认3年持有→平衡点110天→选A
    assert core["fund_code"] == "460300"
    assert core["share_class"] == "A"
    assert "平衡点" in core["ac_verdict"]
    # 目标ETF参考保留
    assert core["etf_code"] == "510300"
    # 场外费率已用联接费率（0.5+0.1=0.6）
    assert abs(core["fee_total_pct"] - 0.6) < 1e-6


def test_fund_plan_short_horizon_picks_c():
    plan = _fund_plan(horizon_years=0.1)  # 36天 < 平衡点110天 → 选C
    core = [p for p in plan["positions"] if p["role"] == "core"][0]
    assert core["fund_code"] == "007339"
    assert core["share_class"] == "C"
    # C类费率含销售服务费0.4
    assert abs(core["fee_total_pct"] - 1.0) < 1e-6


def test_fund_plan_satellite_without_feeder_falls_back():
    plan = _fund_plan()  # 399987 中证酒 在demo场外名录中无联接
    sat = [p for p in plan["positions"]
           if p["role"] == "satellite" and p["index_code"] == "399987"][0]
    assert sat["instrument_type"] == "none"
    assert sat["fund_code"] is None
    assert "联接" in sat["note"]
    # 权重不因缺标的丢失
    total_w = sum(p["weight"] for p in plan["positions"])
    assert abs(total_w - 1.0) < 0.02


def test_fund_plan_bond_gold_graceful():
    plan = _fund_plan()
    for role in ("bond", "gold"):
        pos = [p for p in plan["positions"] if p["role"] == role]
        assert pos, role
        assert pos[0]["instrument_type"] in ("feeder", "none")
        if pos[0]["instrument_type"] == "none":
            assert pos[0]["note"]


def test_plan_id_differs_by_account():
    p1 = sp.build_plan(risk_level="balanced", capital=50000,
                       satellites=["399986"], save=False, account_type="stock")
    p2 = sp.build_plan(risk_level="balanced", capital=50000,
                       satellites=["399986"], save=False, account_type="fund")
    assert p1["plan_id"] != p2["plan_id"]


def test_account_alias_chinese():
    plan = sp.build_plan(risk_level="balanced", satellites=["399986"],
                         save=False, account_type="场外")
    assert plan["account_type"] == "fund"


def test_position_vehicle_render():
    feeder_pos = {"instrument_type": "feeder", "fund_code": "460300",
                  "fund_name": "华泰柏瑞沪深300ETF联接A", "share_class": "A",
                  "etf_code": "510300"}
    v = reports_base.position_vehicle(feeder_pos)
    assert v["type_label"] == "联接A类" and v["code"] == "460300"
    etf_pos = {"instrument_type": "etf", "etf_code": "510300", "etf_name": "沪深300ETF华泰柏瑞"}
    v2 = reports_base.position_vehicle(etf_pos)
    assert v2["type_label"] == "ETF" and "510300" in v2["display"]
    none_pos = {"instrument_type": "none", "index_name": "中证酒"}
    assert reports_base.position_vehicle(none_pos)["type_label"] == "无匹配标的"


# ──────────────────────────────────────────── 质量守门

def test_fmt_helpers_no_dirty_output():
    assert reports_qa.fmt(None) == "—"
    assert reports_qa.fmt(float("nan"), "%") == "—"
    assert reports_qa.fmt(float("inf")) == "—"
    assert reports_qa.fmt(12.345, "%") == "12.35%"
    assert reports_qa.fmt_int(None) == "—"
    assert reports_qa.fmt_int(123456.7) == "123,457"
    assert reports_qa.safe_text("") == "—"
    assert reports_qa.safe_text("None") == "—"
    assert reports_qa.safe_text("正常文本") == "正常文本"


def test_find_bad_tokens():
    assert reports_qa.find_bad_tokens("收益 None nan") == ["None", "nan"]
    assert reports_qa.find_bad_tokens("一切正常12.3%") == []


def test_validate_report_md_and_missing(tmp_path):
    good = tmp_path / "a.md"
    good.write_text("# 标题\n" + "正文内容" * 50, encoding="utf-8")
    r = reports_qa.validate_report(str(good))
    assert r["ok"] is True
    bad = tmp_path / "b.md"
    bad.write_text("这里有残留 None 值 " + "x" * 300, encoding="utf-8")
    r2 = reports_qa.validate_report(str(bad))
    assert r2["ok"] is False and "None" in r2["dirty_tokens"]
    r3 = reports_qa.validate_report(str(tmp_path / "nope.pdf"))
    assert r3["ok"] is False


def test_validate_ooxml_and_pdf(tmp_path):
    # 真docx经zip完整性校验
    from docx import Document
    d = Document()
    d.add_paragraph("测试")
    p = tmp_path / "t.docx"
    d.save(str(p))
    assert reports_qa.validate_report(str(p))["ok"] is True
    # 伪造pdf头但无EOF → 失败
    fake = tmp_path / "f.pdf"
    fake.write_bytes(b"%PDF-1.4 " + b"0" * 3000)
    assert reports_qa.validate_report(str(fake))["ok"] is False


def test_chart_empty_data_returns_empty(tmp_path):
    import reports_charts
    p = str(tmp_path / "x.png")
    assert reports_charts.chart_returns_bar({}, "t", p) == ""
    assert reports_charts.chart_drawdown([], "t", p) == ""
    assert reports_charts.chart_mc_distribution([], "t", p) == ""
    assert reports_charts.chart_alloc_pie({"positions": []}, p) == ""
    assert not os.path.exists(p)


# ──────────────────────────────────────────── PDF / PPT 生成

@pytest.fixture(scope="module")
def index_payload():
    return reports_base.build_index_payload("000300", with_mc=True, with_backtest=True)


@pytest.fixture(scope="module")
def plan_payload():
    plan = sp.build_plan(risk_level="balanced", capital=100000, monthly=1000,
                         satellites=["399986"], save=False, account_type="fund")
    return reports_base.build_plan_payload(plan)


def test_pdf_index(index_payload):
    import reports_charts
    import reports_pdf
    charts = reports_charts.make_index_charts(index_payload)
    r = reports_pdf.generate_index_pdf(index_payload, charts)
    assert r["ok"] is True, r.get("reason") or r.get("qa")
    assert r["qa"]["magic"] == "pdf"


def test_pdf_plan_and_compare(plan_payload):
    import reports_charts
    import reports_pdf
    charts = reports_charts.make_plan_charts(plan_payload["plan"])
    r = reports_pdf.generate_plan_pdf(plan_payload, charts)
    assert r["ok"] is True, r.get("reason") or r.get("qa")
    cp = reports_base.build_compare_payload(["000300", "000905"])
    r2 = reports_pdf.generate_compare_pdf(cp)
    assert r2["ok"] is True, r2.get("reason") or r2.get("qa")


def test_ppt_index_and_plan(index_payload, plan_payload):
    import reports_charts
    import reports_ppt
    charts = reports_charts.make_index_charts(index_payload)
    r = reports_ppt.generate_index_ppt(index_payload, charts)
    assert r["ok"] is True, r.get("reason") or r.get("qa")
    assert r["slides"] >= 5
    # 重新打开验证页数与东亚字体设置
    from pptx import Presentation
    from pptx.oxml.ns import qn
    prs = Presentation(r["path"])
    assert len(prs.slides._sldIdLst) == r["slides"]
    found_ea = False
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    if run._r.find(qn("a:rPr")) is not None and \
                            run._r.find(qn("a:rPr")).find(qn("a:ea")) is not None:
                        found_ea = True
    assert found_ea, "PPT中未设置东亚字体"

    pcharts = reports_charts.make_plan_charts(plan_payload["plan"])
    r2 = reports_ppt.generate_plan_ppt(plan_payload, pcharts)
    assert r2["ok"] is True and r2["slides"] >= 4
    cp = reports_base.build_compare_payload(["000300", "399006"])
    r3 = reports_ppt.generate_compare_ppt(cp)
    assert r3["ok"] is True


def test_plan_md_report_shows_vehicle(plan_payload):
    import reports_md
    r = reports_md.generate_plan_report(plan_payload)
    assert "联接A类" in r["content"]
    assert "460300" in r["content"]
    assert "无需股票账户" in r["content"]
    assert reports_qa.find_bad_tokens(r["content"]) == []
    r_qa = reports_qa.validate_report(r["path"])
    assert r_qa["ok"] is True


def test_plan_docx_excel_vehicle(plan_payload):
    import reports_excel
    import reports_word
    r1 = reports_word.generate_plan_docx(plan_payload)
    assert reports_qa.validate_report(r1["path"])["ok"] is True
    r2 = reports_excel.generate_plan_excel(plan_payload)
    assert reports_qa.validate_report(r2["path"])["ok"] is True


# ──────────────────────────────────────────── CLI 接线

def test_cli_plan_fund_with_reports():
    import index_cli
    rc = index_cli.main(["plan", "--account", "fund", "--capital", "50000",
                         "--satellites", "399986", "--formats", "md,pdf,pptx",
                         "--json"])
    assert rc == 0


def test_cli_report_pdf_pptx():
    import index_cli
    rc = index_cli.main(["report", "000300", "--formats", "pdf,pptx", "--json"])
    assert rc == 0

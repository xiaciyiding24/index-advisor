# -*- coding: utf-8 -*-
"""Word报告（python-docx）：单指数/对比/方案 → 正式文档。

样式约定：中文正文宋体(eastAsia)+西文Calibri，标题加粗；表格浅色表头。
"""
from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

import reports_base

HEAD_COLOR = "2C3E50"


def _set_eastasia(font_owner, text="宋体"):
    """设中文字体：先确保rPr/rFonts存在（font.name赋值会创建），再设eastAsia。"""
    font_owner.font.name = "Calibri"
    rpr = font_owner._element.get_or_add_rPr()
    rpr.get_or_add_rFonts().set(qn("w:eastAsia"), text)


def _setup(doc: Document):
    style = doc.styles["Normal"]
    _set_eastasia(style)
    style.font.size = Pt(10.5)
    for i, sz in ((1, 16), (2, 13)):
        h = doc.styles[f"Heading {i}"]
        _set_eastasia(h, "黑体")
        h.font.color.rgb = RGBColor(0x2C, 0x3E, 0x50)
        h.font.size = Pt(sz)


def _para(doc, text, bold=False, size=None, align=None, color=None, italic=False):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    _set_eastasia(run)
    if size:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    if align:
        p.alignment = align
    return p


def _table(doc, headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for j, h in enumerate(headers):
        cell = t.rows[0].cells[j]
        cell.text = str(h)
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
    for row in rows:
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = str(v)
    return t


def _fmt(v, suffix=""):
    return "—" if v is None else (f"{v}{suffix}" if isinstance(v, (int, float)) else str(v))


def generate_index_docx(payload: dict, chart_paths: dict = None) -> dict:
    doc = Document()
    _setup(doc)
    code, name = payload.get("code"), payload.get("name")

    _para(doc, f"{name}（{code}）指数深度分析报告", bold=True, size=17,
          align=WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, f"生成时间：{payload.get('generated_at')} ｜ 分类：{payload.get('category')}",
          size=9, align=WD_ALIGN_PARAGRAPH.CENTER, color="666666")
    _para(doc, reports_base.DISCLAIMER, size=8.5, color="999999",
          align=WD_ALIGN_PARAGRAPH.CENTER)

    val = payload.get("valuation", {})
    doc.add_heading("一、估值与档位", level=1)
    pct = val.get("pe_percentile") or {}
    _para(doc, f"PE(TTM) {_fmt(val.get('pe_ttm'))}｜PB {_fmt(val.get('pb'))}"
               f"｜股息率 {_fmt(val.get('div_yield'), '%')}｜档位：{val.get('tier') or '—'}")
    _para(doc, "PE分位：" + ("；".join(f"{k} {v}%" for k, v in pct.items()) or "不可用")
          + f"（{val.get('pe_percentile_source') or '—'}）", size=9.5)
    _para(doc, val.get("note") or "", size=9.5, color="555555")

    prof = payload.get("profile") or {}
    if prof.get("ok"):
        doc.add_heading("二、纵向画像", level=1)
        risk = prof.get("risk", {})
        rets = prof.get("returns", {})
        _table(doc, ["区间", "收益%"],
               [[rets[k]["label"], rets[k]["return_pct"]]
                for k in ("1m", "3m", "6m", "1y", "3y") if k in rets])
        yearly = prof.get("yearly_returns") or {}
        if yearly:
            _para(doc, "分年收益：" + " ｜ ".join(f"{y}: {r}%" for y, r in yearly.items()),
                  size=9.5)
        _para(doc, f"波动率 {_fmt(risk.get('volatility_pct'), '%')}（{risk.get('volatility_level')}）"
                   f"｜最大回撤 {_fmt(risk.get('max_drawdown', {}).get('mdd_pct'), '%')}"
                   f"｜夏普 {_fmt(risk.get('sharpe'))}｜胜率 {_fmt(risk.get('win_rate_pct'), '%')}",
              size=9.5)

    exp = payload.get("expected") or {}
    if exp.get("ok"):
        doc.add_heading("三、未来预期收益（Bogle三因子）", level=1)
        rows = []
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"), ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            rows.append([label, _fmt(s.get("pe_target"))]
                        + [_fmt((s.get(h) or {}).get("expected_return_pct"), "%")
                           for h in ("1", "3", "5")])
        _table(doc, ["情景", "目标PE", "1年", "3年", "5年"], rows)
        _para(doc, "；".join(exp.get("caveats", [])[:2]), size=8.5, color="999999")

    mc = payload.get("montecarlo") or {}
    if mc.get("ok"):
        doc.add_heading("四、Monte Carlo模拟", level=1)
        rows = []
        for h, s in mc.get("horizons", {}).items():
            if "skipped" in s:
                continue
            rows.append([h, _fmt(s.get("p5_pct"), "%"), _fmt(s.get("median_pct"), "%"),
                         _fmt(s.get("p75_pct"), "%"), _fmt(s.get("p95_pct"), "%"),
                         _fmt(s.get("prob_loss_pct"), "%")])
        _table(doc, ["期限", "p5", "中位", "p75", "p95", "亏损概率"], rows)

    bt = payload.get("backtest") or {}
    if bt.get("ok"):
        doc.add_heading("五、定投策略回测", level=1)
        res = bt.get("results", {})
        rows = []
        if "plain" in res:
            rows.append(["固定定投", res["plain"]["total_invested"],
                         res["plain"]["final_value"], res["plain"]["total_return_pct"]])
        if "valuation" in res:
            rows.append(["估值分位纪律", res["valuation"]["total_invested"],
                         res["valuation"]["final_value"], res["valuation"]["total_return_pct"]])
        _table(doc, ["策略", "投入", "期末价值", "收益%"], rows)
        if "conclusion" in bt:
            _para(doc, bt["conclusion"], size=9.5)

    sel = payload.get("etf_selection") or {}
    if sel.get("ok"):
        doc.add_heading("六、同指数ETF选基", level=1)
        rows = [[r.get("rank"), r.get("code"), r.get("name"), r.get("company"),
                 _fmt(r.get("scale_yi")), _fmt(r.get("fee_total_pct")),
                 _fmt(r.get("te_nav_ann_pct")), _fmt(r.get("composite"))]
                for r in sel.get("rows", [])]
        _table(doc, ["排名", "代码", "名称", "公司", "规模亿", "费率%", "TE%", "综合分"], rows)
        if sel.get("recommendation"):
            _para(doc, "推荐：" + sel["recommendation"], bold=True, size=9.5)

    sig = payload.get("signal") or {}
    if sig.get("ok"):
        doc.add_heading("七、当前操作信号", level=1)
        _para(doc, f"估值档位：{sig.get('tier')} → {sig.get('dca', {}).get('action')}"
                   f"（×{sig.get('dca', {}).get('multiple')}）", bold=True)
        if sig.get("erp_advice"):
            _para(doc, f"股债性价比：{sig['erp_advice']}", size=9.5)

    for tag, path in (chart_paths or {}).items():
        if path and os.path.exists(path):
            doc.add_picture(path, width=Cm(15))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    out = reports_base.output_path("index_report", "docx", code)
    doc.save(out)
    return {"ok": True, "path": out}


def generate_compare_docx(payload: dict) -> dict:
    doc = Document()
    _setup(doc)
    _para(doc, "指数横向对比报告", bold=True, size=17, align=WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, reports_base.DISCLAIMER, size=8.5, color="999999",
          align=WD_ALIGN_PARAGRAPH.CENTER)
    rows_out = []
    for r in (payload.get("compare") or {}).get("rows", []):
        rets = r.get("returns") or {}
        g = lambda k: (rets.get(k) or {}).get("return_pct", "—")  # noqa: E731
        rows_out.append([f"{r.get('name')}({r.get('code')})", g("1y"),
                         _fmt(r.get("volatility_pct")), _fmt(r.get("max_drawdown_pct")),
                         _fmt(r.get("sharpe")), _fmt(r.get("pe_ttm")),
                         _fmt(r.get("pe_percentile_5y")), r.get("tier") or "—",
                         _fmt(r.get("expected_5y_neutral_pct"))])
    _table(doc, ["指数", "1年%", "波动%", "回撤%", "夏普", "PE", "分位", "档位", "预期5年%"],
           rows_out)
    rolling = payload.get("rolling")
    if rolling and rolling.get("ok"):
        doc.add_heading("收益差距分析", level=1)
        _para(doc, f"{rolling['a_name']} vs {rolling['b_name']}：当前差 "
                   f"{rolling['current_spread_pct']}%，z={rolling['zscore']}"
                   + ("，差距处历史极端" if rolling.get("extreme") else ""))
        _para(doc, rolling.get("interpretation") or "", size=9.5)
    out = reports_base.output_path("compare_report", "docx",
                                   "_".join((payload.get("codes") or [])[:4]))
    doc.save(out)
    return {"ok": True, "path": out}


def generate_plan_docx(payload: dict, chart_paths: dict = None) -> dict:
    doc = Document()
    _setup(doc)
    plan = payload.get("plan", {})
    _para(doc, f"{plan.get('name')}（{plan.get('plan_id')}）", bold=True, size=17,
          align=WD_ALIGN_PARAGRAPH.CENTER)
    _para(doc, f"风险档：{plan.get('risk_label')} ｜ "
               f"{plan.get('account_label') or '场内ETF组合'} ｜ 股 "
               f"{plan['allocations']['equity']:.0%} 债 {plan['allocations']['bond']:.0%} "
               f"金 {plan['allocations']['gold']:.0%}",
          align=WD_ALIGN_PARAGRAPH.CENTER, size=10)
    rows = []
    for p in plan.get("positions", []):
        v = reports_base.position_vehicle(p)
        sig = p.get("dca_signal") or {}
        rows.append([p.get("role"), p.get("index_name"), v["type_label"],
                     v["display"], p.get("company"), f"{p['weight']:.1%}",
                     p.get("amount", "—"), p.get("dca_monthly", "—"),
                     sig.get("action") or "—"])
    _table(doc, ["角色", "指数", "类型", "标的", "公司", "权重", "金额", "月投", "信号"], rows)
    notes = []
    for p in plan.get("positions", []):
        if p.get("ac_verdict"):
            notes.append(f"· {p.get('fund_name')}：{p['ac_verdict']}")
        if p.get("note"):
            notes.append(f"· {p.get('index_name')}：{p['note']}")
    if notes:
        doc.add_heading("标的说明", level=1)
        for n in notes:
            _para(doc, n, size=9)
    doc.add_heading("纪律规则", level=1)
    for k, v in (plan.get("rules") or {}).items():
        _para(doc, f"· {k}：{v}", size=9.5)
    for tag, path in (chart_paths or {}).items():
        if path and os.path.exists(path):
            doc.add_picture(path, width=Cm(12))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    out = reports_base.output_path("plan_report", "docx", plan.get("plan_id", ""))
    doc.save(out)
    return {"ok": True, "path": out}

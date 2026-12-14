# -*- coding: utf-8 -*-
"""PPT报告（python-pptx）：单指数/对比/方案 → 16:9演示文稿。

文字纪律：所有run同时设置西文(Microsoft YaHei)与东亚(微软雅黑)字体，
防PPT打开后中文回退成默认衬线/乱码；数值一律经 reports_qa.fmt 防空值。
"""
from __future__ import annotations

import os

import reports_base
import reports_qa

EA_FONT = "微软雅黑"
LATIN_FONT = "Microsoft YaHei"

MAX_TABLE_ROWS = 9  # 含表头；超出截断，防溢出


def _pptx():
    try:
        import pptx  # noqa: F401
        return True
    except ImportError:
        return False


def _set_run(run, size=14, bold=False, color=None):
    from pptx.oxml.ns import qn
    from pptx.util import Pt
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = LATIN_FONT
    if color:
        from pptx.dml.color import RGBColor
        run.font.color.rgb = RGBColor.from_string(color)
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", EA_FONT)


def _textbox(slide, x, y, w, h):
    from pptx.util import Emu
    tb = slide.shapes.add_textbox(Emu(int(x)), Emu(int(y)), Emu(int(w)), Emu(int(h)))
    tb.text_frame.word_wrap = True
    return tb


def _add_text(slide, x, y, w, h, text, size=14, bold=False, color=None,
              align=None, line_spacing=1.15):
    tb = _textbox(slide, x, y, w, h)
    tf = tb.text_frame
    lines = str(text).split("\n") if text else [""]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = line_spacing
        if align:
            from pptx.enum.text import PP_ALIGN
            p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER,
                           "r": PP_ALIGN.RIGHT}[align]
        run = p.add_run()
        run.text = reports_qa.safe_text(line, "")
        _set_run(run, size, bold, color)
    return tb


def _add_title_slide(prs, title: str, subtitle: str):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    W, H = prs.slide_width, prs.slide_height
    _add_text(slide, W * 0.08, H * 0.34, W * 0.84, H * 0.18, title,
              size=34, bold=True, color="1A2A3A", align="c")
    _add_text(slide, W * 0.08, H * 0.55, W * 0.84, H * 0.1, subtitle,
              size=14, color="666666", align="c")
    _add_text(slide, W * 0.08, H * 0.86, W * 0.84, H * 0.08,
              reports_base.DISCLAIMER, size=9, color="999999", align="c")
    return slide


def _add_section_slide(prs, title: str):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _add_text(slide, prs.slide_width * 0.06, prs.slide_height * 0.05,
              prs.slide_width * 0.88, prs.slide_height * 0.09,
              title, size=22, bold=True, color="2C3E50")
    return slide


def _add_bullets(slide, x, y, w, h, items, size=13, color="333333"):
    tb = _textbox(slide, x, y, w, h)
    tf = tb.text_frame
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 1.2
        run = p.add_run()
        run.text = "· " + reports_qa.safe_text(item, "")
        _set_run(run, size=size, color=color)
    return tb


def _fill_cell(cell, text, size=10.5, bold=False, color=None, center=False):
    cell.text = ""
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    if center:
        from pptx.enum.text import PP_ALIGN
        p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = reports_qa.safe_text(text)
    _set_run(run, size=size, bold=bold, color=color)


def _add_table(slide, x, y, w, h, headers, rows):
    from pptx.util import Emu
    rows = rows[: MAX_TABLE_ROWS - 1]
    gfx = slide.shapes.add_table(len(rows) + 1, len(headers),
                                 Emu(int(x)), Emu(int(y)), Emu(int(w)), Emu(int(h)))
    table = gfx.table
    for j, htext in enumerate(headers):
        _fill_cell(table.cell(0, j), htext, size=10.5, bold=True, color="FFFFFF",
                   center=True)
    from pptx.dml.color import RGBColor
    for j in range(len(headers)):
        table.cell(0, j).fill.solid()
        table.cell(0, j).fill.fore_color.rgb = RGBColor.from_string("2C3E50")
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            _fill_cell(table.cell(i, j), val, size=10)
    return table


def _add_picture_slide(prs, title: str, img_path: str, caption: str = ""):
    if not img_path or not os.path.exists(img_path):
        return None
    slide = _add_section_slide(prs, title)
    W, H = prs.slide_width, prs.slide_height
    try:
        from pptx.util import Emu
        # 只给宽度，python-pptx按原始宽高比自动算高，防拉伸变形
        pic_w = Emu(int(W * 0.72))
        left = Emu(int((W - int(W * 0.72)) / 2))
        top = Emu(int(H * 0.18))
        slide.shapes.add_picture(img_path, left, top, width=pic_w)
    except Exception:
        return None
    if caption:
        _add_text(slide, W * 0.1, H * 0.86, W * 0.8, H * 0.08, caption,
                  size=9, color="888888", align="c")
    return slide


def _save(prs, path: str) -> dict:
    prs.save(path)
    qa = reports_qa.validate_report(path)
    return {"ok": qa["ok"], "path": path, "qa": qa,
            "slides": len(prs.slides._sldIdLst)}


def _new_prs():
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def _fmt(v, suffix=""):
    return reports_qa.fmt(v, suffix)


# ──────────────────────────────────────────── 单指数深度PPT

def generate_index_ppt(payload: dict, chart_paths: dict = None) -> dict:
    if not _pptx():
        return {"ok": False, "reason": "python-pptx 未安装"}
    prs = _new_prs()
    code, name = payload.get("code"), payload.get("name")
    _add_title_slide(prs, f"{reports_qa.safe_text(name)}（{code}）指数深度分析",
                     f"生成时间：{payload.get('generated_at', '')} ｜ "
                     f"分类：{reports_qa.safe_text(payload.get('category'))}")

    # 估值
    val = payload.get("valuation") or {}
    slide = _add_section_slide(prs, "估值与档位")
    items = [f"PE(TTM) {_fmt(val.get('pe_ttm'))} ｜ PB {_fmt(val.get('pb'))} ｜ "
             f"股息率 {_fmt(val.get('div_yield'), '%')}",
             f"当前档位：{reports_qa.safe_text(val.get('tier'))}（{reports_qa.safe_text(val.get('pe_percentile_source'))}）"]
    pct = val.get("pe_percentile") or {}
    if pct:
        items.append("PE分位：" + "；".join(f"{k} {reports_qa.fmt_pct(v, 1)}"
                                           for k, v in pct.items()))
    if val.get("note"):
        items.append(reports_qa.safe_text(val["note"]))
    _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.2,
                 prs.slide_width * 0.84, prs.slide_height * 0.6, items)

    # 纵向画像
    prof = payload.get("profile") or {}
    if prof.get("ok"):
        slide = _add_section_slide(prs, "纵向画像：区间收益")
        rets = prof.get("returns") or {}
        rows = [[rets[k]["label"], _fmt(rets[k].get("return_pct"), "%")]
                for k in ("ytd", "1m", "3m", "6m", "1y", "3y") if k in rets]
        if rows:
            _add_table(slide, prs.slide_width * 0.08, prs.slide_height * 0.18,
                       prs.slide_width * 0.5, prs.slide_height * 0.55,
                       ["区间", "收益"], rows)
        risk = prof.get("risk") or {}
        mdd = risk.get("max_drawdown") or {}
        _add_bullets(slide, prs.slide_width * 0.62, prs.slide_height * 0.2,
                     prs.slide_width * 0.34, prs.slide_height * 0.5,
                     [f"波动率 {_fmt(risk.get('volatility_pct'), '%')}（{reports_qa.safe_text(risk.get('volatility_level'))}）",
                      f"最大回撤 {_fmt(mdd.get('mdd_pct'), '%')}",
                      f"夏普 {_fmt(risk.get('sharpe'))} ｜ 卡玛 {_fmt(risk.get('calmar'))}",
                      f"胜率 {_fmt(risk.get('win_rate_pct'), '%')}"], size=12)

    # 预期收益
    exp = payload.get("expected") or {}
    if exp.get("ok"):
        slide = _add_section_slide(prs, "未来预期收益（Bogle三因子）")
        rows = []
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"),
                          ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            rows.append([label, _fmt(s.get("pe_target"))]
                        + [_fmt((s.get(h) or {}).get("expected_return_pct"), "%")
                           for h in ("1", "3", "5")])
        _add_table(slide, prs.slide_width * 0.08, prs.slide_height * 0.2,
                   prs.slide_width * 0.84, prs.slide_height * 0.32,
                   ["情景", "目标PE", "1年", "3年", "5年"], rows)
        caveats = exp.get("caveats") or []
        if caveats:
            _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.58,
                         prs.slide_width * 0.84, prs.slide_height * 0.25,
                         [caveats[0]], size=10)

    # Monte Carlo
    mc = payload.get("montecarlo") or {}
    if mc.get("ok"):
        rows = [[h, _fmt(s.get("p5_pct"), "%"), _fmt(s.get("median_pct"), "%"),
                 _fmt(s.get("p95_pct"), "%"), _fmt(s.get("prob_loss_pct"), "%")]
                for h, s in (mc.get("horizons") or {}).items() if "skipped" not in s]
        if rows:
            slide = _add_section_slide(prs, "Monte Carlo 未来收益分布")
            _add_table(slide, prs.slide_width * 0.08, prs.slide_height * 0.2,
                       prs.slide_width * 0.84, prs.slide_height * 0.4,
                       ["期限", "p5", "中位", "p95", "亏损概率"], rows)

    # 选基
    sel = payload.get("etf_selection") or {}
    if sel.get("ok") and sel.get("rows"):
        slide = _add_section_slide(prs, "同指数ETF选基")
        rows = [[r.get("rank"), r.get("code"), reports_qa.safe_text(r.get("name")),
                 reports_qa.safe_text(r.get("company")), _fmt(r.get("scale_yi")),
                 _fmt(r.get("fee_total_pct")), _fmt(r.get("composite"))]
                for r in sel["rows"][:8]]
        _add_table(slide, prs.slide_width * 0.08, prs.slide_height * 0.18,
                   prs.slide_width * 0.84, prs.slide_height * 0.5,
                   ["排名", "代码", "名称", "公司", "规模亿", "费率%", "综合分"], rows)
        if sel.get("recommendation"):
            _add_text(slide, prs.slide_width * 0.08, prs.slide_height * 0.74,
                      prs.slide_width * 0.84, prs.slide_height * 0.12,
                      "推荐：" + reports_qa.safe_text(sel["recommendation"]),
                      size=12, bold=True, color="C0392B")

    # 信号
    sig = payload.get("signal") or {}
    if sig.get("ok"):
        slide = _add_section_slide(prs, "当前操作信号")
        dca = sig.get("dca") or {}
        items = [f"估值档位：{reports_qa.safe_text(sig.get('tier'))} → "
                 f"{reports_qa.safe_text(dca.get('action'))}（×{_fmt(dca.get('multiple'))}）"]
        if sig.get("erp_advice"):
            items.append("股债性价比：" + reports_qa.safe_text(sig["erp_advice"]))
        _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.22,
                     prs.slide_width * 0.84, prs.slide_height * 0.4, items, size=14)

    # 图表页
    for tag, title in (("returns", "区间收益"), ("price", "价格与PE"),
                       ("drawdown", "回撤走势")):
        _add_picture_slide(prs, title, (chart_paths or {}).get(tag))

    out = reports_base.output_path("index_report", "pptx", code)
    return _save(prs, out)


# ──────────────────────────────────────────── 对比PPT

def generate_compare_ppt(payload: dict) -> dict:
    if not _pptx():
        return {"ok": False, "reason": "python-pptx 未安装"}
    prs = _new_prs()
    _add_title_slide(prs, "指数横向对比", "，".join(payload.get("codes") or []))
    rows_out = []
    for r in (payload.get("compare") or {}).get("rows", []):
        rets = r.get("returns") or {}
        rows_out.append([f"{reports_qa.safe_text(r.get('name'))}", _fmt((rets.get("1y") or {}).get("return_pct")),
                         _fmt(r.get("volatility_pct")), _fmt(r.get("max_drawdown_pct")),
                         _fmt(r.get("sharpe")), _fmt(r.get("pe_ttm")),
                         reports_qa.safe_text(r.get("tier")),
                         _fmt(r.get("expected_5y_neutral_pct"))])
    if rows_out:
        slide = _add_section_slide(prs, "核心指标对比")
        _add_table(slide, prs.slide_width * 0.05, prs.slide_height * 0.16,
                   prs.slide_width * 0.9, prs.slide_height * 0.6,
                   ["指数", "1年%", "波动%", "回撤%", "夏普", "PE", "档位", "预期5年%"],
                   rows_out)
    rolling = payload.get("rolling")
    if rolling and rolling.get("ok"):
        slide = _add_section_slide(prs, "收益差距分析")
        _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.2,
                     prs.slide_width * 0.84, prs.slide_height * 0.5,
                     [f"{reports_qa.safe_text(rolling.get('a_name'))} vs "
                      f"{reports_qa.safe_text(rolling.get('b_name'))}：当前差 "
                      f"{_fmt(rolling.get('current_spread_pct'))}%，z={_fmt(rolling.get('zscore'))}"
                      + ("，差距处历史极端" if rolling.get("extreme") else ""),
                      reports_qa.safe_text(rolling.get("interpretation"), "")], size=13)
    out = reports_base.output_path("compare_report", "pptx",
                                   "_".join((payload.get("codes") or [])[:4]))
    return _save(prs, out)


# ──────────────────────────────────────────── 方案PPT

def generate_plan_ppt(payload: dict, chart_paths: dict = None) -> dict:
    if not _pptx():
        return {"ok": False, "reason": "python-pptx 未安装"}
    prs = _new_prs()
    plan = payload.get("plan", {})
    alloc = plan.get("allocations") or {}
    _add_title_slide(
        prs,
        f"{reports_qa.safe_text(plan.get('name'))}（{reports_qa.safe_text(plan.get('plan_id'))}）",
        f"风险档：{reports_qa.safe_text(plan.get('risk_label'))} ｜ "
        f"{reports_qa.safe_text(plan.get('account_label'))}")

    # 配置总览
    slide = _add_section_slide(prs, "配置总览")
    _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.18,
                 prs.slide_width * 0.84, prs.slide_height * 0.3,
                 [f"权益 {reports_qa.fmt(alloc.get('equity') and alloc['equity'] * 100, '%', 0)} ｜ "
                  f"债券 {reports_qa.fmt(alloc.get('bond') and alloc['bond'] * 100, '%', 0)} ｜ "
                  f"黄金 {reports_qa.fmt(alloc.get('gold') and alloc['gold'] * 100, '%', 0)}",
                  f"本金：{reports_qa.fmt_int(plan.get('capital'))} ｜ 月定投：{reports_qa.fmt_int(plan.get('monthly_dca'))}",
                  f"账户形态：{reports_qa.safe_text(plan.get('account_label'))}"], size=14)

    # 持仓表
    slide = _add_section_slide(prs, "持仓明细")
    rows = []
    for p in (plan.get("positions") or [])[:8]:
        v = reports_base.position_vehicle(p)
        sig = p.get("dca_signal") or {}
        rows.append([p.get("role"), reports_qa.safe_text(p.get("index_name")),
                     v["type_label"], v["display"],
                     reports_qa.fmt(p.get("weight") and p["weight"] * 100, "%", 1),
                     reports_qa.fmt_int(p.get("amount")),
                     reports_qa.safe_text(sig.get("action"))])
    if rows:
        _add_table(slide, prs.slide_width * 0.05, prs.slide_height * 0.16,
                   prs.slide_width * 0.9, prs.slide_height * 0.55,
                   ["角色", "指数", "类型", "标的", "权重", "金额", "信号"], rows)

    # 标的说明（A/C与兜底）
    notes = []
    for p in plan.get("positions", []):
        if p.get("ac_verdict"):
            notes.append(f"{reports_qa.safe_text(p.get('fund_name'))}："
                         f"{reports_qa.safe_text(p['ac_verdict'])}")
        if p.get("note"):
            notes.append(f"{reports_qa.safe_text(p.get('index_name'))}："
                         f"{reports_qa.safe_text(p['note'])}")
    if notes:
        slide = _add_section_slide(prs, "标的说明")
        _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.18,
                     prs.slide_width * 0.84, prs.slide_height * 0.6,
                     notes[:6], size=11)

    # 纪律
    slide = _add_section_slide(prs, "纪律规则")
    _add_bullets(slide, prs.slide_width * 0.08, prs.slide_height * 0.18,
                 prs.slide_width * 0.84, prs.slide_height * 0.6,
                 [f"{k}：{reports_qa.safe_text(v)}"
                  for k, v in (plan.get("rules") or {}).items()], size=12)

    _add_picture_slide(prs, "仓位配置", (chart_paths or {}).get("alloc"))

    out = reports_base.output_path("plan_report", "pptx", plan.get("plan_id", ""))
    return _save(prs, out)

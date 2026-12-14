# -*- coding: utf-8 -*-
"""PDF报告（reportlab）：单指数/对比/方案 → 矢量PDF。

字体纪律：必须注册到CJK TrueType字体才生成（找不到中文字体时返回ok=False，
绝不出方块字报告）；数值一律经 reports_qa.fmt 防空值。
"""
from __future__ import annotations

import os

import reports_base
import reports_qa

FONT_NAME = "IA-CJK"
_FONT_OK = None  # 三态：None未试/True/False

_FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\msyh.ttc", 0),      # 微软雅黑
    (r"C:\Windows\Fonts\simhei.ttf", None),  # 黑体
    (r"C:\Windows\Fonts\simsun.ttc", 0),     # 宋体
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", 0),
]


def ensure_font() -> bool:
    """注册中文字体（幂等）。失败返回False——调用方必须降级而不是出乱码。"""
    global _FONT_OK
    if _FONT_OK is not None:
        return _FONT_OK
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        for path, sub in _FONT_CANDIDATES:
            if not os.path.exists(path):
                continue
            try:
                if path.lower().endswith(".ttc"):
                    pdfmetrics.registerFont(TTFont(FONT_NAME, path, subfontIndex=sub or 0))
                else:
                    pdfmetrics.registerFont(TTFont(FONT_NAME, path))
                _FONT_OK = True
                break
            except Exception:
                continue
        _FONT_OK = bool(_FONT_OK)
    except ImportError:
        _FONT_OK = False
    return _FONT_OK


def _styles():
    from reportlab.lib.styles import ParagraphStyle
    return {
        "title": ParagraphStyle("t", fontName=FONT_NAME, fontSize=19, leading=26,
                                alignment=1, textColor="#1a2a3a", spaceAfter=4),
        "meta": ParagraphStyle("m", fontName=FONT_NAME, fontSize=8.5, leading=13,
                               alignment=1, textColor="#777777"),
        "h1": ParagraphStyle("h1", fontName=FONT_NAME, fontSize=13.5, leading=18,
                             textColor="#2C3E50", spaceBefore=12, spaceAfter=5),
        "body": ParagraphStyle("b", fontName=FONT_NAME, fontSize=10, leading=15,
                               textColor="#222222"),
        "small": ParagraphStyle("s", fontName=FONT_NAME, fontSize=8.5, leading=12,
                                textColor="#555555"),
        "disclaimer": ParagraphStyle("d", fontName=FONT_NAME, fontSize=8, leading=11,
                                     textColor="#999999", alignment=1),
    }


def _table(headers: list, rows: list):
    from reportlab.lib import colors
    from reportlab.platypus import Table
    from reportlab.platypus import TableStyle
    data = [[reports_qa.safe_text(h) for h in headers]] + [
        [reports_qa.safe_text(c) for c in row] for row in rows]
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
        ("FONTSIZE", (0, 0), (-1, 0), 9.5),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c2cc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def _img(path: str, width_cm: float = 15.5):
    """按比例嵌入图表PNG（ImageReader取原始宽高比，防拉伸变形）。"""
    if not path or not os.path.exists(path):
        return None
    from reportlab.lib.units import cm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Image
    try:
        w, h = ImageReader(path).getSize()
        if not w or not h:
            return None
        width = width_cm * cm
        return Image(path, width=width, height=width * h / w)
    except Exception:
        return None


def _doc(path: str):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate
    from reportlab.lib.units import cm
    return SimpleDocTemplate(path, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                             topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                             title="index-advisor 报告", author="index-advisor")


def _spacer(h=6):
    from reportlab.platypus import Spacer
    return Spacer(1, h)


def _save(story, path: str) -> dict:
    d = _doc(path)
    d.build(story)
    qa = reports_qa.validate_report(path)
    return {"ok": qa["ok"], "path": path, "qa": qa}


def _fmt(v, suffix=""):
    return reports_qa.fmt(v, suffix)


# ──────────────────────────────────────────── 单指数深度报告

def generate_index_pdf(payload: dict, chart_paths: dict = None) -> dict:
    if not ensure_font():
        return {"ok": False, "reason": "未找到可用中文字体（msyh/simhei/NotoCJK），"
                                       "为避免乱码已跳过PDF生成"}
    from reportlab.platypus import Paragraph
    S = _styles()
    code, name = payload.get("code"), payload.get("name")
    story = [Paragraph(f"{reports_qa.safe_text(name)}（{code}）指数深度分析报告", S["title"]),
             Paragraph(f"生成时间：{payload.get('generated_at', '')} ｜ "
                       f"分类：{reports_qa.safe_text(payload.get('category'))}", S["meta"]),
             Paragraph(reports_base.DISCLAIMER, S["disclaimer"])]

    val = payload.get("valuation") or {}
    story.append(Paragraph("一、估值与档位", S["h1"]))
    pct = val.get("pe_percentile") or {}
    story.append(Paragraph(
        f"PE(TTM) {_fmt(val.get('pe_ttm'))}｜PB {_fmt(val.get('pb'))}｜"
        f"股息率 {_fmt(val.get('div_yield'), '%')}｜档位：{reports_qa.safe_text(val.get('tier'))}",
        S["body"]))
    if pct:
        story.append(Paragraph(
            "PE分位：" + "；".join(f"{k} {reports_qa.fmt_pct(v, 1)}" for k, v in pct.items())
            + f"（{reports_qa.safe_text(val.get('pe_percentile_source'))}）", S["small"]))
    if val.get("note"):
        story.append(Paragraph(reports_qa.safe_text(val["note"]), S["small"]))

    prof = payload.get("profile") or {}
    if prof.get("ok"):
        story.append(Paragraph("二、纵向画像", S["h1"]))
        rets = prof.get("returns") or {}
        story.append(_table(["区间", "收益%"],
                            [[rets[k]["label"], _fmt(rets[k].get("return_pct"))]
                             for k in ("1m", "3m", "6m", "1y", "3y") if k in rets]))
        risk = prof.get("risk") or {}
        mdd = risk.get("max_drawdown") or {}
        story.append(_spacer())
        story.append(Paragraph(
            f"波动率 {_fmt(risk.get('volatility_pct'), '%')}（{reports_qa.safe_text(risk.get('volatility_level'))}）｜"
            f"最大回撤 {_fmt(mdd.get('mdd_pct'), '%')}｜夏普 {_fmt(risk.get('sharpe'))}｜"
            f"胜率 {_fmt(risk.get('win_rate_pct'), '%')}", S["small"]))

    exp = payload.get("expected") or {}
    if exp.get("ok"):
        story.append(Paragraph("三、未来预期收益（Bogle三因子）", S["h1"]))
        rows = []
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"), ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            rows.append([label, _fmt(s.get("pe_target"))]
                        + [_fmt((s.get(h) or {}).get("expected_return_pct"), "%")
                           for h in ("1", "3", "5")])
        story.append(_table(["情景", "目标PE", "1年", "3年", "5年"], rows))
        caveats = exp.get("caveats") or []
        if caveats:
            story.append(Paragraph("；".join(reports_qa.safe_text(c) for c in caveats[:2]),
                                   S["small"]))

    mc = payload.get("montecarlo") or {}
    if mc.get("ok"):
        story.append(Paragraph("四、Monte Carlo模拟", S["h1"]))
        rows = [[h, _fmt(s.get("p5_pct"), "%"), _fmt(s.get("median_pct"), "%"),
                 _fmt(s.get("p75_pct"), "%"), _fmt(s.get("p95_pct"), "%"),
                 _fmt(s.get("prob_loss_pct"), "%")]
                for h, s in (mc.get("horizons") or {}).items() if "skipped" not in s]
        if rows:
            story.append(_table(["期限", "p5", "中位", "p75", "p95", "亏损概率"], rows))

    bt = payload.get("backtest") or {}
    if bt.get("ok"):
        story.append(Paragraph("五、定投策略回测", S["h1"]))
        res = bt.get("results") or {}
        rows = []
        if "plain" in res:
            rows.append(["固定定投", reports_qa.fmt_int(res["plain"].get("total_invested")),
                         reports_qa.fmt_int(res["plain"].get("final_value")),
                         _fmt(res["plain"].get("total_return_pct"), "%")])
        if "valuation" in res:
            rows.append(["估值分位纪律", reports_qa.fmt_int(res["valuation"].get("total_invested")),
                         reports_qa.fmt_int(res["valuation"].get("final_value")),
                         _fmt(res["valuation"].get("total_return_pct"), "%")])
        if rows:
            story.append(_table(["策略", "投入", "期末价值", "收益%"], rows))
        if bt.get("conclusion"):
            story.append(Paragraph(reports_qa.safe_text(bt["conclusion"]), S["small"]))

    sel = payload.get("etf_selection") or {}
    if sel.get("ok") and sel.get("rows"):
        story.append(Paragraph("六、同指数ETF选基", S["h1"]))
        rows = [[r.get("rank"), r.get("code"), reports_qa.safe_text(r.get("name")),
                 reports_qa.safe_text(r.get("company")), _fmt(r.get("scale_yi")),
                 _fmt(r.get("fee_total_pct")), _fmt(r.get("te_nav_ann_pct")),
                 _fmt(r.get("composite"))] for r in sel["rows"]]
        story.append(_table(["排名", "代码", "名称", "公司", "规模亿", "费率%", "TE%", "综合分"], rows))
        if sel.get("recommendation"):
            story.append(Paragraph("推荐：" + reports_qa.safe_text(sel["recommendation"]),
                                   S["body"]))

    sig = payload.get("signal") or {}
    if sig.get("ok"):
        story.append(Paragraph("七、当前操作信号", S["h1"]))
        dca = sig.get("dca") or {}
        story.append(Paragraph(
            f"估值档位：{reports_qa.safe_text(sig.get('tier'))} → "
            f"{reports_qa.safe_text(dca.get('action'))}（×{_fmt(dca.get('multiple'))}）",
            S["body"]))
        if sig.get("erp_advice"):
            story.append(Paragraph("股债性价比：" + reports_qa.safe_text(sig["erp_advice"]),
                                   S["small"]))

    for tag in ("returns", "price", "drawdown"):
        img = _img((chart_paths or {}).get(tag))
        if img is not None:
            story.append(_spacer(8))
            story.append(img)

    out = reports_base.output_path("index_report", "pdf", code)
    return _save(story, out)


# ──────────────────────────────────────────── 对比报告

def generate_compare_pdf(payload: dict) -> dict:
    if not ensure_font():
        return {"ok": False, "reason": "未找到可用中文字体，已跳过PDF生成"}
    from reportlab.platypus import Paragraph
    S = _styles()
    story = [Paragraph("指数横向对比报告", S["title"]),
             Paragraph(reports_base.DISCLAIMER, S["disclaimer"])]
    rows_out = []
    for r in (payload.get("compare") or {}).get("rows", []):
        rets = r.get("returns") or {}
        rows_out.append([
            f"{reports_qa.safe_text(r.get('name'))}({r.get('code')})",
            _fmt((rets.get("1y") or {}).get("return_pct")),
            _fmt(r.get("volatility_pct")), _fmt(r.get("max_drawdown_pct")),
            _fmt(r.get("sharpe")), _fmt(r.get("pe_ttm")),
            _fmt(r.get("pe_percentile_5y")), reports_qa.safe_text(r.get("tier")),
            _fmt(r.get("expected_5y_neutral_pct"))])
    if rows_out:
        story.append(_table(["指数", "1年%", "波动%", "回撤%", "夏普", "PE", "分位",
                             "档位", "预期5年%"], rows_out))
    rolling = payload.get("rolling")
    if rolling and rolling.get("ok"):
        story.append(Paragraph("收益差距分析", S["h1"]))
        story.append(Paragraph(
            f"{reports_qa.safe_text(rolling.get('a_name'))} vs "
            f"{reports_qa.safe_text(rolling.get('b_name'))}：当前差 "
            f"{_fmt(rolling.get('current_spread_pct'))}%，z={_fmt(rolling.get('zscore'))}"
            + ("，差距处历史极端" if rolling.get("extreme") else ""), S["body"]))
        if rolling.get("interpretation"):
            story.append(Paragraph(reports_qa.safe_text(rolling["interpretation"]),
                                   S["small"]))
    out = reports_base.output_path("compare_report", "pdf",
                                   "_".join((payload.get("codes") or [])[:4]))
    return _save(story, out)


# ──────────────────────────────────────────── 方案报告

def _plan_position_rows(plan: dict) -> list:
    rows = []
    for p in plan.get("positions", []):
        v = reports_base.position_vehicle(p)
        sig = p.get("dca_signal") or {}
        rows.append([p.get("role"), reports_qa.safe_text(p.get("index_name")),
                     v["type_label"], v["display"], reports_qa.safe_text(p.get("company")),
                     reports_qa.fmt(p.get("weight") and p["weight"] * 100, "%", 1),
                     reports_qa.fmt_int(p.get("amount")),
                     reports_qa.fmt_int(p.get("dca_monthly")),
                     reports_qa.safe_text(sig.get("action"))])
    return rows


def generate_plan_pdf(payload: dict, chart_paths: dict = None) -> dict:
    if not ensure_font():
        return {"ok": False, "reason": "未找到可用中文字体，已跳过PDF生成"}
    from reportlab.platypus import Paragraph
    S = _styles()
    plan = payload.get("plan", {})
    alloc = plan.get("allocations") or {}
    story = [
        Paragraph(f"{reports_qa.safe_text(plan.get('name'))}"
                  f"（{reports_qa.safe_text(plan.get('plan_id'))}）", S["title"]),
        Paragraph(f"风险档：{reports_qa.safe_text(plan.get('risk_label'))} ｜ "
                  f"{reports_qa.safe_text(plan.get('account_label'))} ｜ 股 "
                  f"{reports_qa.fmt(alloc.get('equity') and alloc['equity'] * 100, '%', 0)} 债 "
                  f"{reports_qa.fmt(alloc.get('bond') and alloc['bond'] * 100, '%', 0)} 金 "
                  f"{reports_qa.fmt(alloc.get('gold') and alloc['gold'] * 100, '%', 0)}",
                  S["meta"]),
        Paragraph(reports_base.DISCLAIMER, S["disclaimer"]),
        Paragraph("一、持仓明细", S["h1"]),
        _table(["角色", "指数", "类型", "标的", "公司", "权重", "金额", "月投", "信号"],
               _plan_position_rows(plan)),
    ]
    # A/C与渠道说明
    notes = []
    for p in plan.get("positions", []):
        if p.get("ac_verdict"):
            notes.append(f"· {reports_qa.safe_text(p.get('fund_name'))}："
                         f"{reports_qa.safe_text(p['ac_verdict'])}")
        if p.get("note"):
            notes.append(f"· {reports_qa.safe_text(p.get('index_name'))}："
                         f"{reports_qa.safe_text(p['note'])}")
    if notes:
        story.append(Paragraph("二、标的说明", S["h1"]))
        for n in notes:
            story.append(Paragraph(n, S["small"]))
    story.append(Paragraph("纪律规则", S["h1"]))
    for k, v in (plan.get("rules") or {}).items():
        story.append(Paragraph(f"· {k}：{reports_qa.safe_text(v)}", S["small"]))
    img = _img((chart_paths or {}).get("alloc"))
    if img is not None:
        story.append(_spacer(8))
        story.append(img)
    out = reports_base.output_path("plan_report", "pdf", plan.get("plan_id", ""))
    return _save(story, out)

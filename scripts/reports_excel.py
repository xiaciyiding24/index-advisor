# -*- coding: utf-8 -*-
"""Excel报告（openpyxl）：单指数/对比/方案 → 多sheet工作簿。"""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import reports_base

HEADER_FILL = PatternFill("solid", fgColor="2C3E50")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
TITLE_FONT = Font(bold=True, size=14)


def _sheet(wb, name, title, headers, rows, widths=None):
    ws = wb.create_sheet(name)
    ws.cell(1, 1, title).font = TITLE_FONT
    for j, h in enumerate(headers, 1):
        c = ws.cell(3, j, h)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center")
    for i, row in enumerate(rows, 4):
        for j, v in enumerate(row, 1):
            ws.cell(i, j, v)
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A4"
    return ws


def generate_index_excel(payload: dict) -> dict:
    wb = Workbook()
    wb.remove(wb.active)
    code, name = payload.get("code"), payload.get("name")

    val = payload.get("valuation", {})
    pct = val.get("pe_percentile") or {}
    _sheet(wb, "估值", f"{name}({code}) 估值",
           ["PE(TTM)", "PB", "股息率%", "档位"] + [f"PE分位{k}%" for k in pct],
           [[val.get("pe_ttm"), val.get("pb"), val.get("div_yield"), val.get("tier")]
            + [pct[k] for k in pct]],
           widths=[10, 8, 9, 10] + [12] * len(pct))

    prof = payload.get("profile") or {}
    if prof.get("ok"):
        risk = prof.get("risk", {})
        _sheet(wb, "风险画像", "风险与收益",
               ["波动率%", "波动等级", "最大回撤%", "当前距峰%", "夏普", "索提诺", "卡玛", "胜率%"],
               [[risk.get("volatility_pct"), risk.get("volatility_level"),
                 risk.get("max_drawdown", {}).get("mdd_pct"), risk.get("current_drawdown_pct"),
                 risk.get("sharpe"), risk.get("sortino"), risk.get("calmar"),
                 risk.get("win_rate_pct")]])
        yearly = prof.get("yearly_returns") or {}
        _sheet(wb, "分年收益", "分年收益%",
               list(yearly.keys()), [list(yearly.values())])

    exp = payload.get("expected") or {}
    if exp.get("ok"):
        rows = []
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"), ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            rows.append([label, s.get("pe_target"),
                         (s.get("1") or {}).get("expected_return_pct"),
                         (s.get("3") or {}).get("expected_return_pct"),
                         (s.get("5") or {}).get("expected_return_pct")])
        _sheet(wb, "预期收益", "三因子预期收益%（股息+增长+估值回归）",
               ["情景", "目标PE", "1年", "3年", "5年"], rows)

    mc = payload.get("montecarlo") or {}
    if mc.get("ok"):
        rows = []
        for h, s in mc.get("horizons", {}).items():
            if "skipped" in s:
                continue
            rows.append([h, s.get("p5_pct"), s.get("p25_pct"), s.get("median_pct"),
                         s.get("p75_pct"), s.get("p95_pct"), s.get("prob_loss_pct")])
        _sheet(wb, "MonteCarlo", "MC模拟（块Bootstrap）",
               ["期限", "p5%", "p25%", "中位%", "p75%", "p95%", "亏损概率%"], rows)

    sel = payload.get("etf_selection") or {}
    if sel.get("ok"):
        rows = [[r.get("rank"), r.get("code"), r.get("name"), r.get("company"),
                 r.get("scale_yi"), r.get("fee_total_pct"), r.get("te_nav_ann_pct"),
                 r.get("avg_amount_wan"), r.get("composite")] for r in sel.get("rows", [])]
        _sheet(wb, "ETF选基", "同指数ETF评分",
               ["排名", "代码", "名称", "公司", "规模亿", "费率%", "TE%", "日均成交万", "综合分"],
               rows, widths=[6, 8, 22, 12, 9, 8, 8, 12, 8])

    fd = payload.get("feeders") or {}
    if fd.get("ok") and fd.get("rows"):
        rows = []
        for r in fd.get("rows", []):
            rets = r.get("returns") or {}
            rows.append([r.get("code"), r.get("name"),
                         rets.get("6m"), rets.get("1y"), r.get("fee_total_pct"),
                         r.get("sales_service_pct")])
        _sheet(wb, "联接基金", "场外联接基金横比",
               ["代码", "名称", "近6月%", "近1年%", "合计费率%", "销售服务费%"], rows)

    out = reports_base.output_path("index_report", "xlsx", code)
    wb.save(out)
    return {"ok": True, "path": out}


def generate_compare_excel(payload: dict) -> dict:
    wb = Workbook()
    wb.remove(wb.active)
    rows = []
    for r in (payload.get("compare") or {}).get("rows", []):
        rets = r.get("returns") or {}
        g = lambda k: (rets.get(k) or {}).get("return_pct")  # noqa: E731
        rows.append([r.get("code"), r.get("name"), r.get("category"), g("3m"), g("1y"),
                     g("3y"), g("ytd"), r.get("volatility_pct"), r.get("max_drawdown_pct"),
                     r.get("sharpe"), r.get("pe_ttm"), r.get("pe_percentile_5y"),
                     r.get("tier"), r.get("expected_5y_neutral_pct")])
    _sheet(wb, "对比矩阵", "指数横向对比",
           ["代码", "名称", "分类", "近3月%", "近1年%", "近3年%", "YTD%", "波动%",
            "回撤%", "夏普", "PE", "分位", "档位", "预期5年%"],
           rows, widths=[9, 16, 8, 8, 8, 8, 8, 8, 8, 7, 7, 7, 9, 9])
    out = reports_base.output_path("compare_report", "xlsx",
                                   "_".join((payload.get("codes") or [])[:4]))
    wb.save(out)
    return {"ok": True, "path": out}


def generate_plan_excel(payload: dict) -> dict:
    wb = Workbook()
    wb.remove(wb.active)
    plan = payload.get("plan", {})
    rows = []
    for p in plan.get("positions", []):
        v = reports_base.position_vehicle(p)
        sig = p.get("dca_signal") or {}
        note = p.get("ac_verdict") if p.get("instrument_type") == "feeder" else sig.get("action")
        rows.append([p.get("role"), p.get("index_name"), v["type_label"], v["code"],
                     v["name"], p.get("company"), p.get("weight"),
                     p.get("amount"), p.get("dca_monthly"), p.get("fee_total_pct"),
                     note])
    _sheet(wb, "方案", f"{plan.get('name')}({plan.get('plan_id')}) ｜ "
           f"{plan.get('account_label', '场内ETF组合')}",
           ["角色", "指数", "类型", "代码", "名称", "公司", "权重", "金额", "月投",
            "费率%", "信号/A-C依据"],
           rows, widths=[9, 16, 9, 9, 24, 12, 8, 10, 8, 8, 30])
    out = reports_base.output_path("plan_report", "xlsx", plan.get("plan_id", ""))
    wb.save(out)
    return {"ok": True, "path": out}

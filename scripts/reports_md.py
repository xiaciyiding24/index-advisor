# -*- coding: utf-8 -*-
"""Markdown报告生成：单指数深度报告 / 横向对比报告 / 方案报告。"""
from __future__ import annotations

import reports_base
import reports_charts


def _fmt(v, suffix=""):
    return "—" if v is None else (f"{v}{suffix}" if isinstance(v, (int, float)) else str(v))


def generate_index_report(payload: dict, with_charts: bool = True) -> dict:
    code = payload["code"]
    name = payload["name"]
    val = payload.get("valuation", {})
    prof = payload.get("profile") or {}
    exp = payload.get("expected") or {}
    mc = payload.get("montecarlo") or {}
    bt = payload.get("backtest") or {}
    sel = payload.get("etf_selection") or {}
    fd = payload.get("feeders") or {}
    sig = payload.get("signal") or {}
    dq = payload.get("data_quality") or {}

    L = [f"# {name}（{code}）指数深度分析报告",
         "",
         f"> 生成时间：{payload.get('generated_at')} ｜ 分类：{payload.get('category')}",
         f"> {reports_base.DISCLAIMER}",
         ""]

    # 数据质量
    if dq.get("issues"):
        L += ["## ⚠️ 数据质量",
              *[f"- [{i['level']}] {i['detail']}" for i in dq["issues"]], ""]

    # 估值
    pct = val.get("pe_percentile") or {}
    L += ["## 一、估值与档位",
          f"- PE(TTM) **{_fmt(val.get('pe_ttm'))}** ｜ PB {_fmt(val.get('pb'))} "
          f"｜ 股息率 {_fmt(val.get('div_yield'), '%')}",
          f"- PE分位：{' ｜ '.join(f'{k}: {v}%' for k, v in pct.items()) or '不可用'}"
          f"（来源：{val.get('pe_percentile_source') or '—'}）",
          f"- 估值档位：**{val.get('tier') or '—'}**",
          "", f"> {val.get('note') or ''}", ""]

    # 纵向画像
    if prof.get("ok"):
        risk = prof.get("risk", {})
        yearly = prof.get("yearly_returns", {})
        rets = prof.get("returns", {})
        L += ["## 二、纵向画像（自己 vs 自己）",
              f"- 区间收益：" + " ｜ ".join(
                  f"{rets[k]['label']} {rets[k]['return_pct']}%" for k in ("1m", "3m", "6m", "1y", "3y")
                  if k in rets),
              f"- 分年收益：" + " ｜ ".join(f"{y}: {r}%" for y, r in yearly.items()),
              f"- 波动率 {_fmt(risk.get('volatility_pct'), '%')}（{risk.get('volatility_level')}）"
              f" ｜ 最大回撤 {_fmt(risk.get('max_drawdown', {}).get('mdd_pct'), '%')}"
              f" ｜ 当前距峰 {_fmt(risk.get('current_drawdown_pct'), '%')}",
              f"- 夏普 {_fmt(risk.get('sharpe'))} ｜ 索提诺 {_fmt(risk.get('sortino'))}"
              f" ｜ 卡玛 {_fmt(risk.get('calmar'))} ｜ 日胜率 {_fmt(risk.get('win_rate_pct'), '%')}",
              ""]

    # 预期收益
    if exp.get("ok"):
        g = exp.get("growth", {})
        t = exp.get("pe_targets", {})
        L += ["## 三、未来预期收益（Bogle三因子）",
              f"- 分解：股息率 {_fmt(exp.get('dividend_yield_pct'), '%')}"
              f" + 盈利增长 {_fmt(g.get('g_pct'), '%')} + 估值回归",
              f"- 盈利增长口径：{g.get('source')}",
              f"- 目标PE：{t.get('source')}",
              "", "| 情景 | 目标PE | 1年 | 3年 | 5年 |", "|---|---|---|---|---|"]
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"), ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            row = [label, _fmt(s.get("pe_target"))]
            for h in ("1", "3", "5"):
                item = s.get(h) or {}
                row.append(_fmt(item.get("expected_return_pct"), "%"))
            L.append("| " + " | ".join(row) + " |")
        L += ["", "> " + "；".join(exp.get("caveats", [])[:2]), ""]

    # MC
    if mc and mc.get("ok"):
        L += ["## 四、Monte Carlo模拟（块Bootstrap）",
              f"- 样本{mc.get('sample_days')}个交易日 × {mc.get('paths')}条路径（块长{mc.get('block')}）",
              "", "| 期限 | p5 | p25 | 中位 | p75 | p95 | 亏损概率 |", "|---|---|---|---|---|---|---|"]
        for h, s in mc.get("horizons", {}).items():
            if "skipped" in s:
                L.append(f"| {h} | {s['skipped']} | | | | | |")
                continue
            L.append(f"| {h} | {_fmt(s['p5_pct'], '%')} | {_fmt(s['p25_pct'], '%')} "
                     f"| {_fmt(s['median_pct'], '%')} | {_fmt(s['p75_pct'], '%')} "
                     f"| {_fmt(s['p95_pct'], '%')} | {_fmt(s['prob_loss_pct'], '%')} |")
        L += ["", "> " + "；".join(mc.get("caveats", [])[:1]), ""]

    # 回测
    if bt and bt.get("ok"):
        res = bt.get("results", {})
        L += ["## 五、定投策略回测",
              f"- 区间：{bt['period'][0]} → {bt['period'][1]} ｜ 基准月投 {bt.get('base_monthly_amount')} 元"]
        if "plain" in res:
            L.append(f"- 固定定投：投入 {res['plain']['total_invested']} → 价值 "
                     f"{res['plain']['final_value']}（{_fmt(res['plain']['total_return_pct'], '%')}）")
        if "valuation" in res:
            L.append(f"- 估值分位纪律：投入 {res['valuation']['total_invested']} → 价值 "
                     f"{res['valuation']['final_value']}（{_fmt(res['valuation']['total_return_pct'], '%')}）")
        if "valuation_vs_plain_pct" in bt:
            L.append(f"- 纪律超额：**{_fmt(bt['valuation_vs_plain_pct'], 'pp')}** — {bt.get('conclusion')}")
        L += [""]

    # ETF选基
    if sel and sel.get("ok"):
        L += ["## 六、同指数ETF选基（买哪只）",
              "", "| 排名 | 代码 | 名称 | 公司 | 规模(亿) | 综合费率% | 跟踪误差% | 综合分 |",
              "|---|---|---|---|---|---|---|---|"]
        for r in sel.get("rows", []):
            L.append(f"| {r['rank']} | {r['code']} | {r['name']} | {r['company']} "
                     f"| {_fmt(r.get('scale_yi'))} | {_fmt(r.get('fee_total_pct'))} "
                     f"| {_fmt(r.get('te_nav_ann_pct'))} | {_fmt(r.get('composite'))} |")
        if sel.get("recommendation"):
            L += ["", f"**推荐**：{sel['recommendation']}", ""]

    # 联接基金
    if fd and fd.get("ok") and fd.get("rows"):
        L += ["## 七、场外联接基金", ""]
        if fd.get("best_1y"):
            L.append(f"- 近1年最佳：{fd['best_1y']['name']}（{fd['best_1y']['code']}）")
        if fd.get("cheapest"):
            L.append(f"- 费率最低：{fd['cheapest']['name']}（合计{fd['cheapest']['fee_total_pct']}%/年）")
        L += [f"- {fd.get('note')}", ""]

    # 信号
    if sig.get("ok"):
        L += ["## 八、当前操作信号",
              f"- 估值档位：{sig.get('tier')} → **{sig.get('dca', {}).get('action')}**（×{sig.get('dca', {}).get('multiple')}）"]
        if sig.get("erp_advice"):
            L.append(f"- 股债性价比：{sig['erp_advice']}")
        L.append("")

    # 图表
    charts = {}
    if with_charts:
        try:
            charts = reports_charts.make_index_charts(payload)
        except Exception:
            charts = {}
    if charts:
        L += ["## 附图"]
        labels = {"returns": "区间收益", "price": "价格与PE", "drawdown": "回撤走势", "mc": "MC分布"}
        for k, p in charts.items():
            if p:
                L.append(f"![{labels.get(k, k)}]({p})")
        L.append("")

    content = "\n".join(L)
    out = reports_base.output_path("index_report", "md", code)
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    return {"ok": True, "path": out, "content": content, "charts": charts}


def generate_compare_report(payload: dict) -> dict:
    cmp_data = payload.get("compare", {})
    rows = cmp_data.get("rows", [])
    L = [f"# 指数横向对比报告（{len(rows)}只）",
         "",
         f"> 生成时间：{payload.get('generated_at')}",
         f"> {reports_base.DISCLAIMER}",
         "",
         "| 指数 | 分类 | 近3月% | 近1年% | 近3年% | YTD% | 波动% | 回撤% | 夏普 | PE | 分位 | 档位 | 预期5年% |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        rets = r.get("returns") or {}
        g = lambda k: (rets.get(k) or {}).get("return_pct", "—")  # noqa: E731
        L.append(f"| {r.get('name')}({r.get('code')}) | {r.get('category')} "
                 f"| {g('3m')} | {g('1y')} | {g('3y')} | {g('ytd')} "
                 f"| {_fmt(r.get('volatility_pct'))} | {_fmt(r.get('max_drawdown_pct'))} "
                 f"| {_fmt(r.get('sharpe'))} | {_fmt(r.get('pe_ttm'))} "
                 f"| {_fmt(r.get('pe_percentile_5y'))} | {r.get('tier') or '—'} "
                 f"| {_fmt(r.get('expected_5y_neutral_pct'))} |")
    ranks = cmp_data.get("rankings", {})
    inv_names = {r["code"]: r.get("name") for r in rows}
    L += ["", "## 排名"]
    for k, label in (("return_1y", "近1年收益"), ("sharpe", "夏普"),
                     ("valuation_low_first", "估值低→高"), ("expected_return", "预期收益"),
                     ("quality", "成份质量")):
        rk = ranks.get(k) or {}
        if rk:
            order = sorted(rk.items(), key=lambda kv: kv[1])
            L.append(f"- **{label}**：" + " > ".join(
                f"{inv_names.get(c, c)}(#{n})" for c, n in order))
    rolling = payload.get("rolling")
    if rolling and rolling.get("ok"):
        L += ["", "## 收益差距分析",
              f"- {rolling['a_name']} vs {rolling['b_name']}（{rolling['window_days']}日滚动）："
              f"当前差 {_fmt(rolling['current_spread_pct'], '%')}，z={_fmt(rolling['zscore'])}"
              f"{'，⚠️差距处历史极端，注意均值回归' if rolling.get('extreme') else ''}"]
        L.append(f"- {_fmt(rolling.get('interpretation'))}")
    L += ["", "---", reports_base.DISCLAIMER, ""]
    content = "\n".join(L)
    out = reports_base.output_path("compare_report", "md",
                                   "_".join(payload.get("codes", [])[:4]))
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    return {"ok": True, "path": out, "content": content}


def generate_plan_report(payload: dict) -> dict:
    plan = payload.get("plan", {})
    L = [f"# {plan.get('name')}（{plan.get('plan_id')}）",
         "",
         f"> 生成时间：{payload.get('generated_at')} ｜ 风险档：{plan.get('risk_label')} ｜ "
         f"{plan.get('account_label') or '场内ETF组合'}",
         f"> {reports_base.DISCLAIMER}",
         "",
         f"- 资产配置：权益 {plan['allocations']['equity']:.0%} ｜ 债券 "
         f"{plan['allocations']['bond']:.0%} ｜ 黄金 {plan['allocations']['gold']:.0%}",
         f"- 本金：{plan.get('capital') or '—'} ｜ 月定投：{plan.get('monthly_dca') or '—'}",
         "",
         "| 角色 | 指数 | 类型 | 标的 | 公司 | 权重 | 金额 | 月投 | 费率% | 定投信号 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for p in plan.get("positions", []):
        v = reports_base.position_vehicle(p)
        sig = p.get("dca_signal") or {}
        L.append(f"| {p['role']} | {p.get('index_name', '')} | {v['type_label']} "
                 f"| {v['display']} | {p.get('company') or '—'} "
                 f"| {p['weight']:.1%} | {p.get('amount', '—')} | {p.get('dca_monthly', '—')} "
                 f"| {_fmt(p.get('fee_total_pct'))} | {sig.get('action') or '—'} |")
    notes = []
    for p in plan.get("positions", []):
        if p.get("ac_verdict"):
            notes.append(f"- **{p.get('fund_name')}**：{p['ac_verdict']}")
        if p.get("note"):
            notes.append(f"- **{p.get('index_name')}**：{p['note']}")
    if notes:
        L += ["", "## 标的说明"] + notes
    L += ["", "## 纪律规则"]
    for k, v in (plan.get("rules") or {}).items():
        L.append(f"- **{k}**：{v}")
    L += ["", "---", plan.get("disclaimer", ""), ""]
    content = "\n".join(L)
    out = reports_base.output_path("plan_report", "md", plan.get("plan_id", ""))
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    return {"ok": True, "path": out, "content": content}

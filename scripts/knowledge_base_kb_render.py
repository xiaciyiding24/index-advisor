# -*- coding: utf-8 -*-
"""kb_render.py — 指数投资笔记渲染器（产物即读取端解析契约）。

五类笔记：指数卡 / 对比笔记 / 方案笔记 / 政策笔记 / 每日晨报 + MOC索引。
Obsidian风格：YAML frontmatter（tags/aliases）+ wiki双链。
"""
from __future__ import annotations

import datetime


def _today() -> str:
    return datetime.date.today().isoformat()


def _fm(tags: list, aliases: list = None, extra: dict = None) -> str:
    lines = ["---", f"tags: [{', '.join(tags)}]"]
    if aliases:
        lines.append("aliases:")
        for a in aliases:
            lines.append(f"  - {a}")
    for k, v in (extra or {}).items():
        lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines)


def index_label(code: str, name: str = "") -> str:
    return f"{name}({code})" if name else str(code)


def render_index_card(valuation: dict, profile: dict = None,
                      signal: dict = None, tracking_note: str = "") -> str:
    """单指数研究卡：估值分位 + 纵向画像 + 定投信号。"""
    code = valuation.get("code", "")
    name = valuation.get("name", "")
    pct = valuation.get("pe_percentile") or {}
    pct_str = "、".join(f"{k} {v}%" for k, v in pct.items()) or "不可用"
    lines = [
        _fm(["指数投资/指数卡", f"指数/{valuation.get('category', '未分类')}" if profile else "指数投资/指数卡"],
            [name, code],
            {"code": code, "tier": valuation.get("tier") or "", "category": (profile or {}).get("category", "")}),
        f"# {index_label(code, name)} 研究卡",
        "",
        f"> 更新：{_today()} ｜ 估值来源：{valuation.get('pe_percentile_source') or '—'}",
        "",
        "## 估值",
        f"- PE(TTM)：{valuation.get('pe_ttm')} ｜ PB：{valuation.get('pb')} ｜ 股息率：{valuation.get('div_yield')}%",
        f"- PE分位：{pct_str}",
        f"- 档位：**{valuation.get('tier')}**",
        f"- {valuation.get('note') or ''}",
    ]
    if signal:
        lines += ["", "## 定投信号",
                  f"- 档位：{signal.get('tier')} → **{signal.get('action')}**（倍数×{signal.get('multiple')}）"]
        if signal.get("erp_advice"):
            lines.append(f"- 股债性价比：{signal['erp_advice']}")
    if profile:
        risk = profile.get("risk", {})
        lines += ["", "## 纵向画像",
                  f"- 波动率：{risk.get('volatility_pct')}%（{risk.get('volatility_level')}）",
                  f"- 最大回撤：{risk.get('max_drawdown', {}).get('mdd_pct')}%"
                  f"（当前距峰值 {risk.get('current_drawdown_pct')}%）",
                  f"- 夏普：{risk.get('sharpe')} ｜ 胜率：{risk.get('win_rate_pct')}%"]
        yearly = profile.get("yearly_returns") or {}
        if yearly:
            lines.append("- 分年收益：" + "、".join(f"{y} {r}%" for y, r in yearly.items()))
    if tracking_note:
        lines += ["", "## 跟踪质量", f"- {tracking_note}"]
    lines += ["", "---", "*研究参考，非投资建议*", ""]
    return "\n".join(lines)


def render_compare_note(compare: dict, title: str = "") -> str:
    rows = compare.get("rows", [])
    lines = [
        _fm(["指数投资/对比"], None, {"count": compare.get("count", 0)}),
        f"# {title or '指数横向对比'} {_today()}",
        "",
        "| 指数 | 近1月% | 近1年% | 波动% | 最大回撤% | 夏普 | PE | 分位 | 档位 | 预期5年(中性)% |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        ret1y = (r.get("returns") or {}).get("1y", {})
        ret1m = (r.get("returns") or {}).get("1m", {})
        lines.append(
            f"| {index_label(r['code'], r.get('name'))} | {ret1m.get('return_pct', '')} "
            f"| {ret1y.get('return_pct', '')} | {r.get('volatility_pct', '')} "
            f"| {r.get('max_drawdown_pct', '')} | {r.get('sharpe', '')} "
            f"| {r.get('pe_ttm', '')} | {r.get('pe_percentile_5y', '')} "
            f"| {r.get('tier', '')} | {r.get('expected_5y_neutral_pct', '')} |")
    lines += ["", "---", "*研究参考，非投资建议*", ""]
    return "\n".join(lines)


def render_plan_note(plan: dict) -> str:
    lines = [
        _fm(["指数投资/方案"], [plan.get("name", "")],
            {"plan_id": plan.get("plan_id", ""), "risk": plan.get("risk_level", ""),
             "created": plan.get("created_date", "")}),
        f"# {plan.get('name')}（{plan.get('plan_id')}）",
        "",
        f"- 风险档：{plan.get('risk_label')} ｜ 配置：股{plan['allocations']['equity']:.0%} "
        f"债{plan['allocations']['bond']:.0%} 金{plan['allocations']['gold']:.0%}",
        f"- 本金：{plan.get('capital') or '—'} ｜ 月定投：{plan.get('monthly_dca') or '—'}",
        "",
        "| 角色 | 指数 | ETF | 公司 | 权重 | 金额 | 月投 | 定投信号 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for p in plan.get("positions", []):
        sig = p.get("dca_signal") or {}
        lines.append(
            f"| {p['role']} | {p.get('index_name', '')} | {p.get('etf_code') or '—'} "
            f"{p.get('etf_name') or ''} | {p.get('company') or '—'} "
            f"| {p['weight']:.1%} | {p.get('amount', '—')} | {p.get('dca_monthly', '—')} "
            f"| {sig.get('action') or '—'} |")
    rules = plan.get("rules", {})
    lines += ["", "## 纪律规则"]
    for k, v in rules.items():
        lines.append(f"- **{k}**：{v}")
    lines += ["", "---", plan.get("disclaimer", ""), ""]
    return "\n".join(lines)


def render_policy_note(policy: dict, source_text: str = "") -> str:
    lines = [
        _fm(["指数投资/政策"], None, {"matched": policy.get("matched_count", 0)}),
        f"# 政策解读笔记 {_today()}",
        ""]
    if source_text:
        lines += ["> " + source_text[:300].replace("\n", " "), ""]
    for m in policy.get("matched_topics", []):
        lines.append(f"## {m['topic']}（强度{m['strength']}）")
        lines.append(f"- 命中关键词：{'、'.join(m['matched_keywords'])}")
        inv = [f"{i['name']}({'有ETF' if i['has_etf'] else '无ETF'})" for i in m["indices"][:6]]
        lines.append(f"- 映射指数：{'、'.join(inv) if inv else '无直接映射'}")
        lines.append("")
    lines += ["> " + policy.get("disclaimer", ""), ""]
    return "\n".join(lines)


def render_daily_digest(signals: list, erp_note: str = "") -> str:
    """晨报：全池定投信号一览。"""
    lines = [
        _fm(["指数投资/晨报"], None, {"date": _today()}),
        f"# 指数定投晨报 {_today()}",
        "",
        "| 指数 | 代码 | 档位 | 建议 | 倍数 |",
        "|---|---|---|---|---|",
    ]
    for s in signals:
        lines.append(f"| {s.get('name')} | {s.get('code')} | {s.get('tier')} "
                     f"| {s.get('action')} | ×{s.get('multiple')} |")
    if erp_note:
        lines += ["", f"**股债性价比**：{erp_note}"]
    lines += ["", "---", "*研究参考，非投资建议*", ""]
    return "\n".join(lines)


def render_moc(dates: list, index_cards: list) -> str:
    lines = [
        _fm(["指数投资/MOC"], ["指数投资MOC"]),
        "# 指数投资 MOC",
        "",
        "## 指数卡",
    ]
    for c in index_cards:
        lines.append(f"- [[{index_label(c['code'], c.get('name'))}]]")
    lines += ["", "## 历史晨报"]
    for d in sorted(set(dates), reverse=True)[:30]:
        lines.append(f"- [[{d} 指数定投晨报]]" if d else "")
    lines.append("")
    return "\n".join(lines)

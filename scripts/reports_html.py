# -*- coding: utf-8 -*-
"""HTML报告：自包含单文件（内嵌样式，图表以本地路径引用），零模板依赖。"""
from __future__ import annotations

import html

import reports_base


def _esc(v):
    return html.escape("—" if v is None else str(v))


def _table(headers, rows, cls="tbl"):
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{_esc(v)}</td>" for v in row) + "</tr>"
                   for row in rows)
    return (f'<table class="{cls}"><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table>')


_BASE_CSS = """
body{font-family:'Microsoft YaHei',sans-serif;max-width:960px;margin:24px auto;
     color:#2c3e50;line-height:1.6;padding:0 16px}
h1{border-bottom:3px solid #2c3e50;padding-bottom:8px}
h2{color:#2c3e50;border-left:5px solid #2980b9;padding-left:8px;margin-top:28px}
.tbl{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px}
.tbl th{background:#2c3e50;color:#fff;padding:6px 8px;text-align:left}
.tbl td{border-bottom:1px solid #ddd;padding:5px 8px}
.tbl tr:hover td{background:#f4f8fb}
.disclaimer{background:#fdf3e7;border-left:4px solid #e67e22;padding:8px 12px;
            font-size:12px;color:#8a6d3b}
.badge{display:inline-block;padding:1px 10px;border-radius:10px;color:#fff;
       font-size:13px;background:#2980b9}
.tier-low{background:#27ae60}.tier-fair{background:#f39c12}.tier-high{background:#c0392b}
.meta{color:#888;font-size:12px}
img{max-width:100%;border:1px solid #eee;margin:8px 0}
"""


def _tier_badge(tier):
    if not tier:
        return "—"
    cls = ("tier-low" if ("低" in tier) else
           "tier-high" if ("高" in tier) else "tier-fair")
    return f'<span class="badge {cls}">{_esc(tier)}</span>'


def generate_index_html(payload: dict, chart_paths: dict = None) -> dict:
    code, name = payload.get("code"), payload.get("name")
    val = payload.get("valuation", {})
    prof = payload.get("profile") or {}
    exp = payload.get("expected") or {}
    mc = payload.get("montecarlo") or {}
    bt = payload.get("backtest") or {}
    sel = payload.get("etf_selection") or {}
    sig = payload.get("signal") or {}
    pct = val.get("pe_percentile") or {}

    H = [f"<!DOCTYPE html><html><head><meta charset='utf-8'>"
         f"<title>{_esc(name)} 指数分析</title><style>{_BASE_CSS}</style></head><body>",
         f"<h1>{_esc(name)}（{_esc(code)}）指数深度分析</h1>",
         f"<p class='meta'>生成于 {_esc(payload.get('generated_at'))} ｜ "
         f"分类 {_esc(payload.get('category'))}</p>",
         f"<p class='disclaimer'>{_esc(reports_base.DISCLAIMER)}</p>",

         "<h2>估值与档位</h2>",
         f"<p>PE(TTM) <b>{_esc(val.get('pe_ttm'))}</b> ｜ PB {_esc(val.get('pb'))} ｜ "
         f"股息率 {_esc(val.get('div_yield'))}% ｜ 档位 {_tier_badge(val.get('tier'))}</p>",
         _table(["PE分位窗口", "分位%"], [[k, v] for k, v in pct.items()]),
         f"<p class='meta'>{_esc(val.get('note'))}</p>"]

    if prof.get("ok"):
        risk = prof.get("risk", {})
        rets = prof.get("returns", {})
        yearly = prof.get("yearly_returns") or {}
        H += ["<h2>纵向画像</h2>",
              _table(["区间", "收益%"],
                     [[rets[k]["label"], rets[k]["return_pct"]]
                      for k in ("1m", "3m", "6m", "1y", "3y", "ytd") if k in rets]),
              _table(["风险指标", "数值"],
                     [["波动率%", _esc(risk.get("volatility_pct"))
                       + f"（{_esc(risk.get('volatility_level'))}）"],
                      ["最大回撤%", _esc(risk.get("max_drawdown", {}).get("mdd_pct"))],
                      ["当前距峰%", _esc(risk.get("current_drawdown_pct"))],
                      ["夏普/索提诺/卡玛", f"{_esc(risk.get('sharpe'))} / "
                                         f"{_esc(risk.get('sortino'))} / {_esc(risk.get('calmar'))}"],
                      ["日胜率%", _esc(risk.get("win_rate_pct"))],
                      ["VaR95%（单日）", _esc(risk.get("var95_pct"))]]),
              _table(["年份", "收益%"], [[y, r] for y, r in yearly.items()])]

    if exp.get("ok"):
        rows = []
        for sc, label in (("optimistic", "乐观"), ("neutral", "中性"), ("pessimistic", "悲观")):
            s = (exp.get("scenarios") or {}).get(sc, {})
            rows.append([label, _esc(s.get("pe_target"))]
                        + [_esc((s.get(h) or {}).get("expected_return_pct")) for h in ("1", "3", "5")])
        g = exp.get("growth", {})
        H += ["<h2>未来预期收益（Bogle三因子）</h2>",
              f"<p>分解：股息率 {_esc(exp.get('dividend_yield_pct'))}% + "
              f"盈利增长 {_esc(g.get('g_pct'))}%（{ _esc(g.get('source'))}）+ 估值回归</p>",
              _table(["情景", "目标PE", "1年%", "3年%", "5年%"], rows)]

    if mc.get("ok"):
        rows = []
        for h, s in mc.get("horizons", {}).items():
            if "skipped" in s:
                continue
            rows.append([h, s.get("p5_pct"), s.get("p25_pct"), s.get("median_pct"),
                         s.get("p75_pct"), s.get("p95_pct"), s.get("prob_loss_pct")])
        H += ["<h2>Monte Carlo模拟</h2>",
              _table(["期限", "p5%", "p25%", "中位%", "p75%", "p95%", "亏损概率%"], rows)]

    if bt.get("ok"):
        res = bt.get("results", {})
        rows = []
        for k, label in (("plain", "固定定投"), ("valuation", "估值分位纪律")):
            if k in res:
                rows.append([label, res[k]["total_invested"], res[k]["final_value"],
                             res[k]["total_return_pct"]])
        H += ["<h2>定投策略回测</h2>",
              _table(["策略", "投入", "期末价值", "收益%"], rows),
              f"<p class='meta'>{_esc(bt.get('conclusion'))}</p>"]

    if sel.get("ok"):
        rows = [[r.get("rank"), r.get("code"), r.get("name"), r.get("company"),
                 r.get("scale_yi"), r.get("fee_total_pct"), r.get("te_nav_ann_pct"),
                 r.get("composite")] for r in sel.get("rows", [])]
        H += ["<h2>同指数ETF选基</h2>",
              _table(["排名", "代码", "名称", "公司", "规模亿", "费率%", "TE%", "综合分"], rows),
              f"<p><b>推荐</b>：{_esc(sel.get('recommendation'))}</p>"]

    fd = payload.get("feeders") or {}
    if fd.get("ok") and fd.get("rows"):
        rows = []
        for r in fd.get("rows", []):
            rets = r.get("returns") or {}
            rows.append([r.get("code"), r.get("name"), rets.get("1y"),
                         r.get("fee_total_pct"), r.get("sales_service_pct")])
        H += ["<h2>场外联接基金</h2>",
              _table(["代码", "名称", "近1年%", "合计费率%", "销售服务费%"], rows),
              f"<p class='meta'>{_esc(fd.get('note'))}</p>"]

    if sig.get("ok"):
        dca = sig.get("dca") or {}
        H += ["<h2>当前操作信号</h2>",
              f"<p>档位 {sig.get('tier')} → <b>{_esc(dca.get('action'))}</b>"
              f"（×{_esc(dca.get('multiple'))}）</p>"]
        if sig.get("erp_advice"):
            H.append(f"<p class='meta'>股债性价比：{_esc(sig['erp_advice'])}</p>")

    for tag, p in (chart_paths or {}).items():
        if p:
            H.append(f"<img src='file:///{p}' alt='{_esc(tag)}'>")

    H += ["</body></html>"]
    content = "\n".join(H)
    out = reports_base.output_path("index_report", "html", code)
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    return {"ok": True, "path": out, "content": content}


def generate_compare_html(payload: dict) -> dict:
    rows = []
    for r in (payload.get("compare") or {}).get("rows", []):
        rets = r.get("returns") or {}
        g = lambda k: (rets.get(k) or {}).get("return_pct")  # noqa: E731
        rows.append([f"{r.get('name')}({r.get('code')})", r.get("category"), g("3m"),
                     g("1y"), g("3y"), g("ytd"), r.get("volatility_pct"),
                     r.get("max_drawdown_pct"), r.get("sharpe"), r.get("pe_ttm"),
                     r.get("pe_percentile_5y"), _tier_badge(r.get("tier")),
                     r.get("expected_5y_neutral_pct")])
    rolling = payload.get("rolling")
    H = ["<!DOCTYPE html><html><head><meta charset='utf-8'>"
         "<title>指数横向对比</title>", f"<style>{_BASE_CSS}</style></head><body>",
         "<h1>指数横向对比</h1>",
         f"<p class='meta'>生成于 {_esc(payload.get('generated_at'))}</p>",
         f"<p class='disclaimer'>{_esc(reports_base.DISCLAIMER)}</p>",
         _table(["指数", "分类", "近3月%", "近1年%", "近3年%", "YTD%", "波动%",
                 "回撤%", "夏普", "PE", "分位", "档位", "预期5年%"], rows)]
    if rolling and rolling.get("ok"):
        H += ["<h2>收益差距</h2>",
              f"<p>{_esc(rolling.get('a_name'))} vs {_esc(rolling.get('b_name'))}："
              f"当前差 {_esc(rolling.get('current_spread_pct'))}%，"
              f"z={_esc(rolling.get('zscore'))}"
              f"{' ⚠️ 历史极端' if rolling.get('extreme') else ''}</p>",
              f"<p class='meta'>{_esc(rolling.get('interpretation'))}</p>"]
    H.append("</body></html>")
    content = "\n".join(H)
    out = reports_base.output_path("compare_report", "html",
                                   "_".join((payload.get("codes") or [])[:4]))
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
    return {"ok": True, "path": out, "content": content}

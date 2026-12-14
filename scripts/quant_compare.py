# -*- coding: utf-8 -*-
"""横向/纵向对比引擎。

横向：多指数收益/风险/估值/预期一表对比 + 各维度排名；
纵向：单指数自身时序画像（各期收益、分年收益、回撤位置、估值分位）。
"""
import data_catalog
import quant_expected
import quant_metrics
import quant_returns
import quant_valuation


def yearly_returns(bars: list) -> dict:
    """分日历年收益%（含未完年）。"""
    out = {}
    for year in sorted({b["date"][:4] for b in bars}):
        sub = [b for b in bars if b["date"][:4] == year]
        if len(sub) >= 2:
            out[year] = round((sub[-1]["close"] / sub[0]["close"] - 1) * 100, 2)
    return out


def vertical_profile(code: str) -> dict:
    """单指数纵向画像：时间序列维度的自己 vs 自己。"""
    code = data_catalog.normalize_code(code)
    try:
        bars = quant_returns.fetch_bars(code)
    except Exception:
        bars = []
    if not bars:
        return {"ok": False, "code": code, "reason": "无行情数据"}
    periods = quant_returns.returns_for_periods(bars)
    risk = quant_metrics.risk_profile(bars)
    val = quant_valuation.valuation_report(code)
    mdd_pos = risk["current_drawdown_pct"]
    mdd_full = risk["max_drawdown"]["mdd_pct"]
    if mdd_full:
        pos = abs(mdd_pos / mdd_full) if mdd_pos < 0 else 0.0
    else:
        pos = 0.0
    return {"ok": True, "code": code, "name": data_catalog.index_name(code),
            "category": data_catalog.category_of(code),
            "returns": periods, "yearly_returns": yearly_returns(bars),
            "risk": risk,
            "drawdown_position_pct": round(min(1.0, pos) * 100, 1),
            "valuation": {k: val[k] for k in
                          ("pe_ttm", "pb", "div_yield", "tier", "dca",
                           "pe_percentile", "pe_percentile_source") if k in val},
            "note": val.get("note")}


def compare_indices(codes: list, include_expected: bool = True,
                    include_quality: bool = False) -> dict:
    """横向对比矩阵 + 排名。include_quality较慢（逐股拉基本面）。"""
    rows, quality_snapshots = [], {}
    for c in codes:
        code = data_catalog.normalize_code(c)
        try:
            bars = quant_returns.fetch_bars(code)
        except Exception:
            bars = []
        if not bars:
            rows.append({"code": code, "name": data_catalog.index_name(code), "error": "无行情"})
            continue
        val = quant_valuation.valuation_report(code)
        main_pct = quant_valuation.first_not_none(
            (val.get("pe_percentile") or {}).get("5y"),
            (val.get("pe_percentile") or {}).get("full"),
            (val.get("pe_percentile") or {}).get("dj_full"))
        row = {"code": code, "name": data_catalog.index_name(code),
               "category": data_catalog.category_of(code),
               "returns": quant_returns.returns_for_periods(
                   bars, periods=["3m", "6m", "1y", "3y", "ytd"]),
               "volatility_pct": quant_metrics.annualized_volatility(bars),
               "max_drawdown_pct": quant_metrics.max_drawdown(bars)["mdd_pct"],
               "sharpe": quant_metrics.sharpe_ratio(bars),
               "pe_ttm": val.get("pe_ttm"), "div_yield": val.get("div_yield"),
               "pe_percentile_5y": main_pct, "tier": val.get("tier"),
               "risk_grade": quant_metrics.risk_grade(bars)}
        if include_expected:
            er = quant_expected.expected_return(code)
            row["expected_5y_neutral_pct"] = er.get("neutral_expected_5y_pct") if er.get("ok") else None
        if include_quality:
            try:
                import data_consensus
                snap = data_consensus.quality_snapshot(code)
                quality_snapshots[code] = snap
                row["quality_score"] = snap.get("quality_score")
                row["weighted_roe"] = snap.get("weighted_roe")
            except Exception:
                row["quality_score"] = None
        rows.append(row)

    valid = [r for r in rows if "error" not in r]

    def _rank(key, reverse=True):
        if callable(key):
            key_fn = key
        else:
            key_fn = lambda r, k=key: r.get(k)  # noqa: E731
        vals = [(key_fn(r), r["code"]) for r in valid if key_fn(r) is not None]
        vals.sort(key=lambda x: x[0], reverse=reverse)
        return {code: i + 1 for i, (_, code) in enumerate(vals)}

    rankings = {"return_1y": _rank(lambda r: r["returns"].get("1y", {}).get("return_pct")),
                "sharpe": _rank("sharpe"),
                "valuation_low_first": _rank("pe_percentile_5y", reverse=False),
                "expected_return": _rank("expected_5y_neutral_pct")}
    if include_quality:
        rankings["quality"] = _rank("quality_score")
    return {"count": len(valid), "rows": rows, "rankings": rankings,
            "disclaimer": "对比结果为研究参考，非投资建议；估值为不同口径时已标注来源"}

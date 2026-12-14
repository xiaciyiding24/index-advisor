# -*- coding: utf-8 -*-
"""ETF跟踪质量：跟踪误差(TE)年化、偏离度、三层拆解。

口径（指数基金经理审计口径）：
  跟踪误差 TE = std(ETF日收益 − 指数日收益) × √252（年化）
  偏离度     = 区间ETF累计收益 − 指数累计收益
  双口径     = 净值口径（反映真实跟踪能力）+ 场内价口径（含折溢价噪声）
  三层拆解   = 费率损耗 + 复制/现金拖累（残差）+ 折溢价扰动
"""
import data_catalog
import data_fetcher
import data_etf_catalog


def _align_returns(etf_rows: list, index_rows: list, key: str) -> list:
    """按日期对齐后返回 [(etf_ret, idx_ret)]。"""
    idx_close = {r["date"]: r["close"] for r in index_rows}
    pairs = []
    prev_etf = prev_idx = None
    for r in etf_rows:
        d = r["date"]
        if d not in idx_close:
            continue
        cur_etf, cur_idx = r[key], idx_close[d]
        if prev_etf and prev_idx and cur_etf and cur_idx:
            pairs.append((cur_etf / prev_etf - 1, cur_idx / prev_idx - 1))
        prev_etf, prev_idx = cur_etf, cur_idx
    return pairs


def _te_annualized(pairs: list) -> float:
    n = len(pairs)
    if n < 60:
        return None
    diffs = [a - b for a, b in pairs]
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    return (var ** 0.5) * (252 ** 0.5) * 100


def _cum_return(series: list) -> float:
    if not series:
        return 0.0
    total = 1.0
    for v in series:
        total *= (1 + v)
    return (total - 1) * 100


def _r2(v):
    return round(v, 2) if v is not None else None


def tracking_analysis(etf_code: str, index_code: str = None,
                      window_days: int = 504) -> dict:
    """跟踪质量全景。etf_code可独立推断index（目录映射）。"""
    etf = data_etf_catalog.get_etf(etf_code)
    if index_code is None:
        index_code = etf["index_code"] if etf else None
    if not index_code:
        return {"ok": False, "reason": "无法确定跟踪指数，请显式传入index_code"}
    index_code = data_catalog.normalize_code(index_code)

    etf_rows = data_fetcher.fetch_etf_daily(etf_code)
    index_rows = data_fetcher.fetch_index_daily(index_code)
    if window_days and len(etf_rows) > window_days:
        cutoff = etf_rows[-window_days]["date"]
        etf_rows = [r for r in etf_rows if r["date"] >= cutoff]

    nav_pairs = _align_returns(etf_rows, index_rows, "nav")
    px_pairs = _align_returns(etf_rows, index_rows, "close")
    te_nav = _te_annualized(nav_pairs)
    te_px = _te_annualized(px_pairs)

    fee = data_etf_catalog.fee_total(etf) if etf else None
    if nav_pairs:
        # 偏离度（净值口径）
        nav_cum = _cum_return([a for a, _ in nav_pairs])
        idx_cum = _cum_return([b for _, b in nav_pairs])
        deviation = nav_cum - idx_cum
        # 市场价格 vs 净值（折溢价对跟踪的扰动）
        px_cum = _cum_return([a for a, _ in px_pairs])
        premium_drag = px_cum - nav_cum
        years = len(nav_pairs) / 252
        # 费率拖累（百分点，负贡献）= -综合费率% × 年数：0.2%/年 × 2年 = -0.4pp
        fee_drag = -(fee * years) if fee is not None else None
        residual = deviation - fee_drag if (fee_drag is not None) else None
    else:
        nav_cum = idx_cum = deviation = premium_drag = None
        fee_drag = residual = None
        years = 0.0

    ok_flag = te_nav is not None or te_px is not None
    if te_nav is not None:
        note = _note(te_nav, deviation)
    elif te_px is not None:
        note = "净值序列不可用，跟踪结论基于场内价口径（含折溢价噪声，仅供参考）"
    else:
        note = "共同交易日不足（<60），跟踪结论不可靠"
    return {"ok": ok_flag,
            "basis": "nav" if te_nav is not None else ("price" if te_px is not None else None),
            "etf_code": data_catalog.normalize_code(etf_code),
            "etf_name": etf["name"] if etf else "",
            "index_code": index_code, "index_name": data_catalog.index_name(index_code),
            "window_days_used": len(nav_pairs), "years": round(years, 2),
            "te_nav_ann_pct": round(te_nav, 3) if te_nav is not None else None,
            "te_price_ann_pct": round(te_px, 3) if te_px is not None else None,
            "nav_return_pct": _r2(nav_cum), "index_return_pct": _r2(idx_cum),
            "deviation_pct": _r2(deviation),
            "decomposition": {
                "fee_drag_pct": _r2(fee_drag),
                "residual_pct": _r2(residual),
                "premium_drag_pct": _r2(premium_drag)},
            "grade": _grade(te_nav) if te_nav is not None else None,
            "note": note}


def _grade(te: float) -> str:
    if te <= 0.5:
        return "优秀"
    if te <= 1.0:
        return "良好"
    if te <= 2.0:
        return "一般"
    return "较差"


def _note(te: float, deviation: float) -> str:
    g = _grade(te)
    direction = "落后指数" if deviation < 0 else "领先指数"
    detail = {"优秀": "紧密跟踪，指数工具属性强",
              "良好": "跟踪质量良好，误差主要来自费率与采样",
              "一般": "跟踪偏离可见，检查规模流动性或增强策略属性",
              "较差": "跟踪误差显著，警惕增强/策略偏离风险"}[g]
    return f"年化跟踪误差{te:.2f}%（{g}），区间净值{direction}{abs(deviation):.2f}%。{detail}"


def batch_tracking(index_code: str, top_n: int = 5) -> list:
    """同指数前N大ETF的跟踪质量横比（供selector复用）。"""
    out = []
    for e in data_etf_catalog.etfs_by_index(index_code)[:top_n]:
        try:
            out.append(tracking_analysis(e["code"], index_code, window_days=252))
        except Exception:
            out.append({"ok": False, "etf_code": e["code"], "reason": "数据不足"})
    return out

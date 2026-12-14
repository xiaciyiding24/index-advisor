# -*- coding: utf-8 -*-
"""收益率差距分析：区间收益、滚动收益差（含均值回归z-score）、相对强弱。

指数基金经理视角：两个指数的收益差不是静态数字——
滚动差分看趋势，z-score判断差距是否已到历史极端（差距本身会均值回归）。
"""
import data_catalog
import data_fetcher

PERIOD_BARS = {"1w": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252, "3y": 756, "5y": 1260}
PERIOD_LABEL = {"1w": "近1周", "1m": "近1月", "3m": "近3月", "6m": "近6月",
                "1y": "近1年", "3y": "近3年", "5y": "近5年", "ytd": "今年以来", "all": "全部"}


def _to_bars(rows):
    """容错接受rows或已清洗的bars。"""
    return rows


def _align(bars_a: list, bars_b: list) -> list:
    """按日期内连接对齐两条序列 → [(date, close_a, close_b)]。"""
    b_map = {b["date"]: b["close"] for b in bars_b}
    return [(a["date"], a["close"], b_map[a["date"]])
            for a in bars_a if a["date"] in b_map]


def total_return(bars: list) -> float:
    if len(bars) < 2:
        return 0.0
    return (bars[-1]["close"] / bars[0]["close"] - 1) * 100


def annualized_return(bars: list) -> float:
    n = len(bars)
    if n < 20:
        return 0.0
    total = bars[-1]["close"] / bars[0]["close"]
    return (total ** (252 / (n - 1)) - 1) * 100


def _bars_until(bars: list, end_date: str) -> list:
    return [b for b in bars if b["date"] <= end_date]


def _return_over(bars: list, k: int):
    """距末端k根bar的区间收益%；历史不足k根返回None（不静默用全历史冒充）。"""
    if len(bars) < k + 1:
        return None
    base = bars[-1 - k]["close"]
    return (bars[-1]["close"] / base - 1) * 100 if base else None


def returns_for_periods(bars: list, periods=None) -> dict:
    """各区间收益%；≥1年另给年化。ytd按日历年切。"""
    periods = periods or ["1w", "1m", "3m", "6m", "1y", "3y", "ytd", "all"]
    out = {}
    year = bars[-1]["date"][:4] if bars else ""
    for p in periods:
        if p == "all":
            ret = total_return(bars)
            out[p] = {"label": PERIOD_LABEL[p], "return_pct": round(ret, 2),
                      "annualized_pct": round(annualized_return(bars), 2) if len(bars) >= 252 else None}
        elif p == "ytd":
            base = [b for b in bars if b["date"][:4] == year]
            ret = ((bars[-1]["close"] / base[0]["close"] - 1) * 100) if base else 0.0
            out[p] = {"label": PERIOD_LABEL[p], "return_pct": round(ret, 2), "annualized_pct": None}
        else:
            k = PERIOD_BARS[p]
            ret = _return_over(bars, k)
            item = {"label": PERIOD_LABEL[p],
                    "return_pct": round(ret, 2) if ret is not None else None,
                    "annualized_pct": None}
            if ret is not None and p in ("1y", "3y", "5y"):
                item["annualized_pct"] = round(
                    ((1 + ret / 100) ** (1 / (PERIOD_BARS[p] / 252)) - 1) * 100, 2)
            out[p] = item
    return out


def fetch_bars(code: str, start: str = None) -> list:
    return data_fetcher.fetch_index_daily(data_catalog.normalize_code(code), start=start)


def return_gap_matrix(codes: list, period: str = "1y") -> dict:
    """两两收益差矩阵：gap[(a,b)] = ret(a) - ret(b)，正值=a强。"""
    period_returns = {}
    for c in codes:
        bars = fetch_bars(c)
        if not bars:
            continue
        if period == "ytd":
            year = bars[-1]["date"][:4]
            base = [b for b in bars if b["date"][:4] == year]
            pr = ((bars[-1]["close"] / base[0]["close"] - 1) * 100) if base else 0.0
        else:
            pr = _return_over(bars, PERIOD_BARS[period])
        if pr is not None:
            period_returns[c] = pr
    names = {c: data_catalog.index_name(c) for c in period_returns}
    gaps = {}
    cs = list(period_returns)
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            gaps[f"{a}|{b}"] = round(period_returns[a] - period_returns[b], 2)
    return {"period": period, "period_label": PERIOD_LABEL.get(period, period),
            "returns": {c: round(v, 2) for c, v in period_returns.items()},
            "names": names, "gaps": gaps}


def rolling_spread(code_a: str, code_b: str, window: int = 252) -> dict:
    """滚动window日收益差序列 + z-score（|z|>2提示差距处于历史极端，有回归压力）。"""
    bars_a = fetch_bars(code_a)
    bars_b = fetch_bars(code_b)
    aligned = _align(bars_a, bars_b)
    if len(aligned) < window + 10:
        return {"ok": False, "reason": f"共同交易日不足（{len(aligned)}<window+10）",
                "a": code_a, "b": code_b}
    spreads, dates = [], []
    for i in range(window, len(aligned)):
        # 真滚动：每个点取 [i-window, i] 区间收益差（此前从起点累计，非滚动）
        ra = aligned[i][1] / aligned[i - window][1] - 1
        rb = aligned[i][2] / aligned[i - window][2] - 1
        spreads.append((ra - rb) * 100)
        dates.append(aligned[i][0])
    mean = sum(spreads) / len(spreads)
    std = (sum((s - mean) ** 2 for s in spreads) / (len(spreads) - 1)) ** 0.5 if len(spreads) > 1 else 0.0
    last = spreads[-1]
    z = (last - mean) / std if std else 0.0
    return {"ok": True, "a": code_a, "b": code_b,
            "a_name": data_catalog.index_name(code_a), "b_name": data_catalog.index_name(code_b),
            "window_days": window, "points": len(spreads),
            "current_spread_pct": round(last, 2),
            "spread_mean_pct": round(mean, 2), "spread_std": round(std, 2),
            "zscore": round(z, 2),
            "extreme": abs(z) > 2.0,
            "interpretation": _interpret_spread(code_a, code_b, last, z),
            "series_tail": [{"date": d, "spread": round(s, 2)}
                            for d, s in zip(dates[-60:], spreads[-60:])]}


def _interpret_spread(code_a: str, code_b: str, last: float, z: float) -> str:
    lead = (f"{data_catalog.index_name(code_a)}相对"
            f"{data_catalog.index_name(code_b)}")
    if abs(z) > 2.0:
        return (f"{lead}累计领先{last:.1f}%，z={z:.1f}已处历史极端，"
                "差距存在均值回归压力，追高强势指数需谨慎")
    if abs(z) < 0.5:
        return f"{lead}收益差接近历史均值，暂无极端偏离信号"
    direction = "领先" if last > 0 else "落后"
    return (f"{lead}{direction}{last:.1f}%（z={z:.1f}），偏离温和，"
            "趋势与均值力量均衡")


def relative_strength(code_a: str, code_b: str, lookback: int = 126) -> dict:
    """RS比率（a/b）当前 vs lookback前：判断强弱趋势方向。"""
    bars_a = fetch_bars(code_a)
    bars_b = fetch_bars(code_b)
    aligned = _align(bars_a, bars_b)
    if len(aligned) < lookback + 5:
        return {"ok": False, "reason": "共同交易日不足"}
    rs_series = [a / b for _, a, b in aligned]
    rs_now = rs_series[-1]
    rs_before = rs_series[-1 - lookback]
    chg = (rs_now / rs_before - 1) * 100
    return {"ok": True, "a": code_a, "b": code_b,
            "a_name": data_catalog.index_name(code_a),
            "b_name": data_catalog.index_name(code_b),
            "rs_now": round(rs_now, 4), "rs_6m_ago": round(rs_before, 4),
            "rs_change_pct": round(chg, 2),
            "trend": ("a走强" if chg > 3 else "b走强" if chg < -3 else "势均力敌")}

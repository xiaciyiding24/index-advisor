# -*- coding: utf-8 -*-
"""风险指标：波动率/最大回撤/夏普/索提诺/卡玛/胜率/VaR。

口径统一：日收益→年化252交易日；无风险利率默认1.5%（可传参覆盖）。
"""
import math


def daily_returns(bars: list) -> list:
    out = []
    for a, b in zip(bars[:-1], bars[1:]):
        if a["close"]:
            out.append(b["close"] / a["close"] - 1)
    return out


def annualized_volatility(bars: list) -> float:
    rets = daily_returns(bars)
    if len(rets) < 10:
        return 0.0
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100


def max_drawdown(bars: list) -> dict:
    """最大回撤及峰谷日期（用收盘价）。"""
    peak, peak_date = float("-inf"), None
    mdd, peak_d, trough_d = 0.0, None, None
    for b in bars:
        px = b["close"]
        if px > peak:
            peak, peak_date = px, b["date"]
        dd = px / peak - 1
        if dd < mdd:
            mdd, peak_d, trough_d = dd, peak_date, b["date"]
    return {"mdd_pct": round(mdd * 100, 2), "peak_date": peak_date, "trough_date": trough_d}


def current_drawdown(bars: list) -> float:
    peak = max(b["close"] for b in bars)
    return round((bars[-1]["close"] / peak - 1) * 100, 2)


def sharpe_ratio(bars: list, rf_annual: float = 1.5) -> float:
    rets = daily_returns(bars)
    if len(rets) < 20:
        return 0.0
    mean = sum(rets) / len(rets) * 252
    var = sum((r - mean / 252) ** 2 for r in rets) / (len(rets) - 1)
    vol = math.sqrt(var) * math.sqrt(252)
    return round((mean - rf_annual / 100) / vol, 2) if vol else 0.0


def sortino_ratio(bars: list, rf_annual: float = 1.5) -> float:
    rets = daily_returns(bars)
    if len(rets) < 20:
        return 0.0
    mean = sum(rets) / len(rets) * 252
    downside = [min(r, 0.0) for r in rets]
    dvar = sum(d ** 2 for d in downside) / len(downside)
    dvol = math.sqrt(dvar) * math.sqrt(252)
    return round((mean - rf_annual / 100) / dvol, 2) if dvol else 0.0


def calmar_ratio(bars: list) -> float:
    n = len(bars)
    if n < 252:
        return 0.0
    ann = (bars[-1]["close"] / bars[0]["close"]) ** (252 / (n - 1)) - 1
    mdd = abs(max_drawdown(bars)["mdd_pct"]) / 100
    return round(ann / mdd, 2) if mdd else 0.0


def win_rate(bars: list) -> float:
    rets = daily_returns(bars)
    if not rets:
        return 0.0
    return round(sum(1 for r in rets if r > 0) / len(rets) * 100, 2)


def var_cvar95(bars: list) -> dict:
    """95%置信单日VaR/CVaR（历史法，%）。"""
    rets = sorted(daily_returns(bars))
    if len(rets) < 100:
        return {"var95_pct": None, "cvar95_pct": None}
    k = max(1, int(len(rets) * 0.05))
    tail = rets[:k]
    return {"var95_pct": round(tail[-1] * 100, 2),
            "cvar95_pct": round(sum(tail) / len(tail) * 100, 2)}


def risk_profile(bars: list, rf_annual: float = 1.5) -> dict:
    mdd = max_drawdown(bars)
    vol = round(annualized_volatility(bars), 2)
    level = ("低波动" if vol < 12 else "中低波动" if vol < 18
             else "中波动" if vol < 25 else "中高波动" if vol < 33 else "高波动")
    out = {"volatility_pct": vol, "volatility_level": level,
           "max_drawdown": mdd, "current_drawdown_pct": current_drawdown(bars),
           "sharpe": sharpe_ratio(bars, rf_annual),
           "sortino": sortino_ratio(bars, rf_annual),
           "calmar": calmar_ratio(bars), "win_rate_pct": win_rate(bars),
           **var_cvar95(bars)}
    return out


def risk_grade(bars: list) -> str:
    """综合风险等级（回撤+波动），供方案配置参考。"""
    p = risk_profile(bars)
    score = p["volatility_pct"] + abs(p["max_drawdown"]["mdd_pct"])
    if score < 25:
        return "低风险"
    if score < 45:
        return "中风险"
    if score < 65:
        return "中高风险"
    return "高风险"

# -*- coding: utf-8 -*-
"""策略回测：估值分位驱动定投 vs 固定金额定投。

回答"估值纪律到底有没有用"：同一区间，分位档位调整投入与死板定额的对比。
口径：每月首个交易日按当月估值档位投入 multiple×基准金额；
     分位用截至当日的扩展窗口（避免未来函数），样本<12时按1.0倍。
"""
import data_catalog
import data_fetcher
import quant_valuation
from utils_config import get


def _month_keys(bars: list) -> list:
    seen, out = set(), []
    for b in bars:
        mk = b["date"][:7]
        if mk not in seen:
            seen.add(mk)
            out.append(b)
    return out


def _days(d1: str, d0: str) -> float:
    from datetime import date as _d
    a = _d.fromisoformat(d1)
    b = _d.fromisoformat(d0)
    return float((a - b).days)


def xirr(cashflows: list) -> float:
    """XIRR（年化内部收益率，%）：cashflows=[(date, amount)]，投入为负、收回为正。

    定投口径下 XIRR 比 (终值/投入)^(1/years)-1 更真实——后者隐含"全部本金
    从第一天起投"，而实际本金是逐月到位的。二分求解，None=无解。
    """
    flows = [(d, float(a)) for d, a in cashflows
             if d and a and _days(d, cashflows[0][0]) >= 0]
    if len(flows) < 2 or not (any(a > 0 for _, a in flows) and any(a < 0 for _, a in flows)):
        return None
    t0 = flows[0][0]

    def npv(r):
        return sum(a / (1 + r) ** (_days(d, t0) / 365.0) for d, a in flows)

    lo, hi = -0.9999, 10.0
    flo, fhi = npv(lo), npv(hi)
    if flo * fhi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = npv(mid)
        if abs(fm) < 1e-10:
            return mid * 100
        if flo * fm < 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return ((lo + hi) / 2) * 100


def _percentile_at(pe_hist: list, date_str: str, value: float, min_samples: int = 12):
    vals = [r["pe_ttm"] for r in pe_hist
            if r["pe_ttm"] and r["date"] <= date_str]
    if len(vals) < min_samples:
        return None  # 历史不足，按正常档
    return quant_valuation.percentile_rank(vals, value)


def dca_backtest(code: str, start: str = None, end: str = None,
                 monthly_amount: float = None, strategy: str = "both") -> dict:
    code = data_catalog.normalize_code(code)
    monthly_amount = monthly_amount or float(get("backtest.dca_monthly_amount", 1000))
    bars = data_fetcher.fetch_index_daily(code, start=start, end=end)
    if len(bars) < 120:
        return {"ok": False, "reason": f"区间交易日不足（{len(bars)}<120）"}

    pe_hist = []
    try:
        pe_hist = data_fetcher.fetch_index_pe_history(code)
    except Exception:
        pass

    monthly_bars = _month_keys(bars)
    results = {}
    for strat in ("plain", "valuation"):
        if strategy not in ("both", strat):
            continue
        units = 0.0
        invested = 0.0
        months = []
        for b in monthly_bars:
            amount = float(monthly_amount)
            if strat == "valuation":
                # 优先乐咕全历史（2005起月度，覆盖回测全程）；官方估值仅近20日，
                # 只作乐咕不支持时的兜底（且口径与分位不同源时只影响档位不影响分位基准）
                pe_at = None
                if pe_hist:
                    earlier = [r for r in pe_hist if r["date"] <= b["date"]]
                    pe_at = earlier[-1]["pe_ttm"] if earlier else None
                if pe_at is None:
                    try:
                        vals = data_fetcher.fetch_index_valuation(code)
                        pe_at = next((v["pe_ttm"] for v in reversed(vals)
                                      if v["date"] <= b["date"] and v["pe_ttm"]), None)
                    except Exception:
                        pass
                if pe_at is not None:
                    pct = _percentile_at(pe_hist or [], b["date"], pe_at)
                    mult = quant_valuation.dca_tier(pct)["multiple"] if pct is not None else 1.0
                else:
                    mult = 1.0
                amount *= mult
            units += amount / b["close"]
            invested += amount
            months.append({"date": b["date"], "invested": round(amount, 2),
                           "price": b["close"]})
        final_value = units * bars[-1]["close"]
        years = max(len(monthly_bars) / 12, 0.01)
        flows = [(m["date"], -m["invested"]) for m in months]
        flows.append((bars[-1]["date"], round(final_value, 2)))
        results[strat] = {
            "months": len(monthly_bars),
            "total_invested": round(invested, 0),
            "units": round(units, 2),
            "final_value": round(final_value, 0),
            "total_return_pct": round((final_value / invested - 1) * 100, 2),
            "annualized_pct": round(((final_value / invested) ** (1 / years) - 1) * 100, 2)
            if final_value > 0 and invested > 0 else None,
            "xirr_pct": round(xirr(flows), 2) if xirr(flows) is not None else None}

    out = {"ok": True, "code": code, "name": data_catalog.index_name(code),
           "period": [bars[0]["date"], bars[-1]["date"]],
           "base_monthly_amount": monthly_amount, "results": results,
           "has_valuation_series": bool(pe_hist)}
    if "plain" in results and "valuation" in results:
        diff = results["valuation"]["total_return_pct"] - results["plain"]["total_return_pct"]
        out["valuation_vs_plain_pct"] = round(diff, 2)
        out["conclusion"] = (f"估值分位纪律较固定定投收益{'高' if diff >= 0 else '低'}"
                             f"{abs(diff):.2f}个百分点（样本区间内）")
    out["caveats"] = [
        "回测未计交易费用与现金闲置收益",
        "估值纪律的优势体现在长期波动区间，单边牛市中通常跑输定额",
        "历史分位窗口随时间扩展，早期月份按1.0倍执行"]
    return out

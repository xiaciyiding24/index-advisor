# -*- coding: utf-8 -*-
"""ETF折溢价与流动性：IOPV现值溢价、历史溢价分布、成交活跃度。

高溢价买入 = 把未来的均值回归亏损提前锁定；跨境QDIIETF尤需检查。
"""
import data_catalog
import data_fetcher
import data_etf_catalog
from utils_config import get


def premium_report(etf_code: str) -> dict:
    etf = data_etf_catalog.get_etf(etf_code)
    code = data_catalog.normalize_code(etf_code)
    warn = float(get("premium.warn_pct", 0.5))
    danger = float(get("premium.danger_pct", 2.0))

    spot = None
    try:
        for row in data_fetcher.fetch_etf_spot():
            if row["code"] == code:
                spot = row
                break
    except Exception:
        pass

    # 历史溢价（场内价/净值-1），来自日线双口径
    hist = []
    try:
        rows = data_fetcher.fetch_etf_daily(code)
        vals = []
        for r in rows:
            if r.get("close") and r.get("nav"):
                vals.append((r["close"] / r["nav"] - 1) * 100)
        if vals:
            mean = sum(vals) / len(vals)
            mx, mn = max(vals), min(vals)
            last = vals[-1]
            hist = {"current_pct": round(last, 3), "mean_pct": round(mean, 3),
                    "max_pct": round(mx, 3), "min_pct": round(mn, 3),
                    "days_over_warn": round(sum(1 for v in vals if abs(v) > warn) / len(vals) * 100, 1),
                    "sample_days": len(vals)}
    except Exception:
        pass

    cur = spot.get("premium_pct") if spot else (hist or {}).get("current_pct")
    level = _level(cur, warn, danger)
    return {"code": code, "name": spot["name"] if spot else (etf["name"] if etf else code),
            "price": spot.get("price") if spot else None,
            "iopv": spot.get("iopv") if spot else None,
            "premium_pct": round(cur, 3) if cur is not None else None,
            "level": level,
            "history": hist,
            "advice": _advice(level, cur, warn, danger)}


def _level(cur, warn, danger):
    if cur is None:
        return "未知"
    if abs(cur) >= danger:
        return "危险"
    if abs(cur) >= warn:
        return "偏离"
    return "正常"


def _advice(level, cur, warn, danger):
    if level == "未知" or cur is None:
        return "无IOPV/净值参照，折溢价不可评估"
    if level == "危险":
        return (f"折溢价{cur}%已超{danger}%危险线：切勿按市价追买"
                "（跨境QDII高溢价频发），等待回落或换联接基金")
    if level == "偏离":
        return f"折溢价{cur}%超出±{warn}%正常区间：市价单留意冲击，可限价或分笔"
    return f"折溢价{cur}%在正常区间，场内交易成本可忽略"


def liquidity_report(etf_code: str, window_days: int = 20) -> dict:
    """流动性：近N日日均成交额（万元）+ 换手估算。"""
    code = data_catalog.normalize_code(etf_code)
    etf = data_etf_catalog.get_etf(code)
    rows = data_fetcher.fetch_etf_daily(code)
    tail = [r for r in rows[-window_days:] if r.get("amount")]
    avg_amount = (sum(r["amount"] for r in tail) / len(tail)) if tail else None
    # demo/live amount单位不同：东财为元；统一换算万元
    avg_wan = round(avg_amount / 1e4, 1) if avg_amount else None
    scale = etf.get("scale_yi") if etf else None
    turnover = None
    if avg_wan and scale:
        turnover = round(avg_wan * 1e4 / (scale * 1e8) * 100 * 252, 1)  # 年化换手%
    level = ("极活跃" if avg_wan and avg_wan > 50000
             else "活跃" if avg_wan and avg_wan > 10000
             else "一般" if avg_wan and avg_wan > 1000
             else "清淡" if avg_wan else "未知")
    return {"code": code, "window_days": len(tail),
            "avg_amount_wan": avg_wan, "scale_yi": scale,
            "annual_turnover_pct": turnover, "level": level,
            "note": "日均成交额低于1000万清淡品种，大额进出建议拆单或选更大品种"
            if level in ("清淡", "未知") else None}

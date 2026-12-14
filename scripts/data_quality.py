# -*- coding: utf-8 -*-
"""数据质量守门：实时价 vs 日K收盘 三级交叉验证 + 序列缺口/估值陈旧检测。

教训（gold-advisor）：同一secid东财实时与K线可能背离（历史背离率~57%），
任何用于决策的数据必须交叉验证，背离超阈值标红并建议降级数据源。
"""
from datetime import date, datetime

import data_catalog
import data_fetcher

DEV_WARN_PCT = 3.0    # 实时 vs K线收盘 偏离3%预警
DEV_FAIL_PCT = 8.0    # 偏离8%判数据异常（A股涨跌停10%内正常波动不应超此值）
VAL_STALE_DAYS = 45   # 官方估值超过45天未更新 → 提示该指数估值不可用
GAP_DAYS = 20         # 日线相邻间隔超过20自然日 → 序列缺口


def _dev_pct(a: float, b: float):
    if not a or not b:
        return None
    return round((a / b - 1) * 100, 3)


def check_index(code: str, use_cache_only: bool = False) -> dict:
    """单个指数的数据体检：{ok, issues:[{type,level,detail}], downgraded}。"""
    code = data_catalog.normalize_code(code)
    issues = []

    bars = data_fetcher.fetch_index_daily(code)
    if not bars:
        return {"code": code, "ok": False, "downgraded": True,
                "issues": [{"type": "daily", "level": "fail",
                            "detail": "日线数据完全不可用"}]}
    last = bars[-1]

    # 1) 实时 vs 日K收盘 交叉验证
    realtime = data_fetcher.fetch_index_realtime([code]).get(code)
    if realtime and realtime.get("price"):
        dev = _dev_pct(realtime["price"], last["close"])
        if dev is not None and abs(dev) >= DEV_FAIL_PCT:
            issues.append({"type": "realtime_vs_kline", "level": "fail",
                           "detail": f"实时价{realtime['price']}与日K收盘{last['close']}偏离{dev}%"
                                     f"（>{DEV_FAIL_PCT}%判数据源异常，建议改用K线口径）"})
        elif dev is not None and abs(dev) >= DEV_WARN_PCT:
            issues.append({"type": "realtime_vs_kline", "level": "warn",
                           "detail": f"实时价与日K收盘偏离{dev}%（盘中正常波动范围）"})
    else:
        issues.append({"type": "realtime", "level": "info",
                       "detail": "实时行情不可用，已用日K收盘口径（收盘后分析不受影响）"})

    # 2) 日线新鲜度
    last_date = last["date"]
    days_lag = (date.today() - datetime.strptime(last_date, "%Y-%m-%d").date()).days
    if days_lag > 7:
        issues.append({"type": "stale_daily", "level": "warn",
                       "detail": f"日K最新日期{last_date}，滞后{days_lag}天"})

    # 3) 序列缺口
    gaps = []
    for a, b in zip(bars[:-1], bars[1:]):
        d1 = datetime.strptime(a["date"], "%Y-%m-%d").date()
        d2 = datetime.strptime(b["date"], "%Y-%m-%d").date()
        if (d2 - d1).days > GAP_DAYS:
            gaps.append(f"{a['date']}→{b['date']}")
    if gaps:
        issues.append({"type": "daily_gap", "level": "warn",
                       "detail": f"发现{len(gaps)}处序列缺口: {'; '.join(gaps[:3])}"})

    # 4) 估值陈旧（有则查）
    try:
        vals = data_fetcher.fetch_index_valuation(code)
        if vals:
            v_lag = (date.today() - datetime.strptime(vals[-1]["date"], "%Y-%m-%d").date()).days
            if v_lag > VAL_STALE_DAYS:
                issues.append({"type": "stale_valuation", "level": "warn",
                               "detail": f"官方估值最后更新{vals[-1]['date']}（{v_lag}天前），"
                                         "估值分位结论需谨慎"})
        else:
            issues.append({"type": "no_valuation", "level": "info",
                           "detail": "无官方估值序列（多为非中证编制指数），估值分析不可用"})
    except Exception:
        issues.append({"type": "no_valuation", "level": "info",
                       "detail": "估值数据获取失败，估值分析不可用"})

    failed = [i for i in issues if i["level"] == "fail"]
    return {"code": code, "name": data_catalog.index_name(code),
            "ok": not failed, "downgraded": bool(failed), "issues": issues}


def check_etf(code: str) -> dict:
    """ETF三源交叉：场内价 vs IOPV vs 单位净值（净溢价/折价异常检测）。"""
    code = data_catalog.normalize_code(code)
    issues = []
    spot = {}
    try:
        for row in data_fetcher.fetch_etf_spot():
            if row["code"] == code:
                spot = row
                break
    except Exception:
        issues.append({"type": "spot", "level": "info", "detail": "ETF快照不可用"})
    nav_rows = []
    try:
        nav_rows = data_fetcher.fetch_etf_nav(code)
    except Exception:
        pass

    premium = spot.get("premium_pct")
    if premium is not None and abs(premium) >= 2.0:
        issues.append({"type": "premium_extreme", "level": "fail",
                       "detail": f"折溢价{premium}%异常（|≥2%|），场内交易注意冲击成本/套利风险"})
    elif premium is not None and abs(premium) >= 0.5:
        issues.append({"type": "premium_warn", "level": "warn",
                       "detail": f"折溢价{premium}%偏离合理区间（|≥0.5%|）"})

    if spot.get("price") and nav_rows and nav_rows[-1].get("nav"):
        nav = nav_rows[-1]["nav"]
        dev = _dev_pct(spot["price"], nav)
        if dev is not None and abs(dev) >= 3.0:
            issues.append({"type": "price_vs_nav", "level": "fail",
                           "detail": f"场内价与单位净值偏离{dev}%，警惕高溢价品种"})
    if not nav_rows:
        issues.append({"type": "nav", "level": "info", "detail": "净值序列不可用，跟踪分析降级为价格口径"})

    return {"code": code, "name": spot.get("name", code), "ok":
            not [i for i in issues if i["level"] == "fail"],
            "downgraded": bool([i for i in issues if i["level"] == "fail"]),
            "spot": spot, "issues": issues}


def run_checks(codes: list, code_type: str = "index") -> dict:
    results = [check_etf(c) if code_type == "etf" else check_index(c) for c in codes]
    return {"checked_at": datetime.now().isoformat(timespec="seconds"),
            "total": len(results),
            "passed": sum(1 for r in results if r["ok"]),
            "downgraded": [r["code"] for r in results if r["downgraded"]],
            "results": results}


if __name__ == "__main__":
    import json
    import sys
    codes = sys.argv[1:] or ["000300"]
    print(json.dumps(run_checks(codes), ensure_ascii=False, indent=2))

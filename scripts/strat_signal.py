# -*- coding: utf-8 -*-
"""定投/止盈信号：估值分位五档定投倍数 + 分批止盈触发检查。

纪律先于预测：信号只依赖估值分位与股债性价比，不预测涨跌。
"""
import data_catalog
import quant_valuation


def dca_signal(code: str) -> dict:
    """单指数定投信号：估值档位 × 定投倍数 + ERP辅助。"""
    code = data_catalog.normalize_code(code)
    val = quant_valuation.valuation_report(code)
    if val.get("tier") is None:
        return {"ok": False, "code": code, "reason": val.get("note", "估值不可用")}
    erp = None
    if code == "000300":
        try:
            erp = quant_valuation.erp_report(code)
        except Exception:
            pass
    return {"ok": True, "code": code, "name": val["name"],
            "pe_ttm": val["pe_ttm"],
            "pe_percentile_main": quant_valuation.first_not_none(
                val["pe_percentile"].get("5y"), val["pe_percentile"].get("full"),
                val["pe_percentile"].get("dj_full")),
            "tier": val["tier"], "dca": val["dca"],
            "erp_advice": erp.get("advice") if erp and erp.get("ok") else None,
            "note": val["note"]}


def signal_batch(codes: list) -> list:
    out = []
    for c in codes:
        s = dca_signal(c)
        if s.get("ok"):
            out.append({"code": s["code"], "name": s["name"], "tier": s["tier"],
                        "multiple": s["dca"]["multiple"], "action": s["dca"]["action"]})
    out.sort(key=lambda x: -x["multiple"])
    return out


def take_profit_check(code: str) -> dict:
    """止盈检查：分位超阈值触发分批止盈计划（比例来自config take_profit.tranches）。"""
    code = data_catalog.normalize_code(code)
    val = quant_valuation.valuation_report(code)
    pct = quant_valuation.first_not_none(
        (val.get("pe_percentile") or {}).get("5y"),
        (val.get("pe_percentile") or {}).get("full"),
        (val.get("pe_percentile") or {}).get("dj_full"))
    if pct is None:
        return {"ok": False, "code": code, "reason": "估值分位不可用"}
    exit_at = 90
    try:
        from utils_config import get
        exit_at = int(get("take_profit.percentile_exit", 90))
        tranches = get("take_profit.tranches", [0.3, 0.3, 0.4])
    except Exception:
        tranches = [0.3, 0.3, 0.4]
    triggered = pct >= exit_at
    plan = None
    if triggered:
        steps = []
        cum = 0.0
        for i, t in enumerate(tranches):
            cum += t
            steps.append({"batch": i + 1, "sell_pct": t, "cumulative_pct": round(cum, 2),
                          "suggested_trigger": f"分位持续≥{exit_at + i * 2}%"})
        plan = steps
    return {"ok": True, "code": code, "name": val["name"],
            "pe_percentile": pct, "exit_threshold": exit_at,
            "triggered": triggered,
            "plan": plan,
            "advice": (f"估值分位{pct}%已超{exit_at}%，建议按{tranches}分批止盈"
                       if triggered else
                       f"估值分位{pct}%未达止盈线{exit_at}%，继续持有并维持定投纪律")}

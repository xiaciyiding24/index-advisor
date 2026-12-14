# -*- coding: utf-8 -*-
"""同指数选基引擎：把"买哪个ETF"变成可解释的加权评分。

评分维度（config etf_selection.weights）：跟踪质量0.35 / 费率0.25 /
规模0.25 / 流动性0.15。硬性门槛：规模≥2亿（防清盘）。
评分先归一到0-100再加权，输出完整打分表与推荐理由。
"""
import math

import data_catalog
import data_etf_catalog
import etf_premium
import etf_tracking
from utils_config import get


def _clamp100(v):
    return max(0.0, min(100.0, v))


def _tracking_score(te: float) -> float:
    """TE 0.1%→100，2%→0 线性递减。"""
    if te is None:
        return None
    return _clamp100(100 - (te - 0.1) / (2.0 - 0.1) * 100)


def _relative_score(values: list, value, higher_better=True) -> float:
    """组内相对分：min→0，max→100。None或全等时给中性分60。"""
    vals = [v for v in values if v is not None]
    if value is None or not vals:
        return None
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return 60.0
    score = (value - lo) / (hi - lo) * 100
    return _clamp100(score if higher_better else 100 - score)


def _log_scale_score(values: list, value) -> float:
    """规模/流动性用对数相对分（数量级差异大）。"""
    vals = [v for v in values if v and v > 0]
    if not vals or not value or value <= 0:
        return None
    logs = [math.log10(v) for v in vals]
    lv = math.log10(value)
    lo, hi = min(logs), max(logs)
    return _clamp100((lv - lo) / (hi - lo) * 100) if hi > lo else 60.0


def _fee_score(fee: float, fees: list) -> float:
    return _relative_score(fees, fee, higher_better=False)


def _liquidity_avg(code: str, window_days: int = 20):
    try:
        rep = etf_premium.liquidity_report(code, window_days)
        return rep.get("avg_amount_wan")
    except Exception:
        return None


def select_etf(index_code: str, top: int = 5, max_candidates: int = 8,
               with_tracking: bool = True) -> dict:
    index_code = data_catalog.normalize_code(index_code)
    idx = data_catalog.get_index(index_code)
    if not idx:
        return {"ok": False, "reason": f"未知指数{index_code}"}
    cfg = get("etf_selection.weights", {})
    w_trk = float(cfg.get("tracking", 0.35))
    w_fee = float(cfg.get("fee", 0.25))
    w_scale = float(cfg.get("scale", 0.25))
    w_liq = float(cfg.get("liquidity", 0.15))
    min_scale = float(get("etf_selection.min_scale_yi", 2.0))

    candidates = data_etf_catalog.etfs_by_index(index_code)[:max_candidates]
    if not candidates:
        return {"ok": False, "reason": f"指数{index_code}无场内ETF跟踪"}

    # 流动性（逐只拉日线，demo为本地文件）
    liq = {e["code"]: _liquidity_avg(e["code"]) for e in candidates}
    fees = [data_etf_catalog.fee_total(e) for e in candidates]
    scales = [e["scale_yi"] for e in candidates]

    tracking_map = {}
    if with_tracking:
        for e in candidates[:5]:  # 跟踪误差只算前5（控制耗时），其余按None处理
            try:
                t = etf_tracking.tracking_analysis(e["code"], index_code, window_days=252)
                tracking_map[e["code"]] = t.get("te_nav_ann_pct")
            except Exception:
                tracking_map[e["code"]] = None

    rows = []
    for e in candidates:
        code = e["code"]
        fee_total = data_etf_catalog.fee_total(e)
        te = tracking_map.get(code)
        s_trk = _tracking_score(te) if with_tracking else None
        s_fee = _fee_score(fee_total, fees)
        s_scale = _log_scale_score(scales, e["scale_yi"])
        s_liq = _log_scale_score(list(liq.values()), liq.get(code))

        parts = []
        if s_trk is not None:
            parts.append(s_trk * w_trk)
        if s_fee is not None:
            parts.append(s_fee * w_fee)
        if s_scale is not None:
            parts.append(s_scale * w_scale)
        if s_liq is not None:
            parts.append(s_liq * w_liq)
        used_w = (w_trk if s_trk is not None else 0) + w_fee + \
                 (w_scale if s_scale is not None else 0) + \
                 (w_liq if s_liq is not None else 0)
        composite = round(sum(parts) / used_w, 1) if used_w and parts else None

        pass_scale = (e["scale_yi"] or 0) >= min_scale
        rows.append({
            "code": code, "name": e["name"], "company": e["company"],
            "scale_yi": e["scale_yi"], "fee_total_pct": fee_total,
            "inception": e["inception"],
            "te_nav_ann_pct": round(te, 3) if te is not None else None,
            "avg_amount_wan": liq.get(code),
            "scores": {"tracking": round(s_trk, 1) if s_trk is not None else None,
                       "fee": round(s_fee, 1) if s_fee is not None else None,
                       "scale": round(s_scale, 1) if s_scale is not None else None,
                       "liquidity": round(s_liq, 1) if s_liq is not None else None},
            "composite": composite,
            "pass_min_scale": pass_scale,
            "reasons": _reasons(e, te, fee_total, liq.get(code), pass_scale),
        })

    rows.sort(key=lambda r: (not r["pass_min_scale"], -(r["composite"] or 0)))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    ok_rows = [r for r in rows if r["pass_min_scale"] and r["composite"] is not None]
    return {"ok": True, "index_code": index_code,
            "index_name": idx["name"],
            "candidates": len(candidates), "weights": {"tracking": w_trk, "fee": w_fee,
                                                       "scale": w_scale, "liquidity": w_liq},
            "rows": rows[:top],
            "recommendation": _recommend(ok_rows[0], idx["name"]) if ok_rows else None,
            "disclaimer": "评分为研究参考，非投资建议"}


def _reasons(e, te, fee, avg_wan, pass_scale):
    rs = []
    if not pass_scale:
        rs.append(f"规模{e['scale_yi']}亿低于清盘警戒线")
    if te is not None:
        rs.append(f"年化跟踪误差{te:.2f}%")
    if fee is not None:
        rs.append(f"综合费率{fee}%/年")
    if avg_wan:
        rs.append(f"日均成交{avg_wan:.0f}万元")
    if e["company"]:
        rs.append(f"管理人{e['company']}")
    return rs


def _recommend(top_row, index_name):
    if not top_row:
        return None
    return (f"跟踪{index_name}优先考虑 {top_row['code']} {top_row['name']}"
            f"（{top_row['company']}）："
            + "；".join(top_row["reasons"]))

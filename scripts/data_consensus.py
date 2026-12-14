# -*- coding: utf-8 -*-
"""成份股质量汇总：权重集中度（CR/HHI）+ 前N大权重基本面加权 → 质量评分。

指数基金经理视角：指数质量 ≈ 权重股东的基本面 × 权重 + 集中度风险。
前N大权重（默认20，config quality.top_n_weights）代表指数大头；
权重合计过低时提示覆盖不足。网络调用逐股有缓存，首次较慢属预期。
"""
import data_fetcher
from utils_config import get


def top_weights(index_code: str, n: int = None) -> list:
    n = n or int(get("quality.top_n_weights", 20))
    doc = data_fetcher.fetch_index_cons_weight(index_code)
    rows = [r for r in doc.get("rows", []) if r.get("weight")]
    rows.sort(key=lambda r: -r["weight"])
    return rows[:n]


def weight_concentration(index_code: str) -> dict:
    """CR5/CR10/HHI（全样本口径）。HHI=Σ(weight%)²/10000，<0.05分散，>0.15集中。"""
    doc = data_fetcher.fetch_index_cons_weight(index_code)
    ws = [r["weight"] for r in doc.get("rows", []) if r.get("weight")]
    if not ws:
        return {"count": 0, "cr5": None, "cr10": None, "cr20": None, "hhi": None,
                "level": None, "as_of": doc.get("as_of")}
    total = sum(ws) or 1.0
    ws_sorted = sorted(ws, reverse=True)
    hhi = sum((w / total) ** 2 for w in ws)
    cr5 = sum(ws_sorted[:5]) / total * 100
    cr10 = sum(ws_sorted[:10]) / total * 100
    cr20 = sum(ws_sorted[:20]) / total * 100
    level = ("高度集中" if hhi > 0.15 else "较集中" if hhi > 0.08
             else "均衡" if hhi > 0.04 else "高度分散")
    return {"count": len(ws), "cr5": round(cr5, 2), "cr10": round(cr10, 2),
            "cr20": round(cr20, 2), "hhi": round(hhi, 4), "level": level,
            "as_of": doc.get("as_of")}


def _roe_score(roe):
    if roe is None:
        return None
    return max(0.0, min(100.0, 50 + (roe - 10) * 4))


def _growth_score(g):
    if g is None:
        return None
    return max(0.0, min(100.0, 50 + (g - 8) * 2.5))


def _hhi_score(hhi):
    if hhi is None:
        return None
    return max(0.0, min(100.0, 100 - hhi * 500))


def quality_snapshot(index_code: str, top_n: int = None) -> dict:
    """前N大权重加权质量画像 + 综合质量分（0-100）。"""
    top_n = top_n or int(get("quality.top_n_weights", 20))
    min_sum = float(get("quality.min_weight_sum", 0.4))
    weights = top_weights(index_code, top_n)
    conc = weight_concentration(index_code)

    items, missing = [], []
    for w in weights:
        fund = data_fetcher.fetch_stock_fundamental(w["code"])
        if not fund or all(fund.get(k) is None for k in ("roe", "net_profit_growth")):
            missing.append(w["code"])
            fund = {"code": w["code"], "name": w.get("name"), "roe": None,
                    "net_profit_growth": None, "revenue_growth": None}
        items.append({**fund, "name": fund.get("name") or w.get("name"),
                      "weight": w["weight"]})

    total_w = sum(i["weight"] for i in items) or 1.0
    rows = [i for i in items if i["roe"] is not None]
    if rows:
        w_roe = sum(i["weight"] for i in rows) / sum(i["weight"] for i in rows)
        weighted_roe = sum(i["roe"] * i["weight"] for i in rows) / sum(i["weight"] for i in rows)
    else:
        weighted_roe = None
    rows_g = [i for i in items if i["net_profit_growth"] is not None]
    weighted_growth = (sum(i["net_profit_growth"] * i["weight"] for i in rows_g)
                       / sum(i["weight"] for i in rows_g)) if rows_g else None

    coverage = total_w  # 前N权重合计（指数成分口径）
    scores = {"roe": _roe_score(weighted_roe), "growth": _growth_score(weighted_growth),
              "concentration": _hhi_score(conc.get("hhi"))}
    valid = [v for v in scores.values() if v is not None]
    composite = round(0.4 * scores["roe"] + 0.3 * scores["growth"] + 0.3 * scores["concentration"],
                      1) if len(valid) == 3 else (round(sum(valid) / len(valid), 1) if valid else None)

    return {"index_code": index_code, "as_of": conc.get("as_of"),
            "top_n": top_n, "coverage_pct": round(coverage, 2),
            "coverage_warning": coverage < min_sum * 100,
            "weighted_roe": round(weighted_roe, 2) if weighted_roe is not None else None,
            "weighted_net_profit_growth": (round(weighted_growth, 2)
                                           if weighted_growth is not None else None),
            "concentration": conc,
            "scores": {k: (round(v, 1) if v is not None else None) for k, v in scores.items()},
            "quality_score": composite,
            "missing_fundamentals": missing,
            "items": items}


if __name__ == "__main__":
    import json
    import sys
    code = sys.argv[1] if len(sys.argv) > 1 else "000300"
    snap = quality_snapshot(code)
    items = snap.pop("items")
    print(json.dumps(snap, ensure_ascii=False, indent=2))
    for i in items[:10]:
        print(f"  {i['code']} {i['name']:<8} w={i['weight']:>5.2f}% "
              f"ROE={i['roe']} 增速={i['net_profit_growth']}")

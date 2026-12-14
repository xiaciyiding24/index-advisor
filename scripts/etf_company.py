# -*- coding: utf-8 -*-
"""基金公司维度分析：同一指数各家公司的竞争格局 + 单家公司ETF版图。

指数同质化极强（跟踪同一指数的ETF持仓几乎一样），公司维度的差异在：
费率战、规模（流动性/清盘风险）、产品线完整度、做市与套利服务。
"""
import data_catalog
import data_etf_catalog


def index_companies_report(index_code: str) -> dict:
    """跟踪同一指数的各基金公司横向对比。"""
    index_code = data_catalog.normalize_code(index_code)
    idx = data_catalog.get_index(index_code)
    if not idx:
        return {"ok": False, "reason": f"未知指数{index_code}"}
    etfs = data_etf_catalog.etfs_by_index(index_code)
    by_co = {}
    for e in etfs:
        co = e["company"] or "未知"
        a = by_co.setdefault(co, {"company": co, "etf_count": 0,
                                  "total_scale": 0.0, "min_fee": None,
                                  "largest": None, "earliest": None})
        a["etf_count"] += 1
        a["total_scale"] += e["scale_yi"] or 0
        fee = data_etf_catalog.fee_total(e)
        if fee is not None and (a["min_fee"] is None or fee < a["min_fee"]):
            a["min_fee"] = fee
        if a["largest"] is None or (e["scale_yi"] or 0) > (a["largest"]["scale_yi"] or 0):
            a["largest"] = e
        if e["inception"] and (a["earliest"] is None or e["inception"] < a["earliest"]):
            a["earliest"] = e["inception"]
    rows = sorted(by_co.values(), key=lambda r: -r["total_scale"])
    for r in rows:
        r["total_scale"] = round(r["total_scale"], 2)
        r["min_fee"] = r["min_fee"]
        r["largest_code"] = r.pop("largest")["code"]
        r["largest_name"] = None
    # 补充最大产品名
    for r in rows:
        for e in etfs:
            if e["code"] == r["largest_code"]:
                r["largest_name"] = e["name"]
                break
    total = sum(r["total_scale"] for r in rows) or 1.0
    for r in rows:
        r["share_pct"] = round(r["total_scale"] / total * 100, 1)
    fee_floor = min((r["min_fee"] for r in rows if r["min_fee"] is not None), default=None)
    return {"ok": True, "index_code": index_code, "index_name": idx["name"],
            "etf_total": len(etfs), "companies": len(rows),
            "fee_floor_pct": fee_floor,
            "rows": rows,
            "note": f"费率下限{fee_floor}%/年（同指数产品同质化，费率与流动性是核心差异）"
            if fee_floor is not None else None}


def company_etf_profile(company: str) -> dict:
    """单家公司ETF版图：规模、覆盖指数类别分布。"""
    stats = data_etf_catalog.company_stats(company)
    if not stats:
        return {"ok": False, "reason": f"未找到基金公司'{company}'"}
    a = stats[0]
    cat = {}
    for e in data_etf_catalog.all_etfs():
        if e["company"] != company:
            continue
        c = data_catalog.category_of(e["index_code"]) if e["index_code"] else "未分类"
        cat[c] = cat.get(c, 0) + 1
    top5 = data_etf_catalog.company_stats()  # 用于体量排名
    rank = next((i + 1 for i, s in enumerate(top5) if s["company"] == company), None)
    return {"ok": True, "company": company,
            "etf_count": a["etf_count"], "total_scale_yi": a["total_scale"],
            "index_count": a["index_count"],
            "scale_rank": rank, "scale_rank_total": len(top5),
            "category_distribution": dict(sorted(cat.items(), key=lambda kv: -kv[1])),
            "note": _profile_note(a, cat)}


def _profile_note(a, cat):
    biggest = max(cat.items(), key=lambda kv: kv[1])[0] if cat else None
    parts = [f"共{a['etf_count']}只ETF、合计规模{a['total_scale']:.0f}亿、覆盖{a['index_count']}个指数"]
    if biggest:
        parts.append(f"产品线以{biggest}类为主")
    if a["total_scale"] > 2000:
        parts.append("头部管理人，规模与做市生态优势明显")
    elif a["total_scale"] < 50:
        parts.append("规模较小，单品流动性需逐一核查")
    return "；".join(parts)

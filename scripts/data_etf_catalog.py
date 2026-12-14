# -*- coding: utf-8 -*-
"""ETF目录：全市场场内ETF ↔ 跟踪指数映射 + 基金公司维度聚合。

种子数据 data/etf_catalog.json（version 为快照日期），由 data_catalog_refresh.py
用东财/akshare 公开接口整体刷新：新发/下架检测、跟踪指数官方代码回解、规模回填。
联接基金为场外品种，不在本表——用 find_feeders_for_index() 按名称匹配发现。
"""
import json
import re
from functools import lru_cache

import data_catalog
from utils_paths import data_dir


def _norm_company(name: str) -> str:
    """公司名归一：'华夏基金'→'华夏'，与简称口径统一，防聚合时拆分。"""
    if not name:
        return ""
    return re.sub(r"基金$", "", name).strip()


@lru_cache(maxsize=1)
def _load() -> dict:
    p = data_dir() / "etf_catalog.json"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _long(e: dict) -> dict:
    """紧凑键 → 完整键。"""
    return {
        "code": e.get("c", ""), "name": e.get("n", ""), "exchange": e.get("ex", ""),
        "index_code": e.get("i", ""), "index_name": e.get("in", ""),
        "company": _norm_company(e.get("co", "")), "mgmt_fee": e.get("m"), "custody_fee": e.get("u"),
        "scale_yi": e.get("s"), "inception": e.get("d", ""), "fund_type": e.get("t", ""),
    }


def catalog_version() -> str:
    return _load().get("version", "")


def all_etfs() -> list:
    return [_long(e) for e in _load()["etfs"]]


def get_etf(code: str):
    code = data_catalog.normalize_code(code)
    for e in _load()["etfs"]:
        if e["c"] == code:
            return _long(e)
    return None


def etfs_by_index(index_code: str) -> list:
    """跟踪同一指数的全部ETF，规模降序（规模相同时费率低者在前）。"""
    code = data_catalog.resolve(index_code)
    hits = [_long(e) for e in _load()["etfs"] if e.get("i") == code]
    hits.sort(key=lambda x: (-(x["scale_yi"] or 0), (x["mgmt_fee"] or 9)))
    return hits


def etf_count_for_index(index_code: str) -> int:
    code = data_catalog.resolve(index_code)
    return sum(1 for e in _load()["etfs"] if e.get("i") == code)


def search_etf(keyword: str, limit: int = 30) -> list:
    kw = (keyword or "").strip().lower()
    if not kw:
        return []
    hits = [_long(e) for e in _load()["etfs"]
            if kw in e["c"] or kw in e["n"].lower() or kw in (e.get("in") or "").lower()]
    return hits[:limit]


def companies_for_index(index_code: str) -> list:
    """跟踪该指数的基金公司列表（按合计规模降序）。"""
    scale = {}
    for e in etfs_by_index(index_code):
        scale[e["company"]] = scale.get(e["company"], 0) + (e["scale_yi"] or 0)
    return sorted(scale, key=lambda k: -scale[k])


def company_stats(company: str = None) -> list:
    """基金公司ETF版图：{company, etf_count, total_scale, index_count}。"""
    agg = {}
    for e in all_etfs():
        co = e["company"]
        if not co:
            continue
        if company and co != company:
            continue
        a = agg.setdefault(co, {"company": co, "etf_count": 0, "total_scale": 0.0, "indices": set()})
        a["etf_count"] += 1
        a["total_scale"] += e["scale_yi"] or 0
        if e["index_code"]:
            a["indices"].add(e["index_code"])
    rows = [{"company": a["company"], "etf_count": a["etf_count"],
             "total_scale": round(a["total_scale"], 2),
             "index_count": len(a["indices"])} for a in agg.values()]
    rows.sort(key=lambda r: -r["total_scale"])
    return rows


def fee_total(etf: dict) -> float:
    """管理+托管合计费率（%/年）。"""
    m = etf.get("mgmt_fee")
    c = etf.get("custody_fee")
    if m is None or c is None:
        return None
    return round(float(m) + float(c), 3)


def has_etf(index_code: str) -> bool:
    return etf_count_for_index(index_code) > 0


# ── 联接基金发现（场外，按名称匹配）──────────────────────────

def find_feeders_for_index(index_code: str, fund_list: list) -> list:
    """在场外基金名单中找该指数的联接基金。

    匹配规则：基金名称含指数名（或去'中证/国证'前缀短名）且含'联接'。
    fund_list 来自 data_fetcher.fetch_fund_list()（demo模式读sample）。
    """
    idx = data_catalog.get_index(index_code)
    if not idx:
        return []
    name = idx["name"]
    short = name.replace("中证", "").replace("国证", "").replace("上证", "")
    out = []
    seen = set()
    for f in fund_list:
        fname = (f.get("name") or "").replace(" ", "")
        if "联接" not in fname:
            continue
        if name in fname or (len(short) >= 3 and short in fname):
            # 同名A/C等份额视为不同代码保留；完全重名去重
            key = f.get("code")
            if key in seen:
                continue
            seen.add(key)
            out.append({"code": f["code"], "name": f.get("name", ""),
                        "fund_type": f.get("type", ""), "company": f.get("company", "")})
    return out

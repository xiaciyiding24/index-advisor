# -*- coding: utf-8 -*-
"""data_catalog_refresh.py — 目录时效引擎（v1.2 新增）

解决两个老问题：
① data/ 下两份目录是 2026-09 的手工快照，ETF 每月有新发/下架，无人能刷新；
② 旧目录把中文名当指数代码写进 code 字段，这批指数在真实后端一律取不到数。

数据链路（全部公开接口）：
  ① akshare.fund_etf_spot_em()  → 全市场场内 ETF 实时快照（代码/名称/规模/成交额/折价率）
  ② 东财 FundMNBasicInformation → 单只 ETF 的官方跟踪指数代码 INDEXCODE / 指数名 / 公司 / 成立日
  ③ push2his K线前缀探测        → 为指数代码确定能取到行的 secid（1.沪 / 0.深 / 2.中证）
  ④ data_fetcher._em_fund_fees  → 管理/托管费率（仅 --fees 时逐只抓，慢）

产出：可审查的 diff 计划；apply 时写回 data/*.json（旧文件留 .bak），完整报告写运行时
outputs/ 目录 —— 包内不留产物。

用法：
  python data_catalog_refresh.py status
  python data_catalog_refresh.py plan  [--limit 300] [--fees]
  python data_catalog_refresh.py apply --yes [--fees]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import time
from pathlib import Path

import data_catalog
import data_etf_catalog
import data_fetcher
import utils_cache
from utils_paths import data_dir, outputs_dir

CJK = re.compile(r"[一-鿿]")
_UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)",
       "Referer": "https://fund.eastmoney.com/"}
_QUOTE_REFERER = {"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}
_BASIC_URL = "https://fundmobapi.eastmoney.com/FundMNewApi/FundMNBasicInformation"
_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
_UT = "7eea2edcaed734bea9c332c59c17d209"

ETF_FIELDS = ("code", "name", "exchange", "index_code", "index_name", "company",
              "mgmt_fee", "custody_fee", "scale_yi", "inception", "fund_type")

# 新指数的中文关键词大类（自上而下首个命中；都不命中归"主题"）
CATEGORY_RULES = [
    ("债券", ("国债", "政策性金融", "同业存单", "信用债", "城投", "可转债", "美元债", "短融")),
    ("商品", ("黄金", "上海金", "原油", "豆粕", "能化", "白银", "期货", "商品")),
    ("港股", ("港股通", "恒生", "H股", "中华港股")),
    ("跨境", ("纳斯达克", "标普", "日经", "东证", "德国", "法国", "印度", "巴西",
              "亚太", "美国", "沙特", "东南亚", "越南", "中概", "海外")),
    ("策略", ("红利", "低波", "现金流", "质量", "价值", "成长", "ESG", "动量",
              "低估值", "策略", "增强")),
    ("行业", ("银行", "证券", "保险", "房地产", "有色", "钢铁", "煤炭", "化工", "汽车",
              "家电", "食品", "饮料", "酒", "农业", "交通", "电力", "传媒", "通信",
              "计算机", "电子", "机械", "建筑", "医药", "消费", "军工", "光伏", "电池")),
    ("主题", ("算力", "人工智能", "芯片", "半导体", "新能源", "游戏", "机器人", "卫星",
              "工程机械", "畜牧", "粮食", "旅游", "影视", "元宇宙", "智能汽车",
              "基础设施", "央企", "国企", "战略新兴")),
    ("宽基", ("沪深300", "中证500", "中证1000", "中证2000", "上证50", "科创", "创业",
              "中证A", "MSCI", "富时", "中小", "上证", "深证", "国证", "300", "500", "1000")),
]


def _today() -> str:
    return dt.date.today().isoformat()


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f or f in (float("inf"), float("-inf")) else f


def normalize_index_name(name: str) -> str:
    """指数名归一：剥掉'指数/成份/成分'等尾缀与全角括号，便于跨源对齐。"""
    s = (name or "").strip().replace("（", "(").replace("）", ")")
    s = re.sub(r"(成份|成分)?指数$", "", s)
    s = re.sub(r"指数$", "", s)
    return s.strip()


def category_of_name(name: str) -> str:
    s = name or ""
    for cat, kws in CATEGORY_RULES:
        if any(k in s for k in kws):
            return cat
    return "主题"


def _name_diverges(old: str, new: str) -> bool:
    """两名字是否实质背离（非风格差异）：子串关系或字符重合度≥0.35视为同款。"""
    a, b = normalize_index_name(old), normalize_index_name(new)
    if not a or not b:
        return True
    if a in b or b in a:
        return False
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb) < 0.35


# ══════════════════════════ ① 全市场实时快照 ══════════════════════════

def live_etf_snapshot() -> dict:
    """全市场场内 ETF 快照 → {code: {name, exchange, scale_yi, amount_wan, premium_pct, price}}。"""
    import akshare as ak
    df = ak.fund_etf_spot_em()
    out = {}
    for rec in df.to_dict("records"):
        code = str(rec.get("代码") or "").strip()
        if not code.isdigit():
            continue
        price, shares, cap = _num(rec.get("最新价")), _num(rec.get("最新份额")), _num(rec.get("总市值"))
        scale_yi = round(cap / 1e8, 2) if cap else (
            round(shares * price / 1e8, 2) if shares and price else None)
        out[code] = {"name": str(rec.get("名称") or "").strip(),
                     "exchange": "SH" if code[:1] in ("5", "6") else "SZ",
                     "scale_yi": scale_yi,
                     "amount_wan": round(_num(rec.get("成交额")) or 0, -4) / 1e4,
                     "premium_pct": _num(rec.get("基金折价率")),
                     "price": price}
    return out


# ══════════════════════ ② ETF 官方跟踪指数回解 ══════════════════════

def fund_basics(code: str, retries: int = 3) -> dict:
    """单只 ETF 概况：官方跟踪指数代码/名称、交易所、公司、成立日。失败返回 {}，结果进磁盘缓存。"""
    key = utils_cache.cache_key("etf_basics", code=code)
    hit = utils_cache.cache_get(key, utils_cache.ttl_minutes("etf_basics"))
    if hit is not None:
        return hit
    import requests
    params = {"FCODE": code, "deviceid": "1", "plat": "Iphone",
              "product": "EFund", "version": "6.2.8"}
    for attempt in range(retries):
        try:
            d = (requests.get(_BASIC_URL, params=params, headers=_UA,
                              timeout=15).json() or {}).get("Datas")
            if d:
                row = {"index_code": str(d.get("INDEXCODE") or "").strip(),
                       "index_name": str(d.get("INDEXNAME") or "").strip(),
                       "index_market": str(d.get("INDEXTEXCH") or "").strip(),
                       "company": str(d.get("JJGS") or "").strip(),
                       "inception": str(d.get("ESTABDATE") or "").strip(),
                       "fund_type": str(d.get("FTYPE") or "").strip()}
                utils_cache.cache_set(key, row)
                return row
        except Exception:
            time.sleep(0.3 * (attempt + 1))
    return {}


def batch_basics(codes, workers: int = 8) -> dict:
    if not codes:
        return {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        return {c: b for c, b in zip(codes, ex.map(fund_basics, codes))}


# ══════════════════════ ③ secid 前缀探测 ══════════════════════

def _kline_count(secid: str) -> int:
    import requests
    try:
        resp = requests.get(_KLINE_URL, params={
            "fields1": "f1", "fields2": "f51,f52,f53", "ut": _UT, "klt": 101, "fqt": 1,
            "secid": secid, "beg": "20250101", "end": _today().replace("-", "")},
            headers=_QUOTE_REFERER, timeout=15)
        return len(((resp.json() or {}).get("data") or {}).get("klines") or [])
    except Exception:
        return 0


def _prefix_order(code: str):
    c = str(code)
    if c.startswith("39"):
        return ("0.", "2.", "1.")
    if c.startswith("000"):
        return ("1.", "2.", "0.")
    return ("2.", "1.", "0.")


def probe_secid(code: str) -> tuple:
    """逐个市场前缀试取 K 线，返回 (secid, bar数)；取不到返回 (None, 0)。带磁盘缓存。"""
    key = utils_cache.cache_key("secid_probe", code=code)
    hit = utils_cache.cache_get(key, utils_cache.ttl_minutes("secid_probe"))
    if isinstance(hit, dict) and "secid" in hit:
        return hit.get("secid"), int(hit.get("bars") or 0)
    secid, bars = None, 0
    for pfx in _prefix_order(code):
        n = _kline_count(pfx + str(code))
        if n > 0:
            secid, bars = pfx + str(code), n
            break
    utils_cache.cache_set(key, {"secid": secid, "bars": bars})
    return secid, bars


def batch_probe(codes, workers: int = 8) -> dict:
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        return {c: r for c, r in zip(codes, ex.map(probe_secid, codes))}


def _add_alias(row: dict, old_code: str) -> None:
    """幸存行记录旧伪代码，保证 name-as-code 的旧调用不失联。"""
    if not old_code or old_code in (row["code"], row.get("name")):
        return
    alias = row.setdefault("alias", [])
    if old_code not in alias:
        alias.append(old_code)


# ══════════════════════ 计划构建 ══════════════════════

def _fetch_fee(code: str):
    fees = data_fetcher._em_fund_fees(code) or {}
    return fees.get("mgmt"), fees.get("custody")


def _quote_alive(code: str) -> bool:
    """东财单只行情是否仍有报价（SH/SZ 两段都试）。"""
    import requests
    for secid in ("1." + code, "0." + code):
        try:
            d = (requests.get("https://push2.eastmoney.com/api/qt/stock/get",
                              params={"secid": secid, "fields": "f57,f58,f43,f84"},
                              headers=_QUOTE_REFERER, timeout=15).json() or {}).get("data")
            if d and d.get("f57") == code and d.get("f43") not in (None, "-"):
                return True
        except Exception:
            pass
    return False


def build_plan(limit: int = None, with_fees: bool = False, workers: int = 8,
               snapshot: dict = None, basics: dict = None, verify_delisted: bool = True) -> dict:
    """比对现目录与实时快照，产出可审查的 diff 计划（不写盘）。

    snapshot/basics 可注入（测试与离线复用），默认走实时接口。
    verify_delisted：快照常漏掉债券/商品 ETF，缺行的候选先验报价再判下架。
    """
    live = snapshot if snapshot is not None else live_etf_snapshot()
    old_etfs = data_etf_catalog.all_etfs()
    old_idx = data_catalog.all_indices()
    old_by_code = {e["code"]: e for e in old_etfs}

    todo = [c for c in live if c not in old_by_code or
            CJK.search(old_by_code[c].get("index_code") or "")]
    todo = sorted(todo)[:limit] if limit else sorted(todo)
    basics = basics if basics is not None else batch_basics(todo, workers=workers)
    resolved = {c: b for c, b in basics.items() if b.get("index_code")}
    unresolved = sorted(c for c in todo if not resolved.get(c))

    # 伪代码（中文名）→ 真实指数代码：从已回解的概况反查同名指数
    name_to_code = {}
    names_by_code = {}
    for b in resolved.values():
        n = normalize_index_name(b["index_name"])
        if n and b["index_code"]:
            name_to_code.setdefault(n, b["index_code"])
            names_by_code.setdefault(b["index_code"], []).append(b["index_name"])

    fee_map = {}
    if with_fees:
        targets = [c for c in live if c not in old_by_code]
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            fee_map = {c: f for c, f in zip(targets, ex.map(_fetch_fee, targets))}

    etf_rows, adds, updates, delisted, kept_offlist = [], 0, 0, [], []
    for code in sorted(set(old_by_code) | set(live)):
        l = live.get(code)
        if l is None:
            if verify_delisted and _quote_alive(code):
                kept_offlist.append(code)   # 快照漏行，仍按旧数据保留
                etf_rows.append({k: old_by_code[code].get(k) for k in ETF_FIELDS})
                continue
            delisted.append(code)
            continue
        base = dict(old_by_code.get(code) or {})
        b = resolved.get(code)
        if b:
            base["index_code"] = b["index_code"]
            if b["index_name"]:
                base["index_name"] = b["index_name"]
            if b.get("company"):
                base["company"] = data_etf_catalog._norm_company(b["company"])
            if b.get("inception"):
                base["inception"] = b["inception"]
            if b.get("fund_type"):
                base["fund_type"] = b["fund_type"]
        if code not in old_by_code:
            adds += 1
            base.setdefault("mgmt_fee", None)
            base.setdefault("custody_fee", None)
            base.setdefault("fund_type", "")
        m, u = fee_map.get(code, (None, None))
        if m is not None:
            base["mgmt_fee"] = m
        if u is not None:
            base["custody_fee"] = u
        base.update({"code": code, "name": l["name"] or base.get("name", ""),
                     "exchange": l["exchange"], "scale_yi": l.get("scale_yi")})
        row = {k: base.get(k) for k in ETF_FIELDS}
        if code in old_by_code and {k: old_by_code[code].get(k) for k in ETF_FIELDS} != row:
            updates += 1
        etf_rows.append(row)

    # 指数目录：伪代码行并入真实代码行；回解不到的原样保留（诚实降级，不硬造代码）
    index_rows = {r["code"]: dict(r) for r in old_idx if not CJK.search(r["code"])}
    merged, kept_pseudo = {}, []
    for r in old_idx:
        if not CJK.search(r["code"]):
            continue
        real = name_to_code.get(normalize_index_name(r["code"])) or \
            name_to_code.get(normalize_index_name(r["name"]))
        if real and real in index_rows:
            merged[r["code"]] = real
            _add_alias(index_rows[real], r["code"])
        elif real:
            index_rows[real] = {"code": real, "name": r["name"], "exchange": r.get("exchange", ""),
                                "category": r.get("category", "主题"), "secid": "", "tencent": ""}
            _add_alias(index_rows[real], r["code"])
            merged[r["code"]] = real
        else:
            kept_pseudo.append(r["code"])

    # 名称纠正：幸存行收到过伪代码并入，而官方概况给了不同名 → 以官方名为准（多数投票）
    renamed = {}
    merged_targets = {r for r in merged.values() if r}
    for real, names in names_by_code.items():
        row = index_rows.get(real)
        if not row or real not in merged_targets or not names:
            continue
        best = max(set(names), key=names.count)
        if normalize_index_name(row["name"]) != normalize_index_name(best):
            renamed[row["name"]] = best
            row["name"] = best

    # ETF 跟踪但目录里没有的指数
    added_indices = {}
    for row in etf_rows:
        ic = row.get("index_code") or ""
        if not ic or ic in index_rows or ic in added_indices or CJK.search(ic):
            continue
        iname = next((b["index_name"] for b in resolved.values()
                      if b["index_code"] == ic), ic)
        market = next((b.get("index_market") for b in resolved.values()
                       if b["index_code"] == ic), "")
        added_indices[ic] = {
            "code": ic, "name": iname or ic,
            "exchange": {"1": "SH", "2": "SZ"}.get(str(market), ""),
            "category": category_of_name(iname or ic), "secid": "", "tencent": ""}
    index_rows.update(added_indices)

    # secid 校验/补齐：只对字母数字代码探测；探到才覆盖，探不到标 unverified
    probe_targets = [r["code"] for r in index_rows.values()
                     if re.fullmatch(r"[0-9A-Za-z]{6}", r["code"]) and not CJK.search(r["code"])]
    probes = batch_probe(probe_targets, workers=workers) if probe_targets else {}
    secid_unverified = []
    for r in index_rows.values():
        secid, bars = probes.get(r["code"], (None, 0))
        if secid:
            r["secid"] = secid
            r["exchange"] = r.get("exchange") or ("SH" if secid.startswith("1.") else
                                                  "SZ" if secid.startswith("0.") else "")
            r["tencent"] = ("sh" if secid.startswith("1.") else "sz") + r["code"]
        elif not r.get("secid") or CJK.search(r.get("secid", "")):
            r["secid"] = ""
            secid_unverified.append(r["code"])

    return {"asof": _today(), "etf_rows": etf_rows, "index_rows": list(index_rows.values()),
            "diff": {"etf_old": len(old_by_code), "etf_new": len(etf_rows),
                     "etf_added": adds, "etf_updated": updates, "etf_delisted": delisted,
                     "index_old": len(old_idx), "index_new": len(index_rows),
                     "index_added": len(added_indices), "pseudo_merged": merged,
                     "pseudo_kept": kept_pseudo, "basics_resolved": len(resolved),
                     "basics_unresolved": unresolved, "secid_unverified": secid_unverified,
                     "kept_offlist": kept_offlist, "index_renamed": renamed}}


# ══════════════════════ 落盘 ══════════════════════

def _compact(row: dict) -> dict:
    return {"c": row["code"], "n": row["name"], "ex": row["exchange"], "i": row["index_code"],
            "in": row["index_name"], "co": row["company"], "m": row["mgmt_fee"],
            "u": row["custody_fee"], "s": row["scale_yi"], "d": row["inception"],
            "t": row["fund_type"]}


def _render_index_row(r: dict) -> dict:
    row = {k: r.get(k, "") for k in ("code", "name", "exchange", "category", "secid", "tencent")}
    if r.get("alias"):
        row["alias"] = list(r["alias"])
    return row


def render_catalogs(plan: dict) -> dict:
    return {"etf_catalog.json": {
        "version": plan["asof"],
        "source": "akshare fund_etf_spot_em + 东财基金概况回解跟踪指数",
        "etfs": [_compact(r) for r in plan["etf_rows"]]},
        "index_catalog.json": {
            "version": plan["asof"],
            "source": "东财基金概况回解 + 东财K线前缀探测 secid",
            "indices": [_render_index_row(r) for r in plan["index_rows"]]}}


def write_catalogs(plan: dict, target_dir: Path = None) -> dict:
    target = Path(target_dir) if target_dir else Path(data_dir())
    target.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, doc in render_catalogs(plan).items():
        p = target / name
        if p.exists():
            (target / (name + ".bak")).write_bytes(p.read_bytes())
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
                       encoding="utf-8")
        p.write_bytes(tmp.read_bytes())
        tmp.unlink(missing_ok=True)
        paths[name] = str(p)
    return paths


def write_report(plan: dict, filename: str = None) -> str:
    out = Path(outputs_dir())
    out.mkdir(parents=True, exist_ok=True)
    p = out / (filename or f"catalog_refresh_{plan['asof']}.json")
    p.write_text(json.dumps({"asof": plan["asof"], "counts": {
        "etf": len(plan["etf_rows"]), "index": len(plan["index_rows"])},
        "diff": plan["diff"]}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return str(p)


def audit_names(workers: int = 10) -> dict:
    """全量核对：目录行名字 vs 跟踪它的ETF官方概况INDEXNAME（多数投票）。

    口径纪律：只统计官方 index_code 与目录行一致的ETF的票——
    串档ETF（如挂在000922下的港股红利ETF）不算票，另报 mapping_anomalies。"""
    import collections
    by_idx = collections.defaultdict(list)
    for e in data_etf_catalog.all_etfs():
        if e.get("index_code") and not CJK.search(e["index_code"]):
            by_idx[e["index_code"]].append(e["code"])
    conflicts, anomalies, ok = [], [], 0
    for ic, codes in sorted(by_idx.items()):
        names, stray = [], []
        for c in codes[:6]:
            b = fund_basics(c)
            if not b.get("index_name"):
                continue
            if (data_catalog.normalize_code(b.get("index_code") or "").upper()
                    == ic.upper()):
                names.append(b["index_name"])
            else:
                stray.append({"etf": c, "official_index_code": b.get("index_code"),
                              "official_index_name": b.get("index_name")})
        if stray:
            anomalies.append({"index_code": ic, "stray_etfs": stray})
        if not names:
            continue
        best = max(set(names), key=names.count)
        row = data_catalog.get_index(ic)
        if row and normalize_index_name(row["name"]) != normalize_index_name(best):
            conflicts.append({"code": ic, "catalog_name": row["name"],
                              "official_name": best, "etfs": codes[:6],
                              "votes": len(names)})
        else:
            ok += 1
    return {"checked": len(by_idx), "ok": ok, "conflicts": conflicts,
            "mapping_anomalies": anomalies}


def fix_names(workers: int = 10, write: bool = True) -> dict:
    """按 audit_names 结果纠正目录行名（旧名进 alias，保证旧调用不失联）。

    保守原则：仅当旧名被「另一个指数」占用（错名归属），或与官方名实质背离
    （字符重合度低，如 H30199 挂着'中证基建'实为'中证全指电力公用事业'）
    才改名；纯风格差异（'日经225' vs '东京日经225指数'，互为子串/高重合）
    不动，避免把用户熟知的常用名换成生僻官方全称。"""
    rep = audit_names(workers=workers)
    # 名归一 → 归属代码集合：目录现有名 + 本次审计的官方名
    import collections
    owners = collections.defaultdict(set)
    for r in data_catalog.all_indices():
        owners[normalize_index_name(r["name"])].add(r["code"])
    for c in rep["conflicts"]:
        owners[normalize_index_name(c["official_name"])].add(c["code"])
    actionable, skipped = [], []
    for c in rep["conflicts"]:
        old_norm = normalize_index_name(c["catalog_name"])
        rivals = owners.get(old_norm, set()) - {c["code"]}
        if rivals or _name_diverges(c["catalog_name"], c["official_name"]):
            actionable.append(c)
        else:
            skipped.append(c)
    if not actionable:
        return {"fixed": 0, "changes": [], "skipped_cosmetic": len(skipped)}
    fixed = []
    idx_path = Path(data_dir()) / "index_catalog.json"
    doc = json.loads(idx_path.read_text(encoding="utf-8"))
    by_code = {c["code"]: c for c in actionable}
    for row in doc["indices"]:
        c = by_code.get(row["code"])
        if not c:
            continue
        old = row["name"]
        alias = row.setdefault("alias", [])
        for key in (old, c["catalog_name"]):
            if key and key != c["official_name"] and key not in alias:
                alias.append(key)
        row["name"] = c["official_name"]
        fixed.append({"code": row["code"], "old": old, "new": c["official_name"]})
    if write:
        idx_path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
                            encoding="utf-8")
    return {"fixed": len(fixed), "changes": fixed,
            "skipped_cosmetic": len(skipped),
            "mapping_anomalies": rep.get("mapping_anomalies", [])}


# ══════════════════════ 时效状态 ══════════════════════




def _age_days(version: str):
    try:
        return (dt.date.today() - dt.date.fromisoformat(str(version))).days
    except (TypeError, ValueError):
        return None


def status() -> dict:
    iv, ev = data_catalog.catalog_version(), data_etf_catalog.catalog_version()
    rows = data_etf_catalog.all_etfs()
    idx = data_catalog.all_indices()
    pseudo_idx = sum(1 for r in idx if CJK.search(r["code"]))
    return {
        "as_of": _today(),
        "index_catalog": {"version": iv, "age_days": _age_days(iv), "count": len(idx),
                          "pseudo_code_rows": pseudo_idx,
                          "no_secid_rows": sum(1 for r in idx if not r.get("secid"))},
        "etf_catalog": {"version": ev, "age_days": _age_days(ev), "count": len(rows),
                        "pseudo_index_code_rows": sum(1 for r in rows
                                                      if CJK.search(r.get("index_code") or "")),
                        "missing_fee_rows": sum(1 for r in rows if r.get("mgmt_fee") is None)},
        "stale": bool((_age_days(ev) or 0) > 30 or (_age_days(iv) or 0) > 30),
        "recommend": "python data_catalog_refresh.py plan"}


def summary_for_human(plan: dict) -> str:
    d = plan["diff"]
    return (f"ETF {d['etf_old']}→{d['etf_new']}（新增{d['etf_added']}/变更{d['etf_updated']}"
            f"/下架{len(d['etf_delisted'])}）；指数 {d['index_old']}→{d['index_new']}"
            f"（新增{d['index_added']}/伪代码并入{len(d['pseudo_merged'])}"
            f"/保留{len(d['pseudo_kept'])}）；回解成功{d['basics_resolved']}只，"
            f"secid待补{len(d['secid_unverified'])}个")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="index-advisor 目录时效引擎")
    ap.add_argument("cmd", nargs="?", default="status",
                    choices=["status", "plan", "apply", "audit-names", "fix-names"])
    ap.add_argument("--limit", type=int, default=None, help="只回解前N只待补ETF（调试）")
    ap.add_argument("--fees", action="store_true", help="为新ETF逐只抓管理/托管费率（慢）")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--yes", action="store_true", help="确认写回 data/*.json")
    ap.add_argument("--data-dir", default=None, help="覆盖写盘目录（测试用）")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "audit-names":
        print(json.dumps(audit_names(workers=args.workers), ensure_ascii=False,
                         indent=2, default=str))
        return 0
    if args.cmd == "fix-names":
        if not args.yes:
            print("未加 --yes，只审计不写盘。")
            audit = audit_names(workers=args.workers)
            print(json.dumps(audit, ensure_ascii=False, indent=2, default=str))
            return 2
        print(json.dumps(fix_names(workers=args.workers), ensure_ascii=False,
                         indent=2, default=str))
        return 0
    t0 = time.time()
    plan = build_plan(limit=args.limit, with_fees=args.fees, workers=args.workers)
    print(json.dumps({"asof": plan["asof"], "elapsed_sec": round(time.time() - t0, 1),
                      "summary": summary_for_human(plan),
                      "delisted": plan["diff"]["etf_delisted"][:30],
                      "unresolved_sample": plan["diff"]["basics_unresolved"][:30],
                      "secid_unverified": plan["diff"]["secid_unverified"][:30],
                      "index_renamed": plan["diff"]["index_renamed"]},
                     ensure_ascii=False, indent=2))
    print("报告:", write_report(plan))
    if args.cmd == "apply":
        if not args.yes:
            print("未加 --yes，只出计划不写盘。")
            return 2
        print("已写回:", json.dumps(write_catalogs(
            plan, Path(args.data_dir) if args.data_dir else None), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

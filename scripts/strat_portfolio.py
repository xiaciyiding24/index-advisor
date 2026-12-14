# -*- coding: utf-8 -*-
"""投资方案生成：风险预算 → 资产配置 → 具体ETF选定 → 定投/再平衡/止盈纪律。

指数基金经理视角的方案三要素：
  1. 资产配置（股/债/金比例由风险档决定，权益内部按核心卫星再分）
  2. 标的落地（每个指数用选基引擎选具体ETF：费率/跟踪/规模/流动性）
  3. 纪律规则（估值分位驱动的定投倍数、偏离带再平衡、分位分批止盈）
"""
import hashlib
from datetime import date

import data_catalog
import data_etf_catalog
import data_fetcher
import etf_feeder
import etf_selector
import strat_signal
from utils_config import get

RISK_PROFILES = {
    "conservative": {"label": "保守型", "equity": 0.40, "bond": 0.50, "gold": 0.10},
    "balanced": {"label": "稳健型", "equity": 0.65, "bond": 0.25, "gold": 0.10},
    "aggressive": {"label": "进取型", "equity": 0.85, "bond": 0.05, "gold": 0.10},
}
# 权益内部 宽基核心 : 行业卫星
EQUITY_SPLIT = {"conservative": (0.80, 0.20), "balanced": (0.70, 0.30),
                "aggressive": (0.60, 0.40)}

ACCOUNT_TYPES = {
    "stock": "场内ETF组合（需股票账户，盘中实时成交）",
    "fund": "场外联接基金组合（无需股票账户，基金公司/银行/三方平台申购）",
}
ACCOUNT_ALIASES = {"场内": "stock", "etf": "stock", "stock": "stock",
                   "场外": "fund", "联接": "fund", "fund": "fund", "otc": "fund"}

DEFAULT_SATELLITE_POOL = ["证券公司", "中证医疗", "中证军工", "中证白酒",
                          "中证银行", "中证酒", "科创50", "中证1000", "创业板指"]


def _share_class(fund_name: str) -> str:
    """从基金名识别份额类别：末尾A/C/E等；无后缀归'A'类主份额。"""
    n = (fund_name or "").rstrip()
    if n and n[-1] in "ABCEI":
        return n[-1]
    return "A"


def _feeder_families(feeders: list) -> dict:
    """同系A/C份额归族：{名称stem: {份额: 行}}，如 XX沪深300ETF联接 → {A:.., C:..}。"""
    fams = {}
    for f in feeders:
        name = (f.get("name") or "").strip()
        cls = _share_class(name)
        stem = name[:-1].rstrip() if len(name) > 1 and name[-1] in "ABCEI" else name
        fams.setdefault(stem, {})[cls] = f
    return fams


def _fees_safe(code: str) -> dict:
    try:
        return data_fetcher.fetch_fund_fees(code) or {}
    except Exception:
        return {}


def _choose_share(family: dict, horizon_years: float) -> tuple:
    """族内选份额：A/C齐备时按盈亏平衡点 vs 持有期；否则取现成份额。

    返回 (份额行, share_class, ac_verdict, fee_total_pct)。
    """
    a, c = family.get("A"), family.get("C")
    _cache = {}

    def fee_of(row):
        if not row:
            return None
        if row["code"] not in _cache:
            _cache[row["code"]] = _fees_safe(row["code"])
        f = _cache[row["code"]]
        if not f:
            return None
        return round((f.get("mgmt") or 0) + (f.get("custody") or 0)
                     + (f.get("sales_service") or 0), 3)
    if a and c:
        ac = etf_feeder.ac_balance(_fees_safe(a["code"]), _fees_safe(c["code"]))
        if ac.get("ok"):
            horizon_days = (horizon_years or 3.0) * 365
            pick, cls = (a, "A") if ac["balance_days"] <= horizon_days else (c, "C")
            verdict = (f"计划持有≈{horizon_years}年 vs A/C平衡点{ac['balance_days']}天 → "
                       f"选{cls}类（{ac['verdict']}）")
            return pick, cls, verdict, fee_of(pick)
        # 费率缺失：定投长持默认A类
        return a, "A", "A/C费率数据不可用，长期定投场景默认A类（申购费1折后通常更省）", fee_of(a)
    for cls in ("A", "C", "B", "E", "I"):
        if family.get(cls):
            row = family[cls]
            return row, cls, f"该指数场外仅有{cls}类份额", fee_of(row)
    row = next(iter(family.values()))
    return row, _share_class(row.get("name")), "单份额", fee_of(row)


def _pick_feeder(index_code: str, prefer_company: str = None,
                 horizon_years: float = 3.0, keyword: str = None) -> dict:
    """无股票账户时的标的落地：指数→联接基金族→按持有期选定A/C份额。

    优先与场内选基同公司的联接（共用同一目标ETF，跟踪链最短）。
    """
    if index_code:
        feeders = etf_feeder.find_feeders(index_code)
    elif keyword:
        feeders = [f for f in data_fetcher.fetch_fund_list()
                   if keyword in (f.get("name") or "") and "联接" in (f.get("name") or "")]
    else:
        feeders = []
    if not feeders:
        return {"instrument_type": "none", "fund_code": None, "fund_name": None,
                "share_class": None, "ac_verdict": None, "fee_total_pct": None,
                "note": "未匹配到场外联接基金：可通过基金公司官网查询该指数场外产品，"
                        "或开立证券账户改投ETF"}
    fams = _feeder_families(feeders)
    stem = None
    if prefer_company:
        for s, fam in fams.items():
            if any(prefer_company in (row.get("company") or "") or
                   prefer_company in (row.get("name") or "") for row in fam.values()):
                stem = s
                break
    if stem is None:
        stem = sorted(fams)[0]
    row, cls, verdict, fee = _choose_share(fams[stem], horizon_years)
    return {"instrument_type": "feeder", "fund_code": row["code"],
            "fund_name": row.get("name", ""), "share_class": cls,
            "ac_verdict": verdict, "fee_total_pct": fee,
            "note": None}


def _etf_by_category_or_name(category: str = None, keyword: str = None):
    """找债券/黄金等配置型标的：类别优先，名称兜底；返回目录里最大ETF。"""
    if category:
        for idx in data_catalog.all_indices(category):
            ets = data_etf_catalog.etfs_by_index(idx["code"])
            if ets:
                return idx, ets[0]
    if keyword:
        for idx in data_catalog.search(keyword, limit=10):
            ets = data_etf_catalog.etfs_by_index(idx["code"])
            if ets:
                return idx, ets[0]
    return None, None


def auto_satellites(pool_names: list = None, n: int = 4) -> list:
    """卫星候选：估值档位优先（低估倍数高者先）。"""
    pool_names = pool_names or DEFAULT_SATELLITE_POOL
    codes = []
    for name in pool_names:
        hits = data_catalog.search(name, limit=1)
        if hits:
            codes.append(hits[0]["code"])
    signals = strat_signal.signal_batch(codes)
    return [s["code"] for s in signals[:n]]


def _pick_etf(index_code: str) -> dict:
    try:
        sel = etf_selector.select_etf(index_code, top=1)
        if sel.get("ok") and sel.get("recommendation"):
            row = sel["rows"][0]
            return {"etf_code": row["code"], "etf_name": row["name"],
                    "company": row["company"], "fee_total_pct": row["fee_total_pct"],
                    "score": row["composite"]}
    except Exception:
        pass
    ets = data_etf_catalog.etfs_by_index(index_code)
    if ets:
        e = ets[0]
        return {"etf_code": e["code"], "etf_name": e["name"],
                "company": e["company"], "fee_total_pct": data_etf_catalog.fee_total(e),
                "score": None}
    return {"etf_code": None, "etf_name": None, "company": None,
            "fee_total_pct": None, "score": None}


def build_plan(risk_level: str = "balanced", capital: float = None,
               monthly: float = None, core: str = "000300",
               satellites: list = None, save: bool = True,
               account_type: str = "stock", horizon_years: float = 3.0) -> dict:
    """生成完整投资方案。

    account_type: stock（有股票账户→场内ETF组合）/ fund（无股票账户→场外联接
    基金组合，A/C份额按 horizon_years 持有期与盈亏平衡点自动优选）。
    """
    risk_level = risk_level if risk_level in RISK_PROFILES else "balanced"
    profile = RISK_PROFILES[risk_level]
    core = data_catalog.normalize_code(core)
    satellites = satellites or auto_satellites()
    account_type = ACCOUNT_ALIASES.get(str(account_type or "stock").lower(),
                                       ACCOUNT_ALIASES.get(str(account_type), "stock"))
    fund_mode = account_type == "fund"

    core_w, sat_w_total = EQUITY_SPLIT[risk_level]
    max_single = float(get("portfolio.single_satellite_max", 0.2))
    core_max = float(get("portfolio.core_max_weight", 0.7))

    # 卫星等权；触上限时超出部分回流核心（核心也封顶），仍剩余则归债券
    raw_sat = profile["equity"] * sat_w_total / max(1, len(satellites)) if satellites else 0.0
    sat_ws = [min(raw_sat, max_single) for _ in satellites] if satellites else []
    excess = profile["equity"] * sat_w_total - sum(sat_ws)
    core_w_final = min(profile["equity"] * core_w + excess, core_max)
    leftover = profile["equity"] * core_w + excess - core_w_final  # >0仅当核心也封顶
    bond_w = profile["bond"] + leftover

    positions = []

    def _add(role, index_code, weight):
        if weight <= 0:
            return
        pick = _pick_etf(index_code)  # 场内标的（fund模式下作为联接的目标ETF参考）
        pos = {"role": role, "index_code": index_code,
               "index_name": data_catalog.index_name(index_code),
               "weight": round(weight, 4), **pick}
        if fund_mode:
            fd = _pick_feeder(index_code, prefer_company=pick.get("company"),
                              horizon_years=horizon_years)
            pos.update(fd)
            if fd.get("fee_total_pct") is not None:
                pos["fee_total_pct"] = fd["fee_total_pct"]
        else:
            pos.update({"instrument_type": "etf", "fund_code": None,
                        "fund_name": None, "share_class": None,
                        "ac_verdict": None, "note": None})
        positions.append(pos)

    # 核心（宽基）
    _add("core", core, core_w_final)
    # 卫星（行业/主题）
    for s, w in zip(satellites, sat_ws):
        _add("satellite", data_catalog.normalize_code(s), w)
    # 债券
    bidx, betf = _etf_by_category_or_name(category="债券")
    if betf:
        pos = {"role": "bond", "index_code": bidx["code"],
               "index_name": bidx["name"], "weight": bond_w,
               "etf_code": betf["code"], "etf_name": betf["name"],
               "company": betf["company"],
               "fee_total_pct": data_etf_catalog.fee_total(betf),
               "score": None}
        if fund_mode:
            fd = _pick_feeder(bidx["code"], prefer_company=betf["company"],
                              horizon_years=horizon_years)
            pos.update(fd)
            if fd.get("fee_total_pct") is not None:
                pos["fee_total_pct"] = fd["fee_total_pct"]
        else:
            pos.update({"instrument_type": "etf", "fund_code": None, "fund_name": None,
                        "share_class": None, "ac_verdict": None, "note": None})
        positions.append(pos)
    # 黄金（商品配置）：按ETF名称直选，排除黄金股ETF（股票型，非商品敞口）
    gold_cands = [e for e in data_etf_catalog.all_etfs()
                  if "黄金" in e["name"] and "股" not in e["name"]]
    if gold_cands:
        getf = max(gold_cands, key=lambda e: e["scale_yi"] or 0)
        pos = {"role": "gold", "index_code": None,
               "index_name": "黄金（商品配置）", "weight": profile["gold"],
               "etf_code": getf["code"], "etf_name": getf["name"],
               "company": getf["company"],
               "fee_total_pct": data_etf_catalog.fee_total(getf),
               "score": None}
        if fund_mode:
            fd = _pick_feeder(None, prefer_company=getf["company"],
                              horizon_years=horizon_years, keyword="黄金")
            pos.update(fd)
            if fd.get("fee_total_pct") is not None:
                pos["fee_total_pct"] = fd["fee_total_pct"]
        else:
            pos.update({"instrument_type": "etf", "fund_code": None, "fund_name": None,
                        "share_class": None, "ac_verdict": None, "note": None})
        positions.append(pos)

    total_w = sum(p["weight"] for p in positions)
    if capital:
        for p in positions:
            p["amount"] = round(p["weight"] / total_w * capital, 0)
    if monthly:
        for p in positions:
            p["dca_monthly"] = round(p["weight"] / total_w * monthly, 0)

    # 定投信号（权益仓位逐个给出档位）
    signals = {}
    for p in positions:
        if p["role"] in ("core", "satellite"):
            s = strat_signal.dca_signal(p["index_code"])
            signals[p["index_code"]] = ({"tier": s["tier"], "multiple": s["dca"]["multiple"],
                                         "action": s["dca"]["action"]} if s.get("ok")
                                        else {"tier": None, "multiple": None,
                                              "action": "估值数据不可用，按正常定投"})
    for p in positions:
        if p["role"] in ("core", "satellite"):
            p["dca_signal"] = signals.get(p["index_code"])

    raw = f"{risk_level}|{core}|{','.join(satellites)}|{capital}|{monthly}|{account_type}"
    plan_id = f"P{date.today():%Y%m%d}" + hashlib.md5(raw.encode()).hexdigest()[:4].upper()

    rules = {
        "rebalance": (f"每季度检查；单一仓位偏离目标±"
                      f"{float(get('backtest.rebalance_band', 0.05)) * 100:.0f}个百分点触发再平衡"),
        "dca": "按估值分位档位调整月投金额（见各仓位dca_signal）",
        "take_profit": (f"任一权益仓位估值分位≥{get('take_profit.percentile_exit', 90)}"
                        f"触发分批止盈{get('take_profit.tranches', [0.3, 0.3, 0.4])}"),
        "review": "每月复核一次估值与跟踪质量；标的费率/规模恶化时替换",
    }
    if fund_mode:
        rules["account"] = ("场外组合：通过基金公司直销/银行/第三方平台（天天基金/支付宝等）申购，"
                            "无需股票账户；A/C份额已按计划持有期自动优选（见各仓位ac_verdict）；"
                            "申购费走平台1折渠道")
    else:
        rules["account"] = ("场内组合：需证券账户，盘中按市价成交；"
                            "大额买单关注IOPV折溢价，溢价>0.5%时改申购或等回落")

    plan = {"ok": True, "plan_id": plan_id,
            "created_date": date.today().isoformat(),
            "risk_level": risk_level, "risk_label": profile["label"],
            "account_type": account_type,
            "account_label": ACCOUNT_TYPES[account_type],
            "horizon_years": horizon_years,
            "capital": capital, "monthly_dca": monthly,
            "core": core,
            "satellites": satellites,
            "allocations": {"equity": profile["equity"], "bond": profile["bond"],
                            "gold": profile["gold"]},
            "positions": positions,
            "rules": rules,
            "name": f"{profile['label']}{'场外联接' if fund_mode else '场内ETF'}配置方案",
            "disclaimer": "本方案为量化研究框架输出，非投资建议；请结合自身现金流与风险承受能力调整。"}
    if save:
        try:
            import knowledge_base_store as store
            store.init_db()
            store.save_plan({"plan_id": plan["plan_id"], "name": plan["name"],
                             "created_date": plan["created_date"],
                             "risk_level": risk_level,
                             "config": {k: plan[k] for k in ("allocations", "rules")},
                             "holdings": positions})
            plan["saved"] = True
        except Exception:
            plan["saved"] = False
    return plan

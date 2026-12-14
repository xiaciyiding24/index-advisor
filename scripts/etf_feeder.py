# -*- coding: utf-8 -*-
"""ETF联接基金分析：场外指数基金的业绩、费率与A/C份额盈亏平衡。

A/C选择是场外指数投资最实际的费用决策：
  A类：申购费（平台常打1折）+ 管理托管费（与C同）
  C类：零申购费 + 销售服务费/年（持续计提）
  盈亏平衡持有期 t* = 折后申购费% / 销售服务费%年 → 持有超过t*选A，短于选C
"""
import data_catalog
import data_etf_catalog
import data_fetcher


def find_feeders(index_code: str) -> list:
    fund_list = data_fetcher.fetch_fund_list()
    return data_etf_catalog.find_feeders_for_index(index_code, fund_list)


def nav_returns(nav_rows: list) -> dict:
    """场外净值区间收益%（按自然日近似映射bar数）。"""
    if len(nav_rows) < 10:
        return {}
    out = {}
    periods = [("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252), ("all", None)]
    for key, k in periods:
        if key == "all" or len(nav_rows) > k:
            base = nav_rows[0] if k is None else nav_rows[-1 - k]
            if base["nav"]:
                out[key] = round((nav_rows[-1]["nav"] / base["nav"] - 1) * 100, 2)
    years = len(nav_rows) / 252
    if years >= 1:
        total = nav_rows[-1]["nav"] / nav_rows[0]["nav"]
        out["ann_all"] = round((total ** (1 / years) - 1) * 100, 2)
    return out


def _target_etf_for(feeder_name: str, index_code: str = None):
    """联接基金 → 目标ETF：指数目录匹配，取规模最大的场内ETF。"""
    if index_code:
        ets = data_etf_catalog.etfs_by_index(index_code)
        return ets[0] if ets else None
    for idx in data_catalog.all_indices():
        short = idx["name"].replace("中证", "").replace("国证", "").replace("上证", "")
        if idx["name"] in feeder_name or (len(short) >= 3 and short in feeder_name):
            ets = data_etf_catalog.etfs_by_index(idx["code"])
            return ets[0] if ets else None
    return None


def ac_balance(fees_a: dict, fees_c: dict = None, discount: float = 0.1) -> dict:
    """A/C盈亏平衡。fees字段：purchase_max/mgmt/custody/sales_service。

    A申购费按平台1折（discount=0.1）估算；A/C管理托管费相同时不影响平衡点。
    返回balance_years与结论。
    """
    purchase_list = fees_a.get("purchase_max")
    sales_c = (fees_c or {}).get("sales_service")
    if purchase_list is None or sales_c is None:
        return {"ok": False, "reason": "缺少申购费或销售服务费率，无法计算平衡点"}
    if sales_c <= 0:
        return {"ok": True, "balance_years": 0.0, "balance_days": 0,
                "verdict": "C类无销售服务费，任意持有期均选C类（无申购费场景另议）"}
    purchase_net = purchase_list * discount
    balance_years = purchase_net / sales_c
    balance_days = round(balance_years * 365)
    if purchase_net <= 0:
        verdict = "A类申购费折后为0，长期短期均可选A"
    else:
        verdict = (f"持有≤{balance_days}天选C类（免申购费），"
                   f">{balance_days}天选A类（销售服务费累计反超折后申购费{purchase_net:.3f}%）")
    return {"ok": True, "purchase_list_pct": purchase_list,
            "purchase_net_pct": round(purchase_net, 4), "discount": discount,
            "sales_service_pct": sales_c,
            "balance_years": round(balance_years, 2), "balance_days": balance_days,
            "verdict": verdict}


def feeder_report(feeder_code: str, index_code: str = None,
                  ac_fees_c: dict = None) -> dict:
    """单只联接/场外指数基金全景：业绩+费率+对目标ETF的额外损耗+A/C建议。"""
    feeder_code = str(feeder_code).zfill(6)
    nav_rows = data_fetcher.fetch_fund_nav(feeder_code)
    if not nav_rows:
        return {"ok": False, "reason": "无净值数据"}
    fees = data_fetcher.fetch_fund_fees(feeder_code)
    name = ""
    for f in data_fetcher.fetch_fund_list():
        if f["code"] == feeder_code:
            name = f["name"]
            break

    # 对目标ETF的年化额外损耗
    etf_target = _target_etf_for(name, index_code)
    drag = None
    if etf_target:
        try:
            etf_nav = data_fetcher.fetch_etf_nav(etf_target["code"])
            etf_map = {r["date"]: r["nav"] for r in etf_nav if r.get("nav")}
            pairs = [(r["date"], r["nav"]) for r in nav_rows
                     if r.get("nav") and r["date"] in etf_map]
            if len(pairs) >= 120:
                f0, f1 = pairs[0][1], pairs[-1][1]
                e0, e1 = etf_map[pairs[0][0]], etf_map[pairs[-1][0]]
                years = len(pairs) / 252
                fr = (f1 / f0) ** (1 / years) - 1
                er = (e1 / e0) ** (1 / years) - 1
                drag = round((fr - er) * 100, 2)
        except Exception:
            pass

    # A/C平衡（同名C类费率可显式传入）
    ac = None
    if fees.get("purchase_max") is not None:
        if ac_fees_c is None and name.endswith("A"):
            sibling = name[:-1] + "C"
            for f in data_fetcher.fetch_fund_list():
                if f["name"] == sibling:
                    ac = ac_balance(fees, data_fetcher.fetch_fund_fees(f["code"]))
                    break
        elif ac_fees_c is not None:
            ac = ac_balance(fees, ac_fees_c)

    return {"ok": True, "code": feeder_code, "name": name,
            "nav_latest": nav_rows[-1]["nav"],
            "nav_days": len(nav_rows),
            "returns": nav_returns(nav_rows),
            "fees": fees,
            "fee_note": (f"管理{fees.get('mgmt')}%+托管{fees.get('custody')}%"
                         + (f"+销售服务{fees.get('sales_service')}%" if fees.get("sales_service") else "")
                         + f"，申购费上限{fees.get('purchase_max')}%（平台通常1折）"),
            "target_etf": ({"code": etf_target["code"], "name": etf_target["name"]}
                           if etf_target else None),
            "annual_drag_vs_etf_pct": drag,
            "ac_balance": ac,
            "note": "联接基金净值已含持仓ETF费用，drag为联接层额外成本（一般≈联接管理费+现金拖累）"
            if drag is not None else None}


def compare_feeders(index_code: str) -> dict:
    """同指数场外联接基金横比：收益 + 费率。"""
    feeders = find_feeders(index_code)
    rows = []
    for f in feeders[:10]:
        try:
            rep = feeder_report(f["code"], index_code)
        except Exception:
            rep = {"ok": False, "code": f["code"]}
        rows.append({"code": f["code"], "name": f["name"],
                     "returns": rep.get("returns", {}) if rep.get("ok") else None,
                     "fee_total_pct": (round((rep["fees"].get("mgmt") or 0)
                                             + (rep["fees"].get("custody") or 0)
                                             + (rep["fees"].get("sales_service") or 0), 3)
                                       if rep.get("ok") else None),
                     "sales_service_pct": rep["fees"].get("sales_service") if rep.get("ok") else None})
    ok_rows = [r for r in rows if r["returns"]]
    best = max(ok_rows, key=lambda r: r["returns"].get("1y", -999)) if ok_rows else None
    cheapest = min((r for r in ok_rows if r["fee_total_pct"] is not None),
                   key=lambda r: r["fee_total_pct"], default=None)
    return {"ok": bool(rows), "index_code": data_catalog.normalize_code(index_code),
            "index_name": data_catalog.index_name(index_code),
            "count": len(rows), "rows": rows,
            "best_1y": best, "cheapest": cheapest,
            "note": "短持有选C类（销售服务费），长持有选A类；场内账户可直接买ETF省一层费用"}

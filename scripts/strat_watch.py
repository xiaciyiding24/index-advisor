# -*- coding: utf-8 -*-
"""方案跟踪闭环：收录方案 → 定期回看验证 → 通过率统计。

避免"只给建议不验证"：方案与信号落库后，任何时点可回看实际表现，
按收益阈值给结论（达标/失败/观察中）。
"""
from datetime import date

import knowledge_base_store as store


def create_watch(plan_id: str, items: list, note: str = "") -> list:
    """items: [{code, type(index/etf/fund), name, price, date?}] → item_ids。"""
    store.init_db()
    ids = []
    for it in items:
        item_id = store.add_watch(plan_id=plan_id, code=str(it["code"]),
                                  code_type=it.get("type", "etf"),
                                  name=it.get("name", ""),
                                  first_date=it.get("date") or date.today().isoformat(),
                                  first_price=float(it["price"]),
                                  note=note or it.get("note", ""))
        ids.append({"item_id": item_id, "code": it["code"]})
    return ids


def check_watch(price_map: dict, pass_threshold: float = 5.0,
                fail_threshold: float = -10.0, min_days: int = 5,
                check_date: str = None) -> dict:
    """price_map: {code: 现价}，对全部open项做一次回看。"""
    store.init_db()
    check_date = check_date or date.today().isoformat()
    results = []
    for item in store.get_watch_items(status="open"):
        px = price_map.get(item["code"])
        if px is None:
            results.append({"item_id": item["item_id"], "code": item["code"],
                            "verdict": "无价格数据"})
            continue
        r = store.record_watch_check(item["item_id"], check_date, float(px),
                                     pass_threshold=pass_threshold,
                                     fail_threshold=fail_threshold,
                                     min_days=min_days)
        r["name"] = item["name"]
        results.append(r)
    passed = sum(1 for r in results if r.get("verdict") == "达标")
    failed = sum(1 for r in results if r.get("verdict") == "失败")
    concluded = passed + failed
    return {"check_date": check_date, "checked": len(results), "results": results,
            "summary": {"passed": passed, "failed": failed,
                        "concluded": concluded,
                        "pass_rate_pct": round(passed / concluded * 100, 1) if concluded else None,
                        "watching": sum(1 for r in results
                                        if str(r.get("verdict", "")).startswith("观察中"))}}


def watch_summary(status: str = "open") -> dict:
    store.init_db()
    items = store.get_watch_items(status=status)
    out = {"status": status, "count": len(items), "items": items}
    if items:
        by_plan = {}
        for it in items:
            by_plan[it["plan_id"]] = by_plan.get(it["plan_id"], 0) + 1
        out["by_plan"] = by_plan
    return out

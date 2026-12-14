# -*- coding: utf-8 -*-
"""kb_cli.py — 知识库统一交互入口（离线markdown/json/csv/sqlite + 联网ima/dify等）。

用法：
  python kb_cli.py add-target 本地笔记 markdown D:/notes/index
  python kb_cli.py add-target ima个人 ima --option notebook_id=xxx
  python kb_cli.py list-targets
  python kb_cli.py sync-index 000300 [--target 名称]     # 单指数卡+信号 → 全部目标
  python kb_cli.py sync-digest 000300,000905,399006      # 晨报（批量信号）
  python kb_cli.py sync-compare 000300,399006            # 对比笔记
  python kb_cli.py sync-plan --risk balanced --capital 100000 --monthly 1000
  python kb_cli.py sync-policy "政策文本..."              # 政策笔记
  python kb_cli.py search 沪深300 [--target 本地笔记]
  python kb_cli.py read 本地笔记                          # 列出目标下笔记
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import knowledge_base_kb_reader as kb_reader
import knowledge_base_kb_sync as kb_sync


def _parse_options(pairs):
    opts = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        opts[k] = v
    return opts


def _index_card_input(code):
    import quant_valuation
    import strat_signal
    valuation = quant_valuation.valuation_report(code)
    signal = strat_signal.dca_signal(code) if valuation.get("tier") else None
    return {"code": valuation.get("code"), "name": valuation.get("name"),
            "valuation": valuation, "signal": signal}


def main(argv=None):
    ap = argparse.ArgumentParser(description="index-advisor 知识库CLI")
    ap.add_argument("action",
                    choices=["add-target", "remove-target", "list-targets",
                             "sync-index", "sync-digest", "sync-compare",
                             "sync-plan", "sync-policy", "search", "read"])
    ap.add_argument("arg", nargs="?", default="", help="代码/关键词/名称/文本")
    ap.add_argument("--target", default="", help="只同步指定目标")
    ap.add_argument("--type", dest="type_", default="markdown")
    ap.add_argument("--path", default="")
    ap.add_argument("--option", action="append", help="key=value，可多次")
    ap.add_argument("--risk", default="balanced")
    ap.add_argument("--capital", type=float, default=None)
    ap.add_argument("--monthly", type=float, default=None)
    args = ap.parse_args(argv)

    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    if args.action == "add-target":
        r = kb_sync.add_target(args.arg, args.type_, args.path,
                               _parse_options(args.option))
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("success") else 1

    if args.action == "remove-target":
        r = kb_sync.remove_target(args.arg)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("success") else 1

    if args.action == "list-targets":
        print(json.dumps(kb_sync.list_targets(), ensure_ascii=False, indent=2))
        return 0

    if args.action == "search":
        hits = kb_reader.search_markdown(args.arg, args.target or None)
        for h in hits:
            print(f"- {h['file']}: {h['snippet']}")
        print(f"共{len(hits)}条")
        return 0

    if args.action == "read":
        t = kb_reader.get_target(args.arg or None)
        if not t or t["type"] not in ("markdown", "obsidian"):
            print("未找到本地markdown目标")
            return 1
        for dirpath, _d, files in os.walk(t["path"]):
            for fn in files:
                print(os.path.relpath(os.path.join(dirpath, fn), t["path"]))
        return 0

    # ---- sync系列 ----
    if args.action == "sync-index":
        import quant_compare
        codes = [c.strip() for c in args.arg.split(",") if c.strip()]
        cards = []
        signals = []
        for c in codes:
            card = _index_card_input(c)
            cards.append(card)
            if card["signal"] and card["signal"].get("ok"):
                s = card["signal"]
                signals.append({"code": c, "name": s["name"], "tier": s["tier"],
                                "action": s["dca"]["action"], "multiple": s["dca"]["multiple"]})
        payload = {"valuation_cards": cards, "signals": signals,
                   "profile": quant_compare.vertical_profile(codes[0]) if codes else None}
        payload = {k: v for k, v in payload.items() if v}
        what = ["indices", "digest", "moc"]
    elif args.action == "sync-digest":
        import strat_signal
        codes = [c.strip() for c in args.arg.split(",") if c.strip()]
        payload = {"signals": strat_signal.signal_batch(codes)}
        what = ["digest", "moc"]
    elif args.action == "sync-compare":
        import quant_compare
        codes = [c.strip() for c in args.arg.split(",") if c.strip()]
        cmp_data = quant_compare.compare_indices(codes)
        payload = {"compare": cmp_data,
                   "compare_title": f"对比 {'_'.join(codes)}"}
        what = ["compare"]
    elif args.action == "sync-plan":
        import strat_portfolio
        plan = strat_portfolio.build_plan(risk_level=args.risk, capital=args.capital,
                                          monthly=args.monthly)
        payload = {"plan": plan}
        what = ["plan"]
    else:  # sync-policy
        import strat_policy
        payload = {"policy": strat_policy.analyze_policy(args.arg),
                   "policy_text": args.arg}
        what = ["policy"]

    r = kb_sync.sync(payload, target=args.target, what=what)
    print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    return 0 if r.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())

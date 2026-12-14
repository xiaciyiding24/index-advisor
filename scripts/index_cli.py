# -*- coding: utf-8 -*-
"""index_cli.py — index-advisor 统一命令行入口。

用法示例：
  python index_cli.py indices 行业               # 列目录
  python index_cli.py profile 000300             # 单指数纵向画像
  python index_cli.py valuation 000300           # 估值分位与档位
  python index_cli.py expected 000300            # 三因子预期收益
  python index_cli.py mc 000300                  # Monte Carlo
  python index_cli.py quality 000300             # 成份质量
  python index_cli.py compare 000300 000905 399006 [--md] [--quality]
  python index_cli.py gap 000300 399006          # 收益差距/滚动z-score
  python index_cli.py etf 000300                 # 同指数选基
  python index_cli.py tracking 510300            # 跟踪误差/偏离度
  python index_cli.py tracking-batch 000300      # 同指数ETF跟踪质量横比
  python index_cli.py catalog                    # 目录时效状态
  python index_cli.py premium 510300             # 折溢价/流动性
  python index_cli.py company 000300             # 公司竞争格局
  python index_cli.py company-profile 华夏
  python index_cli.py feeder 000300              # 联接基金
  python index_cli.py signal 000300 399006       # 定投/止盈信号
  python index_cli.py plan --risk balanced --capital 100000 --monthly 1000
  python index_cli.py policy "大力发展人工智能..."
  python index_cli.py backtest 000300 --start 2024-01-01
  python index_cli.py report 000300 [--formats md,xlsx,docx,html]
  python index_cli.py check 000300               # 数据质量体检
  python index_cli.py stats

所有命令支持 --json 输出结构化结果。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _out(data, as_json: bool):
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(data, dict):
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    else:
        print(data)


def _print_cards(rows):
    for r in rows:
        print(f"{r['code']:<8} {r['category']:<4} {r['name']}")
    print(f"共{len(rows)}条")


def _render_plan_reports(plan: dict, formats: list) -> dict:
    """方案 → 多格式报告（二进制输出到包外 outputs 目录）。"""
    import reports_base
    payload = reports_base.build_plan_payload(plan)
    charts = {}
    if {"docx", "pdf", "pptx"} & set(formats):
        try:
            import reports_charts
            charts = reports_charts.make_plan_charts(plan)
        except Exception:
            charts = {}
    out = {}
    if "md" in formats:
        import reports_md
        out["md"] = reports_md.generate_plan_report(payload)["path"]
    if "xlsx" in formats:
        import reports_excel
        out["xlsx"] = reports_excel.generate_plan_excel(payload)["path"]
    if "docx" in formats:
        import reports_word
        out["docx"] = reports_word.generate_plan_docx(payload, charts)["path"]
    if "pdf" in formats:
        import reports_pdf
        out["pdf"] = reports_pdf.generate_plan_pdf(payload, charts).get("path") \
            or "生成失败：无中文字体"
    if "pptx" in formats:
        import reports_ppt
        out["pptx"] = reports_ppt.generate_plan_ppt(payload, charts).get("path") \
            or "生成失败"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="index-advisor", description="指数投资量化分析")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", dest="as_json", help="输出JSON")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def _add(name, **kw):
        return sub.add_parser(name, parents=[common], **kw)

    p = _add("indices")
    p.add_argument("category", nargs="?", default="")
    p = _add("search")
    p.add_argument("keyword")
    p = _add("profile")
    p.add_argument("code")
    p = _add("valuation")
    p.add_argument("code")
    p = _add("expected")
    p.add_argument("code")
    p = _add("mc")
    p.add_argument("code")
    p = _add("quality")
    p.add_argument("code")
    p.add_argument("--top", type=int, default=None)
    p = _add("compare")
    p.add_argument("codes", nargs="+")
    p.add_argument("--md", action="store_true", help="同时生成Markdown报告")
    p.add_argument("--quality", action="store_true", help="含成份质量（慢）")
    p = _add("gap")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--window", type=int, default=252)
    p = _add("etf")
    p.add_argument("code")
    p = _add("tracking")
    p.add_argument("etf_code")
    p.add_argument("--index", default=None)
    p = _add("tracking-batch", help="同指数前N大ETF跟踪质量横比")
    p.add_argument("index_code")
    p.add_argument("--top", type=int, default=5)
    p = _add("catalog", help="目录时效状态（版本/年龄/伪代码行数/刷新建议）")
    p = _add("premium")
    p.add_argument("etf_code")
    p = _add("company")
    p.add_argument("code")
    p = _add("company-profile")
    p.add_argument("name")
    p = _add("feeder")
    p.add_argument("code")
    p = _add("signal")
    p.add_argument("codes", nargs="+")
    p = _add("plan")
    p.add_argument("--risk", default="balanced",
                   choices=["conservative", "balanced", "aggressive"])
    p.add_argument("--capital", type=float, default=None)
    p.add_argument("--monthly", type=float, default=None)
    p.add_argument("--core", default="000300")
    p.add_argument("--satellites", default="", help="逗号分隔卫星指数代码")
    p.add_argument("--account", default="stock",
                   choices=["stock", "fund"],
                   help="stock=有股票账户→场内ETF组合；fund=无股票账户→场外联接基金组合")
    p.add_argument("--horizon-years", type=float, default=3.0,
                   help="计划持有年限（场外模式用于A/C份额优选）")
    p.add_argument("--formats", default="",
                   help="同时生成方案报告：md,xlsx,docx,pdf,pptx 逗号分隔")
    p = _add("policy")
    p.add_argument("text")
    p = _add("backtest")
    p.add_argument("code")
    p.add_argument("--start", default="2024-01-01")
    p.add_argument("--monthly-amount", type=float, default=None)
    p = _add("report")
    p.add_argument("code")
    p.add_argument("--formats", default="md,xlsx,docx,html",
                   help="md,xlsx,docx,html,pdf,pptx 逗号分隔")
    p = _add("check")
    p.add_argument("code")
    _add("stats")

    args = ap.parse_args(argv)
    j = args.as_json

    if args.cmd == "indices":
        import data_catalog
        rows = data_catalog.all_indices(args.category or None)
        if j:
            _out(rows, True)
        else:
            _print_cards(rows)
        return 0

    if args.cmd == "search":
        import data_catalog
        import data_etf_catalog
        idx = data_catalog.search(args.keyword)
        etfs = data_etf_catalog.search_etf(args.keyword, limit=15)
        if j:
            _out({"indices": idx, "etfs": etfs}, True)
        else:
            _print_cards(idx)
            print("--- ETF ---")
            for e in etfs:
                print(f"{e['code']:<8} {e['company']:<6} {e['name']} → {e['index_name']}")
        return 0

    if args.cmd == "profile":
        import quant_compare
        _out(quant_compare.vertical_profile(args.code), j)
        return 0

    if args.cmd == "valuation":
        import quant_valuation
        _out(quant_valuation.valuation_report(args.code), j)
        return 0

    if args.cmd == "expected":
        import quant_expected
        _out(quant_expected.expected_return(args.code), j)
        return 0

    if args.cmd == "mc":
        import quant_montecarlo
        _out(quant_montecarlo.mc_report(args.code), j)
        return 0

    if args.cmd == "quality":
        import data_consensus
        _out(data_consensus.quality_snapshot(args.code, args.top), j)
        return 0

    if args.cmd == "compare":
        import quant_compare
        import reports_base
        import reports_md
        payload = reports_base.build_compare_payload(args.codes,
                                                     include_quality=args.quality)
        result = {"payload": payload}
        if args.md:
            result["report"] = reports_md.generate_compare_report(payload)
            result["report_path"] = result["report"]["path"]
        _out(result, j)
        return 0

    if args.cmd == "gap":
        import quant_returns
        _out(quant_returns.rolling_spread(args.a, args.b, args.window), j)
        return 0

    if args.cmd == "etf":
        import etf_selector
        _out(etf_selector.select_etf(args.code), j)
        return 0

    if args.cmd == "tracking":
        import etf_tracking
        _out(etf_tracking.tracking_analysis(args.etf_code, args.index), j)
        return 0

    if args.cmd == "tracking-batch":
        import etf_tracking
        _out(etf_tracking.batch_tracking(args.index_code, args.top), j)
        return 0

    if args.cmd == "catalog":
        import data_catalog_refresh
        _out(data_catalog_refresh.status(), j)
        return 0

    if args.cmd == "premium":
        import etf_premium
        _out({"premium": etf_premium.premium_report(args.etf_code),
              "liquidity": etf_premium.liquidity_report(args.etf_code)}, j)
        return 0

    if args.cmd == "company":
        import etf_company
        _out(etf_company.index_companies_report(args.code), j)
        return 0

    if args.cmd == "company-profile":
        import etf_company
        _out(etf_company.company_etf_profile(args.name), j)
        return 0

    if args.cmd == "feeder":
        import etf_feeder
        _out(etf_feeder.compare_feeders(args.code), j)
        return 0

    if args.cmd == "signal":
        import strat_signal
        rows = strat_signal.signal_batch(args.codes)
        tp = {c: strat_signal.take_profit_check(c) for c in args.codes}
        _out({"dca": rows,
              "take_profit": {c: ({"triggered": t.get("triggered"),
                                   "advice": t.get("advice")} if t.get("ok") else t)
                              for c, t in tp.items()}}, j)
        return 0

    if args.cmd == "plan":
        import strat_portfolio
        sats = [s.strip() for s in args.satellites.split(",") if s.strip()] or None
        plan = strat_portfolio.build_plan(
            risk_level=args.risk, capital=args.capital, monthly=args.monthly,
            core=args.core, satellites=sats, account_type=args.account,
            horizon_years=args.horizon_years)
        fmts = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
        if fmts and plan.get("ok"):
            plan["reports"] = _render_plan_reports(plan, fmts)
        _out(plan, j)
        return 0

    if args.cmd == "policy":
        import strat_policy
        _out(strat_policy.analyze_policy(args.text), j)
        return 0

    if args.cmd == "backtest":
        import quant_backtest
        _out(quant_backtest.dca_backtest(args.code, start=args.start,
                                         monthly_amount=args.monthly_amount), j)
        return 0

    if args.cmd == "report":
        import reports_base
        import reports_excel
        import reports_html
        import reports_md
        import reports_word
        known = {"md", "xlsx", "docx", "html", "pdf", "pptx"}
        formats = [f.strip().lower() for f in args.formats.split(",")]
        bad = [f for f in formats if f not in known]
        if bad:
            _out({"ok": False, "error": f"未知格式 {bad}，支持：{sorted(known)}"}, j)
            return 2
        try:
            payload = reports_base.build_index_payload(args.code)
        except Exception as e:  # noqa: BLE001  取数失败给友好错误而非traceback
            _out({"ok": False, "error": f"数据不可用：{type(e).__name__}: {e}"}, j)
            return 2
        out = {}
        if "md" in formats:
            out["md"] = reports_md.generate_index_report(payload)["path"]
        if "xlsx" in formats:
            out["xlsx"] = reports_excel.generate_index_excel(payload)["path"]
        need_charts = {"docx", "pdf", "pptx"} & set(formats)
        charts = {}
        if need_charts:
            try:
                import reports_charts
                charts = reports_charts.make_index_charts(payload)
            except Exception:
                charts = {}
        if "docx" in formats:
            out["docx"] = reports_word.generate_index_docx(payload, charts)["path"]
        if "html" in formats:
            out["html"] = reports_html.generate_index_html(payload)["path"]
        if "pdf" in formats:
            import reports_pdf
            out["pdf"] = reports_pdf.generate_index_pdf(payload, charts).get("path") \
                or "生成失败：无中文字体"
        if "pptx" in formats:
            import reports_ppt
            out["pptx"] = reports_ppt.generate_index_ppt(payload, charts).get("path") \
                or "生成失败"
        _out({"code": args.code, "reports": out}, j)
        return 0

    if args.cmd == "check":
        import data_quality
        _out(data_quality.check_index(args.code), j)
        return 0

    if args.cmd == "stats":
        import knowledge_base_store as store
        store.init_db()
        _out(store.stats(), j)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""报告公共层：payload聚合器（单指数/对比/方案）+ 中文字体 + 免责声明。

payload是全部报告格式（md/xlsx/docx/html）与知识库bundle的共同上游，
一次分析多处消费。
"""
import os
from datetime import datetime

import data_catalog
import data_quality
import etf_feeder
import etf_selector
import quant_backtest
import quant_compare
import quant_expected
import quant_montecarlo
import quant_metrics
import quant_returns
import quant_valuation
import strat_signal

DISCLAIMER = ("本报告由 index-advisor 量化框架自动生成，全部内容为研究参考，"
              "不构成任何投资建议。指数过往表现不代表未来，预期收益模型存在假设失效风险。"
              "投资有风险，决策需独立。")

REPORT_STAMP = lambda: datetime.now().isoformat(timespec="seconds")  # noqa: E731


def build_index_payload(code: str, with_mc: bool = True, with_backtest: bool = True,
                        start: str = None) -> dict:
    """单指数深度分析payload：数据质量→画像→估值→预期→MC→ETF选基→联接→信号。"""
    code = data_catalog.normalize_code(code)
    quality = data_quality.check_index(code)
    bars = quant_returns.fetch_bars(code)
    profile = quant_compare.vertical_profile(code) if bars else {"ok": False}
    valuation = quant_valuation.valuation_report(code)
    expected = quant_expected.expected_return(code)
    mc = quant_montecarlo.mc_report(code) if with_mc else None
    backtest = quant_backtest.dca_backtest(code, start=start) if with_backtest else None
    selection = None
    try:
        selection = etf_selector.select_etf(code, top=5)
    except Exception:
        pass
    feeders = None
    try:
        feeders = etf_feeder.compare_feeders(code)
    except Exception:
        pass
    signal = strat_signal.dca_signal(code)
    return {"code": code, "name": data_catalog.index_name(code),
            "category": data_catalog.category_of(code),
            "generated_at": REPORT_STAMP(),
            "data_quality": quality,
            "profile": profile,
            "valuation": valuation,
            "expected": expected,
            "montecarlo": mc,
            "backtest": backtest,
            "etf_selection": selection,
            "feeders": feeders,
            "signal": signal,
            "disclaimer": DISCLAIMER}


def build_compare_payload(codes: list, include_quality: bool = False) -> dict:
    codes = [data_catalog.normalize_code(c) for c in codes]
    compare = quant_compare.compare_indices(codes, include_quality=include_quality)
    rolling = None
    if len(codes) == 2:
        try:
            rolling = quant_returns.rolling_spread(codes[0], codes[1])
        except Exception:
            pass
    return {"codes": codes, "generated_at": REPORT_STAMP(),
            "compare": compare, "rolling": rolling, "disclaimer": DISCLAIMER}


def build_plan_payload(plan: dict) -> dict:
    return {"generated_at": REPORT_STAMP(), "plan": plan, "disclaimer": DISCLAIMER}


def detect_cn_font() -> str:
    """matplotlib中文字体探测（Windows优先微软雅黑/黑体）。"""
    try:
        import matplotlib.font_manager as fm
        available = {f.name for f in fm.fontManager.ttflist}
        for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC",
                     "Source Han Sans SC", "WenQuanYi Micro Hei"):
            if name in available:
                return name
    except Exception:
        pass
    return "sans-serif"


def position_vehicle(p: dict) -> dict:
    """方案仓位 → 统一渲染口径（ETF/联接/无标的 三种）。

    场外模式下 etf_code 仍保留为目标ETF参考，实际买入标的是 fund_code。
    """
    itype = p.get("instrument_type")
    if itype == "feeder" and p.get("fund_code"):
        cls = p.get("share_class") or ""
        return {"code": p["fund_code"], "name": p.get("fund_name") or "",
                "type_label": f"联接{cls}类", "trade_channel": "场外申购",
                "display": f"{p['fund_code']} {p.get('fund_name') or ''}"}
    if p.get("etf_code"):
        return {"code": p["etf_code"], "name": p.get("etf_name") or "",
                "type_label": "ETF", "trade_channel": "场内买入",
                "display": f"{p['etf_code']} {p.get('etf_name') or ''}"}
    return {"code": "—", "name": p.get("index_name") or "",
            "type_label": "无匹配标的", "trade_channel": "—", "display": "—"}


def output_path(prefix: str, ext: str, code_hint: str = "") -> str:
    from utils_paths import outputs_dir
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"{prefix}_{code_hint}_{stamp}.{ext}" if code_hint else f"{prefix}_{stamp}.{ext}"
    return os.path.join(str(outputs_dir()), fname)

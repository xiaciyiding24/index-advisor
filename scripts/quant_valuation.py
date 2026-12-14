# -*- coding: utf-8 -*-
"""估值分位与股债性价比（ERP）。

数据源优先级：
  1. 乐咕月度全历史PE/PB（2005年起，主流宽基）→ 分位可信度最高
  2. 蛋卷快照自带分位（~63指数，含行业主题）→ 标注第三方口径
  3. 中证官方现值（PE/股息率，日频但仅近期20日）→ 只有现值，无分位
分位口径：rank-based = (低于数 + 0.5*相等数) / n。
"""
from datetime import date

import data_catalog
import data_fetcher
from utils_config import get


def percentile_rank(series: list, value: float) -> float:
    vals = [v for v in series if v is not None]
    if not vals or value is None:
        return None
    below = sum(1 for v in vals if v < value)
    equal = sum(1 for v in vals if v == value)
    return round((below + 0.5 * equal) / len(vals) * 100, 1)


def first_not_none(*vals):
    """取首个非None值：percentile合法值可为0.0，不能用or链（0.0会被跳过）。"""
    for v in vals:
        if v is not None:
            return v
    return None


def _window_filter(rows: list, years: float) -> list:
    if not years:
        return rows
    cutoff_year = date.today().year - years
    return [r for r in rows if int(r["date"][:4]) >= cutoff_year]


def _tier_label(pct: float) -> str:
    for t in get("valuation.tiers", []):
        if pct < t["max"]:
            return t["label"]
    return "合理"


def dca_tier(pct: float) -> dict:
    """估值分位 → 定投档位。"""
    for t in get("dca_tiers", []):
        if pct < t["max"]:
            return {"multiple": t["multiple"], "action": t["action"],
                    "threshold": t["max"]}
    return {"multiple": 1.0, "action": "正常定投", "threshold": 70}


def valuation_report(code: str) -> dict:
    """单指数估值全景：现值 + 多窗口分位 + 档位 + 定投建议。

    口径纪律：分位必须「同源同口径」——乐咕历史只与乐咕现值比，蛋卷分位自带现值。
    中证官方PE单独展示（参考口径），不与乐咕历史混算。
    """
    code = data_catalog.normalize_code(code)
    name = data_catalog.index_name(code)

    # 现值（中证官方：PE静态/TTM + 股息率；仅近20交易日）
    cs_pe = cs_dy = None
    val_source = None
    try:
        vals = data_fetcher.fetch_index_valuation(code)
        if vals:
            cs_pe = vals[-1]["pe_ttm"]
            cs_dy = vals[-1]["div_yield"]
            val_source = "中证指数官方"
    except Exception:
        pass

    # 分位：乐咕全历史（宽基），现值用同源乐咕最新值
    pe_windows, pb_windows = {}, {}
    pe_source = pb_source = None
    lg_pe_now = lg_pb_now = None
    if data_fetcher.lg_supported(code):
        try:
            pe_hist = data_fetcher.fetch_index_pe_history(code)
            pe_series = [r["pe_ttm"] for r in pe_hist if r["pe_ttm"]]
            if pe_series:
                lg_pe_now = pe_series[-1]
                for y in get("valuation.percentile_windows_years", [5, 10, 0]):
                    sub = _window_filter(pe_hist, y or None)
                    key = f"{int(y)}y" if y else "full"
                    pe_windows[key] = percentile_rank(
                        [r["pe_ttm"] for r in sub if r["pe_ttm"]], lg_pe_now)
                pe_source = "乐咕全历史(2005起,月度)"
            try:
                pb_hist = data_fetcher.fetch_index_pb_history(code)
                pb_series = [r["pb"] for r in pb_hist if r["pb"]]
                if pb_series:
                    lg_pb_now = pb_series[-1]
                    for y in get("valuation.percentile_windows_years", [5, 10, 0]):
                        sub = _window_filter(pb_hist, y or None)
                        key = f"{int(y)}y" if y else "full"
                        pb_windows[key] = percentile_rank(
                            [r["pb"] for r in sub if r["pb"]], lg_pb_now)
                    pb_source = pe_source
            except Exception:
                pass
        except Exception:
            pass

    # 蛋卷兜底（行业主题）：分位与现值同源自带
    dj = None
    dj_pe = dj_pb = dj_dy = None
    try:
        djs = data_fetcher.fetch_danjuan_valuation()
        dj = djs.get(code)
        if dj:
            dj_pe = dj.get("pe")
            dj_pb = dj.get("pb")
            dj_dy = dj.get("div_yield")
            if not pe_windows and dj.get("pe_percentile") is not None and dj_pe:
                pe_windows = {"dj_full": round(dj["pe_percentile"] * 100, 1)}
                pe_source = "蛋卷快照(第三方口径)"
            if not pb_windows and dj.get("pb_percentile") is not None and dj_pb:
                pb_windows = {"dj_full": round(dj["pb_percentile"] * 100, 1)}
                pb_source = pb_source or "蛋卷快照(第三方口径)"
    except Exception:
        pass

    # 展示口径：官方优先；分位基准：乐咕现值（同源）
    pe_ttm = cs_pe or lg_pe_now or dj_pe
    pb_now = lg_pb_now or dj_pb
    dy_now = cs_dy or dj_dy
    if val_source is None and (lg_pe_now or dj_pe):
        val_source = "乐咕" if lg_pe_now else "蛋卷快照"
    # 分位基准现值（供下游一致使用）
    pct_base = lg_pe_now if (pe_windows and pe_source.startswith("乐咕")) else \
        (dj_pe if pe_source and pe_source.startswith("蛋卷") else pe_ttm)

    roe_est = dj.get("roe") if dj else None
    main_pct = first_not_none(pe_windows.get("5y"), pe_windows.get("full"),
                              pe_windows.get("dj_full"), pe_windows.get("3y"))

    notes = []
    if main_pct is None:
        notes.append("估值分位不可用：无全历史与第三方口径，仅现值参考")
    else:
        notes.append(_valuation_note(main_pct))
    if cs_pe and lg_pe_now and abs(cs_pe / lg_pe_now - 1) > 0.15:
        notes.append(f"⚠️ 官方PE({cs_pe})与乐咕口径({lg_pe_now})差异超15%"
                     "（编制方法不同），分位以乐咕同口径为准")

    return {"code": code, "name": name,
            "pe_ttm": pe_ttm, "pe_official": cs_pe, "pe_lg": lg_pe_now,
            "pb": pb_now, "div_yield": dy_now,
            "roe": roe_est, "valuation_source": val_source,
            "pe_percentile_base": pct_base,
            "pe_percentile": pe_windows, "pe_percentile_source": pe_source,
            "pb_percentile": pb_windows, "pb_percentile_source": pb_source,
            "tier": _tier_label(main_pct) if main_pct is not None else None,
            "dca": dca_tier(main_pct) if main_pct is not None else None,
            "note": "；".join(notes)}


def _valuation_note(pct: float) -> str:
    if pct <= 10:
        return ("处于历史极低位，纵向看具备较高安全边际；"
                "注意区分'估值低'与'基本面恶化'，需结合盈利增速判断")
    if pct <= 30:
        return "低估区域，适合分批建仓/定投加码"
    if pct <= 70:
        return "估值合理区间，维持纪律性定投"
    if pct <= 90:
        return "偏高区域，定投减码、避免追高"
    return "历史极高位置，警惕均值回归，考虑分批止盈纪律"


def erp_report(index_code: str = "000300") -> dict:
    """股债性价比：盈利收益率(1/PE) - 10年国债收益率，及历史分位。

    口径纪律：现值与历史必须同源——优先乐咕最新PE（与ERP历史分位同源），
    无乐咕时退回官方PE（此时只给现值差、不给分位）。
    """
    code = data_catalog.normalize_code(index_code)
    pe_source = None
    pe_now = None
    try:
        pe_hist = data_fetcher.fetch_index_pe_history(code)
        pe_series = [r["pe_ttm"] for r in pe_hist if r["pe_ttm"]]
        if pe_series:
            pe_now = pe_series[-1]
            pe_source = "乐咕(与历史分位同源)"
    except Exception:
        pass
    if not pe_now:
        vals = data_fetcher.fetch_index_valuation(code)
        if vals and vals[-1]["pe_ttm"]:
            pe_now = vals[-1]["pe_ttm"]
            pe_source = "中证官方(仅现值差，无同源历史)"
    if not pe_now:
        return {"ok": False, "reason": "无PE现值，ERP不可算"}
    ey = 100 / pe_now  # 盈利收益率%
    bonds = data_fetcher.fetch_bond_yield_10y()
    y10_now = bonds[-1]["y10"] if bonds else None

    spread = None
    pct = None
    if y10_now:
        spread = round(ey - y10_now, 2)
        if pe_source and pe_source.startswith("乐咕"):
            try:
                pe_hist = data_fetcher.fetch_index_pe_history(code)
                b_map = {b["date"][:7]: b["y10"] for b in bonds}
                spreads = []
                for r in pe_hist:
                    yy = b_map.get(r["date"][:7])
                    if yy and r["pe_ttm"]:
                        spreads.append(100 / r["pe_ttm"] - yy)
                if len(spreads) >= 30:
                    pct = percentile_rank(spreads, spread)
            except Exception:
                pass

    advice = _erp_advice(pct, spread)
    return {"ok": True, "index_code": code, "index_name": data_catalog.index_name(code),
            "pe_ttm": pe_now, "pe_source": pe_source,
            "earnings_yield_pct": round(ey, 2),
            "bond_10y_pct": y10_now, "erp_spread_pct": spread,
            "erp_percentile": pct,
            "advice": advice}


def _erp_advice(pct, spread):
    if pct is None:
        if spread is None:
            return "国债收益率缺失，仅盈利收益率参考"
        return f"当前股债性价比差值{spread}%（历史分位不可得）"
    if pct >= 80:
        return f"股债性价比处历史{pct}%分位：权益相对债券极具吸引力，可提升权益仓位"
    if pct >= 60:
        return f"股债性价比处历史{pct}%分位：权益相对占优，正常或加码配置"
    if pct <= 20:
        return f"股债性价比处历史{pct}%分位：债券相对占优，权益宜控制仓位、保留安全垫"
    return f"股债性价比处历史{pct}%分位：股债均衡，按目标配置执行"

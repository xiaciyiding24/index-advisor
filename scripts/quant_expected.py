# -*- coding: utf-8 -*-
"""未来预期收益率：Bogle三因子分解 × 三情景。

E[R_n] = 股息率 + 盈利增长 + 估值变动贡献
估值变动 = (目标PE / 当前PE)^(1/n) - 1
目标PE情景：乐观=历史75分位，中性=中位数，悲观=25分位（乐咕全历史口径）；
无全历史时用蛋卷分位锚定当前相对位置，按±20%情景带宽近似（标注近似假设）。

原则：三因子是会计恒等式的近似分解而非预测；输出必须带假设与区间，
不给出单点"目标价"。
"""
import data_catalog
import data_fetcher
import data_consensus
import quant_valuation
from utils_config import get


def _growth_proxy(code: str) -> dict:
    """盈利增长代理：前20大权重加权净利增速（近年快照），标注局限。"""
    try:
        snap = data_consensus.quality_snapshot(code)
        g = snap.get("weighted_net_profit_growth")
        if g is not None:
            # 增速快照波动大，向长期中枢收缩（×0.7），避免单年景气外推
            return {"g_pct": round(g * 0.7, 2), "raw_g_pct": g,
                    "source": "前20大权重加权净利增速×0.7收缩", "roe": snap.get("weighted_roe")}
    except Exception:
        pass
    return {"g_pct": 5.0, "raw_g_pct": None,
            "source": "无成分数据，采用5%长期名义增长默认假设", "roe": None}


def _pe_targets(code: str, pe_now: float) -> dict:
    """三情景目标PE。优先乐咕全历史分位数；否则±20%带宽近似。"""
    scenarios = get("expected_return.scenarios",
                    {"optimistic": 0.75, "neutral": 0.50, "pessimistic": 0.25})
    try:
        hist = data_fetcher.fetch_index_pe_history(code)
        pe_series = [r["pe_ttm"] for r in hist if r["pe_ttm"]]
        if len(pe_series) >= 30:  # ≥30个月度样本（约2.5年）方可做分位目标
            sorted_pe = sorted(pe_series)
            def _pct_target(q):
                k = max(0, min(len(sorted_pe) - 1, int(q * len(sorted_pe))))
                return sorted_pe[k]
            return {"optimistic": _pct_target(scenarios.get("optimistic", 0.75)),
                    "neutral": _pct_target(scenarios.get("neutral", 0.50)),
                    "pessimistic": _pct_target(scenarios.get("pessimistic", 0.25)),
                    "source": f"乐咕全历史{len(pe_series)}个样本分位", "approx": False}
    except Exception:
        pass
    # 近似：蛋卷分位判断当前相对位置，带宽±20%
    return {"optimistic": round(pe_now * 1.2, 2), "neutral": pe_now,
            "pessimistic": round(pe_now * 0.8, 2),
            "source": "无全历史，按当前PE±20%带宽近似（分位不可得）", "approx": True}


def expected_return(code: str, horizons: list = None) -> dict:
    code = data_catalog.normalize_code(code)
    horizons = horizons or get("expected_return.horizons_years", [1, 3, 5])
    val = quant_valuation.valuation_report(code)
    # 口径纪律：pe_now用与历史分位同源的现值（乐咕口径优先），避免跨口径混算
    pe_now = val.get("pe_percentile_base") or val.get("pe_ttm")
    if not pe_now:
        return {"ok": False, "code": code, "reason": "无PE现值，预期收益不可算"}
    dy = val.get("div_yield") or 0.0
    growth = _growth_proxy(code)
    targets = _pe_targets(code, pe_now)

    scenarios_out = {}
    for sc in ("optimistic", "neutral", "pessimistic"):
        pe_target = targets[sc]
        per_h = {}
        for n in horizons:
            val_n = (pe_target / pe_now) ** (1 / n) - 1
            er = dy / 100 + growth["g_pct"] / 100 + val_n
            per_h[str(n)] = {"expected_return_pct": round(er * 100, 2),
                             "decomposition": {"dividend": round(dy, 2),
                                               "growth": round(growth["g_pct"], 2),
                                               "valuation_change": round(val_n * 100, 2)}}
        scenarios_out[sc] = {"pe_target": round(pe_target, 2), **per_h}

    neutral_5y = scenarios_out.get("neutral", {}).get(
        str(max(horizons)), {}).get("expected_return_pct")
    return {"ok": True, "code": code, "name": data_catalog.index_name(code),
            "pe_now": pe_now, "dividend_yield_pct": round(dy, 2),
            "growth": growth, "pe_targets": {"values": {k: v["pe_target"] for k, v in scenarios_out.items()},
                                             "source": targets["source"], "approx": targets["approx"]},
            "scenarios": scenarios_out,
            "neutral_expected_5y_pct": neutral_5y,
            "caveats": [
                "三因子分解为启发式框架：盈利增长用权重股快照收缩代理，非一致预期",
                "估值回归假设均值可得，政策/利率/盈利周期变化可使其长期失效",
                "结果为研究参考区间，非收益承诺"]}


def expected_return_summary(codes: list) -> list:
    """多指数中性情景5年预期收益对比（供组合配置排序）。"""
    out = []
    for c in codes:
        r = expected_return(c)
        if r.get("ok"):
            out.append({"code": c, "name": r["name"],
                        "pe_now": r["pe_now"],
                        "expected_5y_neutral_pct": r["neutral_expected_5y_pct"],
                        "dividend_yield_pct": r["dividend_yield_pct"],
                        "growth_pct": r["growth"]["g_pct"],
                        "approx": r["pe_targets"]["approx"]})
        else:
            out.append({"code": c, "name": data_catalog.index_name(c),
                        "expected_5y_neutral_pct": None, "reason": r.get("reason")})
    out.sort(key=lambda x: (x.get("expected_5y_neutral_pct") is None,
                            -(x.get("expected_5y_neutral_pct") or 0)))
    return out

# -*- coding: utf-8 -*-
"""Monte Carlo：块Bootstrap重抽样，输出未来收益分布与概率。

教训（gold-advisor）：只采样正收益日会系统性高估预期——这里对全样本日收益
（含下跌日）做块重抽样，块长默认20日以保留短期自相关与波动聚集。
输出分位数区间与概率，不给单点预测。
"""
import numpy as np

import data_catalog
import data_fetcher
from utils_config import get


def _daily_returns(bars: list) -> np.ndarray:
    closes = [b["close"] for b in bars if b["close"]]
    arr = np.array(closes, dtype=float)
    return arr[1:] / arr[:-1] - 1


def block_bootstrap_terminal_returns(daily_rets: np.ndarray, horizon_days: int,
                                     paths: int = 10000, block: int = 20,
                                     seed: int = 42) -> np.ndarray:
    """块Bootstrap：随机抽块拼接，精确截断到horizon_days，返回终值简单收益数组。"""
    rng = np.random.default_rng(seed)
    n = len(daily_rets)
    if n < block * 3:
        block = max(1, n // 4)
    n_blocks = int(np.ceil(horizon_days / block))
    starts = rng.integers(0, n - block + 1, size=(paths, n_blocks))
    sampled = np.empty((paths, n_blocks * block))
    for j in range(n_blocks):
        idx = starts[:, j][:, None] + np.arange(block)[None, :]
        sampled[:, j * block:(j + 1) * block] = daily_rets[idx]
    cum = np.log1p(sampled[:, :horizon_days]).sum(axis=1)
    return np.expm1(cum)


def _summary(terminal: np.ndarray) -> dict:
    pct = np.percentile(terminal, [5, 25, 50, 75, 95]) * 100
    return {"mean_pct": round(float(terminal.mean() * 100), 2),
            "p5_pct": round(float(pct[0]), 2), "p25_pct": round(float(pct[1]), 2),
            "median_pct": round(float(pct[2]), 2), "p75_pct": round(float(pct[3]), 2),
            "p95_pct": round(float(pct[4]), 2),
            "prob_loss_pct": round(float((terminal < 0).mean() * 100), 2),
            "prob_gt10_pct": round(float((terminal > 0.10).mean() * 100), 2),
            "prob_gt50_pct": round(float((terminal > 0.50).mean() * 100), 2)}


def mc_report(code: str, horizons: list = None) -> dict:
    code = data_catalog.normalize_code(code)
    horizons = horizons or get("expected_return.horizons_years", [1, 3, 5])
    paths = int(get("montecarlo.paths", 10000))
    block = int(get("montecarlo.block_size", 20))
    seed = int(get("montecarlo.seed", 42))

    try:
        bars = data_fetcher.fetch_index_daily(code)
    except Exception:
        bars = []
    if not bars or len(bars) < 252:
        return {"ok": False, "code": code, "reason": "历史不足1年，Bootstrap不可靠"}
    rets = _daily_returns(bars)
    out = {"ok": True, "code": code, "name": data_catalog.index_name(code),
           "sample_days": len(rets), "paths": paths, "block": block,
           "horizons": {}, "caveats": [
               "块Bootstrap假设未来与历史同分布：结构性变化（制度/政策/利率中枢）不覆盖",
               "样本内含下跌日，避免乐观偏差；结果为概率分布而非承诺"]}

    years_hist = len(rets) / 252
    for y in horizons:
        if y > years_hist * 2:
            out["horizons"][f"{y}y"] = {"skipped": f"{y}年超过样本{years_hist:.1f}年×2，外推不可靠"}
            continue
        terminal = block_bootstrap_terminal_returns(rets, int(y * 252), paths, block, seed)
        out["horizons"][f"{y}y"] = _summary(terminal)
    return out

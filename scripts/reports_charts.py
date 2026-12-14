# -*- coding: utf-8 -*-
"""图表构建（matplotlib，缺库/字体缺失时降级为None不阻断报告）。"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")  # 无显示器环境
import os

import reports_base

matplotlib.rcParams["axes.unicode_minus"] = False


def _plt():
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = reports_base.detect_cn_font()
    return plt


def chart_returns_bar(returns: dict, title: str, path: str) -> str:
    """各区间收益柱状图。returns: quant_returns.returns_for_periods 输出。"""
    try:
        plt = _plt()
    except Exception:
        return ""
    keys = [k for k in ("ytd", "1m", "3m", "6m", "1y", "3y")
            if k in returns and returns[k].get("return_pct") is not None]
    if not keys:
        return ""
    labels = [returns[k]["label"] for k in keys]
    vals = [returns[k]["return_pct"] for k in keys]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    colors = ["#c0392b" if v < 0 else "#27ae60" for v in vals]
    ax.bar(labels, vals, color=colors)
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:.1f}", ha="center",
                va="bottom" if v >= 0 else "top", fontsize=9)
    ax.set_title(title, fontsize=12)
    ax.axhline(0, color="#666", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    import matplotlib.pyplot as plt2
    plt2.close(fig)
    return path


def chart_price_with_valuation(bars: list, val_rows: list, title: str, path: str) -> str:
    """价格走势 + PE分位背景带。"""
    if not bars:
        return ""
    try:
        plt = _plt()
    except Exception:
        return ""
    import numpy as np
    dates = [b["date"] for b in bars]
    closes = [b["close"] for b in bars]
    # PE分位（1年滚动窗口）
    pes = {v["date"]: v["pe_ttm"] for v in val_rows if v.get("pe_ttm")}
    pe_series = [pes.get(d) for d in dates]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.plot(range(len(closes)), closes, color="#2c3e50", linewidth=1.2, label="收盘价")
    ax2 = ax.twinx()
    pe_vals = [p for p in pe_series if p is not None]
    if pe_vals and len(pe_vals) > 30:
        ax2.plot(range(len(pe_series)), pe_series, color="#e67e22",
                 linewidth=0.9, alpha=0.8, label="PE(TTM)")
        med = float(np.median(pe_vals))
        ax2.axhline(med, color="#e67e22", linestyle="--", linewidth=0.7, alpha=0.5)
    ax.set_title(title, fontsize=12)
    ax.legend(loc="upper left", fontsize=8)
    ax2.legend(loc="upper right", fontsize=8)
    tick = max(1, len(dates) // 6)
    ax.set_xticks(range(0, len(dates), tick))
    ax.set_xticklabels(dates[::tick], rotation=20, fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    import matplotlib.pyplot as plt2
    plt2.close(fig)
    return path


def chart_drawdown(bars: list, title: str, path: str) -> str:
    if not bars:
        return ""
    try:
        plt = _plt()
    except Exception:
        return ""
    peak = float("-inf")
    dds = []
    for b in bars:
        peak = max(peak, b["close"])
        dds.append((b["close"] / peak - 1) * 100)
    fig, ax = plt.subplots(figsize=(8, 2.8))
    ax.fill_between(range(len(dds)), dds, 0, color="#c0392b", alpha=0.55)
    ax.set_title(title, fontsize=11)
    ax.set_ylabel("回撤%", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    import matplotlib.pyplot as plt2
    plt2.close(fig)
    return path


def chart_mc_distribution(terminal: list, title: str, path: str) -> str:
    if not terminal:
        return ""
    try:
        plt = _plt()
    except Exception:
        return ""
    import numpy as np
    fig, ax = plt.subplots(figsize=(7, 3.4))
    data = np.array(terminal) * 100
    ax.hist(data, bins=60, color="#2980b9", alpha=0.75)
    for q, c in ((5, "#c0392b"), (50, "#2c3e50"), (95, "#27ae60")):
        v = float(np.percentile(data, q))
        ax.axvline(v, color=c, linestyle="--", linewidth=1)
        ax.text(v, ax.get_ylim()[1] * 0.9, f"p{q}={v:.0f}%", fontsize=8, color=c)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("累计收益%", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    import matplotlib.pyplot as plt2
    plt2.close(fig)
    return path


def chart_alloc_pie(plan: dict, path: str) -> str:
    """方案配置饼图：股/债/金 + 权益内部仓位明细。"""
    positions = [p for p in (plan.get("positions") or []) if (p.get("weight") or 0) > 0]
    if not positions:
        return ""
    try:
        plt = _plt()
    except Exception:
        return ""
    labels = [f"{p.get('index_name') or p.get('role')}" for p in positions]
    vals = [p["weight"] for p in positions]
    colors = ["#2c3e50", "#2980b9", "#27ae60", "#e67e22", "#8e44ad",
              "#c0392b", "#16a085", "#f39c12", "#7f8c8d", "#d35400"]
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    wedges, _, autotexts = ax.pie(
        vals, labels=None, autopct=lambda p: f"{p:.0f}%" if p >= 4 else "",
        colors=[colors[i % len(colors)] for i in range(len(vals))],
        startangle=90, pctdistance=0.75,
        wedgeprops={"width": 0.55, "edgecolor": "white"})
    for t in autotexts:
        t.set_fontsize(9)
        t.set_color("white")
    ax.legend(wedges, labels, loc="center left", bbox_to_anchor=(0.98, 0.5),
              fontsize=9, frameon=False)
    ax.set_title(f"{plan.get('name', '')} 仓位配置", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=110, bbox_inches="tight")
    import matplotlib.pyplot as plt2
    plt2.close(fig)
    return path


def make_plan_charts(plan: dict) -> dict:
    """方案payload → 图表（配置饼图；失败静默降级）。"""
    charts = {}
    try:
        p = chart_alloc_pie(plan, _chart_path(plan.get("plan_id", "plan"), "alloc"))
        if p:
            charts["alloc"] = p
    except Exception:
        pass
    return charts


def _chart_path(code: str, tag: str) -> str:
    """图表统一放临时目录（png是二进制，不进skill包）。"""
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "index-advisor", "charts")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{code}_{tag}.png")


def make_index_charts(payload: dict) -> dict:
    """单指数payload → {chart_name: png_path}（任何失败静默降级）。"""
    charts = {}
    code = payload.get("code", "")
    name = payload.get("name", "")
    profile = payload.get("profile") or {}
    bars = []
    try:
        import quant_returns
        bars = quant_returns.fetch_bars(code)
    except Exception:
        bars = []
    if not profile.get("ok") or not bars:
        return charts
    try:
        charts["returns"] = chart_returns_bar(
            profile.get("returns", {}), f"{name} 区间收益", _chart_path(code, "returns"))
    except Exception:
        pass
    try:
        val_rows = []
        try:
            import data_fetcher
            val_rows = data_fetcher.fetch_index_valuation(code)
        except Exception:
            pass
        charts["price"] = chart_price_with_valuation(
            bars, val_rows, f"{name} 价格与PE", _chart_path(code, "price"))
        charts["drawdown"] = chart_drawdown(
            bars, f"{name} 回撤走势", _chart_path(code, "drawdown"))
    except Exception:
        pass
    return {k: v for k, v in charts.items() if v and os.path.exists(v)}

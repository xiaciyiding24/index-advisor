# -*- coding: utf-8 -*-
"""v1.2.0 回归测试：P2 正确性修复 + P1 目录时效引擎的口径守卫。

每项对应一处已核实bug，防止回退。全部离线（demo后端或mock），不出网。
"""
import json

import data_fetcher as df
import data_catalog_refresh as refresh
import etf_tracking
import quant_backtest
import quant_returns
import quant_valuation
import utils_cache


# ── _num NaN安全 ──

def test_num_nan_and_inf_become_none():
    assert df._num(float("nan")) is None
    assert df._num(float("inf")) is None
    assert df._num(float("-inf")) is None
    assert df._num("3.5") == 3.5
    assert df._num("") is None
    assert df._num(None) is None
    assert df._num("abc") is None


# ── 日期升序归一 ──

def test_sort_by_date_ascending():
    rows = [{"date": "2026-03-01", "v": 3}, {"date": "2025-01-01", "v": 1},
            {"date": "2026-01-01", "v": 2}]
    out = df._sort_by_date(rows)
    assert [r["v"] for r in out] == [1, 2, 3]


# ── 乐咕支持表：官方akshare接口实际可用的12个 ──

def test_lg_name_map_twelve_supported():
    assert df.lg_supported("000300") == "沪深300"
    assert df.lg_supported("000016") == "上证50"
    assert df.lg_supported("399673") == "创业板50"
    assert df.lg_supported("000906") == "中证800"
    # 旧版错误映射必须已移除（akshare会KeyError/空表）
    assert df.lg_supported("399006") is None
    assert df.lg_supported("399001") is None


# ── 蛋卷 roe/yeild 小数→百分数 ──

def test_danjuan_units_percent(monkeypatch):
    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": {"items": [
                {"index_code": "SH000300", "name": "沪深300", "pe": 12.3,
                 "pb": 1.4, "pe_percentile": 0.42, "pb_percentile": 0.35,
                 "roe": 0.105, "yeild": 0.025, "eva_type": "mid", "ts": 1}]}}

    monkeypatch.setattr(df.requests, "get", lambda *a, **k: _Resp())
    out = df._danjuan_valuation()
    row = out["000300"]
    assert row["roe"] == 10.5
    assert row["div_yield"] == 2.5
    assert row["pe_percentile"] == 0.42  # 分位保持0-1


# ── _return_over 历史不足返回None（不静默冒充）──

def test_return_over_insufficient_history_none():
    bars = [{"date": "2026-01-0%d" % (i + 1), "close": 100 + i} for i in range(5)]
    assert quant_returns._return_over(bars, 21) is None
    assert quant_returns._return_over(bars, 4) is not None


def test_returns_for_periods_none_propagates():
    bars = [{"date": "2026-01-%02d" % (i + 1), "close": 100 + i} for i in range(6)]
    out = quant_returns.returns_for_periods(bars, periods=["1y", "1w"])
    assert out["1y"]["return_pct"] is None
    assert out["1y"]["annualized_pct"] is None
    assert out["1w"]["return_pct"] is not None


# ── rolling_spread 真滚动 ──

def test_rolling_spread_is_rolling(monkeypatch):
    """a在最终滚动窗口之外跌10%：真滚动末值≈0；旧'从起点累计'实现≈-10%。"""
    n = 300
    window = 60
    bars_a, bars_b = [], []
    px = py = 100.0
    for i in range(n):
        if i == n - window - 5:  # 落在最终窗口(最后60根)之外
            px *= 0.90
        bars_a.append({"date": "2025-%02d-%02d" % (i // 28 + 1, (i % 28) + 1), "close": px})
        bars_b.append({"date": "2025-%02d-%02d" % (i // 28 + 1, (i % 28) + 1), "close": py})
    monkeypatch.setattr(quant_returns, "fetch_bars", lambda c, start=None: bars_a if c == "A" else bars_b)
    rep = quant_returns.rolling_spread("A", "B", window=window)
    assert rep["ok"]
    assert abs(rep["current_spread_pct"]) < 0.01  # 真滚动：窗口内无事件，差≈0


# ── first_not_none 保留0.0 ──

def test_first_not_none_keeps_zero():
    assert quant_valuation.first_not_none(0.0, 55.0) == 0.0
    assert quant_valuation.first_not_none(None, 0.0, 55.0) == 0.0
    assert quant_valuation.first_not_none(None, None) is None


# ── etf_tracking 空数据不round(None)崩溃 ──

def test_tracking_empty_rows_no_crash(monkeypatch):
    monkeypatch.setattr(df, "fetch_etf_daily", lambda *a, **k: [])
    monkeypatch.setattr(df, "fetch_index_daily", lambda *a, **k: [])
    rep = etf_tracking.tracking_analysis("510300", "000300")
    assert rep["ok"] is False or rep["te_nav_ann_pct"] is None


def test_r2_guard():
    assert etf_tracking._r2(None) is None
    assert etf_tracking._r2(3.14159) == 3.14


# ── clear_cache namespace 精确过滤 ──

def test_clear_cache_namespace_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(utils_cache, "cache_dir", lambda: str(tmp_path))
    utils_cache.cache_set("k1", [1], namespace="etf_daily")
    utils_cache.cache_set("k2", [2], namespace="index_daily")
    n = utils_cache.clear_cache("etf_daily")
    assert n == 1
    assert utils_cache.cache_get("k2", 999) == [2]
    assert utils_cache.clear_cache() == 1  # 清空剩余


# ── XIRR ──

def test_xirr_lump_sum_matches_simple_return():
    # 一年翻倍：XIRR ≈ 100%
    r = quant_backtest.xirr([("2025-01-01", -1000), ("2026-01-01", 2000)])
    assert r is not None and 99 < r < 101


def test_xirr_dca_between_bounds():
    # 12个月各投1000，终值15000：XIRR应显著>0且>总收益/年数之外更真实
    flows = [("2025-%02d-01" % (i + 1), -1000.0) for i in range(12)]
    flows.append(("2026-01-01", 15000.0))
    r = quant_backtest.xirr(flows)
    assert r is not None and r > 20


def test_xirr_edge_cases():
    assert quant_backtest.xirr([]) is None
    assert quant_backtest.xirr([("2025-01-01", -100)]) is None
    # 全负无正解
    assert quant_backtest.xirr([("2025-01-01", -100), ("2026-01-01", -50)]) is None


def test_backtest_result_has_xirr():
    rep = quant_backtest.dca_backtest("000300")
    assert rep["ok"]
    for strat in rep["results"].values():
        assert "xirr_pct" in strat


# ── 目录刷新：保守改名闸 ──

def test_name_diverges_gate():
    assert refresh._name_diverges("中证基建", "中证全指电力公用事业指数") is True
    assert refresh._name_diverges("日经225", "东京日经225指数") is False
    assert refresh._name_diverges("标普500", "标准普尔500指数") is False
    assert refresh._name_diverges("德国DAX", "法兰克福DAX指数") is True  # 重合0.3，官方名优先+旧名进alias


def test_normalize_index_name_strips_suffix():
    assert refresh.normalize_index_name("中证红利指数") == "中证红利"
    assert refresh.normalize_index_name("上证50") == "上证50"
    # 尾缀(价格)不在词尾时保留（两端一致归一即可，比较仍公平）
    assert refresh.normalize_index_name("深证100指数(价格)") == "深证100指数(价格)"


# ── 目录行名唯一 & 关键行在册 ──

def test_catalog_key_rows_present():
    import data_catalog as dc
    assert dc.resolve("中证白酒") == "399997"
    row = dc.get_index("H30199")
    assert row and "电力" in row["name"]  # v1.2修正：旧错名'中证基建'
    assert "中证基建" in (row.get("alias") or [])  # 旧名保留可查


# ── config 新TTL键 ──

def test_config_new_ttl_keys():
    from utils_config import get
    ttls = get("data_source.cache_ttl_minutes", {})
    assert "etf_nav" in ttls and "fund_nav" in ttls
    assert "etf_basics" in ttls and "secid_probe" in ttls

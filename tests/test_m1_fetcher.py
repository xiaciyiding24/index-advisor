# -*- coding: utf-8 -*-
"""M1 取数引擎测试（demo后端，全程离线）。"""
from datetime import date

import pytest

import data_fetcher as df
import utils_cache
from utils_paths import sample_dir


def test_backend_resolution():
    import os
    import utils_config
    assert utils_config.resolve_backend() == "demo"  # conftest注入
    os.environ["INDEX_ADVISOR_BACKEND"] = "auto"
    try:
        assert utils_config.resolve_backend() == "akshare"
    finally:
        os.environ["INDEX_ADVISOR_BACKEND"] = "demo"


def test_fetch_index_daily_demo():
    rows = df.fetch_index_daily("000300")
    assert len(rows) > 700  # 3年
    assert rows[0]["date"] < rows[-1]["date"]
    assert rows[-1]["close"] > 0
    sliced = df.fetch_index_daily("000300", start="2026-01-01", end="2026-03-31")
    assert all("2026-01-01" <= r["date"] <= "2026-03-31" for r in sliced)
    assert len(sliced) < len(rows)


def test_fetch_index_daily_normalizes_code():
    a = df.fetch_index_daily("sh000300", start="2026-06-01")
    b = df.fetch_index_daily("000300", start="2026-06-01")
    assert a == b


def test_fetch_index_valuation_demo():
    vals = df.fetch_index_valuation("000300")
    assert len(vals) > 700
    last = vals[-1]
    assert 0 < last["pe_ttm"] < 100
    assert 0 < last["div_yield"] < 15
    with pytest.raises(df.DataUnavailable):
        df.fetch_index_valuation("999999")  # demo无此指数估值


def test_fetch_etf_daily_and_nav_demo():
    rows = df.fetch_etf_daily("510300")
    assert len(rows) > 700
    assert rows[-1]["nav"] and rows[-1]["amount"]
    navs = df.fetch_etf_nav("510300")
    assert len(navs) == len(rows)
    assert navs[-1]["nav"] == rows[-1]["nav"]


def test_fetch_index_realtime_demo():
    spot = df.fetch_index_realtime(["000300", "399006"])
    assert "000300" in spot and spot["000300"]["price"] > 0


def test_fetch_etf_spot_demo():
    rows = df.fetch_etf_spot()
    assert len(rows) == 11
    r = [x for x in rows if x["code"] == "510300"][0]
    assert r["iopv"] and r["premium_pct"] is not None
    # 溢价自洽：premium = price/iopv - 1
    assert abs((r["price"] / r["iopv"] - 1) * 100 - r["premium_pct"]) < 0.01


def test_fetch_fund_nav_and_fees_demo():
    navs = df.fetch_fund_nav("110020")
    assert len(navs) > 700 and navs[-1]["nav"] > 0
    fees = df.fetch_fund_fees("110020")
    assert fees["mgmt"] == 0.5 and fees["custody"] == 0.1
    assert df.fetch_fund_fees("007339")["sales_service"] == 0.4  # C类有销售服务费


def test_fetch_fund_list_demo():
    rows = df.fetch_fund_list()
    assert any(r["code"] == "460300" for r in rows)


def test_fetch_bond_yield_demo():
    rows = df.fetch_bond_yield_10y()
    assert len(rows) > 700
    assert 0.5 < rows[-1]["y10"] < 8


def test_fetch_pe_pb_history_demo():
    pe = df.fetch_index_pe_history("000300")
    assert 30 < len(pe) < 50  # 月度采样3年
    assert pe[-1]["pe_ttm"] > 0
    dates = [r["date"] for r in pe]
    assert len(set(d[:7] for d in dates)) == len(dates)  # 每月至多一个样本
    pb = df.fetch_index_pb_history("000300")
    assert len(pb) == len(pe) and pb[-1]["pb"] > 0


def test_lg_supported_map():
    assert df.lg_supported("000300") == "沪深300"
    assert df.lg_supported("sh000016") == "上证50"
    assert df.lg_supported("399997") is None  # 行业指数不在乐咕全历史名单


def test_fetch_danjuan_demo():
    dj = df.fetch_danjuan_valuation()
    assert len(dj) == 8
    row = dj["000300"]
    assert 0 <= row["pe_percentile"] <= 1
    assert row["eva_type"] in ("low", "normal", "high")
    assert dj["399997"]["pe"] > 0


def test_fetch_stock_fundamental_demo():
    f = df.fetch_stock_fundamental("600519")
    assert f["name"] == "贵州茅台" and f["roe"] == 34.0
    assert df.fetch_stock_fundamental("000001") == {}


def test_cache_roundtrip_and_ttl(monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_TTL_UNITTEST", "5")
    assert utils_cache.ttl_minutes("unittest") == 5.0
    key = utils_cache.cache_key("unittest_ns", code="000300")
    assert utils_cache.cache_get(key, 10) is None
    utils_cache.cache_set(key, {"a": 1})
    assert utils_cache.cache_get(key, 10) == {"a": 1}
    assert utils_cache.cache_get(key, -1) is None  # 过期
    assert utils_cache.cache_get_meta(key) is not None


def test_cache_key_bucket_normalization():
    """同义参数必须归一到同一键（日期时间截断到日）。"""
    k1 = utils_cache.cache_key("ns", start="2026-01-01 15:00:00")
    k2 = utils_cache.cache_key("ns", start="2026-01-01")
    assert k1 == k2
    k3 = utils_cache.cache_key("ns", code=" 000300 ")
    k4 = utils_cache.cache_key("ns", code="000300")
    assert k3 == k4


def test_cached_fetch_uses_cache(monkeypatch):
    calls = {"n": 0}

    def primary():
        calls["n"] += 1
        return [{"v": 1}]

    key_params = {"k": "unit-test-unique"}
    out1 = df._cached_fetch("index_daily", key_params, primary)
    out2 = df._cached_fetch("index_daily", key_params, primary)
    assert out1 == out2 == [{"v": 1}]
    assert calls["n"] == 1  # 第二次命中缓存


def test_cached_fetch_fallback_and_failure():
    def bad():
        raise RuntimeError("down")

    out = df._cached_fetch("zz_unique_ns", {"k": "fb"}, bad, lambda: [{"src": "fallback"}])
    assert out == [{"src": "fallback"}]
    with pytest.raises(df.DataUnavailable):
        df._cached_fetch("zz_unique_ns", {"k": "dead"}, bad)


def test_data_age_note():
    # demo模式不写缓存，手动预置后验证新鲜度标注
    params = {"code": "zz_age_test", "start": "", "end": ""}
    utils_cache.cache_set(utils_cache.cache_key("index_daily", **params), [{"v": 1}])
    meta = df.data_age_note("index_daily", params)
    assert meta and meta["age_minutes"] >= 0
    assert df.data_age_note("index_daily", {"code": "never", "start": "", "end": ""}) is None


def test_sample_files_complete():
    need = ["index_daily_000300", "index_valuation_000300", "etf_daily_510300",
            "etf_spot_all", "fund_list_all", "fund_nav_460300", "fund_fees_460300",
            "bond_yield_all", "index_spot_all", "index_cons_weight_000300"]
    for stem in need:
        assert (sample_dir() / f"{stem}.json").exists(), stem

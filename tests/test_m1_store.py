# -*- coding: utf-8 -*-
"""M1 SQLite历史库测试（运行时目录经conftest隔离）。"""
import knowledge_base_store as store


def _sample_bars():
    return [{"date": "2026-01-05", "open": 1.0, "high": 1.1, "low": 0.9,
             "close": 1.05, "volume": 100, "amount": 105},
            {"date": "2026-01-06", "open": 1.05, "high": 1.2, "low": 1.0,
             "close": 1.10, "volume": 120, "amount": 130}]


def test_init_and_stats():
    store.init_db()
    s = store.stats()
    assert set(s) >= {"index_daily", "etf_daily", "valuations", "etf_meta",
                      "analysis_runs", "plans", "watch_items", "watch_checks"}
    assert all(v == 0 for v in s.values())


def test_index_daily_upsert_idempotent():
    store.init_db()
    bars = _sample_bars()
    store.upsert_index_daily("000300", bars)
    store.upsert_index_daily("000300", bars)  # 幂等
    rows = store.get_index_daily("000300")
    assert len(rows) == 2
    assert rows[-1]["close"] == 1.10
    assert len(store.get_index_daily("000300", start="2026-01-06")) == 1
    assert store.get_index_daily("999999") == []


def test_etf_daily_with_nav():
    store.init_db()
    store.upsert_etf_daily("510300", [{"date": "2026-01-05", "close": 3.9, "nav": 3.85,
                                       "amount": 1e6}])
    rows = store.get_etf_daily("510300")
    assert rows[0]["nav"] == 3.85 and rows[0]["open"] is None


def test_valuations_roundtrip():
    store.init_db()
    store.save_valuations("000300", [
        {"date": "2026-01-05", "pe_ttm": 12.0, "pb": 1.3, "div_yield": 2.8},
        {"date": "2026-01-06", "pe_ttm": 12.1, "pb": 1.31, "div_yield": 2.7}])
    store.save_valuations("000300", [{"date": "2026-01-05", "pe_ttm": 12.0}])  # 覆盖幂等
    rows = store.get_valuations("000300")
    assert len(rows) == 2 and rows[0]["pe_ttm"] == 12.0


def test_etf_meta_snapshot():
    store.init_db()
    store.save_etf_meta({"code": "510300", "name": "沪深300ETF", "index_code": "000300",
                         "company": "华泰柏瑞", "mgmt_fee": 0.15, "custody_fee": 0.05,
                         "scale_yi": 950.0, "nav": 3.9, "premium_pct": 0.1, "as_of": "2026-09-04"})
    m = store.get_etf_meta("510300")
    assert m["scale_yi"] == 950.0 and m["updated_at"]
    assert store.get_etf_meta("000000") is None


def test_analysis_runs():
    store.init_db()
    rid = store.save_run("compare", {"codes": ["000300", "000905"]},
                         {"winner": "000300"}, output_path="/tmp/x.md", run_date="2026-09-04")
    runs = store.list_runs("compare")
    assert runs[0]["run_id"] == rid
    assert runs[0]["params"] == {"codes": ["000300", "000905"]}
    assert runs[0]["summary"]["winner"] == "000300"
    assert store.list_runs("nope") == []


def test_plan_lifecycle():
    store.init_db()
    plan = {"plan_id": "P001", "name": "核心卫星演示", "created_date": "2026-09-04",
            "risk_level": "balanced",
            "config": {"core": "000300"}, "holdings": [{"code": "510300", "weight": 0.6}]}
    store.save_plan(plan)
    got = store.get_plan("P001")
    assert got["config"]["core"] == "000300"
    assert len(got["holdings"]) == 1
    assert len(store.list_plans()) == 1
    store.update_plan_status("P001", "archived")
    assert store.get_plan("P001")["status"] == "archived"
    assert store.list_plans(status="active") == []
    assert store.get_plan("NOPE") is None


def test_watch_closed_loop():
    store.init_db()
    item_id = store.add_watch("P001", "510300", "etf", "沪深300ETF",
                              "2026-08-01", 3.80, note="方案收录")
    items = store.get_watch_items(status="open")
    assert items[0]["item_id"] == item_id

    # 未满最短持有期
    r1 = store.record_watch_check(item_id, "2026-08-03", 3.90)
    assert r1["verdict"].startswith("观察中")
    # 达标 +5.3%
    r2 = store.record_watch_check(item_id, "2026-08-20", 4.00, pass_threshold=5.0)
    assert r2["verdict"] == "达标" and r2["return_pct"] > 5
    store.close_watch(item_id, "closed")
    assert store.get_watch_items(status="open") == []
    assert store.record_watch_check(99999, "2026-08-20", 4.0)["verdict"] == "数据不足"


def test_purge_keeps_runs_and_plans(monkeypatch, tmp_path):
    # 独立数据库，避免统计到其他测试的缓存行
    monkeypatch.setenv("INDEX_ADVISOR_DB_PATH", str(tmp_path / "purge.db"))
    store.init_db()
    store.upsert_index_daily("000300", _sample_bars())
    store.save_run("t", {}, {})
    n = store.purge("2026-12-31")
    assert n == 2
    assert len(store.list_runs()) == 1

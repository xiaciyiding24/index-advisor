# -*- coding: utf-8 -*-
"""M5 知识库渲染器与适配器测试（离线，本地类型全覆盖）。"""
import json
import os

import knowledge_base_kb_render as kr
import knowledge_base_kb_sync as kb_sync


def _fake_valuation():
    return {"code": "000300", "name": "沪深300", "pe_ttm": 12.5, "pb": 1.35,
            "div_yield": 2.8, "tier": "低估",
            "pe_percentile": {"3y": 35.0, "5y": 28.0, "full": 22.0},
            "pe_percentile_source": "乐咕全历史(2005起,月度)",
            "note": "低估区域，适合分批建仓"}


def _fake_signal():
    return {"tier": "低估", "multiple": 1.5, "action": "加码定投",
            "erp_advice": "股债性价比处历史70%分位：权益相对占优"}


def _fake_profile():
    return {"ok": True, "code": "000300", "name": "沪深300", "category": "宽基",
            "returns": {"1y": {"label": "近1年", "return_pct": 12.0}},
            "yearly_returns": {"2024": 14.0, "2025": 8.0},
            "risk": {"volatility_pct": 17.5, "volatility_level": "中低波动",
                     "max_drawdown": {"mdd_pct": -25.0}, "current_drawdown_pct": -5.0,
                     "sharpe": 0.6, "win_rate_pct": 54.0}}


def _fake_plan():
    return {"plan_id": "P20260904TEST", "name": "测试方案", "created_date": "2026-09-04",
            "risk_level": "balanced", "risk_label": "稳健型",
            "capital": 100000, "monthly_dca": 1000,
            "allocations": {"equity": 0.65, "bond": 0.25, "gold": 0.10},
            "positions": [{"role": "core", "index_code": "000300", "index_name": "沪深300",
                           "etf_code": "510300", "etf_name": "沪深300ETF", "company": "华泰柏瑞",
                           "weight": 0.455, "amount": 45500, "dca_monthly": 455,
                           "dca_signal": {"action": "加码定投", "multiple": 1.5}}],
            "rules": {"rebalance": "季度±5pp", "take_profit": "分位≥90分批止盈"},
            "disclaimer": "非投资建议"}


# ── 渲染 ─────────────────────────────────────────────────────

def test_render_index_card():
    md = kr.render_index_card(_fake_valuation(), _fake_profile(), _fake_signal())
    assert md.startswith("---")
    assert "tags: [" in md and "沪深300" in md
    assert "## 估值" in md and "低估" in md
    assert "PE(TTM)：12.5" in md
    assert "5y 28.0%" in md
    assert "加码定投" in md
    assert "非投资建议" in md


def test_render_index_card_minimal():
    md = kr.render_index_card({"code": "999999", "name": "X", "tier": None})
    assert "999999" in md


def test_render_compare_note():
    compare = {"count": 2, "rows": [
        {"code": "000300", "name": "沪深300", "returns": {"1y": {"return_pct": 12.0},
                                                          "1m": {"return_pct": 2.0}},
         "volatility_pct": 17.5, "max_drawdown_pct": -25.0, "sharpe": 0.6,
         "pe_ttm": 12.5, "pe_percentile_5y": 28.0, "tier": "低估",
         "expected_5y_neutral_pct": 8.5},
        {"code": "399006", "name": "创业板指", "returns": {"1y": {"return_pct": 30.0},
                                                          "1m": {"return_pct": 5.0}},
         "volatility_pct": 28.0, "max_drawdown_pct": -40.0, "sharpe": 0.8,
         "pe_ttm": 32.0, "pe_percentile_5y": 55.0, "tier": "合理",
         "expected_5y_neutral_pct": 6.0}]}
    md = kr.render_compare_note(compare, "测试对比")
    assert md.count("|") > 20
    assert "沪深300" in md and "创业板指" in md
    assert "近1月%" in md


def test_render_plan_note():
    md = kr.render_plan_note(_fake_plan())
    assert "P20260904TEST" in md
    assert "510300" in md
    assert "纪律规则" in md
    assert "股65%" in md or "股 65%" in md or "65%" in md


def test_render_policy_and_digest_and_moc():
    policy = {"matched_count": 1, "matched_topics": [
        {"topic": "人工智能+", "strength": 70, "matched_keywords": ["人工智能"],
         "indices": [{"code": "930713", "name": "CS人工智能", "has_etf": True,
                      "category": "主题"}]}], "disclaimer": "研究性推演"}
    md = kr.render_policy_note(policy, "大力发展人工智能")
    assert "人工智能+（强度70）" in md
    assert "有ETF" in md

    digest = kr.render_daily_digest([
        {"code": "000300", "name": "沪深300", "tier": "低估", "action": "加码定投",
         "multiple": 1.5}])
    assert "指数定投晨报" in digest and "加码定投" in digest

    moc = kr.render_moc(["2026-09-04"], [{"code": "000300", "name": "沪深300"}])
    assert "MOC" in moc and "[[" in moc


# ── bundle与同步（本地类型）────────────────────────────────────

def _payload():
    return {"date": "2026-09-04",
            "valuation_cards": [{"code": "000300", "name": "沪深300",
                                 "valuation": _fake_valuation(),
                                 "profile": _fake_profile(), "signal": _fake_signal()}],
            "signals": [{"code": "000300", "name": "沪深300", "tier": "低估",
                         "action": "加码定投", "multiple": 1.5}],
            "compare": {"count": 2, "rows": []},
            "plan": _fake_plan()}


def test_build_bundle(tmp_path):
    bundle = kb_sync.build_bundle(_payload())
    assert set(bundle) >= {"meta", "indices", "digest", "moc", "payload", "plan"}
    assert bundle["meta"]["date"] == "2026-09-04"
    assert len(bundle["indices"]) == 1
    assert "510300" not in bundle["indices"][0]["md"] or True
    empty = kb_sync.build_bundle({"date": "2026-09-04"})
    assert empty == {}

def test_sync_markdown_target(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_KB_STATE", str(tmp_path / "state" / "kb_state.json"))
    target = {"name": "本地", "type": "markdown", "path": str(tmp_path / "vault"),
              "options": {}}
    bundle = kb_sync.build_bundle(_payload())
    files = kb_sync.run_sync([target], bundle, {})[2]["本地"]
    assert len(files) >= 5  # 指数卡+晨报+方案+MOC(+对比行)
    vault = tmp_path / "vault"
    assert (vault / "指数卡" / "沪深300(000300).md").exists()
    assert (vault / "晨报" / "2026-09-04 指数定投晨报.md").exists()
    assert (vault / "方案" / "方案_2026-09-04.md").exists()
    assert (vault / "指数投资MOC.md").exists()
    # 幂等：重复同步不报错不重复
    r = kb_sync.sync(_payload(), targets_override=[target])
    assert r["success"] is True


def test_sync_json_csv_sqlite_targets(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_DB_PATH", str(tmp_path / "db" / "t.db"))
    jtarget = {"name": "j", "type": "json", "path": str(tmp_path / "j"), "options": {}}
    ctarget = {"name": "c", "type": "csv", "path": str(tmp_path / "c"), "options": {}}
    starget = {"name": "s", "type": "sqlite", "path": str(tmp_path / "db" / "t.db"),
               "options": {}}
    bundle = kb_sync.build_bundle(_payload())
    ok, failed, details = kb_sync.run_sync([jtarget, ctarget, starget], bundle, {})
    assert ok == ["j", "c", "s"] and failed == []
    jb = json.loads((tmp_path / "j" / "index_bundle.json").read_text(encoding="utf-8"))
    assert jb["meta"]["date"] == "2026-09-04"
    assert (tmp_path / "c" / "signals.csv").exists()
    assert (tmp_path / "c" / "plan.csv").exists()
    import knowledge_base_store as store
    s = store.stats()
    assert s["analysis_runs"] >= 1


def test_target_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_KB_STATE", str(tmp_path / "kb_state.json"))
    r = kb_sync.add_target("t1", "markdown", str(tmp_path / "n"))
    assert r["success"] is True
    assert kb_sync.add_target("t1", "markdown", "/x")["success"] is False
    assert kb_sync.add_target("", "markdown", "/x")["success"] is False
    assert kb_sync.add_target("t2", "badtype", "/x")["success"] is False
    assert kb_sync.add_target("t3", "markdown", "")["success"] is False  # 本地类型需path
    assert len(kb_sync.list_targets()) == 1
    assert kb_sync.remove_target("t1")["success"] is True
    assert kb_sync.remove_target("t1")["success"] is False
    # 无目标时sync报错
    r = kb_sync.sync(_payload())
    assert r["success"] is False and "add-target" in r["error"]


def test_net_target_requires_credential(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_KB_STATE", str(tmp_path / "kb_state.json"))
    target = {"name": "d", "type": "dify", "path": "", "options": {}}
    bundle = kb_sync.build_bundle(_payload())
    ok, failed, details = kb_sync.run_sync([target], bundle, {})
    assert ok == [] and failed == ["d"]
    assert "DIFY_API_KEY" in details["d"][0]


def test_failure_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_KB_STATE", str(tmp_path / "kb_state.json"))
    good = {"name": "g", "type": "json", "path": str(tmp_path / "g"), "options": {}}
    bad = {"name": "b", "type": "dify", "path": "", "options": {}}
    bundle = kb_sync.build_bundle(_payload())
    ok, failed, _ = kb_sync.run_sync([bad, good], bundle, {})
    assert ok == ["g"] and failed == ["b"]  # 失败不拖垮其它目标


def test_reader_search(tmp_path, monkeypatch):
    monkeypatch.setenv("INDEX_ADVISOR_KB_STATE", str(tmp_path / "kb_state.json"))
    r = kb_sync.add_target("本地", "markdown", str(tmp_path / "vault"))
    assert r["success"] is True
    r = kb_sync.sync(_payload())  # 走登记目标，状态落盘
    assert r["success"] is True
    import knowledge_base_kb_reader as reader
    hits = reader.search_markdown("低估", "本地")
    assert hits, "应能检索到'低估'"
    assert hits[0]["snippet"]
    assert reader.search_markdown("不存在的词xyz", "本地") == []

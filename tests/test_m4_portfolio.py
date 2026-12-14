# -*- coding: utf-8 -*-
"""M4 方案生成测试。"""
import strat_portfolio as sp


def test_risk_profiles_config():
    assert sp.RISK_PROFILES["conservative"]["equity"] == 0.40
    assert sp.RISK_PROFILES["balanced"]["bond"] == 0.25
    assert sp.RISK_PROFILES["aggressive"]["equity"] == 0.85
    # 三档合计均为1
    for p in sp.RISK_PROFILES.values():
        assert abs(p["equity"] + p["bond"] + p["gold"] - 1.0) < 1e-9


def test_auto_satellites():
    sats = sp.auto_satellites(n=3)
    assert len(sats) == 3
    assert all(isinstance(s, str) for s in sats)


def test_build_plan_balanced():
    plan = sp.build_plan(risk_level="balanced", capital=100000, monthly=1000,
                         satellites=["399986", "399997"], save=False)
    assert plan["ok"] is True
    assert plan["plan_id"].startswith("P")
    assert plan["risk_label"] == "稳健型"
    roles = [p["role"] for p in plan["positions"]]
    assert roles.count("core") == 1
    assert roles.count("bond") == 1
    assert roles.count("gold") == 1
    assert roles.count("satellite") == 2
    # 权重与金额自洽
    total_w = sum(p["weight"] for p in plan["positions"])
    assert abs(total_w - 1.0) < 0.02
    total_amt = sum(p["amount"] for p in plan["positions"])
    assert 95000 < total_amt <= 100000
    # 核心选到具体ETF
    core_pos = [p for p in plan["positions"] if p["role"] == "core"][0]
    assert core_pos["etf_code"] == "510300"
    assert core_pos["dca_signal"]["multiple"] in (0.0, 0.5, 1.0, 1.5, 2.0)
    # 纪律规则齐全
    assert "再平衡" in plan["rules"]["rebalance"]
    assert "止盈" in plan["rules"]["take_profit"]
    assert "非投资建议" in plan["disclaimer"]


def test_build_plan_conservative_aggressive_weights():
    for level, eq in (("conservative", 0.40), ("aggressive", 0.85)):
        plan = sp.build_plan(risk_level=level, satellites=["399986"], save=False)
        eq_w = sum(p["weight"] for p in plan["positions"] if p["role"] in ("core", "satellite"))
        assert abs(eq_w - eq) < 0.02, level


def test_build_plan_satellite_cap():
    """单一卫星不超max权重（多卫星时被摊薄；单卫星被上限截断→总权重<1）。"""
    plan = sp.build_plan(risk_level="aggressive", satellites=["399986"], save=False)
    sat = [p for p in plan["positions"] if p["role"] == "satellite"][0]
    assert sat["weight"] <= 0.2 + 1e-9


def test_build_plan_deterministic_id():
    p1 = sp.build_plan(risk_level="balanced", capital=50000, satellites=["399986"], save=False)
    p2 = sp.build_plan(risk_level="balanced", capital=50000, satellites=["399986"], save=False)
    assert p1["plan_id"] == p2["plan_id"]


def test_build_plan_saved(monkeypatch, tmp_path):
    monkeypatch.setenv("INDEX_ADVISOR_DB_PATH", str(tmp_path / "plan.db"))
    plan = sp.build_plan(risk_level="balanced", satellites=["399986"], save=True)
    assert plan["saved"] is True
    import knowledge_base_store as store
    got = store.get_plan(plan["plan_id"])
    assert got and len(got["holdings"]) == len(plan["positions"])

# -*- coding: utf-8 -*-
"""M2 风险指标测试。"""
import quant_metrics as qm


def _mk_bars(closes, start="2025-01-01"):
    import datetime
    d = datetime.date(2025, 1, 1)
    out = []
    for c in closes:
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        out.append({"date": d.isoformat(), "close": c})
        d += datetime.timedelta(days=1)
    return out


def test_daily_returns():
    bars = _mk_bars([100, 110, 99])
    rets = qm.daily_returns(bars)
    assert abs(rets[0] - 0.10) < 1e-9
    assert abs(rets[1] - (-0.10)) < 1e-9


def test_volatility_zero_for_constant():
    bars = _mk_bars([100.0] * 30)
    assert qm.annualized_volatility(bars) == 0.0


def test_max_drawdown_dates():
    bars = _mk_bars([100, 120, 90, 95, 130, 60, 110])
    mdd = qm.max_drawdown(bars)
    assert abs(mdd["mdd_pct"] - (-53.85)) < 0.1  # 130→60
    assert mdd["peak_date"] < mdd["trough_date"]
    # 峰值是第5根(130)
    assert mdd["trough_date"] == bars[5]["date"]


def test_current_drawdown():
    bars = _mk_bars([100, 200, 150])
    assert qm.current_drawdown(bars) == -25.0


def test_sharpe_sortino_signs():
    up = _mk_bars([100 * (1.001 ** i) for i in range(300)])
    assert qm.sharpe_ratio(up, rf_annual=0.0) > 0
    down = _mk_bars([100 * (0.999 ** i) for i in range(300)])
    assert qm.sharpe_ratio(down, rf_annual=0.0) < 0
    assert qm.sortino_ratio(down, rf_annual=0.0) < 0


def test_calmar_and_win_rate():
    # 上升主趋势+偶发小回撤（calmar需要非零回撤）
    up = _mk_bars([100 * (1.0005 ** i) * (0.985 if i % 97 == 0 else 1.0)
                   for i in range(400)])
    assert qm.calmar_ratio(up) > 0
    wr = qm.win_rate(up)
    assert wr > 90


def test_var_cvar95():
    bars = _mk_bars([100 * (1 + ((-1) ** i) * 0.02) for i in range(300)])
    v = qm.var_cvar95(bars)
    assert v["var95_pct"] is not None
    assert v["cvar95_pct"] <= v["var95_pct"] <= 0  # 尾部全为负


def test_risk_profile_bundle():
    bars = _mk_bars([100 * (1.0004 ** i) + (i % 7) for i in range(400)])
    p = qm.risk_profile(bars)
    for k in ("volatility_pct", "max_drawdown", "sharpe", "sortino",
              "calmar", "win_rate_pct", "var95_pct"):
        assert k in p
    assert p["volatility_level"] in ("低波动", "中低波动", "中波动", "中高波动", "高波动")


def test_risk_grade():
    calm = _mk_bars([100 + i * 0.1 for i in range(400)])
    assert qm.risk_grade(calm) == "低风险"
    wild = _mk_bars([100 * (1 + ((-1) ** i) * 0.06) for i in range(400)])
    assert qm.risk_grade(wild) in ("高风险", "中高风险")


def test_demo_index_risk_profile_sane():
    import quant_returns as qr
    bars = qr.fetch_bars("399006")
    p = qm.risk_profile(bars)
    assert 0 < p["volatility_pct"] < 80
    assert -100 < p["max_drawdown"]["mdd_pct"] < 0

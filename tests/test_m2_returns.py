# -*- coding: utf-8 -*-
"""M2 收益率差距测试。"""
import quant_returns as qr


def _mk_bars(closes, start="2025-01-01"):
    """按交易日序列生成bars。"""
    import datetime
    d = datetime.date(2025, 1, 1)
    out = []
    for i, c in enumerate(closes):
        while d.weekday() >= 5:
            d += datetime.timedelta(days=1)
        out.append({"date": d.isoformat(), "close": c})
        d += datetime.timedelta(days=1)
    return out


def test_total_and_annualized():
    bars = _mk_bars([100, 110, 120])
    assert abs(qr.total_return(bars) - 20.0) < 1e-6
    bars2 = _mk_bars([100.0 * (1.1 ** (i / 252)) for i in range(253)])
    ann = qr.annualized_return(bars2)
    assert 9.0 < ann < 11.0  # ~10%年化


def test_returns_for_periods_known_values():
    bars = _mk_bars([100, 105, 110, 90, 95, 120, 130])
    out = qr.returns_for_periods(bars, periods=["1w", "all"])
    assert out["all"]["return_pct"] == 30.0
    # 1w=5根bar前 → close[1]=105 → 130/105-1
    assert abs(out["1w"]["return_pct"] - (130 / 105 - 1) * 100) < 0.01


def test_ytd_uses_calendar_year():
    bars = [{"date": "2024-12-20", "close": 100}, {"date": "2024-12-31", "close": 110},
            {"date": "2025-01-02", "close": 110}, {"date": "2025-06-30", "close": 121}]
    out = qr.returns_for_periods(bars, periods=["ytd"])
    assert out["ytd"]["return_pct"] == 10.0  # 以2025年内首日110为基


def test_gap_matrix_symmetry():
    m = qr.return_gap_matrix(["000300", "000905", "399006"], period="1m")
    assert len(m["gaps"]) == 3  # C(3,2)
    for key, gap in m["gaps"].items():
        a, b = key.split("|")
        rev = f"{b}|{a}"
        assert rev not in m["gaps"]  # 只存单向对
        ra = m["returns"][a]
        rb = m["returns"][b]
        assert abs((ra - rb) - gap) < 0.01


def test_rolling_spread_demo():
    r = qr.rolling_spread("000300", "000905", window=252)
    assert r["ok"] is True
    assert "zscore" in r and "current_spread_pct" in r
    assert isinstance(r["extreme"], bool)
    assert len(r["series_tail"]) == 60
    assert r["a_name"] == "沪深300" and r["b_name"] == "中证500"


def test_rolling_spread_insufficient():
    r = qr.rolling_spread("000300", "000905", window=2000)
    assert r["ok"] is False and "不足" in r["reason"]


def test_relative_strength_demo():
    r = qr.relative_strength("000300", "399006")
    assert r["ok"] is True
    assert r["trend"] in ("a走强", "b走强", "势均力敌")
    assert r["rs_now"] > 0


def test_interpret_spread_branches():
    t1 = qr._interpret_spread("000300", "000905", 15.0, 2.5)
    assert "极端" in t1
    t2 = qr._interpret_spread("000300", "000905", 3.0, 0.2)
    assert "接近历史均值" in t2
    t3 = qr._interpret_spread("000300", "000905", -8.0, -1.2)
    assert "落后" in t3

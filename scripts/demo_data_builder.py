# -*- coding: utf-8 -*-
"""demo离线数据构建器：确定性合成数据写入 sample/，供测试与断网演示。

python demo_data_builder.py            # 重建全部sample数据（seed固定可复现）
python demo_data_builder.py --quick    # 只生成2年，体积更小

合成口径：指数为GBM随机游走（年度漂移/波动按类别设定），估值围绕均值OU回归；
ETF日收益=指数日收益-费率拖累+跟踪噪声；联接基金净值=ETF净值收益-额外费用。
数据为合成数据，仅用于功能演示与离线测试，不代表真实行情。
"""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from utils_paths import sample_dir

YEARS_DEFAULT = 3

# code: (name, start, drift_annual, vol_annual, pe_mean, pe_vol, div_yield_base)
INDEX_CFG = [
    ("000300", "沪深300", 4800.0, 0.05, 0.18, 12.5, 1.8, 2.6),
    ("000905", "中证500", 6200.0, 0.06, 0.22, 22.0, 3.2, 1.2),
    ("399006", "创业板指", 2900.0, 0.06, 0.28, 32.0, 5.0, 0.6),
    ("000016", "上证50", 3100.0, 0.04, 0.16, 10.5, 1.2, 3.2),
    ("000852", "中证1000", 6800.0, 0.07, 0.26, 30.0, 4.5, 1.0),
    ("399986", "中证银行", 6200.0, 0.03, 0.15, 5.8, 0.6, 5.2),
    ("399987", "中证酒", 8500.0, 0.03, 0.22, 26.0, 3.5, 1.8),
    ("399997", "中证白酒", 16000.0, 0.02, 0.24, 28.0, 4.0, 1.5),
]

# code: (index, name, company, mgmt, cust, scale_yi, te_annual, inception)
ETF_CFG = [
    ("510300", "000300", "沪深300ETF华泰柏瑞", "华泰柏瑞", 0.15, 0.05, 950.0, 0.012, "2012-05-04"),
    ("510310", "000300", "沪深300ETF易方达", "易方达", 0.15, 0.05, 560.0, 0.010, "2013-03-06"),
    ("159919", "000300", "沪深300ETF嘉实", "嘉实", 0.15, 0.05, 360.0, 0.012, "2012-05-07"),
    ("510330", "000300", "沪深300ETF华夏", "华夏", 0.15, 0.05, 300.0, 0.011, "2012-05-04"),
    ("159915", "399006", "创业板ETF易方达", "易方达", 0.15, 0.05, 450.0, 0.015, "2011-09-20"),
    ("159952", "399006", "创业板ETF广发", "广发", 0.15, 0.05, 120.0, 0.016, "2017-04-25"),
    ("512100", "000852", "中证1000ETF南方", "南方", 0.15, 0.05, 250.0, 0.018, "2016-08-24"),
    ("512500", "000905", "中证500ETF华夏", "华夏", 0.15, 0.05, 80.0, 0.016, "2013-03-06"),
    ("510050", "000016", "上证50ETF华夏", "华夏", 0.30, 0.05, 600.0, 0.010, "2004-12-30"),
    ("512800", "399986", "银行ETF华宝", "华宝", 0.30, 0.05, 200.0, 0.012, "2017-07-20"),
    ("512690", "399987", "酒ETF鹏华", "鹏华", 0.50, 0.10, 180.0, 0.015, "2018-04-12"),
]

# 场外联接/指数基金: code, name, target_etf, type, company, extra_mgmt(相对ETF多出的费用)
FEEDER_CFG = [
    ("460300", "华泰柏瑞沪深300ETF联接A", "510300", "联接基金", "华泰柏瑞", 0.35),
    ("007339", "华泰柏瑞沪深300ETF联接C", "510300", "联接基金", "华泰柏瑞", 0.35),
    ("110020", "易方达沪深300ETF联接A", "510310", "联接基金", "易方达", 0.35),
    ("110026", "易方达创业板ETF联接A", "159915", "联接基金", "易方达", 0.35),
    ("161725", "招商中证白酒指数A", "512690", "指数基金", "招商", 0.30),
]

# 联接费率: code -> {mgmt, custody, sales_service, purchase_max} (%/年)
FEEDER_FEES = {
    "460300": {"mgmt": 0.50, "custody": 0.10, "sales_service": 0.0, "purchase_max": 1.20},
    "007339": {"mgmt": 0.50, "custody": 0.10, "sales_service": 0.40, "purchase_max": 0.0},
    "110020": {"mgmt": 0.50, "custody": 0.10, "sales_service": 0.0, "purchase_max": 1.20},
    "110026": {"mgmt": 0.50, "custody": 0.10, "sales_service": 0.0, "purchase_max": 1.20},
    "161725": {"mgmt": 0.80, "custody": 0.15, "sales_service": 0.0, "purchase_max": 1.00},
}

# (code, name, roe, net_profit_growth, revenue_growth) — 演示用基本面画像
STOCKS = [
    ("600519", "贵州茅台", 34.0, 15.0, 18.0), ("300750", "宁德时代", 22.0, 30.0, 35.0),
    ("601318", "中国平安", 13.0, 8.0, 6.0), ("600036", "招商银行", 16.0, 7.0, 4.0),
    ("600900", "长江电力", 15.0, 12.0, 10.0), ("000333", "美的集团", 22.0, 10.0, 6.0),
    ("601012", "隆基绿能", 5.0, -30.0, -20.0), ("601166", "兴业银行", 11.0, 4.0, 2.0),
    ("300059", "东方财富", 12.0, 15.0, 10.0), ("000858", "五粮液", 24.0, 12.0, 11.0),
    ("601899", "紫金矿业", 20.0, 25.0, 18.0), ("600276", "恒瑞医药", 16.0, 20.0, 15.0),
    ("600030", "中信证券", 9.0, 10.0, 8.0), ("000725", "京东方A", 4.0, 100.0, 15.0),
    ("601288", "农业银行", 11.0, 5.0, 3.0), ("601398", "工商银行", 11.0, 4.0, 2.0),
    ("601988", "中国银行", 10.0, 3.0, 2.0), ("600028", "中国石化", 9.0, 8.0, 5.0),
    ("601857", "中国石油", 11.0, 10.0, 6.0), ("600309", "万华化学", 16.0, 5.0, 10.0),
    ("603288", "海天味业", 20.0, 8.0, 5.0), ("600887", "伊利股份", 18.0, 8.0, 8.0),
    ("000651", "格力电器", 24.0, 8.0, 4.0), ("002415", "海康威视", 15.0, 5.0, 6.0),
    ("601888", "中国中免", 12.0, -20.0, -5.0), ("688981", "中芯国际", 5.0, 20.0, 25.0),
    ("600585", "海螺水泥", 8.0, -10.0, -5.0), ("601668", "中国建筑", 10.0, 3.0, 5.0),
    ("600048", "保利发展", 9.0, -15.0, -10.0), ("601088", "中国神华", 14.0, 10.0, 5.0),
    ("600941", "中国移动", 10.0, 6.0, 5.0), ("601728", "中国电信", 8.0, 8.0, 7.0),
    ("002594", "比亚迪", 18.0, 25.0, 30.0), ("300760", "迈瑞医疗", 28.0, 18.0, 15.0),
    ("601628", "中国人寿", 12.0, 9.0, 7.0), ("601601", "中国太保", 11.0, 6.0, 5.0),
    ("600016", "民生银行", 9.0, 2.0, 1.0), ("600000", "浦发银行", 9.0, 2.0, 1.0),
    ("601766", "中国中车", 8.0, 4.0, 4.0), ("601390", "中国中铁", 9.0, 5.0, 5.0),
    ("600690", "海尔智家", 17.0, 12.0, 8.0), ("603259", "药明康德", 18.0, 12.0, 14.0),
    ("002714", "牧原股份", 12.0, 40.0, 20.0), ("600809", "山西汾酒", 30.0, 18.0, 17.0),
    ("000568", "泸州老窖", 28.0, 16.0, 14.0), ("601127", "赛力斯", 10.0, 60.0, 80.0),
    ("300308", "中际旭创", 18.0, 45.0, 40.0), ("002371", "北方华创", 15.0, 35.0, 30.0),
    ("600745", "闻泰科技", 6.0, 10.0, 12.0), ("603501", "韦尔股份", 10.0, 25.0, 20.0),
]

# 指数成分权重演示数据（前N大，权重递减）
CONS_000300 = [s[0] for s in STOCKS[:50]]
CONS_399006 = ["300750", "300059", "300760", "300274", "300124", "300896", "300033",
               "300308", "300015", "300759", "300122", "300347", "300628", "300498",
               "300661", "300999", "300012", "300454", "300676", "300735"]


def _rng(code: str) -> np.random.Generator:
    h = int(hashlib.md5(code.encode()).hexdigest()[:8], 16)
    return np.random.default_rng(42 + h % 100000)


def _dates(years: int) -> pd.DatetimeIndex:
    end = date.today()
    start = end - pd.DateOffset(years=years)
    return pd.bdate_range(start, end)


def _index_paths(years: int) -> dict:
    """生成指数日线+估值序列（OU回归PE、PB/股息率与PE联动）。"""
    out = {}
    for code, name, start_px, drift, vol, pe_mean, pe_vol, dy_base in INDEX_CFG:
        rng = _rng(code)
        days = _dates(years)
        n = len(days)
        ret = rng.normal(drift / 252, vol / np.sqrt(252), n)
        close = start_px * np.exp(np.cumsum(ret))
        close[0] = start_px
        open_ = close * (1 + rng.normal(0, 0.004, n))
        high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.005, n)))
        low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.005, n)))
        amount = close * rng.uniform(0.6, 1.6, n) * 1e5
        bars = [[d.strftime("%Y-%m-%d"), round(o, 2), round(h, 2), round(l, 2),
                 round(c, 2), int(v), round(a, 0)]
                for d, o, h, l, c, v, a in
                zip(days, open_, high, low, close, rng.integers(1e6, 5e6, n), amount)]

        # 估值：OU过程回归pe_mean；PB≈PE/15；股息率与PE反比
        pe = np.zeros(n)
        pe[0] = pe_mean
        shock = rng.normal(0, pe_vol / np.sqrt(252), n)
        kappa = 0.003
        for i in range(1, n):
            pe[i] = pe[i - 1] + kappa * (pe_mean - pe[i - 1]) + shock[i]
        pe = np.clip(pe, pe_mean * 0.5, pe_mean * 2.0)
        val_rows = [[d.strftime("%Y-%m-%d"), round(p, 2), round(p / 15.0, 3),
                     round(dy_base * pe_mean / p, 3)]
                    for d, p in zip(days, pe)]
        out[code] = {"name": name, "bars": bars, "val_rows": val_rows}
    return out


def _etf_bars(index_bars: list, te: float, fee_annual: float, rng):
    """ETF日线 [date, close, amount, nav]。

    口径：跟踪误差体现在净值对指数的偏离（nav_ret含噪声）；场内价≈净值±小幅
    均值回归溢价（OU过程，±0.3%内），避免溢价随机游走漂移出不合理值。
    """
    n = len(index_bars)
    idx_ret = [index_bars[i][4] / index_bars[i - 1][4] - 1 if i else 0.0
               for i in range(n)]
    drag = fee_annual / 100 / 252
    noise = rng.normal(0, te / np.sqrt(252), n)
    nav_ret = [r - drag + nz for r, nz in zip(idx_ret, noise)]
    nv, prem = 1.0, 0.0
    rows = []
    for i, bar in enumerate(index_bars):
        nv *= (1 + nav_ret[i])
        prem = 0.95 * prem + rng.normal(0, 0.0012)
        prem = max(-0.015, min(0.015, prem))
        nav = round(nv * 3.0, 4)  # 纯净值累积，不再乘指数价位（避免指数收益重复计入）
        close = round(nav * (1 + prem), 3)
        rows.append([bar[0], close, round(close * 1e5, 0), nav])
    return rows


def build(years: int = YEARS_DEFAULT):
    sd = sample_dir()
    sd.mkdir(parents=True, exist_ok=True)
    data = _index_paths(years)

    # 指数日线 + 估值
    for code, d in data.items():
        _dump(sd / f"index_daily_{code}.json", {"code": code, "name": d["name"], "bars": d["bars"]})
        _dump(sd / f"index_valuation_{code}.json", {"code": code, "rows": d["val_rows"]})
    print(f"index_daily/valuation × {len(data)}")

    # ETF日线
    for code, idx, name, comp, mgmt, cust, scale, te, incep in ETF_CFG:
        rng = _rng("etf" + code)
        bars = _etf_bars(data[idx]["bars"], te, mgmt + cust, rng)
        _dump(sd / f"etf_daily_{code}.json", {"code": code, "name": name,
                                              "index_code": idx, "bars": bars})
    print(f"etf_daily × {len(ETF_CFG)}")

    # ETF实时快照
    rows = []
    for code, idx, name, comp, mgmt, cust, scale, te, incep in ETF_CFG:
        bars = json.loads((sd / f"etf_daily_{code}.json").read_text(encoding="utf-8"))["bars"]
        last = bars[-1]
        nav = last[3]
        price = last[1]
        premium = round((price / nav - 1) * 100, 3)
        rows.append({"code": code, "name": name, "price": price, "iopv": round(nav, 4),
                     "premium_pct": premium, "amount_wan": round(last[2] / 1e4, 1),
                     "scale_yi": scale, "change_pct": round((last[1] / bars[-2][1] - 1) * 100, 2)})
    _dump(sd / "etf_spot_all.json", {"rows": rows})

    # 指数实时快照
    spot = {}
    for code, d in data.items():
        bars = d["bars"]
        spot[code] = {"code": code, "name": d["name"], "price": bars[-1][4],
                      "change_pct": round((bars[-1][4] / bars[-2][4] - 1) * 100, 2)}
    _dump(sd / "index_spot_all.json", spot)

    # 成分权重
    for idx_code, members in (("000300", CONS_000300), ("399006", CONS_399006)):
        w = np.linspace(4.0, 0.55, len(members))
        as_of = data[idx_code]["bars"][-1][0]
        rows_w = [{"code": c, "name": next((s[1] for s in STOCKS if s[0] == c), f"股{c}"),
                   "weight": round(float(x), 3)} for c, x in zip(members, w)]
        _dump(sd / f"index_cons_weight_{idx_code}.json",
              {"index_code": idx_code, "as_of": as_of, "rows": rows_w})
    print("cons_weight × 2")

    # 成份股基本面
    for code, name, roe, npg, revg in STOCKS:
        _dump(sd / f"stock_fundamental_{code}.json",
              {"code": code, "name": name, "roe": roe, "net_profit_growth": npg,
               "revenue_growth": revg, "report_date": f"{date.today().year - 1}-12-31"})
    print(f"stock_fundamental × {len(STOCKS)}")

    # 场外基金名录（含联接）+ 联接净值/费率
    fund_rows = []
    for code, name, etf, ftype, comp, extra in FEEDER_CFG:
        fund_rows.append({"code": code, "name": name, "type": ftype, "company": comp})
    extra_known = [("000198", "华夏恒生ETF联接A", "QDII", "华夏"),
                   ("320017", "诺安成长混合", "混合型", "诺安")]
    for c, n, t, co in extra_known:
        fund_rows.append({"code": c, "name": n, "type": t, "company": co})
    _dump(sd / "fund_list_all.json", {"rows": fund_rows})

    etf_bars_cache = {c: json.loads((sd / f"etf_daily_{c}.json").read_text(encoding="utf-8"))["bars"]
                      for c in {f[2] for f in FEEDER_CFG}}
    for code, name, etf, ftype, comp, extra in FEEDER_CFG:
        etf_rows = etf_bars_cache[etf]
        rows_nav, nv = [], 1.0
        for i, bar in enumerate(etf_rows):
            r = bar[3] / etf_rows[i - 1][3] - 1 if i else 0.0
            nv *= (1 + r - extra / 100 / 252)
            rows_nav.append({"date": bar[0], "nav": round(nv, 4),
                             "acc_nav": round(nv, 4), "pct": round(r * 100, 3)})
        _dump(sd / f"fund_nav_{code}.json", {"code": code, "name": name, "rows": rows_nav})
        _dump(sd / f"fund_fees_{code}.json", FEEDER_FEES[code])
    print(f"fund_nav/fees × {len(FEEDER_CFG)}")

    # 10年国债收益率
    rng = _rng("bond10y")
    days = _dates(years)
    y = 2.6 + np.cumsum(rng.normal(0, 0.02, len(days)))
    y = np.clip(y, 1.5, 4.5)
    _dump(sd / "bond_yield_all.json",
          {"rows": [{"date": d.strftime("%Y-%m-%d"), "y10": round(float(v), 3)}
                    for d, v in zip(days, y)]})

    # 乐咕式月度PE/PB全历史 + 蛋卷估值快照（demo口径：从日频估值月末采样）
    pe_hist, pb_hist, dj = {}, {}, {}
    for code, d in data.items():
        val = d["val_rows"]
        seen, pe_rows, pb_rows = set(), [], []
        for row in val:  # 每月取首个交易日样本
            month = row[0][:7]
            if month in seen:
                continue
            seen.add(month)
            pe_rows.append({"date": row[0], "pe_ttm": row[1], "pe_static": round(row[1] * 0.85, 2),
                            "pe_ttm_median": round(row[1] * 0.92, 2)})
            pb_rows.append({"date": row[0], "pb": row[2], "pb_median": round(row[2] * 0.95, 3)})
        pe_hist[code] = pe_rows
        pb_hist[code] = pb_rows
        _dump(sd / f"index_pe_history_{code}.json", {"code": code, "rows": pe_rows})
        _dump(sd / f"index_pb_history_{code}.json", {"code": code, "rows": pb_rows})
        # 蛋卷式分位：末日值在全历史中的排名
        pes = [r["pe_ttm"] for r in pe_rows]
        last_pe = pes[-1]
        pct = sum(1 for p in pes if p < last_pe) / len(pes)
        eva = "low" if pct < 0.3 else ("high" if pct > 0.7 else "normal")
        name = next(c[1] for c in INDEX_CFG if c[0] == code)
        dj[code] = {"code": code, "name": name, "pe": last_pe,
                    "pb": pb_rows[-1]["pb"], "pe_percentile": round(pct, 4),
                    "pb_percentile": round(pct * 0.95, 4), "roe": 12.0,
                    "div_yield": val[-1][3], "eva_type": eva}
    _dump(sd / "danjuan_all.json", {"rows": dj})
    print("pe/pb_history × 7, danjuan × 7")
    total = sum(f.stat().st_size for f in sd.glob("*.json"))
    print(f"sample/ 共 {len(list(sd.glob('*.json')))} 个文件, {total/1024:.0f} KB")


def _dump(path: Path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="2年数据（更小体积）")
    args = ap.parse_args()
    build(2 if args.quick else YEARS_DEFAULT)

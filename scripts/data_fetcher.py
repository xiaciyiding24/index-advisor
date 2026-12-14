# -*- coding: utf-8 -*-
"""取数引擎：akshare 主源 + 东财push2直连兜底 + demo离线三通道。

统一出口（返回plain list/dict，全部带date: 'YYYY-MM-DD'）：
  fetch_index_daily / fetch_index_realtime / fetch_index_valuation
  fetch_index_cons_weight / fetch_stock_fundamental
  fetch_etf_daily / fetch_etf_nav / fetch_etf_spot
  fetch_fund_nav / fetch_fund_list / fetch_fund_fees / fetch_bond_yield_10y

韧性：磁盘缓存(TTL) → 线程硬超时 → 重试 → 备源降级；全部失败抛DataUnavailable。
后端：INDEX_ADVISOR_BACKEND=akshare|demo（demo读sample/离线数据，测试与断网可用）。
"""
import json
import re
from datetime import date, datetime, timedelta

import requests

import data_catalog
import utils_cache
from utils_config import get, resolve_backend
from utils_net import robust_call
from utils_paths import sample_dir


class DataUnavailable(Exception):
    pass


def _timeout() -> float:
    return float(get("data_source.timeout_seconds", 30))


def _retries() -> int:
    return int(get("data_source.max_retries", 3))


def _delay() -> float:
    return float(get("data_source.retry_base_delay", 1.0))


def _ttls() -> dict:
    return get("data_source.cache_ttl_minutes", {}) or {}


def _today() -> str:
    """东八区日期：宿主机非中国时区时 date.today() 会偏一天。"""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    except Exception:
        return date.today().isoformat()


def _sort_by_date(rows: list) -> list:
    """按日期升序归一：akshare各接口排序不一致（中证官方最新在前、净值最新在后）。"""
    return sorted(rows, key=lambda r: r.get("date") or "")


def _slice_rows(rows: list, start: str = None, end: str = None) -> list:
    if not rows:
        return []
    if start:
        rows = [r for r in rows if r["date"] >= start]
    if end:
        rows = [r for r in rows if r["date"] <= end]
    return rows


# ══════════════════════════ demo 离线通道 ══════════════════════════

def _demo_read(prefix: str, code: str):
    p = sample_dir() / f"{prefix}_{code}.json"
    if not p.exists():
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _demo_index_daily(code, start, end):
    doc = _demo_read("index_daily", code)
    if doc is None:
        raise DataUnavailable(f"demo数据缺少指数日线 sample/index_daily_{code}.json")
    return _slice_rows([dict(zip(("date", "open", "high", "low", "close", "volume", "amount"), b))
                        for b in doc["bars"]], start, end)


def _demo_etf_daily(code, start, end):
    doc = _demo_read("etf_daily", code)
    if doc is None:
        raise DataUnavailable(f"demo数据缺少ETF日线 sample/etf_daily_{code}.json")
    rows = [dict(zip(("date", "close", "amount", "nav"), b)) for b in doc["bars"]]
    return _slice_rows(rows, start, end)


# ══════════════════════════ akshare 通道 ══════════════════════════

def _ak():
    import akshare as ak  # 惰性导入，demo模式不依赖
    return ak


def _df_dicts(df) -> list:
    if df is None or len(df) == 0:
        return []
    out = []
    for _, row in df.iterrows():
        d = {}
        for col in df.columns:
            v = row[col]
            if hasattr(v, "isoformat"):
                v = str(v)[:10]
            elif v is not None and not isinstance(v, (int, float, str, bool)):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    v = str(v)
            d[str(col)] = v
        out.append(d)
    return out


def _num(v):
    try:
        if v is None or v == "":
            return None
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f or f in (float("inf"), float("-inf")) else f


def _ak_index_daily(code, start, end):
    ak = _ak()
    df = ak.index_zh_a_hist(symbol=code, period="daily",
                            start_date=(start or "19900101").replace("-", ""),
                            end_date=(end or _today()).replace("-", ""))
    rows = []
    for _, r in df.iterrows():
        rows.append({"date": str(r.get("日期"))[:10], "open": _num(r.get("开盘")),
                     "high": _num(r.get("最高")), "low": _num(r.get("最低")),
                     "close": _num(r.get("收盘")), "volume": _num(r.get("成交量")),
                     "amount": _num(r.get("成交额"))})
    return [r for r in rows if r["date"]]


def _ak_etf_daily(code, start, end):
    ak = _ak()
    df = ak.fund_etf_hist_em(symbol=code, period="daily",
                             start_date=(start or "19900101").replace("-", ""),
                             end_date=(end or _today()).replace("-", ""), adjust="")
    rows = []
    for _, r in df.iterrows():
        rows.append({"date": str(r.get("日期"))[:10], "open": _num(r.get("开盘")),
                     "high": _num(r.get("最高")), "low": _num(r.get("最低")),
                     "close": _num(r.get("收盘")), "volume": _num(r.get("成交量")),
                     "amount": _num(r.get("成交额")), "nav": None})
    return [r for r in rows if r["date"]]


def _ak_etf_nav(code, start, end):
    ak = _ak()
    df = ak.fund_etf_fund_info_em(fund=code,
                                  start_date=(start or "19900101").replace("-", ""),
                                  end_date=(end or _today()).replace("-", ""))
    return _sort_by_date(
        [{"date": str(r.get("净值日期"))[:10], "nav": _num(r.get("单位净值")),
          "acc_nav": _num(r.get("累计净值")),
          "pct": _num(str(r.get("日增长率")).replace("%", ""))}
         for _, r in df.iterrows() if r.get("净值日期") is not None])


def _ak_index_valuation(code):
    ak = _ak()
    df = ak.stock_zh_index_value_csindex(symbol=code)
    cols = {str(c): c for c in df.columns}
    pe_ttm_col = next((c for name, c in cols.items() if "市盈率2" in name), None)
    pe_static_col = next((c for name, c in cols.items() if "市盈率1" in name), None)
    dy_col = next((c for name, c in cols.items() if "股息率1" in name), None)
    date_col = next((c for name, c in cols.items() if "日期" in name), df.columns[0])
    rows = []
    for _, r in df.iterrows():
        rows.append({"date": str(r[date_col])[:10], "pe_ttm": _num(r[pe_ttm_col]) if pe_ttm_col else None,
                     "pe_static": _num(r[pe_static_col]) if pe_static_col else None,
                     "pb": None, "div_yield": _num(r[dy_col]) if dy_col else None})
    return _sort_by_date(rows)


def _ak_index_cons_weight(code):
    ak = _ak()
    df = ak.index_stock_cons_weight_csindex(symbol=code)
    cols = {str(c): c for c in df.columns}
    code_col = next((c for name, c in cols.items() if "成分券代码" in name or "股票代码" in name), None)
    name_col = next((c for name, c in cols.items() if "成分券名称" in name or "股票名称" in name), None)
    w_col = next((c for name, c in cols.items() if "权重" in name), None)
    date_col = next((c for name, c in cols.items() if "日期" in name), None)
    rows, as_of = [], None
    for _, r in df.iterrows():
        rows.append({"code": str(r[code_col]).zfill(6) if code_col else "",
                     "name": str(r[name_col]) if name_col else "",
                     "weight": _num(r[w_col]) if w_col else None})
        if date_col and r[date_col] is not None:
            as_of = str(r[date_col])[:10]
    return {"index_code": code, "as_of": as_of, "rows": rows}


def _ak_stock_fundamental(code):
    ak = _ak()
    year = date.today().year - 1
    df = ak.stock_financial_analysis_indicator(symbol=code, start_year=str(year))
    if df is None or len(df) == 0:
        return {}
    cols = {str(c): c for c in df.columns}
    roe_col = next((c for name, c in cols.items() if "净资产收益率" in name and "加权" in name),
                   next((c for name, c in cols.items() if "净资产收益率" in name), None))
    np_col = next((c for name, c in cols.items() if "净利润增长率" in name), None)
    rev_col = next((c for name, c in cols.items() if "主营业务收入增长率" in name
                    or "营业收入增长率" in name), None)
    last = df.iloc[-1]
    return {"code": code,
            "roe": _num(last[roe_col]) if roe_col else None,
            "net_profit_growth": _num(last[np_col]) if np_col else None,
            "revenue_growth": _num(last[rev_col]) if rev_col else None,
            "report_date": str(last.get("日期", ""))[:10] if "日期" in cols else ""}


def _ak_etf_spot():
    ak = _ak()
    df = ak.fund_etf_spot_em()
    rows = []
    for _, r in df.iterrows():
        price, iopv = _num(r.get("最新价")), _num(r.get("IOPV实时估值"))
        premium = None
        if price and iopv:
            premium = round((price / iopv - 1) * 100, 3)
        rows.append({"code": str(r.get("代码", "")).zfill(6), "name": str(r.get("名称", "")),
                     "price": price, "iopv": iopv, "premium_pct": premium,
                     "amount_wan": round(_num(r.get("成交额")) / 1e4, 1)
                     if _num(r.get("成交额")) is not None else None,
                     "scale_yi": round(_num(r.get("总市值")) / 1e8, 2)
                     if _num(r.get("总市值")) is not None else None,
                     "change_pct": _num(r.get("涨跌幅"))})
    return rows


def _ak_index_spot(codes):
    ak = _ak()
    df = ak.stock_zh_index_spot_em(symbol="沪深重要指数")
    by_code = {}
    for _, r in df.iterrows():
        by_code[str(r.get("代码", ""))] = {
            "code": str(r.get("代码", "")), "name": str(r.get("名称", "")),
            "price": _num(r.get("最新价")), "change_pct": _num(r.get("涨跌幅"))}
    missing = [c for c in codes if c not in by_code]
    if missing:
        df2 = ak.stock_zh_index_spot_em(symbol="上证系列指数")
        for _, r in df2.iterrows():
            by_code.setdefault(str(r.get("代码", "")),
                               {"code": str(r.get("代码", "")), "name": str(r.get("名称", "")),
                                "price": _num(r.get("最新价")), "change_pct": _num(r.get("涨跌幅"))})
    return {c: by_code.get(c) for c in codes if by_code.get(c)}


def _ak_fund_nav(code):
    ak = _ak()
    df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
    return _sort_by_date(
        [{"date": str(r.get("净值日期"))[:10], "nav": _num(r.get("单位净值")),
          "acc_nav": _num(r.get("累计净值")), "pct": _num(r.get("日增长率"))}
         for _, r in df.iterrows() if r.get("净值日期") is not None])


def _ak_fund_list():
    ak = _ak()
    df = ak.fund_name_em()
    return [{"code": str(r.get("基金代码", "")).zfill(6), "name": str(r.get("基金简称", "")),
             "type": str(r.get("基金类型", "")), "company": str(r.get("基金公司", ""))}
            for _, r in df.iterrows()]


def _ak_bond_yield():
    ak = _ak()
    df = ak.bond_zh_us_rate(start_date=(date.today() - timedelta(days=365 * 5)).strftime("%Y%m%d"))
    cn_col = next((c for c in df.columns if "中国国债收益率10年" in str(c)), None)
    if cn_col is None:
        return []
    return _sort_by_date(
        [{"date": str(r[df.columns[0]])[:10], "y10": _num(r[cn_col])}
         for _, r in df.iterrows()])


# ── 估值历史（乐咕月度全历史，仅主流宽基）与蛋卷快照（行业主题兜底）──

_LG_NAME_MAP = {
    "000016": "上证50", "000300": "沪深300", "000009": "上证380",
    "399673": "创业板50", "000905": "中证500", "000010": "上证180",
    "399324": "深证红利", "399330": "深证100", "000852": "中证1000",
    "000015": "上证红利", "000903": "中证100", "000906": "中证800",
}


def lg_supported(code: str):
    """乐咕全历史估值支持的指数 → 中文名；不支持返回None。"""
    return _LG_NAME_MAP.get(data_catalog.normalize_code(code))


def _ak_index_pe_history(code):
    ak = _ak()
    df = ak.stock_index_pe_lg(symbol=_LG_NAME_MAP[code])
    return _sort_by_date(
        [{"date": str(r.get("日期"))[:10],
          "pe_ttm": _num(r.get("滚动市盈率")), "pe_static": _num(r.get("静态市盈率")),
          "pe_ttm_median": _num(r.get("滚动市盈率中位数"))}
         for _, r in df.iterrows() if r.get("日期") is not None])


def _ak_index_pb_history(code):
    ak = _ak()
    df = ak.stock_index_pb_lg(symbol=_LG_NAME_MAP[code])
    return _sort_by_date(
        [{"date": str(r.get("日期"))[:10], "pb": _num(r.get("市净率")),
          "pb_median": _num(r.get("市净率中位数"))}
         for _, r in df.iterrows() if r.get("日期") is not None])


def _normalize_dj_code(raw: str) -> str:
    c = str(raw or "")
    for prefix in ("SH", "SZ", "CSI"):
        if c.startswith(prefix):
            c = c[len(prefix):]
            break
    return c


def _danjuan_valuation():
    url = "https://danjuanfunds.com/djapi/index_eva/dj"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=_timeout())
    resp.raise_for_status()
    items = (resp.json().get("data") or {}).get("items") or []
    out = {}
    for it in items:
        roe, dy = _num(it.get("roe")), _num(it.get("yeild"))
        # 蛋卷 roe/yeild 为小数口径（0.12=12%），归一为百分数与官方PE口径一致
        out[_normalize_dj_code(it.get("index_code"))] = {
            "code": _normalize_dj_code(it.get("index_code")), "name": it.get("name", ""),
            "pe": _num(it.get("pe")), "pb": _num(it.get("pb")),
            "pe_percentile": _num(it.get("pe_percentile")),   # 0-1
            "pb_percentile": _num(it.get("pb_percentile")),
            "roe": round(roe * 100, 2) if roe is not None else None,
            "div_yield": round(dy * 100, 2) if dy is not None else None,
            "eva_type": it.get("eva_type", ""), "ts": it.get("ts")}
    return out


# ══════════════════════════ 东财直连兜底 ══════════════════════════

_EM_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
               "Referer": "https://quote.eastmoney.com/"}


def _em_kline(secid: str, klt: int = 101, fqt: int = 1, beg: str = "19900101",
              end: str = "20500101") -> list:
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    params = {"fields1": "f1,f2,f3,f4,f5,f6", "fields2": "f51,f52,f53,f54,f55,f56,f57",
              "ut": "7eea2edcaed734bea9c332c59c17d209", "klt": klt, "fqt": fqt,
              "secid": secid, "beg": beg, "end": end}
    resp = requests.get(url, params=params, headers=_EM_HEADERS, timeout=_timeout())
    resp.raise_for_status()
    klines = (resp.json().get("data") or {}).get("klines") or []
    rows = []
    for line in klines:
        p = line.split(",")
        if len(p) < 7:
            continue
        rows.append({"date": p[0], "open": _num(p[1]), "close": _num(p[2]),
                     "high": _num(p[3]), "low": _num(p[4]),
                     "volume": _num(p[5]), "amount": _num(p[6]), "nav": None})
    return rows


def _em_index_daily(code, start, end):
    return _em_kline(data_catalog.secid(code), beg=(start or "19900101").replace("-", ""),
                     end=(end or _today()).replace("-", ""))


def _em_etf_daily(code, start, end):
    return _em_kline(data_catalog.etf_secid(code), beg=(start or "19900101").replace("-", ""),
                     end=(end or _today()).replace("-", ""))


def _tx_symbol(secid: str) -> str:
    market, code = secid.split(".", 1)
    return ("sh" if market == "1" else "sz") + code


def _tx_kline(secid: str, start: str = None, end: str = None, count: int = 1600) -> list:
    """腾讯fqkline兜底（无nav）：param=symbol,day,start,end,count,qfq。"""
    sym = _tx_symbol(secid)
    s = (start or "2015-01-01")
    e = (end or _today())
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    resp = requests.get(url, params={"param": f"{sym},day,{s},{e},{count},qfq"},
                        headers=_EM_HEADERS, timeout=_timeout())
    resp.raise_for_status()
    data = resp.json().get("data") or {}
    node = (data.get(sym) or {})
    klines = node.get("qfqday") or node.get("day") or []
    rows = []
    for p in klines:
        if len(p) < 6:
            continue
        rows.append({"date": p[0], "open": _num(p[1]), "close": _num(p[2]),
                     "high": _num(p[3]), "low": _num(p[4]),
                     "volume": _num(p[5]), "amount": None, "nav": None})
    return rows


def _tx_index_daily(code, start, end):
    rows = _tx_kline(data_catalog.secid(code), start, end)
    return _slice_rows(rows, start, end)


def _tx_etf_daily(code, start, end):
    rows = _tx_kline(data_catalog.etf_secid(code), start, end)
    return _slice_rows(rows, start, end)


def _em_realtime(codes):
    secids = ",".join(data_catalog.secid(c) for c in codes)
    url = "https://push2.eastmoney.com/api/qt/ulist.np/get"
    params = {"fields": "f2,f3,f12,f13,f14", "secids": secids,
              "ut": "7eea2edcaed734bea9c332c59c17d209", "fltt": 2, "invt": 2}
    resp = requests.get(url, params=params, headers=_EM_HEADERS, timeout=_timeout())
    resp.raise_for_status()
    diff = (resp.json().get("data") or {}).get("diff") or []
    out = {}
    for d in diff:
        out[str(d.get("f12"))] = {"code": str(d.get("f12")), "name": str(d.get("f14", "")),
                                  "price": _num(d.get("f2")), "change_pct": _num(d.get("f3"))}
    return out


_FEE_URLS = ["https://fundf10.eastmoney.com/jjfl_{code}.html",
             "https://fundf10.eastmoney.com/f10/jjfl_{code}.html"]


def _em_fund_fees(code):
    headers = dict(_EM_HEADERS, Referer="https://fund.eastmoney.com/")
    html = ""
    for tpl in _FEE_URLS:
        try:
            resp = requests.get(tpl.format(code=code), headers=headers, timeout=_timeout())
            resp.raise_for_status()
            resp.encoding = "utf-8"
            html = resp.text
            if "管理费率" in html:
                break
        except requests.RequestException:
            continue
    if not html:
        return {}

    def grab(label):
        m = re.search(label + r"</td>.*?([\d.]+)\s*%", html, re.S)
        return float(m.group(1)) if m else None

    return {"mgmt": grab("管理费率"), "custody": grab("托管费率"),
            "sales_service": grab("销售服务费率"), "purchase_max": grab("最高申购费率")
            if grab("最高申购费率") else grab("申购费率")}


# ══════════════════════════ 统一出口 ══════════════════════════

def _cached_fetch(namespace: str, key_params: dict, primary, fallback=None):
    """缓存→主源→备源 的标准管线。primary/fallback 是返回list/dict的零参函数。"""
    key = utils_cache.cache_key(namespace, **key_params)
    ttl = utils_cache.ttl_minutes(namespace)
    hit = utils_cache.cache_get(key, ttl)
    if hit is not None:
        return hit
    data = robust_call(primary, timeout=_timeout(), retries=_retries(),
                       base_delay=_delay(), silent=True)
    if data in (None, [], {}) and fallback is not None:
        data = robust_call(fallback, timeout=_timeout(), retries=1,
                           base_delay=_delay(), silent=True)
    if data in (None, [], {}):
        raise DataUnavailable(f"{namespace} 取数失败: {key_params}")
    utils_cache.cache_set(key, data, namespace=namespace)
    return data


def _cached_fetch2(namespace: str, key_params: dict, sources: list):
    """缓存 → 多源依次降级 的标准管线（sources为返回list的零参函数序列）。"""
    key = utils_cache.cache_key(namespace, **key_params)
    hit = utils_cache.cache_get(key, utils_cache.ttl_minutes(namespace))
    if hit is not None:
        return hit
    data = None
    for src in sources:
        data = robust_call(src, timeout=_timeout(), retries=_retries(),
                           base_delay=_delay(), silent=True)
        if data not in (None, [], {}):
            break
    if data in (None, [], {}):
        raise DataUnavailable(f"{namespace} 全部数据源失败: {key_params}")
    utils_cache.cache_set(key, data, namespace=namespace)
    return data


def fetch_index_daily(code: str, start: str = None, end: str = None) -> list:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        return _demo_index_daily(code, start, end)
    rows = _cached_fetch2("index_daily", {"code": code, "start": start or "", "end": end or ""},
                          [lambda: _ak_index_daily(code, start, end),
                           lambda: _em_index_daily(code, start, end),
                           lambda: _tx_index_daily(code, start, end)])
    try:
        import knowledge_base_store as store
        store.init_db()
        store.upsert_index_daily(code, rows)
    except Exception:
        pass
    return _slice_rows(rows, start, end)


def fetch_etf_daily(code: str, start: str = None, end: str = None) -> list:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        return _demo_etf_daily(code, start, end)
    rows = _cached_fetch2("etf_daily", {"code": code, "start": start or "", "end": end or ""},
                          [lambda: _ak_etf_daily(code, start, end),
                           lambda: _em_etf_daily(code, start, end),
                           lambda: _tx_etf_daily(code, start, end)])
    # 行情接口不带净值：合并净值序列（跟踪分析依赖nav口径）
    try:
        navs = _cached_fetch("etf_nav", {"code": code, "start": start or "", "end": end or ""},
                             lambda: _ak_etf_nav(code, start, end))
        nav_map = {n["date"]: n.get("nav") for n in navs}
        for r in rows:
            r["nav"] = nav_map.get(r["date"])
    except Exception:
        pass
    try:
        import knowledge_base_store as store
        store.init_db()
        store.upsert_etf_daily(code, rows)
    except Exception:
        pass
    return _slice_rows(rows, start, end)


def fetch_etf_nav(code: str, start: str = None, end: str = None) -> list:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("etf_daily", code)
        rows = ([{"date": b[0], "nav": b[3]} for b in doc["bars"]] if doc else [])
        return _slice_rows(rows, start, end)
    return _cached_fetch("etf_nav", {"code": code, "start": start or "", "end": end or ""},
                         lambda: _ak_etf_nav(code, start, end)) or []


def fetch_index_realtime(codes: list) -> dict:
    codes = [data_catalog.normalize_code(c) for c in codes]
    if resolve_backend() == "demo":
        doc = _demo_read("index_spot", "all") or {}
        return {c: doc.get(c) for c in codes if doc.get(c)}
    return _cached_fetch("index_spot", {"codes": ",".join(sorted(codes))},
                         lambda: _ak_index_spot(codes),
                         lambda: _em_realtime(codes)) or {}


def fetch_index_valuation(code: str) -> list:
    """中证官方估值历史 {date, pe_ttm, pe_static, pb, div_yield}；pb多为空。"""
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("index_valuation", code)
        if doc is None:
            raise DataUnavailable(f"demo数据缺少估值 sample/index_valuation_{code}.json")
        return [{"date": b[0], "pe_ttm": b[1], "pb": b[2], "div_yield": b[3],
                 "pe_static": None} for b in doc["rows"]]
    rows = _cached_fetch("index_valuation", {"code": code}, lambda: _ak_index_valuation(code))
    try:
        import knowledge_base_store as store
        store.init_db()
        store.save_valuations(code, rows)
    except Exception:
        pass
    return rows


def fetch_index_cons_weight(code: str) -> dict:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("index_cons_weight", code)
        if doc is None:
            raise DataUnavailable(f"demo数据缺少成分权重 sample/index_cons_weight_{code}.json")
        return doc
    return _cached_fetch("cons_weight", {"code": code}, lambda: _ak_index_cons_weight(code))


def fetch_stock_fundamental(code: str) -> dict:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("stock_fundamental", code)
        return doc if doc else {}
    return _cached_fetch("stock_fundamental", {"code": code},
                         lambda: _ak_stock_fundamental(code)) or {}


def fetch_etf_spot() -> list:
    if resolve_backend() == "demo":
        doc = _demo_read("etf_spot", "all")
        if doc is None:
            raise DataUnavailable("demo数据缺少ETF快照 sample/etf_spot_all.json")
        return doc["rows"]
    return _cached_fetch("etf_spot", {"date": _today()}, lambda: _ak_etf_spot())


def fetch_fund_nav(code: str) -> list:
    """场外基金（含联接）单位净值历史。"""
    code = str(code).zfill(6)
    if resolve_backend() == "demo":
        doc = _demo_read("fund_nav", code)
        if doc is None:
            raise DataUnavailable(f"demo数据缺少场外基金净值 sample/fund_nav_{code}.json")
        return doc["rows"]
    return _cached_fetch("fund_nav", {"code": code}, lambda: _ak_fund_nav(code))


def fetch_fund_list() -> list:
    if resolve_backend() == "demo":
        doc = _demo_read("fund_list", "all")
        if doc is None:
            raise DataUnavailable("demo数据缺少场外基金名录 sample/fund_list_all.json")
        return doc["rows"]
    return _cached_fetch("fund_list", {"date": _today()}, lambda: _ak_fund_list())


def fetch_fund_fees(code: str) -> dict:
    """基金费率 {mgmt, custody, sales_service, purchase_max}（%/年）。"""
    code = str(code).zfill(6)
    if resolve_backend() == "demo":
        doc = _demo_read("fund_fees", code)
        return doc if doc else {}
    return _cached_fetch("fund_fees", {"code": code}, lambda: _em_fund_fees(code)) or {}


def fetch_bond_yield_10y() -> list:
    """10年国债收益率历史（股债性价比ERP分母）。"""
    if resolve_backend() == "demo":
        doc = _demo_read("bond_yield", "all")
        if doc is None:
            raise DataUnavailable("demo数据缺少国债收益率 sample/bond_yield_all.json")
        return doc["rows"]
    return _cached_fetch("bond_yield", {"date": _today()}, lambda: _ak_bond_yield())


def fetch_index_pe_history(code: str) -> list:
    """乐咕月度采样全历史PE（2005年起，仅主流宽基）。不支持抛DataUnavailable。"""
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("index_pe_history", code)
        if doc is None:
            raise DataUnavailable(f"demo无PE历史 sample/index_pe_history_{code}.json")
        return doc["rows"]
    if not lg_supported(code):
        raise DataUnavailable(f"指数{code}无乐咕全历史PE（用蛋卷分位兜底）")
    return _cached_fetch("pe_history", {"code": code}, lambda: _ak_index_pe_history(code))


def fetch_index_pb_history(code: str) -> list:
    code = data_catalog.normalize_code(code)
    if resolve_backend() == "demo":
        doc = _demo_read("index_pb_history", code)
        if doc is None:
            raise DataUnavailable(f"demo无PB历史 sample/index_pb_history_{code}.json")
        return doc["rows"]
    if not lg_supported(code):
        raise DataUnavailable(f"指数{code}无乐咕全历史PB")
    return _cached_fetch("pb_history", {"code": code}, lambda: _ak_index_pb_history(code))


def fetch_danjuan_valuation() -> dict:
    """蛋卷指数估值快照（~63个指数，含行业主题分位），code→fields映射。"""
    if resolve_backend() == "demo":
        doc = _demo_read("danjuan", "all")
        if doc is None:
            raise DataUnavailable("demo数据缺少蛋卷估值 sample/danjuan_all.json")
        return doc["rows"]
    return _cached_fetch("danjuan", {"date": _today()}, lambda: _danjuan_valuation())


def data_age_note(namespace: str, key_params: dict) -> dict:
    """缓存数据的新鲜度标注 {age_minutes, saved_at}；无缓存返回None。"""
    key = utils_cache.cache_key(namespace, **key_params)
    return utils_cache.cache_get_meta(key)

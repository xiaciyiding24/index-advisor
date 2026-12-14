# -*- coding: utf-8 -*-
"""指数目录：内置有ETF跟踪/主流的指数（9大类），支持按需扩展任意代码。

代码归一化：'sh000300'/'1.000300'/'000300.SH' → '000300'
名称回溯：resolve('中证白酒') → '399997'（目录行 name/alias 反查，伪代码并入后不失联）
数据源 data/index_catalog.json（version 为快照日期，由 data_catalog_refresh.py 刷新）。
"""
import datetime as dt
import json
import re
from functools import lru_cache

from utils_paths import data_dir

CATEGORY_ORDER = ["宽基", "风格", "行业", "主题", "策略", "港股", "跨境", "商品", "债券"]
_CJK = re.compile(r"[一-鿿]")


@lru_cache(maxsize=1)
def _load() -> dict:
    p = data_dir() / "index_catalog.json"
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def catalog_version() -> str:
    return _load().get("version", "")


def catalog_age_days() -> int:
    """目录快照距今天数；无法解析版本时返回 -1（未知）。"""
    return age_days_of(_load().get("version"))


def age_days_of(version) -> int:
    try:
        return (dt.date.today() - dt.date.fromisoformat(str(version))).days
    except (TypeError, ValueError):
        return -1


def freshness_note() -> str:
    days = catalog_age_days()
    if days < 0:
        return "指数目录快照日期未知，建议刷新"
    if days > 30:
        return f"指数目录快照已 {days} 天（{catalog_version()}），建议运行 data_catalog_refresh.py"
    return f"指数目录快照 {catalog_version()}"


@lru_cache(maxsize=1)
def _alias_map() -> dict:
    """名称/别名/伪代码 → 规范代码。目录刷新把中文名当代码的行并入真实代码后，
    旧调用方仍能用名字取到数据。"""
    out = {}
    for i in _load()["indices"]:
        code = i["code"]
        for key in [i.get("name"), code, *(i.get("alias") or [])]:
            if key:
                out.setdefault(str(key).strip(), code)
        if not _CJK.search(code):
            for key in [i.get("name")]:
                if key:
                    out.setdefault(normalize_index_key(str(key)), code)
    return out


def normalize_index_key(name: str) -> str:
    s = re.sub(r"(成份|成分)?指数$", "", (name or "").strip())
    return re.sub(r"指数$", "", s).strip()


def resolve(code_or_name: str) -> str:
    """把用户输入（代码/带市场前缀/中文名/旧伪代码）解析成目录里的规范代码。"""
    raw = str(code_or_name or "").strip()
    c = normalize_code(raw)
    if not c:
        return ""
    if any(r["code"] == c for r in _load()["indices"]):
        return c
    alias = _alias_map()
    return alias.get(c) or alias.get(raw) or alias.get(normalize_index_key(raw), c)


def all_indices(category: str = None) -> list:
    idx = _load()["indices"]
    if category:
        return [i for i in idx if i["category"] == category]
    return list(idx)


def categories() -> list:
    present = {i["category"] for i in _load()["indices"]}
    return [c for c in CATEGORY_ORDER if c in present] + sorted(present - set(CATEGORY_ORDER))


def normalize_code(code: str) -> str:
    """'sh000300'/'SH000300'/'1.000300'/'000300.SH'/'000300' → '000300'"""
    if code is None:
        return ""
    c = str(code).strip()
    if not c:
        return ""
    if "." in c:
        left, right = c.split(".", 1)
        right = right.split(".")[0]
        if left.isdigit() and right.isdigit():
            # '1.000300'/'0.399006'东财secid：单字符前缀是市场标记，取右侧
            c = right if len(left) <= 1 else left
        elif left.isdigit():
            c = left
        else:
            c = right
    c = c.lower()
    for prefix in ("sh", "sz", "bj"):
        if c.startswith(prefix) and c[len(prefix):].isdigit():
            c = c[len(prefix):]
            break
    return c


def get_index(code: str):
    code = resolve(code)
    for i in _load()["indices"]:
        if i["code"] == code:
            return dict(i)
    return None


def search(keyword: str, limit: int = 30) -> list:
    kw = (keyword or "").strip().lower()
    if not kw:
        return []
    hits = [i for i in _load()["indices"]
            if kw in i["code"].lower() or kw in i["name"].lower()]
    return hits[:limit]


def secid(index_code: str) -> str:
    """东财secid：'1.000300'（沪）/ '0.399006'（深）/ '2.931643'（中证系）。
    优先取目录里校验过的 secid；未知时按代码前缀推断。"""
    idx = get_index(index_code)
    if idx and idx.get("secid"):
        return idx["secid"]
    code = normalize_code(index_code)
    if code.startswith("93") or code.startswith("95"):
        return "2." + code
    return ("0." if code.startswith(("39", "15", "16", "18")) else "1.") + code


def index_name(code: str) -> str:
    idx = get_index(code)
    return idx["name"] if idx else normalize_code(code)


def category_of(code: str) -> str:
    idx = get_index(code)
    return idx["category"] if idx else "未分类"


def etf_secid(etf_code: str) -> str:
    """ETF的东财secid：51/56/58/50开头→沪，15/16/18开头→深。"""
    c = normalize_code(etf_code)
    if c[:1] in ("5", "6"):
        return "1." + c
    return "0." + c

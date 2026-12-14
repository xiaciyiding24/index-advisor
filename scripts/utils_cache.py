# -*- coding: utf-8 -*-
"""磁盘缓存：TTL + 键桶归一（日期参数归一到日，防同义键重复出网）。

cache_get/cache_set 直接读写 ~/.index-advisor/cache/<sha1>.json；
值必须是JSON可序列化结构（fetcher返回值均为plain list/dict）。
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

from utils_paths import cache_dir

_DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def _norm_value(v):
    """键桶归一：日期归一到日（'2026-01-02 15:00:00'→'2026-01-02'）、代码去空白。"""
    if isinstance(v, str):
        s = v.strip()
        m = _DATE_PREFIX.match(s)
        if m:
            return m.group(1)
        if len(s) == 14 and s.isdigit():  # 20260102150000
            return s[:8]
        return s
    return v


def cache_key(namespace: str, **params) -> str:
    norm = {k: _norm_value(v) for k, v in sorted(params.items())}
    raw = json.dumps([namespace, norm], ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _path(key: str) -> Path:
    return Path(cache_dir()) / f"{key}.json"


def cache_get(key: str, ttl_minutes: float):
    p = _path(key)
    if not p.exists():
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            doc = json.load(f)
        saved = doc.get("saved_at", 0)
        if time.time() > saved + ttl_minutes * 60:  # 过期在读取时判定
            return None
        return doc.get("data")
    except Exception:
        return None


def cache_set(key: str, data, namespace: str = None) -> bool:
    """写缓存（tmp+rename原子写）；namespace落盘供 clear_cache 精确过滤。"""
    try:
        p = _path(key)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"saved_at": time.time(),
                       "expires": time.time() + 365 * 24 * 3600,
                       "namespace": namespace, "data": data}, f, ensure_ascii=False)
        os.replace(tmp, p)
        return True
    except (OSError, TypeError):
        return False


def cache_get_meta(key: str) -> dict:
    """返回 {'saved_at': ts, 'age_minutes': float} 或 None（供数据新鲜度标注）。"""
    p = _path(key)
    if not p.exists():
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            doc = json.load(f)
        saved = doc.get("saved_at", 0)
        return {"saved_at": saved, "age_minutes": (time.time() - saved) / 60}
    except Exception:
        return None


def clear_cache(namespace: str = None) -> int:
    """清空缓存；指定namespace时只清该命名空间（按落盘的namespace字段过滤）。"""
    d = Path(cache_dir())
    n = 0
    for f in d.glob("*.json"):
        if namespace is None:
            f.unlink(missing_ok=True)
            n += 1
            continue
        try:
            with open(f, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
            if doc.get("namespace") == namespace:
                f.unlink(missing_ok=True)
                n += 1
        except Exception:
            pass
    return n


def ttl_minutes(namespace: str) -> float:
    """从config读TTL；环境变量 INDEX_ADVISOR_TTL_<NS大写> 可覆盖。"""
    env = os.environ.get(f"INDEX_ADVISOR_TTL_{namespace.upper()}")
    if env:
        try:
            return float(env)
        except ValueError:
            pass
    try:
        from utils_config import get
        return float(get(f"data_source.cache_ttl_minutes.{namespace}", 60))
    except Exception:
        return 60.0

# -*- coding: utf-8 -*-
"""报告质量守门：防空值/乱码/损坏文件。

两类防线：
  1. 生成侧 fmt_* 系列：任何 None/NaN/inf 绝不渲染成 "None"/"nan" 字样进报告
  2. 产物侧 validate_report()：魔数/zip完整性/文本脏标记 校验，失败不出货
"""
from __future__ import annotations

import math
import os
import re
import zipfile

BAD_TOKENS = ("None", "nan", "NaN", "inf", "-inf", "NaT")
_BAD_RE = re.compile(r"(?<![\w])(None|nan|NaN|NaT|-?inf)(?![\w])")


def _is_bad_number(v) -> bool:
    return isinstance(v, float) and (math.isnan(v) or math.isinf(v))


def fmt(v, suffix: str = "", nd: int = 2) -> str:
    """数值安全格式化：None/NaN/inf → '—'；其余按 nd 位小数。"""
    if v is None or _is_bad_number(v):
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:.{nd}f}{suffix}" if isinstance(v, float) else f"{v}{suffix}"
    s = str(v).strip()
    return (s + suffix) if s and s.lower() not in ("none", "nan", "nat") else "—"


def fmt_pct(v, nd: int = 2) -> str:
    return fmt(v, "%", nd)


def fmt_int(v) -> str:
    if v is None or _is_bad_number(v):
        return "—"
    try:
        return f"{int(round(float(v))):,}"
    except (TypeError, ValueError):
        return "—"


def safe_text(s, default: str = "—") -> str:
    """任意对象 → 安全文本：去掉脏标记、控制字符；空则占位符。"""
    if s is None or _is_bad_number(s):
        return default
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s)).strip()
    if not s or s.lower() in ("none", "nan", "nat"):
        return default
    return s


def clean_xy(xs, ys):
    """图表数据清洗：剔除 None/NaN 点对，保证不画出断裂/异常图。"""
    out_x, out_y = [], []
    for x, y in zip(xs, ys):
        if y is None or _is_bad_number(y):
            continue
        out_x.append(x)
        out_y.append(y)
    return out_x, out_y


def find_bad_tokens(text: str) -> list:
    """文本中残留的脏标记（None/nan/inf 等独立词）。"""
    if not text:
        return []
    return sorted(set(m.group(1) for m in _BAD_RE.finditer(text)))


_MIN_SIZE = {".pdf": 2000, ".docx": 3000, ".xlsx": 3000, ".pptx": 5000,
             ".md": 300, ".html": 1000, ".png": 2000}


def validate_report(path: str) -> dict:
    """产物完整性校验：存在/体积/魔数/zip完整/文本无脏标记。"""
    checks = {"exists": False, "size": 0, "magic": None, "dirty_tokens": []}
    if not path or not os.path.exists(path):
        return {"ok": False, "path": path, "reason": "文件不存在", **checks}
    checks["exists"] = True
    size = os.path.getsize(path)
    checks["size"] = size
    ext = os.path.splitext(path)[1].lower()
    if size < _MIN_SIZE.get(ext, 100):
        return {"ok": False, "path": path, "reason": f"体积异常小({size}B)", **checks}
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            if ext == ".pdf":
                f.seek(max(0, size - 1024))
                tail = f.read()
                checks["magic"] = ("pdf" if head.startswith(b"%PDF")
                                   and b"%%EOF" in tail else "bad")
            elif ext in (".docx", ".xlsx", ".pptx"):
                if not zipfile.is_zipfile(path):
                    checks["magic"] = "bad"
                else:
                    with zipfile.ZipFile(path) as z:
                        bad = z.testzip()
                        names = set(z.namelist())
                    checks["magic"] = ("ooxml" if bad is None
                                       and "[Content_Types].xml" in names else "bad")
            elif ext == ".png":
                checks["magic"] = "png" if head.startswith(b"\x89PNG") else "bad"
            elif ext in (".md", ".html", ".htm", ".txt"):
                with open(path, encoding="utf-8", errors="replace") as tf:
                    checks["dirty_tokens"] = find_bad_tokens(tf.read())
                checks["magic"] = "text"
            else:
                checks["magic"] = "skip"
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "path": path, "reason": f"校验异常:{e}", **checks}
    if checks["magic"] == "bad":
        return {"ok": False, "path": path, "reason": "文件头/结构损坏", **checks}
    if checks["dirty_tokens"]:
        return {"ok": False, "path": path,
                "reason": f"文本残留脏标记{checks['dirty_tokens']}", **checks}
    return {"ok": True, "path": path, **checks}


def validate_many(paths) -> dict:
    """批量校验；任何失败→ok=False并列出。"""
    rows = [validate_report(p) for p in paths if p]
    bad = [r for r in rows if not r["ok"]]
    return {"ok": not bad, "total": len(rows), "failed": bad, "checked": len(rows)}

# -*- coding: utf-8 -*-
"""kb_reader.py — 知识库读取端：本地markdown检索 + dify召回 + 目标查询。"""
from __future__ import annotations

import os
import re

import knowledge_base_kb_sync as kb_sync


def get_target(name: str = None):
    targets = kb_sync.list_targets()
    if not targets:
        return None
    if name:
        return next((t for t in targets if t["name"] == name), None)
    return targets[0]


def parse_frontmatter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    fm = {}
    key = None
    for line in m.group(1).split("\n"):
        if line.startswith("  - ") and key:
            cur = fm.get(key)
            if cur in (None, ""):
                cur = []
                fm[key] = cur
            if isinstance(cur, list):
                cur.append(line[4:].strip())
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()
            fm[key] = val
    return fm


def search_markdown(keyword: str, target_name: str = None, limit: int = 20) -> list:
    """在登记的本地markdown/obsidian目标里全文检索。"""
    hits = []
    for t in kb_sync.list_targets():
        if t["type"] not in ("markdown", "obsidian"):
            continue
        if target_name and t["name"] != target_name:
            continue
        root = t["path"]
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, files in os.walk(root):
            for fn in files:
                if not fn.endswith(".md"):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        text = f.read()
                except OSError:
                    continue
                if keyword in text:
                    hits.append({"path": p, "file": fn,
                                 "frontmatter": parse_frontmatter(text),
                                 "snippet": _snippet(text, keyword)})
                if len(hits) >= limit:
                    return hits
    return hits


def _snippet(text: str, keyword: str, width: int = 80) -> str:
    i = text.find(keyword)
    if i < 0:
        return ""
    lo = max(0, i - width // 2)
    return text[lo:lo + width].replace("\n", " ")


def dify_retrieve(query: str, dataset_id: str = None, top_k: int = 5) -> list:
    """Dify知识库召回（需 DIFY_API_KEY；dataset_id缺省取登记目标里的options）。"""
    import knowledge_base_kb_http as kb_http
    api_key = os.environ.get("DIFY_API_KEY")
    if not api_key:
        raise RuntimeError("dify_retrieve 需要 DIFY_API_KEY")
    if not dataset_id:
        for t in kb_sync.list_targets():
            if t["type"] == "dify" and (t.get("options") or {}).get("dataset_id"):
                dataset_id = t["options"]["dataset_id"]
                break
    if not dataset_id:
        raise RuntimeError("缺少 dataset_id（登记dify目标时 --option dataset_id=xxx）")
    base = (os.environ.get("DIFY_BASE_URL") or "https://api.dify.ai/v1").rstrip("/")
    _status, obj = kb_http.post_json(
        f"{base}/datasets/{dataset_id}/retrieve",
        {"query": query, "retrieval_model": {"search_method": "semantic_search",
                                             "top_k": top_k}},
        {"Authorization": f"Bearer {api_key}"}, timeout=30)
    records = (obj.get("records") or []) if isinstance(obj, dict) else []
    out = []
    for r in records:
        seg = r.get("segment") or {}
        out.append({"content": (seg.get("content") or "")[:500],
                    "score": seg.get("score"), "document": (seg.get("document") or {}).get("name")})
    return out

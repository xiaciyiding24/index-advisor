# -*- coding: utf-8 -*-
"""kb_adapters.py — 十一类知识库写入适配器（index-advisor 版）

目标类型：markdown / obsidian / sqlite / json / csv / ima / dify / notion /
yuque / siyuan / flomo（与 stock-valuation-screener 同构，行为一致：
本地类型整覆写幂等；联网类型 md5 幂等 + 失败隔离）。

bundle 契约（kb_sync.build_bundle 产出）：
  meta:    {'date','generated'}
  indices: [{'code','name','md'}...]（指数卡）
  digest:  {'md','date'}（定投晨报）
  compare: {'md','title'}（对比笔记，可选）
  plan:    {'md'}（方案笔记，可选）
  policy:  {'md'}（政策笔记，可选）
  moc:     {'md'}（索引，可选）
  payload: 原始分析 dict（sqlite/json/csv 结构化落盘用）
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
from typing import Dict
from typing import List

sys.dont_write_bytecode = True

_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import knowledge_base_kb_http as kb_http
import knowledge_base_kb_render as kb_render

TARGET_TYPES = ['markdown', 'obsidian', 'sqlite', 'json', 'csv',
                'ima', 'dify', 'notion', 'yuque', 'siyuan', 'flomo']
NET_TYPES = ('ima', 'dify', 'notion', 'yuque', 'siyuan', 'flomo')


def _md5(text: str) -> str:
    return hashlib.md5(text.encode('utf-8')).hexdigest()


def _md_path(target: Dict, *parts) -> str:
    full = os.path.join(target['path'], *parts)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    return full


def _write_text(path: str, text: str) -> None:
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def _net_state(target: Dict, sync_maps) -> Dict:
    maps = sync_maps if sync_maps is not None else {}
    return maps.setdefault(target.get('name') or '?', {})


def _doc_items(bundle: Dict) -> List[tuple]:
    """打包成 (key, 标题, md) 列表（联网适配器共用）。"""
    items = []
    for s in bundle.get('indices', []):
        items.append((f'index:{s["code"]}',
                      f'指数卡 {kb_render.index_label(str(s["code"]), s.get("name") or "")}',
                      s['md']))
    if 'digest' in bundle:
        d = bundle['digest']
        items.append((f'digest:{d["date"]}', f'{d["date"]} 指数定投晨报', d['md']))
    if 'compare' in bundle:
        c = bundle['compare']
        items.append((f'compare:{bundle["meta"]["date"]}',
                      c.get('title') or f'指数对比 {bundle["meta"]["date"]}', c['md']))
    if 'plan' in bundle:
        items.append(('plan', '指数配置方案', bundle['plan']['md']))
    if 'policy' in bundle:
        items.append((f'policy:{bundle["meta"]["date"]}',
                      f'政策解读 {bundle["meta"]["date"]}', bundle['policy']['md']))
    if 'moc' in bundle:
        items.append(('moc', '指数投资MOC', bundle['moc']['md']))
    return items


# ---------------------------------------------------------------- 本地文件型
def sync_markdown(target: Dict, bundle: Dict, wikilinks: bool = False) -> List[str]:
    written = []
    for s in bundle.get('indices', []):
        p = _md_path(target, '指数卡',
                     kb_render.index_label(str(s['code']), s.get('name') or '') + '.md')
        _write_text(p, s['md'])
        written.append(p)
    if 'digest' in bundle:
        p = _md_path(target, '晨报', f'{bundle["digest"]["date"]} 指数定投晨报.md')
        _write_text(p, bundle['digest']['md'])
        written.append(p)
    if 'compare' in bundle:
        c = bundle['compare']
        p = _md_path(target, '对比', f'{c.get("title") or "对比"}_{bundle["meta"]["date"]}.md')
        _write_text(p, c['md'])
        written.append(p)
    if 'plan' in bundle:
        p = _md_path(target, '方案', f'方案_{bundle["meta"]["date"]}.md')
        _write_text(p, bundle['plan']['md'])
        written.append(p)
    if 'policy' in bundle:
        p = _md_path(target, '政策', f'政策_{bundle["meta"]["date"]}.md')
        _write_text(p, bundle['policy']['md'])
        written.append(p)
    if 'moc' in bundle:
        p = _md_path(target, '指数投资MOC.md')
        _write_text(p, bundle['moc']['md'])
        written.append(p)
    return written


def sync_json(target: Dict, bundle: Dict) -> List[str]:
    path = _md_path(target, 'index_bundle.json')
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump(bundle, fp, ensure_ascii=False, indent=2, default=str)
    return [path]


def sync_csv(target: Dict, bundle: Dict) -> List[str]:
    written = []
    root = target['path']
    os.makedirs(root, exist_ok=True)
    payload = bundle.get('payload') or {}
    date_str = bundle.get('meta', {}).get('date', '')

    def dump(fname, cols, rows):
        p = os.path.join(root, fname)
        with open(p, 'w', encoding='utf-8-sig', newline='') as fp:
            w = csv.DictWriter(fp, fieldnames=cols, extrasaction='ignore')
            w.writeheader()
            for r in rows:
                w.writerow(r)
        written.append(p)

    signals = payload.get('signals') or []
    if signals:
        dump('signals.csv', ['date', 'code', 'name', 'tier', 'action', 'multiple'],
             [{'date': date_str, **{k: s.get(k, '') for k in
                                    ('code', 'name', 'tier', 'action', 'multiple')}}
              for s in signals])
    compare = (payload.get('compare') or {}).get('rows') or []
    if compare:
        rows = []
        for r in compare:
            rets = r.get('returns') or {}
            rows.append({'date': date_str, 'code': r.get('code'), 'name': r.get('name'),
                         'ret_1m': (rets.get('1m') or {}).get('return_pct'),
                         'ret_1y': (rets.get('1y') or {}).get('return_pct'),
                         'vol': r.get('volatility_pct'), 'mdd': r.get('max_drawdown_pct'),
                         'sharpe': r.get('sharpe'), 'pe': r.get('pe_ttm'),
                         'pe_pct': r.get('pe_percentile_5y'), 'tier': r.get('tier'),
                         'expected_5y': r.get('expected_5y_neutral_pct')})
        dump('compare.csv', ['date', 'code', 'name', 'ret_1m', 'ret_1y', 'vol', 'mdd',
                             'sharpe', 'pe', 'pe_pct', 'tier', 'expected_5y'], rows)
    plan = (payload.get('plan') or {}).get('positions') or []
    if plan:
        dump('plan.csv', ['date', 'role', 'index_code', 'index_name', 'etf_code',
                          'etf_name', 'company', 'weight', 'amount', 'dca_monthly'],
             [{'date': date_str, 'role': p.get('role'), 'index_code': p.get('index_code'),
               'index_name': p.get('index_name'), 'etf_code': p.get('etf_code'),
               'etf_name': p.get('etf_name'), 'company': p.get('company'),
               'weight': p.get('weight'), 'amount': p.get('amount'),
               'dca_monthly': p.get('dca_monthly')} for p in plan])
    return written


def sync_sqlite(target: Dict, bundle: Dict) -> List[str]:
    """SQLite 目标 = index_history 库：分析运行记录 + 可选估值/日线落库。"""
    import knowledge_base_store as store
    payload = bundle.get('payload') or {}
    date_str = bundle.get('meta', {}).get('date') or ''
    db_file = target['path']
    parent = os.path.dirname(db_file)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = store.connect(db_file)
    store.init_db(conn)
    vals = payload.get('valuations') or {}
    for code, rows in vals.items():
        store.save_valuations(code, rows, conn=conn)
    rid = store.save_run(payload.get('run_type') or 'kb_sync',
                         {'date': date_str}, payload.get('summary') or {'count': 1},
                         run_date=date_str, conn=conn)
    conn.close()
    return [f"{target['path']}（run_id={rid} valuations={sum(len(v) for v in vals.values())}）"]


# ---------------------------------------------------------------- 联网型
def sync_ima(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    import knowledge_base_ima_client as ima_client
    client = ima_client.ImaClient()
    opts = target.get('options') or {}
    sm = _net_state(target, sync_maps).setdefault('notes', {})
    out = []
    for key, title, md in _doc_items(bundle):
        action, nid, h = client.write_note(title, md, sm.get(key),
                                           folder_id=opts.get('notebook_id') or None)
        sm[key] = {'note_id': nid, 'hash': h, 'title': title}
        out.append(f'{action}: {title}')
    if opts.get('kb_id'):
        for key, title, _md in _doc_items(bundle):
            try:
                client.add_note_to_kb(sm[key]['note_id'], title, opts['kb_id'])
            except ima_client.ImaError as e:
                out.append(f'⚠️ 挂到知识库失败（{title}）：{e.msg}')
                break
    return out


def sync_dify(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    api_key = os.environ.get('DIFY_API_KEY')
    if not api_key:
        raise RuntimeError('dify 目标需要：环境变量 DIFY_API_KEY'
                           '（Dify 控制台 → 知识库 → API → 数据集 API Key）。')
    base = (os.environ.get('DIFY_BASE_URL') or 'https://api.dify.ai/v1').rstrip('/')
    headers = {'Authorization': f'Bearer {api_key}'}
    opts = target.get('options') or {}
    dataset_id = opts.get('dataset_id')
    if not dataset_id and opts.get('dataset'):
        _status, obj = kb_http.get_json(f'{base}/datasets?page=1&limit=100', headers)
        for ds in (obj.get('data') or []) if isinstance(obj, dict) else []:
            if ds.get('name') == opts['dataset']:
                dataset_id = ds.get('id')
                break
        if not dataset_id:
            raise RuntimeError(f'Dify 中未找到数据集「{opts["dataset"]}」')
    if not dataset_id:
        raise RuntimeError('dify 目标需要 --option dataset_id=xxx 或 --option dataset=数据集名')

    sm = _net_state(target, sync_maps).setdefault('docs', {})
    out = []
    for key, title, md in _doc_items(bundle):
        h = _md5(md)
        rec = sm.get(key) or {}
        if rec.get('doc_id') and rec.get('hash') == h:
            out.append(f'unchanged: {title}')
            continue
        body = {'name': title[:200], 'text': md,
                'indexing_technique': opts.get('indexing_technique', 'high_quality'),
                'process_rule': {'mode': 'automatic'}}
        if rec.get('doc_id'):
            _status, obj = kb_http.post_json(
                f'{base}/datasets/{dataset_id}/documents/{rec["doc_id"]}/update-by-text',
                body, headers, timeout=60)
            action = 'updated'
        else:
            _status, obj = kb_http.post_json(
                f'{base}/datasets/{dataset_id}/document/create-by-text',
                body, headers, timeout=60)
            action = 'created'
        doc = (obj.get('document') or {}) if isinstance(obj, dict) else {}
        doc_id = doc.get('id') or rec.get('doc_id')
        if not doc_id:
            raise RuntimeError(f'dify 写入未返回 document id（{title}）：{str(obj)[:200]}')
        sm[key] = {'doc_id': doc_id, 'hash': h, 'title': title}
        out.append(f'{action}: {title}')
    return out


def sync_notion(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    token = os.environ.get('NOTION_TOKEN')
    db_id = (target.get('options') or {}).get('database_id')
    if not token or not db_id:
        raise RuntimeError('notion 目标需要：环境变量 NOTION_TOKEN + '
                           'add-target 时 --option database_id=xxx。')
    headers = {'Authorization': f'Bearer {token}', 'Notion-Version': '2022-06-28'}
    sm = _net_state(target, sync_maps).setdefault('pages', {})
    out = []
    for key, title, md in _doc_items(bundle):
        h = _md5(md)
        rec = sm.get(key) or {}
        if rec.get('hash') == h:
            out.append(f'unchanged: {title}')
            continue
        props = {
            '标题': {'title': [{'text': {'content': title[:1900]}}]},
            '摘要': {'rich_text': [{'text': {'content': md[:1800]}}]},
        }
        payload = {'parent': {'database_id': db_id}, 'properties': props}
        status, obj = kb_http.post_json('https://api.notion.com/v1/pages',
                                        payload, headers, timeout=30)
        if status in (200, 201) and isinstance(obj, dict):
            sm[key] = {'page_id': obj.get('id', ''), 'hash': h, 'title': title}
            out.append(f'created: {title}')
        else:
            raise RuntimeError(f'notion 写入失败（{title}）：HTTP {status}')
    return out


def sync_yuque(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    from urllib.parse import quote
    token = os.environ.get('YUQUE_TOKEN')
    repo = (target.get('options') or {}).get('repo')
    if not token or not repo:
        raise RuntimeError('yuque 目标需要：环境变量 YUQUE_TOKEN + '
                           'add-target 时 --option repo=用户名/知识库。')
    base = 'https://www.yuque.com/api/v2'
    headers = {'X-Auth-Token': token}
    sm = _net_state(target, sync_maps).setdefault('docs', {})
    out = []
    for key, title, md in _doc_items(bundle):
        rec = sm.get(key) or {}
        h = _md5(md)
        if rec.get('slug') and rec.get('hash') == h:
            out.append(f'unchanged: {title}')
            continue
        if rec.get('slug'):
            slug = rec['slug']
            kb_http.put_json(f'{base}/repos/{quote(repo, safe="")}/docs/{slug}',
                             {'title': title, 'body': md, 'private': True}, headers)
            action = 'updated'
        else:
            slug = 'indexadvisor-' + _md5(key)[:10]
            _status, obj = kb_http.post_json(
                f'{base}/repos/{quote(repo, safe="")}/docs',
                {'title': title, 'slug': slug, 'format': 'markdown', 'body': md,
                 'private': True}, headers)
            slug = (obj.get('data') or {}).get('slug') or slug if isinstance(obj, dict) else slug
            action = 'created'
        sm[key] = {'slug': slug, 'hash': h, 'title': title}
        out.append(f'{action}: {title}')
    return out


def sync_siyuan(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    opts = target.get('options') or {}
    endpoint = (opts.get('endpoint') or os.environ.get('SIYUAN_ENDPOINT')
                or 'http://127.0.0.1:6806').rstrip('/')
    notebook = opts.get('notebook')
    if not notebook:
        raise RuntimeError('siyuan 目标需要 --option notebook=笔记本ID。')
    headers = {}
    token = opts.get('token') or os.environ.get('SIYUAN_TOKEN')
    if token:
        headers['Authorization'] = f'Token {token}'

    def post(path, body):
        _status, obj = kb_http.post_json(endpoint + path, body, headers, timeout=15)
        if not isinstance(obj, dict) or obj.get('code') not in (0, None):
            msg = obj.get('msg') if isinstance(obj, dict) else str(obj)[:200]
            raise RuntimeError(f'思源 {path} 失败：{msg}')
        return obj.get('data')

    sm = _net_state(target, sync_maps).setdefault('docs', {})
    out = []
    for key, title, md in _doc_items(bundle):
        if key.startswith('index:'):
            sub = '指数卡'
        elif key.startswith('digest:'):
            sub = '晨报'
        elif key.startswith('compare:'):
            sub = '对比'
        elif key.startswith('policy:'):
            sub = '政策'
        elif key == 'plan':
            sub = '方案'
        else:
            sub = ''
        path_ = f'/指数投资/{sub}/{title}.md' if sub else f'/指数投资/{title}.md'
        rec = sm.get(key) or {}
        h = _md5(md)
        if rec.get('doc_id') and rec.get('hash') == h:
            out.append(f'unchanged: {title}')
            continue
        doc_id = rec.get('doc_id')
        action = 'created'
        if doc_id:
            try:
                post('/api/block/updateBlock', {'id': doc_id, 'dataType': 'markdown', 'data': md})
                action = 'updated'
            except RuntimeError:
                doc_id, action = None, 'recreated'
        if not doc_id:
            doc_id = post('/api/filetree/createDocWithMd',
                          {'notebook': notebook, 'path': path_, 'markdown': md})
        sm[key] = {'doc_id': doc_id, 'hash': h, 'path': path_}
        out.append(f'{action}: {title}')
    return out


def sync_flomo(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    webhook = (target.get('options') or {}).get('webhook') or os.environ.get('FLOMO_WEBHOOK')
    if not webhook:
        raise RuntimeError('flomo 目标需要：环境变量 FLOMO_WEBHOOK 或 --option webhook=...')
    sm = _net_state(target, sync_maps).setdefault('memos', {})
    cards = []
    if 'digest' in bundle:
        cards.append((f'digest:{bundle["digest"]["date"]}',
                      f'{bundle["digest"]["date"]} 指数定投晨报', bundle['digest']['md']))
    if 'moc' in bundle:
        cards.append(('moc', '指数投资MOC', bundle['moc']['md']))
    out = []
    for key, title, md in cards:
        h = _md5(md)
        if (sm.get(key) or {}).get('hash') == h:
            out.append(f'unchanged: {title}')
            continue
        content = '#指数投资\n\n' + md
        if len(content) > 8000:
            content = content[:8000] + '\n\n…（已截断）'
        _status, obj = kb_http.post_json(webhook, {'content': content}, timeout=15)
        code = obj.get('code') if isinstance(obj, dict) else -1
        if code != 0:
            msg = obj.get('message') if isinstance(obj, dict) else str(obj)[:200]
            raise RuntimeError(f'flomo 写入失败：{msg}')
        sm[key] = {'hash': h, 'title': title}
        out.append(f'sent: {title}')
    return out


# ---------------------------------------------------------------- 注册表
def sync_target(target: Dict, bundle: Dict, sync_maps=None) -> List[str]:
    t = target.get('type')
    if t in ('markdown', 'obsidian'):
        return sync_markdown(target, bundle, wikilinks=(t == 'obsidian'))
    if t == 'sqlite':
        return sync_sqlite(target, bundle)
    if t == 'json':
        return sync_json(target, bundle)
    if t == 'csv':
        return sync_csv(target, bundle)
    if t == 'ima':
        return sync_ima(target, bundle, sync_maps)
    if t == 'dify':
        return sync_dify(target, bundle, sync_maps)
    if t == 'notion':
        return sync_notion(target, bundle, sync_maps)
    if t == 'yuque':
        return sync_yuque(target, bundle, sync_maps)
    if t == 'siyuan':
        return sync_siyuan(target, bundle, sync_maps)
    if t == 'flomo':
        return sync_flomo(target, bundle, sync_maps)
    raise RuntimeError(f'未知目标类型 {t}，支持：{"/".join(TARGET_TYPES)}')

# -*- coding: utf-8 -*-
"""kb_sync.py — 知识库同步引擎：目标管理 + bundle 构建 + 失败隔离。

状态文件 ~/.index-advisor/kb_state.json（INDEX_ADVISOR_KB_STATE 可覆盖）：
  targets / sync_state（联网幂等映射）/ last_sync
"""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Tuple

sys.dont_write_bytecode = True

_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import knowledge_base_kb_adapters as kb_adapters
import knowledge_base_kb_render as kb_render


def state_dir() -> str:
    from utils_paths import kb_state_path
    return str(kb_state_path().parent)


def _state_path() -> str:
    from utils_paths import kb_state_path
    return str(kb_state_path())


def _today() -> str:
    return datetime.date.today().isoformat()


def load_state() -> Dict[str, Any]:
    p = _state_path()
    if not os.path.exists(p):
        return {'targets': [], 'sync_state': {}, 'last_sync': ''}
    try:
        with open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError, ValueError):
        return {'targets': [], 'sync_state': {}, 'last_sync': ''}
    if not isinstance(data, dict):
        return {'targets': [], 'sync_state': {}, 'last_sync': ''}
    data.setdefault('targets', [])
    data.setdefault('sync_state', {})
    return data


def save_state(state: Dict[str, Any]) -> None:
    p = _state_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 目标管理
def add_target(name: str, type_: str, path: str = '',
               options: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    name = str(name or '').strip()
    if not name:
        return {'success': False, 'error': '目标名称不能为空'}
    if type_ not in kb_adapters.TARGET_TYPES:
        return {'success': False,
                'error': f'未知类型 {type_}，支持：{"/".join(kb_adapters.TARGET_TYPES)}'}
    if type_ not in kb_adapters.NET_TYPES and not path:
        return {'success': False, 'error': f'{type_} 目标需要 path（目录或 sqlite 文件）'}
    st = load_state()
    if any(t['name'] == name for t in st['targets']):
        return {'success': False, 'error': f'目标 {name} 已存在（remove 后可重建）'}
    st['targets'].append({'name': name, 'type': type_, 'path': path or '',
                          'options': dict(options or {}), 'created': _today()})
    save_state(st)
    return {'success': True, 'target': st['targets'][-1], 'total': len(st['targets'])}


def remove_target(name: str) -> Dict[str, Any]:
    st = load_state()
    before = len(st['targets'])
    st['targets'] = [t for t in st['targets'] if t['name'] != name]
    st['sync_state'].pop(name, None)
    if len(st['targets']) == before:
        return {'success': False, 'error': f'未找到目标 {name}'}
    save_state(st)
    return {'success': True, 'removed': name, 'total': len(st['targets'])}


_SECRET_KEY = re.compile(r'(token|password|secret|apikey|api_key|cookie)', re.I)


def _redact(options: Dict[str, str]) -> Dict[str, str]:
    """敏感键打码：token/password/secret/key/cookie 只留首尾各2字符。"""
    out = {}
    for k, v in (options or {}).items():
        v = str(v or '')
        out[k] = (v if not _SECRET_KEY.search(k) or len(v) <= 4
                  else v[:2] + '***' + v[-2:])
    return out


def list_targets() -> List[Dict[str, Any]]:
    out = []
    for t in load_state()['targets']:
        out.append({'name': t['name'], 'type': t['type'],
                    'path': t.get('path') or '', 'options': _redact(t.get('options') or {}),
                    'created': t.get('created', ''),
                    'net': t['type'] in kb_adapters.NET_TYPES})
    return out


# ---------------------------------------------------------------- bundle 构建
def build_bundle(payload: Dict, what: Optional[List[str]] = None) -> Dict[str, Any]:
    """分析结果 dict → 渲染好的知识库 bundle。

    payload 支持（均为可选，按 what 取用）：
      valuations_cards: [{'code','name','valuation','profile','signal'}...] 指数卡输入
      signals: 晨报信号列表; erp_note
      compare: compare_indices() 结果; plan: build_plan() 结果; policy: analyze_policy() 结果
    """
    what = what or ['indices', 'digest', 'compare', 'plan', 'policy', 'moc']
    date_str = payload.get('date') or _today()
    meta = {'date': date_str, 'generated': _today()}
    bundle: Dict[str, Any] = {'meta': meta, 'payload': payload}

    if 'indices' in what:
        cards = []
        for c in (payload.get('valuation_cards') or [])[:100]:
            cards.append({'code': str(c.get('code', '')), 'name': c.get('name', '') or '',
                          'md': kb_render.render_index_card(
                              c.get('valuation', {}), c.get('profile'),
                              c.get('signal'), c.get('tracking_note', ''))})
        if cards:
            bundle['indices'] = cards
    if 'digest' in what and payload.get('signals'):
        bundle['digest'] = {'date': date_str,
                            'md': kb_render.render_daily_digest(payload['signals'],
                                                                payload.get('erp_note', ''))}
    if 'compare' in what and payload.get('compare'):
        bundle['compare'] = {'md': kb_render.render_compare_note(
            payload['compare'], payload.get('compare_title') or '')}
    if 'plan' in what and payload.get('plan'):
        bundle['plan'] = {'md': kb_render.render_plan_note(payload['plan'])}
    if 'policy' in what and payload.get('policy'):
        bundle['policy'] = {'md': kb_render.render_policy_note(
            payload['policy'], payload.get('policy_text', ''))}
    if 'moc' in what:
        cards_for_moc = [{'code': c.get('code'), 'name': c.get('name')}
                         for c in (payload.get('valuation_cards') or [])]
        bundle['moc'] = {'md': kb_render.render_moc([date_str], cards_for_moc)}
    has_content = bool(bundle.get('indices') or bundle.get('digest')
                       or bundle.get('compare') or bundle.get('plan')
                       or bundle.get('policy'))
    if not has_content:
        return {}
    return bundle


# ---------------------------------------------------------------- 同步
def run_sync(targets: List[Dict], bundle: Dict,
             sync_maps: Dict) -> Tuple[List[str], List[str], Dict[str, List[str]]]:
    ok, failed, details = [], [], {}
    for t in targets:
        try:
            files = kb_adapters.sync_target(t, bundle, sync_maps)
        except Exception as e:  # noqa: BLE001 - 失败隔离
            failed.append(t['name'])
            details[t['name']] = [f'❌ {type(e).__name__}: {e}']
            continue
        ok.append(t['name'])
        details[t['name']] = [str(f) for f in files]
    return ok, failed, details


def sync(payload: Dict, target: str = '', what: Optional[List[str]] = None,
         targets_override: Optional[List[Dict]] = None) -> Dict[str, Any]:
    if targets_override is None:
        st = load_state()
        all_targets = st['targets']
        if not all_targets:
            return {'success': False,
                    'error': '还没有知识库目标，先 kb_cli.py add-target 登记目标（类型支持 '
                             + '/'.join(kb_adapters.TARGET_TYPES) + '）'}
        targets = [t for t in all_targets if not target or t['name'] == target]
        if not targets:
            return {'success': False, 'error': f'未找到目标 {target}'}
    else:
        targets = [t for t in targets_override if not target or t['name'] == target]
        if not targets:
            return {'success': False, 'error': f'未找到目标 {target}'}
    bundle = build_bundle(payload, what)
    if not bundle:
        return {'success': False, 'error': '没有可写入的内容（payload为空或缺少可渲染部分）'}
    st = load_state()
    sync_maps = st.setdefault('sync_state', {})
    ok, failed, details = run_sync(targets, bundle, sync_maps)
    if ok:
        st['last_sync'] = _today()
    save_state(st)
    return {'success': bool(ok), 'ok': ok, 'failed': failed, 'details': details,
            'what': what or ['indices', 'digest', 'moc'],
            'date': bundle['meta']['date']}

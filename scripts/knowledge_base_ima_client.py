# -*- coding: utf-8 -*-
"""ima_client.py — 腾讯 ima 知识库 OpenAPI 零依赖客户端（index-advisor 适配版）

接口对齐官方 ima-skill（笔记: openapi/note/v1，知识库: openapi/wiki/v1）：
  - 头键名小写原样发送（http.client 不改写），凭证只发给 ima.qq.com；
  - 笔记只有 import_doc（新建）/ append_doc（追加）→ write_note() 用
    「note_id 映射 + 内容哈希」幂等：未变跳过、变了追加更新段；
  - 超限（100009）自动分块；20002 限频 → ImaError(kind='rate')，按 pace 节流。

凭证优先级：入参 → IMA_CLIENT_ID/IMA_API_KEY → IMA_OPENAPI_CLIENTID/
IMA_OPENAPI_APIKEY → ~/.config/ima/{client_id,api_key}。
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import sys
import time

sys.dont_write_bytecode = True

try:
    import knowledge_base_kb_http as kb_http
except ImportError:  # 直跑
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import knowledge_base_kb_http as kb_http

NOTE_CHUNK = 30000
PAGE_LIMIT = 50
SEARCH_LIMIT = 20
MAX_PAGES = 10


class ImaError(Exception):
    """kind: business / rate / auth / http / network / program。"""

    def __init__(self, code, msg, kind='business'):
        self.code, self.msg, self.kind = code, msg, kind
        super().__init__(f'[{kind}:{code}] {msg}')


def _read_file(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def resolve_credentials(client_id=None, api_key=None):
    cid = client_id or os.environ.get('IMA_CLIENT_ID') or os.environ.get('IMA_OPENAPI_CLIENTID')
    key = api_key or os.environ.get('IMA_API_KEY') or os.environ.get('IMA_OPENAPI_APIKEY')
    cfg = os.path.join(os.path.expanduser('~'), '.config', 'ima')
    if not cid:
        cid = _read_file(os.path.join(cfg, 'client_id'))
    if not key:
        key = _read_file(os.path.join(cfg, 'api_key'))
    if not cid or not key:
        raise ImaError(-1, '缺少 IMA 凭证：设置环境变量 IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY，'
                           '或在 ~/.config/ima/{client_id,api_key} 放置凭证'
                           '（ima.qq.com/agent-interface 获取）。', kind='program')
    return cid, key


class ImaClient:
    def __init__(self, client_id=None, api_key=None, base_url=None,
                 pace=None, timeout=30, sleep=None):
        self.client_id, self.api_key = resolve_credentials(client_id, api_key)
        self.base_url = (base_url or os.environ.get('IMA_BASE_URL') or 'https://ima.qq.com').rstrip('/')
        if pace is None:
            pace = os.environ.get('INDEX_ADVISOR_IMA_PACE', '0.35')
        self.pace = float(pace)
        self.timeout = timeout
        self._sleep = sleep or time.sleep
        self._last = 0.0

    # ---------------------------------------------------------------- 底层
    def post(self, api_path, body=None):
        wait = self.pace - (time.time() - self._last)
        if wait > 0:
            self._sleep(wait)
        headers = {
            'ima-openapi-clientid': self.client_id,
            'ima-openapi-apikey': self.api_key,
            'ima-openapi-ctx': 'skill_version=index-advisor',
            'Accept': 'application/json',
        }
        self._last = time.time()
        try:
            _status, obj = kb_http.post_json(f'{self.base_url}/{api_path.lstrip("/")}',
                                             body or {}, headers, self.timeout)
        except kb_http.HttpError as e:
            raise ImaError(e.status, str(e), kind='http')
        except OSError as e:
            raise ImaError(-1, f'网络错误：{e}（检查网络/代理后重试）', kind='network')
        if isinstance(obj, dict) and obj.get('code') == 0:
            return obj.get('data') if obj.get('data') is not None else {}
        code = obj.get('code') if isinstance(obj, dict) else 'non-json'
        msg = obj.get('msg') if isinstance(obj, dict) else str(obj)[:200]
        if code == 20002:
            kind = 'rate'
        elif code == 20004:
            kind = 'auth'
        else:
            kind = 'business'
        raise ImaError(code, f'{msg}（api={api_path}）', kind=kind)

    def _paged(self, api_path, body, list_key):
        out, cursor = [], ''
        for _ in range(MAX_PAGES):
            data = self.post(api_path, {**body, 'cursor': cursor})
            out.extend(data.get(list_key) or [])
            if data.get('is_end') or not data.get('next_cursor'):
                break
            cursor = data['next_cursor']
        return out

    # ---------------------------------------------------------------- 笔记
    def import_doc(self, title, content, folder_id=None):
        body = {'content_format': 1, 'title': title, 'content': content}
        if folder_id:
            body['folder_id'] = folder_id
        data = self.post('openapi/note/v1/import_doc', body)
        return data.get('note_id')

    def append_doc(self, note_id, content):
        data = self.post('openapi/note/v1/append_doc',
                         {'note_id': str(note_id), 'content_format': 1, 'content': content})
        return data.get('note_id') or note_id

    def get_doc_content(self, note_id, plain=True):
        data = self.post('openapi/note/v1/get_doc_content',
                         {'note_id': str(note_id), 'target_content_format': 0 if plain else 1})
        return data.get('content') or ''

    def search_note(self, query, by_content=False, limit=SEARCH_LIMIT):
        body = {'search_type': 1 if by_content else 0,
                'query_info': {'content': query} if by_content else {'title': query},
                'start': 0, 'end': min(limit, SEARCH_LIMIT)}
        infos = self.post('openapi/note/v1/search_note', body).get('search_note_infos') or []
        return [it.get('note_book_info') or {} for it in infos]

    def list_notebook(self, limit=PAGE_LIMIT):
        out, cursor = [], '0'
        for _ in range(MAX_PAGES):
            data = self.post('openapi/note/v1/list_notebook', {'cursor': cursor, 'limit': limit})
            out.extend(data.get('note_folder_infos') or [])
            if data.get('is_end') or not data.get('next_cursor'):
                break
            cursor = data['next_cursor']
        return out

    # ---------------------------------------------------------------- 知识库
    def search_knowledge_base(self, query='', limit=SEARCH_LIMIT):
        return self._paged('openapi/wiki/v1/search_knowledge_base',
                           {'query': query or '', 'limit': min(limit, SEARCH_LIMIT)}, 'info_list')

    def addable_knowledge_bases(self, limit=PAGE_LIMIT):
        return self._paged('openapi/wiki/v1/get_addable_knowledge_base_list',
                           {'limit': limit}, 'info_list')

    def search_knowledge(self, kb_id, query, limit=SEARCH_LIMIT):
        return self._paged('openapi/wiki/v1/search_knowledge',
                           {'query': query, 'knowledge_base_id': kb_id,
                            'limit': min(limit, SEARCH_LIMIT)},
                           'info_list')

    def add_note_to_kb(self, note_id, title, kb_id):
        data = self.post('openapi/wiki/v1/add_knowledge',
                         {'media_type': 11, 'note_info': {'content_id': str(note_id)},
                          'title': title, 'knowledge_base_id': kb_id})
        return data.get('media_id') or ''

    # ---------------------------------------------------------------- 幂等写入
    @staticmethod
    def content_hash(md):
        return hashlib.md5(md.encode('utf-8')).hexdigest()

    def _import_chunked(self, title, md, folder_id=None):
        nid = None
        for i in range(0, len(md), NOTE_CHUNK):
            chunk = md[i:i + NOTE_CHUNK]
            if nid is None:
                nid = self.import_doc(title, f'# {title}\n\n{chunk}' if not md.startswith('# ') else chunk,
                                      folder_id)
                if not nid:
                    raise ImaError(-1, 'import_doc 未返回 note_id', kind='business')
            else:
                self.append_doc(nid, chunk)
        return nid

    def _append_chunked(self, note_id, md):
        for i in range(0, len(md), NOTE_CHUNK):
            self.append_doc(note_id, md[i:i + NOTE_CHUNK])

    def write_note(self, title, md, prev=None, today=None, folder_id=None):
        """幂等写一篇笔记，返回 (action, note_id, hash)，action ∈ created/updated/unchanged。"""
        today = today or datetime.date.today().isoformat()
        h = self.content_hash(md)
        prev = prev or {}
        if prev.get('note_id') and prev.get('hash') == h:
            return 'unchanged', prev['note_id'], h
        if prev.get('note_id'):
            self._append_chunked(prev['note_id'], f'\n\n---\n\n## 🔄 更新（{today}）\n\n{md}')
            return 'updated', prev['note_id'], h
        return 'created', self._import_chunked(title, md, folder_id), h


def main(argv=None):
    ap = argparse.ArgumentParser(description='IMA OpenAPI 连通性探针')
    ap.add_argument('action', nargs='?', default='probe', choices=['probe'])
    ap.add_argument('query', nargs='?', default='', help='搜索词（默认看全部知识库）')
    ap.add_argument('--kb', default=None)
    ap.add_argument('--pace', default=None)
    args = ap.parse_args(argv)
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
    except Exception:  # noqa: BLE001
        pass
    try:
        client = ImaClient(pace=args.pace)
        kbs = client.search_knowledge_base(args.query)
        print(f'📚 知识库 {len(kbs)} 个：')
        for kb in kbs:
            print(f'- {kb.get("kb_name")}（{kb.get("base_type")}）{kb.get("kb_id")}')
        addable = client.addable_knowledge_bases()
        print(f'\n✍️ 可添加的知识库 {len(addable)} 个')
        return 0
    except ImaError as e:
        print(f'❌ {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

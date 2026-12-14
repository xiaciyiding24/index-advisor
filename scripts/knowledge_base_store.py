# -*- coding: utf-8 -*-
"""SQLite 历史库：指数/ETF日线缓存、估值、ETF档案快照、分析运行记录、
方案与跟踪闭环。默认 ~/.index-advisor/db/index_history.db，WAL模式。

全部 upsert 幂等；空库可用；路径可经 INDEX_ADVISOR_DB_PATH 覆盖。
"""
import json
import sqlite3
from datetime import datetime

from utils_paths import db_path


def resolve_db_path() -> str:
    return str(db_path())


def connect(db_file: str = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_file or resolve_db_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def init_db(conn: sqlite3.Connection = None):
    own = conn is None
    conn = conn or connect()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS index_daily(
        index_code TEXT NOT NULL, date TEXT NOT NULL,
        open REAL, high REAL, low REAL, close REAL, volume REAL, amount REAL,
        PRIMARY KEY(index_code, date));
    CREATE TABLE IF NOT EXISTS etf_daily(
        etf_code TEXT NOT NULL, date TEXT NOT NULL,
        open REAL, high REAL, low REAL, close REAL, volume REAL, amount REAL, nav REAL,
        PRIMARY KEY(etf_code, date));
    CREATE TABLE IF NOT EXISTS valuations(
        index_code TEXT NOT NULL, date TEXT NOT NULL,
        pe_ttm REAL, pe_static REAL, pb REAL, div_yield REAL,
        PRIMARY KEY(index_code, date));
    CREATE TABLE IF NOT EXISTS etf_meta(
        code TEXT PRIMARY KEY, name TEXT, index_code TEXT, company TEXT,
        mgmt_fee REAL, custody_fee REAL, scale_yi REAL, nav REAL,
        premium_pct REAL, as_of TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS analysis_runs(
        run_id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_date TEXT, run_type TEXT, params_json TEXT, summary_json TEXT,
        output_path TEXT, generated_at TEXT);
    CREATE TABLE IF NOT EXISTS plans(
        plan_id TEXT PRIMARY KEY, name TEXT, created_date TEXT, risk_level TEXT,
        config_json TEXT, holdings_json TEXT, status TEXT DEFAULT 'active');
    CREATE TABLE IF NOT EXISTS watch_items(
        item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        plan_id TEXT, code TEXT, code_type TEXT, name TEXT,
        first_date TEXT, first_price REAL, note TEXT,
        status TEXT DEFAULT 'open');
    CREATE TABLE IF NOT EXISTS watch_checks(
        check_id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER, check_date TEXT, price REAL, return_pct REAL, verdict TEXT);
    CREATE INDEX IF NOT EXISTS idx_watch_items_code ON watch_items(code);
    """)
    conn.commit()
    if own:
        conn.close()


# ── 日线/估值缓存 ────────────────────────────────────────────

def upsert_index_daily(index_code: str, rows: list, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.executemany(
        "INSERT OR REPLACE INTO index_daily VALUES(?,?,?,?,?,?,?,?)",
        [(index_code, r["date"], r.get("open"), r.get("high"), r.get("low"),
          r.get("close"), r.get("volume"), r.get("amount")) for r in rows])
    conn.commit()
    if own:
        conn.close()


def get_index_daily(index_code: str, start: str = None, end: str = None, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT * FROM index_daily WHERE index_code=?", [index_code]
    if start:
        sql += " AND date>=?"
        args.append(start)
    if end:
        sql += " AND date<=?"
        args.append(end)
    sql += " ORDER BY date"
    rows = [dict(r) for r in conn.execute(sql, args)]
    if own:
        conn.close()
    return rows


def upsert_etf_daily(etf_code: str, rows: list, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.executemany(
        "INSERT OR REPLACE INTO etf_daily VALUES(?,?,?,?,?,?,?,?,?)",
        [(etf_code, r["date"], r.get("open"), r.get("high"), r.get("low"),
          r.get("close"), r.get("volume"), r.get("amount"), r.get("nav")) for r in rows])
    conn.commit()
    if own:
        conn.close()


def get_etf_daily(etf_code: str, start: str = None, end: str = None, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT * FROM etf_daily WHERE etf_code=?", [etf_code]
    if start:
        sql += " AND date>=?"
        args.append(start)
    if end:
        sql += " AND date<=?"
        args.append(end)
    sql += " ORDER BY date"
    rows = [dict(r) for r in conn.execute(sql, args)]
    if own:
        conn.close()
    return rows


def save_valuations(index_code: str, rows: list, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.executemany(
        "INSERT OR REPLACE INTO valuations VALUES(?,?,?,?,?,?)",
        [(index_code, r["date"], r.get("pe_ttm"), r.get("pe_static"),
          r.get("pb"), r.get("div_yield")) for r in rows])
    conn.commit()
    if own:
        conn.close()


def get_valuations(index_code: str, start: str = None, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT * FROM valuations WHERE index_code=?", [index_code]
    if start:
        sql += " AND date>=?"
        args.append(start)
    sql += " ORDER BY date"
    rows = [dict(r) for r in conn.execute(sql, args)]
    if own:
        conn.close()
    return rows


# ── ETF档案快照 ──────────────────────────────────────────────

def save_etf_meta(etf: dict, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.execute(
        "INSERT OR REPLACE INTO etf_meta VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (etf["code"], etf.get("name"), etf.get("index_code"), etf.get("company"),
         etf.get("mgmt_fee"), etf.get("custody_fee"), etf.get("scale_yi"),
         etf.get("nav"), etf.get("premium_pct"), etf.get("as_of"),
         datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    if own:
        conn.close()


def get_etf_meta(code: str, conn=None):
    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT * FROM etf_meta WHERE code=?", (code,)).fetchone()
    if own:
        conn.close()
    return dict(row) if row else None


# ── 分析运行记录 ─────────────────────────────────────────────

def save_run(run_type: str, params: dict, summary: dict, output_path: str = None,
             run_date: str = None, conn=None) -> int:
    own = conn is None
    conn = conn or connect()
    cur = conn.execute(
        "INSERT INTO analysis_runs(run_date, run_type, params_json, summary_json, output_path, generated_at)"
        " VALUES(?,?,?,?,?,?)",
        (run_date, run_type, json.dumps(params, ensure_ascii=False, default=str),
         json.dumps(summary, ensure_ascii=False, default=str), output_path,
         datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    rid = cur.lastrowid
    if own:
        conn.close()
    return rid


def list_runs(run_type: str = None, limit: int = 50, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT * FROM analysis_runs", []
    if run_type:
        sql += " WHERE run_type=?"
        args.append(run_type)
    sql += " ORDER BY run_id DESC LIMIT ?"
    args.append(limit)
    rows = []
    for r in conn.execute(sql, args):
        d = dict(r)
        for k in ("params_json", "summary_json"):
            try:
                d[k.replace("_json", "")] = json.loads(d.pop(k))
            except Exception:
                d[k.replace("_json", "")] = d.pop(k)
        rows.append(d)
    if own:
        conn.close()
    return rows


# ── 方案与跟踪闭环 ───────────────────────────────────────────

def save_plan(plan: dict, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.execute(
        "INSERT OR REPLACE INTO plans VALUES(?,?,?,?,?,?,?)",
        (plan["plan_id"], plan.get("name"), plan.get("created_date"),
         plan.get("risk_level"), json.dumps(plan.get("config", {}), ensure_ascii=False),
         json.dumps(plan.get("holdings", []), ensure_ascii=False),
         plan.get("status", "active")))
    conn.commit()
    if own:
        conn.close()


def get_plan(plan_id: str, conn=None):
    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT * FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
    if own:
        conn.close()
    if not row:
        return None
    d = dict(row)
    for k in ("config_json", "holdings_json"):
        try:
            d[k[:-5]] = json.loads(d.pop(k))
        except Exception:
            d[k[:-5]] = d.pop(k)
    return d


def list_plans(status: str = None, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT plan_id, name, created_date, risk_level, status FROM plans", []
    if status:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY created_date DESC"
    rows = [dict(r) for r in conn.execute(sql, args)]
    if own:
        conn.close()
    return rows


def update_plan_status(plan_id: str, status: str, conn=None):
    own = conn is None
    conn = conn or connect()
    conn.execute("UPDATE plans SET status=? WHERE plan_id=?", (status, plan_id))
    conn.commit()
    if own:
        conn.close()


def add_watch(plan_id: str, code: str, code_type: str, name: str,
              first_date: str, first_price: float, note: str = "", conn=None) -> int:
    own = conn is None
    conn = conn or connect()
    cur = conn.execute(
        "INSERT INTO watch_items(plan_id, code, code_type, name, first_date, first_price, note)"
        " VALUES(?,?,?,?,?,?,?)",
        (plan_id, code, code_type, name, first_date, first_price, note))
    conn.commit()
    item_id = cur.lastrowid
    if own:
        conn.close()
    return item_id


def get_watch_items(status: str = None, plan_id: str = None, conn=None) -> list:
    own = conn is None
    conn = conn or connect()
    sql, args = "SELECT * FROM watch_items WHERE 1=1", []
    if status:
        sql += " AND status=?"
        args.append(status)
    if plan_id:
        sql += " AND plan_id=?"
        args.append(plan_id)
    sql += " ORDER BY item_id"
    rows = [dict(r) for r in conn.execute(sql, args)]
    if own:
        conn.close()
    return rows


def record_watch_check(item_id: int, check_date: str, price: float,
                       pass_threshold: float = 5.0, fail_threshold: float = -10.0,
                       min_days: int = 5, first_date: str = None, conn=None) -> dict:
    """回看一条跟踪项：按收益率给结论（达标/失败/观察中/数据不足）。"""
    from datetime import date as _date

    def _days_between(d1: str, d2: str) -> int:
        try:
            fmt = lambda s: _date(*map(int, s[:10].split("-")))
            return (fmt(d2) - fmt(d1)).days
        except Exception:
            return 0

    own = conn is None
    conn = conn or connect()
    row = conn.execute("SELECT * FROM watch_items WHERE item_id=?", (item_id,)).fetchone()
    if not row:
        if own:
            conn.close()
        return {"item_id": item_id, "verdict": "数据不足", "return_pct": None}
    first_price = row["first_price"] or price
    ret = (price / first_price - 1) * 100 if first_price else None
    days = _days_between(row["first_date"] or first_date or check_date, check_date)
    if ret is None:
        verdict = "数据不足"
    elif days < min_days:
        verdict = "观察中(未满最短持有期)"
    elif ret >= pass_threshold:
        verdict = "达标"
    elif ret <= fail_threshold:
        verdict = "失败"
    else:
        verdict = "观察中"
    conn.execute(
        "INSERT INTO watch_checks(item_id, check_date, price, return_pct, verdict) VALUES(?,?,?,?,?)",
        (item_id, check_date, price, round(ret, 4) if ret is not None else None, verdict))
    conn.commit()
    if own:
        conn.close()
    return {"item_id": item_id, "code": row["code"], "check_date": check_date,
            "price": price, "first_price": first_price,
            "return_pct": round(ret, 4) if ret is not None else None,
            "days": days, "verdict": verdict}


def close_watch(item_id: int, status: str = "closed", conn=None):
    own = conn is None
    conn = conn or connect()
    conn.execute("UPDATE watch_items SET status=? WHERE item_id=?", (status, item_id))
    conn.commit()
    if own:
        conn.close()


# ── 统计/清理 ────────────────────────────────────────────────

def stats(conn=None) -> dict:
    own = conn is None
    conn = conn or connect()
    out = {}
    for t in ("index_daily", "etf_daily", "valuations", "etf_meta",
              "analysis_runs", "plans", "watch_items", "watch_checks"):
        out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    if own:
        conn.close()
    return out


def purge(before_date: str, conn=None) -> int:
    """删除指定日期前的日线/估值缓存（保留运行记录与方案）。"""
    own = conn is None
    conn = conn or connect()
    n = 0
    for sql in ("DELETE FROM index_daily WHERE date<?",
                "DELETE FROM etf_daily WHERE date<?",
                "DELETE FROM valuations WHERE date<?"):
        cur = conn.execute(sql, (before_date,))
        n += cur.rowcount
    conn.commit()
    if own:
        conn.close()
    return n


if __name__ == "__main__":
    init_db()
    print(json.dumps(stats(), ensure_ascii=False, indent=2))

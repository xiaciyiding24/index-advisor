# -*- coding: utf-8 -*-
"""M6 集成测试：SKILL.md frontmatter规则 + CLI + MCP注册 + 交付守门。"""
import io
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_cli(args, backend="demo"):
    env = dict(os.environ, INDEX_ADVISOR_BACKEND=backend, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "index_cli.py")] + args,
                       capture_output=True, text=True, encoding="utf-8", env=env,
                       timeout=180)
    return r


# ── SKILL.md frontmatter（上传解析器契约）──────────────────────

def test_skill_frontmatter_rules():
    text = io.open(ROOT / "SKILL.md", encoding="utf-8").read()
    assert text.startswith("---\n")
    fm = text.split("---\n")[1]
    # 裸semver version（无引号）
    assert re.search(r"^version:\s*(\d+\.\d+\.\d+)\s*$", fm, re.M)
    # 必备展示字段
    for key in ("name", "display_name", "display_name_en", "description_zh",
                "description_en", "description", "tags"):
        assert re.search(rf"^{key}:", fm, re.M), key
    # 含ASCII冒号的值必须双引号
    for line in fm.split("\n"):
        if re.match(r"^(description_zh|description_en):", line):
            assert line.split(":", 1)[1].strip().startswith('"'), line
    # 触发词
    assert "Triggers include:" in text or "触发词" in fm


def test_skill_version_matches():
    text = io.open(ROOT / "SKILL.md", encoding="utf-8").read()
    m = re.search(r"^version:\s*(\d+\.\d+\.\d+)", text, re.M)
    assert m and m.group(1) == "1.2.0"
    assert "v1.2" in text


# ── CLI 冒烟（子进程级，demo后端）─────────────────────────────

def test_cli_indices_and_json():
    r = _run_cli(["indices", "宽基", "--json"])
    assert r.returncode == 0
    import json
    rows = json.loads(r.stdout)
    assert len(rows) >= 15 and rows[0]["code"]


def test_cli_valuation():
    r = _run_cli(["valuation", "000300", "--json"])
    assert r.returncode == 0
    import json
    data = json.loads(r.stdout)
    assert data["tier"] and data["pe_ttm"]


def test_cli_etf_selection():
    r = _run_cli(["etf", "000300", "--json"])
    assert r.returncode == 0
    import json
    data = json.loads(r.stdout)
    assert data["ok"] and data["recommendation"]


def test_cli_compare_md_report():
    r = _run_cli(["compare", "000300", "399006", "--md"])
    assert r.returncode == 0
    assert "report_path" in r.stdout


def test_cli_plan():
    r = _run_cli(["plan", "--risk", "balanced", "--satellites", "399986", "--json"])
    assert r.returncode == 0
    import json
    plan = json.loads(r.stdout)
    assert plan["ok"] and any(p["role"] == "gold" for p in plan["positions"])


def test_cli_report_four_formats():
    r = _run_cli(["report", "000300", "--formats", "md,html"])
    assert r.returncode == 0
    import json
    out = json.loads(r.stdout)
    assert "md" in out["reports"] and "html" in out["reports"]
    assert os.path.exists(out["reports"]["md"])


# ── MCP server ───────────────────────────────────────────────

def test_mcp_tool_registry():
    sys.path.insert(0, str(ROOT / "scripts"))
    import mcp_server
    assert len(mcp_server._TOOLS) == 42
    required = {"list_indices", "get_valuation", "get_expected_return",
                "run_montecarlo", "select_etf", "get_tracking_error",
                "compare_etf_companies", "get_feeder_report", "analyze_policy",
                "build_plan", "backtest_dca", "generate_report", "check_watch"}
    assert required <= set(mcp_server._TOOLS)
    for name, fn in mcp_server._TOOLS.items():
        schema = fn._input_schema
        assert schema["type"] == "object" and "properties" in schema


def test_mcp_tool_execution():
    sys.path.insert(0, str(ROOT / "scripts"))
    import asyncio
    import json
    import mcp_server

    async def _go():
        result = await mcp_server.call_tool("get_valuation", {"index_code": "000300"})
        return result[0].text

    text = asyncio.run(_go())
    data = json.loads(text)
    assert data["code"] == "000300" and data["tier"]


def test_mcp_tool_error_isolation():
    sys.path.insert(0, str(ROOT / "scripts"))
    import asyncio
    import json
    import mcp_server

    async def _go():
        result = await mcp_server.call_tool("get_valuation", {})
        return result[0].text

    data = json.loads(asyncio.run(_go()))
    assert data["ok"] is False and "error" in data


# ── 交付守门 ─────────────────────────────────────────────────

def test_package_size_under_3mb():
    # .git 不属于分发的技能包；克隆检查时不计入体积。
    total = sum(f.stat().st_size for f in ROOT.rglob("*")
                if f.is_file() and ".git" not in f.relative_to(ROOT).parts
                and "__pycache__" not in str(f)
                and ".pytest_cache" not in str(f))
    assert total < 3 * 1024 * 1024, f"包大小 {total/1e6:.2f}MB 超限"


def test_no_third_level_dirs():
    deep = [d for d in ROOT.rglob("*")
            if d.is_dir() and len(d.relative_to(ROOT).parts) >= 2
            and ".git" not in d.relative_to(ROOT).parts
            and "__pycache__" not in str(d) and ".pytest_cache" not in str(d)]
    assert deep == [], [str(d) for d in deep]


def test_no_binary_files():
    binaries = {".pyc", ".db", ".png", ".docx", ".xlsx", ".zip", ".pdf"}
    hits = [f for f in ROOT.rglob("*") if f.is_file() and f.suffix.lower() in binaries
            and f.relative_to(ROOT).as_posix() != "assets/cover.png"]
    assert hits == [], [str(f) for f in hits]

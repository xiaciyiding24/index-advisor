# -*- coding: utf-8 -*-
"""路径解析 — 全部在调用时读环境变量，保证测试可隔离。

约定：
  - 包内静态资源：skill根/data（种子目录）、skill根/sample（demo离线数据）
  - 运行时产物：~/.index-advisor/{db,cache,outputs} + kb_state.json
    （docx/xlsx/pptx 是二进制，必须放包外，避免上传被拒）
环境变量：
  INDEX_ADVISOR_HOME / INDEX_ADVISOR_DB_PATH / INDEX_ADVISOR_CACHE_DIR /
  INDEX_ADVISOR_OUTPUT_DIR / INDEX_ADVISOR_KB_STATE
"""
import os
from pathlib import Path

ENV_HOME = "INDEX_ADVISOR_HOME"


def skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def scripts_dir() -> Path:
    return skill_root() / "scripts"


def data_dir() -> Path:
    return skill_root() / "data"


def sample_dir() -> Path:
    return skill_root() / "sample"


def home_dir() -> Path:
    root = os.environ.get(ENV_HOME) or str(Path.home() / ".index-advisor")
    p = Path(root)
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    raw = os.environ.get("INDEX_ADVISOR_DB_PATH") or str(home_dir() / "db" / "index_history.db")
    p = Path(raw)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def cache_dir() -> Path:
    raw = os.environ.get("INDEX_ADVISOR_CACHE_DIR") or str(home_dir() / "cache")
    p = Path(raw)
    p.mkdir(parents=True, exist_ok=True)
    return p


def outputs_dir() -> Path:
    raw = os.environ.get("INDEX_ADVISOR_OUTPUT_DIR") or str(home_dir() / "outputs")
    p = Path(raw)
    p.mkdir(parents=True, exist_ok=True)
    return p


def kb_state_path() -> Path:
    return Path(os.environ.get("INDEX_ADVISOR_KB_STATE") or str(home_dir() / "kb_state.json"))

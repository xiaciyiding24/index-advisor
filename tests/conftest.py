# -*- coding: utf-8 -*-
"""测试全局设置：防.pyc、注入scripts路径、隔离运行时目录、默认demo后端。"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# 强制隔离（非setdefault）：即使用户环境已设 INDEX_ADVISOR_HOME 也不污染真实目录
os.environ["INDEX_ADVISOR_HOME"] = tempfile.mkdtemp(prefix="index-advisor-test-")
os.environ["INDEX_ADVISOR_BACKEND"] = "demo"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

# pytest断言重写会在conftest体执行前写conftest.pyc：导入后立即清掉包内__pycache__
for _pkg in (Path(__file__).resolve().parent, SCRIPTS):
    shutil.rmtree(_pkg / "__pycache__", ignore_errors=True)

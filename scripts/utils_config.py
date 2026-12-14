# -*- coding: utf-8 -*-
"""配置加载：内置默认 < 包config.yaml < 用户~/.index-advisor/config.yaml。

get("data_source.timeout_seconds", 30) 点路径取值；
配置文件缺失/PyYAML缺失时回退内置默认，保证demo模式零依赖可跑。
按文件mtime缓存解析结果，配置变更自动失效。
"""
import os
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - 环境无yaml时走内置默认
    yaml = None

from utils_paths import home_dir, skill_root

DEFAULTS = {
    "data_source": {
        "backend": "akshare",
        "timeout_seconds": 30,
        "max_retries": 3,
        "retry_base_delay": 1.0,
        "cache_ttl_minutes": {
            "index_daily": 720, "etf_daily": 720, "index_valuation": 1440,
            "etf_spot": 5, "index_spot": 5, "cons_weight": 43200,
            "stock_fundamental": 43200, "pe_history": 43200, "pb_history": 43200,
            "danjuan": 720, "fund_list": 1440,
            "fund_fees": 10080, "bond_yield": 720,
        },
    },
    "universe": {"categories": ["宽基", "行业", "主题", "策略", "风格", "跨境", "港股", "商品", "债券"]},
    "valuation": {
        "percentile_windows_years": [3, 5, 10, 0],
        "tiers": [
            {"max": 10, "label": "极度低估"}, {"max": 30, "label": "低估"},
            {"max": 70, "label": "合理"}, {"max": 90, "label": "高估"},
            {"max": 101, "label": "极度高估"},
        ],
        "erp_benchmark_yield": 1.0,
    },
    "expected_return": {
        "scenarios": {"optimistic": 0.75, "neutral": 0.50, "pessimistic": 0.25},
        "horizons_years": [1, 3, 5],
        "growth_lookback_years": 5,
    },
    "montecarlo": {"paths": 10000, "block_size": 20, "seed": 42},
    "backtest": {"dca_monthly_amount": 1000, "rebalance_band": 0.05},
    "etf_selection": {
        "weights": {"tracking": 0.35, "fee": 0.25, "scale": 0.25, "liquidity": 0.15},
        "min_scale_yi": 2.0, "min_daily_amount_wan": 1000, "tracking_error_good": 0.02,
    },
    "premium": {"warn_pct": 0.5, "danger_pct": 2.0},
    "quality": {"top_n_weights": 20, "min_weight_sum": 0.4},
    "portfolio": {"core_default": "000300", "core_max_weight": 0.7,
                  "single_satellite_max": 0.2, "max_positions": 8},
    "dca_tiers": [
        {"max": 10, "multiple": 2.0, "action": "双倍定投"},
        {"max": 30, "multiple": 1.5, "action": "加码定投"},
        {"max": 70, "multiple": 1.0, "action": "正常定投"},
        {"max": 90, "multiple": 0.5, "action": "减半定投"},
        {"max": 101, "multiple": 0.0, "action": "停止定投，持有观望"},
    ],
    "take_profit": {"percentile_exit": 90, "tranches": [0.3, 0.3, 0.4]},
    "report": {"formats": ["md", "xlsx", "docx", "html"]},
    "kb": {"default_note_types": ["index_card", "compare_note", "plan_note", "daily_digest"]},
}

_cache = {"key": None, "cfg": None}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _read_yaml(path: Path):
    if not path.exists() or yaml is None:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_config(force: bool = False) -> dict:
    global _cache
    pkg = skill_root() / "config.yaml"
    user = Path(os.environ.get("INDEX_ADVISOR_USER_CONFIG") or str(home_dir() / "config.yaml"))
    key = (str(pkg), pkg.stat().st_mtime if pkg.exists() else 0,
           str(user), user.stat().st_mtime if user.exists() else 0)
    if not force and _cache["key"] == key:
        return _cache["cfg"]
    cfg = _deep_merge(DEFAULTS, _read_yaml(pkg))
    cfg = _deep_merge(cfg, _read_yaml(user))
    _cache = {"key": key, "cfg": cfg}
    return cfg


def get(key: str, default=None):
    """点路径取值：get('montecarlo.paths') -> 10000"""
    node = load_config()
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def resolve_backend() -> str:
    env = os.environ.get("INDEX_ADVISOR_BACKEND")
    backend = (env or get("data_source.backend") or "akshare").strip().lower()
    if backend == "auto":
        backend = "akshare"
    return backend

# -*- coding: utf-8 -*-
"""M1 utils测试：配置合并/覆盖 + 网络韧性层。"""
import time

import utils_config
import utils_net
from utils_paths import home_dir


# ── 配置 ─────────────────────────────────────────────────────

def test_defaults_without_files(monkeypatch, tmp_path):
    """无任何yaml时回退内置默认。"""
    monkeypatch.setenv("INDEX_ADVISOR_HOME", str(tmp_path))
    (tmp_path / "config.yaml").unlink(missing_ok=True)
    cfg = utils_config.load_config(force=True)
    assert cfg["montecarlo"]["paths"] == 10000
    assert utils_config.get("montecarlo.paths") == 10000
    assert utils_config.get("no.such.key", "fb") == "fb"


def test_user_config_override(monkeypatch, tmp_path):
    monkeypatch.setenv("INDEX_ADVISOR_HOME", str(tmp_path))
    user = tmp_path / "config.yaml"
    user.write_text("montecarlo:\n  paths: 777\n", encoding="utf-8")
    monkeypatch.setenv("INDEX_ADVISOR_USER_CONFIG", str(user))
    assert utils_config.get("montecarlo.paths") == 777
    assert utils_config.get("montecarlo.block_size") == 20  # 未覆盖键保留默认
    monkeypatch.delenv("INDEX_ADVISOR_USER_CONFIG")


def test_package_config_loaded():
    """包内config.yaml的键与默认合并生效。"""
    cfg = utils_config.load_config(force=True)
    assert cfg["data_source"]["backend"] == "akshare"  # config.yaml里写的值
    assert cfg["etf_selection"]["min_scale_yi"] == 2.0


def test_get_dotted_paths():
    assert utils_config.get("valuation.tiers")[0]["label"] == "极度低估"
    assert utils_config.get("dca_tiers")[-1]["multiple"] == 0.0
    assert utils_config.get("take_profit.percentile_exit") == 90


# ── 网络韧性 ─────────────────────────────────────────────────

def test_call_with_timeout_ok():
    assert utils_net.call_with_timeout(lambda: 42, timeout=2) == 42


def test_call_with_timeout_raises():
    def slow():
        time.sleep(3)
        return 1
    try:
        utils_net.call_with_timeout(slow, timeout=0.3)
        raised = False
    except utils_net.NetworkTimeout:
        raised = True
    assert raised


def test_call_with_timeout_propagates_error():
    def boom():
        raise ValueError("x")
    try:
        utils_net.call_with_timeout(boom, timeout=2)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_robust_call_retries_then_none():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise RuntimeError("down")
    out = utils_net.robust_call(flaky, timeout=2, retries=2, base_delay=0.01, silent=True)
    assert out is None
    assert calls["n"] == 2


def test_robust_call_success_after_retry():
    state = {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] < 2:
            raise RuntimeError("once")
        return "ok"
    out = utils_net.robust_call(flaky, timeout=2, retries=3, base_delay=0.01)
    assert out == "ok"

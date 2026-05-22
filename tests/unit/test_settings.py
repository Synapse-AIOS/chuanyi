"""Settings 加载与 env 插值测试。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from chuanyi.settings import _interpolate_env, load_settings


@pytest.mark.unit
def test_env_interpolation_simple() -> None:
    os.environ["TEST_VAR"] = "hello"
    result = _interpolate_env("${TEST_VAR}")
    assert result == "hello"
    del os.environ["TEST_VAR"]


@pytest.mark.unit
def test_env_interpolation_with_default() -> None:
    # 变量不存在时用默认值
    os.environ.pop("NOT_EXISTING_VAR", None)
    result = _interpolate_env("${NOT_EXISTING_VAR:-fallback}")
    assert result == "fallback"


@pytest.mark.unit
def test_env_interpolation_in_dict() -> None:
    os.environ["KEY1"] = "v1"
    data = {"a": "${KEY1}", "b": ["${KEY1}", "static"]}
    result = _interpolate_env(data)
    assert result == {"a": "v1", "b": ["v1", "static"]}
    del os.environ["KEY1"]


@pytest.mark.unit
def test_load_example_yaml() -> None:
    """能加载项目根的 chuanyi.example.yaml。"""
    example = Path(__file__).parent.parent.parent / "chuanyi.example.yaml"
    assert example.exists(), f"chuanyi.example.yaml 不存在：{example}"
    settings = load_settings(example)
    assert settings.server.port > 0
    assert settings.console.enabled is True
    assert settings.logging.level in ("debug", "info", "warning", "error")

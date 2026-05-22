"""user_context → HTTP Header 透传测试。"""

from __future__ import annotations

import pytest

from chuanyi.registry.identity import inject_identity


@pytest.mark.unit
def test_simple_passthrough():
    headers = {}
    result = inject_identity(
        headers,
        user_context={"user_id": "zhangsan", "tenant": "hospital-001"},
        passthrough_config={"user_id": "X-User-Id", "tenant": "X-Tenant-Id"},
    )
    assert result is headers
    assert result["X-User-Id"] == "zhangsan"
    assert result["X-Tenant-Id"] == "hospital-001"


@pytest.mark.unit
def test_array_csv_concat():
    headers = inject_identity(
        {},
        user_context={"roles": ["doctor", "researcher", "admin"]},
        passthrough_config={"roles": "X-User-Roles"},
    )
    assert headers["X-User-Roles"] == "doctor,researcher,admin"


@pytest.mark.unit
def test_bool_to_string():
    headers = inject_identity(
        {},
        user_context={"verified": True, "deleted": False},
        passthrough_config={"verified": "X-Verified", "deleted": "X-Deleted"},
    )
    assert headers["X-Verified"] == "true"
    assert headers["X-Deleted"] == "false"


@pytest.mark.unit
def test_missing_field_skipped():
    """user_context 缺少某字段时跳过，不报错。"""
    headers = inject_identity(
        {},
        user_context={"user_id": "x"},
        passthrough_config={"user_id": "X-User-Id", "tenant": "X-Tenant-Id"},
    )
    assert "X-User-Id" in headers
    assert "X-Tenant-Id" not in headers


@pytest.mark.unit
def test_none_value_skipped():
    headers = inject_identity(
        {},
        user_context={"user_id": "x", "tenant": None},
        passthrough_config={"user_id": "X-User-Id", "tenant": "X-Tenant-Id"},
    )
    assert "X-Tenant-Id" not in headers


@pytest.mark.unit
def test_empty_passthrough_config():
    headers = inject_identity(
        {"existing": "value"},
        user_context={"user_id": "x"},
        passthrough_config={},
    )
    assert headers == {"existing": "value"}

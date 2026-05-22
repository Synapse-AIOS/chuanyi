"""ToolPublic.to_anthropic_format / to_gemini_format 测试。"""

from __future__ import annotations

import pytest

from chuanyi.schemas.tool import ToolPublic


@pytest.fixture
def tool_pub():
    return ToolPublic(
        name="searchOrders",
        description="按关键词搜订单",
        parameters={
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "搜索关键词"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["q"],
            "additionalProperties": False,
        },
    )


@pytest.mark.unit
def test_anthropic_format(tool_pub):
    fmt = tool_pub.to_anthropic_format()
    assert fmt["name"] == "searchOrders"
    assert fmt["description"] == "按关键词搜订单"
    # input_schema 直接是 JSON Schema
    assert fmt["input_schema"]["type"] == "object"
    assert "q" in fmt["input_schema"]["properties"]
    assert fmt["input_schema"]["required"] == ["q"]


@pytest.mark.unit
def test_gemini_format(tool_pub):
    fmt = tool_pub.to_gemini_format()
    assert fmt["name"] == "searchOrders"
    # 顶层 type 大写
    assert fmt["parameters"]["type"] == "OBJECT"
    # 字段类型也大写、过滤掉 default
    q = fmt["parameters"]["properties"]["q"]
    assert q["type"] == "STRING"
    limit = fmt["parameters"]["properties"]["limit"]
    assert limit["type"] == "INTEGER"
    assert "default" not in limit
    # additionalProperties 被剔除
    assert "additionalProperties" not in fmt["parameters"]
    assert fmt["parameters"]["required"] == ["q"]


@pytest.mark.unit
def test_openai_format_unchanged(tool_pub):
    fmt = tool_pub.to_openai_format()
    assert fmt["type"] == "function"
    assert fmt["function"]["name"] == "searchOrders"

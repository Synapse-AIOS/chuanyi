"""Action Translator 单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.orchestration.action_translator import TranslationContext, translate
from chuanyi.registry.tool_store import ToolRegistry
from chuanyi.schemas.tool import Parameter, ToolCall, ToolMeta


class _MockRegistry(ToolRegistry):
    """单测专用：不连 DB，直接吃 ToolMeta 列表。"""

    def __init__(self, tools: dict[tuple[str, str], ToolMeta]) -> None:
        super().__init__()
        self._tool_index = tools

    def get(self, app_name: str, operation_id: str):  # type: ignore[override]
        return self._tool_index.get((app_name, operation_id))


def _ctx(registry: ToolRegistry) -> TranslationContext:
    return TranslationContext(
        app_name="demo-app",
        session_id="s1",
        trace_id="t_test",
        user_context={"user_id": "u1"},
        registry=registry,
    )


def _link_tool(operation_id: str = "searchOrders") -> ToolMeta:
    return ToolMeta(
        operation_id=operation_id,
        method="GET",
        path="/api/orders",
        description="search orders",
        parameters=[
            Parameter.model_validate({
                "name": "status",
                "in": "query",
                "required": False,
                "schema": {"type": "string"},
            }),
        ],
        semantic_mode="link",
        link_template="/orders?{querystring}",
        toolset_name="business-api",
        app_name="demo-app",
        base_url="https://api.company.com",
    )


@pytest.mark.unit
class TestTranslate:
    async def test_success_returns_action(self):
        tool = _link_tool()
        registry = _MockRegistry({("demo-app", "searchOrders"): tool})
        ctx = _ctx(registry)

        result = await translate(
            ToolCall(id="c1", name="searchOrders", arguments={"status": "paid"}),
            ctx,
        )
        assert result.success is True
        assert result.action is not None
        assert result.action.subtype == "link"  # type: ignore[union-attr]
        assert "status=paid" in result.action.url  # type: ignore[union-attr]
        assert result.duration_ms >= 0

    async def test_tool_not_found(self):
        registry = _MockRegistry({})
        result = await translate(
            ToolCall(id="c1", name="ghostTool", arguments={}),
            _ctx(registry),
        )
        assert result.success is False
        assert result.error_code == "tool_not_found"

    async def test_missing_required_args(self):
        tool = ToolMeta(
            operation_id="needArg",
            method="GET",
            path="/api/x",
            description="x",
            parameters=[
                Parameter.model_validate({
                    "name": "must",
                    "in": "query",
                    "required": True,
                    "schema": {"type": "string"},
                }),
            ],
            semantic_mode="link",
            link_template="/x?{querystring}",
            toolset_name="t",
            app_name="demo-app",
            base_url="https://api.test",
        )
        registry = _MockRegistry({("demo-app", "needArg"): tool})
        result = await translate(
            ToolCall(id="c1", name="needArg", arguments={}),
            _ctx(registry),
        )
        assert result.success is False
        assert result.error_code == "missing_required_args"
        assert "must" in (result.error_message or "")

    async def test_inline_mode_fetch_failure_returns_inline_fetch_error(self):
        """inline 模式实现后：HTTP 失败应转为 inline_fetch_error（让 LLM 自纠）。"""
        tool = _link_tool()
        tool.semantic_mode = "inline"
        # 指向不可达地址，让 httpx 立刻抛 ConnectError
        tool.base_url = "http://127.0.0.1:1"
        tool.path = "/x"
        registry = _MockRegistry({("demo-app", "searchOrders"): tool})
        result = await translate(
            ToolCall(id="c1", name="searchOrders", arguments={}),
            _ctx(registry),
        )
        assert result.success is False
        assert result.error_code == "inline_fetch_error"

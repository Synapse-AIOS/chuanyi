"""Link/Embed 生成器单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.link.generator import _build_default_template, generate_embed, generate_link
from chuanyi.schemas.tool import Parameter, ToolMeta


def _make_tool(
    *,
    operation_id: str = "searchOrders",
    method: str = "GET",
    path: str = "/api/orders/search",
    link_template: str | None = None,
    title: str | None = None,
    open_in: str | None = None,
    parameters: list[dict] | None = None,
) -> ToolMeta:
    return ToolMeta(
        operation_id=operation_id,
        method=method,
        path=path,
        summary="搜索订单",
        description="按筛选条件搜索订单",
        parameters=[Parameter.model_validate(p) for p in (parameters or [])],
        link_template=link_template,
        title=title,
        open_in=open_in,
        toolset_name="business-api",
        app_name="demo-app",
        base_url="https://api.company.com",
    )


@pytest.mark.unit
class TestGenerateLink:
    async def test_basic_link_generation(self):
        tool = _make_tool(
            link_template="/orders?{querystring}",
            parameters=[
                {"name": "status", "in": "query", "schema": {"type": "string"}},
            ],
        )
        action = await generate_link(
            tool,
            {"status": "paid"},
            {"user_id": "u1"},
            trace_id="t_test",
        )
        assert action.type == "navigation"
        assert action.subtype == "link"
        assert action.url == "https://api.company.com/orders?status=paid"
        assert action.title == "查看搜索结果" or "搜索" in (action.title or "")
        assert action.method == "GET"
        assert action.trace_id == "t_test"
        assert action.id.startswith("act_")

    async def test_link_with_title_override(self):
        tool = _make_tool(title="查看订单", link_template="/orders")
        action = await generate_link(tool, {}, {})
        assert action.title == "查看订单"

    async def test_link_with_path_param(self):
        tool = _make_tool(
            path="/api/orders/{order_id}",
            link_template="/orders/{order_id}",
            parameters=[
                {"name": "order_id", "in": "path", "required": True, "schema": {"type": "string"}},
            ],
        )
        action = await generate_link(tool, {"order_id": "ord_001"}, {})
        assert action.url == "https://api.company.com/orders/ord_001"

    async def test_link_no_template_uses_default(self):
        """没显式 link_template 时按 path + querystring 兜底。"""
        tool = _make_tool(
            path="/api/orders",
            parameters=[
                {"name": "status", "in": "query", "schema": {"type": "string"}},
            ],
        )
        action = await generate_link(tool, {"status": "paid"}, {})
        assert "/api/orders?" in action.url
        assert "status=paid" in action.url

    async def test_link_post_method(self):
        tool = _make_tool(method="POST", link_template="/orders/new")
        action = await generate_link(tool, {}, {})
        assert action.method == "POST"


@pytest.mark.unit
class TestGenerateEmbed:
    async def test_basic_embed_generation(self):
        tool = _make_tool(
            link_template="/orders?{querystring}",
            open_in="iframe_main",
            parameters=[
                {"name": "status", "in": "query", "schema": {"type": "string"}},
            ],
        )
        action = await generate_embed(
            tool,
            {"status": "paid"},
            {"user_id": "u1"},
            trace_id="t_embed",
        )
        assert action.type == "navigation"
        assert action.subtype == "embed"
        assert "status=paid" in action.url
        assert action.height == "100%"
        assert action.fallback_link is not None
        assert action.fallback_link.type == "navigation"
        assert action.fallback_link.subtype == "link"


@pytest.mark.unit
class TestBuildDefaultTemplate:
    def test_no_query_params(self):
        tool = _make_tool(path="/api/orders/{id}", parameters=[
            {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
        ])
        assert _build_default_template(tool) == "/api/orders/{id}"

    def test_with_query_params(self):
        tool = _make_tool(parameters=[
            {"name": "status", "in": "query", "schema": {"type": "string"}},
        ])
        assert _build_default_template(tool) == "/api/orders/search?{querystring}"

    def test_path_param_not_in_template(self):
        """path 声明了但 path 字符串里没 {} 占位时自动补。"""
        tool = _make_tool(
            path="/api/orders",
            parameters=[
                {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}},
            ],
        )
        result = _build_default_template(tool)
        assert "{id}" in result

"""http_proxy 执行器单元测试。"""

from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest

from chuanyi.modes.tool.base import ExecutionContext, ToolExecutionError
from chuanyi.modes.tool.builtin.http_proxy import HttpProxyExecutor
from chuanyi.schemas.tool import ToolMeta


def _tool(**extras) -> ToolMeta:
    base = dict(
        operation_id="updateOrder",
        method="POST",
        path="/orders/{id}",
        description="update order",
        semantic_mode="tool",
        executor="http_proxy",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )
    base.update(extras)
    return ToolMeta(**base)


class _FakeResp:
    def __init__(self, json_data=None, status_code=200, raise_status=None, text=""):
        self._json = json_data
        self.status_code = status_code
        self.text = text
        self._raise = raise_status

    def raise_for_status(self):
        if self._raise:
            raise self._raise

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


class _FakeClient:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def request(self, *args, **kwargs):
        return self._response

    async def aclose(self):
        return None


@pytest.mark.unit
class TestHttpProxyExecutor:
    async def test_get_with_render_chart(self):
        resp = _FakeResp(
            json_data={"data": [{"month": "1", "v": 1}, {"month": "2", "v": 2}]}
        )
        with patch(
            "chuanyi.modes.tool.builtin.http_proxy.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            ctx = ExecutionContext(
                tool=_tool(
                    method="GET",
                    render="chart",
                    chart_type="bar",
                    chart_mapping={
                        "x_axis_data": "$.data[*].month",
                        "series": [{"name": "v", "data": "$.data[*].v"}],
                    },
                ),
                args={},
                user_context={},
                trace_id="t1",
            )
            action = await HttpProxyExecutor().run(ctx)
            assert action.subtype == "chart"

    async def test_post_default_returns_receipt(self):
        resp = _FakeResp(json_data={"message": "已更新"}, status_code=200)
        with patch(
            "chuanyi.modes.tool.builtin.http_proxy.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            ctx = ExecutionContext(
                tool=_tool(method="POST"),
                args={"name": "X"},
                user_context={"user_id": "u1"},
                trace_id="tx",
            )
            action = await HttpProxyExecutor().run(ctx)
            assert action.subtype == "receipt"
            assert action.status == "success"
            assert "已更新" in action.summary

    async def test_cre_envelope_takes_priority(self):
        resp = _FakeResp(
            json_data={
                "chuanyi": {"render": "card", "variant": "metric", "title": "今日"},
                "data": {"value": 42, "unit": "笔"},
            }
        )
        with patch(
            "chuanyi.modes.tool.builtin.http_proxy.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            ctx = ExecutionContext(
                tool=_tool(method="GET", render="json"),
                args={},
                user_context={},
                trace_id=None,
            )
            action = await HttpProxyExecutor().run(ctx)
            assert action.subtype == "card"
            assert action.config["value"] == 42

    async def test_http_error_raises_tool_execution_error(self):
        with patch(
            "chuanyi.modes.tool.builtin.http_proxy.httpx.AsyncClient",
            side_effect=httpx.ConnectError("conn refused"),
        ):
            ctx = ExecutionContext(
                tool=_tool(method="GET"),
                args={},
                user_context={},
                trace_id=None,
            )
            with pytest.raises(ToolExecutionError, match="http_proxy_failed|失败"):
                await HttpProxyExecutor().run(ctx)

"""chain 执行器单元测试。"""

from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest

from chuanyi.modes.tool.base import ExecutionContext, ToolExecutionError
from chuanyi.modes.tool.builtin.chain import ChainExecutor, _interp
from chuanyi.schemas.tool import ToolMeta


def _tool(**executor_config) -> ToolMeta:
    return ToolMeta(
        operation_id="multiOp",
        method="POST",
        path="/chain",
        description="chain",
        semantic_mode="tool",
        executor="chain",
        executor_config=executor_config,
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )


class _FakeResp:
    def __init__(self, json_data=None, status_code=200):
        self._json = json_data
        self.status_code = status_code

    def raise_for_status(self):
        pass

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


class _FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def request(self, method, url, headers=None, json=None):
        self.requests.append({"method": method, "url": url, "json": json})
        return self._responses.pop(0)

    async def aclose(self):
        return None


@pytest.mark.unit
class TestInterp:
    def test_simple_substitution(self):
        assert _interp("hello {{name}}", {"name": "world"}) == "hello world"

    def test_dict_recursion(self):
        out = _interp({"to": "{{email}}", "msg": "hi"}, {"email": "a@b.c"})
        assert out == {"to": "a@b.c", "msg": "hi"}

    def test_list_recursion(self):
        assert _interp(["{{x}}", "y"], {"x": "1"}) == ["1", "y"]

    def test_unresolved_var_left_as_is(self):
        assert _interp("hi {{missing}}", {}) == "hi {{missing}}"


@pytest.mark.unit
class TestChainExecutor:
    async def test_two_step_chain_with_extract(self):
        resp1 = _FakeResp(json_data={"id": 42, "email": "u@x.com"})
        resp2 = _FakeResp(json_data={"sent": True})
        client = _FakeClient([resp1, resp2])
        with patch(
            "chuanyi.modes.tool.builtin.chain.httpx.AsyncClient",
            return_value=client,
        ):
            tool = _tool(
                steps=[
                    {
                        "name": "fetch",
                        "method": "GET",
                        "url": "{base_url}/users/{user_id}",
                        "extract": {"user_email": "$.email"},
                    },
                    {
                        "name": "notify",
                        "method": "POST",
                        "url": "{base_url}/notify",
                        "body": {"to": "{{user_email}}", "msg": "{{message}}"},
                    },
                ],
                on_complete={"summary_template": "已通知 {{user_email}}"},
            )
            ctx = ExecutionContext(
                tool=tool,
                args={"user_id": "42", "message": "hello"},
                user_context={},
                trace_id="t-chain",
            )
            action = await ChainExecutor().run(ctx)

            assert action.subtype == "receipt"
            assert action.status == "success"
            assert action.summary == "已通知 u@x.com"
            assert len(action.details) == 2
            # 第二步的 body 应该已经插值好
            assert client.requests[1]["json"] == {"to": "u@x.com", "msg": "hello"}

    async def test_no_steps_raises(self):
        ctx = ExecutionContext(
            tool=_tool(steps=[]),
            args={},
            user_context={},
        )
        with pytest.raises(ToolExecutionError) as exc_info:
            await ChainExecutor().run(ctx)
        assert exc_info.value.code == "chain_no_steps"

    async def test_step_http_failure_aborts(self):
        # 第一个就 raise
        with patch(
            "chuanyi.modes.tool.builtin.chain.httpx.AsyncClient",
            side_effect=httpx.ConnectError("down"),
        ):
            ctx = ExecutionContext(
                tool=_tool(steps=[{"name": "x", "method": "GET", "url": "https://x"}]),
                args={},
                user_context={},
            )
            # ConnectError 在 AsyncClient 构造时直接抛
            with pytest.raises(httpx.ConnectError):
                await ChainExecutor().run(ctx)

    async def test_progress_callback_invoked(self):
        events = []

        async def cb(p):
            events.append(p)

        resp = _FakeResp(json_data={})
        with patch(
            "chuanyi.modes.tool.builtin.chain.httpx.AsyncClient",
            return_value=_FakeClient([resp]),
        ):
            ctx = ExecutionContext(
                tool=_tool(steps=[{"name": "s1", "method": "GET", "url": "https://x"}]),
                args={},
                user_context={},
                emit_progress=cb,
            )
            await ChainExecutor().run(ctx)
            assert any(e["status"] == "running" for e in events)
            assert any(e["status"] == "ok" for e in events)

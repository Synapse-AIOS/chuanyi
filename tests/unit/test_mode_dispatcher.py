"""Mode Dispatcher 单元测试 —— 100% 覆盖（v4 §15 核心模块红线）。"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from chuanyi.orchestration.mode_dispatcher import (
    ModeNotImplementedError,
    UnknownModeError,
    dispatch,
)
from chuanyi.schemas.action import JsonAction
from chuanyi.schemas.tool import ToolMeta


def _tool(mode: str, **extras) -> ToolMeta:
    return ToolMeta(
        operation_id="testOp",
        method="GET",
        path="/api/test",
        description="test",
        semantic_mode=mode,  # type: ignore[arg-type]
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
        **extras,
    )


@pytest.mark.unit
class TestDispatch:
    async def test_link_mode_returns_link_action(self):
        action = await dispatch(
            _tool("link", link_template="/x"),
            args={},
            user_context={},
            trace_id="t1",
        )
        assert action.type == "navigation"
        assert action.subtype == "link"
        assert action.trace_id == "t1"

    async def test_link_mode_with_iframe_main_returns_embed(self):
        action = await dispatch(
            _tool("link", link_template="/x", open_in="iframe_main"),
            args={},
            user_context={},
        )
        assert action.type == "navigation"
        assert action.subtype == "embed"

    async def test_inline_mode_dispatches_to_querier(self):
        """inline 分支会调 query_inline。"""
        fake_action = JsonAction(id="act_x", title=None, content={"ok": True})
        with patch(
            "chuanyi.orchestration.mode_dispatcher.query_inline",
            new=AsyncMock(return_value=fake_action),
        ) as mock_query:
            action = await dispatch(
                _tool("inline", render="json"),
                args={"x": 1},
                user_context={"user_id": "u1"},
                trace_id="t-inline",
            )
            assert action.subtype == "json"
            mock_query.assert_awaited_once()

    async def test_inline_mode_propagates_fetch_error(self):
        from chuanyi.modes.inline.querier import InlineFetchError

        with patch(
            "chuanyi.orchestration.mode_dispatcher.query_inline",
            new=AsyncMock(side_effect=InlineFetchError("boom")),
        ):
            with pytest.raises(InlineFetchError, match="boom"):
                await dispatch(
                    _tool("inline"),
                    args={},
                    user_context={},
                )

    async def test_tool_mode_dispatches_to_executor(self):
        """tool 模式按 tool.executor 路由到注册的执行器。"""
        from chuanyi.modes.tool import (
            ChainExecutor,
            HttpProxyExecutor,
            register_executor,
            reset_executors,
        )
        from chuanyi.schemas.action import JsonAction

        reset_executors()

        # Mock 一个执行器
        class _MockExec(HttpProxyExecutor):
            name = "http_proxy"

            async def run(self, ctx):
                return JsonAction(id="x", title=None, content={"ran": True})

        register_executor(_MockExec())
        try:
            tool = _tool("tool", executor="http_proxy")
            action = await dispatch(tool, args={}, user_context={})
            assert action.subtype == "json"
            assert action.content == {"ran": True}
        finally:
            reset_executors()

    async def test_tool_mode_unregistered_executor_raises(self):
        from chuanyi.modes.tool import reset_executors

        reset_executors()
        with pytest.raises(ModeNotImplementedError, match="未注册执行器"):
            await dispatch(
                _tool("tool", executor="nope"),
                args={},
                user_context={},
            )

    async def test_unknown_mode_raises(self):
        # ToolMeta 现在用 Literal 校验 semantic_mode，所以先建合法对象再用
        # model_construct 旁路 Pydantic 校验注入非法值，模拟存量数据漂移场景
        tool = _tool("link")
        bogus = type(tool).model_construct(
            **{**tool.model_dump(), "semantic_mode": "bogus"}
        )
        with pytest.raises(UnknownModeError, match="bogus"):
            await dispatch(
                bogus,
                args={},
                user_context={},
            )

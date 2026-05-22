"""自定义 Python 执行器（CustomPythonExecutor）测试。

实际起 subprocess 跑 runner.py，验证 inline 脚本 → Action 的路径。
"""

from __future__ import annotations

import pytest

from chuanyi.modes.tool.base import ExecutionContext, ToolExecutionError
from chuanyi.modes.tool.custom_python.manager import CustomPythonExecutor
from chuanyi.schemas.tool import ToolMeta


def _tool(**overrides) -> ToolMeta:
    base = dict(
        operation_id="customOp",
        method="POST",
        path="/x",
        description="custom",
        semantic_mode="tool",
        executor="custom_python",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )
    base.update(overrides)
    return ToolMeta(**base)


@pytest.mark.unit
class TestCustomPythonExecutor:
    async def test_inline_script_returns_dict_as_json_action(self):
        script = """
def chuanyi_run(ctx, args):
    return {"value": args.get("x", 0) * 2}
"""
        ctx = ExecutionContext(
            tool=_tool(executor_config={"script_inline": script, "timeout": 10}),
            args={"x": 21},
            user_context={},
            trace_id="t1",
        )
        action = await CustomPythonExecutor().run(ctx)
        # 没有 type/subtype/status → 兜底 JsonAction
        assert action.subtype == "json"
        assert action.content == {"value": 42}

    async def test_inline_script_returning_receipt_dict(self):
        script = """
def chuanyi_run(ctx, args):
    return {"status": "success", "summary": "导出 100 条"}
"""
        ctx = ExecutionContext(
            tool=_tool(executor_config={"script_inline": script}),
            args={},
            user_context={},
            trace_id=None,
        )
        action = await CustomPythonExecutor().run(ctx)
        assert action.subtype == "receipt"
        assert action.summary == "导出 100 条"

    async def test_no_chuanyi_run_raises(self):
        script = "x = 1\n"
        ctx = ExecutionContext(
            tool=_tool(executor_config={"script_inline": script}),
            args={},
            user_context={},
        )
        with pytest.raises(ToolExecutionError) as exc_info:
            await CustomPythonExecutor().run(ctx)
        assert exc_info.value.code == "missing_chuanyi_run"

    async def test_script_runtime_error(self):
        script = """
def chuanyi_run(ctx, args):
    raise ValueError("boom")
"""
        ctx = ExecutionContext(
            tool=_tool(executor_config={"script_inline": script}),
            args={},
            user_context={},
        )
        with pytest.raises(ToolExecutionError) as exc_info:
            await CustomPythonExecutor().run(ctx)
        assert exc_info.value.code == "script_runtime_error"
        assert "boom" in str(exc_info.value)

    async def test_no_script_raises(self):
        ctx = ExecutionContext(
            tool=_tool(executor_config={}),
            args={},
            user_context={},
        )
        with pytest.raises(ToolExecutionError) as exc_info:
            await CustomPythonExecutor().run(ctx)
        assert exc_info.value.code == "custom_python_no_script"

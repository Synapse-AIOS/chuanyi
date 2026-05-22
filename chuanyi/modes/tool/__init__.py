"""ToolExecutor 层。

按 docs/v4/05-Python扩展.md 实现。

Phase 3.1 内置：
- builtin/http_proxy.py
- builtin/chain.py

Phase 3.2 自定义 Python：
- custom_python/manager.py + modes/full_open.py

Phase 6+ 沙箱：
- custom_python/modes/light_restrict.py
- custom_python/modes/strict_sandbox.py（DifySandbox 集成）
"""

from chuanyi.modes.tool.base import (
    Executor,
    ExecutionContext,
    ToolExecutionError,
    get_executor,
    list_executors,
    register_executor,
    reset_executors,
)
from chuanyi.modes.tool.builtin.chain import ChainExecutor
from chuanyi.modes.tool.builtin.http_proxy import HttpProxyExecutor
from chuanyi.modes.tool.custom_python.manager import CustomPythonExecutor


def register_builtin_executors() -> None:
    """启动时调用：把内置执行器塞进注册表。"""
    register_executor(HttpProxyExecutor())
    register_executor(ChainExecutor())
    register_executor(CustomPythonExecutor())


__all__ = [
    "ChainExecutor",
    "CustomPythonExecutor",
    "Executor",
    "ExecutionContext",
    "HttpProxyExecutor",
    "ToolExecutionError",
    "get_executor",
    "list_executors",
    "register_builtin_executors",
    "register_executor",
    "reset_executors",
]

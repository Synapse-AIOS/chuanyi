"""Executor 基类与 ExecutionContext —— Tool 模式核心抽象。

按 docs/v4/05-Python扩展.md §2 实现。

设计要点：
- Executor 是 ABC：所有内置 + 自定义 Python 都实现这一接口
- ExecutionContext 给执行器一组**安全的**辅助能力（http、build_headers、emit_progress）
- Executor 总是返回 Action（不是裸 dict），让上层不用关心 render 的细节
- 失败抛 ToolExecutionError 让 action_translator 捕获转 ToolCallError
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from chuanyi.observability import get_logger
from chuanyi.schemas.action import Action
from chuanyi.schemas.tool import ToolMeta

logger = get_logger(__name__)


class ToolExecutionError(RuntimeError):
    """执行器主动抛出的可恢复错误。"""

    def __init__(self, message: str, *, code: str = "tool_execution_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass
class ExecutionContext:
    """执行器运行时环境（每次调用一份）。

    内置执行器和自定义 Python 都通过这个对象拿到能力。
    """

    tool: ToolMeta
    args: dict[str, Any]
    user_context: dict[str, Any]
    trace_id: str | None = None
    session_id: str | None = None

    # 进度回调（Sprint 4.x ProgressAction 用）
    emit_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None

    # 共享 httpx client（如果上层提供）
    http_client: httpx.AsyncClient | None = None

    # 执行器之间可以缓存中间结果
    scratch: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def gen_action_id() -> str:
        return f"act_{uuid.uuid4().hex[:12]}"


class Executor(ABC):
    """所有执行器的基类。"""

    name: str = ""
    """注册名（与 tool.executor 字段对应）。子类必须覆盖。"""

    @abstractmethod
    async def run(self, ctx: ExecutionContext) -> Action:
        """主入口。返回 Action（注意不是 raw dict）。"""
        raise NotImplementedError


# ============================================================================
# 注册表（运行时单例）
# ============================================================================


_REGISTRY: dict[str, Executor] = {}


def register_executor(executor: Executor) -> None:
    """注册一个执行器实例。重复注册会覆盖。"""
    if not executor.name:
        raise ValueError("Executor.name 必须非空")
    _REGISTRY[executor.name] = executor
    logger.info("executor_registered", name=executor.name)


def get_executor(name: str) -> Executor | None:
    return _REGISTRY.get(name)


def list_executors() -> list[str]:
    return sorted(_REGISTRY.keys())


def reset_executors() -> None:
    """测试用：清空注册表。"""
    _REGISTRY.clear()


__all__ = [
    "Executor",
    "ExecutionContext",
    "ToolExecutionError",
    "get_executor",
    "list_executors",
    "register_executor",
    "reset_executors",
]

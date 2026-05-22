"""模型适配器基类。

按 docs/v4/09-模型网关与多模型支持.md §4.3 设计。

每个 provider 实现一个 adapter（OpenAI / Anthropic / Gemini）。
所有适配器都把响应翻译成标准化的 ChatChunk / ToolCall。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from chuanyi.schemas.chat import ChatChunk
from chuanyi.schemas.tool import ToolPublic


class ModelAdapter(ABC):
    """模型适配器接口。"""

    name: str = "base"

    @abstractmethod
    async def chat_completion(
        self,
        *,
        model_id: str,
        messages: list[dict[str, Any]],
        tools: list[ToolPublic] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        stream: bool = True,
        timeout_seconds: int = 60,
    ) -> AsyncIterator[ChatChunk]:
        """流式聊天补全。返回标准化 ChatChunk 序列。"""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """ping endpoint，返回 {"status": "ok" | "error"}。"""
        raise NotImplementedError

    async def close(self) -> None:
        """关闭底层资源（如 HTTP 客户端）。"""
        return None

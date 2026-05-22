"""Anthropic Messages API 适配器。

按 docs/v4/09-模型网关与多模型支持.md §5.2 实现。

设计要点：
- 用 anthropic SDK（避免造轮子）
- system 单独抽出（Anthropic 不放 messages[]，而是顶层字段）
- 流式 event 类型：message_start / content_block_start / content_block_delta /
  content_block_stop / message_delta / message_stop
- tool_use 块的 input 是逐 token 流出的 partial JSON，要拼好再 emit
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from typing import Any

from chuanyi.llm.adapters.base import ModelAdapter
from chuanyi.observability import get_logger
from chuanyi.schemas.chat import ChatChunk, TokenUsage
from chuanyi.schemas.tool import ToolCallDelta, ToolPublic

logger = get_logger(__name__)


class AnthropicAdapter(ModelAdapter):
    """Claude Messages API 适配器。"""

    name = "anthropic"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key_env: str | None = None,
        api_key: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        try:
            from anthropic import AsyncAnthropic
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "AnthropicAdapter 需要安装 anthropic：pip install anthropic>=0.40"
            ) from exc

        key = api_key
        if not key and api_key_env:
            key = os.getenv(api_key_env)
        if not key:
            key = os.getenv("ANTHROPIC_API_KEY")

        client_kwargs: dict[str, Any] = {}
        if base_url:
            client_kwargs["base_url"] = base_url
        if key:
            client_kwargs["api_key"] = key

        self._client = AsyncAnthropic(**client_kwargs)
        self._extra = extra or {}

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
        # 把 system role 抽出来
        system_text = ""
        normalized: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role")
            if role == "system":
                if system_text:
                    system_text += "\n\n"
                system_text += str(m.get("content") or "")
            else:
                normalized.append(_normalize_message(m))

        request: dict[str, Any] = {
            "model": model_id,
            "messages": normalized,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "timeout": timeout_seconds,
        }
        if system_text:
            request["system"] = system_text
        if tools:
            request["tools"] = [t.to_anthropic_format() for t in tools]

        if stream:
            return self._stream(request)
        return self._non_stream(request)

    async def _stream(self, request: dict[str, Any]) -> AsyncIterator[ChatChunk]:
        async with self._client.messages.stream(**request) as raw_stream:
            # 维护当前活跃的 tool_use 块（index → 累积 JSON）
            tool_blocks: dict[int, dict[str, str]] = {}
            usage_in = 0

            async for event in raw_stream:
                etype = getattr(event, "type", None)

                if etype == "message_start":
                    msg = getattr(event, "message", None)
                    if msg and getattr(msg, "usage", None):
                        usage_in = getattr(msg.usage, "input_tokens", 0) or 0

                elif etype == "content_block_start":
                    block = getattr(event, "content_block", None)
                    if block is not None and getattr(block, "type", None) == "tool_use":
                        tool_blocks[event.index] = {
                            "id": block.id,
                            "name": block.name,
                            "args_json": "",
                        }

                elif etype == "content_block_delta":
                    delta = getattr(event, "delta", None)
                    if delta is None:
                        continue
                    dtype = getattr(delta, "type", None)
                    if dtype == "text_delta":
                        text = getattr(delta, "text", "") or ""
                        if text:
                            yield ChatChunk(delta_text=text)
                    elif dtype == "input_json_delta":
                        idx = event.index
                        partial = getattr(delta, "partial_json", "") or ""
                        if idx in tool_blocks:
                            tool_blocks[idx]["args_json"] += partial

                elif etype == "content_block_stop":
                    idx = event.index
                    block = tool_blocks.pop(idx, None)
                    if block is not None:
                        yield ChatChunk(
                            delta_tool_call=ToolCallDelta(
                                index=idx,
                                id=block["id"],
                                name=block["name"],
                                arguments_delta=block["args_json"] or "{}",
                            ),
                        )

                elif etype == "message_delta":
                    usage = getattr(event, "usage", None)
                    out_tokens = getattr(usage, "output_tokens", 0) if usage else 0
                    finish = getattr(event.delta, "stop_reason", None) if hasattr(event, "delta") else None
                    if finish is not None:
                        yield ChatChunk(
                            finish_reason=_map_stop_reason(finish),
                            usage=TokenUsage(
                                prompt_tokens=usage_in,
                                completion_tokens=out_tokens,
                                total_tokens=usage_in + out_tokens,
                            ),
                        )

    async def _non_stream(self, request: dict[str, Any]) -> AsyncIterator[ChatChunk]:
        request = {**request, "stream": False}
        resp = await self._client.messages.create(**request)
        for i, block in enumerate(resp.content or []):
            btype = getattr(block, "type", None)
            if btype == "text":
                yield ChatChunk(delta_text=block.text)
            elif btype == "tool_use":
                yield ChatChunk(
                    delta_tool_call=ToolCallDelta(
                        index=i,
                        id=block.id,
                        name=block.name,
                        arguments_delta=json.dumps(block.input or {}),
                    ),
                )
        usage = resp.usage
        yield ChatChunk(
            finish_reason=_map_stop_reason(resp.stop_reason),
            usage=(
                TokenUsage(
                    prompt_tokens=usage.input_tokens,
                    completion_tokens=usage.output_tokens,
                    total_tokens=usage.input_tokens + usage.output_tokens,
                )
                if usage
                else None
            ),
        )

    async def health_check(self) -> dict[str, Any]:
        try:
            # 最便宜的探活：1 token max
            await self._client.messages.create(
                model=self._extra.get("health_model", "claude-haiku-4-5-20251001"),
                max_tokens=1,
                messages=[{"role": "user", "content": "ping"}],
            )
            return {"status": "ok"}
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "error": str(exc)}

    async def close(self) -> None:
        try:
            await self._client.close()
        except Exception:  # noqa: BLE001
            pass


def _normalize_message(m: dict[str, Any]) -> dict[str, Any]:
    """OpenAI 风格 → Anthropic 风格。

    - role: tool → user 包成 tool_result content block
    - assistant 含 tool_calls → tool_use content block
    """
    role = m.get("role")
    if role == "tool":
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": m.get("tool_call_id"),
                    "content": str(m.get("content") or ""),
                }
            ],
        }
    if role == "assistant" and m.get("tool_calls"):
        blocks: list[dict[str, Any]] = []
        if m.get("content"):
            blocks.append({"type": "text", "text": m["content"]})
        for tc in m["tool_calls"]:
            try:
                args = json.loads(tc["function"]["arguments"])
            except (KeyError, json.JSONDecodeError):
                args = {}
            blocks.append({
                "type": "tool_use",
                "id": tc.get("id"),
                "name": tc["function"]["name"],
                "input": args,
            })
        return {"role": "assistant", "content": blocks}
    return {"role": role or "user", "content": m.get("content") or ""}


def _map_stop_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    if reason in ("end_turn", "stop_sequence"):
        return "stop"
    if reason == "tool_use":
        return "tool_calls"
    if reason == "max_tokens":
        return "length"
    return reason


__all__ = ["AnthropicAdapter"]

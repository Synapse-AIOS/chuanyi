"""Google Gemini 适配器。

按 docs/v4/09-模型网关与多模型支持.md §5.3 实现。

设计要点：
- 用 google-generativeai SDK
- system 通过 system_instruction 字段（不在 contents 里）
- contents 用 role=user/model（不是 assistant）
- functionCall / functionResponse 块替代 OpenAI 的 tool_calls / tool messages
- 流式 chunk 含 candidates[0].content.parts —— 文本和函数调用混在 parts 里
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


class GeminiAdapter(ModelAdapter):
    """Google Generative AI 适配器。"""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key_env: str | None = None,
        api_key: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        try:
            import google.generativeai as genai  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "GeminiAdapter 需要 google-generativeai：pip install google-generativeai"
            ) from exc

        key = api_key
        if not key and api_key_env:
            key = os.getenv(api_key_env)
        if not key:
            key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if key:
            genai.configure(api_key=key)
        self._genai = genai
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
        # 抽出 system_instruction
        system_text = ""
        contents: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role")
            if role == "system":
                if system_text:
                    system_text += "\n\n"
                system_text += str(m.get("content") or "")
            else:
                contents.append(_normalize_message(m))

        gen_cfg = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }

        tool_decls = None
        if tools:
            tool_decls = [{"function_declarations": [t.to_gemini_format() for t in tools]}]

        model = self._genai.GenerativeModel(
            model_name=model_id,
            system_instruction=system_text or None,
            tools=tool_decls,
            generation_config=gen_cfg,
        )

        if stream:
            return self._stream(model, contents, timeout_seconds)
        return self._non_stream(model, contents, timeout_seconds)

    async def _stream(
        self,
        model: Any,
        contents: list[dict[str, Any]],
        timeout: int,
    ) -> AsyncIterator[ChatChunk]:
        response = await model.generate_content_async(
            contents,
            stream=True,
            request_options={"timeout": timeout},
        )
        prompt_tokens = 0
        completion_tokens = 0
        finish: str | None = None
        async for chunk in response:
            cand = (chunk.candidates or [None])[0]
            if cand is None:
                continue
            content = getattr(cand, "content", None)
            for i, part in enumerate(getattr(content, "parts", []) or []):
                text = getattr(part, "text", None)
                if text:
                    yield ChatChunk(delta_text=text)
                fc = getattr(part, "function_call", None)
                if fc and getattr(fc, "name", None):
                    args = dict(fc.args) if getattr(fc, "args", None) else {}
                    yield ChatChunk(
                        delta_tool_call=ToolCallDelta(
                            index=i,
                            id=f"call_{fc.name}_{i}",
                            name=fc.name,
                            arguments_delta=json.dumps(args),
                        ),
                    )
            if getattr(cand, "finish_reason", None):
                finish = _map_finish(cand.finish_reason)
            usage = getattr(chunk, "usage_metadata", None)
            if usage:
                prompt_tokens = getattr(usage, "prompt_token_count", 0) or prompt_tokens
                completion_tokens = (
                    getattr(usage, "candidates_token_count", 0) or completion_tokens
                )

        if finish:
            yield ChatChunk(
                finish_reason=finish,
                usage=TokenUsage(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                ),
            )

    async def _non_stream(
        self,
        model: Any,
        contents: list[dict[str, Any]],
        timeout: int,
    ) -> AsyncIterator[ChatChunk]:
        response = await model.generate_content_async(
            contents,
            stream=False,
            request_options={"timeout": timeout},
        )
        cand = (response.candidates or [None])[0]
        if cand is None:
            yield ChatChunk(finish_reason="stop")
            return

        for i, part in enumerate(getattr(cand.content, "parts", []) or []):
            text = getattr(part, "text", None)
            if text:
                yield ChatChunk(delta_text=text)
            fc = getattr(part, "function_call", None)
            if fc and getattr(fc, "name", None):
                args = dict(fc.args) if getattr(fc, "args", None) else {}
                yield ChatChunk(
                    delta_tool_call=ToolCallDelta(
                        index=i,
                        id=f"call_{fc.name}_{i}",
                        name=fc.name,
                        arguments_delta=json.dumps(args),
                    ),
                )

        usage = getattr(response, "usage_metadata", None)
        yield ChatChunk(
            finish_reason=_map_finish(getattr(cand, "finish_reason", None)),
            usage=(
                TokenUsage(
                    prompt_tokens=usage.prompt_token_count,
                    completion_tokens=usage.candidates_token_count,
                    total_tokens=usage.prompt_token_count + usage.candidates_token_count,
                )
                if usage
                else None
            ),
        )

    async def health_check(self) -> dict[str, Any]:
        try:
            model = self._genai.GenerativeModel(
                model_name=self._extra.get("health_model", "gemini-1.5-flash"),
            )
            await model.generate_content_async("ping", generation_config={"max_output_tokens": 1})
            return {"status": "ok"}
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "error": str(exc)}


def _normalize_message(m: dict[str, Any]) -> dict[str, Any]:
    """OpenAI 风格 → Gemini 风格。

    role: assistant → model；tool → user 含 functionResponse part。
    """
    role = m.get("role")
    if role == "tool":
        return {
            "role": "user",
            "parts": [{
                "function_response": {
                    "name": m.get("name") or "tool",
                    "response": {"content": str(m.get("content") or "")},
                }
            }],
        }
    if role == "assistant" and m.get("tool_calls"):
        parts: list[dict[str, Any]] = []
        if m.get("content"):
            parts.append({"text": m["content"]})
        for tc in m["tool_calls"]:
            try:
                args = json.loads(tc["function"]["arguments"])
            except (KeyError, json.JSONDecodeError):
                args = {}
            parts.append({
                "function_call": {"name": tc["function"]["name"], "args": args},
            })
        return {"role": "model", "parts": parts}

    return {
        "role": "model" if role == "assistant" else "user",
        "parts": [{"text": str(m.get("content") or "")}],
    }


def _map_finish(reason: Any) -> str | None:
    if reason is None:
        return None
    name = getattr(reason, "name", None) or str(reason)
    if name in ("STOP", "END_OF_TURN"):
        return "stop"
    if name == "MAX_TOKENS":
        return "length"
    if name == "TOOL_CODE":
        return "tool_calls"
    return name.lower() if isinstance(name, str) else "stop"


__all__ = ["GeminiAdapter"]

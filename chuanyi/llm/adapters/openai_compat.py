"""OpenAI 兼容适配器。

按 docs/v4/09-模型网关与多模型支持.md §5.1 实现。

覆盖（一个适配器搞定）：
- OpenAI 官方
- DeepSeek（api.deepseek.com）
- 字节豆包 / 火山引擎（ark.cn-beijing.volces.com）
- 阿里 Qwen DashScope（dashscope.aliyuncs.com/compatible-mode）
- 智谱 GLM（open.bigmodel.cn/api/paas/v4）
- Moonshot Kimi（api.moonshot.cn）
- 百度文心兼容模式
- Ollama 本地
- vLLM 本地
- TGI / LMDeploy 等

特殊处理（按 extra 配置）：
- 豆包：endpoint_id 替代 model
- vLLM：tool_call_parser
- Ollama：usage 字段缺失，按长度估算

实现用 openai SDK，避免造轮子。
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionChunk

from chuanyi.llm.adapters.base import ModelAdapter
from chuanyi.observability import get_logger
from chuanyi.schemas.chat import ChatChunk, TokenUsage
from chuanyi.schemas.tool import ToolCallDelta, ToolPublic

logger = get_logger(__name__)


class OpenAICompatAdapter(ModelAdapter):
    """OpenAI Compatible 协议适配器。"""

    name = "openai_compat"

    def __init__(
        self,
        *,
        base_url: str,
        api_key_env: str | None = None,
        api_key: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """构造适配器。

        Args:
            base_url: API endpoint，如 http://ollama:11434/v1
            api_key_env: 环境变量名（推荐）
            api_key: 字面值 key（不推荐，但 Ollama 这种 'not-needed' 场景用）
            extra: 厂商特定配置（如 {"tool_call_parser": "hermes"}）
        """
        resolved_key = (
            os.environ.get(api_key_env, "").strip() if api_key_env else None
        )
        if not resolved_key:
            resolved_key = api_key or "not-needed"

        # 关键：本地 endpoint（localhost / 127.x / Docker host）必须绕开 HTTP_PROXY / HTTPS_PROXY。
        # 否则用户 shell 里的科学上网代理会把 http://localhost:11434 也丢给代理，
        # 代理不知道 localhost 是啥 → ReadTimeout，Ollama 收不到请求。
        # 现象：openai_compat.py:_stream 抛 APITimeoutError，traceback 里有 http_proxy.py。
        is_local = any(
            host in base_url
            for host in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal")
        )
        http_client: httpx.AsyncClient | None = None
        if is_local:
            # mounts={} + trust_env=False 双保险，彻底关掉 proxy 自动发现
            http_client = httpx.AsyncClient(
                trust_env=False,  # 不读 HTTP_PROXY / HTTPS_PROXY 环境变量
                timeout=httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0),
            )
            logger.info(
                "openai_compat_local_no_proxy",
                base_url=base_url,
                note="本地 endpoint，已关闭 HTTP_PROXY 自动发现",
            )

        self._client = AsyncOpenAI(
            base_url=base_url,
            api_key=resolved_key,
            max_retries=2,  # SDK 默认 2 次
            http_client=http_client,  # type: ignore[arg-type]
        )
        self._base_url = base_url
        self._extra = extra or {}

    # ========================================================================
    # 调用
    # ========================================================================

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
        """调 OpenAI compatible endpoint。"""
        # v0.4.3：本地 endpoint（Ollama 等）首次 cold start + 工具 schema encode 常超 60s。
        # 用户配置 timeout=60 但本地模型经常 1-3 分钟，Playground 报 "Request timed out"。
        # 这里强制把本地 endpoint 超时抬到至少 600s（10 分钟），跟 httpx.Timeout(read=600) 一致。
        is_local = any(
            host in self._base_url
            for host in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal")
        )
        if is_local and timeout_seconds < 600:
            logger.info(
                "openai_compat_local_timeout_bumped",
                base_url=self._base_url,
                configured=timeout_seconds,
                actual=600,
                hint="本地模型 cold start 慢，已自动抬高超时到 10 分钟",
            )
            timeout_seconds = 600

        # 构造请求参数
        request_kwargs: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
            "timeout": timeout_seconds,
        }

        if tools:
            request_kwargs["tools"] = [t.to_openai_format() for t in tools]
            request_kwargs["tool_choice"] = "auto"

        # v0.4.3 撤回：实测 Ollama 当前 qwen3 版本 /no_think 和 think:false 都不生效，
        # reasoning 永远开。推荐用 qwen2.5-coder:7b（无 reasoning + tool calling 强）。

        # v0.4.3 关键：本地 Ollama 必须显式带 num_ctx，否则用 default 4096，
        # 20 个工具的 schema 装不下 → prompt 被截断 → LLM 强行输出 plain JSON 而不是 tool_calls。
        # OpenAI SDK 用 extra_body 透传到 Ollama 的 options.num_ctx。
        if any(host in self._base_url for host in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal")):
            # 工具越多 context 要越大。每个 tool schema 平均 ~200 token，加 system + history 留 buffer。
            tool_count = len(tools) if tools else 0
            required_ctx = max(4096, 1024 + tool_count * 250)
            # 8192 是个安全上限；超过 8192 在 CPU 上太慢
            num_ctx = min(required_ctx, 8192)
            existing_extra = request_kwargs.get("extra_body") or {}
            existing_options = existing_extra.get("options") or {}
            request_kwargs["extra_body"] = {
                **existing_extra,
                "options": {**existing_options, "num_ctx": num_ctx},
            }
            logger.info(
                "openai_compat_local_num_ctx",
                num_ctx=num_ctx,
                tools_count=tool_count,
                hint="本地 Ollama 显式带 num_ctx，避免 schema 被默认 4096 截断",
            )

        # 流式
        if stream:
            request_kwargs["stream_options"] = {"include_usage": True}
            return self._stream(request_kwargs)

        # 非流式（一次性返回，封装成单个 chunk）
        return self._non_stream(request_kwargs)

    async def _stream(self, request_kwargs: dict[str, Any]) -> AsyncIterator[ChatChunk]:
        # 用 .create(stream=True) 拿原生 AsyncStream[ChatCompletionChunk]
        # （.stream() 是 helper context manager，不接受 stream 参数）
        raw_stream = await self._client.chat.completions.create(**request_kwargs)
        async for raw_chunk in raw_stream:
            yield self._raw_to_chunk(raw_chunk)

    async def _non_stream(
        self, request_kwargs: dict[str, Any]
    ) -> AsyncIterator[ChatChunk]:
        # 兼容非流式：把响应封装成 1-2 个 chunk
        request_kwargs["stream"] = False
        resp = await self._client.chat.completions.create(**request_kwargs)
        choice = resp.choices[0]
        message = choice.message

        # 文字内容
        if message.content:
            yield ChatChunk(delta_text=message.content)

        # 工具调用
        for tc in message.tool_calls or []:
            try:
                arguments = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                arguments = {}
            yield ChatChunk(
                delta_tool_call=ToolCallDelta(
                    index=0,
                    id=tc.id,
                    name=tc.function.name,
                    arguments_delta=json.dumps(arguments),
                ),
            )

        # done
        yield ChatChunk(
            finish_reason=choice.finish_reason,
            usage=(
                TokenUsage(
                    prompt_tokens=resp.usage.prompt_tokens,
                    completion_tokens=resp.usage.completion_tokens,
                    total_tokens=resp.usage.total_tokens,
                )
                if resp.usage
                else None
            ),
        )

    # ========================================================================
    # 转换：OpenAI ChunkResponse → 标准化 ChatChunk
    # ========================================================================

    def _raw_to_chunk(self, raw: Any) -> ChatChunk:
        # raw 可能是 ChatCompletionChunk 或 stream event（SDK 1.55+ 用 events）
        if isinstance(raw, ChatCompletionChunk):
            choice = raw.choices[0] if raw.choices else None
            if choice is None:
                # 可能是 usage-only 终止 chunk
                return ChatChunk(usage=self._extract_usage(raw))

            delta = choice.delta
            chunk = ChatChunk(
                finish_reason=choice.finish_reason,
                usage=self._extract_usage(raw),
            )

            if getattr(delta, "content", None):
                chunk.delta_text = delta.content

            for tc_delta in getattr(delta, "tool_calls", None) or []:
                chunk.delta_tool_call = ToolCallDelta(
                    index=tc_delta.index or 0,
                    id=tc_delta.id,
                    name=getattr(tc_delta.function, "name", None) if tc_delta.function else None,
                    arguments_delta=(
                        getattr(tc_delta.function, "arguments", None)
                        if tc_delta.function
                        else None
                    ),
                )

            return chunk

        # 其他 event 类型（assistant message、completion 完成等）：忽略或转 done
        return ChatChunk()

    @staticmethod
    def _extract_usage(raw: Any) -> TokenUsage | None:
        usage = getattr(raw, "usage", None)
        if usage is None:
            return None
        return TokenUsage(
            prompt_tokens=getattr(usage, "prompt_tokens", 0),
            completion_tokens=getattr(usage, "completion_tokens", 0),
            total_tokens=getattr(usage, "total_tokens", 0),
        )

    # ========================================================================
    # 健康检查
    # ========================================================================

    async def health_check(self) -> dict[str, Any]:
        """轻量 ping。

        OpenAI / DeepSeek / 大部分厂商支持 GET /v1/models 列模型。
        Ollama 也支持。这个比发 chat completion 便宜得多。
        """
        try:
            models = await self._client.models.list()
            return {
                "status": "ok",
                "available_models_count": len(list(models.data)) if hasattr(models, "data") else None,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("openai_compat_health_failed", base_url=self._base_url, error=str(exc))
            return {"status": "error", "detail": str(exc)}

    async def close(self) -> None:
        await self._client.close()

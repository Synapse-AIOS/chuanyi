"""LLM Gateway —— 统一模型调用入口。

按 docs/v4/09-模型网关与多模型支持.md §4 实现。

设计要点：
- 上层代码只调 LLMGateway.chat_completion
- 内部按 model name 查找适配器（OpenAI 兼容 / Anthropic / Gemini）
- 标准化中间表示：ChatChunk / ToolCall（与具体 SDK 解耦）
- 支持 Fallback Chain（Phase 3.2 实现）
- 支持成本追踪（Phase 5）
- 支持模型路由（Phase 6+）
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from chuanyi.llm.adapters.base import ModelAdapter
from chuanyi.llm.adapters.openai_compat import OpenAICompatAdapter
from chuanyi.observability import get_logger
from chuanyi.schemas.chat import ChatChunk
from chuanyi.schemas.tool import ToolPublic
from chuanyi.storage.models import Model as ModelConfig

logger = get_logger(__name__)


class LLMGateway:
    """统一 LLM 调用入口。"""

    def __init__(self) -> None:
        self._adapters_by_name: dict[str, ModelAdapter] = {}
        self._configs: dict[str, ModelConfig] = {}

    # ========================================================================
    # 注册 / 查找
    # ========================================================================

    def register(self, config: ModelConfig) -> None:
        """注册一个模型（启动时由 config_loader 或 DB 加载触发）。"""
        adapter = self._build_adapter(config)
        self._adapters_by_name[config.name] = adapter
        self._configs[config.name] = config
        logger.info(
            "model_registered",
            name=config.name,
            provider=config.provider,
            model_id=config.model_id,
        )

    def unregister(self, name: str) -> None:
        self._adapters_by_name.pop(name, None)
        self._configs.pop(name, None)

    def list_models(self) -> list[str]:
        return list(self._adapters_by_name.keys())

    def get_adapter(self, name: str) -> ModelAdapter:
        if name not in self._adapters_by_name:
            raise ModelNotFoundError(f"未注册的模型：{name}。已注册：{self.list_models()}")
        return self._adapters_by_name[name]

    def get_config(self, name: str) -> ModelConfig:
        return self._configs[name]

    # ========================================================================
    # 调用
    # ========================================================================

    async def chat_completion(
        self,
        *,
        model: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[ToolPublic] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stream: bool = True,
        timeout_seconds: int | None = None,
        fallback_chain: Sequence[str] | None = None,
    ) -> AsyncIterator[ChatChunk]:
        """流式聊天补全。

        Args:
            fallback_chain: 主模型失败时按顺序尝试的备用模型。如 ['claude-opus','gpt-4o']。
                若 stream=True，第一个 chunk 之前的失败可以切换；之后只能向上抛。
        """
        candidates: list[str] = [model]
        if fallback_chain:
            for m in fallback_chain:
                if m and m not in candidates:
                    candidates.append(m)

        last_exc: Exception | None = None
        for cand in candidates:
            try:
                adapter = self.get_adapter(cand)
                config = self._configs[cand]

                actual_temperature = temperature if temperature is not None else config.temperature
                actual_max_tokens = max_tokens if max_tokens is not None else config.max_tokens
                actual_timeout = (
                    timeout_seconds if timeout_seconds is not None else config.timeout_seconds
                )

                # adapter.chat_completion 是 async def → 调用返回 coroutine，
                # 必须先 await 才能拿到真正的 async iterator
                stream_iter = await adapter.chat_completion(
                    model_id=config.model_id,
                    messages=list(messages),
                    tools=list(tools) if tools else None,
                    temperature=actual_temperature,
                    max_tokens=actual_max_tokens,
                    stream=stream,
                    timeout_seconds=actual_timeout,
                )
                if cand != model:
                    logger.warning("llm_fallback_engaged", primary=model, used=cand)
                return stream_iter
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "llm_candidate_failed",
                    model=cand,
                    error=str(exc),
                )
                continue

        raise LLMUnavailableError(
            f"所有候选模型都失败：tried={candidates}, last={last_exc}"
        )

    async def health_check(self, model: str) -> dict[str, Any]:
        """检查某模型 endpoint 是否健康。"""
        try:
            adapter = self.get_adapter(model)
            return await adapter.health_check()
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "detail": str(exc)}

    async def health_check_all(self) -> dict[str, dict[str, Any]]:
        """对所有已注册模型并行 health_check。"""
        import asyncio

        names = self.list_models()
        results = await asyncio.gather(
            *(self.health_check(n) for n in names),
            return_exceptions=True,
        )
        out: dict[str, dict[str, Any]] = {}
        for n, r in zip(names, results, strict=False):
            if isinstance(r, Exception):
                out[n] = {"status": "error", "detail": str(r)}
            else:
                out[n] = r  # type: ignore[assignment]
        return out

    # ========================================================================
    # 构造适配器
    # ========================================================================

    @staticmethod
    def _build_adapter(config: ModelConfig) -> ModelAdapter:
        """按 provider 构造对应的适配器。"""
        provider = config.provider.lower()

        # OpenAI 兼容协议覆盖最广
        # 详见 docs/v4/09-模型网关与多模型支持.md §3.1
        if provider in (
            "openai",
            "openai_compat",
            "ollama",
            "vllm",
            "deepseek",
            "doubao",
            "volcengine",  # 火山引擎别名
            "qwen",
            "dashscope",
            "glm",
            "zhipu",
            "kimi",
            "moonshot",
            "wenxin",
            "qianfan",
        ):
            return OpenAICompatAdapter(
                base_url=config.base_url,
                api_key_env=config.api_key_env,
                extra=config.extra or {},
            )

        if provider == "anthropic":
            from chuanyi.llm.adapters.anthropic import AnthropicAdapter

            return AnthropicAdapter(
                base_url=config.base_url or None,
                api_key_env=config.api_key_env,
                extra=config.extra or {},
            )

        if provider == "gemini":
            from chuanyi.llm.adapters.gemini import GeminiAdapter

            return GeminiAdapter(
                api_key_env=config.api_key_env,
                extra=config.extra or {},
            )

        raise ValueError(f"未知 provider：{provider}")


# ============================================================================
# 异常
# ============================================================================


class ModelNotFoundError(KeyError):
    """请求了未注册的模型。"""


class LLMTimeoutError(TimeoutError):
    """LLM 调用超时。"""


class LLMUnavailableError(RuntimeError):
    """LLM endpoint 不可用。"""


# ============================================================================
# 单例
# ============================================================================

_gateway: LLMGateway | None = None


def get_gateway() -> LLMGateway:
    global _gateway
    if _gateway is None:
        _gateway = LLMGateway()
    return _gateway


def override_gateway_for_test(gateway: LLMGateway) -> None:
    global _gateway
    _gateway = gateway


def reset_gateway() -> None:
    global _gateway
    _gateway = None

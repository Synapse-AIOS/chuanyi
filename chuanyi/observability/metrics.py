"""Prometheus 指标 —— v4 §00 Layer 1 / §11.

设计要点：
- 仅在导入时注册 Counter/Histogram，避免重复注册（用 try/except 兜底）
- 模块顶部不调 prometheus_client.REGISTRY；让 prometheus_client 走默认 registry
- 给 chat / inline / mode_dispatcher / action_translator 提供 record helpers

⚠️ 如果 prometheus_client 未安装（最小化部署），所有 record_* 静默 no-op。
"""

from __future__ import annotations

from contextlib import contextmanager
from time import perf_counter
from typing import Any, Iterator

try:
    from prometheus_client import (  # type: ignore[import-not-found]
        CONTENT_TYPE_LATEST,
        Counter,
        Histogram,
        generate_latest,
    )

    _ENABLED = True
except ImportError:  # pragma: no cover
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4"
    _ENABLED = False

    def generate_latest() -> bytes:  # type: ignore[no-redef]
        return b"# prometheus_client not installed\n"


# ============================================================================
# 指标定义（仅在 prometheus_client 可用时实际注册）
# ============================================================================


class _NoopMetric:
    def labels(self, *args: Any, **kwargs: Any) -> "_NoopMetric":
        return self

    def inc(self, *_args: Any, **_kwargs: Any) -> None: ...
    def observe(self, *_args: Any, **_kwargs: Any) -> None: ...


def _counter(name: str, doc: str, labelnames: list[str] | None = None) -> Any:
    if not _ENABLED:
        return _NoopMetric()
    try:
        return Counter(name, doc, labelnames or [])
    except ValueError:  # 已注册
        return _NoopMetric()


def _histogram(name: str, doc: str, labelnames: list[str] | None = None) -> Any:
    if not _ENABLED:
        return _NoopMetric()
    try:
        return Histogram(name, doc, labelnames or [])
    except ValueError:
        return _NoopMetric()


# Chat
chat_requests_total = _counter(
    "chuanyi_chat_requests_total", "Chat 请求总数", ["app", "status"]
)
chat_duration_seconds = _histogram(
    "chuanyi_chat_duration_seconds", "Chat 端到端耗时（秒）", ["app"]
)

# Tool dispatch
tool_calls_total = _counter(
    "chuanyi_tool_calls_total", "Tool 调用总数", ["app", "tool", "mode", "status"]
)
tool_duration_seconds = _histogram(
    "chuanyi_tool_duration_seconds", "Tool 调用耗时（秒）", ["app", "mode"]
)

# Inline mode
inline_fetch_total = _counter(
    "chuanyi_inline_fetch_total", "Inline 模式外部 API 调用总数", ["tool", "outcome"]
)

# LLM gateway
llm_calls_total = _counter(
    "chuanyi_llm_calls_total", "LLM 调用总数", ["model", "status"]
)
llm_tokens_total = _counter(
    "chuanyi_llm_tokens_total", "LLM token 计数", ["model", "kind"]
)


# ============================================================================
# Helpers
# ============================================================================


@contextmanager
def measure(metric: Any, labels: dict[str, str] | None = None) -> Iterator[None]:
    """Histogram 计时上下文。"""
    start = perf_counter()
    try:
        yield
    finally:
        try:
            m = metric.labels(**(labels or {})) if labels else metric
            m.observe(perf_counter() - start)
        except Exception:  # noqa: BLE001
            pass


def record_tool_call(
    *, app: str, tool: str, mode: str, status: str, duration_s: float
) -> None:
    try:
        tool_calls_total.labels(app=app, tool=tool, mode=mode, status=status).inc()
        tool_duration_seconds.labels(app=app, mode=mode).observe(duration_s)
    except Exception:  # noqa: BLE001
        pass


def record_chat(*, app: str, status: str, duration_s: float) -> None:
    try:
        chat_requests_total.labels(app=app, status=status).inc()
        chat_duration_seconds.labels(app=app).observe(duration_s)
    except Exception:  # noqa: BLE001
        pass


def record_inline_fetch(*, tool: str, outcome: str) -> None:
    try:
        inline_fetch_total.labels(tool=tool, outcome=outcome).inc()
    except Exception:  # noqa: BLE001
        pass


def record_llm_call(
    *,
    model: str,
    status: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    try:
        llm_calls_total.labels(model=model, status=status).inc()
        if prompt_tokens:
            llm_tokens_total.labels(model=model, kind="prompt").inc(prompt_tokens)
        if completion_tokens:
            llm_tokens_total.labels(model=model, kind="completion").inc(completion_tokens)
    except Exception:  # noqa: BLE001
        pass


def render_metrics() -> tuple[bytes, str]:
    """渲染 Prometheus 格式（供 /metrics 端点）。"""
    return generate_latest(), CONTENT_TYPE_LATEST


__all__ = [
    "measure",
    "record_chat",
    "record_inline_fetch",
    "record_llm_call",
    "record_tool_call",
    "render_metrics",
]

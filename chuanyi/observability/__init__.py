"""可观测性模块。

按 docs/v4/00-架构总览.md Layer 1 设计：
- logging（结构化 JSON 日志）
- metrics（Prometheus）—— Sprint 2.4
- tracing（OpenTelemetry）—— 后续 Sprint
"""

from chuanyi.observability.logging import configure_logging, get_logger
from chuanyi.observability.metrics import (
    measure,
    record_chat,
    record_inline_fetch,
    record_llm_call,
    record_tool_call,
    render_metrics,
)

__all__ = [
    "configure_logging",
    "get_logger",
    "measure",
    "record_chat",
    "record_inline_fetch",
    "record_llm_call",
    "record_tool_call",
    "render_metrics",
]

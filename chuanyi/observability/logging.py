"""结构化日志（structlog）。

设计目标：
- 日志格式 JSON（生产）/ console（开发）
- 关键字段：trace_id / app / user_id / event / duration_ms
- 与 OpenTelemetry tracing 联动（trace_id 自动注入）
- PII 脱敏（按 v4 §11 配置）—— Phase 5+ 强化
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.types import EventDict, Processor


def _add_severity(_: Any, __: str, event_dict: EventDict) -> EventDict:
    """把 structlog level 映射到 GCP / 通用日志系统的 severity 字段。"""
    if "level" in event_dict:
        event_dict["severity"] = event_dict["level"].upper()
    return event_dict


def configure_logging(level: str = "info", fmt: str = "json") -> None:
    """配置全局日志。

    Args:
        level: debug / info / warning / error
        fmt: json（生产）/ console（开发）
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        _add_severity,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if fmt == "json":
        renderer: Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # 让标准 logging 也走 structlog
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(log_level)

    # 抑制噪音库
    for noisy in ("uvicorn.access", "httpx", "httpcore", "openai._base_client"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """获取一个结构化 logger。

    用法：
        logger = get_logger(__name__)
        logger.info("user_action", user_id="123", action="search")
    """
    return structlog.get_logger(name)

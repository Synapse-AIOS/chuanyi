"""CRE 响应信封（ChuanYi Response Envelope）解析。

按 docs/v4/03-Tool协议.md §6 实现。

设计要点：
- 后端响应根含 `chuanyi` 字段时走 CRE 路径（零 mapping 配置）
- chuanyi 字段含 render / schema / summary / chart_type 等
- data 字段是真实业务数据，按 render 类型用不同方式装配
- 失败时返回 None，由 querier 退回 chart_mapping 路径
"""

from __future__ import annotations

from typing import Any

from chuanyi.observability import get_logger
from chuanyi.schemas.action import (
    CardAction,
    ChartAction,
    CodeAction,
    JsonAction,
    ReceiptAction,
    ReceiptArtifact,
    ReceiptDetail,
    TableAction,
    TableColumn,
    TableConfig,
    TablePagination,
    TextAction,
)

logger = get_logger(__name__)


CRE_FIELD = "chuanyi"


def has_envelope(raw: Any, field_name: str = CRE_FIELD) -> bool:
    """检测响应根是否含 CRE 字段。"""
    return isinstance(raw, dict) and field_name in raw and isinstance(raw[field_name], dict)


def parse_envelope(
    raw: Any,
    *,
    action_id: str,
    trace_id: str | None,
    field_name: str = CRE_FIELD,
) -> ChartAction | TableAction | CardAction | TextAction | CodeAction | ReceiptAction | JsonAction | None:
    """把 CRE 信封解析成 Action。

    Returns:
        Action 或 None（不符合 CRE 规范，让 querier 退回 chart_mapping）
    """
    if not has_envelope(raw, field_name):
        return None

    envelope: dict[str, Any] = raw[field_name]
    render = envelope.get("render")
    if not render:
        logger.warning("cre_missing_render", trace_id=trace_id)
        return None

    title = envelope.get("title")
    schema = envelope.get("schema") or {}
    data = raw.get("data")

    try:
        if render == "chart":
            return _build_chart(envelope, data, title, action_id, trace_id)
        if render == "table":
            return _build_table(envelope, schema, data, title, action_id, trace_id)
        if render == "card":
            return _build_card(envelope, schema, data, title, action_id, trace_id)
        if render == "text":
            return _build_text(envelope, data, title, action_id, trace_id)
        if render == "code":
            return _build_code(envelope, data, title, action_id, trace_id)
        if render == "receipt":
            return _build_receipt(envelope, data, title, action_id, trace_id)
        if render == "json":
            return JsonAction(
                id=action_id, title=title, content=data, trace_id=trace_id,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "cre_parse_failed",
            render=render,
            error=str(exc),
            trace_id=trace_id,
        )
        return None

    logger.warning("cre_unknown_render", render=render, trace_id=trace_id)
    return None


# ============================================================================
# 各类型构造器
# ============================================================================


def _build_chart(
    envelope: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> ChartAction:
    """data 期望为 {series: [...]}, {x_axis: [...], series: [...]} 等结构。"""
    chart_type = envelope.get("chart_type", "bar")
    config: dict[str, Any] = {"title": title} if title else {}

    if isinstance(data, dict):
        config.update(data)
    elif isinstance(data, list):
        config["series"] = [{"data": data}]

    return ChartAction(
        id=action_id,
        title=title,
        chart_type=chart_type,
        config=config,
        summary=envelope.get("summary"),
        trace_id=trace_id,
    )


def _build_table(
    envelope: dict[str, Any],
    schema: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> TableAction:
    rows = data if isinstance(data, list) else (data.get("rows", []) if isinstance(data, dict) else [])
    columns_def = schema.get("columns", [])
    columns = [TableColumn(**c) for c in columns_def]
    if not columns and rows and isinstance(rows[0], dict):
        columns = [TableColumn(key=k, label=k) for k in rows[0]]

    pagination_cfg = schema.get("pagination")
    pagination = TablePagination(**pagination_cfg) if pagination_cfg else None

    return TableAction(
        id=action_id,
        title=title,
        config=TableConfig(columns=columns, rows=rows, pagination=pagination),
        summary=envelope.get("summary"),
        trace_id=trace_id,
    )


def _build_card(
    envelope: dict[str, Any],
    schema: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> CardAction:
    variant = envelope.get("variant", "metric")
    if isinstance(data, dict):
        config = data
    else:
        config = {"value": data}
    if schema:
        config = {**config, **schema}
    return CardAction(
        id=action_id,
        title=title,
        variant=variant,  # type: ignore[arg-type]
        config=config,
        trace_id=trace_id,
    )


def _build_text(
    envelope: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> TextAction:
    return TextAction(
        id=action_id,
        title=title,
        format=envelope.get("format", "markdown"),  # type: ignore[arg-type]
        content=str(data) if data is not None else "",
        variant=envelope.get("variant", "default"),  # type: ignore[arg-type]
        trace_id=trace_id,
    )


def _build_code(
    envelope: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> CodeAction:
    return CodeAction(
        id=action_id,
        title=title,
        language=envelope.get("language", "text"),
        content=str(data) if data is not None else "",
        filename=envelope.get("filename"),
        copyable=envelope.get("copyable", True),
        trace_id=trace_id,
    )


def _build_receipt(
    envelope: dict[str, Any],
    data: Any,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> ReceiptAction:
    if not isinstance(data, dict):
        data = {"status": "success"}

    artifacts = []
    for art in data.get("artifacts", []) or []:
        if isinstance(art, dict):
            artifacts.append(ReceiptArtifact(**art))

    details = []
    for det in data.get("details", []) or []:
        if isinstance(det, dict):
            details.append(ReceiptDetail(**det))

    return ReceiptAction(
        id=action_id,
        title=title,
        status=data.get("status", "success"),  # type: ignore[arg-type]
        summary=envelope.get("summary") or data.get("summary", ""),
        details=details or None,
        artifacts=artifacts or None,
        duration_ms=data.get("duration_ms"),
        trace_id=trace_id,
    )

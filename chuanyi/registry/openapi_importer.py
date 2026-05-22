"""OpenAPI 导入：把 ParseResult 写入 DB。

被 admin/openapi/import API 与 CLI `chuanyi openapi import` 调用。
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.registry.openapi_parser import ParseResult, _translate_lm_mapping
from chuanyi.storage.models import OpenApiSnapshot, Tool, Toolset

logger = get_logger(__name__)


def _normalize_override_keys(overrides: dict[str, Any]) -> dict[str, Any]:
    """把前端按 x-cy-* 提交的覆盖归一到 x-chuanyi-*（跟 parser 同款逻辑）。

    特殊：x-cy-render（dict）拆 subtype/title/chart_type；
          x-cy-result-mapping 翻译成 x-chuanyi-chart-mapping 并把内部字段适配。
    """
    if not isinstance(overrides, dict):
        return {}
    out: dict[str, Any] = dict(overrides)

    SPECIAL = {"render", "result-mapping"}
    for k in list(out.keys()):
        if not (isinstance(k, str) and k.startswith("x-cy-")):
            continue
        suffix = k[len("x-cy-") :]
        if suffix in SPECIAL:
            continue
        alias = "x-chuanyi-" + suffix
        if alias not in out:
            out[alias] = out[k]

    cy_render = out.get("x-cy-render")
    if isinstance(cy_render, dict):
        if "x-chuanyi-render" not in out:
            rstr = cy_render.get("subtype") or cy_render.get("type")
            if isinstance(rstr, str):
                out["x-chuanyi-render"] = rstr
        if "x-chuanyi-title" not in out and isinstance(cy_render.get("title"), str):
            out["x-chuanyi-title"] = cy_render["title"]
        if "x-chuanyi-chart-type" not in out and isinstance(cy_render.get("chart_type"), str):
            out["x-chuanyi-chart-type"] = cy_render["chart_type"]
    elif isinstance(cy_render, str) and "x-chuanyi-render" not in out:
        out["x-chuanyi-render"] = cy_render

    if "x-chuanyi-chart-mapping" not in out:
        cy_mapping = out.get("x-cy-result-mapping")
        if isinstance(cy_mapping, dict):
            out["x-chuanyi-chart-mapping"] = _translate_lm_mapping(
                out.get("x-chuanyi-render"), cy_mapping
            )
    return out


class ImportSummary:
    """导入结果摘要。"""

    def __init__(self) -> None:
        self.toolset_id: int | None = None
        self.imported_count: int = 0
        self.skipped_count: int = 0
        self.errors: list[str] = []

    def to_dict(self) -> dict[str, Any]:
        return {
            "toolset_id": self.toolset_id,
            "imported_count": self.imported_count,
            "skipped_count": self.skipped_count,
            "errors": self.errors,
        }


async def import_openapi(
    *,
    session: AsyncSession,
    app_name: str,
    toolset_name: str,
    raw_content: str,
    parse_result: ParseResult,
    source_type: str,
    source_url: str | None = None,
    source_path: str | None = None,
    base_url: str,
    auth_config: dict[str, Any] | None = None,
    identity_passthrough: dict[str, str] | None = None,
    timeout_seconds: int = 10,
    selected_operations: set[str] | None = None,
    operation_overrides: dict[str, dict[str, Any]] | None = None,
) -> ImportSummary:
    """把 OpenAPI 解析结果写入 DB。

    流程：
    1. 找到 / 创建 Toolset
    2. 删除该 Toolset 已有的 Tool（覆盖式）
    3. 按 selected_operations 筛选要导入的工具
    4. 应用 operation_overrides（开发者在导入向导第 3 步覆盖的字段）
    5. 写入 tools 表
    6. 创建 openapi_snapshot 记录
    7. 更新 toolset.refresh_status / last_refreshed_at
    """
    summary = ImportSummary()

    # 找/创建 toolset
    stmt = select(Toolset).where(
        Toolset.app_name == app_name,
        Toolset.name == toolset_name,
    )
    toolset = (await session.execute(stmt)).scalar_one_or_none()

    if toolset is None:
        toolset = Toolset(
            app_name=app_name,
            name=toolset_name,
            source_type=source_type,
            source_url=source_url,
            source_path=source_path,
            base_url=base_url,
            auth_config=auth_config or {},
            identity_passthrough=identity_passthrough or {},
            timeout_seconds=timeout_seconds,
        )
        session.add(toolset)
        await session.flush()  # 拿到 id
    else:
        # 更新元信息
        toolset.source_type = source_type
        toolset.source_url = source_url
        toolset.source_path = source_path
        toolset.base_url = base_url
        if auth_config is not None:
            toolset.auth_config = auth_config
        if identity_passthrough is not None:
            toolset.identity_passthrough = identity_passthrough
        toolset.timeout_seconds = timeout_seconds

    # 计算内容指纹
    sha256 = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()
    toolset.source_content_sha256 = sha256

    # 删除旧 tools（覆盖式）
    await session.execute(delete(Tool).where(Tool.toolset_id == toolset.id))

    # 写入新 tools
    overrides = operation_overrides or {}
    for meta in parse_result.tools:
        if selected_operations is not None and meta.operation_id not in selected_operations:
            summary.skipped_count += 1
            continue

        # 应用 overrides
        op_overrides = overrides.get(meta.operation_id, {}) or {}
        # v0.4.2：op_overrides 也跟 OpenAPI operation 同样的前缀规则。
        # 老 bug：parser 兼容了 x-cy-*，但这里的 overrides 还是只读 x-chuanyi-*，
        # 导致前端按 v0.2 docs 提交 x-cy-render / x-cy-chart-mapping 等覆盖被默默丢。
        op_overrides = _normalize_override_keys(op_overrides)

        tool = Tool(
            toolset_id=toolset.id,
            operation_id=meta.operation_id,
            method=meta.method,
            path=meta.path,
            summary=meta.summary,
            description=meta.description,
            parameters=[p.model_dump(by_alias=True, exclude_none=True) for p in meta.parameters],
            request_body=meta.request_body,
            semantic_mode=op_overrides.get("x-chuanyi-mode", meta.semantic_mode),
            link_template=op_overrides.get("x-chuanyi-link-template", meta.link_template),
            title=op_overrides.get("x-chuanyi-title", meta.title),
            render=op_overrides.get("x-chuanyi-render", meta.render),
            chart_type=op_overrides.get("x-chuanyi-chart-type", meta.chart_type),
            chart_mapping=op_overrides.get("x-chuanyi-chart-mapping", meta.chart_mapping),
            summary_path=op_overrides.get("x-chuanyi-summary-path", meta.summary_path),
            executor=op_overrides.get("x-chuanyi-executor", meta.executor),
            executor_config=op_overrides.get("x-chuanyi-executor-config", meta.executor_config),
            cre_enabled=op_overrides.get("x-chuanyi-cre", meta.cre_enabled),
            external=meta.external,
            open_in=op_overrides.get("x-chuanyi-open-in", meta.open_in),
            ignored=meta.ignored,
            allow_delete=meta.allow_delete,
            inline_fallback=meta.inline_fallback,
            confirm_required=meta.confirm_required,
            form_fields=meta.form_fields,
            form_required=bool(getattr(meta, "form_required", False)),
            choice_options=meta.choice_options,
            upload_config=meta.upload_config,
            parse_warnings=meta.parse_warnings,
            # v0.3：x-cy-test-prompts 解析后存到 DB（之前漏写，导致 Playground 显示"未配置"）
            test_prompts=meta.test_prompts,
        )
        session.add(tool)
        summary.imported_count += 1

    # 写 snapshot（按需保留最近 N 个）
    snapshot = OpenApiSnapshot(
        toolset_id=toolset.id,
        sha256=sha256,
        content=raw_content,
        parsed_tools_count=summary.imported_count,
        parse_warnings=[
            {
                "level": w.level,
                "message": w.message,
                "operation_id": w.operation_id,
                "field_path": w.field_path,
            }
            for w in parse_result.warnings
        ],
    )
    session.add(snapshot)

    # 更新 toolset 状态
    toolset.refresh_status = "success" if not parse_result.has_errors() else "error"
    toolset.refresh_error = (
        "; ".join(e.message for e in parse_result.errors)
        if parse_result.has_errors()
        else None
    )
    toolset.last_refreshed_at = datetime.now(timezone.utc)

    await session.commit()

    summary.toolset_id = toolset.id
    logger.info(
        "openapi_imported",
        app=app_name,
        toolset=toolset_name,
        imported=summary.imported_count,
        skipped=summary.skipped_count,
        warnings=len(parse_result.warnings),
    )
    return summary

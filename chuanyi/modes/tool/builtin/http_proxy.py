"""http_proxy 执行器 —— 转发到外部 HTTP API 后按 render 输出 Action。

按 docs/v4/05-Python扩展.md §3.1 实现。

与 inline 模式的区别：
- inline 是 LLM 看到的"读类操作"模式
- http_proxy 是 tool 模式下的"读 / 写"通用执行器（写操作要走 tool 模式以便审计 + 后续接 Confirm）

复用 inline.querier 的核心逻辑（URL render + auth + body 构造 + dual-track）。
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from chuanyi.modes.inline.chart_mapping import apply_mapping, extract_summary
from chuanyi.modes.inline.cre_envelope import has_envelope, parse_envelope
from chuanyi.modes.tool.base import (
    ExecutionContext,
    Executor,
    ToolExecutionError,
)
from chuanyi.observability import get_logger, record_tool_call
from chuanyi.registry.auth import build_auth_headers
from chuanyi.registry.identity import inject_identity
from chuanyi.registry.url_template import render_url_template
from chuanyi.schemas.action import Action, JsonAction, ReceiptAction

logger = get_logger(__name__)


class HttpProxyExecutor(Executor):
    """转发到外部 API + 解析响应。"""

    name = "http_proxy"

    async def run(self, ctx: ExecutionContext) -> Action:
        import time

        tool = ctx.tool
        start = time.perf_counter()

        # 构造 URL
        template = tool.link_template or tool.path
        query_param_names = {p.name for p in tool.parameters if p.in_ == "query"}
        url = render_url_template(
            template,
            ctx.args,
            base_url=tool.base_url,
            path=tool.path,
            query_param_names=query_param_names,
        )

        # Headers
        headers = build_auth_headers(tool.auth_config or {})
        inject_identity(headers, ctx.user_context, tool.identity_passthrough or {})

        # v0.5：透传业务方 e-context（opaque blob，业务 API 自己验）
        e_ctx_raw = ctx.user_context.get("e_context_raw") if isinstance(ctx.user_context, dict) else None
        if e_ctx_raw:
            ec_name = (tool.auth_config or {}).get("e_context_header_name") or "X-E-Context"
            if headers is None:
                headers = {}
            headers[ec_name] = str(e_ctx_raw)

        # Body：非 query/path 参数进 body
        body: dict[str, Any] | None = None
        if tool.method.upper() in ("POST", "PUT", "PATCH"):
            non_qp = {p.name for p in tool.parameters if p.in_ in ("query", "path")}
            body_args = {k: v for k, v in ctx.args.items() if k not in non_qp}
            if body_args:
                body = body_args

        timeout = tool.timeout_seconds or 10
        external_status: int | None = None
        try:
            client = ctx.http_client
            owns_client = client is None
            if owns_client:
                client = httpx.AsyncClient(timeout=timeout)
            try:
                resp = await client.request(  # type: ignore[union-attr]
                    method=tool.method,
                    url=url,
                    headers=headers,
                    json=body,
                )
                external_status = resp.status_code
                resp.raise_for_status()
                try:
                    raw = resp.json()
                except ValueError:
                    raw = resp.text
            finally:
                if owns_client and client is not None:
                    await client.aclose()
        except httpx.HTTPError as exc:
            duration_s = time.perf_counter() - start
            record_tool_call(
                app=tool.app_name,
                tool=tool.operation_id,
                mode="tool",
                status="error",
                duration_s=duration_s,
            )
            logger.warning(
                "http_proxy_failed",
                tool=tool.operation_id,
                url=url,
                error=str(exc),
                trace_id=ctx.trace_id,
            )
            raise ToolExecutionError(
                f"调用外部 API 失败：{tool.operation_id}: {exc}",
                code="http_proxy_failed",
            ) from exc

        action = self._build_action(tool, ctx, raw, external_status)

        record_tool_call(
            app=tool.app_name,
            tool=tool.operation_id,
            mode="tool",
            status="ok",
            duration_s=time.perf_counter() - start,
        )

        return action

    # ------------------------------------------------------------------------

    @staticmethod
    def _build_action(
        tool: Any,
        ctx: ExecutionContext,
        raw: Any,
        external_status: int | None,
    ) -> Action:
        action_id = ExecutionContext.gen_action_id()
        title = tool.title or tool.summary

        # CRE 优先
        if has_envelope(raw):
            cre = parse_envelope(raw, action_id=action_id, trace_id=ctx.trace_id)
            if cre is not None:
                return cre

        # render 字段决定形态
        if tool.render:
            action = apply_mapping(
                raw,
                render=tool.render,
                chart_type=tool.chart_type,
                mapping=tool.chart_mapping,
                title=title,
                action_id=action_id,
                trace_id=ctx.trace_id,
            )
            summary = extract_summary(raw, tool.summary_path)
            if summary and hasattr(action, "summary"):
                try:
                    action.summary = summary  # type: ignore[union-attr]
                except (AttributeError, TypeError):
                    pass
            return action

        # 写类操作 → 默认输出 ReceiptAction
        if tool.method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
            return ReceiptAction(
                id=action_id,
                title=title,
                status="success",
                summary=_extract_message(raw) or f"{tool.method} {tool.path} 已完成",
                trace_id=ctx.trace_id,
            )

        # 读类无 render → JSON 兜底
        return JsonAction(
            id=action_id,
            title=title,
            content=raw,
            collapsible=True,
            trace_id=ctx.trace_id,
        )


def _extract_message(raw: Any) -> str | None:
    if isinstance(raw, dict):
        for k in ("message", "msg", "summary", "description"):
            v = raw.get(k)
            if isinstance(v, str):
                return v
    return None


__all__ = ["HttpProxyExecutor"]

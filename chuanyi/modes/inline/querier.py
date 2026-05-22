"""Inline Querier —— inline 模式的入口。

按 docs/v4/00-架构总览.md Layer 4b + 03-Tool协议.md §5-6 实现。

流程：
1. 用 url_template 拼接外部 URL
2. 注入认证 Header + identity_passthrough
3. 调外部 API（httpx，10s 默认超时）
4. 双轨决策：
   - 响应根含 `chuanyi` 字段 → CRE 路径（直接构造 Action）
   - 否则 → chart_mapping 路径（按配置抽取）
   - 都没匹配 → JSON 兜底
5. 失败降级：
   - inline_fallback=link → 失败时降级为 LinkAction
   - 否则抛 InlineFetchError，让 ReAct 让 LLM 自纠
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from chuanyi.modes.inline.chart_mapping import apply_mapping, extract_summary
from chuanyi.modes.inline.cre_envelope import has_envelope, parse_envelope
from chuanyi.modes.link.generator import generate_link
from chuanyi.observability import get_logger, record_inline_fetch
from chuanyi.registry.auth import build_auth_headers
from chuanyi.registry.identity import inject_identity
from chuanyi.registry.url_template import render_url_template
from chuanyi.schemas.action import Action
from chuanyi.schemas.tool import ToolMeta

logger = get_logger(__name__)


class InlineFetchError(RuntimeError):
    """调外部 API 失败，且未配置降级。"""


def _gen_action_id() -> str:
    return f"act_{uuid.uuid4().hex[:12]}"


def _query_param_names(tool: ToolMeta) -> set[str]:
    return {p.name for p in tool.parameters if p.in_ == "query"}


async def query_inline(
    tool: ToolMeta,
    args: dict[str, Any],
    user_context: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> Action:
    """inline 模式主入口。"""
    # v0.4：列表预览硬上限。LLM 没传时注入默认 10；传了但超过 100 时强制压回 100。
    # 防止 LLM 一不小心拉千万行回 chat（写默认 + 写硬顶上限两道护栏）。
    param_names = {p.name for p in (tool.parameters or [])}
    HARD_CAP = 100
    if "limit" in param_names:
        if "limit" not in args:
            args = {**args, "limit": 10}
        else:
            try:
                if int(args["limit"]) > HARD_CAP:
                    logger.warning(
                        "limit_clamped",
                        tool=tool.operation_id,
                        requested=args["limit"], cap=HARD_CAP,
                    )
                    args = {**args, "limit": HARD_CAP}
            except (TypeError, ValueError):
                args = {**args, "limit": 10}

    # 1. 构造请求
    template = tool.link_template or tool.path
    url = render_url_template(
        template,
        args,
        base_url=tool.base_url,
        path=tool.path,
        query_param_names=_query_param_names(tool),
    )
    headers = build_auth_headers(tool.auth_config or {})
    inject_identity(headers, user_context, tool.identity_passthrough or {})

    # v0.5：透传业务方 e-context（opaque blob，业务 API 自己验自己签名）
    # toolset 可配置 e_context_header_name 自定义 header 名（默认 X-E-Context）
    e_context_raw = user_context.get("e_context_raw") if isinstance(user_context, dict) else None
    if e_context_raw:
        ec_header_name = (tool.auth_config or {}).get("e_context_header_name") or "X-E-Context"
        if headers is None:
            headers = {}
        headers[ec_header_name] = str(e_context_raw)

    # 仅传 in: body / formData 类型参数到 body（之前用否定列表把 header / cookie 也塞进去）
    # v0.4.2：白名单更安全，避免敏感 header 字段（如自定义 Token）泄进 JSON body
    body = None
    if tool.method.upper() in ("POST", "PUT", "PATCH"):
        body_param_names = {
            p.name for p in tool.parameters
            if p.in_ in ("body", "formData") or p.in_ is None  # in 没声明默认归 body
        }
        # 没显式 body 参数声明（典型 OpenAPI 用 requestBody）→ 把所有非 query/path/header/cookie 的塞进去
        if not body_param_names:
            excluded = {p.name for p in tool.parameters if p.in_ in ("query", "path", "header", "cookie")}
            body_param_names = {k for k in args.keys() if k not in excluded}
        body_args = {k: v for k, v in args.items() if k in body_param_names}
        if body_args:
            body = body_args
        # header 类型参数注入到 headers（之前完全没处理）
        for p in tool.parameters:
            if p.in_ == "header" and p.name in args and args[p.name] is not None:
                # 不覆盖已有 header（auth 优先）
                if p.name not in (headers or {}):
                    if headers is None:
                        headers = {}
                    headers[p.name] = str(args[p.name])

    timeout = tool.timeout_seconds or 10

    # 2. 发请求
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(
                method=tool.method,
                url=url,
                headers=headers,
                json=body,
            )
            # v0.4.3：4xx 错误前先抢救 response body 出来，便于 LLM 自纠参数
            error_body = None
            if 400 <= resp.status_code < 500:
                try:
                    error_body = resp.json()
                except ValueError:
                    error_body = resp.text[:500] if resp.text else None
            resp.raise_for_status()
            try:
                raw = resp.json()
            except ValueError:
                raw = resp.text
    except httpx.HTTPError as exc:
        logger.warning(
            "inline_fetch_failed",
            tool=tool.operation_id,
            url=url,
            error=str(exc),
            trace_id=trace_id,
        )
        # 失败降级
        if tool.inline_fallback == "link":
            record_inline_fetch(tool=tool.operation_id, outcome="fallback_link")
            logger.info("inline_fallback_to_link", tool=tool.operation_id, trace_id=trace_id)
            return await generate_link(tool, args, user_context, trace_id=trace_id)
        record_inline_fetch(tool=tool.operation_id, outcome="error")

        # v0.4.3：4xx 错误时把业务 API 的 validation 详情拼进异常消息，
        # ReAct 循环回喂给 LLM 后，LLM 能看到"哪个字段错了"自己重试。
        err_detail = ""
        try:
            if "error_body" in dir() and error_body:  # noqa: F821
                import json as _json
                err_detail = "\n业务 API 返回详情（用这个修正参数后重试）：" + (
                    _json.dumps(error_body, ensure_ascii=False)[:800]  # noqa: F821
                    if isinstance(error_body, dict) else str(error_body)[:800]  # noqa: F821
                )
        except Exception:  # noqa: BLE001
            pass
        raise InlineFetchError(
            f"调用外部 API 失败：{tool.operation_id} → {url}: {exc}{err_detail}"
        ) from exc

    record_inline_fetch(tool=tool.operation_id, outcome="ok")

    # 3. 双轨决策：CRE 优先
    action_id = _gen_action_id()
    title = tool.title or tool.summary

    if has_envelope(raw):
        logger.debug("inline_via_cre", tool=tool.operation_id, trace_id=trace_id)
        cre_action = parse_envelope(raw, action_id=action_id, trace_id=trace_id)
        if cre_action is not None:
            return cre_action

    # 路径 A：chart_mapping
    logger.debug("inline_via_chart_mapping", tool=tool.operation_id, trace_id=trace_id)
    summary = extract_summary(raw, tool.summary_path)
    action = apply_mapping(
        raw,
        render=tool.render or "json",
        chart_type=tool.chart_type,
        mapping=tool.chart_mapping,
        title=title,
        action_id=action_id,
        trace_id=trace_id,
        # v0.4：传 args 给 _build_view_more 回填查询条件，base_url 用来拼绝对 URL
        args=args,
        base_url=tool.base_url,
    )
    # 把 summary 注入（仅 ChartAction / TableAction 支持）
    if summary and hasattr(action, "summary"):
        try:
            action.summary = summary  # type: ignore[union-attr]
        except (AttributeError, TypeError):
            pass

    # v0.4.2：把实际 URL/status 挂到 action（pydantic 用 model_config 兼容外加属性）
    # action_translator 写审计时取 _external_url/_external_status。
    try:
        object.__setattr__(action, "_external_url", url)
        object.__setattr__(action, "_external_status", resp.status_code)
    except Exception:  # noqa: BLE001
        pass

    return action  # type: ignore[return-value]

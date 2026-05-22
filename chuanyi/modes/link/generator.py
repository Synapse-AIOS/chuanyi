"""LinkAction / EmbedAction 生成器（Layer 4a）。

按 docs/v4/02-Action协议.md §3 实现。

特点：
- 不调任何外部 API（这是 link 模式的核心契约 —— 不变量 3）
- 仅按 link_template 渲染 URL
- 根据 tool.open_in 决定输出 LinkAction 还是 EmbedAction
- 自动处理 Path/Query 参数
"""

from __future__ import annotations

import uuid
from typing import Any

from chuanyi.observability import get_logger
from chuanyi.registry.url_template import render_url_template
from chuanyi.schemas.action import EmbedAction, LinkAction
from chuanyi.schemas.tool import ToolMeta

logger = get_logger(__name__)


def _gen_action_id() -> str:
    return f"act_{uuid.uuid4().hex[:12]}"


def _query_param_names(tool: ToolMeta) -> set[str]:
    """提取 OpenAPI parameters[] 里 in=query 的参数名集合。"""
    return {p.name for p in tool.parameters if p.in_ == "query"}


def _path_param_names(tool: ToolMeta) -> set[str]:
    return {p.name for p in tool.parameters if p.in_ == "path"}


async def generate_link(
    tool: ToolMeta,
    args: dict[str, Any],
    user_context: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> LinkAction:
    """生成 LinkAction（不调外部 API）。

    Args:
        tool: 工具元数据
        args: LLM 解析出的参数
        user_context: 用户上下文（仅做 path 渲染用，不调 API）
        trace_id: 关联到对话 trace
    """
    del user_context  # link 模式不调 API，user_context 不参与

    template = tool.link_template or _build_default_template(tool)
    url = render_url_template(
        template,
        args,
        base_url=tool.base_url,
        path=tool.path,
        query_param_names=_query_param_names(tool),
    )

    logger.debug(
        "link_action_generated",
        tool=tool.operation_id,
        url=url,
        template=template,
    )

    return LinkAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary or f"查看 {tool.operation_id}",
        url=url,
        method=tool.method if tool.method in ("GET", "POST") else "GET",  # type: ignore[arg-type]
        description=tool.description or None,
        open_in=tool.open_in or "new_tab",  # type: ignore[arg-type]
        external=tool.external,
        trace_id=trace_id,
    )


async def generate_embed(
    tool: ToolMeta,
    args: dict[str, Any],
    user_context: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> EmbedAction:
    """生成 EmbedAction（v4 新增：把外部页面嵌入主区域 iframe）。

    与 LinkAction 共用 URL 渲染逻辑，仅输出类型不同。
    """
    del user_context

    template = tool.link_template or _build_default_template(tool)
    url = render_url_template(
        template,
        args,
        base_url=tool.base_url,
        path=tool.path,
        query_param_names=_query_param_names(tool),
    )

    # fallback link：iframe 加载失败时的兜底
    fallback = LinkAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary or f"打开 {tool.operation_id}",
        url=url,
        method="GET",
        open_in="new_tab",
    )

    return EmbedAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        url=url,
        height="100%",
        sandbox=["allow-scripts", "allow-same-origin", "allow-forms"],
        fallback_link=fallback,
        trace_id=trace_id,
    )


def _build_default_template(tool: ToolMeta) -> str:
    """没显式 link_template 时按 path + querystring 兜底。

    示例：
        tool.path = "/api/users/{user_id}/orders"
        path 参数: user_id
        query 参数: status, page
        → 模板: "/api/users/{user_id}/orders?{querystring}"
    """
    path_params = _path_param_names(tool)
    has_query = any(p.in_ == "query" for p in tool.parameters)

    template = tool.path
    # path 参数已经在 tool.path 中（如 /users/{user_id}）
    # 检查是否所有 path param 都在路径里
    for pp in path_params:
        if "{" + pp + "}" not in template:
            # 极少情况：声明了 path 参数但 path 里没占位，append 一段
            template = template.rstrip("/") + f"/{{{pp}}}"

    if has_query:
        template = f"{template}?{{querystring}}"

    return template

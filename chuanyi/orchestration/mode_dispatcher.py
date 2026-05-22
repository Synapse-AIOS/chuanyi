"""Mode Dispatcher —— 整个系统的灵魂模块。

按 docs/v4/02-Action协议.md §1.2 实现：把 ToolCall 分发到对应模式的处理器。

Sprint 1.2 仅实现 link / embed 分支。inline / tool 分支推迟到 Sprint 2.x / 3.x。

设计要点（v4 §1.2）：
- 朝向 LLM 的 mode（link/inline/tool）和朝向前端的 Action（4 大类 16 小类）解耦
- 一个 Tool 可能输出多种 Action（如 link 模式 + open_in=iframe_main → EmbedAction）

输入：Tool 元数据 + LLM 解析出的参数 + 用户上下文
输出：Action（Pydantic Model）

⚠️ 这个模块的单测覆盖率必须 100%（v4 §15 红线）。
"""

from __future__ import annotations

from typing import Any

import time

from chuanyi.modes.inline.querier import InlineFetchError, query_inline
from chuanyi.modes.interactive.generators import (
    generate_choice,
    generate_confirm,
    generate_file_upload,
    generate_form,
    generate_input,
)
from chuanyi.modes.link.generator import generate_embed, generate_link
from chuanyi.modes.tool.base import (
    ExecutionContext,
    ToolExecutionError,
    get_executor,
)
from chuanyi.observability import get_logger
from chuanyi.orchestration.prompt_store import PendingPrompt, get_prompt_store
from chuanyi.schemas.action import Action
from chuanyi.schemas.tool import ToolMeta

logger = get_logger(__name__)


class UnknownModeError(ValueError):
    """semantic_mode 取值非法。"""


class ModeNotImplementedError(NotImplementedError):
    """Sprint 1.2 仅支持 link/embed；其他模式后续 Sprint 实现。"""


async def dispatch(
    tool: ToolMeta,
    args: dict[str, Any],
    user_context: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> Action:
    """根据 tool.semantic_mode + open_in 等字段分发到具体模式处理器。

    Args:
        tool: 已校验的 Tool 元数据
        args: LLM 解析出的参数（已通过 JSON Schema 校验）
        user_context: 用户上下文（含 user_id 等）
        trace_id: 当前对话 trace_id

    Returns:
        Action（LinkAction / EmbedAction / ChartAction / ...）

    Raises:
        UnknownModeError: semantic_mode 不在 {link, inline, tool}
        ModeNotImplementedError: Sprint 1.2 阶段尚未实现的模式
    """
    mode = tool.semantic_mode
    logger.info(
        "mode_dispatch",
        tool=tool.operation_id,
        mode=mode,
        trace_id=trace_id,
    )

    if mode == "link":
        # link 模式下根据 open_in 决定输出 Link 还是 Embed
        if tool.open_in == "iframe_main":
            return await generate_embed(tool, args, user_context, trace_id=trace_id)
        return await generate_link(tool, args, user_context, trace_id=trace_id)

    if mode == "inline":
        # Sprint 2.1: 调外部 API + chart_mapping / CRE 双轨 + 失败降级
        try:
            return await query_inline(tool, args, user_context, trace_id=trace_id)
        except InlineFetchError:
            # querier 已记录 warning；这里向上抛，让 action_translator 转 ToolCallError
            raise

    if mode == "tool":
        # Sprint 4.1：confirm_required=True 且参数中无 _confirmed=True 时，先返回 ConfirmAction
        if tool.confirm_required and not args.get("_confirmed"):
            confirm_action = generate_confirm(tool, args, trace_id=trace_id)
            # 暂存 pending prompt，等用户响应后 resume
            store = get_prompt_store()
            await store.put(
                PendingPrompt(
                    prompt_id=confirm_action.prompt_id,
                    session_id=str(user_context.get("session_id") or ""),
                    app_name=tool.app_name,
                    tool_name=tool.operation_id,
                    user_id=user_context.get("user_id"),
                    args=dict(args),
                    expires_at=time.time() + (confirm_action.timeout_seconds or 300),
                ),
            )
            return confirm_action
        # 显式声明 _ask=choice|input|form|upload 时直接分发到 Interactive 生成器
        if args.get("_ask") == "choice":
            return generate_choice(tool, args, trace_id=trace_id)
        if args.get("_ask") == "input":
            return generate_input(tool, args, trace_id=trace_id)
        if args.get("_ask") == "form":
            return generate_form(tool, args, trace_id=trace_id)
        if args.get("_ask") == "upload":
            return generate_file_upload(tool, args, trace_id=trace_id)
        # 工具自带 form_fields 或 form_required=True（v0.4.3） + 未提交时唤起 Form
        # form_required=True：业务方在 OpenAPI 声明"这是个写操作必须弹表单"，
        # 即使没显式写 form_fields，ChuanYi 也会从 request_body schema 派生
        if (tool.form_fields or getattr(tool, "form_required", False)) and not args.get("_form_submitted"):
            return generate_form(tool, args, trace_id=trace_id)
        if tool.upload_config and not args.get("_uploaded"):
            return generate_file_upload(tool, args, trace_id=trace_id)

        # Sprint 3.1：按 tool.executor 字段路由到注册的 Executor
        executor_name = tool.executor or "http_proxy"
        executor = get_executor(executor_name)
        if executor is None:
            raise ModeNotImplementedError(
                f"未注册执行器 '{executor_name}'（tool={tool.operation_id}）。"
                f"请确认 chuanyi.modes.tool.register_builtin_executors() 已被调用。"
            )
        ctx = ExecutionContext(
            tool=tool,
            args=args,
            user_context=user_context,
            trace_id=trace_id,
        )
        try:
            return await executor.run(ctx)
        except ToolExecutionError:
            # 上抛让 action_translator 转 ToolCallError
            raise

    raise UnknownModeError(f"未知 semantic_mode: {mode!r}")

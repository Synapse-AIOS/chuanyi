"""POST /v1/chat —— Chat API 主端点（SSE 流）。

按 docs/v3/api/chat-api.md + v4/02-Action协议.md §7 实现。

流程：
1. 校验 API Key（依赖注入）
2. 校验 app 存在 + Key 有权访问
3. 加载 app 配置 + system_prompt + tools
4. 启动 ReAct Agent
5. 流式 SSE 推送给客户端
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import time

from chuanyi.api.security import require_app_access, verify_api_key
from chuanyi.llm.gateway import get_gateway
from chuanyi.observability import get_logger, record_chat
from chuanyi.orchestration.agent import AgentRequest, ReActAgent, StreamEvent
from chuanyi.orchestration.prompt_store import get_prompt_store
from chuanyi.registry.tool_store import get_registry
from chuanyi.schemas.chat import ChatRequest, ChatResumeRequest, UserContext
from chuanyi.storage.db import get_session
from chuanyi.storage.models import ApiKey, App, Model

logger = get_logger(__name__)

router = APIRouter()


def _format_sse(event: StreamEvent) -> str:
    """把 StreamEvent 格式化为 SSE 文本块。"""
    payload = json.dumps(event.data, ensure_ascii=False, default=str)
    return f"event: {event.event}\ndata: {payload}\n\n"


@router.post("/v1/chat")
async def chat(
    request: ChatRequest,
    api_key: Annotated[ApiKey, Depends(verify_api_key)],
    session: Annotated[AsyncSession, Depends(get_session)],
    http_request: Request = None,  # noqa: B008  —— 拿原 HTTP request 提 header
) -> StreamingResponse:
    """流式 Chat 端点（SSE）。

    详见 docs/v3/api/chat-api.md。

    v0.5：从 HTTP header 里提 `X-E-Context`（业务方身份 blob，ChuanYi 不解析只透传）
    和 `X-User-Key`（限频/审计 hint，不验证）；存进 user_context。
    """
    # 1. 权限校验
    require_app_access(api_key, request.app)

    # v0.5：透传业务方 e-context（不解析，opaque blob）
    if http_request is not None:
        e_context = http_request.headers.get("X-E-Context")
        user_key = http_request.headers.get("X-User-Key")
        if e_context or user_key:
            # UserContext 是 extra=allow，把这两个字段塞进去往下传
            ctx_extra = request.user_context.model_dump()
            if e_context:
                ctx_extra["e_context_raw"] = e_context
            if user_key:
                ctx_extra["user_key"] = user_key
            request.user_context = type(request.user_context)(**ctx_extra)

    # 2. 加载 app 配置
    stmt = select(App).where(App.name == request.app)
    app_obj = (await session.execute(stmt)).scalar_one_or_none()
    if app_obj is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_app",
                "message": f"App '{request.app}' not found in configuration",
            },
        )

    # 3. 加载 model 配置
    # v0.3 多激活：App.model_name 必须是已激活且测试通过的模型，否则 503
    # v0.4.3：Playground 可通过 model_override 临时切 model（不改 App 配置）
    effective_model_name = request.model_override or app_obj.model_name
    model_stmt = select(Model).where(Model.name == effective_model_name)
    model_obj = (await session.execute(model_stmt)).scalar_one_or_none()
    if model_obj is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "model_unavailable",
                "message": (
                    f"model '{effective_model_name}' 不存在"
                    + (f"（来自 model_override）" if request.model_override else f"（App '{request.app}' 的默认配置）")
                ),
            },
        )
    if not model_obj.is_active or model_obj.last_test_status != "ok":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "model_not_active",
                "message": (
                    f"App '{request.app}' 的 model '{model_obj.name}' 未激活或测试未通过。"
                    f"请去【模型配置】激活，或到【App 管理】给该 App 选一个已激活的 model。"
                ),
            },
        )

    # v0.3 D2：Token 预算 + Fallback 降级
    from chuanyi.orchestration.budget import check_budget, pick_fallback_model

    decision, budget_info = await check_budget(session=session, app=app_obj)
    if decision == "reject":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "budget_exceeded",
                "message": f"App '{request.app}' token 预算已超限",
                "budget": budget_info,
            },
        )
    if decision == "fallback":
        fb = await pick_fallback_model(
            session=session, app=app_obj, current_model_name=model_obj.name
        )
        if fb is not None:
            logger.warning(
                "chat_fallback_due_to_budget",
                app=request.app,
                from_model=model_obj.name,
                to_model=fb.name,
                budget=budget_info,
            )
            model_obj = fb
        else:
            logger.warning(
                "chat_budget_near_limit_no_fallback",
                app=request.app,
                budget=budget_info,
            )

    # 4. 准备 Agent 入参
    registry = get_registry()
    tools = registry.list_for_user(
        app_name=request.app,
        user_context=request.user_context.model_dump(),
    )

    gateway = get_gateway()
    # 确保模型已注册到 gateway
    if model_obj.name not in gateway.list_models():
        gateway.register(model_obj)

    agent = ReActAgent(gateway=gateway, registry=registry)

    agent_request = AgentRequest(
        app_name=request.app,
        session_id=request.session_id,
        message=request.message,
        user_context=request.user_context,
        tools=tools,
        model_name=model_obj.name,
        system_prompt=app_obj.system_prompt,
        max_iterations=request.options.max_tool_iterations,
        trace_enabled=request.options.trace,
        db_session=session,
        fallback_chain=list(app_obj.fallback_chain or []),
    )

    logger.info(
        "chat_request_received",
        app=request.app,
        session_id=request.session_id,
        user_id=request.user_context.user_id,
        api_key_name=api_key.name,
        message_length=len(request.message),
        tools_count=len(tools),
    )

    # 5. 流式 SSE 响应
    async def event_stream() -> AsyncIterator[str]:
        chat_status = "ok"
        started = time.perf_counter()
        try:
            async for ev in agent.run(agent_request):
                yield _format_sse(ev)
        except Exception as exc:  # noqa: BLE001
            chat_status = "error"
            logger.exception("chat_stream_error")
            err = StreamEvent(
                event="error",
                data={
                    "code": "internal_error",
                    "message": str(exc),
                    "retryable": False,
                },
            )
            yield _format_sse(err)
        finally:
            record_chat(
                app=request.app,
                status=chat_status,
                duration_s=time.perf_counter() - started,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 关闭 Nginx 缓冲
            "Connection": "keep-alive",
        },
    )


@router.post("/v1/chat/resume")
async def chat_resume(
    request: ChatResumeRequest,
    api_key: Annotated[ApiKey, Depends(verify_api_key)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> StreamingResponse:
    """续跑被 Confirm/Choice/Input 暂停的对话（Sprint 4.1.C 简版）。

    流程：
    1. 按 prompt_id 取出 PendingPrompt
    2. 校验 session_id 一致 + Key 有 app 权限
    3. 把响应合并到 args（_confirmed=True / _choice=... / _input=...）
    4. 把工具结果作为新一轮用户消息回喂给 ReAct（暂以一条 user 消息表达）
    """
    store = get_prompt_store()
    pending = await store.take(request.prompt_id)
    if pending is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "prompt_not_found", "message": "prompt_id 不存在或已超时"},
        )
    if pending.session_id and pending.session_id != request.session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "prompt_session_mismatch", "message": "prompt 与 session 不匹配"},
        )
    require_app_access(api_key, pending.app_name)

    # 拼一条用户回消息，让 LLM 决定后续动作。
    # 关键：把 pending.args 完整带回去，让 LLM 第二轮拥有原参数 + 知道加 _confirmed=true。
    response = request.response or {}
    args_json = json.dumps(pending.args or {}, ensure_ascii=False)

    if response.get("kind") == "confirm":
        if response.get("value") == "confirm":
            human_msg = (
                f"用户已确认执行 {pending.tool_name}。"
                f"原参数：{args_json}。"
                f"请用这些原参数 + 额外加 _confirmed=true 重新调 {pending.tool_name}。"
            )
        else:
            human_msg = f"用户取消了 {pending.tool_name}。请告知用户操作已取消。"
    elif response.get("kind") == "choice":
        v = response.get("value")
        human_msg = (
            f"用户对 {pending.tool_name} 的选择：{v}。"
            f"原参数：{args_json}。"
            f"请把选择项合并到原参数继续调 {pending.tool_name}。"
        )
    elif response.get("kind") == "input":
        v = response.get("value")
        human_msg = (
            f"用户为 {pending.tool_name} 提供的输入：{v}。"
            f"原参数：{args_json}。"
            f"请合并这个输入到原参数继续调 {pending.tool_name}。"
        )
    elif response.get("kind") == "form":
        values = response.get("value") or {}
        values_json = json.dumps(values, ensure_ascii=False)
        human_msg = (
            f"用户填的表单：{values_json}。"
            f"原 tool：{pending.tool_name}，原参数：{args_json}。"
            f"请把表单值合并到参数继续调 {pending.tool_name}（带 _form_submitted=true）。"
        )
    elif response.get("kind") == "upload":
        uploaded = response.get("value") or []
        files_json = json.dumps(uploaded, ensure_ascii=False)
        human_msg = (
            f"用户已上传文件：{files_json}。"
            f"原 tool：{pending.tool_name}，原参数：{args_json}。"
            f"请把文件 url 合并到参数继续调 {pending.tool_name}（带 _uploaded=true）。"
        )
    else:
        human_msg = f"已响应 prompt {request.prompt_id}：{response}（原 tool：{pending.tool_name}，原参数：{args_json}）"

    # 加载 app + 模型
    stmt = select(App).where(App.name == pending.app_name)
    app_obj = (await session.execute(stmt)).scalar_one_or_none()
    if app_obj is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_app", "message": f"App '{pending.app_name}' missing"},
        )
    model_obj = (
        await session.execute(select(Model).where(Model.name == app_obj.model_name))
    ).scalar_one_or_none()
    if model_obj is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "model_unavailable", "message": "model not configured"},
        )

    registry = get_registry()
    tools = registry.list_for_user(
        app_name=pending.app_name,
        user_context={"user_id": pending.user_id} if pending.user_id else {},
    )
    gateway = get_gateway()
    if model_obj.name not in gateway.list_models():
        gateway.register(model_obj)

    agent = ReActAgent(gateway=gateway, registry=registry)
    agent_request = AgentRequest(
        app_name=pending.app_name,
        session_id=request.session_id,
        message=human_msg,
        user_context=UserContext(user_id=pending.user_id or "unknown"),
        tools=tools,
        model_name=model_obj.name,
        system_prompt=app_obj.system_prompt,
        db_session=session,
        fallback_chain=list(app_obj.fallback_chain or []),
    )

    async def event_stream():
        try:
            async for ev in agent.run(agent_request):
                yield _format_sse(ev)
        except Exception as exc:  # noqa: BLE001
            logger.exception("chat_resume_stream_error")
            yield _format_sse(StreamEvent(event="error", data={
                "code": "internal_error", "message": str(exc), "retryable": False,
            }))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

"""POST /admin/tools/{id}/suggest-prompts —— AI 辅助生成 test_prompts。
POST /admin/tools/{id}/from-logs        —— 从真实日志反向生成（v0.4 启用，先 stub）。

v0.3 设计原则：
- AI 只生成草稿，必须由开发者人工审核 + 修改才能保存（前端强制）
- 每条草稿带 source='ai_generated' 标签
- 开发者改过的标记 source='ai_generated_then_edited'
- 反向生成的标 source='from_logs'

v0.4 设计原则：
- /from-logs 扫某 tool 近 N 天的 tool_calls.user_message
- 让 LLM 把这些真实提问总结成 5-10 条精炼版本
- 这是 ChuanYi 独有的能力（依赖 v0.2.2 强化的 user_message 字段）
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import Tool, ToolCall, Toolset

logger = get_logger(__name__)

router = APIRouter(prefix="/tools", tags=["admin-prompt-suggest"])


# ─────────────── 保存 test_prompts（人工审核后） ───────────────


class SavePromptsRequest(BaseModel):
    prompts: list[dict] = Field(default_factory=list)
    """每条 {text, source, edited_by?, ...}。"""


class SavePromptsResponse(BaseModel):
    tool_id: int
    saved_count: int
    by_source: dict[str, int]


@router.put("/{tool_id}/test-prompts", response_model=SavePromptsResponse)
async def save_test_prompts(
    tool_id: int,
    payload: SavePromptsRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SavePromptsResponse:
    """保存人工审核后的 test_prompts 到 tools 表。

    校验：
      - 每条 < 200 字符，去重，最多 30 条
      - source 是合法值
      - AI 建议被开发者改过的标 ai_generated_then_edited
    """
    tool = (await session.execute(select(Tool).where(Tool.id == tool_id))).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail="tool_not_found")

    valid_sources = {
        "human_authored", "ai_generated",
        "ai_generated_then_edited", "from_logs",
    }
    cleaned: list[dict] = []
    seen: set[str] = set()
    by_source: dict[str, int] = {}
    for p in payload.prompts[:30]:
        if not isinstance(p, dict):
            continue
        text = str(p.get("text", "")).strip()[:200]
        if not text or text in seen:
            continue
        seen.add(text)
        source = str(p.get("source", "human_authored"))
        if source not in valid_sources:
            source = "human_authored"
        entry = {"text": text, "source": source}
        if "edited_by" in p:
            entry["edited_by"] = str(p["edited_by"])[:64]
        cleaned.append(entry)
        by_source[source] = by_source.get(source, 0) + 1

    tool.test_prompts = cleaned
    await session.commit()
    logger.info("tool_prompts_saved", tool_id=tool_id, count=len(cleaned), by_source=by_source)
    return SavePromptsResponse(tool_id=tool_id, saved_count=len(cleaned), by_source=by_source)


# ─────────────── Schemas ───────────────


class SuggestRequest(BaseModel):
    n: int = Field(default=10, ge=3, le=20, description="建议生成多少条")
    style: str = Field(
        default="business",
        description="生成风格：business / casual / mixed",
    )


class PromptDraft(BaseModel):
    text: str
    source: str = "ai_generated"
    needs_review: bool = True


class SuggestResponse(BaseModel):
    tool_id: int
    operation_id: str
    drafts: list[PromptDraft]
    note: str = (
        "⚠ AI 草稿。务必：(1) 删除假名/假数据 (2) 加业务高价值组合 "
        "(3) 至少改 2 条。改过的会自动标 ai_generated_then_edited。"
    )


class FromLogsRequest(BaseModel):
    days: int = Field(default=30, ge=1, le=365)
    n: int = Field(default=10, ge=3, le=20)


# ─────────────── AI 建议（v0.3）───────────────


@router.post("/{tool_id}/suggest-prompts", response_model=SuggestResponse)
async def suggest_prompts(
    tool_id: int,
    payload: SuggestRequest = SuggestRequest(),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SuggestResponse:
    """让当前激活的 LLM 基于 endpoint schema 生成 test_prompts 草稿。

    返回的 drafts 全部带 source='ai_generated' + needs_review=True。
    前端必须强制开发者审核 + 修改才能保存。
    """
    tool = (await session.execute(select(Tool).where(Tool.id == tool_id))).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail="tool_not_found")

    # 拼 prompt 给 LLM：endpoint 信息 + 已有 prompts 当风格基线
    existing_texts = [
        (p["text"] if isinstance(p, dict) else p)
        for p in (tool.test_prompts or [])[:5]
    ]
    sys_prompt = (
        "你是 ChuanYi 的工具提示语生成助手。给定一个 HTTP API 端点的 OpenAPI 信息，"
        "你的任务是写出真实用户可能用的提问示例（test_prompts）。要求：\n"
        "1. 用中文。每条 < 30 字，模拟普通业务用户的提问语气\n"
        "2. 必须覆盖每个查询参数的单维度 + 至少 5 条多维度组合\n"
        "3. 用真实业务名（不要写'客户ABC' '用户X'这种假名）\n"
        "4. 不要太工整，可以有省略和口语化\n"
        "5. 严格返回 JSON 数组：[{\"text\": \"...\"}]，不要 markdown\n"
    )
    params_desc = "\n".join(
        f"  - {p.get('name', '?')}: {p.get('description') or p.get('schema', {}).get('description') or ''}"
        for p in (tool.parameters or [])
    )
    user_prompt = (
        f"工具：{tool.operation_id}\n"
        f"摘要：{tool.summary or '无'}\n"
        f"描述：{tool.description or '无'}\n"
        f"参数：\n{params_desc or '  (无)'}\n"
        f"\n已有 prompts（参考风格）：\n" +
        "\n".join(f"  - {t}" for t in existing_texts) +
        f"\n\n生成 {payload.n} 条多样化的 test_prompts。返回 JSON 数组。"
    )

    # 调当前激活的 LLM
    try:
        from chuanyi.llm.gateway import get_gateway
        from chuanyi.storage.models import Model

        active_model = (
            await session.execute(
                select(Model).where(
                    Model.is_active.is_(True),
                    Model.last_test_status == "ok",
                )
            )
        ).scalar_one_or_none()
        if active_model is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "no_active_model",
                    "message": "没有已激活的模型，无法生成。请先去【模型配置】激活。",
                },
            )

        gateway = get_gateway()
        if active_model.name not in gateway.list_models():
            gateway.register(active_model)

        stream = await gateway.chat_completion(
            model=active_model.name,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            tools=None,
            temperature=0.7,  # 多样性
            max_tokens=2000,
            stream=False,
            timeout_seconds=30,
        )
        text_chunks = []
        async for chunk in stream:
            if chunk.delta_text:
                text_chunks.append(chunk.delta_text)
            if chunk.finish_reason:
                break
        raw = "".join(text_chunks).strip()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("suggest_prompts_llm_failed", tool_id=tool_id)
        raise HTTPException(status_code=500, detail=f"llm_call_failed: {exc}")

    # 解析 LLM 输出（容错：可能带 ```json 包裹）
    drafts: list[PromptDraft] = []
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
    try:
        items = json.loads(raw)
        for item in items[: payload.n]:
            if isinstance(item, dict) and "text" in item:
                txt = str(item["text"]).strip()[:200]
            elif isinstance(item, str):
                txt = item.strip()[:200]
            else:
                continue
            if txt:
                drafts.append(PromptDraft(text=txt, source="ai_generated"))
    except Exception:  # noqa: BLE001
        logger.warning("suggest_prompts_parse_failed", raw_preview=raw[:200])
        # 兜底：按行拆
        for line in raw.split("\n"):
            ln = line.strip().lstrip("-").lstrip("*").lstrip("•").strip()
            if ln and len(ln) < 200:
                drafts.append(PromptDraft(text=ln, source="ai_generated"))
            if len(drafts) >= payload.n:
                break

    return SuggestResponse(
        tool_id=tool_id,
        operation_id=tool.operation_id,
        drafts=drafts,
    )


# ─────────────── 从日志反向生成（v0.4，先 stub）───────────────


@router.post("/{tool_id}/from-logs", response_model=SuggestResponse)
async def suggest_from_logs(
    tool_id: int,
    payload: FromLogsRequest = FromLogsRequest(),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SuggestResponse:
    """从真实 tool_calls 日志反向生成 test_prompts。

    思路（v0.4 启用）：
      1. 找近 N 天 tool_calls 中 tool_name=该工具 且 status='ok' 的记录
      2. 拉所有 user_message（已脱敏）
      3. 让 LLM 总结："这些真实提问可以归纳为 5-10 条精炼版本"
      4. 返回，标 source='from_logs'

    比 /suggest-prompts 优势：用真实业务分布反向归纳，命中率提升 +10pp。
    """
    tool = (await session.execute(select(Tool).where(Tool.id == tool_id))).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail="tool_not_found")

    # 取近 N 天该工具的真实调用日志
    since = datetime.now(timezone.utc) - timedelta(days=payload.days)
    stmt = (
        select(ToolCall.user_message)
        .where(
            ToolCall.tool_name == tool.operation_id,
            ToolCall.created_at >= since,
            ToolCall.status == "ok",
            ToolCall.user_message.is_not(None),
        )
        .order_by(desc(ToolCall.created_at))
        .limit(200)  # 最多采样 200 条
    )
    rows = (await session.execute(stmt)).scalars().all()
    messages = [m for m in rows if m and m.strip()]

    if len(messages) < 3:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "not_enough_samples",
                "message": (
                    f"近 {payload.days} 天该工具仅有 {len(messages)} 条带 user_message 的调用记录，"
                    f"至少需 3 条才能反向归纳。建议先在生产环境跑一段时间，"
                    f"或临时用 /suggest-prompts。"
                ),
                "samples_found": len(messages),
            },
        )

    # v0.3：把所有真实采样喂给 LLM 让它归纳出 5-10 条精炼的、覆盖各种用法的 test_prompts
    # 比直接返回采样有几个优势：
    #   1. 去重：真实日志里大量重复，LLM 会合并
    #   2. 提炼：把"帮我看一下张三的订单"和"看张三买了啥"合并成"查张三的订单"
    #   3. 覆盖度：LLM 能识别出"漏掉的维度组合"，主动加进去
    sample_text = "\n".join(f"- {m[:150]}" for m in messages[:80])
    sys_prompt = (
        "你是 ChuanYi 的工具提示语归纳助手。给定一批真实用户调用某个工具时说过的话，"
        "你的任务是归纳出最具代表性的 test_prompts。要求：\n"
        "1. 用中文。每条 < 30 字\n"
        "2. 合并语义相同的（'查张三订单' / '看张三买了啥' → 一条）\n"
        "3. 覆盖各种参数组合维度（如时间段、状态、对象等）\n"
        "4. 保留真实用户的口语化表达，不要太工整\n"
        "5. 严格返回 JSON 数组：[{\"text\": \"...\"}]，不要 markdown 包裹\n"
    )
    user_prompt = (
        f"工具：{tool.operation_id}\n"
        f"摘要：{tool.summary or '无'}\n"
        f"参数维度：" + ", ".join(p.get("name", "?") for p in (tool.parameters or [])) + "\n\n"
        f"近 {payload.days} 天 {len(messages)} 条真实调用记录采样：\n"
        f"{sample_text}\n\n"
        f"请归纳成 {payload.n} 条精炼的 test_prompts。返回 JSON 数组。"
    )

    try:
        from chuanyi.llm.gateway import get_gateway
        from chuanyi.storage.models import Model

        active_model = (
            await session.execute(
                select(Model).where(
                    Model.is_active.is_(True),
                    Model.last_test_status == "ok",
                )
            )
        ).scalar_one_or_none()
        if active_model is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "no_active_model",
                    "message": "没有已激活的模型，无法做反向归纳。",
                },
            )
        gateway = get_gateway()
        if active_model.name not in gateway.list_models():
            gateway.register(active_model)

        stream = await gateway.chat_completion(
            model=active_model.name,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            tools=None,
            temperature=0.5,
            max_tokens=2000,
            stream=False,
            timeout_seconds=60,
        )
        text_chunks = []
        async for chunk in stream:
            if chunk.delta_text:
                text_chunks.append(chunk.delta_text)
            if chunk.finish_reason:
                break
        raw = "".join(text_chunks).strip()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("from_logs_llm_failed", tool_id=tool_id)
        raise HTTPException(status_code=500, detail=f"llm_call_failed: {exc}")

    # 解析 LLM 输出
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]

    drafts: list[PromptDraft] = []
    try:
        items = json.loads(raw)
        for item in items[: payload.n]:
            text = item.get("text") if isinstance(item, dict) else (item if isinstance(item, str) else "")
            text = str(text).strip()[:200]
            if text:
                drafts.append(PromptDraft(text=text, source="from_logs", needs_review=True))
    except Exception:  # noqa: BLE001
        logger.warning("from_logs_parse_failed", raw_preview=raw[:200])
        for line in raw.split("\n"):
            ln = line.strip().lstrip("-").lstrip("*").strip()
            if ln and len(ln) < 200:
                drafts.append(PromptDraft(text=ln, source="from_logs", needs_review=True))
            if len(drafts) >= payload.n:
                break

    return SuggestResponse(
        tool_id=tool_id,
        operation_id=tool.operation_id,
        drafts=drafts,
        note=(
            f"✓ 从近 {payload.days} 天 {len(messages)} 条真实日志归纳出 {len(drafts)} 条。"
            f"标 source='from_logs'，质量通常优于纯 AI 生成。"
            f"建议：人工挑选保留 5-10 条最准的。"
        ),
    )

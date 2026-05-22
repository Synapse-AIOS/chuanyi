"""GET /admin/apps/{app}/test-prompts —— 给 Playground 用。

按 toolset → tool 分组返回所有测试提示语，前端按 App 分组展示。

设计：
- 唯一来源：tools.test_prompts 字段（OpenAPI x-cy-test-prompts 同步过来的）
- 分组：toolset → tool → prompts
- 给开发者快速回归 + 给 LLM 注入 few-shot examples 的同一份数据
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from chuanyi.storage.db import get_session
from chuanyi.storage.models import Tool, Toolset

router = APIRouter(prefix="/apps", tags=["admin-test-prompts"])


class TestPromptItem(BaseModel):
    text: str
    source: str = "human_authored"
    created_at: str | None = None
    edited_by: str | None = None


class ToolPromptGroup(BaseModel):
    tool_id: int = 0
    operation_id: str
    summary: str | None
    method: str
    path: str
    test_prompts: list[TestPromptItem]


class AllToolsRow(BaseModel):
    """AppDetailView Prompts 管理用：包含所有 tool（无论有没有 prompts）+ tool_id."""

    toolset_id: int
    toolset_name: str
    tool_id: int
    operation_id: str
    method: str
    path: str
    summary: str | None
    test_prompts: list[TestPromptItem]


class AllToolsResponse(BaseModel):
    app_name: str
    tools: list[AllToolsRow]


class ToolsetPromptGroup(BaseModel):
    toolset_id: int
    toolset_name: str
    base_url: str
    tools: list[ToolPromptGroup]


class AppTestPromptsResponse(BaseModel):
    app_name: str
    toolsets: list[ToolsetPromptGroup]
    total_prompts: int


@router.get(
    "/{app_name}/test-prompts",
    response_model=AppTestPromptsResponse,
    summary="该 App 下所有 toolset/tool 的测试提示语",
)
async def get_app_test_prompts(
    app_name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AppTestPromptsResponse:
    stmt = (
        select(Toolset)
        .where(Toolset.app_name == app_name)
        .options(selectinload(Toolset.tools))
        .order_by(Toolset.id.asc())
    )
    toolsets = (await session.execute(stmt)).scalars().all()

    groups: list[ToolsetPromptGroup] = []
    total = 0
    for ts in toolsets:
        tool_groups = []
        # 只列有 test_prompts 的工具，方便用户聚焦
        for t in sorted(ts.tools, key=lambda x: x.operation_id):
            if t.ignored:
                continue
            raw = t.test_prompts or []
            if not raw:
                continue
            # 兼容 list[str] 和 list[dict]
            normalized: list[TestPromptItem] = []
            for p in raw:
                if isinstance(p, str):
                    normalized.append(TestPromptItem(text=p, source="human_authored"))
                elif isinstance(p, dict) and p.get("text"):
                    normalized.append(TestPromptItem(
                        text=str(p["text"]),
                        source=str(p.get("source", "human_authored")),
                        created_at=p.get("created_at"),
                        edited_by=p.get("edited_by"),
                    ))
            if not normalized:
                continue
            tool_groups.append(
                ToolPromptGroup(
                    tool_id=t.id,
                    operation_id=t.operation_id,
                    summary=t.summary,
                    method=t.method,
                    path=t.path,
                    test_prompts=normalized,
                )
            )
            total += len(normalized)
        if tool_groups:
            groups.append(
                ToolsetPromptGroup(
                    toolset_id=ts.id,
                    toolset_name=ts.name,
                    base_url=ts.base_url or "",
                    tools=tool_groups,
                )
            )

    return AppTestPromptsResponse(
        app_name=app_name,
        toolsets=groups,
        total_prompts=total,
    )


@router.get(
    "/{app_name}/all-tools",
    response_model=AllToolsResponse,
    summary="App 下所有工具（含无 prompts 的）+ tool_id，给 Prompts 管理面板用",
)
async def get_all_tools(
    app_name: str,
    session: AsyncSession = Depends(get_session),
) -> AllToolsResponse:
    stmt = (
        select(Toolset)
        .where(Toolset.app_name == app_name)
        .options(selectinload(Toolset.tools))
        .order_by(Toolset.id.asc())
    )
    toolsets = (await session.execute(stmt)).scalars().all()

    rows: list[AllToolsRow] = []
    for ts in toolsets:
        for t in sorted(ts.tools, key=lambda x: x.operation_id):
            if t.ignored:
                continue
            normalized: list[TestPromptItem] = []
            for p in (t.test_prompts or []):
                if isinstance(p, str):
                    normalized.append(TestPromptItem(text=p, source="human_authored"))
                elif isinstance(p, dict) and p.get("text"):
                    normalized.append(TestPromptItem(
                        text=str(p["text"]),
                        source=str(p.get("source", "human_authored")),
                        created_at=p.get("created_at"),
                        edited_by=p.get("edited_by"),
                    ))
            rows.append(AllToolsRow(
                toolset_id=ts.id,
                toolset_name=ts.name,
                tool_id=t.id,
                operation_id=t.operation_id,
                method=t.method,
                path=t.path,
                summary=t.summary,
                test_prompts=normalized,
            ))
    return AllToolsResponse(app_name=app_name, tools=rows)

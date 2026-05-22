"""POST /v1/feedback —— 用户反馈 API（Sprint 5.1.A）。

按 docs/v4/04-反馈闭环.md §3.2 实现。

写入前会做 PII 脱敏（按 settings.feedback.pii_mode 控制）。
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.api.security import require_app_access, verify_api_key
from chuanyi.observability import get_logger
from chuanyi.observability.pii import redact
from chuanyi.storage.db import get_session
from chuanyi.storage.models import ApiKey, Feedback

router = APIRouter()
logger = get_logger(__name__)


class FeedbackRequest(BaseModel):
    app: str = Field(min_length=1, max_length=64)
    trace_id: str = Field(min_length=1, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    user_id: str | None = Field(default=None, max_length=128)
    tool_call_id: int | None = None

    kind: Literal["thumb", "rating", "comment"]
    thumb: Literal["up", "down"] | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackResponse(BaseModel):
    id: int
    received: bool = True


@router.post("/v1/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    request: FeedbackRequest,
    api_key: Annotated[ApiKey, Depends(verify_api_key)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FeedbackResponse:
    """记录一条用户反馈。"""
    require_app_access(api_key, request.app)

    if request.kind == "thumb" and request.thumb is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "thumb_required", "message": "kind=thumb 需要 thumb 字段"},
        )
    if request.kind == "rating" and request.rating is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "rating_required", "message": "kind=rating 需要 rating 1..5"},
        )

    # PII 脱敏：comment 字段
    pii_mode = "moderate"  # TODO 从 settings.feedback.pii_mode 读
    redacted_comment = redact(request.comment, mode=pii_mode)

    row = Feedback(
        trace_id=request.trace_id,
        session_id=request.session_id,
        app_name=request.app,
        user_id=request.user_id,
        tool_call_id=request.tool_call_id,
        kind=request.kind,
        thumb=request.thumb,
        rating=request.rating,
        comment=redacted_comment,
    )
    session.add(row)
    await session.flush()
    await session.commit()

    logger.info(
        "feedback_received",
        kind=request.kind,
        app=request.app,
        trace_id=request.trace_id,
        rating=request.rating,
        thumb=request.thumb,
    )

    return FeedbackResponse(id=row.id)

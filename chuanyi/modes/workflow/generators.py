"""Workflow Action 构造器（Plan / Progress / Receipt）。

按 docs/v4/02-Action协议.md §6 实现。

设计要点：
- 这些是 "动作流" 类 Action，前端用同一个 action.id 做"原地更新"
- ChainExecutor 在 show_plan / show_progress=True 时调本模块构造事件
- ReceiptAction 已经在 builtin/chain.py 里直接构造（这里也提供 builder 复用）
"""

from __future__ import annotations

import uuid
from typing import Any

from chuanyi.schemas.action import (
    PlanAction,
    PlanStep,
    ProgressAction,
    ProgressData,
    ReceiptAction,
    ReceiptArtifact,
    ReceiptDetail,
)


def _gen_action_id(prefix: str = "act") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def build_plan(
    *,
    steps: list[dict[str, Any]],
    title: str | None = None,
    needs_confirmation: bool = False,
    action_id: str | None = None,
    trace_id: str | None = None,
) -> PlanAction:
    """从 steps 配置构造 PlanAction。"""
    plan_steps = [
        PlanStep(
            index=i,
            title=str(s.get("title") or s.get("name") or f"Step {i + 1}"),
            description=s.get("description"),
            tool_name=s.get("tool_name") or s.get("name"),
            details=s.get("details"),
        )
        for i, s in enumerate(steps)
    ]
    return PlanAction(
        id=action_id or _gen_action_id("plan"),
        title=title,
        steps=plan_steps,
        status="draft",
        needs_confirmation=needs_confirmation,
        trace_id=trace_id,
    )


def build_progress(
    *,
    current: int,
    total: int,
    label: str | None = None,
    message: str | None = None,
    status: str = "running",
    eta_seconds: int | None = None,
    action_id: str,
    trace_id: str | None = None,
    title: str | None = None,
) -> ProgressAction:
    """构造 ProgressAction。

    使用同一个 action_id 让前端原地更新（不要每次新建 id）。
    """
    return ProgressAction(
        id=action_id,
        title=title,
        status=status,  # type: ignore[arg-type]
        progress=ProgressData(current=current, total=total, label=label),
        message=message,
        eta_seconds=eta_seconds,
        trace_id=trace_id,
    )


def build_receipt(
    *,
    summary: str,
    status: str = "success",
    title: str | None = None,
    details: list[dict[str, Any]] | None = None,
    artifacts: list[dict[str, Any]] | None = None,
    duration_ms: int | None = None,
    action_id: str | None = None,
    trace_id: str | None = None,
) -> ReceiptAction:
    """构造 ReceiptAction。"""
    detail_objs = None
    if details:
        detail_objs = [
            ReceiptDetail(
                step=d.get("step"),
                status=d.get("status", "ok"),  # type: ignore[arg-type]
                message=str(d.get("message") or ""),
            )
            for d in details
        ]

    artifact_objs = None
    if artifacts:
        artifact_objs = [
            ReceiptArtifact(
                type=a.get("type", "download"),  # type: ignore[arg-type]
                title=str(a.get("title") or a.get("label") or "下载"),
                url=str(a["url"]),
                size_bytes=a.get("size_bytes"),
                expires_at=a.get("expires_at"),
            )
            for a in artifacts
            if "url" in a
        ]

    return ReceiptAction(
        id=action_id or _gen_action_id("receipt"),
        title=title,
        status=status,  # type: ignore[arg-type]
        summary=summary,
        details=detail_objs,
        artifacts=artifact_objs,
        duration_ms=duration_ms,
        trace_id=trace_id,
    )


__all__ = ["build_plan", "build_progress", "build_receipt"]

"""Pending prompt 暂存（DB 版本，支持多实例）。

E 版迁移：从进程内字典 → PostgreSQL 表 `pending_prompts`。

公开 API 兼容旧版：
- get_prompt_store() → PromptStore 实例（单例）
- store.put(p) / store.take(prompt_id) / store.peek(prompt_id) / store.stats()

新增能力：
- 多 worker / 多实例共享 pending 状态
- 重启后 pending 不丢
- expires_at 由 PG `WHERE expires_at < now()` 直接 GC，retention cron 兜底
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select

from chuanyi.observability import get_logger

logger = get_logger(__name__)


@dataclass
class PendingPrompt:
    prompt_id: str
    session_id: str
    app_name: str
    tool_name: str
    user_id: str | None
    args: dict[str, Any] = field(default_factory=dict)
    expires_at: float = 0
    """epoch 秒；time.time() > expires_at 即过期。"""
    extra: dict[str, Any] = field(default_factory=dict)


class PromptStore:
    """DB 持久化版 PromptStore。"""

    async def _open_session(self):
        from chuanyi.storage.db import session_factory

        return await session_factory()

    async def put(self, prompt: PendingPrompt) -> None:
        from chuanyi.storage.models import PendingPromptRow

        session = await self._open_session()
        try:
            # 先删旧（如果同 prompt_id 存在）
            await session.execute(
                delete(PendingPromptRow).where(
                    PendingPromptRow.prompt_id == prompt.prompt_id
                )
            )
            session.add(
                PendingPromptRow(
                    prompt_id=prompt.prompt_id,
                    session_id=prompt.session_id,
                    app_name=prompt.app_name,
                    tool_name=prompt.tool_name,
                    user_id=prompt.user_id,
                    args=prompt.args or {},
                    expires_at=datetime.fromtimestamp(prompt.expires_at, tz=timezone.utc),
                    extra=prompt.extra or {},
                )
            )
            await session.commit()
        finally:
            await session.close()

    async def take(self, prompt_id: str) -> PendingPrompt | None:
        """取出并删除（resume 一次性消费）。"""
        from chuanyi.storage.models import PendingPromptRow

        session = await self._open_session()
        try:
            row = (
                await session.execute(
                    select(PendingPromptRow).where(
                        PendingPromptRow.prompt_id == prompt_id
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            # 检查过期
            if row.expires_at and row.expires_at.timestamp() < time.time():
                await session.execute(
                    delete(PendingPromptRow).where(PendingPromptRow.id == row.id)
                )
                await session.commit()
                return None
            p = PendingPrompt(
                prompt_id=row.prompt_id,
                session_id=row.session_id,
                app_name=row.app_name,
                tool_name=row.tool_name,
                user_id=row.user_id,
                args=row.args or {},
                expires_at=row.expires_at.timestamp() if row.expires_at else 0,
                extra=row.extra or {},
            )
            # 消费掉
            await session.execute(
                delete(PendingPromptRow).where(PendingPromptRow.id == row.id)
            )
            await session.commit()
            return p
        finally:
            await session.close()

    async def peek(self, prompt_id: str) -> PendingPrompt | None:
        from chuanyi.storage.models import PendingPromptRow

        session = await self._open_session()
        try:
            row = (
                await session.execute(
                    select(PendingPromptRow).where(
                        PendingPromptRow.prompt_id == prompt_id
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return None
            return PendingPrompt(
                prompt_id=row.prompt_id,
                session_id=row.session_id,
                app_name=row.app_name,
                tool_name=row.tool_name,
                user_id=row.user_id,
                args=row.args or {},
                expires_at=row.expires_at.timestamp() if row.expires_at else 0,
                extra=row.extra or {},
            )
        finally:
            await session.close()

    async def stats(self) -> dict[str, Any]:
        from sqlalchemy import func

        from chuanyi.storage.models import PendingPromptRow

        session = await self._open_session()
        try:
            count = (
                await session.execute(select(func.count(PendingPromptRow.id)))
            ).scalar() or 0
            return {"pending": int(count)}
        finally:
            await session.close()


_store: PromptStore | None = None


def get_prompt_store() -> PromptStore:
    global _store
    if _store is None:
        _store = PromptStore()
    return _store


def reset_prompt_store() -> None:
    """测试用。"""
    global _store
    _store = None


__all__ = ["PendingPrompt", "PromptStore", "get_prompt_store", "reset_prompt_store"]

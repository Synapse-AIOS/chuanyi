"""审计日志写入测试（不依赖真实 DB，用 mock session）。"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from chuanyi.orchestration.audit import _mask_url, write_audit_row
from chuanyi.schemas.action import LinkAction
from chuanyi.schemas.tool import ToolMeta


def _tool() -> ToolMeta:
    return ToolMeta(
        operation_id="searchOrders",
        method="GET",
        path="/orders/search",
        description="search",
        semantic_mode="link",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )


@pytest.mark.unit
class TestMaskUrl:
    def test_masks_token(self):
        u = "https://api.test/x?token=secret123&other=1"
        out = _mask_url(u)
        assert "secret123" not in out
        assert "token=***" in out

    def test_masks_api_key(self):
        u = "https://x.com/y?api_key=abc&other=z"
        assert _mask_url(u) == "https://x.com/y?api_key=***&other=z"

    def test_none_passthrough(self):
        assert _mask_url(None) is None

    def test_no_token_passthrough(self):
        assert _mask_url("https://x.com/y") == "https://x.com/y"


@pytest.mark.unit
class TestWriteAuditRow:
    async def test_writes_success_row(self):
        session = MagicMock()
        session.add = MagicMock()
        session.flush = AsyncMock()

        action = LinkAction(
            id="a1",
            title="X",
            url="https://api.test/x",
            method="GET",
        )
        await write_audit_row(
            session=session,
            tool=_tool(),
            args={"q": "abc"},
            action=action,
            status="ok",
            duration_ms=12,
            trace_id="t1",
            session_id="s1",
            user_id="u1",
        )
        assert session.add.called
        added = session.add.call_args[0][0]
        assert added.tool_name == "searchOrders"
        assert added.action_type == "navigation.link"
        assert added.status == "ok"
        assert added.duration_ms == 12
        assert added.user_id == "u1"
        assert added.action_payload is not None

    async def test_writes_error_row(self):
        session = MagicMock()
        session.add = MagicMock()
        session.flush = AsyncMock()

        await write_audit_row(
            session=session,
            tool=_tool(),
            args={},
            action=None,
            status="error",
            duration_ms=8,
            error_code="inline_fetch_error",
            error_message="boom",
            trace_id="t",
            session_id="s",
        )
        added = session.add.call_args[0][0]
        assert added.status == "error"
        assert added.error_code == "inline_fetch_error"
        assert added.action_type is None

    async def test_swallows_db_failure(self):
        """DB 写失败也不应抛——审计不阻塞主链路。"""
        session = MagicMock()
        session.add = MagicMock(side_effect=RuntimeError("db down"))
        session.flush = AsyncMock()

        # 不应抛
        await write_audit_row(
            session=session,
            tool=_tool(),
            args={},
            action=None,
            status="error",
            duration_ms=0,
            trace_id="t",
            session_id="s",
        )

"""PromptStore 测试。

注意：v0.2.0 起 PromptStore 改用 PG 持久化，单测需要 DB 才能跑。
所以这套测试 mark 成 integration（mac-test.sh 默认只跑 unit，不会受影响）。
要跑这套：pytest -m integration tests/unit/test_prompt_store.py
"""

from __future__ import annotations

import time

import pytest

from chuanyi.orchestration.prompt_store import (
    PendingPrompt,
    PromptStore,
    get_prompt_store,
    reset_prompt_store,
)


pytestmark = pytest.mark.integration


@pytest.mark.integration
class TestPromptStore:
    async def test_put_take_roundtrip(self):
        store = PromptStore()
        p = PendingPrompt(
            prompt_id="conf_abc",
            session_id="s1",
            app_name="app",
            tool_name="deleteOrder",
            user_id="u1",
            args={"id": 42},
            expires_at=time.time() + 60,
        )
        await store.put(p)
        out = await store.take("conf_abc")
        assert out is p
        # take 后被消费
        assert await store.take("conf_abc") is None

    async def test_peek_does_not_consume(self):
        store = PromptStore()
        p = PendingPrompt(
            prompt_id="x",
            session_id="s",
            app_name="a",
            tool_name="t",
            user_id=None,
            expires_at=time.time() + 60,
        )
        await store.put(p)
        assert (await store.peek("x")) is p
        # peek 不消费
        assert (await store.take("x")) is p

    async def test_expired_swept(self):
        store = PromptStore()
        p = PendingPrompt(
            prompt_id="dead",
            session_id="s",
            app_name="a",
            tool_name="t",
            user_id=None,
            expires_at=time.time() - 1,  # 已过期
        )
        await store.put(p)
        # 任何后续操作都会触发 sweep
        assert await store.take("dead") is None

    async def test_stats(self):
        store = PromptStore()
        await store.put(
            PendingPrompt(
                prompt_id="x",
                session_id="s",
                app_name="a",
                tool_name="t",
                user_id=None,
                expires_at=time.time() + 60,
            )
        )
        stats = await store.stats()
        assert stats["pending"] == 1


@pytest.mark.unit
class TestGetSingleton:
    """这个测试不需要 DB，只验证单例语义，保留 unit 标签。"""
    def test_singleton(self):
        reset_prompt_store()
        s1 = get_prompt_store()
        s2 = get_prompt_store()
        assert s1 is s2

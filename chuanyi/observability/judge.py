"""DEPRECATED v0.3：JudgeScheduler 已废弃。

为什么删：
- 启动时和主链路抢 LLM 资源，导致 health 阻塞过事故
- 价值不明，运营从未真用
- 替代：CI 测试集（tests/integration/test_llm_tool_routing.py）做命中率回归更可靠

文件保留为空 stub 防止误 import；下一个 minor 版本可彻底删。
"""

from __future__ import annotations

import warnings


class JudgeScheduler:
    """DEPRECATED：v0.3 起此调度器不再启用。"""

    def __init__(self, *args, **kwargs) -> None:
        warnings.warn(
            "JudgeScheduler 在 v0.3 已废弃。用 CI 测试集做 LLM 命中率回归。",
            DeprecationWarning,
            stacklevel=2,
        )

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None


__all__ = ["JudgeScheduler"]

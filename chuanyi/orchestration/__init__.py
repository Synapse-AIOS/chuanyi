"""语义编排层（Layer 4）。

按 docs/v4/00-架构总览.md：
- agent.py: LangGraph ReAct 循环
- mode_dispatcher.py: ★ 朝 LLM 的 link/inline/tool 三类分发
- action_translator.py: ★ ToolCall → Action（系统灵魂）
- workflow_state.py: 多步交互（Phase 4）

Sprint 1.2 实现：mode_dispatcher（仅 link/embed）+ action_translator + agent。
"""

from chuanyi.orchestration.action_translator import (
    TranslationContext,
    TranslationResult,
    translate,
)
from chuanyi.orchestration.mode_dispatcher import (
    ModeNotImplementedError,
    UnknownModeError,
    dispatch,
)

__all__ = [
    "ModeNotImplementedError",
    "TranslationContext",
    "TranslationResult",
    "UnknownModeError",
    "dispatch",
    "translate",
]

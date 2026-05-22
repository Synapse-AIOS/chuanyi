"""LLM 适配器实现。

按 docs/v4/09-模型网关与多模型支持.md §5 实现。

Sprint 1.1: openai_compat（覆盖 70% 厂商）
Sprint 3.2: anthropic + gemini（懒加载，仅在 provider 命中时 import）
"""

from chuanyi.llm.adapters.base import ModelAdapter
from chuanyi.llm.adapters.openai_compat import OpenAICompatAdapter

__all__ = ["ModelAdapter", "OpenAICompatAdapter"]

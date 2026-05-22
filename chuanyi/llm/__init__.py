"""LLM 网关与适配器层。

按 docs/v4/09-模型网关与多模型支持.md 实现：

3 大协议流派：
- OpenAI 兼容（OpenAI / DeepSeek / 豆包 / Qwen / GLM / Kimi / 文心 / Ollama / vLLM）
- Anthropic Messages（Claude）
- Gemini Function Declarations（Gemini）

Phase 1.1: gateway.py + adapters/openai_compat.py（覆盖 70% 模型）
Phase 3.2: adapters/anthropic.py + adapters/gemini.py
Phase 3.2: fallback_chain + health_check
Phase 5+: 成本追踪 + 路由 + 合规
"""

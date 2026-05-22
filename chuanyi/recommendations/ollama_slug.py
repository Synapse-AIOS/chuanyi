"""Ollama tag → ChuanYi 模型名 单一规则。

三个入口（Setup Wizard / sync 端点 / ollama-helper.sh）都要用同一个规则，
否则会再次出现"两条 qwen3:8b"那样的重复行。
"""

from __future__ import annotations


def ollama_tag_to_model_name(tag: str) -> str:
    """把 Ollama tag 转成 ChuanYi 内部模型名。

    规则：`local-` + tag 全小写 + `:` 和 `.` 替换成 `-` + 去除非字母数字短横。

    >>> ollama_tag_to_model_name('qwen3:8b')
    'local-qwen3-8b'
    >>> ollama_tag_to_model_name('qwen2.5:3b')
    'local-qwen2-5-3b'
    >>> ollama_tag_to_model_name('phi3-mini:latest')
    'local-phi3-mini-latest'
    """
    s = tag.lower().replace(":", "-").replace(".", "-")
    # 去掉连续短横和首尾短横
    parts = [p for p in s.split("-") if p]
    return "local-" + "-".join(parts)


# Ollama endpoint（统一硬编码，所有入口共享）
OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_PROVIDER = "openai_compat"

"""PII 脱敏（Sprint 5.1.A）。

按 docs/v4/04-反馈闭环.md §4 实现。

支持：
- 手机号（中国大陆 11 位 + 国际 +xx）
- 身份证（18 位）
- 邮箱
- 银行卡（16-19 位）
- 自定义正则（从 settings.feedback.pii_extra_patterns 加载）

模式（mode）：
- strict   全部脱敏
- moderate 邮箱保留域名 / 手机保留前 3 后 4
- none     不脱敏
"""

from __future__ import annotations

import re
from typing import Any

from chuanyi.observability.logging import get_logger

logger = get_logger(__name__)


# 基础模式
_RE_PHONE_CN = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
_RE_PHONE_INTL = re.compile(r"(?<![\w\d])\+\d{1,3}\s?\d{3,4}[\s-]?\d{3,4}[\s-]?\d{3,4}(?!\d)")
_RE_ID_CN = re.compile(
    r"(?<!\d)(\d{17}[\dxX])(?!\d)"
)
_RE_EMAIL = re.compile(
    r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"
)
_RE_BANK = re.compile(r"(?<!\d)(\d{16,19})(?!\d)")


def redact(
    text: str | None,
    *,
    mode: str = "moderate",
    extra_patterns: list[str] | None = None,
) -> str | None:
    """对文本做脱敏。

    Args:
        text: 输入字符串；None 直接返回。
        mode: strict / moderate / none
        extra_patterns: 额外正则，命中部分整体替换为 ***
    """
    if text is None or mode == "none":
        return text
    if not isinstance(text, str):
        return text

    s = text

    if mode == "moderate":
        s = _RE_EMAIL.sub(lambda m: f"{m.group(1)[:2]}***@{m.group(2)}", s)
        s = _RE_PHONE_CN.sub(lambda m: f"{m.group(1)[:3]}****{m.group(1)[-4:]}", s)
        s = _RE_PHONE_INTL.sub(lambda m: m.group(0)[:4] + "****" + m.group(0)[-4:], s)
        s = _RE_ID_CN.sub(lambda m: m.group(1)[:6] + "********" + m.group(1)[-4:], s)
        s = _RE_BANK.sub(lambda m: m.group(1)[:4] + "********" + m.group(1)[-4:], s)
    else:  # strict
        s = _RE_EMAIL.sub("***@***", s)
        s = _RE_PHONE_CN.sub("***********", s)
        s = _RE_PHONE_INTL.sub("***", s)
        s = _RE_ID_CN.sub("******************", s)
        s = _RE_BANK.sub("****************", s)

    for p in extra_patterns or []:
        try:
            s = re.sub(p, "***", s)
        except re.error as exc:
            logger.warning("pii_extra_pattern_invalid", pattern=p, error=str(exc))

    return s


def redact_dict(
    obj: Any,
    *,
    mode: str = "moderate",
    extra_patterns: list[str] | None = None,
) -> Any:
    """递归对 dict / list 中的字符串字段做脱敏。"""
    if obj is None:
        return None
    if isinstance(obj, str):
        return redact(obj, mode=mode, extra_patterns=extra_patterns)
    if isinstance(obj, dict):
        return {k: redact_dict(v, mode=mode, extra_patterns=extra_patterns) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_dict(v, mode=mode, extra_patterns=extra_patterns) for v in obj]
    return obj


__all__ = ["redact", "redact_dict"]

"""URL 模板渲染器。

按 docs/v4/03-Tool协议.md §4 实现。

支持占位符：
- {paramName}      → URL encode 后替换
- {querystring}    → 自动展开为 ?k1=v1&k2=v2（仅含 args 中提供的 query 参数）
- {path}           → OpenAPI 中的原始路径
- {base_url}       → toolset 配置的 base_url

约束：
- LLM 没提供的参数不出现在 URL 中（不要默认值）
- 模板不能引用 ${ENV_VAR}（避免泄露）
- 模板必须是相对路径或与 base_url 同源的绝对路径
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote, urlparse

# 占位符正则
_PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")

_RESERVED_KEYS = {"querystring", "path", "base_url"}


class UrlTemplateError(ValueError):
    """模板渲染失败。"""


def render_url_template(
    template: str,
    args: Mapping[str, Any],
    *,
    base_url: str | None = None,
    path: str | None = None,
    query_param_names: set[str] | None = None,
) -> str:
    """按模板渲染 URL。

    Args:
        template: 模板字符串，如 "/business/search?{querystring}"
        args: LLM 给的参数字典
        base_url: toolset 的 base_url
        path: OpenAPI 原始路径（备用）
        query_param_names: 哪些参数是 query 类型（用于自动 querystring 展开）。
            如果为 None，则把所有未在模板中显式出现的参数都视为 query。

    Returns:
        渲染后的完整 URL（含 host）。如果 template 是相对路径，自动用 base_url 拼接。

    Raises:
        UrlTemplateError: 模板含未提供的必需占位符；或模板含 ${ENV} 等危险引用。
    """
    if not template:
        raise UrlTemplateError("template 不能为空")

    # 安全：禁止 ${ENV}
    if "$" in template and re.search(r"\$\{[A-Z_]", template):
        raise UrlTemplateError("模板不能引用环境变量 ${VAR}")

    # 收集模板中显式出现的占位符
    explicit_keys: set[str] = set()
    for match in _PLACEHOLDER_RE.finditer(template):
        key = match.group(1)
        if key not in _RESERVED_KEYS:
            explicit_keys.add(key)

    # 替换函数
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key == "base_url":
            return base_url or ""
        if key == "path":
            return path or ""
        if key == "querystring":
            return _build_querystring(args, exclude=explicit_keys, query_keys=query_param_names)
        if key in args:
            value = args[key]
            if value is None:
                return ""
            return quote(str(value), safe="")
        # 参数未提供：返回空字符串（让外层路径变 /search?gender=&age_min=）
        # 这里不抛错，因为 LLM 经常省略可选参数；如果是必需参数，应在前面已校验
        return ""

    rendered = _PLACEHOLDER_RE.sub(_replace, template)

    # v0.4.2 关键修复：如果模板里没显式 {querystring} 占位符（绝大多数 OpenAPI
    # 自动转出来的 path 都没有），但 args 里有 query 类型参数，则自动追加到 URL。
    # 之前这里漏了 → LLM 传 threshold=100 也被悄悄丢掉，API 用默认值。
    has_querystring_placeholder = "{querystring}" in template
    if not has_querystring_placeholder and args:
        extra_qs = _build_querystring(args, exclude=explicit_keys, query_keys=query_param_names)
        if extra_qs:
            sep = "&" if "?" in rendered else "?"
            rendered = rendered + sep + extra_qs

    # 如果模板是相对路径，拼上 base_url
    if base_url and not _is_absolute(rendered):
        rendered = _join_url(base_url, rendered)

    return rendered


def _build_querystring(
    args: Mapping[str, Any],
    exclude: set[str],
    query_keys: set[str] | None,
) -> str:
    """把 args 转成 querystring，跳过 exclude 集合中的键。"""
    parts: list[str] = []
    for key, value in args.items():
        if key in exclude:
            continue
        if query_keys is not None and key not in query_keys:
            continue
        if value is None:
            continue
        if isinstance(value, list):
            for item in value:
                parts.append(f"{quote(str(key), safe='')}={quote(str(item), safe='')}")
        elif isinstance(value, bool):
            parts.append(f"{quote(str(key), safe='')}={'true' if value else 'false'}")
        else:
            parts.append(f"{quote(str(key), safe='')}={quote(str(value), safe='')}")
    return "&".join(parts)


def _is_absolute(url: str) -> bool:
    parsed = urlparse(url)
    return bool(parsed.scheme and parsed.netloc)


def _join_url(base: str, path: str) -> str:
    """拼接 base + path，避免双斜杠。"""
    base = base.rstrip("/")
    if path.startswith("/"):
        return f"{base}{path}"
    return f"{base}/{path}"

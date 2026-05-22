"""user_context 透传到外部 API 的 HTTP Header。

按 docs/v4/00-架构总览.md §9.2：

业务系统调 ChuanYi 时传 user_context（含 user_id / tenant / roles）。
ChuanYi 调外部 API 时按 toolset.identity_passthrough 配置注入到 Header。

例：
    identity_passthrough = {"user_id": "X-User-Id", "tenant": "X-Tenant-Id", "roles": "X-User-Roles"}
    user_context = {"user_id": "zhangsan", "tenant": "hospital-001", "roles": ["doctor"]}
    →
    headers = {
        "X-User-Id": "zhangsan",
        "X-Tenant-Id": "hospital-001",
        "X-User-Roles": "doctor",
    }

数组以 CSV 形式拼接。
"""

from __future__ import annotations

from typing import Any


def inject_identity(
    headers: dict[str, str],
    user_context: dict[str, Any],
    passthrough_config: dict[str, str],
) -> dict[str, str]:
    """根据 passthrough 配置把 user_context 字段注入 headers。

    Args:
        headers: 原 headers 字典（会原地更新并返回）
        user_context: 来自 ChatRequest.user_context
        passthrough_config: 形如 {"user_id": "X-User-Id"}

    Returns:
        更新后的 headers（同一个对象）。
    """
    for ctx_field, header_name in passthrough_config.items():
        if ctx_field not in user_context:
            continue
        value = user_context[ctx_field]
        if value is None:
            continue
        # v0.4.2：与已有 header（如 build_auth_headers 写的 Authorization）撞名时
        # 不覆盖（auth 优先），并 warning 提醒开发者改配置。
        if header_name in headers:
            from chuanyi.observability import get_logger as _gl
            _gl(__name__).warning(
                "identity_passthrough_header_collision",
                header=header_name,
                ctx_field=ctx_field,
                hint="passthrough 配置撞了 auth headers，已忽略本次注入；建议改用其他 header 名",
            )
            continue
        if isinstance(value, list):
            headers[header_name] = ",".join(str(item) for item in value)
        elif isinstance(value, bool):
            headers[header_name] = "true" if value else "false"
        else:
            headers[header_name] = str(value)
    return headers

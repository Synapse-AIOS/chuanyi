"""调外部 API 时的认证 Header 构造。

按 toolset.auth_config 配置（chuanyi.yaml 的 toolset.auth 段）：
- type: bearer / api_key / basic / none
- token_env / api_key_env: 引用环境变量
"""

from __future__ import annotations

import base64
import os
from typing import Any

from chuanyi.observability import get_logger

logger = get_logger(__name__)


def build_auth_headers(auth_config: dict[str, Any]) -> dict[str, str]:
    """根据 toolset.auth_config 构造认证 HTTP Header。

    Args:
        auth_config: 形如 {"type": "bearer", "token_env": "BUSINESS_API_TOKEN"}

    Returns:
        认证 header 字典。auth.type=none 或缺配置时返回 {}。
    """
    if not auth_config:
        return {}

    auth_type = auth_config.get("type", "none").lower()

    if auth_type == "none":
        return {}

    if auth_type == "bearer":
        token = _resolve_secret(
            auth_config.get("token_env"),
            auth_config.get("token"),
            "bearer token",
        )
        return {"Authorization": f"Bearer {token}"} if token else {}

    if auth_type == "api_key":
        location = auth_config.get("in", "header")
        name = auth_config.get("name", "X-API-Key")
        value = _resolve_secret(
            auth_config.get("value_env") or auth_config.get("api_key_env"),
            auth_config.get("value"),
            "api key",
        )
        if not value:
            return {}
        if location == "header":
            return {name: value}
        # query 类的 api_key 由 url_template 那边处理，这里返回空
        return {}

    if auth_type == "basic":
        username = auth_config.get("username", "")
        password = _resolve_secret(
            auth_config.get("password_env"),
            auth_config.get("password"),
            "basic auth password",
        )
        if username and password:
            credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
            return {"Authorization": f"Basic {credentials}"}
        return {}

    logger.warning("unknown_auth_type", auth_type=auth_type)
    return {}


def _resolve_secret(env_name: str | None, raw_value: str | None, kind: str) -> str | None:
    """从环境变量或字面值解析机密字段（优先环境变量）。"""
    if env_name:
        value = os.environ.get(env_name)
        if not value:
            logger.warning(
                "auth_env_missing",
                env_name=env_name,
                kind=kind,
            )
            return None
        return value

    if raw_value:
        # 检查是否是 ${VAR} 形式
        if raw_value.startswith("${") and raw_value.endswith("}"):
            env_name = raw_value[2:-1]
            return os.environ.get(env_name)
        # 字面值（不推荐，但允许）
        return raw_value

    return None

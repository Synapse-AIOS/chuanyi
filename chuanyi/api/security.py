"""API Key 校验中间件。

按 docs/v3/api/chat-api.md §2 + v4 安全章节实现。

设计：
- 业务系统调 /v1/chat 时通过 Authorization: Bearer sk-app-xxx
- key 在 chuanyi.yaml 的 security.api_keys 段配置（明文）+ DB 中存哈希
- 启动时把 yaml 中的 key 哈希写入 api_keys 表（覆盖式）
- 校验时比对 key_hash 而不是明文
- 每个 key 绑定可访问的 apps 列表
"""

from __future__ import annotations

import hashlib
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import ApiKey

logger = get_logger(__name__)


def hash_api_key(plain_key: str) -> str:
    """对 API Key 做 sha256 哈希（DB 存这个）。"""
    return hashlib.sha256(plain_key.encode("utf-8")).hexdigest()


async def verify_api_key(
    authorization: Annotated[str | None, Header()] = None,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ApiKey:
    """FastAPI 依赖：校验 Authorization Bearer key 并返回 ApiKey 对象。

    Raises:
        401 unauthorized: 缺 / 错的 Authorization 头
        401 invalid_api_key: Key 无效或已撤销
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Missing Authorization header"},
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Authorization must be 'Bearer <key>'"},
        )

    plain_key = authorization[len("Bearer "):].strip()
    if not plain_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "Empty API key"},
        )

    key_hash = hash_api_key(plain_key)
    stmt = select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.enabled.is_(True))
    api_key = (await session.execute(stmt)).scalar_one_or_none()

    if api_key is None:
        logger.warning("invalid_api_key", key_hash_prefix=key_hash[:8])
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_api_key", "message": "API key is invalid or revoked"},
        )

    return api_key


def require_app_access(api_key: ApiKey, app_name: str) -> None:
    """校验 ApiKey 是否被允许访问该 app。

    Raises:
        403 app_forbidden: 该 key 不允许访问目标 app
    """
    if app_name not in (api_key.apps or []):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "app_forbidden",
                "message": f"API key '{api_key.name}' is not allowed to access app '{app_name}'",
            },
        )

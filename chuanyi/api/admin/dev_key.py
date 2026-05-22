"""Admin endpoint：dev key 查看 / 重新生成。

为什么有这个：
- /v1/chat 需要 Bearer token（dev_key），是 ChuanYi 自己的认证
- Console 是受信任的管理界面，不该让用户在 Playground 里手填 dev_key
- 这个接口让 Console 静默拿到当前 dev_key，避免设置和功能混合

注意：
- 这个接口本身只能在 Console 同源调用，本来就受 CORS/network 隔离保护
- 生产部署时会和 admin 鉴权挂钩（当前 v0.2 还没接 admin 鉴权）
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from sqlalchemy import select

from chuanyi.api.security import hash_api_key
from chuanyi.bootstrap import read_dev_key_file, write_dev_key_file
from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import ApiKey

logger = get_logger(__name__)

router = APIRouter(prefix="/dev-key", tags=["admin-dev-key"])


class DevKeyResponse(BaseModel):
    key: str
    masked: str  # 给 UI 展示用，前几位 + 末 4 位
    has_db_record: bool


def _mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 12:
        return value[:4] + "****"
    return f"{value[:11]}…{value[-4:]}"


@router.get("", response_model=DevKeyResponse)
async def get_current_dev_key(
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DevKeyResponse:
    """返回当前 bootstrap-dev 的明文 dev key（从 data/.dev_key 读）。

    如果文件不存在 → 返回 404，让前端引导用户去 setup wizard 重置。
    """
    plain = read_dev_key_file()
    if not plain:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "dev_key_not_found",
                "message": "未找到 dev_key 文件。运行 chuanyi bootstrap --rotate-dev-key 重新生成。",
            },
        )
    # 校验 DB 里 hash 还匹配
    target = (
        await session.execute(select(ApiKey).where(ApiKey.name == "bootstrap-dev"))
    ).scalar_one_or_none()
    has_db = target is not None and target.key_hash == hash_api_key(plain)
    return DevKeyResponse(key=plain, masked=_mask(plain), has_db_record=has_db)


@router.post("/rotate", response_model=DevKeyResponse)
async def rotate_dev_key(
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> DevKeyResponse:
    """重新生成 dev key —— 旧 key 立刻失效。

    实现：
    1. 生成新明文 sk-app-dev-...
    2. 更新（或插入）DB 里 name='bootstrap-dev' 的 key_hash
    3. 写入 data/.dev_key
    """
    new_plain = f"sk-app-dev-{secrets.token_urlsafe(24)}"
    new_hash = hash_api_key(new_plain)

    # v0.3：dev_key 默认绑定**所有现存的 App**（dev 语义就是"啥都能调"）
    # 生产签发的 ApiKey 才需要按业务隔离
    from chuanyi.storage.models import App

    all_app_names = [
        n[0] for n in (await session.execute(select(App.name))).all()
    ]

    target = (
        await session.execute(select(ApiKey).where(ApiKey.name == "bootstrap-dev"))
    ).scalar_one_or_none()
    if target is None:
        target = ApiKey(
            name="bootstrap-dev",
            key_hash=new_hash,
            apps=all_app_names or ["demo-app"],
            enabled=True,
        )
        session.add(target)
    else:
        target.key_hash = new_hash
        target.apps = all_app_names or target.apps
        target.enabled = True
    await session.commit()

    write_dev_key_file(new_plain)
    logger.info("dev_key_rotated", masked=_mask(new_plain))
    return DevKeyResponse(key=new_plain, masked=_mask(new_plain), has_db_record=True)

"""LittleMart e-context 鉴权依赖（v0.5 演示用）。

业务方（LittleMart）在每个需要鉴权的 OpenAPI 端点上挂这个依赖。
做的事：
  1. 从 HTTP header `X-E-Context` 读 base64 编码的 JSON
  2. base64 decode → JSON.parse
  3. 验业务方自己的 HMAC 签名（防篡改）
  4. 检查时间戳（30 分钟过期）
  5. 检查角色权限（端点声明 required_roles 时）
  6. 通过则返回 User 对象给端点用；不通过返 401/403

⚠ 这是 LittleMart 业务侧的实现样板。ChuanYi 本身不解析 e-context，只透明转发。
你接 ChuanYi 时按业务方自己的认证体系改写这个文件即可。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

# LittleMart 演示用的共享密钥（生产环境必须从环境变量 / KMS 拿）
LM_E_CONTEXT_SECRET = os.environ.get("LM_E_CONTEXT_SECRET", "lm-demo-secret-change-me")
E_CONTEXT_TTL_SECONDS = 30 * 60  # 30 分钟


@dataclass(frozen=True)
class LMUser:
    """LittleMart 业务侧的用户对象（从 e-context 验证后构造）。"""

    user_id: str
    name: str
    roles: tuple[str, ...]
    tenant: str | None = None
    session_id: str | None = None


# ============================================================================
# 签名 + 验签
# ============================================================================


def sign_e_context(payload: dict) -> str:
    """LittleMart 后端调用：把 user 信息打包成 e-context base64 字符串。

    嵌入页面时业务方后端用这个函数生成 data-e-context 属性的值。
    """
    if "ts" not in payload:
        payload["ts"] = int(time.time())
    # 算签名：HMAC(secret, JSON 序列化（key 排序）)
    canonical = json.dumps(
        {k: v for k, v in payload.items() if k != "sig"},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    sig = hmac.new(
        LM_E_CONTEXT_SECRET.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    signed = {**payload, "sig": sig}
    return base64.b64encode(
        json.dumps(signed, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")


def verify_signature(payload: dict) -> bool:
    """验签 + 时间戳检查。"""
    sig = payload.get("sig")
    if not sig:
        return False
    canonical = json.dumps(
        {k: v for k, v in payload.items() if k != "sig"},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    expected = hmac.new(
        LM_E_CONTEXT_SECRET.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    ts = payload.get("ts")
    if not isinstance(ts, (int, float)):
        return False
    if abs(time.time() - ts) > E_CONTEXT_TTL_SECONDS:
        return False
    return True


# ============================================================================
# FastAPI 依赖
# ============================================================================


def parse_e_context(header_value: str | None) -> dict | None:
    """从 header 字符串解析出 payload dict，验签失败/格式错返回 None。"""
    if not header_value:
        return None
    try:
        raw = base64.b64decode(header_value).decode("utf-8")
        payload = json.loads(raw)
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if not verify_signature(payload):
        return None
    return payload


_ANON_USER = LMUser(user_id="anonymous", name="未识别用户", roles=())


def _to_user(payload: dict) -> LMUser:
    return LMUser(
        user_id=str(payload.get("user_id", "anonymous")),
        name=str(payload.get("name", "")),
        roles=tuple(payload.get("roles") or []),
        tenant=payload.get("tenant"),
        session_id=payload.get("session_id"),
    )


def current_user(
    x_e_context: str | None = Header(default=None, alias="X-E-Context"),
) -> LMUser:
    """软依赖：能识别就识别，缺/错也不阻断，返回 anonymous 用户。

    用法：
        async def list_orders(user: LMUser = Depends(current_user)):
            if "admin" in user.roles:
                # 看全部
            else:
                # 只看自己 tenant 的
    """
    payload = parse_e_context(x_e_context)
    return _to_user(payload) if payload else _ANON_USER


def require_e_context(
    x_e_context: str | None = Header(default=None, alias="X-E-Context"),
) -> LMUser:
    """硬依赖：缺/错直接 401，写操作必须用这个。

    用法：
        @router.post("/orders/{id}/refund")
        async def refund(id: int, user: LMUser = Depends(require_e_context)):
            ...
    """
    payload = parse_e_context(x_e_context)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "e_context_invalid",
                "message": (
                    "缺少或无效的 X-E-Context header。"
                    "请确认 widget 嵌入时 data-e-context 是业务方后端签发的合法 token。"
                ),
            },
        )
    return _to_user(payload)


def require_role(required: str):
    """链式依赖：先硬验 e-context 再检查角色。

    用法：
        @router.post("/orders/{id}/refund")
        async def refund(id: int, user: LMUser = Depends(require_role("admin"))):
            ...
    """
    from fastapi import Depends

    def _checker(user: LMUser = Depends(require_e_context)) -> LMUser:
        if required not in user.roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "permission_denied",
                    "message": f"该操作需要 '{required}' 角色，当前用户角色为 {list(user.roles)}",
                },
            )
        return user

    return _checker


# ============================================================================
# Demo: 嵌入页面时签一个 demo e-context
# ============================================================================


def make_demo_e_context() -> str:
    """演示用：签一个 mock 管理员 e-context，前端嵌入时用。

    生产环境业务方应该从 session/SSO 拿当前登录用户后再 sign_e_context()。
    """
    return sign_e_context({
        "user_id": "demo-admin",
        "name": "演示管理员",
        "roles": ["admin", "ops"],
        "tenant": "demo-tenant",
        "session_id": "demo-session",
    })

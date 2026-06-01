"""
shop-service 认证模块
--------------------
内部 API Token 认证：通过 HTTP Bearer Token 比对 .env 中的 INTERNAL_API_TOKEN。
JWT 认证（未来 C 端用）：预定义但 MVP 不启用路由。
"""

from typing import Optional

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import settings

# ━━━ 内部 API Token 认证 ━━━

_internal_security = HTTPBearer(auto_error=False)


async def verify_internal_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(_internal_security),
) -> bool:
    """验证内部 API Token。

    所有 /internal/* 端点必须通过此依赖注入。
    Token 从 Authorization: Bearer <token> 头中提取，
    与 .env 中的 INTERNAL_API_TOKEN 比对。

    Raises:
        HTTPException(401): Token 缺失或无效
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing internal token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if credentials.credentials != settings.INTERNAL_API_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return True


# ━━━ JWT 用户认证（未来 C 端用，MVP 预定义） ━━━

import jwt as pyjwt

from database import fetch_one

_customer_security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(_customer_security),
) -> dict:
    """JWT 用户认证 — 从 Bearer Token 解析 user_id。

    MVP 阶段已预定义，但路由文件 c_endpoint.py 尚未激活。
    未来 C 端接口将通过此依赖注入获取当前登录用户。
    """
    try:
        payload = pyjwt.decode(
            credentials.credentials,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        user_id: int = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token payload missing user_id",
            )
        return {"user_id": user_id}
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        )
    except pyjwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


async def get_admin_user(
    credentials: HTTPAuthorizationCredentials = Security(_customer_security),
) -> dict:
    """JWT 管理员认证 — JWT role='admin' + DB 角色校验。

    流程:
        1. 解码 JWT，要求 payload 中 role='admin'
        2. 查 DB 确认该用户 role 确实为 'admin'（防令牌伪造/角色变更）

    Raises:
        401: Token 缺失/无效/过期/非管理员
        403: 用户角色已变更，非管理员
    """
    user = await get_current_user(credentials)

    # 1. JWT payload 必须声明 admin
    try:
        payload = pyjwt.decode(
            credentials.credentials,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        if payload.get("role") != "admin":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="管理员权限不足",
            )
    except pyjwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    # 2. DB 层面再确认一次
    db_user = fetch_one(
        "SELECT id, username, email, role FROM users WHERE id = %s",
        (user["user_id"],),
    )
    if not db_user or db_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="非管理员用户",
        )

    return dict(db_user)

"""
用户认证域
----------
bcrypt 密码哈希 + JWT Token 签发工具。
供 routers/c_endpoint.py 中 C1-C5 端点使用。
"""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt as pyjwt

from config import settings


# ═══════════════════════════════════════════════════════════
# bcrypt 密码哈希
# ═══════════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    """对明文密码进行 bcrypt 哈希。

    Args:
        password: 用户明文密码

    Returns:
        bcrypt $2b$12$ 格式哈希字符串
    """
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(rounds=12),
    ).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """验证明文密码是否匹配 bcrypt 哈希。

    Args:
        password: 用户输入的明文密码
        hashed:   数据库中的 bcrypt 哈希值

    Returns:
        True 如果匹配，False 否则
    """
    return bcrypt.checkpw(
        password.encode("utf-8"),
        hashed.encode("utf-8"),
    )


# ═══════════════════════════════════════════════════════════
# JWT Token 签发
# ═══════════════════════════════════════════════════════════

def create_access_token(user_id: int, role: str = "user") -> str:
    """生成 JWT access token。

    Payload:
        - user_id: 用户 ID
        - role:    用户角色（默认 "user"）
        - exp:     过期时间（由 JWT_EXPIRE_MINUTES 决定）
        - iat:     签发时间

    Args:
        user_id: 用户 ID
        role:    用户角色

    Returns:
        JWT token 字符串（HS256 签名）
    """
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES),
    }
    return pyjwt.encode(
        payload,
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )

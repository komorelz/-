"""JWT 认证工具

提供轻量级 JWT Token 的创建和验证。
可选的认证方式，通过 AUTH_ENABLED 环境变量控制。
"""

import os
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# JWT 配置
JWT_SECRET = os.getenv("JWT_SECRET", "agnent-dev-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION = 86400  # 24 小时

# 是否启用认证
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "").lower() in ("true", "1", "yes")


def create_token(user_id: str, expires_in: int = JWT_EXPIRATION) -> str:
    """创建 JWT Token

    Args:
        user_id: 用户 ID
        expires_in: 过期时间（秒）

    Returns:
        JWT token 字符串
    """
    try:
        import jwt as pyjwt
    except ImportError:
        logger.warning("PyJWT 未安装，使用简单 Token 模式")
        return _simple_token(user_id, expires_in)

    payload = {
        "sub": user_id,
        "iat": int(time.time()),
        "exp": int(time.time()) + expires_in,
    }
    return pyjwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> Optional[dict]:
    """验证 JWT Token

    Args:
        token: JWT token 字符串

    Returns:
        payload 字典，验证失败返回 None
    """
    if not token:
        return None

    try:
        import jwt as pyjwt

        payload = pyjwt.decode(
            token, JWT_SECRET, algorithms=[JWT_ALGORITHM]
        )
        return {"user_id": payload.get("sub", ""), "payload": payload}
    except ImportError:
        return _verify_simple_token(token)
    except Exception as e:
        logger.warning(f"JWT 验证失败: {e}")
        return None


def extract_user_id(authorization: Optional[str]) -> str:
    """从 Authorization header 提取 user_id

    如果认证未启用或 Token 无效，返回空字符串
    调用方应 fallback 到请求体中的 user_id

    Args:
        authorization: Authorization header 值（如 "Bearer xxx"）

    Returns:
        user_id 或空字符串
    """
    if not AUTH_ENABLED:
        return ""

    if not authorization or not authorization.startswith("Bearer "):
        return ""

    token = authorization[7:]  # 去掉 "Bearer "
    result = verify_token(token)
    if result:
        return result["user_id"]
    return ""


# ─── 降级方案：无 PyJWT 时的简单 Token ─────────────────────


def _simple_token(user_id: str, expires_in: int) -> str:
    """无 PyJWT 依赖时的简单 Token 生成"""
    import hashlib
    import base64

    payload = f"{user_id}:{int(time.time()) + expires_in}"
    signature = hashlib.sha256(
        f"{payload}:{JWT_SECRET}".encode()
    ).hexdigest()[:16]
    token = base64.urlsafe_b64encode(
        f"{payload}:{signature}".encode()
    ).decode()
    return token


def _verify_simple_token(token: str) -> Optional[dict]:
    """无 PyJWT 依赖时的简单 Token 验证"""
    import base64
    import hashlib

    try:
        decoded = base64.urlsafe_b64decode(token.encode()).decode()
        parts = decoded.rsplit(":", 1)
        if len(parts) != 2:
            return None

        payload_str, signature = parts
        expected_sig = hashlib.sha256(
            f"{payload_str}:{JWT_SECRET}".encode()
        ).hexdigest()[:16]

        if signature != expected_sig:
            return None

        user_id, exp_str = payload_str.rsplit(":", 1)
        exp = int(exp_str)

        if time.time() > exp:
            return None

        return {"user_id": user_id, "payload": {"exp": exp}}
    except Exception:
        return None

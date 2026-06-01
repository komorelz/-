"""
基础设施中间件 — 请求 ID + 请求限流 + 请求日志
"""

import logging
import time
import uuid
from collections import defaultdict
from contextvars import ContextVar

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings

logger = logging.getLogger("shop-service.middleware")

# ═══════════════════════════════════════════════════
# 请求 ID（contextvars 实现轻量级全链路追踪）
# ═══════════════════════════════════════════════════

_request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIDFilter(logging.Filter):
    """将 contextvars 中的 request_id 注入每条日志记录。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_var.get()
        return True


def get_request_id() -> str:
    """获取当前请求的 request_id（可在业务代码中调用）。"""
    return _request_id_var.get()


class RequestIDMiddleware(BaseHTTPMiddleware):
    """请求 ID 中间件。

    从 X-Request-ID 请求头读取或生成新的 UUID，
    注入 contextvars，并回写到响应头。
    必须在 RequestLoggingMiddleware 之前注册。
    """

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]
        _request_id_var.set(req_id)

        response = await call_next(request)

        response.headers["X-Request-ID"] = req_id
        return response


# ═══════════════════════════════════════════════════
# 令牌桶限流器（内存实现，无外部依赖）
# ═══════════════════════════════════════════════════

class RateLimiter:
    """基于滑动窗口的简单令牌桶限流器。

    按 client IP 独立计数，超过阈值即拒绝。
    健康检查端点（/health）不纳入限流。
    """

    def __init__(self, rate: int = 100, window: int = 60):
        """
        Args:
            rate:  窗口内最大请求数
            window: 窗口大小（秒）
        """
        self.rate = rate
        self.window = window
        self._buckets: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, client_id: str) -> bool:
        """检查请求是否被允许。

        Returns:
            True 表示允许通过，False 表示触发限流。
        """
        now = time.time()
        bucket = self._buckets[client_id]

        # 剔除窗口外的旧记录
        cutoff = now - self.window
        bucket[:] = [t for t in bucket if t > cutoff]

        if len(bucket) >= self.rate:
            return False

        bucket.append(now)
        return True

    def reset(self, client_id: str | None = None):
        """重置限流状态。

        Args:
            client_id: 指定客户端 ID 则只重置该客户端；None 则清空全部。
        """
        if client_id is not None:
            self._buckets.pop(client_id, None)
        else:
            self._buckets.clear()


# 单例限流器 — C 端 / B 端分开限制
# C 端（普通用户）：100/min（配置 RATE_LIMIT_MAX）
# B 端（管理员）：300/min（配置 RATE_LIMIT_ADMIN_MAX）
_rate_limiter_c = RateLimiter(
    rate=settings.RATE_LIMIT_MAX,
    window=settings.RATE_LIMIT_WINDOW,
)
_rate_limiter_b = RateLimiter(
    rate=getattr(settings, "RATE_LIMIT_ADMIN_MAX", 300),
    window=settings.RATE_LIMIT_WINDOW,
)


def reset_rate_limiters(client_id: str | None = None):
    """重置所有限流器状态（仅测试用）。"""
    _rate_limiter_c.reset(client_id)
    _rate_limiter_b.reset(client_id)


def _get_rate_limiter(path: str) -> RateLimiter:
    """根据 URL 路径选择限流器。

    - /api/shop/admin/* → B 端（管理员），300/min
    - /api/shop/*（非 admin）→ C 端（普通用户），100/min
    - /internal/* → C 端规则（内部调用，同 C 端频率）
    - 其他（含 /health，已在 dispatch 中提前放行）→ B 端规则
    """
    if path.startswith("/api/shop/admin"):
        return _rate_limiter_b
    return _rate_limiter_c


# ═══════════════════════════════════════════════════
# 限流中间件
# ═══════════════════════════════════════════════════

class RateLimitMiddleware(BaseHTTPMiddleware):
    """请求限流中间件。

    C 端（普通用户）和 B 端（管理员）使用不同的限流阈值。
    健康检查端点（/health）不纳入限流。
    限流时返回 429 Too Many Requests。
    """

    async def dispatch(self, request: Request, call_next):
        # 健康检查端点不纳入限流
        if request.url.path == "/health":
            return await call_next(request)

        client_id = request.client.host if request.client else "unknown"
        limiter = _get_rate_limiter(request.url.path)

        if not limiter.is_allowed(client_id):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="请求过于频繁，请稍后再试",
            )

        return await call_next(request)


# ═══════════════════════════════════════════════════
# 请求日志中间件
# ═══════════════════════════════════════════════════

class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """请求日志中间件。

    记录每个请求的方法、路径、状态码和处理耗时。
    request_id 由 RequestIDMiddleware 注入到 log filter，
    自动出现在每条日志中。
    """

    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        duration_ms = (time.time() - start) * 1000

        logger.info(
            "%s %s → %d (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )

        return response

"""
shop-service MVP 主入口
-----------------------
FastAPI 应用定义、lifespan 连接池管理、路由挂载、中间件注册。
"""

import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from database import close_pool, init_pool

# ━━━ 核心路由 ━━━
from routers.internal import router as internal_router
from routers.b_endpoint import router as b_router
from routers.c_endpoint import router as c_router
from routers.internal_future import router as internal_future_router

# ━━━ 基础设施 ━━━
from cache import init_redis, close_redis
from scheduler import init_scheduler, shutdown_scheduler
from middleware import RateLimitMiddleware, RequestIDMiddleware, RequestIDFilter, RequestLoggingMiddleware

# ━━━ 日志 ━━━
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s [%(name)s] [%(request_id)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
# 注入 request_id 到所有日志记录器
root_logger = logging.getLogger()
root_logger.addFilter(RequestIDFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化连接池/Redis/调度器，关闭时释放。"""
    init_pool()
    init_redis()
    init_scheduler()
    yield
    shutdown_scheduler()
    close_redis()
    close_pool()


app = FastAPI(
    title="shop-service",
    version="1.0.0-mvp",
    description="最小电商后端服务 — 为 AI 客服 Agent 提供真实数据源",
    lifespan=lifespan,
)

# ━━━ 中间件（注册顺序决定执行顺序：请求 ID → 限流 → 日志 → 路由）━━━
app.add_middleware(RequestIDMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestLoggingMiddleware)

# ━━━ 内部接口（AI 客服调用）━━━
app.include_router(internal_router, prefix="/internal", tags=["Internal"])
app.include_router(internal_future_router, prefix="/internal", tags=["Internal-Future"])

# ━━━ C 端接口（客户前端调用）━━━
app.include_router(c_router, prefix="/api/shop", tags=["Customer"])

# ━━━ B 端接口（管理后台调用）━━━
app.include_router(b_router, prefix="/api/shop/admin", tags=["Admin"])


@app.get("/health", tags=["Health"])
def health():
    """健康检查端点。"""
    return {"status": "ok"}

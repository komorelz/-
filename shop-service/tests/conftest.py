"""
shop-service 测试公共配置与夹具

提供:
  - 限流器重置夹具（在每个测试模块开始前调用）
  - 确保全量测试中限流器令牌桶不会跨模块污染
"""

import os

import httpx
import pytest

BASE_URL = os.environ.get("SHOP_SERVICE_URL", "http://localhost:8001")
INTERNAL_TOKEN = os.environ.get("INTERNAL_TOKEN", "dev-internal-token-change-in-production")


def _reset_rate_limiter():
    """通过内部管理端点重置全局限流器。"""
    try:
        with httpx.Client(base_url=BASE_URL, timeout=5.0) as c:
            r = c.post(
                "/internal/admin/reset-rate-limit",
                headers={"Authorization": f"Bearer {INTERNAL_TOKEN}"},
            )
            # 200 或 404（路由未注册）都忽略
            _ = r.status_code
    except Exception:
        pass  # 网络不可达时静默跳过


@pytest.fixture(scope="module", autouse=True)
def reset_rate_limiter_fixture():
    """每个测试模块运行前自动重置限流器。"""
    _reset_rate_limiter()
    yield

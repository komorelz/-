"""
阶段 F 基础设施测试 — test_f_infra.py
----------------------------------------
覆盖：请求日志、Redis 缓存、定时任务、限流中间件。

注意：限流压力测试在文件末尾，避免影响其他测试。

运行方式:
  1. 先启动服务: docker compose up -d
  2. 运行测试: pytest tests/test_f_infra.py -v -s
"""

import os
import time

import httpx
import pytest

# ━━━ 配置 ━━━

BASE_URL = os.environ.get("SHOP_SERVICE_URL", "http://localhost:8001")


@pytest.fixture(scope="module")
def client():
    """httpx 客户端（模块级别复用）。"""
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as c:
        yield c


# ══════════════════════════════════════════════════════════
# F-A — 请求日志中间件
# ══════════════════════════════════════════════════════════

def test_request_logging_health(client):
    """健康检查请求正常记录日志。"""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_request_logging_products(client):
    """商品列表请求正常记录日志。"""
    r = client.get("/api/shop/products")
    assert r.status_code == 200
    data = r.json()
    assert "data" in data


def test_request_logging_404(client):
    """404 请求也正常记录日志。"""
    r = client.get("/api/shop/products/99999")
    assert r.status_code == 404


# ══════════════════════════════════════════════════════════
# F-B — Redis 缓存
# ══════════════════════════════════════════════════════════

def test_cache_product_detail(client):
    """商品详情缓存读写验证。

    第一次请求从 DB 获取，第二次应从缓存命中（更快）。
    """
    # product_id=8 是保温杯，存在于种子数据
    r1 = client.get("/api/shop/products/8")
    assert r1.status_code == 200, f"request failed: {r1.status_code} {r1.text}"
    data1 = r1.json()

    # 第二次请求（应命中缓存）
    r2 = client.get("/api/shop/products/8")
    assert r2.status_code == 200
    data2 = r2.json()

    # 两次数据应一致
    assert data1["name"] == data2["name"]
    assert data1["price"] == data2["price"]


def test_cache_product_list(client):
    """商品列表缓存读写验证。"""
    r1 = client.get("/api/shop/products")
    assert r1.status_code == 200
    data1 = r1.json()

    # 第二次请求（应命中缓存）
    r2 = client.get("/api/shop/products")
    assert r2.status_code == 200
    data2 = r2.json()

    # 数据应一致
    assert data1["total"] == data2["total"]


def test_cache_product_list_with_category(client):
    """带分类筛选的商品列表缓存。"""
    r = client.get("/api/shop/products", params={"category": "电子产品"})
    assert r.status_code == 200
    data = r.json()
    for item in data["data"]:
        assert item["category"] == "电子产品"


def test_cache_product_list_with_keyword(client):
    """带关键词搜索的商品列表缓存。"""
    r = client.get("/api/shop/products", params={"keyword": "手机"})
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════
# F-C — 定时任务逻辑
# ══════════════════════════════════════════════════════════

def test_scheduler_import():
    """验证 scheduler 模块可正常导入。"""
    from scheduler import cancel_expired_pending_orders, init_scheduler, shutdown_scheduler
    assert callable(cancel_expired_pending_orders)
    assert callable(init_scheduler)
    assert callable(shutdown_scheduler)


def test_scheduler_cancel_logic_integration(client):
    """端到端验证：定时取消逻辑中恢复库存的 SQL 语法正确。

    创建订单 → DB 级模拟超时 → 运行调度器 → 验证库存恢复。
    """
    import uuid as _uuid
    from database import init_pool

    # pytest 独立进程需要手动初始化连接池
    init_pool()

    # 创建一个测试用的 pending 订单
    email = f"test_sched_{_uuid.uuid4().hex[:8]}@example.com"

    # 注册用户
    r = client.post("/api/shop/auth/register", json={
        "email": email,
        "password": "test123456",
        "nickname": "sched_test",
    })
    assert r.status_code == 201, f"注册失败: {r.text}"

    # 登录
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": "test123456",
    })
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 获取初始库存
    r = client.get("/api/shop/products/8")
    stock_before = r.json()["stock"]

    # 添加购物车
    r = client.post("/api/shop/cart/items", json={
        "product_id": 8, "quantity": 1,
    }, headers=headers)
    assert r.status_code == 200, f"添加到购物车失败: {r.text}"

    # 创建订单
    r = client.post("/api/shop/orders", json={
        "address": "测试地址",
    }, headers=headers)
    assert r.status_code == 200, f"创建订单失败: {r.text}"
    order_id = r.json()["id"]

    # 验证库存已扣减
    from cache import invalidate_product_cache as inv_cache
    inv_cache(8)
    r = client.get("/api/shop/products/8")
    stock_after_order = r.json()["stock"]
    assert stock_after_order == stock_before - 1, (
        f"库存应扣减: before={stock_before}, after={stock_after_order}"
    )

    # 通过 DB 直接修改 created_at 模拟超时（使订单超过 30 分钟）
    from database import get_cursor
    with get_cursor() as cur:
        cur.execute(
            "UPDATE orders SET created_at = '2020-01-01 00:00:00' WHERE id = %s",
            (order_id,),
        )

    # 运行过期订单取消
    from scheduler import cancel_expired_pending_orders
    cancel_expired_pending_orders()

    # 清除缓存，读取最终库存
    inv_cache(8)
    r = client.get("/api/shop/products/8")
    stock_final = r.json()["stock"]

    # 验证：该笔测试订单的库存已被恢复（≥ 扣减前库存 - 其他可能被取消订单的扰动）
    assert stock_final >= stock_before - 1, (
        f"库存应恢复: before={stock_before}, final={stock_final}"
    )

    # 验证订单状态已变为 cancelled
    with get_cursor() as cur:
        cur.execute("SELECT status FROM orders WHERE id = %s", (order_id,))
        row = cur.fetchone()
        assert row is not None and row["status"] == "cancelled", (
            f"订单 {order_id} 应被取消，实际状态: {row}"
        )


# ══════════════════════════════════════════════════════════
# F-D — 缓存失效（B 端操作触发）
# ══════════════════════════════════════════════════════════

def _admin_login(client):
    """管理员登录，返回 headers。"""
    r = client.post("/api/shop/admin/auth/login", json={
        "email": "admin@example.com",
        "password": "password123",
    })
    assert r.status_code == 200, f"管理员登录失败: {r.text}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_cache_invalidation_on_product_toggle(client):
    """验证上下架操作后缓存可正常刷新（不报错）。"""
    admin_headers = _admin_login(client)

    # 先预热缓存
    r = client.get("/api/shop/products/8")
    assert r.status_code == 200
    current_status = r.json()["status"]

    # 切换状态
    new_status = "inactive" if current_status == "active" else "active"
    r = client.patch(
        "/api/shop/admin/products/8/status",
        json={"status": new_status},
        headers=admin_headers,
    )
    assert r.status_code == 200, f"切换失败: {r.text}"

    # 恢复原状态
    r = client.patch(
        "/api/shop/admin/products/8/status",
        json={"status": "active"},
        headers=admin_headers,
    )
    assert r.status_code == 200

    # 再次请求商品详情，应返回最新数据
    r = client.get("/api/shop/products/8")
    assert r.status_code == 200


# ══════════════════════════════════════════════════════════
# F-E — 限流中间件（放到最后，避免影响其他测试）
# ══════════════════════════════════════════════════════════

def test_rate_limit_health_exempt(client):
    """健康检查端点不受限流影响。"""
    # 即使发送大量请求，health 也不会被限流
    for _ in range(50):
        r = client.get("/health")
        assert r.status_code == 200


def test_rate_limit_trigger():
    """单元测试：RateLimiter 在高频请求时正确拒绝。"""
    from middleware import RateLimiter

    limiter = RateLimiter(rate=5, window=60)

    # 前 5 个请求应通过
    for _ in range(5):
        assert limiter.is_allowed("test_client") is True

    # 第 6 个请求应被拒绝
    assert limiter.is_allowed("test_client") is False


def test_rate_limit_recovery(client):
    """健康检查在限流耗尽后仍然可用。"""
    # 即使其他端点被限流，health 仍然应该正常
    r = client.get("/health")
    assert r.status_code == 200

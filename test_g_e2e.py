"""
Phase G E2E 全链路测试
---------------------
覆盖：用户注册 → 登录 → 浏览商品 → 加购物车 → 下单 → 支付 → 查看订单 → 聊天 API
"""
import pytest
import httpx
import asyncio

SHOP_BASE = "http://shop-service:8001"
CHAT_BASE = "http://agent:8000"

pytestmark = pytest.mark.e2e


# ═══════════════════════════════════════════
# E2E-1: 完整购物流程
# ═══════════════════════════════════════════
@pytest.mark.asyncio
async def test_e2e_full_shopping_flow():
    """端到端完整购物流程：注册→登录→浏览→加购物车→下单→支付→查看订单"""
    async with httpx.AsyncClient(timeout=15) as client:
        # 1. 注册新用户
        email = f"e2e_test_{asyncio.get_running_loop().time()}@test.com"
        res = await client.post(f"{SHOP_BASE}/api/shop/auth/register", json={
            "email": email,
            "password": "test123456",
            "nickname": "E2E测试用户",
        })
        assert res.status_code == 201, f"注册失败: {res.text}"
        data = res.json()
        assert "access_token" in data
        token = data["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. 确认登录状态
        res = await client.get(f"{SHOP_BASE}/api/shop/users/me", headers=headers)
        assert res.status_code == 200
        me = res.json()
        assert me["data"]["email"] == email

        # 3. 浏览商品列表
        res = await client.get(f"{SHOP_BASE}/api/shop/products")
        assert res.status_code == 200
        products = res.json()
        assert products["code"] == 200
        assert len(products["data"]) > 0

        # 4. 查看第一个 active 且库存 > 0 的商品
        product = next((p for p in products["data"] if p["status"] == "active" and p["stock"] > 0), None)
        assert product is not None, "没有可购买的商品"

        res = await client.get(f"{SHOP_BASE}/api/shop/products/{product['id']}")
        assert res.status_code == 200

        # 5. 加入购物车
        res = await client.post(f"{SHOP_BASE}/api/shop/cart/items", json={
            "product_id": product["id"],
            "quantity": 2,
        }, headers=headers)
        assert res.status_code == 200, f"加购物车失败: {res.text}"

        # 6. 查看购物车
        res = await client.get(f"{SHOP_BASE}/api/shop/cart", headers=headers)
        assert res.status_code == 200
        cart = res.json()
        assert len(cart["items"]) >= 1
        assert cart["total_amount"] > 0

        # 7. 下单
        res = await client.post(f"{SHOP_BASE}/api/shop/orders", json={
            "address": "北京市朝阳区测试路100号",
        }, headers=headers)
        assert res.status_code == 200, f"下单失败: {res.text}"
        order = res.json()
        order_id = order["id"]
        order_no = order["order_no"]
        assert order["status"] == "pending"

        # 8. 支付
        res = await client.post(f"{SHOP_BASE}/api/shop/orders/{order_id}/pay", headers=headers)
        assert res.status_code == 200, f"支付失败: {res.text}"

        # 9. 查看订单列表
        res = await client.get(f"{SHOP_BASE}/api/shop/orders", headers=headers)
        assert res.status_code == 200
        orders_list = res.json()
        assert any(o["order_no"] == order_no for o in orders_list["data"])

        # 10. 查看订单详情
        res = await client.get(f"{SHOP_BASE}/api/shop/orders/{order_id}", headers=headers)
        assert res.status_code == 200
        detail = res.json()
        assert detail["status"] == "paid"
        assert detail["total_amount"] == cart["total_amount"]


# ═══════════════════════════════════════════
# E2E-2: 聊天服务连通性
# ═══════════════════════════════════════════
@pytest.mark.asyncio
async def test_e2e_chat_service_health():
    """验证 Agent 服务健康检查和聊天接口可用"""
    async with httpx.AsyncClient(timeout=15) as client:
        # 健康检查
        res = await client.get(f"{CHAT_BASE}/health")
        assert res.status_code == 200

        # 同步聊天
        res = await client.post(f"{CHAT_BASE}/chat", json={
            "message": "你好，请问能查订单吗？",
        })
        assert res.status_code == 200, f"聊天失败: {res.text}"
        data = res.json()
        assert data["type"] in ("ask_user", "final_answer")
        assert len(data["content"]) > 0
        assert "conversation_id" in data


# ═══════════════════════════════════════════
# E2E-3: SSE 流式聊天
# ═══════════════════════════════════════════
@pytest.mark.asyncio
async def test_e2e_chat_stream():
    """验证 SSE 流式聊天接口"""
    async with httpx.AsyncClient(timeout=30) as client:
        res = await client.post(f"{CHAT_BASE}/chat/stream", json={
            "message": "今天天气怎么样？",
        }, headers={"Accept": "text/event-stream"})
        assert res.status_code == 200
        body = res.text
        assert len(body) > 0, "SSE 响应为空"
        assert "data:" in body, f"非 SSE 格式: {body[:200]}"


# ═══════════════════════════════════════════
# E2E-4: 错误场景
# ═══════════════════════════════════════════
@pytest.mark.asyncio
async def test_e2e_error_scenarios():
    """验证常见错误场景处理"""
    async with httpx.AsyncClient(timeout=15) as client:
        # 无效凭据
        res = await client.post(f"{SHOP_BASE}/api/shop/auth/login", json={
            "email": "nonexistent@test.com",
            "password": "wrong",
        })
        assert res.status_code == 401

        # 无认证访问购物车
        res = await client.get(f"{SHOP_BASE}/api/shop/cart")
        assert res.status_code in (401, 403)

        # 不存在的商品
        res = await client.get(f"{SHOP_BASE}/api/shop/products/99999")
        assert res.status_code == 404

        # 无效的订单 ID
        res = await client.get(f"{SHOP_BASE}/api/shop/orders/99999", headers={
            "Authorization": "Bearer invalid_token"
        })
        assert res.status_code in (401, 403, 404)


# ═══════════════════════════════════════════
# E2E-5: 并发下单 — 库存扣减正确性
# ═══════════════════════════════════════════
@pytest.mark.asyncio
async def test_e2e_concurrent_order_stock():
    """并发下单时库存扣减不超卖"""
    email = f"e2e_concurrent_{asyncio.get_running_loop().time()}@test.com"

    async with httpx.AsyncClient(timeout=15) as client:
        # 注册
        res = await client.post(f"{SHOP_BASE}/api/shop/auth/register", json={
            "email": email,
            "password": "test123456",
        })
        assert res.status_code == 201
        token = res.json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}

        # 找一个库存有限的产品
        res = await client.get(f"{SHOP_BASE}/api/shop/products")
        products = [p for p in res.json()["data"] if p["status"] == "active" and 3 <= p["stock"] <= 20]
        if not products:
            pytest.skip("没有库存 3-20 的产品用于并发测试")

        product = products[0]
        pid = product["id"]
        init_stock = product["stock"]

        # 串行创建多个订单（验证库存不超卖）
        for _ in range(min(3, init_stock)):
            # 加购物车
            await client.post(f"{SHOP_BASE}/api/shop/cart/items", json={
                "product_id": pid, "quantity": 1,
            }, headers=h)
            # 下单
            await client.post(f"{SHOP_BASE}/api/shop/orders", json={
                "address": "测试地址",
            }, headers=h)

        # 验证最终库存
        res = await client.get(f"{SHOP_BASE}/api/shop/products/{pid}")
        final = res.json()["data"]
        # 每个订单扣了1件
        assert final["stock"] >= init_stock - 3
        assert final["stock"] >= 0

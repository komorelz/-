"""
shop-service 内部写入接口集成测试
----------------------------------
覆盖 #9 创建订单 / #10 支付订单 / #11 取消订单

运行方式:
  1. 先启动服务: docker compose up -d
  2. 运行测试: pytest tests/test_internal_write.py -v

环境变量:
  SHOP_SERVICE_URL   — 默认 http://localhost:8001
  INTERNAL_TOKEN     — 默认 dev-internal-token-change-in-production
"""

import os
import uuid

import httpx
import pytest

# ━━━ 配置 ━━━

BASE_URL = os.environ.get("SHOP_SERVICE_URL", "http://localhost:8001")
INTERNAL_TOKEN = os.environ.get("INTERNAL_TOKEN", "dev-internal-token-change-in-production")
INTERNAL_HEADERS = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


# ━━━ 夹具 ━━━

@pytest.fixture(scope="module")
def client():
    """httpx 客户端（模块级别复用）。"""
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as c:
        yield c


@pytest.fixture(scope="module")
def test_user(client):
    """注册一个测试用户，返回 user_id。"""
    unique = uuid.uuid4().hex[:8]
    r = client.post("/api/shop/auth/register", json={
        "email": f"internal_test_{unique}@example.com",
        "password": "TestPass123!",
        "nickname": f"internal_tester_{unique}",
    })
    assert r.status_code == 201, f"注册失败: {r.text}"
    return r.json()["id"]


@pytest.fixture(scope="module")
def product_id(client):
    """获取一个有库存的商品 ID（取第一个商品）。"""
    r = client.get("/api/shop/products?page=1&page_size=1")
    assert r.status_code == 200
    products = r.json()["data"]
    assert products, "商品列表为空，请确保种子数据存在"
    return products[0]["id"]


# ━━━ 鉴权测试 ━━━

def test_create_order_no_token(client, test_user, product_id):
    """无 Token 调用内部接口应返回 401。"""
    r = client.post("/internal/orders", json={
        "user_id": test_user,
        "address": "北京市海淀区测试路1号",
        "items": [{"product_id": product_id, "quantity": 1}],
    })
    assert r.status_code == 401


def test_create_order_wrong_token(client, test_user, product_id):
    """错误 Token 应返回 401。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市海淀区测试路1号",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert r.status_code == 401


# ━━━ #9 创建订单 ━━━

def test_create_order_success(client, test_user, product_id):
    """内部创建订单成功，返回 201 + 订单信息。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市海淀区测试路1号",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201, f"创建订单失败: {r.text}"
    data = r.json()
    assert data["status"] == "pending"
    assert "order_no" in data
    assert data["order_no"].startswith("ORD")
    assert len(data["items"]) == 1
    assert data["items"][0]["product_id"] == product_id


def test_create_order_empty_items(client, test_user):
    """商品列表为空应返回 400。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市测试路1号",
            "items": [],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "空" in r.json()["detail"]


def test_create_order_invalid_user(client, product_id):
    """不存在的用户 ID 应返回 400。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": 999999,
            "address": "北京市测试路1号",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "用户" in r.json()["detail"]


def test_create_order_invalid_product(client, test_user):
    """不存在的商品 ID 应返回 400。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市测试路1号",
            "items": [{"product_id": 999999, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "商品" in r.json()["detail"]


# ━━━ #10 支付订单 ━━━

@pytest.fixture(scope="module")
def pending_order(client, test_user, product_id):
    """创建一个 pending 状态的订单，返回 order_id。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市海淀区支付测试路",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201
    return r.json()["id"]


def test_pay_order_success(client, pending_order):
    """内部支付订单成功。"""
    r = client.post(
        f"/internal/orders/{pending_order}/pay",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 200, f"支付失败: {r.text}"
    data = r.json()
    assert data["message"] == "支付成功"
    assert data["order_id"] == pending_order


def test_pay_order_already_paid(client, pending_order):
    """已支付的订单再次支付应返回 400。"""
    r = client.post(
        f"/internal/orders/{pending_order}/pay",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "paid" in r.json()["detail"]


def test_pay_order_not_found(client):
    """不存在的订单 ID 应返回 404。"""
    r = client.post(
        "/internal/orders/999999/pay",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 404


def test_pay_order_wrong_user(client, test_user, product_id):
    """传入错误 user_id 应返回 403。"""
    # 创建订单
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市测试路归属校验",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201
    order_id = r.json()["id"]

    # 用错误 user_id 支付
    r = client.post(
        f"/internal/orders/{order_id}/pay",
        json={"user_id": 999999},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 403


# ━━━ #11 取消订单 ━━━

@pytest.fixture(scope="module")
def pending_order_for_cancel(client, test_user, product_id):
    """创建一个专门用于取消的 pending 订单。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市海淀区取消测试路",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201
    return r.json()["id"]


def test_cancel_order_success(client, pending_order_for_cancel):
    """内部取消订单成功。"""
    r = client.post(
        f"/internal/orders/{pending_order_for_cancel}/cancel",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 200, f"取消失败: {r.text}"
    data = r.json()
    assert data["message"] == "订单已取消"
    assert data["order_id"] == pending_order_for_cancel


def test_cancel_order_already_cancelled(client, pending_order_for_cancel):
    """已取消的订单再次取消应返回 400。"""
    r = client.post(
        f"/internal/orders/{pending_order_for_cancel}/cancel",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "cancelled" in r.json()["detail"]


def test_cancel_order_not_found(client):
    """不存在的订单 ID 应返回 404。"""
    r = client.post(
        "/internal/orders/999999/cancel",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 404


def test_cancel_order_wrong_user(client, test_user, product_id):
    """传入错误 user_id 应返回 403。"""
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市测试路取消归属校验",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201
    order_id = r.json()["id"]

    r = client.post(
        f"/internal/orders/{order_id}/cancel",
        json={"user_id": 999999},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 403


def test_cancel_paid_order(client, test_user, product_id):
    """已支付订单不可取消，应返回 400。"""
    # 创建订单
    r = client.post(
        "/internal/orders",
        json={
            "user_id": test_user,
            "address": "北京市测试路已支付取消",
            "items": [{"product_id": product_id, "quantity": 1}],
        },
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 201
    order_id = r.json()["id"]

    # 先支付
    r = client.post(
        f"/internal/orders/{order_id}/pay",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 200

    # 再取消，应该 400
    r = client.post(
        f"/internal/orders/{order_id}/cancel",
        json={},
        headers=INTERNAL_HEADERS,
    )
    assert r.status_code == 400
    assert "paid" in r.json()["detail"]

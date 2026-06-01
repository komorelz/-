"""
shop-service MVP 集成测试
-------------------------
13 条测试用例，覆盖 7 个内部 API 的认证/数据正确性/边界情况。

运行方式:
  1. 先启动服务: docker compose up -d
  2. 安装测试依赖: pip install pytest httpx
  3. 运行测试: pytest tests/test_api.py -v

环境变量（可选，有默认值）:
  SHOP_SERVICE_URL  — 默认 http://localhost:8001
  INTERNAL_TOKEN    — 默认 dev-internal-token-change-in-production
"""

import os

import httpx
import pytest

# ━━━ 配置 ━━━

BASE_URL = os.environ.get("SHOP_SERVICE_URL", "http://localhost:8001")
TOKEN = os.environ.get("INTERNAL_TOKEN", "dev-internal-token-change-in-production")

AUTH_HEADERS = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(scope="module")
def client():
    """httpx 客户端（模块级别复用）。"""
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as c:
        yield c


# ━━━ 连通性检查 ━━━

def test_health(client):
    """健康检查端点可用。"""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ━━━ 认证测试（2 条） ━━━

def test_no_token_rejected(client):
    """无 Token 时返回 401。"""
    r = client.get("/internal/users/1")
    assert r.status_code == 401


def test_wrong_token_rejected(client):
    """错误 Token 时返回 401。"""
    r = client.get("/internal/users/1", headers={"Authorization": "Bearer wrong-token"})
    assert r.status_code == 401


# ━━━ 用户查询（2 条） ━━━

def test_get_user_valid(client):
    """正确查询用户 zhangsan。"""
    r = client.get("/internal/users/1", headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == 1
    assert data["username"] == "zhangsan"
    assert data["email"] == "zhangsan@example.com"
    assert "password_hash" not in data  # 不泄露密码哈希


def test_get_user_not_found(client):
    """查询不存在的用户返回 404。"""
    r = client.get("/internal/users/999", headers=AUTH_HEADERS)
    assert r.status_code == 404


# ━━━ 订单查询（3 条） ━━━

def test_list_orders_by_user1(client):
    """user_id=1 查询订单返回 5 条。"""
    r = client.get("/internal/orders", params={"user_id": 1}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) >= 5  # 种子数据 5 条，其他测试可能创建额外订单


def test_list_orders_data_isolation(client):
    """user_id=2 查询订单返回 1 条（数据隔离验证）。"""
    r = client.get("/internal/orders", params={"user_id": 2}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) == 1


def test_get_order_detail_with_items(client):
    """订单 2 详情包含 2 个 items。"""
    r = client.get("/internal/orders/2", headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == 2
    assert data["status"] == "paid"
    assert len(data["items"]) == 2
    # 第一个 item 是 MacBook Air M3
    assert data["items"][0]["product_name"] == "MacBook Air M3"


# ━━━ 物流查询（2 条） ━━━

def test_get_logistics_in_transit(client):
    """订单 4 的物流状态为 in_transit（京东物流）。"""
    r = client.get("/internal/logistics", params={"order_id": 4}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data["carrier"] == "京东物流"
    assert data["status"] == "in_transit"


def test_logistics_has_nodes(client):
    """订单 4 的物流 nodes 非空。"""
    r = client.get("/internal/logistics", params={"order_id": 4}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["nodes"], list)
    assert len(data["nodes"]) > 0
    assert data["nodes"][0]["status"] == "已揽收"


# ━━━ 售后查询（1 条） ━━━

def test_list_after_sales_by_user1(client):
    """user_id=1 查询售后返回 3 条。"""
    r = client.get("/internal/after-sales", params={"user_id": 1}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) >= 3


# ━━━ 商品查询（3 条） ━━━

def test_search_products_by_keyword(client):
    """关键词 "手机" 搜索应返回 iPhone 15 Pro。"""
    r = client.get("/internal/products/search", params={"keyword": "手机"}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    names = [p["name"] for p in data]
    assert any("iPhone" in n for n in names)


def test_get_product_detail(client):
    """商品详情返回正确价格。"""
    # 使用 product_id=8（保温杯），避免被 B 端测试修改
    r = client.get("/internal/products/8", headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == 8
    assert data["name"] == "保温杯"
    assert data["price"] == 89.0


def test_search_no_match(client):
    """无匹配搜索返回空数组且 200。"""
    r = client.get("/internal/products/search", params={"keyword": "xyz不存在"}, headers=AUTH_HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data == []


# ━━━ 内部管理员订单接口 ━━━

def test_admin_orders_internal(client):
    """内部 Token 调用管理端订单列表，返回分页数据。"""
    r = client.get("/internal/admin/orders", headers=AUTH_HEADERS)
    assert r.status_code == 200
    body = r.json()
    assert "data" in body
    assert "page" in body
    assert "size" in body
    assert "total" in body
    assert isinstance(body["data"], list)

def test_admin_orders_filter_by_status(client):
    """按状态筛选订单。"""
    r = client.get("/internal/admin/orders?status=pending", headers=AUTH_HEADERS)
    assert r.status_code == 200
    body = r.json()
    for item in body["data"]:
        assert item["status"] == "pending"

def test_admin_orders_unauthorized(client):
    """无 Token 返回 401。"""
    r = client.get("/internal/admin/orders")
    assert r.status_code == 401

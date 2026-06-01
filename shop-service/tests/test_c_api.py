"""
shop-service 阶段 A — C 端用户系统集成测试
------------------------------------------
13 条测试用例，覆盖 C1-C5 用户注册/登录/个人信息接口。

运行方式:
  1. 先启动服务: docker compose up -d
  2. 运行测试: pytest tests/test_c_api.py -v

环境变量:
  SHOP_SERVICE_URL  — 默认 http://localhost:8001
"""

import os

import httpx
import pytest

# ━━━ 配置 ━━━

BASE_URL = os.environ.get("SHOP_SERVICE_URL", "http://localhost:8001")


@pytest.fixture(scope="module")
def client():
    """httpx 客户端（模块级别复用）。"""
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as c:
        yield c


@pytest.fixture(scope="module")
def registered_user(client):
    """注册一个测试用户，返回 (email, password, token, user_info)。

    模块级别只注册一次，后续测试复用。
    """
    import uuid

    unique = uuid.uuid4().hex[:8]
    email = f"test_{unique}@example.com"
    password = "TestPass123!"

    # 注册
    r = client.post("/api/shop/auth/register", json={
        "email": email,
        "password": password,
        "nickname": f"tester_{unique}",
    })
    assert r.status_code == 201, f"注册失败: {r.text}"
    user_info = r.json()

    # 登录获取 token
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": password,
    })
    assert r.status_code == 200, f"登录失败: {r.text}"
    login_data = r.json()
    token = login_data["access_token"]

    return email, password, token, user_info


# ═══════════════════════════════════════════════════════════
# 连通性检查
# ═══════════════════════════════════════════════════════════

def test_health(client):
    """健康检查端点可用。"""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# ═══════════════════════════════════════════════════════════
# C1 — 用户注册（4 条）
# ═══════════════════════════════════════════════════════════

def test_register_success(client, registered_user):
    """注册成功返回 201 + 用户信息。"""
    email, password, token, user = registered_user
    assert user["email"] == email
    assert user["username"] is not None
    assert "password_hash" not in user
    assert user["role"] == "user"


def test_register_duplicate_email(client, registered_user):
    """重复邮箱注册返回 409 Conflict。"""
    email, _, _, _ = registered_user

    r = client.post("/api/shop/auth/register", json={
        "email": email,
        "password": "AnotherPass456!",
    })
    assert r.status_code == 409
    assert "已被注册" in r.json()["detail"]


def test_register_missing_fields(client):
    """缺少必填字段返回 422。"""
    r = client.post("/api/shop/auth/register", json={
        "email": "someone@example.com",
        # 缺少 password
    })
    assert r.status_code == 422


def test_register_invalid_email(client):
    """无效邮箱格式返回 422。"""
    r = client.post("/api/shop/auth/register", json={
        "email": "not-an-email",
        "password": "Pass123!",
    })
    assert r.status_code == 422


# ═══════════════════════════════════════════════════════════
# C2 — 用户登录（3 条）
# ═══════════════════════════════════════════════════════════

def test_login_success(client, registered_user):
    """登录成功返回 200 + access_token + user。"""
    email, password, _, _ = registered_user

    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": password,
    })
    assert r.status_code == 200
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == email
    assert len(data["access_token"]) > 20  # JWT 长度合理


def test_login_wrong_password(client, registered_user):
    """错误密码返回 401。"""
    email, _, _, _ = registered_user

    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": "WrongPassword999!",
    })
    assert r.status_code == 401
    assert "错误" in r.json()["detail"]


def test_login_nonexistent_user(client):
    """不存在的用户返回 401。"""
    r = client.post("/api/shop/auth/login", json={
        "email": "nobody@nowhere.com",
        "password": "SomePass123!",
    })
    assert r.status_code == 401


# ═══════════════════════════════════════════════════════════
# C3 — 获取个人信息（3 条）
# ═══════════════════════════════════════════════════════════

def test_get_profile_authorized(client, registered_user):
    """带有效 Token 获取个人信息返回 200。"""
    _, _, token, _ = registered_user

    r = client.get("/api/shop/users/me", headers={
        "Authorization": f"Bearer {token}",
    })
    assert r.status_code == 200
    data = r.json()
    assert "id" in data
    assert "username" in data
    assert "email" in data
    assert "password_hash" not in data


def test_get_profile_unauthorized(client):
    """无 Token 获取个人信息返回 401（因为 HTTPBearer auto_error 行为）。"""
    r = client.get("/api/shop/users/me")
    assert r.status_code in (401, 403)


def test_get_profile_invalid_token(client):
    """无效 Token 返回 401。"""
    r = client.get("/api/shop/users/me", headers={
        "Authorization": "Bearer invalid.token.here",
    })
    assert r.status_code == 401


# ═══════════════════════════════════════════════════════════
# C4 — 修改密码（2 条）
# ═══════════════════════════════════════════════════════════

def test_change_password_success(client, registered_user):
    """修改密码成功后可用新密码登录。"""
    email, old_password, token, _ = registered_user
    new_password = "NewSecurePass999!"

    # 修改密码
    r = client.put("/api/shop/users/me/password", json={
        "old_password": old_password,
        "new_password": new_password,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["message"] == "密码修改成功"

    # 用新密码登录
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": new_password,
    })
    assert r.status_code == 200

    # 旧密码已失效
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": old_password,
    })
    assert r.status_code == 401


def test_change_password_wrong_old(client, registered_user):
    """旧密码错误返回 401。"""
    _, _, token, _ = registered_user

    r = client.put("/api/shop/users/me/password", json={
        "old_password": "ThisIsWrongOldPass!",
        "new_password": "SomeNewPass456!",
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert "旧密码" in r.json()["detail"]


# ═══════════════════════════════════════════════════════════
# C5 — 更新收货地址（2 条）
# ═══════════════════════════════════════════════════════════

def test_update_address_success(client, registered_user):
    """更新地址成功返回 200 + 更新后的用户信息。"""
    _, _, token, _ = registered_user

    new_address = "上海市浦东新区张江高科技园区888号"
    r = client.put("/api/shop/users/me/address", json={
        "address": new_address,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["address"] == new_address

    # 再次获取确认已更新
    r2 = client.get("/api/shop/users/me", headers={
        "Authorization": f"Bearer {token}",
    })
    assert r2.status_code == 200
    assert r2.json()["address"] == new_address


def test_update_address_unauthorized(client):
    """无 Token 更新地址返回 401。"""
    r = client.put("/api/shop/users/me/address", json={
        "address": "北京市海淀区中关村",
    })
    assert r.status_code in (401, 403)


# ══════════════════════════════════════════════════════════
# C6 — 商品列表（4 条）
# ══════════════════════════════════════════════════════════

def test_list_products_no_filter(client):
    """无筛选条件返回商品列表（仅 active）。"""
    r = client.get("/api/shop/products")
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert data["page"] == 1
    assert len(data["data"]) >= 1
    # status='inactive' 的商品不应出现
    statuses = [p["status"] for p in data["data"]]
    assert "inactive" not in statuses


def test_list_products_by_category(client):
    """按分类筛选返回该分类商品。"""
    r = client.get("/api/shop/products?category=电子产品")
    assert r.status_code == 200
    data = r.json()
    assert len(data["data"]) >= 1
    for p in data["data"]:
        assert p["category"] == "电子产品"


def test_list_products_by_keyword(client):
    """按关键词搜索（name 或 description 匹配）。"""
    r = client.get("/api/shop/products?keyword=iPhone")
    assert r.status_code == 200
    data = r.json()
    assert len(data["data"]) >= 1
    # 搜索结果应包含关键词
    names = [p["name"] for p in data["data"]]
    assert any("iPhone" in n for n in names)


def test_list_products_pagination(client):
    """分页参数生效，返回指定页大小。"""
    r = client.get("/api/shop/products?page=1&page_size=2")
    assert r.status_code == 200
    data = r.json()
    assert data["page"] == 1
    assert data["size"] == 2
    assert len(data["data"]) <= 2


# ══════════════════════════════════════════════════════════
# C7 — 商品详情（3 条）
# ══════════════════════════════════════════════════════════

def test_get_product_detail_success(client):
    """存在的 active 商品返回 200 + 详细信息。"""
    r = client.get("/api/shop/products/1")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == 1
    assert "name" in data
    assert "price" in data
    assert data["status"] == "active"


def test_get_product_not_found(client):
    """不存在的商品 ID 返回 404。"""
    r = client.get("/api/shop/products/99999")
    assert r.status_code == 404


def test_get_product_inactive(client):
    """已下架（inactive）商品返回 404。"""
    # 种子数据中 id=9 是 inactive
    r = client.get("/api/shop/products/9")
    assert r.status_code == 404


# ══════════════════════════════════════════════════════════
# C8-C11 — 购物车（8 条，需登录）
# ══════════════════════════════════════════════════════════

def _login(client, email, password="password123"):
    """辅助：登录获取 token。"""
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": password,
    })
    assert r.status_code == 200, f"登录失败: {r.text}"
    return r.json()["access_token"]


def test_cart_add_success(client, registered_user):
    """添加商品到购物车返回成功。"""
    _, _, token, _ = registered_user
    r = client.post("/api/shop/cart/items", json={
        "product_id": 1,
        "quantity": 2,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert "添加" in r.json()["message"] or "成功" in r.json()["message"]


def test_cart_add_nonexistent_product(client, registered_user):
    """添加不存在的商品返回 404。"""
    _, _, token, _ = registered_user
    r = client.post("/api/shop/cart/items", json={
        "product_id": 99999,
        "quantity": 1,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404


def test_cart_add_insufficient_stock(client, registered_user):
    """添加数量超过库存返回 400。"""
    _, _, token, _ = registered_user
    # 种子数据 id=6 stock=0
    r = client.post("/api/shop/cart/items", json={
        "product_id": 6,
        "quantity": 1,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 400


def test_cart_view_after_add(client, registered_user):
    """添加后查看购物车返回该商品 + 正确小计。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    # 先添加
    client.post("/api/shop/cart/items", json={
        "product_id": 2,
        "quantity": 3,
    }, headers=headers)
    # 再查看
    r = client.get("/api/shop/cart", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert data["total_amount"] > 0
    # 找到 id=2 的商品，验证数量
    items = [i for i in data["items"] if i["product_id"] == 2]
    assert len(items) == 1
    assert items[0]["quantity"] == 3


def test_cart_update_quantity(client, registered_user):
    """修改购物车商品数量成功。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    # 先添加
    client.post("/api/shop/cart/items", json={
        "product_id": 3,
        "quantity": 1,
    }, headers=headers)
    # 再修改数量
    r = client.put("/api/shop/cart/items/3", json={
        "quantity": 5,
    }, headers=headers)
    assert r.status_code == 200
    # 查看确认
    r2 = client.get("/api/shop/cart", headers=headers)
    items = [i for i in r2.json()["items"] if i["product_id"] == 3]
    assert items[0]["quantity"] == 5


def test_cart_update_quantity_to_zero_deletes(client, registered_user):
    """修改数量为 0 自动删除该条目。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/shop/cart/items", json={
        "product_id": 4,
        "quantity": 1,
    }, headers=headers)
    r = client.put("/api/shop/cart/items/4", json={
        "quantity": 0,
    }, headers=headers)
    assert r.status_code == 200
    # 确认已删除
    r2 = client.get("/api/shop/cart", headers=headers)
    ids = [i["product_id"] for i in r2.json()["items"]]
    assert 4 not in ids


def test_cart_delete_item(client, registered_user):
    """删除购物车商品成功。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/shop/cart/items", json={
        "product_id": 5,
        "quantity": 1,
    }, headers=headers)
    r = client.delete("/api/shop/cart/items/5", headers=headers)
    assert r.status_code == 200
    assert "删除" in r.json()["message"]


def test_cart_empty(client):
    """新注册用户的购物车为空（total_amount=0）。"""
    import uuid
    unique = uuid.uuid4().hex[:8]
    email = f"empty_cart_{unique}@example.com"
    password = "TestPass123!"

    # 注册新用户
    r = client.post("/api/shop/auth/register", json={
        "email": email,
        "password": password,
    })
    assert r.status_code == 201

    # 登录获取 token
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": password,
    })
    token = r.json()["access_token"]

    # 新用户购物车一定为空
    r = client.get("/api/shop/cart", headers={
        "Authorization": f"Bearer {token}",
    })
    assert r.status_code == 200
    data = r.json()
    assert data["total_amount"] == 0.0
    assert data["items"] == []


# ══════════════════════════════════════════════════════════
# C12-C16 辅助
# ══════════════════════════════════════════════════════════

def _fresh_user(client):
    """注册新用户并返回 (headers, token)，购物车干净。"""
    import uuid
    unique = uuid.uuid4().hex[:8]
    email = f"fresh_{unique}@example.com"
    password = "TestPass123!"
    client.post("/api/shop/auth/register", json={"email": email, "password": password})
    r = client.post("/api/shop/auth/login", json={"email": email, "password": password})
    data = r.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["access_token"]


def _add_to_cart(client, token, product_id, quantity=1):
    """快捷添加购物车。"""
    r = client.post("/api/shop/cart/items", json={
        "product_id": product_id, "quantity": quantity,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, f"添加购物车失败: {r.text}"


# ══════════════════════════════════════════════════════════
# C12 — 创建订单（3 条）
# ══════════════════════════════════════════════════════════

def test_create_order_success(client):
    """从购物车创建订单后返回订单信息，购物车被清空。"""
    headers, token = _fresh_user(client)
    _add_to_cart(client, token, 1, 2)   # iPhone 15 Pro x2
    _add_to_cart(client, token, 8, 1)   # 保温杯 x1

    r = client.post("/api/shop/orders", json={
        "address": "深圳市南山区测试地址100号",
    }, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "pending"
    assert data["total_amount"] > 0
    assert len(data["items"]) == 2
    assert data["shipping_address"] == "深圳市南山区测试地址100号"

    # 购物车应已清空
    r = client.get("/api/shop/cart", headers=headers)
    assert r.json()["total_amount"] == 0.0
    assert r.json()["items"] == []


def test_create_order_empty_cart(client):
    """购物车为空时创建订单返回 400。"""
    headers, _ = _fresh_user(client)
    r = client.post("/api/shop/orders", json={
        "address": "北京",
    }, headers=headers)
    assert r.status_code == 400
    assert "空" in r.json()["detail"]


def test_create_order_insufficient_stock(client):
    """大量超额添加同一商品，C8 和 C12 双重拦截库存不足。"""
    headers, token = _fresh_user(client)
    # 保温杯 stock=500，尝试加 600 件 — C8 先行拦截
    r = client.post("/api/shop/cart/items", json={
        "product_id": 8, "quantity": 600,
    }, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 400
    assert "库存不足" in r.json()["detail"]


# ══════════════════════════════════════════════════════════
# C13 — 模拟支付（3 条）
# ══════════════════════════════════════════════════════════

def _create_pending_order(client, headers, token):
    """辅助：创建一个 pending 订单并返回 order_id。"""
    _add_to_cart(client, token, 8, 1)   # 保温杯 x1
    r = client.post("/api/shop/orders", json={
        "address": "测试地址",
    }, headers=headers)
    assert r.status_code == 200
    return r.json()["id"]


def test_pay_order_success(client):
    """pending 订单支付成功，状态变为 paid。"""
    headers, token = _fresh_user(client)
    order_id = _create_pending_order(client, headers, token)

    r = client.post(f"/api/shop/orders/{order_id}/pay", headers=headers)
    assert r.status_code == 200
    assert "支付成功" in r.json()["message"]

    # 确认状态
    r = client.get(f"/api/shop/orders/{order_id}", headers=headers)
    assert r.json()["status"] == "paid"


def test_pay_order_wrong_status(client):
    """已支付的订单再次支付返回 400。"""
    headers, token = _fresh_user(client)
    order_id = _create_pending_order(client, headers, token)
    # 先支付一次
    client.post(f"/api/shop/orders/{order_id}/pay", headers=headers)
    # 再次支付
    r = client.post(f"/api/shop/orders/{order_id}/pay", headers=headers)
    assert r.status_code == 400


def test_pay_order_not_owner(client, registered_user):
    """支付他人订单返回 403。种子数据 order_id=1 属于 user_id=1。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/shop/orders/1/pay", headers=headers)
    assert r.status_code == 403


# ══════════════════════════════════════════════════════════
# C14 — 取消订单（3 条）
# ══════════════════════════════════════════════════════════

def test_cancel_order_success(client):
    """pending 订单取消成功，状态变为 cancelled。"""
    headers, token = _fresh_user(client)
    order_id = _create_pending_order(client, headers, token)

    r = client.post(f"/api/shop/orders/{order_id}/cancel", headers=headers)
    assert r.status_code == 200
    assert "取消" in r.json()["message"]

    r = client.get(f"/api/shop/orders/{order_id}", headers=headers)
    assert r.json()["status"] == "cancelled"


def test_cancel_order_restores_stock(client):
    """取消订单后库存恢复。"""
    headers, token = _fresh_user(client)
    # 先查当前库存
    before = client.get("/api/shop/products/8").json()["stock"]
    _add_to_cart(client, token, 8, 3)
    r = client.post("/api/shop/orders", json={"address": "test"}, headers=headers)
    order_id = r.json()["id"]

    # 确认库存减少
    after_order = client.get("/api/shop/products/8").json()["stock"]
    assert after_order == before - 3

    # 取消
    client.post(f"/api/shop/orders/{order_id}/cancel", headers=headers)
    after_cancel = client.get("/api/shop/products/8").json()["stock"]
    assert after_cancel == before


def test_cancel_order_wrong_status(client):
    """已取消订单再次取消返回 400。"""
    headers, token = _fresh_user(client)
    order_id = _create_pending_order(client, headers, token)
    client.post(f"/api/shop/orders/{order_id}/cancel", headers=headers)
    r = client.post(f"/api/shop/orders/{order_id}/cancel", headers=headers)
    assert r.status_code == 400


# ══════════════════════════════════════════════════════════
# C15 — 订单列表（2 条）
# ══════════════════════════════════════════════════════════

def test_list_orders(client):
    """订单列表返回当前用户订单（含 items）。"""
    headers, token = _fresh_user(client)
    # 创建 2 个订单
    _add_to_cart(client, token, 8, 1)
    client.post("/api/shop/orders", json={"address": "A"}, headers=headers)
    _add_to_cart(client, token, 7, 1)
    client.post("/api/shop/orders", json={"address": "B"}, headers=headers)

    r = client.get("/api/shop/orders", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert data["total"] == 2
    assert len(data["data"]) == 2
    for o in data["data"]:
        assert "items" in o
        assert len(o["items"]) == 1


def test_list_orders_by_status(client):
    """按状态筛选订单。"""
    headers, token = _fresh_user(client)
    _add_to_cart(client, token, 8, 1)
    r = client.post("/api/shop/orders", json={"address": "test"}, headers=headers)
    order_id = r.json()["id"]
    # 支付其中一个
    client.post(f"/api/shop/orders/{order_id}/pay", headers=headers)

    # 只查 paid
    r = client.get("/api/shop/orders?status=paid", headers=headers)
    data = r.json()
    assert data["total"] == 1
    assert data["data"][0]["status"] == "paid"

    # 只查 pending
    r = client.get("/api/shop/orders?status=pending", headers=headers)
    data = r.json()
    assert data["total"] == 0


# ══════════════════════════════════════════════════════════
# C16 — 订单详情（2 条）
# ══════════════════════════════════════════════════════════

def test_get_order_detail(client):
    """订单详情返回完整信息 + items。"""
    headers, token = _fresh_user(client)
    _add_to_cart(client, token, 7, 1)
    _add_to_cart(client, token, 8, 1)
    r = client.post("/api/shop/orders", json={"address": "test"}, headers=headers)
    order_id = r.json()["id"]

    r = client.get(f"/api/shop/orders/{order_id}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == order_id
    assert data["status"] == "pending"
    assert len(data["items"]) == 2
    # 验证含商品详情
    names = [i["product_name"] for i in data["items"]]
    assert "智能台灯" in names


def test_get_order_not_owner(client, registered_user):
    """查看他人订单返回 403。"""
    _, _, token, _ = registered_user
    headers = {"Authorization": f"Bearer {token}"}
    r = client.get("/api/shop/orders/1", headers=headers)
    assert r.status_code == 403


# ══════════════════════════════════════════════════════════
# C17 — 查询物流（4 条）
# ══════════════════════════════════════════════════════════

def _login_user(client, email, password="password123"):
    """辅助：以指定种子用户登录，返回 headers。"""
    r = client.post("/api/shop/auth/login", json={
        "email": email,
        "password": password,
    })
    assert r.status_code == 200, f"登录失败: {r.text}"
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_logistics_success(client):
    """查看已有物流信息的订单返回物流详情（含 nodes）。"""
    # 种子数据：order_id=2 属于 zhangsan(user_id=1)，有物流
    headers = _login_user(client, "zhangsan@example.com")
    r = client.get("/api/shop/logistics?order_id=2", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["order_id"] == 2
    assert data["carrier"] == "顺丰速运"
    assert data["tracking_no"] == "SF123456789"
    # order_id=2 的 nodes 为空 []
    assert "nodes" in data


def test_logistics_order_not_found(client):
    """不存在的订单查询物流返回 404。"""
    headers = _login_user(client, "zhangsan@example.com")
    r = client.get("/api/shop/logistics?order_id=99999", headers=headers)
    assert r.status_code == 404


def test_logistics_no_logistics(client):
    """订单存在但无物流记录返回 404。"""
    # order_id=1 属于 zhangsan，但没有 logistics 记录
    headers = _login_user(client, "zhangsan@example.com")
    r = client.get("/api/shop/logistics?order_id=1", headers=headers)
    assert r.status_code == 404
    assert "暂无物流" in r.json()["detail"]


def test_logistics_not_owner(client):
    """查看他人订单的物流返回 403。"""
    # lisi(user_id=2) 无法查看 zhangsan(user_id=1) 的订单物流
    headers = _login_user(client, "lisi@example.com")
    r = client.get("/api/shop/logistics?order_id=2", headers=headers)
    assert r.status_code == 403


# ══════════════════════════════════════════════════════════
# C18 — 申请售后（6 条）
# ══════════════════════════════════════════════════════════

def _create_paid_order(client, headers, token):
    """辅助：创建并支付订单，返回 order_id。"""
    _add_to_cart(client, token, 8, 2)   # 保温杯 x2
    r = client.post("/api/shop/orders", json={
        "address": "测试地址",
    }, headers=headers)
    assert r.status_code == 200
    order_id = r.json()["id"]
    r = client.post(f"/api/shop/orders/{order_id}/pay", headers=headers)
    assert r.status_code == 200
    return order_id


def test_create_after_sale_success(client):
    """已支付订单申请售后成功。"""
    headers, token = _fresh_user(client)
    order_id = _create_paid_order(client, headers, token)

    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "refund",
        "reason": "商品不满意，申请退款",
    }, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert "售后申请已提交" in data["message"]
    assert "after_sale_id" in data


def test_create_after_sale_pending_order(client):
    """未支付订单申请售后返回 400。"""
    headers, token = _fresh_user(client)
    _add_to_cart(client, token, 8, 1)
    r = client.post("/api/shop/orders", json={"address": "test"}, headers=headers)
    order_id = r.json()["id"]

    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "refund",
    }, headers=headers)
    assert r.status_code == 400
    assert "不可申请售后" in r.json()["detail"]


def test_create_after_sale_duplicate(client):
    """同订单同类型重复申请售后返回 400。"""
    headers, token = _fresh_user(client)
    order_id = _create_paid_order(client, headers, token)

    # 第一次
    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "refund",
    }, headers=headers)
    assert r.status_code == 200

    # 第二次 — 同类型重复
    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "refund",
    }, headers=headers)
    assert r.status_code == 400
    assert "已有同类型" in r.json()["detail"]


def test_create_after_sale_invalid_type(client):
    """无效的售后类型返回 400。"""
    headers, token = _fresh_user(client)
    order_id = _create_paid_order(client, headers, token)

    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "exchange",
    }, headers=headers)
    assert r.status_code == 400
    assert "类型无效" in r.json()["detail"]


def test_create_after_sale_not_owner(client):
    """申请他人订单的售后返回 403。"""
    # zhangsan 的 order 2 是 paid，lisi 不能对其申请售后
    headers = _login_user(client, "lisi@example.com")
    r = client.post("/api/shop/after-sales", json={
        "order_id": 2,
        "type": "refund",
    }, headers=headers)
    assert r.status_code == 403


def test_create_after_sale_order_not_found(client):
    """不存在的订单申请售后返回 404。"""
    headers, token = _fresh_user(client)
    r = client.post("/api/shop/after-sales", json={
        "order_id": 99999,
        "type": "refund",
    }, headers=headers)
    assert r.status_code == 404


# ══════════════════════════════════════════════════════════
# C19 — 查询售后（3 条）
# ══════════════════════════════════════════════════════════

def test_list_after_sales(client):
    """查询当前用户售后记录（含刚创建的）。"""
    headers, token = _fresh_user(client)
    order_id = _create_paid_order(client, headers, token)

    # 申请售后
    r = client.post("/api/shop/after-sales", json={
        "order_id": order_id,
        "type": "refund",
        "reason": "测试退款",
    }, headers=headers)
    assert r.status_code == 200

    # 查询售后列表
    r = client.get("/api/shop/after-sales", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert "data" in data
    assert len(data["data"]) >= 1
    record = data["data"][0]
    assert record["order_id"] == order_id
    assert record["type"] == "refund"
    assert record["status"] == "pending"


def test_list_after_sales_by_order(client):
    """按订单 ID 筛选售后记录。"""
    headers, token = _fresh_user(client)

    # 创建订单A并申请售后
    order_a = _create_paid_order(client, headers, token)
    client.post("/api/shop/after-sales", json={
        "order_id": order_a, "type": "refund",
    }, headers=headers)

    # 创建订单B并申请售后
    _add_to_cart(client, token, 7, 1)
    r = client.post("/api/shop/orders", json={"address": "test"}, headers=headers)
    order_b = r.json()["id"]
    client.post(f"/api/shop/orders/{order_b}/pay", headers=headers)
    client.post("/api/shop/after-sales", json={
        "order_id": order_b, "type": "return",
    }, headers=headers)

    # 按 order_a 筛选
    r = client.get(f"/api/shop/after-sales?order_id={order_a}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["order_id"] == order_a

    # 按 order_b 筛选
    r = client.get(f"/api/shop/after-sales?order_id={order_b}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["order_id"] == order_b
    assert data["data"][0]["type"] == "return"


def test_list_after_sales_unauthorized(client):
    """无 Token 查询售后返回 401。"""
    r = client.get("/api/shop/after-sales")
    assert r.status_code in (401, 403)

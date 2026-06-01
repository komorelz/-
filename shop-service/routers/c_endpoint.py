"""
C 端用户接口（客户前端调用）
------------------------------
19 个端点，对应需求文档 FC1-FC19。
阶段 A（用户系统）— C1-C5 已激活。
阶段 B（商品/购物车）— C6-C11 已实现。
阶段 C（订单）— C12-C16 待实现。
阶段 D（物流/售后）— C17-C19 待实现。
"""

import random
import string
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import get_current_user
from cache import (
    cache_product,
    cache_product_list,
    get_cached_product,
    get_cached_product_list,
    invalidate_product_cache,
)
from database import fetch_one, fetch_all, get_cursor
from domain.user import create_access_token, hash_password, verify_password
from models import (
    AfterSaleRequest,
    CartAddRequest,
    CartItemResponse,
    CartUpdateRequest,
    ChangePasswordRequest,
    CreateOrderRequest,
    LoginRequest,
    LoginResponse,
    LogisticsResponse,
    OrderDetailResponse,
    OrderItemResponse,
    OrderResponse,
    PaginatedResponse,
    ProductResponse,
    RegisterRequest,
    UpdateAddressRequest,
    UserResponse,
)

router = APIRouter()

# ════════════════════════════════════════════════════════
# 内存购物车存储（Demo 用，重启丢失）
# ════════════════════════════════════════════════════════
# key: user_id  value: [{"product_id": int, "quantity": int}, ...]
_cart_store: dict[int, list[dict]] = {}


# ════════════════════════════════════════════════════════
# C1 — POST /auth/register  用户注册
# ════════════════════════════════════════════════════════

@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="用户注册",
)
async def customer_register(body: RegisterRequest):
    """新用户注册。

    校验邮箱唯一性，bcrypt 哈希密码，写入 users 表。
    username 优先取 nickname，否则取 email 的 @ 前部分。

    Raises:
        409: 邮箱已被注册
    """
    # 检查邮箱是否已注册
    existing = fetch_one(
        "SELECT id FROM users WHERE email = %s",
        (body.email,),
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该邮箱已被注册",
        )

    # 确定用户名
    username = body.nickname or body.email.split("@")[0]

    # 哈希密码
    hashed = hash_password(body.password)

    # 写入数据库
    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO users (username, email, password_hash, role)
               VALUES (%s, %s, %s, 'user')
               RETURNING id, username, email, phone, address, role""",
            (username, body.email, hashed),
        )
        row = cur.fetchone()

    return dict(row)


# ════════════════════════════════════════════════════════
# C2 — POST /auth/login  用户登录
# ════════════════════════════════════════════════════════

@router.post(
    "/auth/login",
    response_model=LoginResponse,
    summary="用户登录",
)
async def customer_login(body: LoginRequest):
    """用户登录。

    校验邮箱 + 密码，签发 JWT access token。

    Raises:
        401: 邮箱不存在或密码错误
    """
    # 查找用户（含 password_hash）
    user = fetch_one(
        """SELECT id, username, email, phone, address, role, password_hash
           FROM users WHERE email = %s""",
        (body.email,),
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    # 验证密码
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    # 签发 JWT
    token = create_access_token(user["id"], user.get("role", "user"))

    # 构建响应（不返回 password_hash）
    user_info = UserResponse(
        id=user["id"],
        username=user["username"],
        email=user["email"],
        phone=user.get("phone"),
        address=user.get("address"),
        role=user.get("role"),
    )

    return LoginResponse(access_token=token, user=user_info)


# ════════════════════════════════════════════════════════
# C3 — GET /users/me  获取个人信息  (需 JWT)
# ════════════════════════════════════════════════════════

@router.get(
    "/users/me",
    response_model=UserResponse,
    summary="获取个人信息",
)
async def customer_get_profile(
    current_user: dict = Depends(get_current_user),
):
    """获取当前登录用户的个人信息。

    需要 Authorization: Bearer <jwt_token>。

    Raises:
        401: Token 缺失/无效/过期
        404: 用户不存在
    """
    user_id = current_user["user_id"]
    row = fetch_one(
        "SELECT id, username, email, phone, address, role FROM users WHERE id = %s",
        (user_id,),
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )
    return dict(row)


# ════════════════════════════════════════════════════════
# C4 — PUT /users/me/password  修改密码  (需 JWT)
# ════════════════════════════════════════════════════════

@router.put(
    "/users/me/password",
    summary="修改密码",
)
async def customer_change_password(
    body: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
):
    """修改当前登录用户的密码。

    需要 Authorization: Bearer <jwt_token>。
    必须提供正确的旧密码。

    Raises:
        401: Token 缺失/无效/过期 或 旧密码错误
        404: 用户不存在
    """
    user_id = current_user["user_id"]

    # 获取当前密码哈希
    row = fetch_one(
        "SELECT password_hash FROM users WHERE id = %s",
        (user_id,),
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    # 验证旧密码
    if not verify_password(body.old_password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="旧密码错误",
        )

    # 哈希新密码并更新
    new_hash = hash_password(body.new_password)
    with get_cursor() as cur:
        cur.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (new_hash, user_id),
        )

    return {"message": "密码修改成功"}


# ════════════════════════════════════════════════════════
# C5 — PUT /users/me/address  更新收货地址  (需 JWT)
# ════════════════════════════════════════════════════════

@router.put(
    "/users/me/address",
    response_model=UserResponse,
    summary="更新收货地址",
)
async def customer_update_address(
    body: UpdateAddressRequest,
    current_user: dict = Depends(get_current_user),
):
    """更新当前登录用户的收货地址。

    需要 Authorization: Bearer <jwt_token>。

    Raises:
        401: Token 缺失/无效/过期
        404: 用户不存在
    """
    user_id = current_user["user_id"]

    with get_cursor() as cur:
        cur.execute(
            """UPDATE users SET address = %s WHERE id = %s
               RETURNING id, username, email, phone, address, role""",
            (body.address, user_id),
        )
        row = cur.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="用户不存在",
        )

    return dict(row)


# ════════════════════════════════════════════════════════
# C6 — GET /products  商品列表（分类/搜索/分页）
# ════════════════════════════════════════════════════════

@router.get(
    "/products",
    response_model=PaginatedResponse,
    summary="商品列表",
)
async def customer_list_products(
    category: str = Query(None, description="分类筛选"),
    keyword: str = Query(None, description="搜索关键词（name/description）"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
):
    """商品列表，支持分类筛选、关键词搜索、分页，含 Redis 缓存。

    只返回 status='active' 的商品。

    Args:
        category:  按分类名称筛选（精确匹配）
        keyword:   按商品名称或描述模糊搜索
        page:       页码，从 1 开始
        page_size:  每页数量，最大 100

    Returns:
        PaginatedResponse，data 中为 ProductResponse 列表
    """
    # 尝试缓存
    cached = get_cached_product_list(category, keyword, page, page_size)
    if cached is not None:
        return cached

    # 组装 WHERE 条件
    where_parts = ["status = 'active'"]
    params: list = []

    if category:
        where_parts.append("category = %s")
        params.append(category)

    if keyword:
        where_parts.append("(name ILIKE %s OR description ILIKE %s)")
        like_kw = f"%{keyword}%"
        params.extend([like_kw, like_kw])

    where_sql = " WHERE " + " AND ".join(where_parts)

    # 查询总数
    count_sql = f"SELECT COUNT(*) AS cnt FROM products {where_sql}"
    total_row = fetch_one(count_sql, tuple(params))
    total = total_row["cnt"]

    # 分页查询
    offset = (page - 1) * page_size
    data_sql = (
        f"SELECT id, name, description, category, price, stock, image_url, status "
        f"FROM products {where_sql} "
        f"ORDER BY id ASC LIMIT %s OFFSET %s"
    )
    rows = fetch_all(data_sql, tuple(params) + (page_size, offset))

    result = {
        "code": 0,
        "data": [dict(r) for r in rows],
        "page": page,
        "size": page_size,
        "total": total,
        "message": "success",
    }

    # 写入缓存
    cache_product_list(category, keyword, page, page_size, result)

    return result


# ════════════════════════════════════════════════════════
# C7 — GET /products/{product_id}  商品详情
# ════════════════════════════════════════════════════════

@router.get(
    "/products/{product_id}",
    response_model=ProductResponse,
    summary="商品详情",
)
async def customer_get_product(product_id: int):
    """获取商品详情，含 Redis 缓存。

    只返回 status='active' 的商品。

    Raises:
        404: 商品不存在或已下架
    """
    # 尝试缓存
    cached = get_cached_product(product_id)
    if cached is not None:
        return cached

    row = fetch_one(
        """SELECT id, name, description, category, price, stock, image_url, status
           FROM products
           WHERE id = %s AND status = 'active'""",
        (product_id,),
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="商品不存在或已下架",
        )

    result = dict(row)

    # 写入缓存
    cache_product(product_id, result)

    return result


# ════════════════════════════════════════════════════════
# 购物车内部辅助函数
# ════════════════════════════════════════════════════════

def _get_cart(user_id: int) -> list[dict]:
    """获取用户购物车列表。"""
    return _cart_store.get(user_id, [])


def _save_cart(user_id: int, items: list[dict]) -> None:
    """保存用户购物车。"""
    _cart_store[user_id] = items


def _cart_item_to_response(item: dict, product: dict) -> dict:
    """将购物车条目 + 商品信息组装为响应 dict。"""
    quantity = item["quantity"]
    price = float(product["price"])
    return {
        "product_id": product["id"],
        "product_name": product["name"],
        "price": price,
        "quantity": quantity,
        "subtotal": price * quantity,
    }


# ════════════════════════════════════════════════════════
# C8 — POST /cart/items  添加购物车
# ════════════════════════════════════════════════════════

@router.post(
    "/cart/items",
    summary="添加购物车",
)
async def customer_add_to_cart(
    body: CartAddRequest,
    current_user: dict = Depends(get_current_user),
):
    """添加商品到购物车。

    需要 Authorization: Bearer <jwt_token>。

    同一商品重复添加会合并数量。

    Raises:
        401: Token 缺失/无效/过期
        404: 商品不存在或已下架
        400: 库存不足
    """
    user_id = current_user["user_id"]

    # 校验商品存在且在上架
    product = fetch_one(
        "SELECT id, name, price, stock FROM products WHERE id = %s AND status = 'active'",
        (body.product_id,),
    )
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="商品不存在或已下架",
        )

    if product["stock"] < body.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"库存不足，当前剩余 {product['stock']}",
        )

    cart = _get_cart(user_id)

    # 检查是否已存在，存在则合并数量
    existing = next((i for i in cart if i["product_id"] == body.product_id), None)
    if existing:
        existing["quantity"] += body.quantity
    else:
        cart.append({"product_id": body.product_id, "quantity": body.quantity})

    _save_cart(user_id, cart)
    return {"message": "已添加到购物车"}


# ════════════════════════════════════════════════════════
# C9 — PUT /cart/items/{product_id}  修改数量
# ════════════════════════════════════════════════════════

@router.put(
    "/cart/items/{product_id}",
    summary="修改购物车商品数量",
)
async def customer_update_cart_item(
    product_id: int,
    body: CartUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    """修改购物车中某商品的数量。

    需要 Authorization: Bearer <jwt_token>。

    数量设为 0 时自动删除该条目（等同于 C10）。

    Raises:
        401: Token 缺失/无效/过期
        404: 购物车中不存在该商品
        400: 库存不足
    """
    user_id = current_user["user_id"]
    cart = _get_cart(user_id)

    item = next((i for i in cart if i["product_id"] == product_id), None)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="购物车中不存在该商品",
        )

    if body.quantity == 0:
        # 数量设为 0 → 删除
        cart = [i for i in cart if i["product_id"] != product_id]
        _save_cart(user_id, cart)
        return {"message": "商品已从购物车删除"}

    # 校验库存
    product = fetch_one(
        "SELECT stock FROM products WHERE id = %s",
        (product_id,),
    )
    if product and product["stock"] < body.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"库存不足，当前剩余 {product['stock']}",
        )

    item["quantity"] = body.quantity
    _save_cart(user_id, cart)
    return {"message": "购物车已更新"}


# ════════════════════════════════════════════════════════
# C10 — DELETE /cart/items/{product_id}  删除购物车项
# ════════════════════════════════════════════════════════

@router.delete(
    "/cart/items/{product_id}",
    summary="删除购物车商品",
)
async def customer_delete_cart_item(
    product_id: int,
    current_user: dict = Depends(get_current_user),
):
    """从购物车删除某商品。

    需要 Authorization: Bearer <jwt_token>。

    Raises:
        401: Token 缺失/无效/过期
        404: 购物车中不存在该商品
    """
    user_id = current_user["user_id"]
    cart = _get_cart(user_id)

    new_cart = [i for i in cart if i["product_id"] != product_id]
    if len(new_cart) == len(cart):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="购物车中不存在该商品",
        )

    _save_cart(user_id, new_cart)
    return {"message": "商品已从购物车删除"}


# ════════════════════════════════════════════════════════
# C11 — GET /cart  查看购物车
# ════════════════════════════════════════════════════════

@router.get(
    "/cart",
    summary="查看购物车",
)
async def customer_get_cart(
    current_user: dict = Depends(get_current_user),
):
    """查看当前用户的购物车，含商品信息 + 小计。

    需要 Authorization: Bearer <jwt_token>。

    Returns:
        items: 购物车条目列表（含商品名称/单价/小计）
        total_amount: 购物车总金额
    """
    user_id = current_user["user_id"]
    cart = _get_cart(user_id)

    if not cart:
        return {"items": [], "total_amount": 0.0}

    # 批量查询商品信息
    product_ids = [str(i["product_id"]) for i in cart]
    id_list_str = ",".join(product_ids)
    products = fetch_all(
        f"SELECT id, name, price FROM products WHERE id IN ({id_list_str})",
    )
    product_map = {p["id"]: p for p in products}

    items = []
    total_amount = 0.0
    for item in cart:
        pid = item["product_id"]
        product = product_map.get(pid)
        if not product:
            # 商品已被删除，跳过
            continue
        resp = _cart_item_to_response(item, product)
        items.append(resp)
        total_amount += resp["subtotal"]

    return {"items": items, "total_amount": round(total_amount, 2)}


# ━━━ 订单 ━━━

def _gen_order_no() -> str:
    """生成订单号 ORD + 时间戳 + 随机6位数字。"""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    suffix = "".join(random.choices(string.digits, k=6))
    return f"ORD{ts}{suffix}"


# ════════════════════════════════════════════════════════
# C12 — POST /orders  创建订单
# ════════════════════════════════════════════════════════

@router.post(
    "/orders",
    response_model=OrderResponse,
    summary="创建订单",
)
async def customer_create_order(
    body: CreateOrderRequest,
    current_user: dict = Depends(get_current_user),
):
    """从购物车创建订单。

    需要 Authorization: Bearer <jwt_token>。

    流程：校验购物车非空 → 校验库存 → 事务写入 orders + order_items →
          扣减库存 → 清空购物车。

    Raises:
        401: Token 缺失/无效/过期
        400: 购物车为空 或 库存不足
    """
    user_id = current_user["user_id"]
    cart = _get_cart(user_id)

    if not cart:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="购物车为空，无法创建订单",
        )

    # 批量查询商品信息
    product_ids = [str(i["product_id"]) for i in cart]
    id_list_str = ",".join(product_ids)
    products = fetch_all(
        f"SELECT id, name, price, stock FROM products WHERE id IN ({id_list_str})",
    )
    product_map = {p["id"]: p for p in products}

    # 校验所有商品存在且库存充足
    total_amount = 0.0
    order_items_data = []
    for item in cart:
        pid = item["product_id"]
        product = product_map.get(pid)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"商品 ID={pid} 不存在或已下架",
            )
        if product["stock"] < item["quantity"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"商品「{product['name']}」库存不足，当前剩余 {product['stock']}",
            )
        subtotal = float(product["price"]) * item["quantity"]
        total_amount += subtotal
        order_items_data.append({
            "product_id": pid,
            "product_name": product["name"],
            "product_price": float(product["price"]),
            "quantity": item["quantity"],
            "subtotal": subtotal,
        })

    # 事务：创建订单 + 明细 + 扣库存
    order_no = _gen_order_no()
    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO orders (user_id, order_no, total_amount, status, shipping_address)
               VALUES (%s, %s, %s, 'pending', %s)
               RETURNING id, order_no, total_amount, status, shipping_address, created_at, updated_at""",
            (user_id, order_no, round(total_amount, 2), body.address),
        )
        order_row = dict(cur.fetchone())
        order_id = order_row["id"]

        for oi in order_items_data:
            cur.execute(
                """INSERT INTO order_items (order_id, product_id, product_name, product_price, quantity, subtotal)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (order_id, oi["product_id"], oi["product_name"], oi["product_price"], oi["quantity"], oi["subtotal"]),
            )
            cur.execute(
                "UPDATE products SET stock = stock - %s WHERE id = %s",
                (oi["quantity"], oi["product_id"]),
            )

    # 成功后清空购物车
    _save_cart(user_id, [])

    # 失效涉及商品的缓存（库存已变）
    for oi in order_items_data:
        invalidate_product_cache(oi["product_id"])
    invalidate_product_cache()

    # 查询明细
    items = fetch_all(
        "SELECT product_id, product_name, product_price, quantity, subtotal FROM order_items WHERE order_id = %s",
        (order_id,),
    )
    order_row["items"] = [dict(i) for i in items]
    return order_row


# ════════════════════════════════════════════════════════
# C13 — POST /orders/{order_id}/pay  模拟支付
# ════════════════════════════════════════════════════════

@router.post(
    "/orders/{order_id}/pay",
    summary="模拟支付",
)
async def customer_pay_order(
    order_id: int,
    current_user: dict = Depends(get_current_user),
):
    """模拟支付订单。

    需要 Authorization: Bearer <jwt_token>。

    仅 status='pending' 的订单可支付，支付后状态变为 'paid'。

    Raises:
        401: Token 缺失/无效/过期
        404: 订单不存在
        403: 订单不属于当前用户
        400: 订单状态不是 pending
    """
    user_id = current_user["user_id"]

    order = fetch_one(
        "SELECT id, user_id, status FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    if order["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权操作此订单")
    if order["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前订单状态为 '{order['status']}'，不可支付",
        )

    with get_cursor() as cur:
        cur.execute(
            "UPDATE orders SET status = 'paid', updated_at = NOW() WHERE id = %s",
            (order_id,),
        )

    return {"message": "支付成功"}


# ════════════════════════════════════════════════════════
# C14 — POST /orders/{order_id}/cancel  取消订单
# ════════════════════════════════════════════════════════

@router.post(
    "/orders/{order_id}/cancel",
    summary="取消订单",
)
async def customer_cancel_order(
    order_id: int,
    current_user: dict = Depends(get_current_user),
):
    """取消订单。

    需要 Authorization: Bearer <jwt_token>。

    仅 status='pending' 的订单可取消。取消后恢复库存。

    Raises:
        401: Token 缺失/无效/过期
        404: 订单不存在
        403: 订单不属于当前用户
        400: 订单状态不是 pending
    """
    user_id = current_user["user_id"]

    order = fetch_one(
        "SELECT id, user_id, status FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    if order["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权操作此订单")
    if order["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前订单状态为 '{order['status']}'，不可取消",
        )

    # 事务：恢复库存 + 更新订单状态
    with get_cursor() as cur:
        cur.execute(
            "SELECT product_id, quantity FROM order_items WHERE order_id = %s",
            (order_id,),
        )
        items = cur.fetchall()
        for item in items:
            cur.execute(
                "UPDATE products SET stock = stock + %s WHERE id = %s",
                (item["quantity"], item["product_id"]),
            )
            invalidate_product_cache(item["product_id"])
        cur.execute(
            "UPDATE orders SET status = 'cancelled', updated_at = NOW() WHERE id = %s",
            (order_id,),
        )
    invalidate_product_cache()

    return {"message": "订单已取消"}


# ════════════════════════════════════════════════════════
# C15 — GET /orders  订单列表
# ════════════════════════════════════════════════════════

@router.get(
    "/orders",
    summary="订单列表",
)
async def customer_list_orders(
    status_filter: str = Query(None, alias="status", description="按状态筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=50, description="每页数量"),
    current_user: dict = Depends(get_current_user),
):
    """查看当前用户的订单列表（含明细）。

    需要 Authorization: Bearer <jwt_token>。

    Args:
        status:  可选，按状态筛选（pending/paid/cancelled/shipped/completed）
        page:    页码
        page_size: 每页数量

    Returns:
        分页的订单列表，每个订单含 items
    """
    user_id = current_user["user_id"]

    where = ["user_id = %s"]
    params: list = [user_id]

    if status_filter:
        where.append("status = %s")
        params.append(status_filter)

    where_sql = " WHERE " + " AND ".join(where)

    # 总数
    count_row = fetch_one(f"SELECT COUNT(*) AS cnt FROM orders {where_sql}", tuple(params))
    total = count_row["cnt"]

    # 查询订单
    offset = (page - 1) * page_size
    orders = fetch_all(
        f"SELECT id, order_no, total_amount, status, shipping_address, created_at, updated_at "
        f"FROM orders {where_sql} ORDER BY created_at DESC LIMIT %s OFFSET %s",
        tuple(params) + (page_size, offset),
    )

    # 批量加载 order_items
    order_ids = [o["id"] for o in orders]
    result = []
    if order_ids:
        id_list = ",".join(str(oid) for oid in order_ids)
        all_items = fetch_all(
            f"SELECT order_id, product_id, product_name, product_price, quantity, subtotal "
            f"FROM order_items WHERE order_id IN ({id_list})",
        )
        items_by_order: dict[int, list] = {}
        for item in all_items:
            items_by_order.setdefault(item["order_id"], []).append(dict(item))

        for o in orders:
            d = dict(o)
            d["items"] = items_by_order.get(o["id"], [])
            result.append(d)
    else:
        for o in orders:
            d = dict(o)
            d["items"] = []
            result.append(d)

    return {
        "code": 0,
        "data": result,
        "page": page,
        "size": page_size,
        "total": total,
        "message": "success",
    }


# ════════════════════════════════════════════════════════
# C16 — GET /orders/{order_id}  订单详情
# ════════════════════════════════════════════════════════

@router.get(
    "/orders/{order_id}",
    response_model=OrderDetailResponse,
    summary="订单详情",
)
async def customer_get_order(
    order_id: int,
    current_user: dict = Depends(get_current_user),
):
    """获取订单详情（含所有明细）。

    需要 Authorization: Bearer <jwt_token>。

    Raises:
        401: Token 缺失/无效/过期
        404: 订单不存在
        403: 订单不属于当前用户
    """
    user_id = current_user["user_id"]

    order = fetch_one(
        "SELECT id, user_id, order_no, total_amount, status, shipping_address, created_at, updated_at "
        "FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    if order["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看此订单")

    items = fetch_all(
        "SELECT product_id, product_name, product_price, quantity, subtotal "
        "FROM order_items WHERE order_id = %s",
        (order_id,),
    )

    result = dict(order)
    result["items"] = [dict(i) for i in items]
    return result

# ━━━ 物流 ━━━

# ════════════════════════════════════════════════════════
# C17 — GET /logistics?order_id=  查询物流
# ════════════════════════════════════════════════════════

@router.get(
    "/logistics",
    response_model=LogisticsResponse,
    summary="查询物流",
)
async def customer_get_logistics(
    order_id: int = Query(..., description="订单ID"),
    current_user: dict = Depends(get_current_user),
):
    """查询订单的物流信息。

    需要 Authorization: Bearer <jwt_token>。

    Raises:
        401: Token 缺失/无效/过期
        404: 订单不存在 或 暂无物流信息
        403: 订单不属于当前用户
    """
    user_id = current_user["user_id"]

    # 校验订单归属
    order = fetch_one(
        "SELECT id, user_id FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="订单不存在",
        )
    if order["user_id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权查看此物流信息",
        )

    # 查询物流
    log = fetch_one(
        """SELECT id, order_id, carrier, tracking_no, status,
                  estimated_delivery, nodes, created_at
           FROM logistics WHERE order_id = %s""",
        (order_id,),
    )
    if not log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="该订单暂无物流信息",
        )

    result = dict(log)
    # nodes 字段为 JSONB，psycopg2 已自动解析为 Python 对象
    return result


# ━━━ 售后 ━━━

# ════════════════════════════════════════════════════════
# C18 — POST /after-sales  申请售后
# ════════════════════════════════════════════════════════

@router.post(
    "/after-sales",
    summary="申请售后",
)
async def customer_create_after_sale(
    body: AfterSaleRequest,
    current_user: dict = Depends(get_current_user),
):
    """申请售后（退款/退货）。

    需要 Authorization: Bearer <jwt_token>。

    仅已支付/已发货/已完成状态的订单可申请售后。
    同一订单 + 同一售后类型不可重复申请（已驳回除外）。

    Raises:
        401: Token 缺失/无效/过期
        404: 订单不存在
        403: 订单不属于当前用户
        400: 订单状态不允许售后 / 售后类型无效 / 已有同类型售后申请
    """
    user_id = current_user["user_id"]

    # 校验售后类型
    if body.type not in ("refund", "return"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="售后类型无效，仅支持 refund / return",
        )

    # 校验订单
    order = fetch_one(
        "SELECT id, user_id, status, total_amount FROM orders WHERE id = %s",
        (body.order_id,),
    )
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="订单不存在",
        )
    if order["user_id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权操作此订单",
        )

    # 仅已支付/已发货/已完成的订单可申请售后
    if order["status"] not in ("paid", "shipped", "completed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"当前订单状态为 '{order['status']}'，不可申请售后",
        )

    # 防重复（同一订单+同一类型，排除已驳回的记录）
    existing = fetch_one(
        """SELECT id FROM after_sales
           WHERE order_id = %s AND user_id = %s AND type = %s AND status != 'rejected'""",
        (body.order_id, user_id, body.type),
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该订单已有同类型售后申请正在处理中",
        )

    # 退款金额 = 订单总额
    refund_amount = float(order["total_amount"])

    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO after_sales (order_id, user_id, type, reason, status, refund_amount)
               VALUES (%s, %s, %s, %s, 'pending', %s)
               RETURNING id""",
            (body.order_id, user_id, body.type, body.reason, refund_amount),
        )
        row = cur.fetchone()

    return {"message": "售后申请已提交", "after_sale_id": row["id"]}


# ════════════════════════════════════════════════════════
# C19 — GET /after-sales  查询售后
# ════════════════════════════════════════════════════════

@router.get(
    "/after-sales",
    summary="查询售后",
)
async def customer_list_after_sales(
    order_id: int = Query(None, description="按订单ID筛选"),
    current_user: dict = Depends(get_current_user),
):
    """查询当前用户的售后记录。

    需要 Authorization: Bearer <jwt_token>。

    Args:
        order_id: 可选，按订单 ID 筛选售后记录

    Returns:
        data: 售后记录列表（按创建时间降序）
    """
    user_id = current_user["user_id"]

    where = ["user_id = %s"]
    params: list = [user_id]

    if order_id:
        where.append("order_id = %s")
        params.append(order_id)

    where_sql = " WHERE " + " AND ".join(where)

    rows = fetch_all(
        f"""SELECT id, order_id, type, reason, status, refund_amount, created_at
            FROM after_sales {where_sql}
            ORDER BY created_at DESC""",
        tuple(params),
    )

    return {"data": [dict(r) for r in rows]}


"""
内部接口 — 写操作（Agent Service 调用）
----------------------------
供 Agent Service 通过内部 Token 调用，绕过 C 端 JWT 鉴权。

端点清单:
  8  GET  /internal/admin/orders             管理员查看全部订单
  9  POST /internal/orders                   创建订单
  10 POST /internal/orders/{id}/pay          支付订单
  11 POST /internal/orders/{id}/cancel       取消订单
"""

import random
import string
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from auth import verify_internal_token
from database import fetch_all, fetch_one, get_cursor
from middleware import reset_rate_limiters
from cache import invalidate_product_cache

router = APIRouter()


# ━━━ 请求体模型 ━━━

class InternalOrderItem(BaseModel):
    """内部创建订单时的商品条目"""
    product_id: int
    quantity: int


class InternalCreateOrderRequest(BaseModel):
    """内部创建订单请求体"""
    user_id: int
    address: str
    items: list[InternalOrderItem]


class InternalPayOrderRequest(BaseModel):
    """内部支付订单请求体（可选 user_id 做归属校验）"""
    user_id: int | None = None


class InternalCancelOrderRequest(BaseModel):
    """内部取消订单请求体（可选 user_id 做归属校验）"""
    user_id: int | None = None


# ━━━ 工具函数 ━━━

def _gen_order_no() -> str:
    """生成订单号 ORD + 时间戳 + 随机6位数字。"""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    suffix = "".join(random.choices(string.digits, k=6))
    return f"ORD{ts}{suffix}"


# ━━━ 测试/管理工具 ━━━

@router.post("/admin/reset-rate-limit", summary="[测试] 重置限流器状态")
async def reset_rate_limit(
    _: bool = Depends(verify_internal_token),
):
    """清空全局限流器令牌桶 —— 仅用于测试环境。"""
    reset_rate_limiters()
    return {"status": "ok", "message": "限流器已重置"}


@router.get("/admin/orders", summary="管理员查看全部订单")
async def admin_list_orders(
    status_filter: str = Query(None, alias="status", description="按状态筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    _: bool = Depends(verify_internal_token),
):
    """管理员查看全部订单（供 Agent Service 内部调用）。

    支持状态筛选 + 分页，返回含用户信息 + 订单明细。
    B 端对应接口: GET /api/shop/admin/orders（JWT 鉴权）。
    """
    where = ""
    params: list = []

    if status_filter:
        where = " WHERE o.status = %s"
        params.append(status_filter)

    # 计数
    count_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM orders o{where}",
        tuple(params) if params else None,
    )
    total = count_row["cnt"] if count_row else 0

    # 分页
    offset = (page - 1) * page_size
    params.extend([page_size, offset])

    rows = fetch_all(
        f"""SELECT o.id, o.order_no, o.total_amount, o.status,
                   o.shipping_address, o.created_at, o.updated_at,
                   o.user_id, u.username, u.email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            {where}
            ORDER BY o.created_at DESC
            LIMIT %s OFFSET %s""",
        tuple(params),
    )

    data: list[dict] = []
    for row in rows:
        items = fetch_all(
            """SELECT product_id, product_name, product_price, quantity, subtotal
               FROM order_items WHERE order_id = %s""",
            (row["id"],),
        )
        data.append({
            "id": row["id"],
            "order_no": row["order_no"],
            "total_amount": float(row["total_amount"]),
            "status": row["status"],
            "shipping_address": row["shipping_address"],
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
            "items": [dict(it) for it in items],
            "user": {
                "user_id": row["user_id"],
                "username": row["username"],
                "email": row["email"],
            },
        })

    return {
        "data": data,
        "page": page,
        "size": page_size,
        "total": total,
    }


# ════════════════════════════════════════════════════════
# #9 — POST /internal/orders  创建订单
# ════════════════════════════════════════════════════════

@router.post("/orders", summary="[内部] 创建订单", status_code=201)
async def create_order(
    body: InternalCreateOrderRequest,
    _: bool = Depends(verify_internal_token),
):
    """内部接口：为指定用户创建订单。

    与 C 端 C12 的区别：
    - 不依赖内存购物车，接收显式的 items 列表
    - user_id 通过请求体传入（不依赖 JWT）
    - 不清空购物车

    Args:
        body.user_id:  目标用户 ID
        body.address:  收货地址
        body.items:    商品列表 [{product_id, quantity}, ...]

    Raises:
        400: items 为空 或 库存不足 或 商品不存在
        404: 用户不存在
    """
    if not body.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="商品列表为空，无法创建订单",
        )

    # 校验用户存在
    user = fetch_one("SELECT id FROM users WHERE id = %s", (body.user_id,))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"用户 ID={body.user_id} 不存在",
        )

    # 批量查询商品信息
    product_ids = list({item.product_id for item in body.items})
    id_list_str = ",".join(str(pid) for pid in product_ids)
    products = fetch_all(
        f"SELECT id, name, price, stock FROM products WHERE id IN ({id_list_str})",
    )
    product_map = {p["id"]: p for p in products}

    # 校验库存 & 计算金额
    total_amount = 0.0
    order_items_data = []
    for item in body.items:
        product = product_map.get(item.product_id)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"商品 ID={item.product_id} 不存在或已下架",
            )
        if product["stock"] < item.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"商品「{product['name']}」库存不足，当前剩余 {product['stock']}",
            )
        subtotal = float(product["price"]) * item.quantity
        total_amount += subtotal
        order_items_data.append({
            "product_id": item.product_id,
            "product_name": product["name"],
            "product_price": float(product["price"]),
            "quantity": item.quantity,
            "subtotal": subtotal,
        })

    # 事务：创建订单 + 明细 + 扣库存
    order_no = _gen_order_no()
    with get_cursor() as cur:
        cur.execute(
            """INSERT INTO orders (user_id, order_no, total_amount, status, shipping_address)
               VALUES (%s, %s, %s, 'pending', %s)
               RETURNING id, order_no, total_amount, status, shipping_address, created_at, updated_at""",
            (body.user_id, order_no, round(total_amount, 2), body.address),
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

    # 失效涉及商品的缓存（库存已变）
    for oi in order_items_data:
        invalidate_product_cache(oi["product_id"])
    invalidate_product_cache()

    order_row["items"] = order_items_data
    return order_row


# ════════════════════════════════════════════════════════
# #10 — POST /internal/orders/{order_id}/pay  支付订单
# ════════════════════════════════════════════════════════

@router.post("/orders/{order_id}/pay", summary="[内部] 支付订单")
async def pay_order(
    order_id: int,
    body: InternalPayOrderRequest = InternalPayOrderRequest(),
    _: bool = Depends(verify_internal_token),
):
    """内部接口：支付指定订单。

    与 C 端 C13 的区别：
    - 通过内部 Token 鉴权
    - 可选传 user_id 做归属校验；不传则跳过归属校验

    Raises:
        404: 订单不存在
        403: 订单不属于指定用户（仅当 user_id 有值时校验）
        400: 订单状态不是 pending
    """
    order = fetch_one(
        "SELECT id, user_id, status FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    if body.user_id is not None and order["user_id"] != body.user_id:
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

    return {"message": "支付成功", "order_id": order_id}


# ════════════════════════════════════════════════════════
# #11 — POST /internal/orders/{order_id}/cancel  取消订单
# ════════════════════════════════════════════════════════

@router.post("/orders/{order_id}/cancel", summary="[内部] 取消订单")
async def cancel_order(
    order_id: int,
    body: InternalCancelOrderRequest = InternalCancelOrderRequest(),
    _: bool = Depends(verify_internal_token),
):
    """内部接口：取消指定订单并恢复库存。

    与 C 端 C14 的区别：
    - 通过内部 Token 鉴权
    - 可选传 user_id 做归属校验；不传则跳过归属校验

    Raises:
        404: 订单不存在
        403: 订单不属于指定用户（仅当 user_id 有值时校验）
        400: 订单状态不是 pending
    """
    order = fetch_one(
        "SELECT id, user_id, status FROM orders WHERE id = %s",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    if body.user_id is not None and order["user_id"] != body.user_id:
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

    return {"message": "订单已取消", "order_id": order_id}

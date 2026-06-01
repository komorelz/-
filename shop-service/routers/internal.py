"""
shop-service 内部 API 路由（MVP 核心交付）
-----------------------------------------
7 个只读端点，供 AI 客服 Agent 通过 ShopInternalClient 调用。
所有端点需要 X-Internal-Token 认证。

端点清单:
  1  GET /internal/users/{user_id}         查询用户信息
  2  GET /internal/orders                  查询用户订单列表（?user_id=）
  3  GET /internal/orders/{order_id}       查询订单详情（含 items）
  4  GET /internal/logistics               查询物流信息（?order_id=）
  5  GET /internal/after-sales             查询售后记录（?user_id=）
  6  GET /internal/products/search         商品模糊搜索（?keyword=）
  7  GET /internal/products/{product_id}   查询商品详情
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from auth import verify_internal_token
from database import fetch_all, fetch_one, get_cursor
from models import (
    AfterSaleResponse,
    LogisticsNode,
    LogisticsResponse,
    OrderDetailResponse,
    OrderItemResponse,
    OrderResponse,
    ProductResponse,
    UserResponse,
)

router = APIRouter()

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 1. GET /internal/users/{user_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="查询用户信息",
)
async def get_user(
    user_id: int,
    _: bool = Depends(verify_internal_token),
):
    """通过用户 ID 查询用户基本信息（不含密码哈希）。"""
    row = fetch_one(
        "SELECT id, username, email, phone, address, role FROM users WHERE id = %s",
        (user_id,),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return row


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 2. GET /internal/orders?user_id=
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/orders",
    response_model=list[OrderResponse],
    summary="查询用户订单列表",
)
async def list_orders(
    user_id: int = Query(..., description="用户 ID（必填）"),
    _: bool = Depends(verify_internal_token),
):
    """按 user_id 查询该用户的所有订单，按创建时间倒序排列（不加载 items）。"""
    rows = fetch_all(
        """SELECT id, order_no, total_amount, status, shipping_address,
                  created_at, updated_at
           FROM orders
           WHERE user_id = %s
           ORDER BY created_at DESC""",
        (user_id,),
    )
    # 列表接口不返回 items
    return [dict(r) for r in rows]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 2b. GET /internal/orders/by-no?order_no=
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/orders/by-no",
    response_model=OrderResponse,
    summary="按订单编号查询订单基本信息",
)
async def get_order_by_no(
    order_no: str = Query(..., min_length=1, description="订单编号（如 ORD20260601001）"),
    _: bool = Depends(verify_internal_token),
):
    """通过 order_no 字段查询订单（不含 items）。"""
    row = fetch_one(
        """SELECT id, order_no, total_amount, status, shipping_address,
                  created_at, updated_at
           FROM orders WHERE order_no = %s""",
        (order_no,),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    return row


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 3. GET /internal/orders/{order_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/orders/{order_id}",
    response_model=OrderDetailResponse,
    summary="查询订单详情",
)
async def get_order_detail(
    order_id: int,
    _: bool = Depends(verify_internal_token),
):
    """查询订单详情，包含完整的 order_items 子数组。"""
    order = fetch_one(
        """SELECT id, order_no, total_amount, status, shipping_address,
                  created_at, updated_at
           FROM orders WHERE id = %s""",
        (order_id,),
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    items = fetch_all(
        """SELECT product_id, product_name, product_price, quantity, subtotal
           FROM order_items WHERE order_id = %s""",
        (order_id,),
    )
    order["items"] = [dict(it) for it in items]
    return order


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 4. GET /internal/logistics?order_id=
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/logistics",
    response_model=LogisticsResponse,
    summary="查询物流信息",
)
async def get_logistics(
    order_id: int = Query(..., description="订单 ID（必填）"),
    _: bool = Depends(verify_internal_token),
):
    """通过 order_id 查询物流记录，包含 JSONB nodes 物流轨迹。"""
    row = fetch_one(
        """SELECT id, order_id, carrier, tracking_no, status,
                  estimated_delivery, nodes, created_at
           FROM logistics WHERE order_id = %s""",
        (order_id,),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到物流信息")
    # JSONB nodes 可能已经是 list
    return row


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 5. GET /internal/after-sales?user_id=
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/after-sales",
    response_model=list[AfterSaleResponse],
    summary="查询用户售后记录",
)
async def list_after_sales(
    user_id: int = Query(..., description="用户 ID（必填）"),
    _: bool = Depends(verify_internal_token),
):
    """按 user_id 查询该用户的所有售后记录，按创建时间倒序排列。"""
    rows = fetch_all(
        """SELECT id, order_id, type, reason, status, refund_amount, created_at
           FROM after_sales
           WHERE user_id = %s
           ORDER BY created_at DESC""",
        (user_id,),
    )
    return [dict(r) for r in rows]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 6. GET /internal/products/search?keyword=
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/products/search",
    response_model=list[ProductResponse],
    summary="商品模糊搜索",
)
async def search_products(
    keyword: str = Query(..., min_length=1, description="搜索关键词（必填）"),
    _: bool = Depends(verify_internal_token),
):
    """按关键词搜索 active 商品（name 或 description ILIKE 匹配）。"""
    param = f"%{keyword}%"
    rows = fetch_all(
        """SELECT id, name, description, category, price, stock, image_url, status
           FROM products
           WHERE status = 'active'
             AND (name ILIKE %s OR description ILIKE %s)
           ORDER BY price DESC""",
        (param, param),
    )
    return [dict(r) for r in rows]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 7. GET /internal/products/{product_id}
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@router.get(
    "/products/{product_id}",
    response_model=ProductResponse,
    summary="查询商品详情",
)
async def get_product(
    product_id: int,
    _: bool = Depends(verify_internal_token),
):
    """通过商品 ID 查询商品详情。"""
    row = fetch_one(
        """SELECT id, name, description, category, price, stock, image_url, status
           FROM products WHERE id = %s""",
        (product_id,),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="商品不存在")
    return row

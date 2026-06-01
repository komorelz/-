"""
shop-service Pydantic 数据模型
-----------------------------
一次性定义全部模型：MVP 使用的响应模型 + 未来扩展的请求/响应模型。
未来扩展时此文件零修改。
"""

import re
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, field_validator


# ============================================
# 通用包装
# ============================================

class ApiResponse(BaseModel):
    """统一 API 响应包装"""
    code: int = 0
    data: Any = None
    message: str = "success"


class PaginatedResponse(BaseModel):
    """分页响应包装"""
    code: int = 0
    data: list[Any] = []
    page: int = 1
    size: int = 20
    total: int = 0
    message: str = "success"


# ============================================
# 响应模型（MVP 全部使用 + 未来扩展继续用）
# ============================================

class UserResponse(BaseModel):
    """用户信息响应"""
    id: int
    username: str
    email: str
    phone: str | None = None
    address: str | None = None
    role: str | None = None


class ProductResponse(BaseModel):
    """商品信息响应"""
    id: int
    name: str
    description: str | None = None
    category: str
    price: float
    stock: int
    image_url: str | None = None
    status: str


class OrderItemResponse(BaseModel):
    """订单明细响应"""
    product_id: int
    product_name: str
    product_price: float
    quantity: int
    subtotal: float


class OrderResponse(BaseModel):
    """订单列表响应（items 可选为空）"""
    id: int
    order_no: str
    total_amount: float
    status: str
    shipping_address: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
    items: list[OrderItemResponse] = []


class OrderDetailResponse(OrderResponse):
    """订单详情响应（items 强制加载）"""
    items: list[OrderItemResponse]


class LogisticsNode(BaseModel):
    """物流节点"""
    time: str
    status: str
    location: str


class LogisticsResponse(BaseModel):
    """物流信息响应"""
    id: int
    order_id: int
    carrier: str | None = None
    tracking_no: str | None = None
    status: str
    estimated_delivery: date | None = None
    nodes: list[LogisticsNode] = []
    created_at: datetime


class AfterSaleResponse(BaseModel):
    """售后记录响应"""
    id: int
    order_id: int
    type: str
    reason: str | None = None
    status: str
    refund_amount: float | None = None
    created_at: datetime


# C 端专属
class LoginResponse(BaseModel):
    """登录响应"""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class CategoryResponse(BaseModel):
    """分类响应"""
    id: int
    name: str
    parent_id: int | None = None
    children: list["CategoryResponse"] = []


class CartItemResponse(BaseModel):
    """购物车项响应"""
    product_id: int
    product_name: str
    price: float
    quantity: int
    subtotal: float


# ============================================
# 请求模型（未来扩展用，MVP 就定义好）
# ============================================

class RegisterRequest(BaseModel):
    """用户注册请求"""
    email: str
    password: str
    nickname: str | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", v):
            raise ValueError("邮箱格式不正确")
        return v


class LoginRequest(BaseModel):
    """用户登录请求"""
    email: str
    password: str


class UpdateAddressRequest(BaseModel):
    """更新收货地址请求"""
    address: str


class ChangePasswordRequest(BaseModel):
    """修改密码请求"""
    old_password: str
    new_password: str


class CartAddRequest(BaseModel):
    """添加购物车请求"""
    product_id: int
    quantity: int = 1


class CartUpdateRequest(BaseModel):
    """修改购物车数量请求"""
    quantity: int


class CreateOrderRequest(BaseModel):
    """创建订单请求"""
    address: str


class AfterSaleRequest(BaseModel):
    """申请售后请求"""
    order_id: int
    type: str
    reason: str | None = None


class CategoryCreateRequest(BaseModel):
    """创建分类请求"""
    name: str
    parent_id: int | None = None


class CategoryUpdateRequest(BaseModel):
    """更新分类请求"""
    name: str | None = None
    parent_id: int | None = None


class ProductCreateRequest(BaseModel):
    """创建商品请求"""
    name: str
    description: str | None = None
    price: float
    image_url: str | None = None
    stock: int
    category_id: int


class ProductUpdateRequest(BaseModel):
    """更新商品请求"""
    name: str | None = None
    description: str | None = None
    price: float | None = None
    image_url: str | None = None
    stock: int | None = None
    category_id: int | None = None


class ProductStatusRequest(BaseModel):
    """商品上下架请求"""
    status: str  # 'on_sale' | 'off_sale'


class AfterSaleAuditRequest(BaseModel):
    """售后审核请求"""
    action: str  # 'approve' | 'reject' | 'complete'

"""ShopInternalClient — shop-service 内部 API 客户端

封装对 shop-service 7 个内部 API 的 HTTP 调用。
用于替换 data/mock/ 的硬编码数据，使 AI Agent 从真实数据库获取数据。

用法:
    from tools.shop_client import get_shop_client

    client = get_shop_client()
    orders = client.list_orders(user_id=1)
"""

import os
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# ━━━ 配置（从环境变量读取，有合理默认值） ━━━

SHOP_SERVICE_BASE_URL = os.environ.get(
    "SHOP_SERVICE_BASE_URL", "http://localhost:8001"
)
SHOP_INTERNAL_TOKEN = os.environ.get(
    "SHOP_INTERNAL_TOKEN", "dev-internal-token-change-in-production"
)

# ━━━ ShopInternalClient ━━━


class ShopInternalClient:
    """shop-service 内部 API 客户端

    所有方法在失败时返回空结果（None / []），不抛异常，
    由上层工具函数决定如何格式化展示给用户。
    """

    def __init__(self, base_url: str = "", token: str = ""):
        self.base_url = base_url or SHOP_SERVICE_BASE_URL
        self.token = token or SHOP_INTERNAL_TOKEN
        self._headers = {"Authorization": f"Bearer {self.token}"}
        self._client: Optional[httpx.Client] = None

    @property
    def client(self) -> httpx.Client:
        """惰性创建 httpx 客户端（复用连接）。"""
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                headers=self._headers,
                timeout=10.0,
            )
        return self._client

    # ━━━ 1. 用户查询 ━━━

    def get_user(self, user_id: int) -> Optional[dict]:
        """查询用户信息。

        Returns:
            用户 dict 或 None（404 / 网络错误）
        """
        try:
            r = self.client.get(f"/internal/users/{user_id}")
            if r.status_code == 200:
                return r.json()
            logger.warning(f"get_user({user_id}): HTTP {r.status_code}")
            return None
        except Exception as e:
            logger.error(f"get_user({user_id}) 失败: {e}")
            return None

    # ━━━ 2. 订单列表 ━━━

    def list_orders(self, user_id: int) -> list[dict]:
        """查询用户的所有订单。

        Returns:
            订单列表（按创建时间倒序），失败返回 []
        """
        try:
            r = self.client.get("/internal/orders", params={"user_id": user_id})
            if r.status_code == 200:
                return r.json()
            logger.warning(f"list_orders({user_id}): HTTP {r.status_code}")
            return []
        except Exception as e:
            logger.error(f"list_orders({user_id}) 失败: {e}")
            return []

    # ━━━ 2b. 按订单编号查询 ━━━

    def get_order_by_order_no(self, order_no: str) -> Optional[dict]:
        """通过订单编号（order_no 字段）查询订单基本信息。

        Returns:
            订单 dict（含 id 字段）或 None
        """
        try:
            r = self.client.get("/internal/orders/by-no", params={"order_no": order_no})
            if r.status_code == 200:
                return r.json()
            logger.warning(f"get_order_by_order_no({order_no}): HTTP {r.status_code}")
            return None
        except Exception as e:
            logger.error(f"get_order_by_order_no({order_no}) 失败: {e}")
            return None

    # ━━━ 3. 订单详情 ━━━

    def get_order_detail(self, order_id: int) -> Optional[dict]:
        """查询订单详情（含 items）。

        Returns:
            订单 dict 或 None
        """
        try:
            r = self.client.get(f"/internal/orders/{order_id}")
            if r.status_code == 200:
                return r.json()
            logger.warning(f"get_order_detail({order_id}): HTTP {r.status_code}")
            return None
        except Exception as e:
            logger.error(f"get_order_detail({order_id}) 失败: {e}")
            return None

    # ━━━ 4. 物流查询 ━━━

    def get_logistics(self, order_id: int) -> Optional[dict]:
        """通过订单 ID 查询物流信息。

        Returns:
            物流 dict 或 None
        """
        try:
            r = self.client.get("/internal/logistics", params={"order_id": order_id})
            if r.status_code == 200:
                return r.json()
            logger.warning(f"get_logistics({order_id}): HTTP {r.status_code}")
            return None
        except Exception as e:
            logger.error(f"get_logistics({order_id}) 失败: {e}")
            return None

    # ━━━ 5. 售后列表 ━━━

    def list_after_sales(self, user_id: int) -> list[dict]:
        """查询用户的所有售后记录。

        Returns:
            售后列表（按创建时间倒序），失败返回 []
        """
        try:
            r = self.client.get("/internal/after-sales", params={"user_id": user_id})
            if r.status_code == 200:
                return r.json()
            logger.warning(f"list_after_sales({user_id}): HTTP {r.status_code}")
            return []
        except Exception as e:
            logger.error(f"list_after_sales({user_id}) 失败: {e}")
            return []

    # ━━━ 6. 商品搜索 ━━━

    def search_products(self, keyword: str) -> list[dict]:
        """按关键词搜索 active 商品。

        Returns:
            商品列表，失败返回 []
        """
        try:
            r = self.client.get("/internal/products/search", params={"keyword": keyword})
            if r.status_code == 200:
                return r.json()
            logger.warning(f"search_products({keyword}): HTTP {r.status_code}")
            return []
        except Exception as e:
            logger.error(f"search_products({keyword}) 失败: {e}")
            return []

    # ━━━ 7. 商品详情 ━━━

    def get_product(self, product_id: int) -> Optional[dict]:
        """查询商品详情。

        Returns:
            商品 dict 或 None
        """
        try:
            r = self.client.get(f"/internal/products/{product_id}")
            if r.status_code == 200:
                return r.json()
            logger.warning(f"get_product({product_id}): HTTP {r.status_code}")
            return None
        except Exception as e:
            logger.error(f"get_product({product_id}) 失败: {e}")
            return None


# ━━━ 全局单例 ━━━

_shop_client: Optional[ShopInternalClient] = None


def get_shop_client() -> ShopInternalClient:
    """获取 ShopInternalClient 全局单例。"""
    global _shop_client
    if _shop_client is None:
        _shop_client = ShopInternalClient()
    return _shop_client

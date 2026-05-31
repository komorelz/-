"""Tools 模块 —— Agent 可调用的工具集

工具是函数 + Tool 对象的分离模式。
"""

from .base import Tool, ToolParameter
from .faq_search import search_faq, search_faq_tool
from .adapters import to_langchain_tool

# 多智能体工具
from .order_tools import (
    query_order, query_order_tool,
    list_orders, list_orders_tool,
)
from .logistics_tools import (
    track_logistics, track_logistics_tool,
)
from .after_sale_tools import (
    query_after_sale, query_after_sale_tool,
    list_after_sales, list_after_sales_tool,
)

__all__ = [
    "Tool",
    "ToolParameter",
    "search_faq",
    "search_faq_tool",
    "to_langchain_tool",
    # 订单工具
    "query_order",
    "query_order_tool",
    "list_orders",
    "list_orders_tool",
    # 物流工具
    "track_logistics",
    "track_logistics_tool",
    # 售后工具
    "query_after_sale",
    "query_after_sale_tool",
    "list_after_sales",
    "list_after_sales_tool",
]

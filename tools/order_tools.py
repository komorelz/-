"""订单查询工具

封装 Mock 数据层的订单查询功能，供 Agent 调用。
"""

from data.mock import get_order_by_id, get_orders_by_user
from .base import Tool, ToolParameter


def query_order(order_id: str, user_id: str = "") -> str:
    """查询订单状态和详情

    Args:
        order_id: 订单号，如 "12345"
        user_id: 用户 ID（用于数据隔离）

    Returns:
        格式化后的订单信息
    """
    order = get_order_by_id(order_id, user_id)
    if not order:
        return f"未找到订单 **{order_id}**，请确认订单号是否正确。"

    items_str = "\n".join(
        f"  - {item['name']} × {item['quantity']}  ¥{item['price']}"
        for item in order.get("items", [])
    )

    status_map = {
        "pending": "待付款",
        "processing": "处理中",
        "shipped": "已发货",
        "delivered": "已送达",
        "cancelled": "已取消",
    }
    status = status_map.get(order.get("status", ""), order.get("status", ""))

    lines = [
        f"📦 **订单 {order_id}**",
        f"  状态：{status}",
        f"  总金额：¥{order.get('total', 0)}",
        f"  创建时间：{order.get('created_at', '')}",
        f"  商品明细：\n{items_str}",
    ]

    tracking_id = order.get("tracking_id")
    if tracking_id:
        lines.append(f"  快递单号：{tracking_id}")

    return "\n".join(lines)


def list_orders(user_id: str = "") -> str:
    """查询用户的所有订单列表

    Args:
        user_id: 用户 ID（用于数据隔离）

    Returns:
        格式化后的订单列表
    """
    orders = get_orders_by_user(user_id)
    if not orders:
        return "您目前没有订单记录。"

    status_map = {
        "pending": "待付款",
        "processing": "处理中",
        "shipped": "已发货",
        "delivered": "已送达",
        "cancelled": "已取消",
    }

    lines = [f"您共有 {len(orders)} 个订单：\n"]
    for o in orders:
        status = status_map.get(o.get("status", ""), o.get("status", ""))
        items_short = ", ".join(
            f"{item['name']}×{item['quantity']}" for item in o.get("items", [])[:2]
        )
        lines.append(f"  #{o['order_id']}  {items_short}  ¥{o['total']}  [{status}]")

    return "\n".join(lines)


query_order_tool = Tool(
    name="query_order",
    description="根据订单号查询订单的详细信息，包括商品、金额、状态、物流单号等",
    func=query_order,
    parameters=[
        ToolParameter(name="order_id", type="string", description="订单号，如 '12345'"),
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用）"),
    ],
)

list_orders_tool = Tool(
    name="list_orders",
    description="查询当前用户的所有订单列表",
    func=list_orders,
    parameters=[
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用）"),
    ],
)

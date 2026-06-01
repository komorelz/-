"""物流跟踪工具

通过 ShopInternalClient 调用 shop-service 内部 API 获取真实物流数据。
"""

from .shop_client import get_shop_client
from .base import Tool, ToolParameter


def track_logistics(order_id: str, user_id: str = "") -> str:
    """查询订单物流信息

    Args:
        order_id: 订单 ID（数据库主键），如 "4"
        user_id: 用户 ID（数据隔离用）

    Returns:
        格式化后的物流跟踪信息
    """
    client = get_shop_client()
    try:
        oid = int(order_id)
    except ValueError:
        return f"订单号 **{order_id}** 格式不正确，请输入数字 ID。"

    record = client.get_logistics(oid)
    if not record:
        return f"未找到订单 **{order_id}** 的物流信息，请确认订单号是否正确或该订单尚未发货。"

    status_map = {
        "pending": "待发货",
        "shipped": "已发货",
        "in_transit": "运输中",
        "delivered": "已签收",
    }
    status = status_map.get(record.get("status", ""), record.get("status", ""))
    carrier = record.get("carrier", "") or "未知"
    tracking_no = record.get("tracking_no", "") or "暂无"
    estimated = record.get("estimated_delivery", "")

    lines = [
        f"🚚 **物流跟踪 — 订单 #{order_id}**",
        f"  快递公司：{carrier}",
        f"  快递单号：{tracking_no}",
        f"  当前状态：{status}",
    ]
    if estimated:
        lines.append(f"  预计送达：{estimated}")

    nodes = record.get("nodes", [])
    if nodes:
        lines.append(f"\n  物流轨迹（共 {len(nodes)} 条）：")
        for n in nodes:
            lines.append(f"    [{n.get('time', '')}] {n.get('location', '')} — {n.get('status', '')}")

    return "\n".join(lines)


track_logistics_tool = Tool(
    name="track_logistics",
    description="根据订单ID查询物流跟踪信息，包括快递公司、运单号、当前状态、预计送达时间和物流轨迹",
    func=track_logistics,
    parameters=[
        ToolParameter(name="order_id", type="string", description="订单ID（数字），如 '4'"),
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用）"),
    ],
)

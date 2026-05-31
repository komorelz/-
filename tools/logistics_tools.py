"""物流跟踪工具

封装 Mock 数据层的物流查询功能，供 Agent 调用。
"""

from data.mock import get_logistics_by_tracking
from .base import Tool, ToolParameter


def track_logistics(tracking_id: str, user_id: str = "") -> str:
    """查询快递物流信息

    Args:
        tracking_id: 快递单号，如 "SF1234"
        user_id: 用户 ID（用于数据隔离）

    Returns:
        格式化后的物流跟踪信息
    """
    record = get_logistics_by_tracking(tracking_id, user_id)
    if not record:
        return f"未找到快递单号 **{tracking_id}** 的物流信息，请确认单号是否正确。"

    status_map = {
        "pending": "待发货",
        "processing": "揽收中",
        "in_transit": "运输中",
        "delivered": "已签收",
    }
    status = status_map.get(record.get("status", ""), record.get("status", ""))
    carrier = record.get("carrier", "")
    estimated = record.get("estimated_delivery", "")

    lines = [
        f"🚚 **快递跟踪 - {tracking_id}**",
        f"  快递公司：{carrier}",
        f"  当前状态：{status}",
    ]
    if estimated:
        lines.append(f"  预计送达：{estimated}")

    updates = record.get("updates", [])
    if updates:
        lines.append(f"\n  物流轨迹（共 {len(updates)} 条）：")
        for u in updates:
            lines.append(f"    [{u['time']}] {u['location']} — {u['event']}")

    return "\n".join(lines)


track_logistics_tool = Tool(
    name="track_logistics",
    description="根据快递单号查询物流跟踪信息，包括快递公司、当前状态、预计送达时间和物流轨迹",
    func=track_logistics,
    parameters=[
        ToolParameter(name="tracking_id", type="string", description="快递单号，如 'SF1234'"),
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用）"),
    ],
)

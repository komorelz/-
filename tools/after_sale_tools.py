"""售后/退款工具

通过 ShopInternalClient 调用 shop-service 内部 API 获取真实售后数据。
"""

from .shop_client import get_shop_client
from .base import Tool, ToolParameter


def query_after_sale(request_id: str, user_id: str = "") -> str:
    """查询售后申请的状态和详情

    Args:
        request_id: 售后申请 ID（数据库主键），如 "1"
        user_id: 用户 ID（用于数据隔离）

    Returns:
        格式化后的售后信息
    """
    client = get_shop_client()
    try:
        rid = int(request_id)
    except ValueError:
        return f"售后单号 **{request_id}** 格式不正确，请输入数字 ID。"

    try:
        uid = int(user_id) if user_id else 1
    except ValueError:
        uid = 1

    # 从用户售后列表中查找匹配的记录
    records = client.list_after_sales(uid)
    record = None
    for r in records:
        if r.get("id") == rid:
            record = r
            break

    if not record:
        return f"未找到售后单 **{request_id}**，请确认单号是否正确。"

    type_map = {"return": "退货", "refund": "退款", "exchange": "换货"}
    status_map = {
        "pending": "待审核",
        "approved": "已通过",
        "rejected": "已拒绝",
        "completed": "已完成",
    }

    req_type = type_map.get(record.get("type", ""), record.get("type", ""))
    status = status_map.get(record.get("status", ""), record.get("status", ""))
    refund = record.get("refund_amount") or 0

    lines = [
        f"📋 **售后申请 #{request_id}**",
        f"  类型：{req_type}",
        f"  原因：{record.get('reason', '') or '未填写'}",
        f"  状态：{status}",
        f"  关联订单：#{record.get('order_id', '')}",
    ]

    if refund > 0:
        lines.append(f"  退款金额：¥{refund}")

    created = record.get("created_at", "")
    if created:
        lines.append(f"  申请时间：{created}")

    return "\n".join(lines)


def list_after_sales(user_id: str = "") -> str:
    """查询用户的所有售后申请列表

    Args:
        user_id: 用户 ID（用于数据隔离），如 "1"

    Returns:
        格式化后的售后列表
    """
    client = get_shop_client()
    try:
        uid = int(user_id) if user_id else 1
    except ValueError:
        uid = 1

    records = client.list_after_sales(uid)
    if not records:
        return "您目前没有售后申请记录。"

    type_map = {"return": "退货", "refund": "退款", "exchange": "换货"}
    status_map = {
        "pending": "待审核",
        "approved": "已通过",
        "rejected": "已拒绝",
        "completed": "已完成",
    }

    lines = [f"您共有 {len(records)} 条售后记录：\n"]
    for r in records:
        rtype = type_map.get(r.get("type", ""), r.get("type", ""))
        rstatus = status_map.get(r.get("status", ""), r.get("status", ""))
        lines.append(f"  #{r['id']}  {rtype} — 订单 #{r['order_id']}  [{rstatus}]")

    return "\n".join(lines)


query_after_sale_tool = Tool(
    name="query_after_sale",
    description="根据售后申请ID查询售后/退款/退货的详细信息和处理进度",
    func=query_after_sale,
    parameters=[
        ToolParameter(name="request_id", type="string", description="售后申请ID（数字），如 '1'"),
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用），如 '1'"),
    ],
)

list_after_sales_tool = Tool(
    name="list_after_sales",
    description="查询当前用户的所有售后申请列表，包括退货、退款、换货记录",
    func=list_after_sales,
    parameters=[
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用），如 '1'"),
    ],
)

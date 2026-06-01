"""订单查询工具

通过 ShopInternalClient 调用 shop-service 内部 API 获取真实订单数据。
"""

from .shop_client import get_shop_client
from .base import Tool, ToolParameter


def query_order(order_id: str, user_id: str = "") -> str:
    """查询订单状态和详情

    支持两种输入格式：
    - 数字 ID（数据库主键），如 "1"
    - 订单编号（order_no），如 "ORD20260601001"

    Args:
        order_id: 订单 ID 或订单编号
        user_id: 用户 ID（用于数据隔离）

    Returns:
        格式化后的订单信息
    """
    client = get_shop_client()
    order = None
    display_id = order_id

    # 尝试识别输入格式
    is_numeric = order_id.strip().isdigit()
    is_order_no = order_id.strip().upper().startswith("ORD")

    if is_numeric:
        # 数字 → 直接按数据库 ID 查询
        try:
            oid = int(order_id)
        except ValueError:
            return f"订单号 **{order_id}** 格式不正确，请输入数字 ID 或 ORD 开头的订单编号。"
        order = client.get_order_detail(oid)
        if not order:
            return f"未找到订单 **#{order_id}**，请确认订单号是否正确。"
    elif is_order_no:
        # ORD 格式 → 先按 order_no 查询获取基础信息
        basic = client.get_order_by_order_no(order_id.strip().upper())
        if not basic:
            return f"未找到订单编号为 **{order_id}** 的订单，请确认订单号是否正确。"
        # 再通过数据库 ID 获取完整详情（包含商品明细）
        oid = basic.get("id")
        if oid is None:
            return f"系统异常：订单 **{order_id}** 数据不完整，请联系客服。"
        order = client.get_order_detail(oid)
        if not order:
            return f"未找到订单 **{order_id}** 的详细信息，请联系客服。"
        display_id = str(oid)
    else:
        return f"订单号 **{order_id}** 格式无法识别。请提供数字 ID（如 1、2、3）或以 ORD 开头的订单编号（如 ORD20260601001）。"

    # 提取数据并格式化（两种路径统一走这里）
    items = order.get("items", [])
    items_str = "\n".join(
        f"  💎 {item.get('product_name', item.get('name', ''))} × {item.get('quantity', 0)}  ¥{item.get('product_price', item.get('price', 0))}"
        for item in items
    ) if items else "  （无商品明细）"

    status_map = {
        "pending": "⏳ 待付款",
        "paid": "✅ 已支付",
        "shipped": "📦 已发货",
        "completed": "✔️ 已完成",
        "cancelled": "❌ 已取消",
    }
    status = status_map.get(order.get("status", ""), f"❓ {order.get('status', '')}")

    lines = [
        f"📦 **订单详情 #**",
        f"",
        f"  🔢 系统 ID：#{display_id}",
        f"  📋 订单编号：{order.get('order_no', '')}",
        f"  📊 当前状态：{status}",
        f"  💰 订单金额：¥{order.get('total_amount', 0):.2f}",
        f"  📅 创建时间：{order.get('created_at', '')}",
        f"  📍 收货地址：{order.get('shipping_address', '') or '未填写'}",
        f"",
        f"  🛒 商品明细：",
        f"{items_str}",
    ]

    return "\n".join(lines)


def list_orders(user_id: str = "") -> str:
    """查询用户的所有订单列表

    Args:
        user_id: 用户 ID（用于数据隔离），如 "1"

    Returns:
        格式化后的订单列表（卡片式）
    """
    client = get_shop_client()
    try:
        uid = int(user_id) if user_id else 1
    except ValueError:
        uid = 1

    orders = client.list_orders(uid)
    if not orders:
        return "您目前没有订单记录。"

    status_icons = {
        "pending": "⏳ 待付款",
        "paid": "✅ 已支付",
        "shipped": "📦 已发货",
        "completed": "✔️ 已完成",
        "cancelled": "❌ 已取消",
    }

    lines = [f"📋 **您的订单列表（共 {len(orders)} 个）**", ""]

    for i, o in enumerate(orders):
        status = status_icons.get(o.get("status", ""), f"❓ {o.get('status', '')}")
        items = o.get("items", [])
        items_display = ", ".join(
            f"{item.get('product_name', '')}×{item.get('quantity', 0)}"
            for item in items[:3]
        ) if items else "无明细"
        if len(items) > 3:
            items_display += f" 等{len(items)}件"

        line = (
            f"**{i+1}.** 🆔 订单 #{o['id']}\n"
            f"    📋 编号：`{o.get('order_no', '')}`\n"
            f"    🛒 商品：{items_display}\n"
            f"    💰 金额：**¥{o.get('total_amount', 0):.2f}**\n"
            f"    📊 状态：{status}"
        )
        lines.append(line)
        lines.append("")  # 间隔空行

    lines.append("💡 如需查看某个订单的详细信息，请告诉我订单编号（如 ORD...）或序号（如第1个）。")

    return "\n".join(lines)


query_order_tool = Tool(
    name="query_order",
    description="根据订单ID或订单编号查询订单的详细信息，包括商品、金额、状态、收货地址等。支持数字ID（如'1'）或ORD开头的订单编号（如'ORD20260601001'）",
    func=query_order,
    parameters=[
        ToolParameter(name="order_id", type="string", description="订单ID（数字，如'1'）或订单编号（ORD开头，如'ORD20260601001'）"),
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用），如 '1'"),
    ],
)

list_orders_tool = Tool(
    name="list_orders",
    description="查询当前用户的所有订单列表",
    func=list_orders,
    parameters=[
        ToolParameter(name="user_id", type="string", description="用户ID（数据隔离用），如 '1'"),
    ],
)

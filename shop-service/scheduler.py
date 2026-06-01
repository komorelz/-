"""
定时任务模块 — APScheduler 巡检过期订单
"""

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import settings
from database import fetch_all, get_cursor

logger = logging.getLogger("Scheduler")

_scheduler: BackgroundScheduler | None = None


# ═══════════════════════════════════════════════════
# 任务：自动取消超时未支付订单
# ═══════════════════════════════════════════════════

def cancel_expired_pending_orders():
    """巡检并取消超过阈值的待支付订单。

    状态为 pending 且 created_at 超过 ORDER_AUTO_CANCEL_MINUTES
    分钟仍未支付的订单将被自动取消，同时恢复商品库存。
    """
    cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=settings.ORDER_AUTO_CANCEL_MINUTES
    )

    # 查询过期待支付订单
    expired = fetch_all(
        "SELECT id, order_no FROM orders WHERE status = 'pending' AND created_at < %s",
        (cutoff,),
    )

    if not expired:
        return

    logger.info("发现 %d 笔过期待支付订单，开始自动取消", len(expired))

    for order in expired:
        try:
            with get_cursor() as cur:
                # 恢复库存
                cur.execute(
                    """UPDATE products p
                       SET stock = p.stock + oi.quantity
                       FROM order_items oi
                       WHERE oi.order_id = %s AND oi.product_id = p.id""",
                    (order["id"],),
                )

                # 更新订单状态
                cur.execute(
                    "UPDATE orders SET status = 'cancelled', updated_at = NOW() WHERE id = %s",
                    (order["id"],),
                )

            logger.info("自动取消过期订单 %s", order["order_no"])

        except Exception as exc:
            logger.error("取消失败 %s: %s", order.get("order_no"), exc)


# ═══════════════════════════════════════════════════
# 调度器生命周期
# ═══════════════════════════════════════════════════

def init_scheduler():
    """启动 APScheduler 后台调度器。"""
    global _scheduler
    _scheduler = BackgroundScheduler()

    _scheduler.add_job(
        cancel_expired_pending_orders,
        trigger=IntervalTrigger(minutes=5),
        id="cancel_expired_orders",
        name="每 5 分钟自动取消过期待支付订单",
        replace_existing=True,
        misfire_grace_time=60,  # 错过 60 秒内仍可补救
    )

    _scheduler.start()
    logger.info("APScheduler 已启动")


def shutdown_scheduler():
    """关闭 APScheduler 调度器。"""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("APScheduler 已关闭")

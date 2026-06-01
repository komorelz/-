"""
shop-service 数据库连接模块
-----------------------------
psycopg2 ThreadedConnectionPool + get_cursor 上下文管理器。
MVP 只保留最简实现：连接池初始化、获取/释放游标、事务管理。
"""

from contextlib import contextmanager
from typing import Generator

import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor

from config import settings

# 全局连接池（在 lifespan 中初始化）
_pool: pool.ThreadedConnectionPool | None = None


def init_pool() -> None:
    """初始化数据库连接池。在 FastAPI lifespan startup 中调用。"""
    global _pool
    if _pool is not None:
        return
    _pool = pool.ThreadedConnectionPool(
        minconn=settings.DB_POOL_MIN,
        maxconn=settings.DB_POOL_MAX,
        dsn=settings.database_url,
    )


def close_pool() -> None:
    """关闭数据库连接池。在 FastAPI lifespan shutdown 中调用。"""
    global _pool
    if _pool is not None:
        _pool.closeall()
        _pool = None


@contextmanager
def get_cursor() -> Generator[RealDictCursor, None, None]:
    """获取数据库游标的上下文管理器。

    用法:
        with get_cursor() as cur:
            cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            row = cur.fetchone()

    自动处理：提交/回滚/归还连接到池。
    """
    if _pool is None:
        raise RuntimeError("数据库连接池未初始化，请先调用 init_pool()")

    conn = _pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def fetch_one(query: str, params: tuple | None = None) -> dict | None:
    """便捷方法：执行查询并返回单行（dict 或 None）。"""
    with get_cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return dict(row) if row else None


def fetch_all(query: str, params: tuple | None = None) -> list[dict]:
    """便捷方法：执行查询并返回所有行（list[dict]）。"""
    with get_cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]

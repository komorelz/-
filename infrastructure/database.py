"""数据库连接管理

支持 PostgreSQL（生产）和 SQLite（开发）两种后端。
后端通过 CONVERSATION_DB_URL 环境变量自动检测：
  - postgresql://... → PostgreSQL（生产）
  - 其他值或无 → SQLite（开发）

PostgreSQL 驱动使用 psycopg (3.x)，
与 langgraph-checkpoint-postgres 共享同一驱动。
"""

import os
import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ─── 后端检测 ─────────────────────────────────────────────


def get_backend() -> str:
    """检测当前使用的数据库后端

    Returns:
        "postgres" 或 "sqlite"
    """
    db_url = os.getenv("CONVERSATION_DB_URL", "")
    if db_url.startswith("postgresql://"):
        return "postgres"
    return "sqlite"


# ─── SQLite 后端 ──────────────────────────────────────────


def _get_sqlite_connection():
    """创建 SQLite 连接"""
    import sqlite3

    db_path = os.getenv("CONVERSATION_DB_PATH", "./data/conversations.db")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ─── PostgreSQL 后端 ──────────────────────────────────────


def _get_postgres_connection():
    """创建 PostgreSQL 连接（psycopg 3.x）

    使用 dict_row 工厂使行支持字典访问（与 sqlite3.Row 兼容）。
    """
    import psycopg
    from psycopg.rows import dict_row

    db_url = os.getenv("CONVERSATION_DB_URL", "")
    conn = psycopg.connect(db_url, row_factory=dict_row)
    return conn


# ─── SQL 占位符适配 ─────────────────────────────────────


def _adapt_sql(sql: str) -> str:
    """将 SQLite 风格的 SQL 转换为 PostgreSQL 兼容的 SQL

    SQLite 用 ? 作为占位符，PostgreSQL 用 %s。
    同时处理 datetime('now') → CURRENT_TIMESTAMP。

    Args:
        sql: SQLite 风格的 SQL 语句

    Returns:
        适配后的 SQL 语句
    """
    backend = get_backend()
    if backend == "postgres":
        sql = sql.replace("?", "%s")
        # datetime('now') 是 SQLite 特有的，PostgreSQL 用 NOW() / CURRENT_TIMESTAMP
        # 但我们在 DDL 中已改用 CURRENT_TIMESTAMP，所以不需要替换
    return sql


def to_metadata_value(metadata: Optional[dict]) -> Any:
    """将 metadata dict 转为后端可接受的值

    - PostgreSQL JSONB：使用 psycopg.types.json.Jsonb 包装
    - SQLite TEXT：序列化为 JSON 字符串

    Args:
        metadata: metadata dict 或 None

    Returns:
        适合传给 execute() 的 metadata 值
    """
    backend = get_backend()
    if backend == "postgres":
        from psycopg.types.json import Jsonb
        return Jsonb(metadata or {})
    # SQLite
    return json.dumps(metadata or {}, ensure_ascii=False) if metadata else "{}"


def execute(conn, sql: str, params: Any = None) -> Any:
    """统一执行 SQL（自动适配后端占位符）

    用法与 conn.execute() 相同，但自动处理 ?→%s 转换。
    返回 cursor 对象，可调用 .fetchone() / .fetchall()。

    Args:
        conn: 数据库连接（sqlite3 或 psycopg）
        sql: SQL 语句（SQLite 风格，带 ? 占位符）
        params: 参数元组或字典

    Returns:
        cursor 对象
    """
    adapted_sql = _adapt_sql(sql)
    if params is None:
        return conn.execute(adapted_sql)
    return conn.execute(adapted_sql, params)


def executescript(conn, sql: str):
    """统一执行多语句 SQL 脚本

    SQLite 用 executescript()，PostgreSQL 按 ';' 拆分逐条执行。

    Args:
        conn: 数据库连接
        sql: 多语句 SQL 脚本
    """
    backend = get_backend()
    if backend == "postgres":
        # 按 ; 拆分，逐条执行
        statements = [s.strip() for s in sql.split(";") if s.strip()]
        for stmt in statements:
            adapted = _adapt_sql(stmt)
            conn.execute(adapted)
    else:
        conn.executescript(sql)


# ─── 公开接口 ─────────────────────────────────────────────


def get_connection():
    """获取数据库连接

    根据 CONVERSATION_DB_URL 自动选择后端。

    Returns:
        sqlite3.Connection 或 psycopg.Connection
    """
    backend = get_backend()
    if backend == "postgres":
        conn = _get_postgres_connection()
        logger.info("使用 PostgreSQL 后端")
        return conn

    conn = _get_sqlite_connection()
    logger.debug("使用 SQLite 后端")
    return conn


def get_db():
    """获取数据库连接的上下文管理器（供 with 语句使用）

    Usage:
        with get_db() as conn:
            execute(conn, "SELECT ...", (param,))
    """
    backend = get_backend()

    class _DBContext:
        def __enter__(self2):
            self2.conn = get_connection()
            return self2.conn

        def __exit__(self2, exc_type, exc_val, exc_tb):
            try:
                if exc_type is None:
                    self2.conn.commit()
                else:
                    self2.conn.rollback()
            finally:
                if backend == "postgres":
                    # psycopg 连接使用 .close()
                    self2.conn.close()
                else:
                    # sqlite3 连接也使用 .close()
                    self2.conn.close()

    return _DBContext()

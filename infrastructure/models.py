"""数据模型定义

表结构设计与建表逻辑。
支持 SQLite（开发）和 PostgreSQL（生产）两种后端。

Schema 版本：
  v2 — 2026-05 升级：role 加入 'tool'，content 改为可空
"""

import logging
from .database import get_backend, get_connection, execute, executescript

logger = logging.getLogger(__name__)


# ─── SQLite DDL ────────────────────────────────────────────

SQLITE_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS conversations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id  TEXT NOT NULL UNIQUE,
    user_id          TEXT NOT NULL,
    title            TEXT DEFAULT '',
    status           TEXT DEFAULT 'active',
    created_at       TEXT DEFAULT (CURRENT_TIMESTAMP),
    updated_at       TEXT DEFAULT (CURRENT_TIMESTAMP)
);

CREATE TABLE IF NOT EXISTS messages (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id  TEXT NOT NULL,
    role             TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system', 'tool')),
    content          TEXT,
    turn_number      INTEGER NOT NULL,
    metadata         TEXT DEFAULT '{}',
    created_at       TEXT DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
);
"""

SQLITE_CREATE_TABLES_V1 = """
CREATE TABLE IF NOT EXISTS conversations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id  TEXT NOT NULL UNIQUE,
    user_id          TEXT NOT NULL,
    title            TEXT DEFAULT '',
    status           TEXT DEFAULT 'active',
    created_at       TEXT DEFAULT (CURRENT_TIMESTAMP),
    updated_at       TEXT DEFAULT (CURRENT_TIMESTAMP)
);

CREATE TABLE IF NOT EXISTS messages (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id  TEXT NOT NULL,
    role             TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content          TEXT NOT NULL,
    turn_number      INTEGER NOT NULL,
    metadata         TEXT DEFAULT '{}',
    created_at       TEXT DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
);
"""


# ─── PostgreSQL DDL ────────────────────────────────────────

POSTGRES_CREATE_TABLES = """
CREATE TABLE IF NOT EXISTS conversations (
    id               SERIAL PRIMARY KEY,
    conversation_id  VARCHAR(36) NOT NULL UNIQUE,
    user_id          VARCHAR(128) NOT NULL,
    title            TEXT DEFAULT '',
    status           VARCHAR(16) DEFAULT 'active',
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id               SERIAL PRIMARY KEY,
    conversation_id  VARCHAR(36) NOT NULL,
    role             VARCHAR(16) NOT NULL CHECK(role IN ('user', 'assistant', 'system', 'tool')),
    content          TEXT,
    turn_number      INTEGER NOT NULL,
    metadata         JSONB DEFAULT '{}',
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
);
"""


# ─── Schema 检测与迁移（仅 SQLite） ───────────────────────


def _detect_sqlite_schema_version(conn) -> int:
    """检测 SQLite 中 messages 表的 schema 版本

    Returns:
        1 = v1（旧版，不含 tool 角色）
        2 = v2（新版，含 tool 角色）
        0 = 表不存在
    """
    try:
        row = execute(
            conn,
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='messages'",
        ).fetchone()
        if not row:
            return 0
        sql = row["sql"] if isinstance(row, dict) else row[0]
        if "role IN ('user', 'assistant', 'system', 'tool')" in sql:
            return 2
        return 1
    except Exception:
        return 0


def _migrate_sqlite_v1_to_v2(conn):
    """将 SQLite v1 schema 升级到 v2"""
    logger.info("检测到 v1 schema，迁移到 v2...")
    execute(conn, """
        ALTER TABLE messages RENAME TO messages_old;
    """)
    execute(conn, """
        CREATE TABLE messages (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id  TEXT NOT NULL,
            role             TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system', 'tool')),
            content          TEXT,
            turn_number      INTEGER NOT NULL,
            metadata         TEXT DEFAULT '{}',
            created_at       TEXT DEFAULT (CURRENT_TIMESTAMP),
            FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
        );
    """)
    execute(conn, """
        INSERT INTO messages (id, conversation_id, role, content, turn_number, metadata, created_at)
        SELECT id, conversation_id, role, content, turn_number, metadata, created_at
        FROM messages_old;
    """)
    execute(conn, "DROP TABLE messages_old;")
    logger.info("v1 → v2 迁移完成")


# ─── 公开入口 ─────────────────────────────────────────────


def init_db():
    """初始化数据库，自动建表

    - 根据后端选择对应的 DDL
    - SQLite 额外处理 v1→v2 schema 迁移
    """
    backend = get_backend()
    conn = get_connection()

    try:
        if backend == "postgres":
            # PostgreSQL：直接建表，无需迁移
            executescript(conn, POSTGRES_CREATE_TABLES)
            conn.commit()
            logger.info("PostgreSQL 表已创建/确认")
        else:
            # SQLite：检测版本，必要时迁移
            version = _detect_sqlite_schema_version(conn)
            if version == 2:
                logger.info("SQLite schema v2 已就绪")
                return
            if version == 1:
                _migrate_sqlite_v1_to_v2(conn)
                conn.commit()
                return
            # version == 0: 表不存在，直接建 v2
            executescript(conn, SQLITE_CREATE_TABLES)
            conn.commit()
            logger.info("SQLite v2 表已创建")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        raise
    finally:
        conn.close()

"""会话管理模块

ConversationManager 封装了会话 CRUD 和上下文窗口截取。
不涉及 LLM 调用和 prompt 模板。
"""

import json
import uuid
import logging
from datetime import datetime
from typing import Optional

from infrastructure.database import get_backend, get_connection, execute, to_metadata_value
from infrastructure.models import init_db

logger = logging.getLogger(__name__)


def _to_str(v):
    """将 datetime 或其他对象转为字符串（兼容 PostgreSQL vs SQLite）"""
    if isinstance(v, datetime):
        return v.isoformat()
    return str(v) if v is not None else ""


class ConversationManager:
    """会话管理器

    负责会话的持久化存储和 LLM 上下文构建。
    构造函数中自动建表。
    """

    def __init__(self, max_context_turns: int = 10):
        self.max_context_turns = max_context_turns
        init_db()

    def create(self, user_id: str, conversation_id: Optional[str] = None) -> str:
        """新建会话

        Args:
            user_id: 用户标识
            conversation_id: 可选。若提供则使用此 ID，否则自动生成 UUID。
                          用于 LangGraph checkpointer 的 thread_id 与业务会话 ID 保持一致。

        Returns:
            会话的 conversation_id
        """
        if not conversation_id:
            conversation_id = str(uuid.uuid4())
        conn = get_connection()
        try:
            execute(
                conn,
                "INSERT INTO conversations (conversation_id, user_id) VALUES (?, ?)",
                (conversation_id, user_id),
            )
            conn.commit()
            logger.info(f"创建会话 {conversation_id} (用户 {user_id})")
            return conversation_id
        finally:
            conn.close()

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> int:
        """追加消息，自动计算 turn_number

        规则：
        - role='user' 时 turn_number + 1（开启新轮次）
        - role='assistant'/'tool'/'system' 时复用当前 turn_number

        支持 role='tool'（LangGraph ToolMessage 同步用）。

        Args:
            conversation_id: 会话 ID
            role: 角色（user / assistant / system / tool）
            content: 消息内容（可为 None，用于 tool_calls 的 assistant 消息）
            metadata: 附加元数据（如 tool_calls、tool_call_id、agent 来源）

        Returns:
            新增消息的 turn_number
        """
        conn = get_connection()
        try:
            row = execute(
                conn,
                "SELECT COALESCE(MAX(turn_number), 0) as max_turn FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            current_max = row["max_turn"] if row else 0

            if role == "user":
                turn_number = current_max + 1
            else:
                turn_number = current_max  # assistant/tool/system 复用当前值

            meta_value = to_metadata_value(metadata)
            execute(
                conn,
                "INSERT INTO messages (conversation_id, role, content, turn_number, metadata) VALUES (?, ?, ?, ?, ?)",
                (conversation_id, role, content, turn_number, meta_value),
            )
            conn.commit()
            return turn_number
        finally:
            conn.close()

    def get_context(self, conversation_id: str) -> list[dict]:
        """获取最近 N 轮的对话上下文

        按时间正序返回（最旧的在前面），供 LLM prompt 使用。

        Args:
            conversation_id: 会话 ID

        Returns:
            消息列表 [{role, content}, ...]
        """
        conn = get_connection()
        try:
            rows = execute(
                conn,
                """
                SELECT role, content FROM messages
                WHERE conversation_id = ?
                AND turn_number > (
                    SELECT COALESCE(MAX(turn_number), 0) - ? FROM messages
                    WHERE conversation_id = ?
                )
                ORDER BY id ASC
                """,
                (conversation_id, self.max_context_turns, conversation_id),
            ).fetchall()
            return [{"role": r["role"], "content": r["content"]} for r in rows]
        finally:
            conn.close()

    def get_history(self, conversation_id: str) -> list[dict]:
        """获取完整会话历史，不受轮数限制

        返回结构化消息（含 metadata），供前端展示和 LangGraph state 恢复。

        Args:
            conversation_id: 会话 ID

        Returns:
            所有消息 [{role, content, turn_number, metadata, created_at}, ...]
        """
        conn = get_connection()
        try:
            rows = execute(
                conn,
                """
                SELECT role, content, turn_number, created_at, metadata
                FROM messages WHERE conversation_id = ?
                ORDER BY id ASC
                """,
                (conversation_id,),
            ).fetchall()
            results = []
            for r in rows:
                item = {
                    "role": r["role"],
                    "content": r["content"],
                    "turn_number": r["turn_number"],
                    "created_at": _to_str(r["created_at"]),
                }
                meta_raw = r["metadata"]
                if isinstance(meta_raw, str):
                    # SQLite：metadata 是 JSON 字符串
                    if meta_raw and meta_raw != "{}":
                        try:
                            parsed = json.loads(meta_raw)
                            if parsed:
                                item["metadata"] = parsed
                        except json.JSONDecodeError:
                            pass
                elif isinstance(meta_raw, dict):
                    # PostgreSQL：metadata 已经是 Python dict
                    if meta_raw:
                        item["metadata"] = meta_raw
                results.append(item)
            return results
        finally:
            conn.close()

    def list_conversations(self, user_id: str) -> list[dict]:
        """列出用户的所有会话

        Args:
            user_id: 用户标识

        Returns:
            会话列表
        """
        conn = get_connection()
        try:
            rows = execute(
                conn,
                """
                SELECT conversation_id, title, status, created_at, updated_at
                FROM conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [
                {
                    "conversation_id": r["conversation_id"],
                    "title": r["title"],
                    "status": r["status"],
                    "created_at": _to_str(r["created_at"]),
                    "updated_at": _to_str(r["updated_at"]),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def close(self, conversation_id: str):
        """关闭会话"""
        conn = get_connection()
        try:
            execute(
                conn,
                "UPDATE conversations SET status = 'closed', updated_at = CURRENT_TIMESTAMP WHERE conversation_id = ?",
                (conversation_id,),
            )
            conn.commit()
        finally:
            conn.close()

    def delete(self, conversation_id: str) -> bool:
        """永久删除会话及其所有消息

        Args:
            conversation_id: 要删除的会话 ID

        Returns:
            是否成功删除（False 表示会话不存在）
        """
        conn = get_connection()
        try:
            # 先删除消息（外键约束）
            execute(
                conn,
                "DELETE FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            )
            cursor = execute(
                conn,
                "DELETE FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            )
            conn.commit()
            deleted = cursor.rowcount > 0
            if deleted:
                logger.info(f"删除会话 {conversation_id}")
            else:
                logger.warning(f"会话 {conversation_id} 不存在，无法删除")
            return deleted
        finally:
            conn.close()

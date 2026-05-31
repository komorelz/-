-- 初始化 PostgreSQL + pgvector
-- 用于智能客服 Demo 的 FAQ 向量检索

-- 1. 注册 pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. FAQ 向量表
CREATE TABLE IF NOT EXISTS faq_embeddings (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    source_file TEXT NOT NULL,
    embedding   vector(1024) NOT NULL
);

-- 3. 会话表
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL DEFAULT 'default_user',
    title           TEXT,
    status          TEXT DEFAULT 'active',
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. 消息表
CREATE TABLE IF NOT EXISTS messages (
    id              SERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id),
    role            TEXT NOT NULL,
    content         TEXT,
    turn_number     INTEGER NOT NULL DEFAULT 1,
    metadata        TEXT DEFAULT '{}',
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_turn ON messages(conversation_id, turn_number);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id);

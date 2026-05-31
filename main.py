"""FastAPI 应用入口

项目中唯一做依赖装配的地方。
加载 .env，创建多智能体 Supervisor，注册路由（含 SSE 流式对话）。
"""

import os
import logging

from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()
logging.basicConfig(level=logging.INFO)

# ─── 依赖装配 ─────────────────────────────────────────────

from utils import ConversationManager
from utils.auth import AUTH_ENABLED, extract_user_id
from domain import SupervisorAgent
from infrastructure.database import get_backend
from apps.customer_service.routes import (
    CustomerServiceController,
    ChatRequest, ChatResponse,
    CreateConversationRequest, CreateConversationResponse,
    ConversationHistoryResponse, ConversationListResponse,
)

conversation_manager = ConversationManager()

# ── Checkpointer：根据后端选择 MemorySaver 或 PostgresSaver ──
from langgraph.checkpoint.memory import MemorySaver

backend = get_backend()
checkpointer = MemorySaver()  # 默认

if backend == "postgres":
    try:
        from infrastructure.async_postgres_saver import AsyncPostgresSaver
        import psycopg

        db_url = os.getenv("CONVERSATION_DB_URL", "")
        # setup() 含 CREATE INDEX CONCURRENTLY，需在事务外执行
        pg_conn = psycopg.connect(db_url, autocommit=True)
        pg_checkpointer = AsyncPostgresSaver(pg_conn)
        pg_checkpointer.setup()  # 建 checkpoint 系列表
        checkpointer = pg_checkpointer
        logging.info("使用 AsyncPostgresSaver（生产级 Checkpointer，支持 SSE 流式）")
    except Exception as e:
        logging.warning(f"PostgresSaver 初始化失败，回退到 MemorySaver: {e}")

agent = SupervisorAgent(
    conversation_manager=conversation_manager,
    checkpointer=checkpointer,
)
controller = CustomerServiceController(
    agent=agent,
    conversation_manager=conversation_manager,
)

# ─── FastAPI 应用 ─────────────────────────────────────────
app = FastAPI(
    title="智能客服 Agent 服务（多智能体）",
    description="基于 LangGraph Supervisor 模式的多智能体客服系统。"
    "Master Agent 意图路由 → 3 个 Sub-Agent（订单/物流/售后）+ FAQ 兜底",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── JWT 认证中间件 ──────────────────────────────────────


async def get_current_user_id(request: Request) -> str:
    """从 JWT Token 或请求体中提取 user_id"""
    if AUTH_ENABLED:
        auth_header = request.headers.get("Authorization", "")
        token_user_id = extract_user_id(auth_header)
        if token_user_id:
            return token_user_id
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing authentication token",
        )
    return ""


# ─── 智能客服路由 ─────────────────────────────────────────


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, raw_request: Request):
    """与智能客服对话（同步）

    内部使用 Supervisor 多智能体架构：
    Master Agent 分析意图 → 路由到子 Agent → 汇总回复。
    """
    # 如果启用 JWT，优先使用 Token 中的 user_id
    if AUTH_ENABLED and not request.user_id or request.user_id == "default_user":
        token_user_id = extract_user_id(
            raw_request.headers.get("Authorization", "")
        )
        if token_user_id:
            request.user_id = token_user_id

    return controller.chat(request)


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest, raw_request: Request):
    """与智能客服流式对话（SSE）

    通过 SSE 分阶段推送：
    - agent_routing: Master 路由到哪个子 Agent
    - tool_call: 工具调用
    - sub_agent_call: 子 Agent 执行结果
    - message: 最终回复
    - done: 完成
    """
    if AUTH_ENABLED and not request.user_id or request.user_id == "default_user":
        token_user_id = extract_user_id(
            raw_request.headers.get("Authorization", "")
        )
        if token_user_id:
            request.user_id = token_user_id

    return StreamingResponse(
        controller.chat_stream(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/conversations", response_model=CreateConversationResponse)
async def create_conversation(request: CreateConversationRequest):
    """创建新会话"""
    return controller.create_conversation(request)


@app.get("/conversations/{conversation_id}", response_model=ConversationHistoryResponse)
async def get_conversation_history(conversation_id: str):
    """获取会话历史"""
    return controller.get_conversation_history(conversation_id)


@app.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(user_id: str = Query(default="default_user")):
    """列出用户的会话列表"""
    return controller.list_conversations(user_id)


@app.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """删除指定会话及其消息"""
    return controller.delete_conversation(conversation_id)


# ─── 健康检查 ─────────────────────────────────────────────

@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "ok",
        "version": "3.0.0",
        "mode": "multi_agent",
        "auth": "enabled" if AUTH_ENABLED else "disabled",
    }


# ─── 挂载前端页面 ────────────────────────────────────────

frontend_dist = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.isdir(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")


# ─── 启动 ─────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    host = os.getenv("API_HOST", "0.0.0.0")
    port = int(os.getenv("API_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)

"""智能客服 API 路由

依赖 Agent 而非 retriever，提供对话和会话管理接口。
支持多智能体 Supervisor 模式 + SSE 流式输出。
"""

import json
import logging
from typing import AsyncGenerator, Optional

from fastapi import HTTPException
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field

from domain import SupervisorAgent, AgentResponse
from utils import ConversationManager
from tools import search_faq_tool

logger = logging.getLogger(__name__)


# ─── Pydantic 模型 ─────────────────────────────────────────────


class ChatRequest(BaseModel):
    """对话请求"""
    conversation_id: str = Field(default="", description="会话 ID，为空时自动创建")
    message: str = Field(..., description="用户消息", min_length=1)
    user_id: str = Field(default="default_user", description="用户标识")


class ChatResponse(BaseModel):
    """对话响应"""
    type: str = Field(..., description="响应类型: ask_user / final_answer")
    content: str = Field(..., description="响应内容")
    conversation_id: str = Field(..., description="会话 ID")


class CreateConversationRequest(BaseModel):
    """创建会话请求"""
    user_id: str = Field(..., description="用户标识", min_length=1)


class CreateConversationResponse(BaseModel):
    """创建会话响应"""
    conversation_id: str = Field(..., description="新会话 ID")


class MessageItem(BaseModel):
    """单条消息

    遵循 §8.5 字段定义：
    - content: Optional[str] —— AIMessage 调工具时为 None
    - metadata: Optional[dict] —— 内含 tool_calls / tool_call_id / agent
    """
    role: str
    content: Optional[str] = None
    turn_number: int
    created_at: str
    metadata: Optional[dict] = None


class ConversationHistoryResponse(BaseModel):
    """会话历史响应"""
    conversation_id: str
    messages: list[MessageItem]


class ConversationListItem(BaseModel):
    """会话列表条目"""
    conversation_id: str
    title: str
    status: str
    created_at: str
    updated_at: str


class ConversationListResponse(BaseModel):
    """会话列表响应"""
    conversations: list[ConversationListItem]


# ─── SSE 事件模型 ─────────────────────────────────────────


class SSEEvent(BaseModel):
    """SSE 事件"""
    event: str = Field(..., description="事件类型: agent_routing / tool_call / tool_result / message / error / done")
    data: dict = Field(default_factory=dict, description="事件数据")


# ─── 控制器 ─────────────────────────────────────────────────────


class CustomerServiceController:
    """智能客服控制器

    API 层只做三件事：接收参数 → 调用 Service → 格式化响应
    支持普通对话和多智能体 Supervisor 模式。
    """

    def __init__(
        self,
        agent: Optional[SupervisorAgent] = None,
        conversation_manager: Optional[ConversationManager] = None,
    ):
        self.agent = agent or SupervisorAgent()
        self.conversation_manager = conversation_manager or ConversationManager()
        self._graph = getattr(self.agent, "graph", None)

    def chat(self, request: ChatRequest) -> ChatResponse:
        """处理对话请求（同步）"""
        conversation_id = request.conversation_id

        # conversation_id 为空时自动创建新会话
        if not conversation_id:
            conversation_id = self.conversation_manager.create(request.user_id)
            logger.info(f"自动创建新会话: {conversation_id}")

        # 调用多智能体 Supervisor
        response: AgentResponse = self.agent.run(
            user_input=request.message,
            conversation_id=conversation_id,
            user_id=request.user_id,
        )

        return ChatResponse(
            type=response.type,
            content=response.content,
            conversation_id=response.conversation_id,
        )

    async def chat_stream(
        self, request: ChatRequest
    ) -> AsyncGenerator[str, None]:
        """SSE 流式对话

        通过 Server-Sent Events 分阶段推送状态：
        - agent_routing: Master 路由决策
        - sub_agent_call: Sub-Agent 开始执行
        - tool_call: 工具调用
        - tool_result: 工具结果
        - message: 最终回复逐字输出
        - done: 完成
        """
        if not self._graph:
            yield self._format_sse("error", {"message": "Streaming not available"})
            return

        conversation_id = request.conversation_id
        if not conversation_id:
            conversation_id = self.conversation_manager.create(request.user_id)
            yield self._format_sse("info", {
                "conversation_id": conversation_id,
                "message": "New conversation created",
            })

        config = {"configurable": {"thread_id": conversation_id}}
        user_id = request.user_id or "default_user"

        # 构建初始状态
        from langchain_core.messages import HumanMessage

        initial_state = {
            "messages": [HumanMessage(content=request.message)],
            "user_id": user_id,
            "step_count": 0,
            "max_steps": 5,
        }

        try:
            async for event_data in self._graph.astream(
                initial_state,
                config,
                stream_mode="updates",
            ):
                for node_name, update in event_data.items():
                    # 解析事件
                    messages = update.get("messages", [])
                    for msg in messages:
                        # 只处理 LLM 生成的响应（AIMessage），
                        # 跳过 HumanMessage / ToolMessage 等上下文消息，
                        # 否则子 Agent 的输入（如用户问题）会被当作回复流到前端
                        if not isinstance(msg, AIMessage):
                            continue
                        if hasattr(msg, "tool_calls") and msg.tool_calls:
                            for tc in msg.tool_calls:
                                yield self._format_sse("tool_call", {
                                    "agent": node_name,
                                    "tool": tc["name"],
                                    "args": tc.get("args", {}),
                                })
                        elif msg.content:
                            # 最终消息
                            text = msg.content
                            node_type = "sub_agent_call" if node_name != "supervisor" else "message"
                            yield self._format_sse(node_type, {
                                "agent": node_name,
                                "content": text,
                            })

                    # 路由事件
                    if node_name != "supervisor":
                        yield self._format_sse("agent_routing", {
                            "agent": node_name,
                            "status": "completed",
                        })

            # 同步到 messages 表
            try:
                final_state = self._graph.get_state(config)
                if final_state:
                    final_messages = final_state.values.get("messages", [])
                    from domain.customer_service.multi_agent import sync_new_messages
                    sync_new_messages(
                        self.conversation_manager,
                        conversation_id,
                        final_messages,
                    )
            except Exception as e:
                logger.warning(f"同步 SSE 消息失败: {e}")

            yield self._format_sse("done", {
                "conversation_id": conversation_id,
            })

        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            logger.error(f"SSE 流式处理失败: {e}\n{tb}")
            yield self._format_sse("error", {
                "message": f"处理请求时出现错误: {type(e).__name__}: {e}",
                "traceback": tb[-500:],
            })

    @staticmethod
    def _format_sse(event: str, data: dict) -> str:
        """格式化为 SSE 协议文本"""
        data_str = json.dumps(data, ensure_ascii=False)
        return f"event: {event}\ndata: {data_str}\n\n"

    def create_conversation(self, request: CreateConversationRequest) -> CreateConversationResponse:
        """创建新会话"""
        conversation_id = self.conversation_manager.create(request.user_id)
        return CreateConversationResponse(conversation_id=conversation_id)

    def get_conversation_history(self, conversation_id: str) -> ConversationHistoryResponse:
        """获取会话历史"""
        messages = self.conversation_manager.get_history(conversation_id)
        return ConversationHistoryResponse(
            conversation_id=conversation_id,
            messages=[
                MessageItem(
                    role=m["role"],
                    content=m.get("content"),
                    turn_number=m["turn_number"],
                    created_at=m["created_at"],
                    metadata=m.get("metadata"),
                )
                for m in messages
            ],
        )

    def list_conversations(self, user_id: str) -> ConversationListResponse:
        """列出用户会话"""
        conversations = self.conversation_manager.list_conversations(user_id)
        return ConversationListResponse(
            conversations=[
                ConversationListItem(**c) for c in conversations
            ],
        )

    def delete_conversation(self, conversation_id: str) -> dict:
        """删除指定会话

        Args:
            conversation_id: 要删除的会话 ID

        Returns:
            {"success": True}

        Raises:
            HTTPException 404: 会话不存在
        """
        deleted = self.conversation_manager.delete(conversation_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="会话不存在")
        return {"success": True}

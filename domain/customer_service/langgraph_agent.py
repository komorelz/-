"""LangGraph Agent 实现

将当前的 ReAct 文本解析 Agent 替换为 LangGraph StateGraph，
使用 LLM 原生 tool_calls 替代 Thought/Action 文本约定。

架构：
  START → agent → [有 tool_calls?] → tools → agent → ... → END

Phase 1 增强：
  - MemorySaver Checkpointer 实现会话持久化
  - Invoke 后自动将 checkpoint 新消息同步到 messages 表
  - 服务重启后从 messages 表恢复历史 state

设计原则：
  1. 消息即状态——所有交互历史存在 messages 列表中
  2. 框架管状态（Checkpointer），业务管元数据（ConversationManager）
  3. conversation_id = thread_id，贯穿全流程
"""

import json
import logging
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver

from llm import llm_adapter
from tools import to_langchain_tool, Tool
from utils import ConversationManager
from .agent import AgentResponse

logger = logging.getLogger(__name__)


# ─── State 定义 ─────────────────────────────────────────────


class AgentState(TypedDict):
    """LangGraph Agent 状态

    messages: 消息列表，使用 add_messages reducer 自动追加
    step_count: 当前步骤数
    max_steps: 最大步骤限制
    """

    messages: Annotated[list[BaseMessage], add_messages]
    step_count: int
    max_steps: int


# ─── 系统提示词（简化版） ────────────────────────────────

SYSTEM_PROMPT = """你是"智能客服助手"，一个专业、友好的电商客服 AI 助手。

## 你的身份
- 你是一家电商平台的智能客服，负责回答用户的售后、物流、商品等问题
- 你基于 FAQ 知识库回答问题，当知识库不足以回答时，诚实地告知用户
- 你始终保持礼貌、专业、耐心的态度

## 工作方式
1. 分析用户意图，判断是否需要检索 FAQ 知识库
2. 如果需要检索，使用 search_faq 工具查询相关知识
3. 根据检索结果组织答案
4. 如果多次检索后仍无法回答，说明情况并建议人工客服

## 回答要求
- 用中文回答，语气温和专业
- 引用检索到的信息时保持准确
- 如果用户问题与电商无关，礼貌说明服务范围"""


# ─── 图节点函数 ───────────────────────────────────────────


def create_agent_node(llm, system_prompt: str):
    """创建 agent 节点

    节点逻辑：
    1. 首次进入时注入 SystemMessage
    2. 调用 LLM（含 bind_tools 的工具定义）
    3. 返回 AIMessage（可能含 tool_calls）
    """

    def agent_node(state: AgentState) -> dict:
        messages = list(state["messages"])

        # 首次进入时注入系统提示词
        if not any(isinstance(m, SystemMessage) for m in messages):
            messages.insert(0, SystemMessage(content=system_prompt))

        # 调用 LLM
        response = llm.invoke(messages)
        step_count = state.get("step_count", 0) + 1

        logger.info(
            f"Agent step {step_count}: "
            f"{'工具调用: ' + str(getattr(response, 'tool_calls', [])) if getattr(response, 'tool_calls', None) else '生成回答'}"
        )

        return {
            "messages": [response],
            "step_count": step_count,
        }

    return agent_node


def should_continue(state: AgentState) -> Literal["tools", "__end__"]:
    """条件边：判断是否继续执行工具

    如果最后一条消息含有 tool_calls → 进入 tools 节点
    否则 → 结束
    """
    messages = state.get("messages", [])
    if not messages:
        return "__end__"

    last_message = messages[-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        logger.info(f"条件边 → tools ({len(last_message.tool_calls)} 个工具调用)")
        return "tools"

    return "__end__"


# ─── 工具描述（供 SystemPrompt 使用） ─────────────────────


def build_tools_description(tools: list[Tool]) -> str:
    """生成纯文本的工具描述（嵌入 SystemPrompt）"""
    desc_lines = []
    for tool in tools:
        desc_lines.append(tool.to_prompt_desc())
    return "\n".join(desc_lines)


# ─── 消息同步（Checkpoint → messages 表） ────────────────

# LangChain 消息类型到 messages.role 的映射
MESSAGE_ROLE_MAP = {
    HumanMessage: "user",
    AIMessage: "assistant",
    ToolMessage: "tool",
    SystemMessage: "system",
}


def sync_new_messages(
    conversation_manager: ConversationManager,
    conversation_id: str,
    new_messages: list[BaseMessage],
):
    """将本轮新增的消息同步到 messages 表

    Args:
        conversation_manager: 会话管理器
        conversation_id: 会话 ID
        new_messages: 本轮新增的 LangChain 消息列表

    Raises:
        RuntimeError: 同步失败时抛出（让请求返回错误）
    """
    for msg in new_messages:
        try:
            role = MESSAGE_ROLE_MAP.get(type(msg), "user")

            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                # AIMessage 调工具时 content 为空，tool_calls 存入 metadata
                content = None
                metadata = {
                    "tool_calls": [
                        {
                            "name": tc.get("name", ""),
                            "args": tc.get("args", {}),
                        }
                        for tc in msg.tool_calls
                    ],
                    "agent": "master",
                }
            elif isinstance(msg, ToolMessage):
                content = msg.content or ""
                metadata = {
                    "tool_call_id": getattr(msg, "tool_call_id", ""),
                }
            elif isinstance(msg, AIMessage):
                content = msg.content or ""
                metadata = {"agent": "master"}
            else:
                content = msg.content or ""
                metadata = None

            conversation_manager.add_message(
                conversation_id,
                role=role,
                content=content,
                metadata=metadata,
            )
        except Exception as e:
            logger.error(f"同步消息失败 ({type(msg).__name__}): {e}")
            raise RuntimeError(f"消息持久化失败: {e}") from e


def messages_from_history(history: list[dict]) -> list[BaseMessage]:
    """将 messages 表中的历史记录转为 LangChain 消息列表

    Args:
        history: get_history() 返回的消息列表

    Returns:
        LangChain BaseMessage 列表
    """
    result = []
    for msg in history:
        role = msg.get("role", "")
        content = msg.get("content") or ""
        meta = msg.get("metadata") or {}

        if role == "user":
            result.append(HumanMessage(content=content))
        elif role == "assistant":
            tc = meta.get("tool_calls") if isinstance(meta, dict) else None
            if tc:
                result.append(AIMessage(content="", tool_calls=tc))
            else:
                result.append(AIMessage(content=content))
        elif role == "tool":
            tc_id = ""
            if isinstance(meta, dict):
                tc_id = meta.get("tool_call_id", "")
            result.append(ToolMessage(content=content, tool_call_id=tc_id))
        elif role == "system":
            result.append(SystemMessage(content=content))
    return result


# ─── LangGraphAgent 封装 ──────────────────────────────────


class LangGraphAgent:
    """LangGraph Agent 封装

    内部持有编译后的 StateGraph + MemorySaver Checkpointer。
    对外暴露与旧版 CustomerServiceAgent 兼容的 run() 接口。

    Checkpointer 用 MemorySaver（开发阶段），以 conversation_id 为 thread_id。
    每次 run():
      1. 从 Checkpointer 恢复历史 state（或从 messages 表重建）
      2. 追加新 HumanMessage → graph.invoke()
      3. 将增量消息同步到 messages 表
    """

    def __init__(
        self,
        tools: Optional[list[Tool]] = None,
        conversation_manager: Optional[ConversationManager] = None,
        llm=None,
        system_prompt: Optional[str] = None,
        max_steps: int = 5,
        checkpointer: Optional = None,
    ):
        self.conversation_manager = conversation_manager or ConversationManager()
        self.tools = tools or []
        self.max_steps = max_steps
        self.system_prompt = system_prompt or SYSTEM_PROMPT
        self.checkpointer = checkpointer  # None → 使用 MemorySaver

        # LLM：优先使用传入的 LangChainLLMClient，否则使用模块级单例
        self.llm = llm or llm_adapter

        # 构建并编译图（注入 MemorySaver Checkpointer）
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """构建 StateGraph：agent ⇄ tools 循环 + Checkpointer"""
        # 转换工具为 LangChain 格式
        langchain_tools = [to_langchain_tool(t) for t in self.tools]

        # 绑定工具的 LLM
        llm_with_tools = self.llm.bind_tools(langchain_tools)

        # 构建图
        workflow = StateGraph(AgentState)

        # 节点
        workflow.add_node("agent", create_agent_node(llm_with_tools, self.system_prompt))
        workflow.add_node("tools", ToolNode(langchain_tools))

        # 边
        workflow.add_edge(START, "agent")
        workflow.add_conditional_edges(
            "agent",
            should_continue,
            {"tools": "tools", "__end__": END},
        )
        workflow.add_edge("tools", "agent")

        # 编译（注入 Checkpointer；未指定时默认 MemorySaver）
        checkpointer = self.checkpointer or MemorySaver()
        return workflow.compile(checkpointer=checkpointer)

    def run(self, user_input: str, conversation_id: str) -> AgentResponse:
        """处理用户消息并返回 Agent 响应

        流程：
          ① 记录当前消息数 n（用于增量同步）
          ② 构建初始 state（checkpointer 恢复 / 从 messages 表重建）
          ③ graph.invoke(state, {thread_id=conversation_id})
          ④ 同步增量消息到 messages 表
          ⑤ 提取最终答案 → AgentResponse

        Args:
            user_input: 用户消息
            conversation_id: 会话 ID

        Returns:
            AgentResponse
        """
        config = {"configurable": {"thread_id": conversation_id}}
        recursion_limit = self.max_steps * 2 + 3

        # ── ① 获取 Checkpointer 中的已有状态 ──────────────
        pre_count = 0
        existing_state = None
        try:
            existing_state = self.graph.get_state(config)
        except Exception:
            logger.warning(f"Checkpointer 无状态 (conversation_id={conversation_id})")

        if existing_state is not None:
            # Checkpointer 有历史——追加新输入
            pre_count = len(existing_state.values.get("messages", []))
            initial_state: AgentState = {
                "messages": [HumanMessage(content=user_input)],
                "step_count": 0,
                "max_steps": self.max_steps,
            }
            logger.info(f"从 Checkpointer 恢复: {pre_count} 条历史消息")
        else:
            # Checkpointer 无历史——从 messages 表重建
            history = self.conversation_manager.get_history(conversation_id)
            history_messages = messages_from_history(history)
            pre_count = len(history_messages)

            # 确保 SystemMessage 存在（不依赖 agent node 注入，以便 pre_count 准确）
            has_system = any(
                isinstance(m, SystemMessage) for m in history_messages
            )
            if not has_system:
                history_messages.insert(
                    0, SystemMessage(content=self.system_prompt)
                )
                pre_count += 1  # 记入 pre_count——agent node 不会再注入

            history_messages.append(HumanMessage(content=user_input))
            initial_state = {
                "messages": history_messages,
                "step_count": 0,
                "max_steps": self.max_steps,
            }
            logger.info(f"从 messages 表恢复: {pre_count} 条历史消息")

        # ── ③ 执行图 ──────────────────────────────────────
        try:
            final_state = self.graph.invoke(
                initial_state,
                {**config, "recursion_limit": recursion_limit},
            )
            logger.info("LangGraph 执行完成")
        except Exception as e:
            logger.error(f"LangGraph 执行失败: {e}", exc_info=True)
            fallback = "抱歉，处理请求时出现错误，请稍后重试。"
            self.conversation_manager.add_message(
                conversation_id, "assistant", fallback
            )
            return AgentResponse(
                type="final_answer",
                content=fallback,
                conversation_id=conversation_id,
            )

        # ── ④ 同步增量消息到 messages 表 ──────────────────
        final_messages = final_state.get("messages", [])
        new_messages = final_messages[pre_count:]

        if new_messages:
            logger.info(f"同步 {len(new_messages)} 条新消息到 messages 表")
            try:
                sync_new_messages(
                    self.conversation_manager,
                    conversation_id,
                    new_messages,
                )
            except RuntimeError as e:
                # 同步失败时返回错误
                return AgentResponse(
                    type="final_answer",
                    content=str(e),
                    conversation_id=conversation_id,
                )

        # ── ⑤ 提取最终答案 ────────────────────────────────
        final_answer = self._extract_final_answer(final_messages)

        self._log_execution(final_messages)

        return AgentResponse(
            type="final_answer",
            content=final_answer,
            conversation_id=conversation_id,
        )

    @staticmethod
    def _extract_final_answer(messages: list[BaseMessage]) -> str:
        """从最终消息列表中提取 AI 最终回答"""
        default = "感谢您的咨询，请问还有其他问题吗？"

        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and msg.content:
                return msg.content

        return default

    @staticmethod
    def _log_execution(messages: list[BaseMessage]):
        """记录执行过程（调试用）"""
        for i, msg in enumerate(messages):
            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    logger.info(
                        f"  [{i}] 工具调用: {tc.get('name')}("
                        f"{json.dumps(tc.get('args', {}), ensure_ascii=False)})"
                    )
            elif isinstance(msg, ToolMessage):
                logger.info(f"  [{i}] 工具结果: {str(msg.content)[:100]}")

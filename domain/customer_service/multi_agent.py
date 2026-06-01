"""多智能体 Supervisor 图

架构（层级式）：
  用户 → Master Agent（意图路由 + 结果汇总）
          ├─→ OrderAgent（订单查询）      → shop-service 真实数据
          ├─→ LogisticsAgent（物流跟踪）  → shop-service 真实数据
          └─→ AfterSaleAgent（售后/退款） → shop-service 真实数据 + FAQ 知识库
                   ↓
          Master Agent（汇总）→ 用户

设计模式：LangGraph Supervisor 模式
  - Master Agent 作为 Supervisor，通过 LLM function calling 路由
  - 每个 Sub-Agent 是独立的 create_react_agent
  - 所有 Agent 共享同一个 LLM，但绑定不同的工具集
"""

import json
import logging
from typing import Annotated, Any, Callable, Optional, TypedDict

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import StructuredTool
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import create_react_agent, ToolNode
from langgraph.checkpoint.memory import MemorySaver

from llm import llm_adapter as _raw_llm
from tools import (
    to_langchain_tool,
    query_order_tool,
    list_orders_tool,
    track_logistics_tool,
    query_after_sale_tool,
    list_after_sales_tool,
    search_faq_tool,
)
from utils import ConversationManager
from .agent import AgentResponse

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# State 定义
# ═══════════════════════════════════════════════════════════


class MultiAgentState(TypedDict):
    """多智能体 State

    messages:   消息列表（add_messages reducer 自动追加）
    user_id:    当前用户 ID（用于数据隔离）
    step_count: 当前步骤数
    max_steps:  最大步骤限制
    """
    messages: Annotated[list[BaseMessage], add_messages]
    user_id: str
    step_count: int
    max_steps: int


# ═══════════════════════════════════════════════════════════
# Supervisor（Master Agent）配置
# ═══════════════════════════════════════════════════════════

SUPERVISOR_SYSTEM_PROMPT = """你是智能客服系统的主管（Master Agent），负责理解用户意图并分派给专业专员。

## 可用专员

1. **order_agent** — 订单查询专员
   - 处理：查询订单状态、订单详情、订单列表
   - 数据源：shop-service 内部 API（真实数据库）

2. **logistics_agent** — 物流跟踪专员
   - 处理：查询快递进度、配送时间、物流轨迹
   - 数据源：shop-service 内部 API（真实数据库）

3. **after_sale_agent** — 售后处理专员
   - 处理：查询退货/退款/换货进度、售后政策
   - 数据源：shop-service 内部 API（真实数据库） + FAQ 知识库

## 工作流程

1. 分析用户问题，判断属于哪一类业务
2. 使用 transfer_to_* 工具转给对应的专业专员（注意：同一问题只转一次）
3. 等待专员返回查询结果
4. 将专员的结果整理成自然、友好的中文回复
5. 直接回复用户最终答案（不要再次调用路由工具）

## 关键规则（必须遵守）

1. **绝不重复路由**：如果某个专员已经查询过并返回了结果（无论成功、失败、"未找到"、"没有记录"），你必须直接将这些结果整理回复用户，绝不能再次调用 transfer_to_* 转给同一个专员。

2. **识别"已完成"的标志**：对话历史中如果已经包含子 Agent 的 AIMessage（不含 tool_calls 的文本回复）、ToolMessage（如"您目前没有订单记录"），说明该查询已完成。此时你的唯一任务是汇总回复，禁止再调用任何 transfer_to_* 工具。

3. 一次只转给一个专员，等待结果后再回复用户。

4. 如果用户问题明显不属于以上任何范围，礼貌告知服务范围并建议转人工客服。

5. 如果用户提供的信息不完整（如缺少订单号），请直接向用户索要必要信息，不要转给专员。"""


# ─── 路由工具（供 Supervisor 的 LLM 调用） ─────────────────


def _transfer_to_order(customer_query: str = ""):
    """转给订单专员。用户想查询订单状态、订单详情、订单列表时使用。"""
    return "order_agent"


def _transfer_to_logistics(customer_query: str = ""):
    """转给物流专员。用户想查询快递进度、物流跟踪、配送时间时使用。"""
    return "logistics_agent"


def _transfer_to_after_sale(customer_query: str = ""):
    """转给售后专员。用户想查询退款、退货、换货进度或售后问题时使用。"""
    return "after_sale_agent"


def _build_routing_tools() -> list[StructuredTool]:
    """将路由函数转为 LangChain StructuredTool"""
    return [
        StructuredTool.from_function(
            func=_transfer_to_order,
            name="transfer_to_order",
            description=(
                "转给订单专员。用户想查询订单状态、订单详情、订单列表时使用。"
                "参数 customer_query: 用户的原始问题"
            ),
        ),
        StructuredTool.from_function(
            func=_transfer_to_logistics,
            name="transfer_to_logistics",
            description=(
                "转给物流专员。用户想查询快递进度、物流跟踪、配送时间时使用。"
                "参数 customer_query: 用户的原始问题"
            ),
        ),
        StructuredTool.from_function(
            func=_transfer_to_after_sale,
            name="transfer_to_after_sale",
            description=(
                "转给售后专员。用户想查询退款、退货、换货进度或售后问题时使用。"
                "参数 customer_query: 用户的原始问题"
            ),
        ),
    ]


# ═══════════════════════════════════════════════════════════
# Sub-Agent 构造
# ═══════════════════════════════════════════════════════════


def _build_system_prompt(role_desc: str, user_id: str, extra_instructions: str = "") -> str:
    """构建子 Agent 的系统提示词

    在包装节点中直接生成 SystemMessage，避免依赖 create_react_agent
    的 prompt 函数读取 state（state schema 不含 user_id 时读不到）。

    Args:
        role_desc: 角色描述
        user_id: 用户 ID
        extra_instructions: 额外指令

    Returns:
        系统提示词文本
    """
    text = (
        f"你是智能客服系统的{role_desc}\n\n"
        f"## 数据隔离\n"
        f"当前用户 ID：{user_id}\n"
        f"查询数据时请传递 user_id 参数以确保用户只能看到自己的数据。\n\n"
        f"## 工作方式\n"
        f"根据用户的查询内容，使用对应的工具获取数据。\n"
        f"获取结果后，用友好的中文回复用户。如果查不到信息，请如实告知。\n"
    )
    if extra_instructions:
        text += f"\n## 补充说明\n{extra_instructions}\n"
    return text


def _build_sub_agents(base_llm):
    """创建三个 Sub-Agent

    每个 Sub-Agent 是编译后的 create_react_agent（可独立运行）。
    create_react_agent 会自动绑定工具到 LLM，无需预绑。
    SystemPrompt 由包装节点动态注入（含 user_id），
    因此此处不设 prompt 参数。

    Args:
        base_llm: 基础 LLM（无工具绑定）

    Returns:
        dict[str, compiled react agent]
    """
    order_tools = [
        to_langchain_tool(query_order_tool),
        to_langchain_tool(list_orders_tool),
    ]
    logistics_tools = [
        to_langchain_tool(track_logistics_tool),
    ]
    after_sale_tools = [
        to_langchain_tool(query_after_sale_tool),
        to_langchain_tool(list_after_sales_tool),
        to_langchain_tool(search_faq_tool),
    ]

    return {
        "order_agent": create_react_agent(
            base_llm, order_tools,
        ),
        "logistics_agent": create_react_agent(
            base_llm, logistics_tools,
        ),
        "after_sale_agent": create_react_agent(
            base_llm, after_sale_tools,
        ),
    }


# ═══════════════════════════════════════════════════════════
# 消息一致性校验（防御 Checkpointer 脏数据）
# ═══════════════════════════════════════════════════════════


def _ensure_message_consistency(messages: list[BaseMessage]) -> list[BaseMessage]:
    """确保消息列表对 LLM API 调用是合法的。

    DeepSeek/OpenAI API 要求：每条含 tool_calls 的 AIMessage
    后面必须有对应的 ToolMessage（tool_call_id 匹配）。
    如果 Checkpointer 中残留了不完整的状态（先前运行半途中断），
    需要在此清理孤立的 tool_calls，避免 API 400 错误。

    Args:
        messages: 待校验的消息列表

    Returns:
        清理后的消息列表（可能移除了孤立的 tool_calls）
    """
    # 第一步：收集所有 ToolMessage 的 tool_call_id
    tool_msg_ids: set[str] = set()
    for m in messages:
        if isinstance(m, ToolMessage):
            tc_id = getattr(m, "tool_call_id", "")
            if tc_id:
                tool_msg_ids.add(tc_id)

    # 第二步：检查每条 AIMessage 的 tool_calls 是否都有对应 ToolMessage
    cleaned = []
    for m in messages:
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            valid_calls = []
            for tc in m.tool_calls:
                tc_id = tc.get("id", "")
                if tc_id in tool_msg_ids:
                    valid_calls.append(tc)
                else:
                    logger.warning(
                        f"清理孤立的 tool_call: {tc.get('name', '?')}"
                        f" (id={tc_id}) — 缺少对应 ToolMessage"
                    )

            if valid_calls:
                # 保留有效的 tool_calls
                cleaned.append(AIMessage(
                    content=m.content,
                    tool_calls=valid_calls,
                ))
            else:
                # 所有 tool_calls 都孤立 —— 降级为普通文本消息
                fallback = m.content or f"[已调用工具，但结果丢失]"
                cleaned.append(AIMessage(content=fallback))
                logger.info(
                    f"将孤立的 AIMessage tool_calls 降级为普通消息: {fallback[:80]}"
                )
        else:
            cleaned.append(m)

    return cleaned


def _check_recent_subagent_answer(messages: list[BaseMessage]) -> str | None:
    """检查最近的子 Agent 是否已经给出了明确答案。

    检测条件（满足任一即视为"已完成"）：
    1. 最近的 ToolMessage 包含明确的查询结果（如"未找到"、"没有订单"等）
    2. 子 Agent 返回了非路由的 AIMessage 文本回复

    如果检测到，返回答案摘要文本；否则返回 None。
    """
    if not messages:
        return None

    # 计算最近的"已完成标记"数量
    completed_markers = 0
    last_result_text = ""

    # 从后往前遍历最近 10 条消息
    for m in reversed(messages[-10:]):
        if isinstance(m, ToolMessage):
            content = str(m.content or "")
            # 跳过路由工具的返回值
            if content in ("order_agent", "logistics_agent", "after_sale_agent"):
                continue
            # 记录有实际内容的 ToolMessage
            if content and len(content) > 5:
                completed_markers += 1
                if not last_result_text:
                    last_result_text = content[:500]
        elif isinstance(m, AIMessage):
            if getattr(m, "tool_calls", None):
                # 有 tool_calls —— 检查是否是子 Agent 的工具调用
                tc_names = [tc.get("name", "") for tc in m.tool_calls]
                if not any(n.startswith("transfer_to_") for n in tc_names):
                    # 子 Agent 的工具调用（如 query_order, list_orders）
                    completed_markers += 1
            elif m.content:
                # 无 tool_calls 的纯文本回复 —— 子 Agent 的最终答案
                completed_markers += 1
                if not last_result_text:
                    last_result_text = str(m.content)[:500]

    # 如果至少有 2 个"已完成"标记（tool_call + tool_result），视为子 Agent 已完成
    if completed_markers >= 2:
        return last_result_text or "已完成查询"

    return None


# ═══════════════════════════════════════════════════════════
# 路由逻辑
# ═══════════════════════════════════════════════════════════

_ROUTE_MAP = {
    "transfer_to_order": "order_agent",
    "transfer_to_logistics": "logistics_agent",
    "transfer_to_after_sale": "after_sale_agent",
}


def supervisor_router(state: MultiAgentState) -> str:
    """条件边：根据 Supervisor 的 tool_calls 决定路由

    - 如果 Supervisor 调用了 transfer_to_* → 转到对应 Sub-Agent
    - 如果 Supervisor 直接回复（无 tool_calls）→ 结束
    - 达到最大步骤限制 → 强制结束（防无限循环）
    """
    # 强制终止：超过最大步骤数
    step_count = state.get("step_count", 0)
    max_steps = state.get("max_steps", 5)
    if step_count >= max_steps:
        logger.warning(
            f"Supervisor 达到最大步骤数 {max_steps}，强制结束"
        )
        return "__end__"

    messages = state.get("messages", [])
    if not messages:
        return "__end__"

    last_msg = messages[-1]
    if isinstance(last_msg, AIMessage) and last_msg.tool_calls:
        tool_name = last_msg.tool_calls[0]["name"]
        if tool_name in _ROUTE_MAP:
            logger.info(f"Supervisor 路由 → {_ROUTE_MAP[tool_name]}")
            return _ROUTE_MAP[tool_name]

    logger.info("Supervisor 直接回复 → 结束")
    return "__end__"


# ═══════════════════════════════════════════════════════════
# 消息同步（与现有 ConversationManager 兼容）
# ═══════════════════════════════════════════════════════════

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
    """将本轮新增消息同步到 messages 表"""
    for msg in new_messages:
        try:
            role = MESSAGE_ROLE_MAP.get(type(msg), "user")

            if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
                content = None
                metadata = {
                    "tool_calls": [
                        {
                            "name": tc.get("name", ""),
                            "args": tc.get("args", {}),
                        }
                        for tc in msg.tool_calls
                    ],
                    "agent": "supervisor",
                }
            elif isinstance(msg, ToolMessage):
                content = msg.content or ""
                metadata = {
                    "tool_call_id": getattr(msg, "tool_call_id", ""),
                }
            elif isinstance(msg, AIMessage):
                content = msg.content or ""
                metadata = {"agent": "supervisor"}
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
    """将 messages 表的历史记录转为 LangChain 消息列表"""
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


# ═══════════════════════════════════════════════════════════
# SupervisorAgent 封装
# ═══════════════════════════════════════════════════════════


class SupervisorAgent:
    """多智能体 Supervisor Agent 封装

    内部持有编译后的 Supervisor StateGraph + MemorySaver Checkpointer。
    对外暴露与 LangGraphAgent 兼容的 run() 接口。

    架构：
        START → supervisor（意图路由）
          ├→ order_agent（订单查询）→ supervisor（汇总）
          ├→ logistics_agent（物流跟踪）→ supervisor（汇总）
          └→ after_sale_agent（售后+FAQ）→ supervisor（汇总）
          └→ END（直接回复）
    """

    def __init__(
        self,
        conversation_manager: Optional[ConversationManager] = None,
        llm=None,
        max_steps: int = 5,
        checkpointer: Optional = None,
    ):
        self.conversation_manager = conversation_manager or ConversationManager()
        self.max_steps = max_steps
        self.base_llm = llm or _raw_llm
        self._sub_agents = None  # 惰性创建
        self.checkpointer = checkpointer  # None → 使用 MemorySaver
        self.graph = self._build_graph()

    def _get_sub_agents(self):
        """惰性创建 Sub-Agent（避免在 __init__ 时创建所有 agent）"""
        if self._sub_agents is None:
            self._sub_agents = _build_sub_agents(self.base_llm)
        return self._sub_agents

    def _build_graph(self):
        """构建 Supervisor StateGraph"""
        # Supervisor LLM（绑定路由工具）
        routing_tools = _build_routing_tools()
        supervisor_llm = self.base_llm.bind_tools(routing_tools)

        # ── Supervisor 节点 ──────────────────────────────────
        def supervisor_node(state: MultiAgentState) -> dict:
            messages = list(state["messages"])
            step_count = state.get("step_count", 0) + 1

            # 过滤掉之前的路由消息（transfer_to_* tool_calls），
            # 否则 DeepSeek API 会拒绝：tool_calls 必须有对应的 ToolMessage
            # 同时也要过滤掉对应的 ToolMessage（路由工具返回的 agent 名称），
            # 否则残留的 "order_agent"/"logistics_agent"/"after_sale_agent"
            # 会迷惑 LLM 再次调用路由工具
            _ROUTE_TOOL_RESULTS = {"order_agent", "logistics_agent", "after_sale_agent"}
            filtered = []
            for m in messages:
                if isinstance(m, AIMessage) and m.tool_calls:
                    if any(tc["name"].startswith("transfer_to_") for tc in m.tool_calls):
                        continue
                if isinstance(m, ToolMessage) and m.content in _ROUTE_TOOL_RESULTS:
                    continue
                filtered.append(m)
            messages = filtered

            # 始终注入 Supervisor 的 SystemPrompt（先移除已有的 SystemMessage，
            # 防止子 Agent 返回时带回了自己的 SystemMessage 混淆 Supervisor）
            messages = [m for m in messages if not isinstance(m, SystemMessage)]
            system_prompt = (
                SUPERVISOR_SYSTEM_PROMPT
                + f"\n\n当前用户ID: {state.get('user_id', 'unknown')}"
            )
            messages = [SystemMessage(content=system_prompt), *messages]

            # 一致性校验：清理 Checkpointer 中可能残留的孤立 tool_calls
            messages = _ensure_message_consistency(messages)

            # ── 循环检测：防止重复路由 ────────────────────────
            # 检查最近的子 Agent 是否已给出明确答案
            _recent_answer = _check_recent_subagent_answer(messages)
            if _recent_answer:
                logger.info(
                    "检测到子 Agent 已返回明确答案，注入强制直接回复指令"
                )
                messages.append(HumanMessage(
                    content=(
                        "【系统指令】子 Agent 已经完成了查询并返回了结果，"
                        "以下是它的回复摘要：\n\n"
                        f"{_recent_answer}\n\n"
                        "请直接将此结果整理为用户友好的中文回复，"
                        "**禁止再调用任何 transfer_to_* 工具**。"
                        "这是最终答案，不需要再查询。"
                    )
                ))

            response = supervisor_llm.invoke(messages)
            logger.info(
                f"Supervisor step {step_count}: "
                f"{'路由: ' + str(response.tool_calls[0]['name']) if response.tool_calls else '生成回答'}"
            )
            return {
                "messages": [response],
                "step_count": step_count,
            }

        # ── Sub-Agent 节点（惰性创建，运行时构建） ──────────
        # 在运行时，_get_sub_agents() 返回的 agent 作为 node
        # 但 add_node 需要 name → callable，我们在这里用闭包延迟创建

        workflow = StateGraph(MultiAgentState)

        # 添加节点
        workflow.add_node("supervisor", supervisor_node)

        # 为每个 Sub-Agent 创建包装节点
        agent_names = ["order_agent", "logistics_agent", "after_sale_agent"]
        for name in agent_names:
            workflow.add_node(name, self._make_agent_node(name))

        # 边
        workflow.add_edge(START, "supervisor")
        workflow.add_conditional_edges(
            "supervisor",
            supervisor_router,
            {name: name for name in agent_names} | {"__end__": END},
        )
        for name in agent_names:
            workflow.add_edge(name, "supervisor")

        # 编译（Checkpointer；未指定时默认 MemorySaver）
        checkpointer = self.checkpointer or MemorySaver()
        return workflow.compile(checkpointer=checkpointer)

    def _make_agent_node(self, agent_name: str):
        """创建 Sub-Agent 节点包装器

        每次调用时从 _get_sub_agents() 获取 react_agent 执行。
        在此注入 SystemMessage（含 user_id），避免依赖 create_react_agent
        的 prompt 函数读取 state（state schema 不含 user_id）。
        """
        # 各 Agent 的角色配置
        AGENT_CONFIGS = {
            "order_agent": (
                "订单查询专员",
                "可使用 query_order 查单个订单，list_orders 查全部订单。",
            ),
            "logistics_agent": (
                "物流跟踪专员",
                "使用 track_logistics 查询快递物流轨迹。",
            ),
            "after_sale_agent": (
                "售后处理专员",
                "可使用 query_after_sale 查单个售后单，list_after_sales 查全部售后记录，search_faq 查 FAQ 知识库。",
            ),
        }

        def agent_node(state: MultiAgentState) -> dict:
            sub_agents = self._get_sub_agents()
            if agent_name not in sub_agents:
                logger.warning(f"Sub-Agent '{agent_name}' 不存在，跳过")
                return {"messages": []}

            agent = sub_agents[agent_name]
            logger.info(f"调用 {agent_name}")

            # 1. 过滤掉 Supervisor 的路由消息（transfer_to_* tool_calls），
            #    否则 create_react_agent 的 _validate_chat_history 会报错。
            #    同时过滤掉对应的路由工具 ToolMessage（"order_agent" 等），
            #    避免残留数据影响子 Agent。
            _ROUTE_TOOL_RESULTS = {"order_agent", "logistics_agent", "after_sale_agent"}
            filtered_msgs = []
            for m in state.get("messages", []):
                if isinstance(m, AIMessage) and m.tool_calls:
                    if any(tc["name"].startswith("transfer_to_") for tc in m.tool_calls):
                        continue
                if isinstance(m, ToolMessage) and m.content in _ROUTE_TOOL_RESULTS:
                    continue
                filtered_msgs.append(m)

            # 2. 注入 SystemMessage（含 user_id）
            user_id = state.get("user_id", "unknown")
            role_desc, extra = AGENT_CONFIGS.get(agent_name, ("专员", ""))
            system_prompt = _build_system_prompt(role_desc, user_id, extra)
            filtered_msgs.insert(0, SystemMessage(content=system_prompt))

            # 一致性校验：清理 Checkpointer 中可能残留的孤立 tool_calls
            filtered_msgs = _ensure_message_consistency(filtered_msgs)

            try:
                result = agent.invoke({"messages": filtered_msgs})
                all_messages = result.get("messages", [])
                # 只返回新增的消息（剔除输入的 SystemMessage + 历史消息），
                # 避免 SystemMessage 透传到外层 state 并被 SSE 流到前端
                new_messages = all_messages[len(filtered_msgs):]
                logger.info(
                    f"  {agent_name} 完成，新增 {len(new_messages)} 条消息"
                    f"（共 {len(all_messages)} 条）"
                )
                return {"messages": new_messages}
            except Exception as e:
                logger.error(f"  {agent_name} 执行异常: {e}", exc_info=True)
                error_msg = f"抱歉，{agent_name} 处理时遇到问题，请稍后重试。"
                return {"messages": [AIMessage(content=error_msg)]}

        return agent_node

    # ─── 外部接口 ────────────────────────────────────────────

    def run(
        self,
        user_input: str,
        conversation_id: str,
        user_id: str = "",
    ) -> AgentResponse:
        """处理用户消息

        流程：
          ① 从 Checkpointer 或 messages 表恢复 state
          ② 注入 user_id + HumanMessage
          ③ graph.invoke()
          ④ 同步增量消息到 messages 表
          ⑤ 提取最终答案 → AgentResponse

        Args:
            user_input: 用户消息
            conversation_id: 会话 ID
            user_id: 用户 ID（用于数据隔离）

        Returns:
            AgentResponse
        """
        config = {"configurable": {"thread_id": conversation_id}}
        recursion_limit = self.max_steps * 4 + 6

        # ── ① 确保会话记录存在（幂等操作） ─────────
        # 先查 conversations 表，不存在则创建，避免后续
        # sync_new_messages → add_message 触发外键约束错误
        try:
            existing_convs = self.conversation_manager.list_conversations(user_id)
            ids = [c.get("conversation_id") for c in existing_convs]
            if conversation_id not in ids:
                self.conversation_manager.create(user_id, conversation_id)
                logger.info(f"为 run() 自动创建会话: {conversation_id}")
        except Exception:
            # 如果 user_id 为空或查不到，用默认方式创建
            try:
                self.conversation_manager.create(user_id or "default_user", conversation_id)
                logger.info(f"为 run() 自动创建会话（默认）: {conversation_id}")
            except Exception as e2:
                logger.warning(f"无法确保会话存在（可能已存在）: {e2}")

        # ── ② 恢复状态 ──────────────────────────────────────
        pre_count = 0
        existing_state = None
        try:
            existing_state = self.graph.get_state(config)
        except Exception:
            logger.warning(f"Checkpointer 无状态 (conversation_id={conversation_id})")

        if existing_state is not None:
            pre_count = len(existing_state.values.get("messages", []))

            # 获取 conversation 绑定的 user_id（如果 run() 未提供）
            if not user_id:
                user_id = existing_state.values.get("user_id", "")

            initial_state: MultiAgentState = {
                "messages": [HumanMessage(content=user_input)],
                "user_id": user_id,
                "step_count": 0,
                "max_steps": self.max_steps,
            }
            logger.info(
                f"从 Checkpointer 恢复: {pre_count} 条历史, user_id={user_id}"
            )
        else:
            # 从 messages 表重建
            history = self.conversation_manager.get_history(conversation_id)
            history_messages = messages_from_history(history)
            pre_count = len(history_messages)

            # 如果 run() 未提供 user_id，从会话管理获取
            if not user_id:
                # 从 conversation 表查 user_id
                try:
                    convs = self.conversation_manager.list_conversations("")
                    for c in convs:
                        if c.get("conversation_id") == conversation_id:
                            # user_id 不在 list_conversations 返回中...
                            # 需要直接查数据库
                            pass
                except Exception:
                    pass
                user_id = user_id or "default_user"

            history_messages.append(HumanMessage(content=user_input))
            initial_state = {
                "messages": history_messages,
                "user_id": user_id,
                "step_count": 0,
                "max_steps": self.max_steps,
            }
            logger.info(
                f"从 messages 表恢复: {pre_count} 条历史, user_id={user_id}"
            )

        # ── ③ 执行图 ──────────────────────────────────────
        try:
            final_state = self.graph.invoke(
                initial_state,
                {**config, "recursion_limit": recursion_limit},
            )
            logger.info("Supervisor 图执行完成")
        except Exception as e:
            logger.error(f"Supervisor 图执行失败: {e}", exc_info=True)
            fallback = "抱歉，处理请求时出现错误，请稍后重试。"
            self.conversation_manager.add_message(
                conversation_id, "assistant", fallback
            )
            return AgentResponse(
                type="final_answer",
                content=fallback,
                conversation_id=conversation_id,
            )

        # ── ④ 同步增量消息 ──────────────────────────────────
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
                return AgentResponse(
                    type="final_answer",
                    content=str(e),
                    conversation_id=conversation_id,
                )

        # ── ⑤ 提取最终答案 ──────────────────────────────────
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

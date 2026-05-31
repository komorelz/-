"""ReAct Agent 实现

Agent 负责理解用户意图、决定行动（检索 FAQ / 给出答案）、编排工具调用。
"""

import re
import json
import logging
from typing import Optional

from llm import chat_service
from utils import ConversationManager
from tools import Tool
from .prompts import build_system_prompt, format_context

logger = logging.getLogger(__name__)


class AgentResponse:
    """Agent 处理完用户消息后的返回结果"""

    def __init__(
        self,
        type: str,
        content: str,
        conversation_id: str,
        metadata: Optional[dict] = None,
    ):
        self.type = type  # "final_answer" | "ask_user"
        self.content = content
        self.conversation_id = conversation_id
        self.metadata = metadata


class CustomerServiceAgent:
    """智能客服 Agent

    ReAct 范式编排行为，支持工具调用和多轮对话。
    """

    def __init__(
        self,
        llm=None,
        conversation_manager: Optional[ConversationManager] = None,
        tools: Optional[list[Tool]] = None,
        system_prompt: Optional[str] = None,
        max_steps: int = 5,
    ):
        self.llm = llm or chat_service
        self.conversation_manager = conversation_manager or ConversationManager()
        self.tools = tools or []
        self.system_prompt = system_prompt  # None = 使用默认模板
        self.max_steps = max_steps

    def run(self, user_input: str, conversation_id: str) -> AgentResponse:
        """处理用户消息并返回 Agent 响应

        流程：
        1. 持久化用户消息
        2. 获取对话上下文
        3. ReAct 循环（最多 max_steps 次）
        4. 兜底

        Args:
            user_input: 用户消息
            conversation_id: 会话 ID

        Returns:
            AgentResponse
        """
        # 1. 持久化用户消息
        self.conversation_manager.add_message(conversation_id, "user", user_input)

        # 2. 获取对话上下文
        context_messages = self.conversation_manager.get_context(conversation_id)
        context_text = format_context(context_messages)

        # 3. ReAct 循环
        tools_desc = self._build_tools_description()
        step_history = []
        current_step = 0

        while current_step < self.max_steps:
            current_step += 1

            # 构建 prompt
            history_text = self._format_step_history(step_history)
            full_prompt = build_system_prompt(
                tools_desc=tools_desc,
                context=context_text,
                user_input=user_input,
                history=history_text,
            )

            # 调用 LLM
            try:
                llm_response = self.llm.chat(full_prompt)
                logger.info(f"LLM 响应 (step {current_step}): {llm_response[:200]}")
            except Exception as e:
                logger.error(f"LLM 调用失败: {e}")
                step_history.append(("error", f"LLM 调用失败: {e}"))
                continue

            # 解析输出
            thought, action_name, action_arg = self._parse_output(llm_response)

            if thought:
                logger.info(f"Thought: {thought}")

            if action_name == "Finish":
                # 结束循环，返回最终答案
                final_answer = action_arg or "感谢您的咨询，请问还有其他问题吗？"
                self.conversation_manager.add_message(
                    conversation_id, "assistant", final_answer
                )
                return AgentResponse(
                    type="final_answer",
                    content=final_answer,
                    conversation_id=conversation_id,
                )

            elif action_name:
                # 调度工具
                observation = self._execute_action(action_name, action_arg)
                step_history.append((action_name, action_arg, observation))
                logger.info(f"Action: {action_name}[{action_arg}] -> Observation: {observation[:100]}")

            else:
                # 解析失败，让 LLM 重试
                step_history.append(("parse_error", llm_response[:200], "输出格式不正确，请确保包含 Thought 和 Action"))

        # 4. 兜底：达到最大步数
        fallback = "抱歉，我暂时无法回答您的问题，请转接人工客服。"
        self.conversation_manager.add_message(conversation_id, "assistant", fallback)
        return AgentResponse(
            type="final_answer",
            content=fallback,
            conversation_id=conversation_id,
        )

    def _build_tools_description(self) -> str:
        """生成工具描述文本"""
        desc_lines = []
        for tool in self.tools:
            desc_lines.append(tool.to_prompt_desc())
        return "\n".join(desc_lines)

    def _format_step_history(self, steps: list) -> str:
        """格式化 ReAct 步骤历史"""
        if not steps:
            return "（尚未执行任何步骤）"
        lines = []
        for step in steps:
            if len(step) == 2:  # error
                lines.append(f"Thought: 上一步出错: {step[1]}")
            elif len(step) == 3:  # (action_name, action_arg, observation)
                action_name, action_arg, observation = step
                lines.append(f"Action: {action_name}[{action_arg}]")
                lines.append(f"Observation: {observation}")
        return "\n".join(lines)

    def _parse_output(self, text: str):
        """从 LLM 输出中解析 Thought 和 Action

        Returns:
            (thought, action_name, action_arg)
        """
        thought = None
        action_name = None
        action_arg = None

        # 提取 Thought
        thought_match = re.search(
            r"Thought[：:]\s*(.+?)(?=Action[：:])",
            text,
            re.DOTALL,
        )
        if thought_match:
            thought = thought_match.group(1).strip()

        # 提取 Action: ActionName[参数] 或 Action: ActionName[参数]
        action_match = re.search(
            r"Action[：:]\s*(\w+)\[(.*?)\]",
            text,
            re.DOTALL,
        )
        if action_match:
            action_name = action_match.group(1).strip()
            action_arg = action_match.group(2).strip()

        # 兜底：如果没找到 ActionName[...] 格式，尝试提取 Finish 后的文本
        if not action_name:
            finish_match = re.search(r"Finish[：:]\s*(.+)", text, re.DOTALL)
            if finish_match:
                action_name = "Finish"
                action_arg = finish_match.group(1).strip()

        return thought, action_name, action_arg

    def _execute_action(self, action_name: str, action_arg: str) -> str:
        """执行工具调用

        按三级优先级映射参数：
        1. JSON 解析
        2. 单必填参数映射
        3. 兜底报错

        Args:
            action_name: 工具名称
            action_arg: 参数字符串

        Returns:
            工具执行结果文本（Observation）
        """
        # 查找工具
        tool = None
        for t in self.tools:
            if t.name == action_name:
                tool = t
                break

        if not tool:
            return f"错误：未知工具 '{action_name}'，可用工具: {[t.name for t in self.tools]}"

        # 参数映射
        params = self._map_params(action_arg, tool)

        if params is None:
            return f"错误：无法解析工具 '{action_name}' 的参数，需要结构化参数"

        # 执行工具
        try:
            return tool.run(params)
        except Exception as e:
            return f"工具执行出错: {e}"

    def _map_params(self, action_arg: str, tool: Tool) -> Optional[dict]:
        """将 LLM 输出的文本映射为工具参数字典

        优先级：
        1. JSON 解析
        2. 单必填参数映射
        3. 兜底
        """
        # 1. JSON 解析
        if action_arg.startswith("{"):
            try:
                return json.loads(action_arg)
            except json.JSONDecodeError:
                pass

        # 2. 单必填参数映射
        required_params = [p for p in tool.parameters if p.required]
        if len(required_params) == 1:
            return {required_params[0].name: action_arg}

        # 3. 兜底
        return None

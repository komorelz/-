"""LangChain LLM 适配层

将 LLMClient 包装为 LangChain BaseChatModel，
使 LangGraph 能够正常使用 bind_tools 和 ToolNode。

设计原则：
- 保留 LLMClient 已有的重试、超时、异常处理
- 通过 _tools_list 内部字段传递工具定义，避免 RunnableBinding 的复杂配置流
- 消息转换覆盖 system/user/assistant/tool 四种角色
"""

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatResult, ChatGeneration
from openai import OpenAI, APIError, APITimeoutError, RateLimitError, AuthenticationError

from .exceptions import LLMError, LLMTimeoutError, LLMRateLimitError, LLMAuthError

logger = logging.getLogger(__name__)


class LangChainLLMClient(BaseChatModel):
    """LangChain 兼容的 LLM 客户端适配器

    继承 BaseChatModel，内部委托给 OpenAI 兼容客户端。
    通过 bind_tools() 绑定工具定义（存储于 _tools_list 而非通过 RunnableBinding 传递）。

    Pydantic 字段（不允许下划线前缀）：
      api_key, base_url, model, max_tokens, temperature, timeout, max_retries

    非 Pydantic 字段：
      _tools_list, _openai_client
    """

    api_key: str = ""
    base_url: str = ""
    model: str = "deepseek-chat"
    max_tokens: int = 4096
    temperature: float = 0.7
    timeout: int = 30
    max_retries: int = 3

    def __init__(self, **kwargs):
        # 从环境变量读取默认值
        defaults = {
            "api_key": os.getenv("LLM_API_KEY", ""),
            "base_url": os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
            "model": os.getenv("LLM_MODEL", "deepseek-chat"),
            "max_tokens": int(os.getenv("LLM_MAX_TOKENS", "4096")),
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
            "timeout": int(os.getenv("LLM_TIMEOUT", "30")),
        }
        for key, default in defaults.items():
            if key not in kwargs:
                kwargs[key] = default

        super().__init__(**kwargs)

        # 非 Pydantic 字段——内部状态，不参与序列化
        object.__setattr__(self, "_tools_list", [])

        # API Key 为空时延后创建客户端（调用时再创建）
        self._openai_client = None
        if self.api_key:
            object.__setattr__(
                self,
                "_openai_client",
                OpenAI(
                    api_key=self.api_key,
                    base_url=self.base_url,
                    timeout=self.timeout,
                ),
            )

    @property
    def _llm_type(self) -> str:
        return "deepseek-langchain-adapter"

    # ── bind_tools ─────────────────────────────────────────

    def bind_tools(self, tools: List[Any], **kwargs):
        """绑定工具定义，返回带 tools 的新实例

        将 LangChain StructuredTool 转换为 OpenAI function calling 格式，
        存入新实例的 _tools_list。返回新实例而非 RunnableBinding，
        确保 _generate() 能通过 self._tools_list 稳定读取。
        """
        tool_schemas = []
        for tool in tools:
            try:
                schema = self._tool_to_openai_schema(tool)
                tool_schemas.append(schema)
            except Exception as e:
                logger.warning(f"工具 '{getattr(tool, 'name', '?')}' 转换失败: {e}")
                continue

        new_instance = self.__class__(
            api_key=self.api_key,
            base_url=self.base_url,
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            timeout=self.timeout,
            max_retries=self.max_retries,
        )
        object.__setattr__(new_instance, "_tools_list", tool_schemas)
        object.__setattr__(
            new_instance,
            "_openai_client",
            getattr(self, "_openai_client", None)
            or OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout,
            ),
        )
        return new_instance

    @staticmethod
    def _tool_to_openai_schema(tool: Any) -> dict:
        """将单个工具转为 OpenAI function calling schema"""
        # 优先使用工具自带的 to_openai_schema
        if hasattr(tool, "to_openai_schema"):
            return tool.to_openai_schema()

        # LangChain StructuredTool / BaseTool
        name = getattr(tool, "name", "unknown")
        description = getattr(tool, "description", "")
        args_schema = getattr(tool, "args_schema", None)

        if args_schema:
            schema_dict = args_schema.schema() if hasattr(args_schema, "schema") else {}
            properties = schema_dict.get("properties", {})
            required = schema_dict.get("required", [])
        else:
            properties = {}
            required = []

        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    # ── 消息转换 ──────────────────────────────────────────

    def _convert_messages(self, messages: List[BaseMessage]) -> List[dict]:
        """将 LangChain 消息列表转换为 OpenAI API 格式"""
        result = []
        for msg in messages:
            if isinstance(msg, SystemMessage):
                result.append({"role": "system", "content": msg.content})
            elif isinstance(msg, HumanMessage):
                result.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage):
                entry: dict = {"role": "assistant"}
                if getattr(msg, "tool_calls", None):
                    entry["content"] = None
                    entry["tool_calls"] = [
                        {
                            "id": tc.get("id", ""),
                            "type": "function",
                            "function": {
                                "name": tc.get("name", ""),
                                "arguments": json.dumps(
                                    tc.get("args", {}), ensure_ascii=False
                                ),
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                else:
                    entry["content"] = msg.content or ""
                result.append(entry)
            elif isinstance(msg, ToolMessage):
                result.append({
                    "role": "tool",
                    "content": msg.content or "",
                    "tool_call_id": getattr(msg, "tool_call_id", ""),
                })
            else:
                # 兜底——未知消息类型作为 user 消息处理
                result.append({"role": "user", "content": str(msg.content)})
        return result

    # ── 核心生成 ──────────────────────────────────────────

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs,
    ) -> ChatResult:
        """核心生成方法（同步）

        接收 LangChain 消息列表，调用 OpenAI 兼容 API，返回 ChatResult。
        """
        openai_messages = self._convert_messages(messages)

        # 读取工具定义（由 bind_tools 设置）
        tools = getattr(self, "_tools_list", []) or kwargs.get("tools", [])

        api_kwargs: dict = {
            "model": self.model,
            "messages": openai_messages,
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "temperature": kwargs.get("temperature", self.temperature),
            "stream": False,
        }
        if tools:
            api_kwargs["tools"] = tools

        last_error: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                client = getattr(self, "_openai_client", None)
                if client is None:
                    client = OpenAI(
                        api_key=self.api_key,
                        base_url=self.base_url,
                        timeout=self.timeout,
                    )
                    object.__setattr__(self, "_openai_client", client)

                response = client.chat.completions.create(**api_kwargs)
                choice = response.choices[0]
                message = choice.message

                # 构建 AIMessage
                msg_kwargs: dict = {}

                if message.tool_calls:
                    msg_kwargs["content"] = ""  # AIMessage 要求 content 为字符串或列表
                    msg_kwargs["tool_calls"] = [
                        {
                            "id": tc.id,
                            "name": tc.function.name,
                            "args": json.loads(tc.function.arguments)
                            if tc.function.arguments
                            else {},
                        }
                        for tc in message.tool_calls
                    ]
                else:
                    msg_kwargs["content"] = message.content or ""

                ai_message = AIMessage(**msg_kwargs)
                return ChatResult(generations=[ChatGeneration(message=ai_message)])

            except APITimeoutError as e:
                last_error = LLMTimeoutError(f"请求超时: {e}")
                logger.warning(
                    f"LLM 请求超时 (尝试 {attempt + 1}/{self.max_retries})"
                )
                time.sleep(2**attempt)

            except RateLimitError as e:
                last_error = LLMRateLimitError(f"触发限流: {e}")
                logger.warning(
                    f"LLM 限流 (尝试 {attempt + 1}/{self.max_retries})"
                )
                time.sleep(2**attempt)

            except AuthenticationError as e:
                raise LLMAuthError(f"认证失败: {e}") from e

            except APIError as e:
                last_error = LLMError(f"API 错误: {e}")
                logger.warning(
                    f"LLM API 错误 (尝试 {attempt + 1}/{self.max_retries}): {e}"
                )
                time.sleep(2**attempt)

        raise last_error or LLMError("模型调用失败")

    # ── 异步生成（SSE 流式需要） ─────────────────────────

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs,
    ) -> ChatResult:
        """异步生成——委托给同步 _generate（通过 asyncio 线程池）"""
        import asyncio

        return await asyncio.to_thread(
            self._generate,
            messages,
            stop=stop,
            run_manager=run_manager,
            **kwargs,
        )

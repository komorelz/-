"""LLM 模块 —— LLM 文本生成调用

模块级单例，其他模块通过 `from llm import chat_service` 调用。
"""

import os
from dotenv import load_dotenv

load_dotenv()

from .client import LLMClient
from .langchain_adapter import LangChainLLMClient
from .exceptions import (
    LLMError,
    LLMTimeoutError,
    LLMRateLimitError,
    LLMAuthError,
    LLMInvalidResponseError,
)

__all__ = [
    "chat_service",
    "llm_adapter",
    "LLMClient",
    "LangChainLLMClient",
    "LLMError",
    "LLMTimeoutError",
    "LLMRateLimitError",
    "LLMAuthError",
    "LLMInvalidResponseError",
]

# 模块级单例
chat_service = LLMClient()
llm_adapter = LangChainLLMClient(
    api_key=chat_service.api_key,
    base_url=chat_service.base_url,
    model=chat_service.model,
    max_tokens=chat_service.max_tokens,
    temperature=chat_service.temperature,
    timeout=chat_service.timeout,
)

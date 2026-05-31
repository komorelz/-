"""LLM 文本生成调用模块

提供同步对话、流式、提示词模板、重试与异常处理能力。
本模块只负责文本生成，不涉及 Embedding。
"""

import os
import time
import logging
from typing import Optional, Iterator
from openai import OpenAI, APIError, APITimeoutError, RateLimitError, AuthenticationError

from .exceptions import (
    LLMError,
    LLMTimeoutError,
    LLMRateLimitError,
    LLMAuthError,
    LLMInvalidResponseError,
)

logger = logging.getLogger(__name__)


class LLMClient:
    """LLM 文本生成调用封装

    配置通过属性直接赋值，带合理默认值。
    提供同步与流式对话、提示词模板等能力。
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        timeout: int = 30,
        max_retries: int = 3,
    ):
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.base_url = base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        self.model = model or os.getenv("LLM_MODEL", "deepseek-chat")
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries

        if not self.api_key:
            raise LLMError("LLM_API_KEY 未配置")

        self._client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
        )

    def chat(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> str:
        """同步非流式对话"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=kwargs.get("max_tokens", self.max_tokens),
                    temperature=kwargs.get("temperature", self.temperature),
                    stream=False,
                )
                content = response.choices[0].message.content
                if content is None:
                    raise LLMInvalidResponseError("模型返回内容为空")
                return content

            except APITimeoutError as e:
                last_error = LLMTimeoutError(f"请求超时: {e}")
                logger.warning(f"LLM 请求超时 (尝试 {attempt + 1}/{self.max_retries})")
                time.sleep(2 ** attempt)

            except RateLimitError as e:
                last_error = LLMRateLimitError(f"触发限流: {e}")
                logger.warning(f"LLM 限流 (尝试 {attempt + 1}/{self.max_retries})")
                time.sleep(2 ** attempt)

            except AuthenticationError as e:
                raise LLMAuthError(f"认证失败: {e}") from e

            except APIError as e:
                last_error = LLMError(f"API 错误: {e}")
                logger.warning(f"LLM API 错误 (尝试 {attempt + 1}/{self.max_retries}): {e}")
                time.sleep(2 ** attempt)

        raise last_error or LLMError("模型调用失败")

    def stream(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        **kwargs,
    ) -> Iterator[str]:
        """流式对话，逐块返回文本"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=kwargs.get("max_tokens", self.max_tokens),
                temperature=kwargs.get("temperature", self.temperature),
                stream=True,
            )
            for chunk in response:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    yield delta.content
        except APITimeoutError as e:
            raise LLMTimeoutError(f"流式请求超时: {e}") from e
        except RateLimitError as e:
            raise LLMRateLimitError(f"流式限流: {e}") from e
        except AuthenticationError as e:
            raise LLMAuthError(f"认证失败: {e}") from e
        except APIError as e:
            raise LLMError(f"流式 API 错误: {e}") from e

    def render_template(self, template: str, **kwargs) -> str:
        """渲染提示词模板"""
        return template.format(**kwargs)

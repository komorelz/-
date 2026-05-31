"""LLM 模块异常定义"""


class LLMError(Exception):
    """LLM 调用基础异常"""
    pass


class LLMTimeoutError(LLMError):
    """LLM 调用超时"""
    pass


class LLMRateLimitError(LLMError):
    """触发限流"""
    pass


class LLMAuthError(LLMError):
    """认证错误（API Key 无效等）"""
    pass


class LLMInvalidResponseError(LLMError):
    """LLM 返回异常响应"""
    pass

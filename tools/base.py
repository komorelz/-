"""Tool 基类与注册模式

函数和 Tool 对象分离：函数是纯 Python 实现，Tool 是供 Agent 调用的薄封装。
"""

from typing import Any, Callable, Optional


class ToolParameter:
    """描述工具的一个输入参数"""

    def __init__(
        self,
        name: str,
        type: str,
        description: str,
        required: bool = True,
        default: Any = None,
    ):
        self.name = name
        self.type = type
        self.description = description
        self.required = required
        self.default = default


class Tool:
    """对纯函数的薄封装

    不修改原始函数，只提供名称、描述、参数定义和运行入口。
    Agent 通过 tool.run(params: dict) -> str 调用。
    """

    def __init__(
        self,
        name: str,
        description: str,
        func: Callable[..., Any],
        parameters: list[ToolParameter],
    ):
        self.name = name
        self.description = description
        self.func = func
        self.parameters = parameters

    def run(self, params: dict) -> str:
        """Agent 的唯一调用入口

        接收已解析的参数字典，解包为 keyword arguments 调用原始函数。
        缺少必填参数时抛出异常。
        """
        # 校验必填参数
        for param in self.parameters:
            if param.required and param.name not in params:
                raise ValueError(f"缺少必填参数: {param.name}")

        # 注入默认值
        for param in self.parameters:
            if not param.required and param.name not in params:
                params[param.name] = param.default

        result = self.func(**params)

        # 确保返回字符串
        if not isinstance(result, str):
            return str(result)
        return result

    def to_prompt_desc(self) -> str:
        """生成注入 prompt 的工具描述文本"""
        parts = [f"- {self.name}("]
        param_strs = []
        for p in self.parameters:
            s = f"{p.name}: {p.type}"
            if not p.required:
                s += " (可选)"
            param_strs.append(s)
        parts.append(", ".join(param_strs))
        parts.append(f"): {self.description}")
        return "".join(parts)

    def to_openai_schema(self) -> dict:
        """[预留] 转换为 OpenAI function calling 格式"""
        properties = {}
        required = []
        for p in self.parameters:
            properties[p.name] = {
                "type": p.type,
                "description": p.description,
            }
            if p.required:
                required.append(p.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

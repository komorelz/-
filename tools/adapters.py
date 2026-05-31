"""Tool 兼容转换模块

将自定义 Tool 对象转换为 LangChain StructuredTool，
使 LangGraph 的 ToolNode 和 bind_tools 能够正常识别和执行。
"""

import logging
from typing import Any, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from .base import Tool

logger = logging.getLogger(__name__)


def to_langchain_tool(custom_tool: Tool) -> StructuredTool:
    """将自定义 Tool 转换为 LangChain StructuredTool

    转换规则：
    - tool.name / tool.description → 直接映射
    - tool.parameters → 动态生成 Pydantic args_schema
    - tool.run(params_dict) → 包装为 StructuredTool 的执行函数

    Args:
        custom_tool: 自定义 Tool 实例

    Returns:
        LangChain StructuredTool 实例
    """
    # 动态生成参数 Schema
    args_schema = _build_args_schema(custom_tool.name, custom_tool.parameters)

    # 包装执行函数
    def _run(**kwargs) -> str:
        """包装函数：将结构化参数传给 tool.run()"""
        try:
            return custom_tool.run(kwargs)
        except Exception as e:
            logger.error(f"工具 '{custom_tool.name}' 执行失败: {e}")
            return f"工具执行出错: {e}"

    return StructuredTool(
        name=custom_tool.name,
        description=custom_tool.description,
        func=_run,
        args_schema=args_schema,
        return_direct=False,
    )


def _build_args_schema(
    tool_name: str,
    parameters: list,
) -> Optional[type[BaseModel]]:
    """根据 ToolParameter 列表动态生成 Pydantic args_schema

    使用 pydantic.create_model 运行时创建模型类。
    没有任何参数时返回 None。
    """
    if not parameters:
        return None

    fields = {}
    for p in parameters:
        python_type = _resolve_python_type(p.type)
        if p.required:
            fields[p.name] = (
                python_type,
                Field(..., description=p.description),
            )
        else:
            fields[p.name] = (
                Optional[python_type],
                Field(default=p.default, description=p.description),
            )

    # pydantic.create_model 是运行时创建模型的推荐方式
    from pydantic import create_model

    model_name = f"{tool_name.replace(' ', '_')}_args"
    return create_model(model_name, **fields)


def _resolve_python_type(type_str: str) -> type:
    """将字符串类型名映射为 Python 类型"""
    mapping = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    return mapping.get(type_str, str)

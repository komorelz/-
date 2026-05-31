"""FAQ 检索工具

函数和 Tool 对象分离：
- search_faq() —— 纯函数，任何模块都能直接 import 调用
- search_faq_tool —— Tool 实例，供 Agent 按名称调度
"""

from infrastructure.rag import get_vector_store
from .base import Tool, ToolParameter


def search_faq(query: str, top_k: int = 5) -> str:
    """检索 FAQ 知识库

    调用 VectorStore.search() 检索 FAQ，结果格式化为易读文本。

    Args:
        query: 检索关键词
        top_k: 返回结果数，默认 5

    Returns:
        格式化后的检索结果文本
    """
    results = get_vector_store().search(query, top_k=top_k)

    if not results:
        return "抱歉，没有找到相关的 FAQ 信息。"

    lines = [f"找到 {len(results)} 条相关 FAQ：\n"]
    for i, r in enumerate(results, 1):
        question = r.get("question", "")
        answer = r.get("answer", "")
        lines.append(f"{i}. Q: {question}")
        lines.append(f"   A: {answer[:200]}{'...' if len(answer) > 200 else ''}")
        lines.append("")

    return "\n".join(lines).strip()


# Tool 对象 —— 供 Agent 按名称调度
search_faq_tool = Tool(
    name="search_faq",
    description="检索FAQ知识库，当用户的问题涉及退货、退款、物流、优惠券等电商FAQ时使用",
    func=search_faq,
    parameters=[
        ToolParameter(name="query", type="string", description="检索关键词，如'退货流程'"),
        ToolParameter(name="top_k", type="integer", description="返回结果数", required=False, default=5),
    ],
)

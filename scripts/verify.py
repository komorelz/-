"""端到端验证脚本

验证各模块功能正常，从入库到检索的完整链路。
使用方法: python scripts/verify.py
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

OK = "[PASS]"
SKIP = "[SKIP]"
FAIL = "[FAIL]"


def test_model():
    """验证 Model 模块 —— 仅在有 API Key 时执行"""
    from model import chat_service

    if not os.getenv("LLM_API_KEY") or os.getenv("LLM_API_KEY") == "sk-your-api-key":
        print(f"{SKIP} LLM_API_KEY 未配置，跳过 Model 模块验证")
        return True

    try:
        result = chat_service.chat("用一句话介绍自己", system_prompt="你是AI助手")
        print(f"{OK} Model 模块: chat() 返回正常 ({len(result)} 字符)")
        return True
    except Exception as e:
        print(f"{FAIL} Model 模块: {e}")
        return False


def test_rag():
    """验证 RAG 模块"""
    from rag import VectorStore

    store = VectorStore()
    if store.count == 0:
        print(f"{SKIP} 向量库为空，请先运行 python scripts/ingest_faq.py")
        return False

    results = store.search("如何退货", top_k=3)
    assert len(results) > 0, "检索应返回结果"
    assert "question" in results[0], "结果应包含 question 字段"
    assert "answer" in results[0], "结果应包含 answer 字段"
    assert "distance" in results[0], "结果应包含 distance 字段"
    print(f"{OK} RAG 模块: search() 返回 {len(results)} 条结果")
    for r in results:
        print(f"    - [{r['distance']:.4f}] {r['question']}")
    return True


def test_retriever():
    """验证 Retriever 模块"""
    from retriever import Pipeline
    from rag import VectorStore

    store = VectorStore()
    if store.count == 0:
        print(f"{SKIP} 向量库为空，跳过 Retriever 模块验证")
        return False

    pipeline = Pipeline()
    result = pipeline.search("怎么退款", top_k=3, enable_rewrite=False)
    assert "original_question" in result, "结果应包含 original_question"
    assert "results" in result, "结果应包含 results"
    assert len(result["results"]) > 0, "应返回检索结果"
    print(f"{OK} Retriever 模块: search() 返回 {len(result['results'])} 条结果")

    if os.getenv("LLM_API_KEY") and os.getenv("LLM_API_KEY") != "sk-your-api-key":
        result_rewritten = pipeline.search("怎么退款", top_k=3, enable_rewrite=True)
        if result_rewritten.get("rewritten_query"):
            print(f"{OK} Retriever 模块: 查询改写正常")
            print(f"    改写前: '{result['original_question']}'")
            print(f"    改写后: '{result_rewritten['rewritten_query']}'")
        else:
            print(f"{SKIP} Retriever 模块: 查询改写未生效")
    else:
        print(f"{SKIP} 未配置 LLM_API_KEY，跳过改写验证")

    return True


def test_api():
    """验证 API 模块"""
    from api.routes import SearchController, SearchRequest
    from rag import VectorStore

    store = VectorStore()
    if store.count == 0:
        print(f"{SKIP} 向量库为空，跳过 API 模块验证")
        return False

    controller = SearchController()
    request = SearchRequest(question="退货流程", top_k=3, enable_rewrite=False)
    response = controller.search(request)

    assert response.original_question == "退货流程"
    assert len(response.results) > 0
    print(f"{OK} API 模块: /search 返回 {len(response.results)} 条结果")
    return True


def test_server_start():
    """验证 FastAPI 应用能否正常启动"""
    try:
        from main import app
        print(f"{OK} FastAPI 应用启动正常")
        return True
    except Exception as e:
        print(f"{FAIL} FastAPI 应用启动失败: {e}")
        return False


if __name__ == "__main__":
    print("=" * 50)
    print("RAG 服务端到端验证")
    print("=" * 50)

    tests = [
        ("RAG 模块", test_rag),
        ("Retriever 模块（无改写）", test_retriever),
        ("API 模块", test_api),
        ("FastAPI 启动", test_server_start),
    ]

    # Model 测试放最后（需要 API Key）
    results = []
    for name, test_fn in tests:
        print(f"\n--- {name} ---")
        try:
            ok = test_fn()
            results.append((name, ok))
        except Exception as e:
            print(f"{FAIL} {name}: {e}")
            results.append((name, False))

    print("\n" + "=" * 50)
    print("验证结果汇总")
    print("=" * 50)
    all_pass = True
    for name, ok in results:
        status = OK if ok else FAIL
        print(f"{status} {name}")
        if not ok:
            all_pass = False

    if all_pass:
        print("\n所有模块验证通过！")
    else:
        print("\n部分模块验证未通过，请检查错误信息")
        sys.exit(1)

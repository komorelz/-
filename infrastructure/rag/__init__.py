"""RAG 模块 —— FAQ 向量存储与检索

本模块只负责向量的存和查，不涉及文本生成。
Embedding 是 RAG 内部的独立实体，不依赖 model 模块。

注意：vector_store 使用 lazy 初始化——首次访问时才加载 Embedding 模型，
避免模块导入时触发 sentence-transformers 的长时间加载。
"""

import os
import logging
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()

from .embedding import Embedding
from .store import VectorStore

__all__ = [
    "Embedding",
    "VectorStore",
    "get_vector_store",
]


@lru_cache(maxsize=1)
def get_vector_store():
    """获取 VectorStore 单例（lazy 初始化）

    首次调用时创建 VectorStore，触发 Embedding 模型加载。
    后续调用返回缓存实例。
    """
    logger = logging.getLogger(__name__)
    store_path = os.getenv("RAG_STORE_PATH", "./data/faiss_index")
    logger.info(f"初始化 VectorStore: {store_path}")
    return VectorStore(store_path=store_path)

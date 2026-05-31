"""向量存储与检索模块

将 FAQ 文档向量化并存入向量数据库（FAISS），对外提供写入和检索能力。
本模块只负责"存"和"查"，不涉及文本生成。
"""

import os
import json
import logging
from typing import Optional

import numpy as np
import faiss

from .embedding import Embedding

logger = logging.getLogger(__name__)


class VectorStore:
    """FAISS 向量存储

    使用 FAISS 作为向量数据库，支持写入和检索。
    """

    def __init__(
        self,
        embedding: Optional[Embedding] = None,
        store_path: Optional[str] = None,
        dimension: Optional[int] = None,
    ):
        self.embedding = embedding or Embedding()
        self.store_path = store_path or os.getenv("RAG_STORE_PATH", "./data/faiss_index")
        self.dimension = dimension or self.embedding.dimension

        self._index = None
        self._documents = []  # 原始文档列表，与索引条目一一对应
        self._load_or_create()

    def _load_or_create(self):
        """加载已有索引或创建新索引"""
        index_file = os.path.join(self.store_path, "index.faiss")
        doc_file = os.path.join(self.store_path, "documents.json")

        if os.path.exists(index_file) and os.path.exists(doc_file):
            try:
                self._index = faiss.read_index(index_file)
                with open(doc_file, "r", encoding="utf-8") as f:
                    self._documents = json.load(f)
                logger.info(f"已加载索引，共 {len(self._documents)} 条记录")
            except Exception as e:
                logger.warning(f"加载索引失败，重新创建: {e}")
                self._create_new_index()
        else:
            self._create_new_index()

    def _create_new_index(self):
        """创建新的空索引"""
        os.makedirs(self.store_path, exist_ok=True)
        self._index = faiss.IndexFlatL2(self.dimension)
        self._documents = []
        logger.info("已创建新索引")

    def _save(self):
        """持久化索引和文档到磁盘"""
        os.makedirs(self.store_path, exist_ok=True)
        index_file = os.path.join(self.store_path, "index.faiss")
        doc_file = os.path.join(self.store_path, "documents.json")

        faiss.write_index(self._index, index_file)
        with open(doc_file, "w", encoding="utf-8") as f:
            json.dump(self._documents, f, ensure_ascii=False, indent=2)
        logger.info(f"索引已保存，共 {len(self._documents)} 条记录")

    def add_documents(self, documents: list[dict]):
        """向向量库添加文档

        Args:
            documents: 文档列表，每个元素是包含 id, question, answer 等字段的 dict
        """
        texts = [doc["question"] for doc in documents]
        embeddings = self.embedding.embed_batch(texts)

        vectors = np.array(embeddings, dtype=np.float32)
        self._index.add(vectors)
        self._documents.extend(documents)
        self._save()

        logger.info(f"已添加 {len(documents)} 条文档")

    def search(self, query_text: str, top_k: int = 5) -> list[dict]:
        """检索与查询文本最相似的文档

        Args:
            query_text: 查询文本
            top_k: 返回的最相似结果数

        Returns:
            检索结果列表，每项包含 question, answer, metadata, distance 等字段
        """
        if self._index.ntotal == 0:
            logger.warning("索引为空，无法检索")
            return []

        query_vector = self.embedding.embed(query_text)
        query_array = np.array([query_vector], dtype=np.float32)

        k = min(top_k, self._index.ntotal)
        distances, indices = self._index.search(query_array, k)

        results = []
        for i, idx in enumerate(indices[0]):
            doc = self._documents[idx]
            results.append({
                "id": doc.get("id", idx),
                "question": doc.get("question", ""),
                "answer": doc.get("answer", ""),
                "metadata": doc,
                "distance": float(distances[0][i]),
            })

        return results

    @property
    def count(self) -> int:
        """当前索引中的文档数量"""
        return self._index.ntotal if self._index else 0

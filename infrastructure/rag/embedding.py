"""Embedding 向量化模块

独立的 Embedding 实体，不依赖 model 模块。
使用本地 sentence-transformers 模型，无需 API Key。

注意：由于网络限制，强制使用离线模式（仅从本地缓存加载模型）。
"""

import os
import logging
from typing import Optional
from functools import lru_cache

# 强制离线模式——模型已缓存在本地，避免 HuggingFace 连接超时
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class Embedding:
    """文本向量化封装

    使用本地 sentence-transformers 模型将文本转为向量。
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        dimension: Optional[int] = None,
    ):
        self.model_name = model_name or os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        self._model = None
        self._dimension = dimension

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            logger.info(f"加载 Embedding 模型: {self.model_name}")
            self._model = SentenceTransformer(self.model_name)
            self._dimension = self._model.get_embedding_dimension()
        return self._model

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            _ = self.model  # 触发加载
        return self._dimension

    def embed(self, text: str) -> list[float]:
        """将单条文本转为向量

        Args:
            text: 输入文本

        Returns:
            向量表示
        """
        vector = self.model.encode(text, normalize_embeddings=True)
        return vector.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量将文本转为向量

        Args:
            texts: 输入文本列表

        Returns:
            向量列表
        """
        vectors = self.model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]

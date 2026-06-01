"""FAQ 数据入库脚本

将 data/faq.json 中的问答对向量化并存入向量数据库。
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv()

from infrastructure.rag import VectorStore, Embedding


def main():
    faq_path = os.path.join(os.path.dirname(__file__), "..", "data", "faq.json")

    with open(faq_path, "r", encoding="utf-8") as f:
        documents = json.load(f)

    print(f"已读取 {len(documents)} 条 FAQ 数据")

    store = VectorStore()
    store.add_documents(documents)

    print(f"入库完成，当前索引共 {store.count} 条记录")


if __name__ == "__main__":
    main()

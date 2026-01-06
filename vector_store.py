import faiss
import json
import os
import numpy as np
from sentence_transformers import SentenceTransformer

DATA_DIR = "data"
INDEX_PATH = os.path.join(DATA_DIR, "faiss.index")
ID_MAP_PATH = os.path.join(DATA_DIR, "id_map.json")


class FaissStore:
    def __init__(self, model_name="all-MiniLM-L6-v2"):
        os.makedirs(DATA_DIR, exist_ok=True)

        # 1️⃣ Embedding 模型
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_sentence_embedding_dimension()

        # 2️⃣ 加载 / 新建 FAISS index
        if os.path.exists(INDEX_PATH):
            self.index = faiss.read_index(INDEX_PATH)
        else:
            self.index = faiss.IndexFlatIP(self.dim)  # cosine (需 normalize)

        # 3️⃣ 加载 / 新建 id_map
        if os.path.exists(ID_MAP_PATH):
            with open(ID_MAP_PATH, "r", encoding="utf-8") as f:
                self.id_map = json.load(f)
        else:
            self.id_map = []

        self.id_set = set(self.id_map)

        # 4️⃣ 一致性校验（非常重要）
        assert self.index.ntotal == len(self.id_map), (
            f"FAISS 向量数({self.index.ntotal}) "
            f"!= id_map 数量({len(self.id_map)})，"
            "数据已损坏，请重建索引"
        )

    def add(self, news_id: int, text: str) -> bool:
        """
        添加一条文本
        返回 True = 新增
        返回 False = 已存在，未写入
        """
        if news_id in self.id_set:
            return False

        emb = self.model.encode(
            [text],
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype("float32")

        self.index.add(emb)
        self.id_map.append(news_id)
        self.id_set.add(news_id)

        return True

    def search(self, query: str, top_k: int = 5):
        if self.index.ntotal == 0:
            return []

        q_emb = self.model.encode(
            [query],
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype("float32")

        scores, idxs = self.index.search(q_emb, top_k)

        results = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1:
                continue
            results.append(
                {
                    "news_id": self.id_map[idx],
                    "score": float(score),
                }
            )

        return results

    def save(self):
        faiss.write_index(self.index, INDEX_PATH)
        with open(ID_MAP_PATH, "w", encoding="utf-8") as f:
            json.dump(self.id_map, f, ensure_ascii=False, indent=2)

    def size(self):
        return self.index.ntotal

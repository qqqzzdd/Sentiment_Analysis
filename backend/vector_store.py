import faiss
import json
import os
import numpy as np
from sentence_transformers import SentenceTransformer
from pathlib import Path
from backend.config import INDEX_PATH, ID_MAP_PATH, DATA_DIR

# 全局单例实例
_faiss_store_instance = None


def get_faiss_store() -> "FaissStore":
    """获取 FaissStore 单例实例（避免重复加载模型）"""
    global _faiss_store_instance
    if _faiss_store_instance is None:
        _faiss_store_instance = FaissStore()
    return _faiss_store_instance


class FaissStore:
    def __init__(self, model_name="all-MiniLM-L6-v2", auto_load=True):
        os.makedirs(DATA_DIR, exist_ok=True)

        # Embedding 模型
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_sentence_embedding_dimension()

        self.index = None
        self.id_map = []
        self.id_set = set()
        self.loaded = False

        if auto_load:
            self.load()

    def load(self):
        """加载 FAI=SS index 和 id_map（幂等）"""
        if self.loaded:
            return

        if os.path.exists(INDEX_PATH):
            self.index = faiss.read_index(str(INDEX_PATH))
        else:
            self.index = faiss.IndexFlatIP(self.dim)

        if os.path.exists(ID_MAP_PATH):
            with open(ID_MAP_PATH, "r", encoding="utf-8") as f:
                self.id_map = json.load(f)
        else:
            self.id_map = []

        self.id_set = set(self.id_map)

        # 一致性校验（非常重要）
        assert self.index.ntotal == len(self.id_map), (
            f"FAISS 向量数({self.index.ntotal}) "
            f"!= id_map 数量({len(self.id_map)})，"
            "数据已损坏，请重建索引"
        )

        self.loaded = True

    def add(self, news_id: int, text: str) -> bool:
        self.load()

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
        self.load()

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
        self.load()
        faiss.write_index(self.index, str(INDEX_PATH))
        with open(ID_MAP_PATH, "w", encoding="utf-8") as f:
            json.dump(self.id_map, f, ensure_ascii=False, indent=2)

    def size(self):
        self.load()
        return self.index.ntotal

    def search_by_vector(self, vector, top_k=5):
        self.load()

        if self.index.ntotal == 0:
            return []

        # 确保向量格式正确
        if isinstance(vector, list):
            vector = np.array(vector, dtype="float32")
        if vector.ndim == 1:
            vector = vector.reshape(1, -1)
        vector = vector.astype("float32")

        scores, idxs = self.index.search(vector, top_k)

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

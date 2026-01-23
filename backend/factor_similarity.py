"""
因子相似度计算引擎

使用预训练模型计算因子语义相似度，防止创建语义重复的新因子。
支持多种相似度计算方法，确保准确匹配标准因子库。
"""

import sqlite3
from typing import List, Dict, Any, Union
from dataclasses import dataclass
from pathlib import Path
import sys

# 添加项目根目录到路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.config import DB_PATH, get_all_factors  # noqa: E402


@dataclass
class SimilarityResult:
    """相似度计算结果"""

    factor_code: str
    factor_name: str
    similarity_score: float
    cosine_similarity: float
    keyword_overlap: float
    category: str
    subcategory: str
    factor_type: str


class FactorSimilarityEngine:
    """
    因子相似度计算引擎

    使用text2vec-large-chinese模型计算语义相似度
    结合关键词重合度进行综合评分
    """

    def __init__(self, db_path: Union[str, Path] = DB_PATH):
        self.db_path = str(db_path)
        self.model = None
        self.standard_factors = []
        self.standard_embeddings = {}
        self._initialized = False

    def initialize(self):
        """初始化引擎，加载模型和标准因子"""
        if self._initialized:
            return

        try:
            # 导入预训练模型
            from sentence_transformers import SentenceTransformer

            self.model = SentenceTransformer("shibing624/text2vec-base-chinese")
            print("✅ 相似度模型加载成功")
        except ImportError:
            print("⚠️  sentence-transformers未安装，使用备用方法")
            self.model = None

        # 加载标准因子
        self.standard_factors = get_all_factors()
        print(f"✅ 加载 {len(self.standard_factors)} 个标准因子")

        # 预计算标准因子嵌入
        if self.model:
            self._precompute_embeddings()

        self._initialized = True
        print("✅ 相似度引擎初始化完成")

    def _precompute_embeddings(self):
        """预计算所有标准因子的文本嵌入"""
        if not self.model:
            return

        factor_texts = []
        factor_codes = []

        for factor in self.standard_factors:
            # 构建因子文本表示：名称 + 代码 + 类别信息
            text = f"{factor['name']} {factor['code']} {factor['category']} {factor.get('subcategory', '')}"
            factor_texts.append(text)
            factor_codes.append(factor["code"])

        # 批量计算嵌入
        embeddings = self.model.encode(factor_texts, normalize_embeddings=True)

        # 存储嵌入结果
        self.standard_embeddings = dict(zip(factor_codes, embeddings))

        print(f"✅ 预计算 {len(self.standard_embeddings)} 个因子嵌入")

    def calculate_similarity(
        self, new_factor_text: str, top_k: int = 10
    ) -> List[SimilarityResult]:
        """
        计算新因子与标准因子的相似度

        Args:
            new_factor_text: 新因子文本描述
            top_k: 返回最相似的前k个结果

        Returns:
            相似度结果列表，按相似度降序排序
        """
        if not self._initialized:
            self.initialize()

        if not self.model:
            # 备用方法：基于关键词的相似度计算
            return self._calculate_similarity_fallback(new_factor_text, top_k)

        # 计算新因子的嵌入
        new_embedding = self.model.encode([new_factor_text], normalize_embeddings=True)[
            0
        ]

        results = []
        for factor in self.standard_factors:
            factor_code = factor["code"]
            if factor_code not in self.standard_embeddings:
                continue

            factor_embedding = self.standard_embeddings[factor_code]

            # 计算余弦相似度
            cosine_sim = self._cosine_similarity(new_embedding, factor_embedding)

            # 计算关键词重合度
            keyword_sim = self._calculate_keyword_overlap(new_factor_text, factor)

            # 综合评分：70%语义相似度 + 30%关键词重合度
            combined_score = 0.7 * cosine_sim + 0.3 * keyword_sim

            results.append(
                SimilarityResult(
                    factor_code=factor_code,
                    factor_name=factor["name"],
                    similarity_score=combined_score,
                    cosine_similarity=cosine_sim,
                    keyword_overlap=keyword_sim,
                    category=factor["category"],
                    subcategory=factor.get("subcategory", ""),
                    factor_type=factor["factor_type"],
                )
            )

        # 按相似度降序排序，返回前top_k个
        results.sort(key=lambda x: x.similarity_score, reverse=True)
        return results[:top_k]

    def _cosine_similarity(self, vec1, vec2) -> float:
        """计算余弦相似度"""
        import numpy as np

        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)

    def _calculate_keyword_overlap(
        self, new_text: str, standard_factor: Dict[str, Any]
    ) -> float:
        """计算关键词重合度"""
        try:
            import jieba

            # 分词
            new_words = set(jieba.cut(new_text.lower()))
            standard_words = set(jieba.cut(standard_factor["name"].lower()))
            code_words = set(jieba.cut(standard_factor["code"].lower()))
        except ImportError:
            # 如果没有jieba，使用简单空格分词
            new_words = set(new_text.lower().split())
            standard_words = set(standard_factor["name"].lower().split())
            code_words = set(standard_factor["code"].lower().split())

        # 计算Jaccard相似度
        intersection = len(new_words & standard_words) + len(new_words & code_words)
        union = len(new_words | standard_words | code_words)

        if union == 0:
            return 0.0

        return intersection / union

    def _calculate_similarity_fallback(
        self, new_factor_text: str, top_k: int
    ) -> List[SimilarityResult]:
        """备用相似度计算方法（当模型不可用时）"""
        results = []

        for factor in self.standard_factors:
            # 仅基于关键词重合度
            keyword_sim = self._calculate_keyword_overlap(new_factor_text, factor)
            cosine_sim = keyword_sim  # 备用方法中语义相似度等于关键词相似度

            results.append(
                SimilarityResult(
                    factor_code=factor["code"],
                    factor_name=factor["name"],
                    similarity_score=keyword_sim,
                    cosine_similarity=cosine_sim,
                    keyword_overlap=keyword_sim,
                    category=factor["category"],
                    subcategory=factor.get("subcategory", ""),
                    factor_type=factor["factor_type"],
                )
            )

        results.sort(key=lambda x: x.similarity_score, reverse=True)
        return results[:top_k]

    def get_similarity_threshold_recommendation(
        self, similarity_results: List[SimilarityResult]
    ) -> Dict[str, Any]:
        """
        根据相似度结果给出推荐操作

        Returns:
            {
                'recommended_action': 'direct_match' | 'human_review' | 'create_candidate',
                'best_match': SimilarityResult or None,
                'confidence': float,
                'reason': str
            }
        """
        if not similarity_results:
            return {
                "recommended_action": "create_candidate",
                "best_match": None,
                "confidence": 0.0,
                "reason": "无相似因子",
            }

        best_match = similarity_results[0]
        score = best_match.similarity_score

        if score >= 0.85:
            return {
                "recommended_action": "direct_match",
                "best_match": best_match,
                "confidence": score,
                "reason": f"高相似度匹配 (相似度: {score:.3f})",
            }
        elif score >= 0.70:
            return {
                "recommended_action": "human_review",
                "best_match": best_match,
                "confidence": score,
                "reason": f"中等相似度，需要人工审核 (相似度: {score:.3f})",
            }
        else:
            return {
                "recommended_action": "create_candidate",
                "best_match": best_match,
                "confidence": score,
                "reason": f"低相似度，建议创建候选因子 (相似度: {score:.3f})",
            }

    def cache_similarity_result(
        self, factor_text: str, results: List[SimilarityResult]
    ):
        """缓存相似度计算结果到数据库"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            for result in results:
                cur.execute(
                    """
                    INSERT OR REPLACE INTO factor_similarity_cache
                    (factor_text, standard_factor_code, similarity_score, calculation_method, created_at)
                    VALUES (?, ?, ?, ?, datetime('now'))
                """,
                    (
                        factor_text,
                        result.factor_code,
                        result.similarity_score,
                        "text2vec_cosine_keyword",
                    ),
                )

            conn.commit()
        finally:
            conn.close()


# 全局单例实例
_similarity_engine = None


# 全局单例实例
_similarity_engine = None


def get_similarity_engine() -> FactorSimilarityEngine:
    """获取相似度引擎单例"""
    global _similarity_engine
    if _similarity_engine is None:
        _similarity_engine = FactorSimilarityEngine()
    return _similarity_engine

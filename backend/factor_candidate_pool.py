"""
因子候选池管理系统

收集和管理新因子候选，实施AI辅助的人工审核流程。
确保只有真正有价值的新因子能够进入标准库。
"""

import json
import sqlite3
from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass, asdict
from pathlib import Path
import sys

# 添加项目根目录到路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.config import DB_PATH  # noqa: E402
from backend.factor_similarity import get_similarity_engine  # noqa: E402


@dataclass
class FactorCandidate:
    """因子候选对象"""

    id: Optional[int] = None
    code: str = ""
    name: str = ""
    category: str = ""
    subcategory: Optional[str] = None
    factor_type: str = ""  # quantitative or conceptual
    description: str = ""

    # 来源信息
    source_news_id: Optional[int] = None
    extracted_text: str = ""
    created_by_model: str = ""

    # 相似度分析结果
    max_similarity_score: float = 0.0
    most_similar_factor_code: Optional[str] = None
    similarity_analysis: Optional[Dict[str, Any]] = None

    # 审核状态
    status: str = "pending"  # pending, reviewing, approved, rejected, merged
    ai_recommendation: str = ""
    reviewer_notes: Optional[str] = None

    # 时间戳
    created_at: Optional[str] = None
    reviewed_at: Optional[str] = None
    reviewed_by: Optional[str] = None


class FactorCandidatePool:
    """
    因子候选池管理器

    负责新因子的收集、存储、审核和管理
    """

    def __init__(self, db_path: str = str(DB_PATH)):
        self.db_path = db_path
        self.similarity_engine = get_similarity_engine()
        self._ensure_tables()

    def _ensure_tables(self):
        """确保数据库表存在"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            # 创建因子候选表
            cur.execute("""
                CREATE TABLE IF NOT EXISTS factor_candidate (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    subcategory TEXT,
                    factor_type TEXT CHECK(factor_type IN ('quantitative', 'conceptual')),
                    description TEXT,

                    -- 来源信息
                    source_news_id INTEGER,
                    extracted_text TEXT,
                    created_by_model TEXT,

                    -- 相似度分析
                    max_similarity_score REAL DEFAULT 0.0,
                    most_similar_factor_code TEXT,
                    similarity_analysis JSON,

                    -- 审核状态
                    status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'reviewing', 'approved', 'rejected', 'merged')),
                    ai_recommendation TEXT,
                    reviewer_notes TEXT,

                    -- 时间戳
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TIMESTAMP,
                    reviewed_by TEXT
                )
            """)

            # 创建相似度缓存表
            cur.execute("""
                CREATE TABLE IF NOT EXISTS factor_similarity_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    factor_text TEXT NOT NULL,
                    standard_factor_code TEXT NOT NULL,
                    similarity_score REAL NOT NULL,
                    calculation_method TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                    UNIQUE(factor_text, standard_factor_code, calculation_method)
                )
            """)

            # 创建因子版本历史表
            cur.execute("""
                CREATE TABLE IF NOT EXISTS factor_version_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    factor_code TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    change_type TEXT CHECK(change_type IN ('added', 'modified', 'deprecated')),
                    change_reason TEXT,
                    changed_by TEXT,
                    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.commit()
            print("因子治理数据库表创建完成")

        finally:
            conn.close()

    def submit_candidate(
        self,
        factor_data: Dict[str, Any],
        source_news_id: int,
        extracted_text: str,
        model_name: str,
    ) -> FactorCandidate:
        """
        提交新因子候选到候选池

        Args:
            factor_data: 因子数据字典
            source_news_id: 来源新闻ID
            extracted_text: 提取的原始文本
            model_name: 创建该因子的模型名称

        Returns:
            创建的FactorCandidate对象
        """
        # 进行相似度分析
        similarity_results = self.similarity_engine.calculate_similarity(
            f"{factor_data.get('name', '')} {factor_data.get('code', '')}", top_k=5
        )

        # 获取最佳匹配
        best_match = similarity_results[0] if similarity_results else None
        max_similarity = best_match.similarity_score if best_match else 0.0

        # 获取AI推荐
        recommendation = self.similarity_engine.get_similarity_threshold_recommendation(
            similarity_results
        )

        # 创建候选对象
        candidate = FactorCandidate(
            code=factor_data.get("code", ""),
            name=factor_data.get("name", ""),
            category=factor_data.get("category", ""),
            subcategory=factor_data.get("subcategory"),
            factor_type=factor_data.get("type", ""),
            description=factor_data.get("logic_impact", ""),
            source_news_id=source_news_id,
            extracted_text=extracted_text,
            created_by_model=model_name,
            max_similarity_score=max_similarity,
            most_similar_factor_code=best_match.factor_code if best_match else None,
            similarity_analysis={
                "results": [asdict(r) for r in similarity_results],
                "recommendation": recommendation,
            },
            ai_recommendation=json.dumps(
                {
                    **recommendation,
                    "best_match": asdict(recommendation["best_match"])
                    if recommendation["best_match"]
                    else None,
                },
                ensure_ascii=False,
            ),
            status="pending",
        )

        # 保存到数据库
        candidate.id = self._save_candidate(candidate)

        print(f"新因子候选已提交: {candidate.code} ({candidate.name})")
        print(
            f"   相似度: {max_similarity:.3f}, 推荐: {recommendation['recommended_action']}"
        )

        return candidate

    def _save_candidate(self, candidate: FactorCandidate) -> int:
        """保存候选因子到数据库"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            cur.execute(
                """
                INSERT INTO factor_candidate
                (code, name, category, subcategory, factor_type, description,
                 source_news_id, extracted_text, created_by_model,
                 max_similarity_score, most_similar_factor_code, similarity_analysis,
                 status, ai_recommendation, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    candidate.code,
                    candidate.name,
                    candidate.category,
                    candidate.subcategory,
                    candidate.factor_type,
                    candidate.description,
                    candidate.source_news_id,
                    candidate.extracted_text,
                    candidate.created_by_model,
                    candidate.max_similarity_score,
                    candidate.most_similar_factor_code,
                    json.dumps(candidate.similarity_analysis, ensure_ascii=False),
                    candidate.status,
                    candidate.ai_recommendation,
                    datetime.now().isoformat(),
                ),
            )

            candidate_id = cur.lastrowid
            conn.commit()
            return candidate_id

        finally:
            conn.close()

    def get_candidates(
        self, status: Optional[str] = None, limit: int = 50
    ) -> List[FactorCandidate]:
        """获取候选因子列表"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            query = """
                SELECT id, code, name, category, subcategory, factor_type, description,
                       source_news_id, extracted_text, created_by_model,
                       max_similarity_score, most_similar_factor_code, similarity_analysis,
                       status, ai_recommendation, reviewer_notes,
                       created_at, reviewed_at, reviewed_by
                FROM factor_candidate
            """

            params = []
            if status:
                query += " WHERE status = ?"
                params.append(status)

            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)

            cur.execute(query, params)
            rows = cur.fetchall()

            candidates = []
            for row in rows:
                similarity_analysis = json.loads(row[12]) if row[12] else None
                ai_recommendation = json.loads(row[14]) if row[14] else None

                candidate = FactorCandidate(
                    id=row[0],
                    code=row[1],
                    name=row[2],
                    category=row[3],
                    subcategory=row[4],
                    factor_type=row[5],
                    description=row[6],
                    source_news_id=row[7],
                    extracted_text=row[8],
                    created_by_model=row[9],
                    max_similarity_score=row[10],
                    most_similar_factor_code=row[11],
                    similarity_analysis=similarity_analysis,
                    status=row[13],
                    ai_recommendation=ai_recommendation,
                    reviewer_notes=row[15],
                    created_at=row[16],
                    reviewed_at=row[17],
                    reviewed_by=row[18],
                )
                candidates.append(candidate)

            return candidates

        finally:
            conn.close()

    def review_candidate(
        self, candidate_id: int, action: str, reviewer: str, notes: Optional[str] = None
    ) -> bool:
        """
        审核候选因子

        Args:
            candidate_id: 候选因子ID
            action: 审核操作 (approve, reject, merge)
            reviewer: 审核人
            notes: 审核备注

        Returns:
            是否审核成功
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            # 获取候选信息
            cur.execute("SELECT * FROM factor_candidate WHERE id = ?", (candidate_id,))
            row = cur.fetchone()
            if not row:
                return False

            # 更新审核状态
            if action == "approve":
                new_status = "approved"
            elif action == "reject":
                new_status = "rejected"
            elif action == "merge":
                new_status = "merged"
            else:
                return False

            cur.execute(
                """
                UPDATE factor_candidate
                SET status = ?, reviewed_at = ?, reviewed_by = ?, reviewer_notes = ?
                WHERE id = ?
            """,
                (new_status, datetime.now().isoformat(), reviewer, notes, candidate_id),
            )

            # 如果批准，将因子添加到标准库
            if action == "approve":
                candidate_data = {
                    "code": row[1],  # code
                    "name": row[2],  # name
                    "category": row[3],  # category
                    "subcategory": row[4],  # subcategory
                    "factor_type": row[5],  # factor_type
                    "description": row[6],  # description
                }
                self._add_to_standard_library(candidate_data, reviewer)

            conn.commit()
            return True

        finally:
            conn.close()

    def _add_to_standard_library(self, factor_data: Dict[str, Any], reviewer: str):
        """将批准的因子添加到标准库"""
        # 这里需要实现将因子添加到config.py的FACTOR_DEFINITIONS的逻辑
        # 由于config.py是静态文件，我们需要生成更新建议或直接修改
        print(f"因子 {factor_data['code']} 已批准，建议添加到标准库")
        print(
            f"   位置: {factor_data['category']} -> {factor_data.get('subcategory', 'N/A')}"
        )
        print(f"   添加人: {reviewer}")

        # 记录到版本历史
        self._log_version_change(
            factor_data["code"],
            "added",
            f"Added by candidate approval from {reviewer}",
            reviewer,
        )

    def _log_version_change(
        self, factor_code: str, change_type: str, reason: str, changed_by: str
    ):
        """记录因子版本变更"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            # 获取当前版本号
            cur.execute(
                """
                SELECT MAX(version) FROM factor_version_history
                WHERE factor_code = ?
            """,
                (factor_code,),
            )

            row = cur.fetchone()
            version = (row[0] or 0) + 1

            cur.execute(
                """
                INSERT INTO factor_version_history
                (factor_code, version, change_type, change_reason, changed_by, changed_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """,
                (
                    factor_code,
                    version,
                    change_type,
                    reason,
                    changed_by,
                    datetime.now().isoformat(),
                ),
            )

            conn.commit()

        finally:
            conn.close()

    def get_statistics(self) -> Dict[str, Any]:
        """获取候选池统计信息"""
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.cursor()

            # 状态分布
            cur.execute("""
                SELECT status, COUNT(*) as count
                FROM factor_candidate
                GROUP BY status
            """)
            status_stats = dict(cur.fetchall())

            # 时间趋势（最近30天）
            cur.execute("""
                SELECT DATE(created_at) as date, COUNT(*) as count
                FROM factor_candidate
                WHERE created_at >= date('now', '-30 days')
                GROUP BY DATE(created_at)
                ORDER BY date
            """)
            time_trend = cur.fetchall()

            # 相似度分布
            cur.execute("""
                SELECT
                    CASE
                        WHEN max_similarity_score >= 0.85 THEN 'high'
                        WHEN max_similarity_score >= 0.70 THEN 'medium'
                        ELSE 'low'
                    END as similarity_range,
                    COUNT(*) as count
                FROM factor_candidate
                GROUP BY similarity_range
            """)
            similarity_stats = dict(cur.fetchall())

            return {
                "status_distribution": status_stats,
                "time_trend": time_trend,
                "similarity_distribution": similarity_stats,
                "total_candidates": sum(status_stats.values()),
            }

        finally:
            conn.close()

    def get_pending_reviews(self) -> List[FactorCandidate]:
        """获取待审核的候选因子"""
        return self.get_candidates(status="pending")

    def get_review_queue(self, priority_sort: bool = True) -> List[FactorCandidate]:
        """获取审核队列，按优先级排序"""
        candidates = self.get_candidates(status="pending")

        if priority_sort:
            # 按相似度分数排序：中等相似度优先（需要人工判断）
            def sort_key(c):
                score = c.max_similarity_score
                if 0.70 <= score < 0.85:
                    return 0  # 中等相似度，最高优先级
                elif score >= 0.85:
                    return 1  # 高相似度，次优先级
                else:
                    return 2  # 低相似度，最低优先级

            candidates.sort(key=sort_key)

        return candidates


# 全局单例实例
_candidate_pool = None


def get_candidate_pool() -> FactorCandidatePool:
    """获取候选池单例"""
    global _candidate_pool
    if _candidate_pool is None:
        _candidate_pool = FactorCandidatePool()
    return _candidate_pool


if __name__ == "__main__":
    # 测试代码
    pool = get_candidate_pool()

    # 测试提交候选
    test_factor = {
        "code": "TEST_NEW_FACTOR",
        "name": "测试新因子",
        "category": "MARKET",
        "subcategory": "资金面与流动性",
        "type": "conceptual",
        "logic_impact": "测试新因子的逻辑影响",
    }

"""
收益率向量存储模块
使用FAISS存储收益率变化向量，支持按期限进行相似度搜索
"""

import faiss
import json
import os
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from backend.config import YIELD_INDEX_DIR, PERIOD_MAP, PERIOD_REVERSE_MAP

# 固定窗口长度为14个交易日
YIELD_WINDOW_SIZE = 14


class YieldVectorStore:
    """收益率向量存储类，为每个期限创建独立的FAISS索引"""
    
    def __init__(self):
        """初始化收益率向量存储"""
        os.makedirs(YIELD_INDEX_DIR, exist_ok=True)
        
        # 为每个期限创建索引和元数据映射
        self.indices: Dict[str, faiss.Index] = {}
        self.metadata: Dict[str, List[Dict]] = {}  # period -> [{"start_date": str, "end_date": str, "news_id": Optional[int], ...}]
        self.loaded_periods = set()
        
        # 向量维度固定为14（窗口大小）
        self.dim = YIELD_WINDOW_SIZE
        
    def _get_index_path(self, period: str) -> Path:
        """获取指定期限的索引文件路径"""
        # 将期限转换为文件名安全的格式
        period_key = PERIOD_MAP.get(period, period)
        return YIELD_INDEX_DIR / f"yield_index_{period_key}.index"
    
    def _get_metadata_path(self, period: str) -> Path:
        """获取指定期限的元数据文件路径"""
        period_key = PERIOD_MAP.get(period, period)
        return YIELD_INDEX_DIR / f"yield_metadata_{period_key}.json"
    
    def _load_period_index(self, period: str):
        """加载指定期限的索引和元数据"""
        if period in self.loaded_periods:
            return
        
        # 转换期限格式
        if period in PERIOD_MAP:
            db_period = PERIOD_MAP[period]
        elif period in PERIOD_REVERSE_MAP:
            db_period = period
        else:
            raise ValueError(f"未知期限: {period}")
        
        index_path = self._get_index_path(db_period)
        metadata_path = self._get_metadata_path(db_period)
        
        # 加载或创建索引
        if index_path.exists():
            self.indices[db_period] = faiss.read_index(str(index_path))
        else:
            # 使用内积索引（适合L2标准化后的向量，余弦相似度 = 内积）
            self.indices[db_period] = faiss.IndexFlatIP(self.dim)
        
        # 加载或创建元数据
        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                self.metadata[db_period] = json.load(f)
        else:
            self.metadata[db_period] = []
        
        # 一致性校验
        assert self.indices[db_period].ntotal == len(self.metadata[db_period]), (
            f"期限 {period} 的向量数({self.indices[db_period].ntotal}) "
            f"!= 元数据数量({len(self.metadata[db_period])})，"
            "数据已损坏，请重建索引"
        )
        
        self.loaded_periods.add(db_period)
    
    def add_vector(
        self,
        period: str,
        vector: List[float],
        start_date: str,
        end_date: str,
        news_id: Optional[int] = None,
    ) -> bool:
        """
        添加收益率向量到指定期限的索引
        
        Args:
            period: 期限，如 "10年"
            vector: 标准化后的收益率变化向量（长度必须为14）
            start_date: 起始日期 (YYYY-MM-DD)
            end_date: 结束日期 (YYYY-MM-DD)
            news_id: 关联的新闻ID（可选）
        
        Returns:
            是否添加成功
        """
        # 转换期限格式
        if period in PERIOD_MAP:
            db_period = PERIOD_MAP[period]
        elif period in PERIOD_REVERSE_MAP:
            db_period = period
        else:
            raise ValueError(f"未知期限: {period}")
        
        # 验证向量长度
        if len(vector) != self.dim:
            raise ValueError(f"向量长度必须为 {self.dim}，实际为 {len(vector)}")
        
        # 加载索引
        self._load_period_index(db_period)
        
        # 检查是否已存在（基于日期范围）
        for meta in self.metadata[db_period]:
            if meta["start_date"] == start_date and meta["end_date"] == end_date:
                # 已存在，更新元数据
                meta["news_id"] = news_id
                return False
        
        # 转换为numpy数组并确保为float32
        vec_array = np.array([vector], dtype=np.float32)
        
        # 添加到索引
        self.indices[db_period].add(vec_array)
        
        # 添加元数据
        self.metadata[db_period].append({
            "start_date": start_date,
            "end_date": end_date,
            "news_id": news_id,
        })
        
        return True
    
    def search(
        self,
        period: str,
        query_vector: List[float],
        top_k: int = 5,
        exclude_dates: Optional[Tuple[str, str]] = None,
    ) -> List[Dict]:
        """
        在指定期限的索引中搜索相似向量
        
        Args:
            period: 期限，如 "10年"
            query_vector: 查询向量（长度必须为14，已标准化）
            top_k: 返回前k个最相似的结果
            exclude_dates: 排除的日期范围 (start_date, end_date)，可选
        
        Returns:
            [
                {
                    "start_date": str,
                    "end_date": str,
                    "similarity_score": float,
                    "news_id": Optional[int]
                },
                ...
            ]
        """
        # 转换期限格式
        if period in PERIOD_MAP:
            db_period = PERIOD_MAP[period]
        elif period in PERIOD_REVERSE_MAP:
            db_period = period
        else:
            raise ValueError(f"未知期限: {period}")
        
        # 验证向量长度
        if len(query_vector) != self.dim:
            raise ValueError(f"查询向量长度必须为 {self.dim}，实际为 {len(query_vector)}")
        
        # 加载索引
        self._load_period_index(db_period)
        
        if self.indices[db_period].ntotal == 0:
            return []
        
        # 转换为numpy数组
        query_array = np.array([query_vector], dtype=np.float32)
        
        # 搜索（使用内积，因为向量已L2标准化，内积 = 余弦相似度）
        scores, idxs = self.indices[db_period].search(query_array, top_k * 2)  # 多取一些，后续过滤
        
        results = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx == -1 or idx >= len(self.metadata[db_period]):
                continue
            
            meta = self.metadata[db_period][idx]
            
            # 排除指定日期范围
            if exclude_dates:
                if meta["start_date"] == exclude_dates[0] and meta["end_date"] == exclude_dates[1]:
                    continue
            
            # 内积范围是[-1, 1]，转换为[0, 1]范围的相似度
            similarity = max(0.0, min(1.0, (float(score) + 1) / 2))
            
            results.append({
                "start_date": meta["start_date"],
                "end_date": meta["end_date"],
                "similarity_score": round(similarity, 4),
                "news_id": meta.get("news_id"),
            })
        
        # 按相似度排序并返回top_k
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return results[:top_k]
    
    def save(self, period: Optional[str] = None):
        """
        保存指定期限或所有期限的索引和元数据
        
        Args:
            period: 期限，如 "10年"。如果为None，保存所有已加载的期限
        """
        periods_to_save = [period] if period else list(self.loaded_periods)
        
        for db_period in periods_to_save:
            if db_period not in self.indices:
                continue
            
            index_path = self._get_index_path(db_period)
            metadata_path = self._get_metadata_path(db_period)
            
            # 保存索引
            faiss.write_index(self.indices[db_period], str(index_path))
            
            # 保存元数据
            with open(metadata_path, "w", encoding="utf-8") as f:
                json.dump(self.metadata[db_period], f, ensure_ascii=False, indent=2)
    
    def size(self, period: str) -> int:
        """获取指定期限的向量数量"""
        # 转换期限格式
        if period in PERIOD_MAP:
            db_period = PERIOD_MAP[period]
        elif period in PERIOD_REVERSE_MAP:
            db_period = period
        else:
            raise ValueError(f"未知期限: {period}")
        
        self._load_period_index(db_period)
        return self.indices[db_period].ntotal
    
    def clear(self, period: Optional[str] = None):
        """
        清空指定期限或所有期限的索引
        
        Args:
            period: 期限，如 "10年"。如果为None，清空所有期限
        """
        if period:
            # 转换期限格式
            if period in PERIOD_MAP:
                db_period = PERIOD_MAP[period]
            elif period in PERIOD_REVERSE_MAP:
                db_period = period
            else:
                raise ValueError(f"未知期限: {period}")
            
            if db_period in self.indices:
                self.indices[db_period] = faiss.IndexFlatIP(self.dim)
                self.metadata[db_period] = []
                self.loaded_periods.discard(db_period)
        else:
            # 清空所有
            self.indices.clear()
            self.metadata.clear()
            self.loaded_periods.clear()

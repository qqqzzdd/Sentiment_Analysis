"""
收益率相似度计算模块
基于逐日走势的余弦相似度
"""

import sqlite3
import json
import numpy as np
from typing import List, Dict, Optional, Tuple
from backend.config import DB_PATH, PERIOD_MAP, PERIOD_REVERSE_MAP
from backend.yield_db import (
    get_yield_series,
    calculate_daily_changes,
    calculate_relative_changes,
    get_trend_feature,
    get_trading_date_before,
    get_trading_date_after,
)
from backend.yield_vector_store import YieldVectorStore, YIELD_WINDOW_SIZE


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """
    计算两个向量的余弦相似度

    Args:
        vec1: 向量1
        vec2: 向量2（必须与vec1长度相同）

    Returns:
        余弦相似度 [0, 1]
    """
    if len(vec1) != len(vec2):
        raise ValueError(f"向量长度不匹配: {len(vec1)} vs {len(vec2)}")

    if len(vec1) == 0:
        return 0.0

    # 转换为numpy数组
    v1 = np.array(vec1)
    v2 = np.array(vec2)

    # 计算点积和范数
    dot_product = np.dot(v1, v2)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)

    if norm1 == 0 or norm2 == 0:
        return 0.0

    similarity = dot_product / (norm1 * norm2)

    # 确保返回值在[0, 1]范围内（余弦相似度范围是[-1, 1]，但我们归一化到[0, 1]）
    return max(0.0, min(1.0, (similarity + 1) / 2))


def find_similar_periods(
    start_date: str,
    end_date: str,
    period: str,
    top_k: int = 5,
    min_similarity: float = 0.0,
) -> List[Dict]:
    """
    查找与指定时间段相似的收益率走势（使用向量数据库）

    Args:
        start_date: 查询开始日期 (YYYY-MM-DD)
        end_date: 查询结束日期 (YYYY-MM-DD)
        period: 期限，如 "10年"
        top_k: 返回前k个最相似的结果
        min_similarity: 最小相似度阈值

    Returns:
        [
            {
                "date_range": {"start": str, "end": str},
                "period": str,
                "similarity_score": float,
                "news_ids": List[int]
            },
            ...
        ]
    """
    # 转换期限格式
    if period in PERIOD_MAP:
        db_period = PERIOD_MAP[period]
    elif period in PERIOD_REVERSE_MAP:
        db_period = period
        period = PERIOD_REVERSE_MAP[period]
    else:
        raise ValueError(f"未知期限: {period}")

    # 获取查询时间段的收益率序列（必须是14个交易日）
    query_yields = get_yield_series(start_date, end_date, db_period)

    if len(query_yields) != YIELD_WINDOW_SIZE:
        return []

    # 计算相对于起始日的标准化变化向量
    query_vector, _ = calculate_relative_changes(query_yields, normalize=True)

    if len(query_vector) != YIELD_WINDOW_SIZE:
        return []

    # 使用向量数据库搜索
    store = YieldVectorStore()
    results = store.search(
        period,
        query_vector,
        top_k=top_k * 2,  # 多取一些，后续过滤
        exclude_dates=(start_date, end_date),
    )

    # 过滤最小相似度并获取新闻ID
    candidates = []
    for result in results:
        if result["similarity_score"] < min_similarity:
            continue

        # 查找该时间段内的新闻ID
        news_ids = get_news_ids_in_range(result["start_date"], result["end_date"])

        candidates.append(
            {
                "date_range": {
                    "start": result["start_date"],
                    "end": result["end_date"],
                },
                "period": period,
                "similarity_score": result["similarity_score"],
                "news_ids": news_ids,
            }
        )

    # 按相似度排序，返回top_k
    candidates.sort(key=lambda x: x["similarity_score"], reverse=True)
    return candidates[:top_k]


def get_news_ids_in_range(start_date: str, end_date: str) -> List[int]:
    """获取指定日期范围内的新闻ID列表"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute(
        """
        SELECT id FROM news
        WHERE publish_date >= ? AND publish_date <= ?
        ORDER BY publish_time ASC
    """,
        (start_date, end_date),
    )

    news_ids = [row[0] for row in cur.fetchall()]
    conn.close()

    return news_ids


def compute_news_yield_features(
    news_id: int, period: str, window_after: int = YIELD_WINDOW_SIZE
) -> Optional[Dict]:
    """
    计算新闻的收益率走势特征
    仅使用事件发生后前14个交易日的收益率数据

    Args:
        news_id: 新闻ID
        period: 期限，如 "10年"
        window_after: 新闻发布后N个交易日（默认14）

    Returns:
        {
            "period": str,
            "window_after": int,
            "relative_changes": List[float],  # 标准化后的相对变化向量
            "norm": float,  # 标准化前的L2范数
            "period_start": str,  # 事件发生日（第0日）
            "period_end": str  # 第14个交易日
        } or None
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 获取新闻发布日期
    cur.execute("SELECT publish_date FROM news WHERE id = ?", (news_id,))
    row = cur.fetchone()

    if not row:
        conn.close()
        return None

    publish_date = row[0]

    # 事件发生日作为窗口起始日（第0日）
    period_start = publish_date

    # 获取事件发生后第14个交易日（不包括起始日，所以是第14个交易日）
    period_end = get_trading_date_after(publish_date, window_after)

    if not period_end:
        conn.close()
        return None  # 无法找到足够的交易日

    # 转换期限格式
    if period in PERIOD_MAP:
        db_period = PERIOD_MAP[period]
    elif period in PERIOD_REVERSE_MAP:
        db_period = period
    else:
        conn.close()
        return None

    # 获取收益率序列（从起始日到第14个交易日，共15个数据点）
    # 包括：起始日（第0日）+ 后续14个交易日（第1日到第14日）
    yields = get_yield_series(period_start, period_end, db_period)

    # 确保有15个数据点（起始日 + 后续14个交易日）
    if len(yields) != YIELD_WINDOW_SIZE + 1:
        conn.close()
        return None

    # 计算相对于起始日（第0日）的标准化变化向量
    # calculate_relative_changes会计算所有点相对于起始日的变化
    # 包括起始日自身（为0）和后续14个交易日
    all_changes, norm = calculate_relative_changes(yields, normalize=True)

    # 提取从第1个交易日到第14个交易日的变化（去掉起始日自身，第0个元素）
    # 向量长度应该是14（表示第1日到第14日相对于第0日的变化）
    relative_changes = all_changes[1 : YIELD_WINDOW_SIZE + 1]

    if len(relative_changes) != YIELD_WINDOW_SIZE:
        conn.close()
        return None

    result = {
        "period": period,
        "window_after": window_after,
        "relative_changes": relative_changes,
        "norm": norm,
        "period_start": period_start,
        "period_end": period_end,
    }

    # 保存到向量数据库
    store = YieldVectorStore()
    try:
        store.add_vector(
            period, relative_changes, period_start, period_end, news_id=news_id
        )
        store.save(period)
    except Exception as e:
        print(f"⚠ 保存收益率向量失败: news_id={news_id}, period={period}, {e}")

    conn.close()

    return result


def find_similar_news_by_yield(
    news_id: int,
    period: str,
    top_k: int = 5,
    window_after: int = YIELD_WINDOW_SIZE,
) -> List[Dict]:
    """
    基于收益率走势查找相似新闻（使用向量数据库）

    Args:
        news_id: 查询新闻ID
        period: 期限，如 "10年"
        top_k: 返回前k个最相似的结果
        window_after: 新闻发布后N个交易日（默认14）

    Returns:
        [
            {
                "news_id": int,
                "yield_similarity": float,
                "period": str
            },
            ...
        ]
    """
    # 获取查询新闻的收益率特征
    query_feature = compute_news_yield_features(news_id, period, window_after)

    if not query_feature:
        return []

    query_vector = query_feature["relative_changes"]

    # 获取查询新闻的日期范围
    query_start = query_feature["period_start"]
    query_end = query_feature["period_end"]

    # 使用向量数据库搜索
    store = YieldVectorStore()
    results = store.search(
        period,
        query_vector,
        top_k=top_k * 2,  # 多取一些，后续过滤
        exclude_dates=(query_start, query_end),
    )

    # 过滤并提取新闻ID
    candidates = []
    for result in results:
        candidate_news_id = result.get("news_id")
        if candidate_news_id is None or candidate_news_id == news_id:
            continue

        candidates.append(
            {
                "news_id": candidate_news_id,
                "yield_similarity": result["similarity_score"],
                "period": period,
            }
        )

    # 按相似度排序，返回top_k
    candidates.sort(key=lambda x: x["yield_similarity"], reverse=True)
    return candidates[:top_k]


def compute_multi_similarity(
    news_id: int,
    period: str,
    text_weight: float = 0.6,
    yield_weight: float = 0.4,
    top_k: int = 5,
    window_after: int = YIELD_WINDOW_SIZE,
) -> List[Dict]:
    """
    计算新闻的多维相似度（文本 + 收益率走势）

    Args:
        news_id: 查询新闻ID
        period: 期限，如 "10年"
        text_weight: 文本相似度权重（默认0.6）
        yield_weight: 收益率相似度权重（默认0.4）
        top_k: 返回前k个最相似的结果
        window_after: 新闻发布后N个交易日（默认14）

    Returns:
        [
            {
                "news_id": int,
                "text_similarity": float,
                "yield_similarity": float,
                "combined_similarity": float,
                "period": str
            },
            ...
        ]
    """
    from backend.vector_store import FaissStore

    # 1. 获取文本相似度（使用现有的FAISS）
    store = FaissStore()

    # 获取查询新闻内容
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT content FROM news WHERE id = ?", (news_id,))
    row = cur.fetchone()
    conn.close()

    if not row:
        return []

    query_content = row[0]

    # FAISS文本相似度搜索
    text_results = store.search(query_content, top_k=top_k * 2)  # 多取一些，后续过滤

    # 2. 获取收益率相似度
    yield_results = find_similar_news_by_yield(news_id, period, top_k * 2, window_after)

    # 3. 合并结果
    # 创建收益率相似度字典
    yield_sim_dict = {r["news_id"]: r["yield_similarity"] for r in yield_results}

    # 合并相似度
    combined_results = []

    # 批量查询新闻的标题和发布日期
    candidate_ids = []
    for text_result in text_results:
        candidate_id = text_result["news_id"]
        if candidate_id != news_id:
            candidate_ids.append(candidate_id)

    # 查询所有候选新闻的标题和发布日期
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    news_info = {}
    if candidate_ids:
        placeholders = ",".join(["?"] * len(candidate_ids))
        cur.execute(
            f"SELECT id, title, publish_date FROM news WHERE id IN ({placeholders})",
            candidate_ids,
        )
        for row in cur.fetchall():
            news_info[row[0]] = {
                "title": row[1],
                "publish_date": row[2] if row[2] else "",
            }
    conn.close()

    for text_result in text_results:
        candidate_id = text_result["news_id"]

        if candidate_id == news_id:
            continue  # 排除自己

        text_sim = text_result["score"]
        yield_sim = yield_sim_dict.get(candidate_id, 0.0)

        # 组合相似度
        combined_sim = text_weight * text_sim + yield_weight * yield_sim

        # 获取新闻信息
        info = news_info.get(candidate_id, {"title": "", "publish_date": ""})

        combined_results.append(
            {
                "news_id": candidate_id,
                "text_similarity": round(text_sim, 4),
                "yield_similarity": round(yield_sim, 4),
                "combined_similarity": round(combined_sim, 4),
                "period": period,
                "title": info["title"],
                "publish_date": info["publish_date"],
            }
        )

    # 按组合相似度排序，返回top_k
    combined_results.sort(key=lambda x: x["combined_similarity"], reverse=True)
    return combined_results[:top_k]

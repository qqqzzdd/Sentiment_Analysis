"""
收益率相似度计算模块
支持高效的向量化相似度计算，适用于10k+事件规模
"""

import sqlite3
import json
import numpy as np
from typing import List, Dict, Optional, Tuple
from sklearn.metrics.pairwise import cosine_similarity
from backend.yield_db import (
    get_db_connection,
    get_event_yield_window,
    calculate_daily_changes,
    convert_period_to_db,
)
from backend.config import PERIOD_MAP


def cosine_similarity_vec(vec1: List[float], vec2: List[float]) -> float:
    """
    计算两个向量的余弦相似度

    参数:
        vec1, vec2: 向量列表

    返回:
        相似度分数 [0, 1]
    """
    if len(vec1) != len(vec2):
        raise ValueError(f"向量长度不匹配: {len(vec1)} vs {len(vec2)}")

    if len(vec1) == 0:
        return 0.0

    vec1_arr = np.array(vec1, dtype=np.float32)
    vec2_arr = np.array(vec2, dtype=np.float32)

    # 计算余弦相似度
    dot_product = np.dot(vec1_arr, vec2_arr)
    norm1 = np.linalg.norm(vec1_arr)
    norm2 = np.linalg.norm(vec2_arr)

    if norm1 == 0 or norm2 == 0:
        return 0.0

    similarity = dot_product / (norm1 * norm2)

    # 归一化到 [0, 1]（余弦相似度范围是 [-1, 1]）
    return (similarity + 1) / 2


def compute_event_feature_vector(
    event_id: int, period: str, window_before: int = 14, window_after: int = 0
) -> Optional[Dict]:
    """
    计算事件的特征向量（逐日变化序列）

    优化：如果同一天已有特征向量，直接复用，避免重复计算

    参数:
        event_id: 事件ID
        period: 期限，如 "10年"
        window_before: 事件前N个交易日
        window_after: 事件后N个交易日（用于事件研究，相似度计算通常只用前14天）

    返回:
        {
            "event_id": int,
            "period": str,
            "window_before": int,
            "window_after": int,
            "feature_vector": List[float],  # 逐日变化序列
            "norm": float,
            "window_start_date": str,
            "window_end_date": str
        }
    """
    # 获取事件日期
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT event_date FROM events WHERE event_id = ?", (event_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    event_date = row[0]

    # ⭐ 优化：先检查同一天是否已有特征向量（避免重复计算）
    existing_feature = load_event_feature_by_date(
        event_date, period, window_before, window_after
    )
    if existing_feature:
        # 复用已有特征向量，但更新event_id为当前事件
        existing_feature["event_id"] = event_id
        return existing_feature

    # 如果不存在，才进行计算
    # 获取事件前后收益率窗口
    yield_data, window_start, window_end = get_event_yield_window(
        event_date, window_before, window_after, period
    )

    if (
        not yield_data
        or window_start is None
        or window_end is None
        or len(yield_data) < 2
    ):
        return None

    # 提取收益率序列
    yield_values = [d["value"] for d in yield_data]

    # 计算逐日变化序列
    changes, norm = calculate_daily_changes(yield_values)

    return {
        "event_id": event_id,
        "period": period,
        "window_before": window_before,
        "window_after": window_after,
        "feature_vector": changes,
        "norm": norm,
        "window_start_date": window_start,
        "window_end_date": window_end,
    }


def save_event_feature(feature: Dict):
    """
    保存事件特征向量到数据库

    优化：为同一天的所有事件保存相同的特征向量，避免重复存储
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 获取当前事件的event_date
    cursor.execute(
        "SELECT event_date FROM events WHERE event_id = ?", (feature["event_id"],)
    )
    row = cursor.fetchone()

    if not row:
        conn.close()
        return

    event_date = row[0]

    # 获取同一天的所有event_id
    cursor.execute("SELECT event_id FROM events WHERE event_date = ?", (event_date,))
    same_date_event_ids = [row[0] for row in cursor.fetchall()]

    db_period = convert_period_to_db(feature["period"])

    # 为同一天的所有事件保存相同的特征向量
    for event_id in same_date_event_ids:
        cursor.execute(
            """
            INSERT OR REPLACE INTO event_features 
            (event_id, period, window_before, window_after, feature_vector, norm, 
             window_start_date, window_end_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                event_id,
                db_period,
                feature["window_before"],
                feature["window_after"],
                json.dumps(feature["feature_vector"]),
                feature["norm"],
                feature["window_start_date"],
                feature["window_end_date"],
            ),
        )

    conn.commit()
    conn.close()


def load_event_feature(
    event_id: int, period: str, window_before: int = 14, window_after: int = 0
) -> Optional[Dict]:
    """
    从数据库加载事件特征向量
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    db_period = convert_period_to_db(period)

    cursor.execute(
        """
        SELECT feature_vector, norm, window_start_date, window_end_date
        FROM event_features
        WHERE event_id = ? AND period = ? AND window_before = ? AND window_after = ?
    """,
        (event_id, db_period, window_before, window_after),
    )

    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        "event_id": event_id,
        "period": period,
        "window_before": window_before,
        "window_after": window_after,
        "feature_vector": json.loads(row[0]),
        "norm": row[1],
        "window_start_date": row[2],
        "window_end_date": row[3],
    }


def load_event_feature_by_date(
    event_date: str, period: str, window_before: int = 14, window_after: int = 0
) -> Optional[Dict]:
    """
    根据event_date查找同一天的特征向量（避免重复计算）

    同一天的所有事件，收益率特征向量应该完全相同，所以只需要计算一次

    参数:
        event_date: 事件日期
        period: 期限
        window_before: 窗口大小
        window_after: 后窗口大小

    返回:
        特征向量字典，如果不存在则返回None
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    db_period = convert_period_to_db(period)

    # 查找同一天是否有已计算的特征向量
    cursor.execute(
        """
        SELECT ef.event_id, ef.feature_vector, ef.norm, ef.window_start_date, ef.window_end_date
        FROM event_features ef
        JOIN events e ON ef.event_id = e.event_id
        WHERE e.event_date = ? AND ef.period = ? AND ef.window_before = ? AND ef.window_after = ?
        LIMIT 1
    """,
        (event_date, db_period, window_before, window_after),
    )

    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        "event_id": row[0],  # 返回找到的event_id（可能是同一天的其他事件）
        "period": period,
        "window_before": window_before,
        "window_after": window_after,
        "feature_vector": json.loads(row[1]),
        "norm": row[2],
        "window_start_date": row[3],
        "window_end_date": row[4],
    }


def compute_all_event_features(
    period: str = "10年",
    window_before: int = 14,
    window_after: int = 0,
    batch_size: int = 100,
):
    """
    批量计算所有事件的特征向量（用于预计算）

    参数:
        period: 期限
        window_before: 事件前窗口大小
        window_after: 事件后窗口大小
        batch_size: 批处理大小
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 获取所有事件ID
    cursor.execute("SELECT event_id FROM events ORDER BY event_id")
    event_ids = [row[0] for row in cursor.fetchall()]
    conn.close()

    total = len(event_ids)
    print(f"📊 开始计算 {total} 个事件的特征向量...")
    print(f"   期限: {period}, 窗口: 前{window_before}天, 后{window_after}天")

    computed = 0
    failed = 0

    for i in range(0, total, batch_size):
        batch = event_ids[i : i + batch_size]

        for event_id in batch:
            try:
                feature = compute_event_feature_vector(
                    event_id, period, window_before, window_after
                )

                if feature:
                    save_event_feature(feature)
                    computed += 1
                else:
                    failed += 1
            except Exception as e:
                print(f"⚠️  事件 {event_id} 计算失败: {e}")
                failed += 1

        if (i + batch_size) % 1000 == 0:
            print(f"   进度: {i + batch_size}/{total} ({computed} 成功, {failed} 失败)")

    print(f"✅ 特征向量计算完成: {computed} 成功, {failed} 失败")


def find_similar_events_vectorized(
    query_event_id: int,
    period: str = "10年",
    window_before: int = 14,
    top_k: int = 10,
    min_similarity: float = 0.0,
) -> List[Dict]:
    """
    使用向量化方法查找相似事件（高效，适用于10k+规模）

    参数:
        query_event_id: 查询事件ID
        period: 期限
        window_before: 窗口大小
        top_k: 返回前k个最相似的结果
        min_similarity: 最小相似度阈值

    返回:
        [{"event_id": int, "similarity": float, "window_start": str, "window_end": str}, ...]
    """
    # 加载查询事件的特征向量
    query_feature = load_event_feature(query_event_id, period, window_before, 0)

    if not query_feature:
        # 如果不存在，实时计算
        query_feature = compute_event_feature_vector(
            query_event_id, period, window_before, 0
        )
        if query_feature:
            save_event_feature(query_feature)

    if not query_feature:
        return []

    query_vec = np.array(query_feature["feature_vector"], dtype=np.float32)
    query_norm = query_feature["norm"]

    if query_norm == 0:
        return []

    # 从数据库加载所有事件的特征向量（相同期限和窗口大小）
    # ⭐ 优化：按event_date去重，避免同一天的事件重复计算相似度
    conn = get_db_connection()
    cursor = conn.cursor()

    db_period = convert_period_to_db(period)

    # 获取查询事件的event_date，用于排除同一天的事件
    cursor.execute(
        "SELECT event_date FROM events WHERE event_id = ?", (query_event_id,)
    )
    query_row = cursor.fetchone()
    query_event_date = query_row[0] if query_row else None

    # 按event_date分组，每个日期只取一个event_id作为代表
    cursor.execute(
        """
        SELECT DISTINCT e.event_date, ef.event_id, ef.feature_vector, ef.norm, 
               ef.window_start_date, ef.window_end_date
        FROM event_features ef
        JOIN events e ON ef.event_id = e.event_id
        WHERE ef.period = ? AND ef.window_before = ? AND ef.window_after = 0
        AND e.event_date != COALESCE(?, '')
        ORDER BY e.event_date, ef.event_id
    """,
        (db_period, window_before, query_event_date),
    )

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return []

    # 向量化计算相似度
    event_ids = []
    feature_vectors = []
    norms = []
    window_info = []
    seen_dates = set()  # 用于去重，确保每个日期只计算一次

    for row in rows:
        event_date, event_id, vec_json, norm, start_date, end_date = row

        # ⭐ 按event_date去重：同一天只计算一次
        if event_date in seen_dates:
            continue
        seen_dates.add(event_date)

        try:
            vec = np.array(json.loads(vec_json), dtype=np.float32)

            # 确保向量长度一致
            if len(vec) == len(query_vec):
                event_ids.append(event_id)
                feature_vectors.append(vec)
                norms.append(norm)
                window_info.append((start_date, end_date))
        except:
            continue

    if not feature_vectors:
        return []

    # 批量计算余弦相似度
    feature_matrix = np.array(feature_vectors, dtype=np.float32)

    # 计算点积
    dot_products = np.dot(feature_matrix, query_vec)

    # 计算相似度
    similarities = []
    for i, (dot, norm) in enumerate(zip(dot_products, norms)):
        if norm == 0:
            sim = 0.0
        else:
            sim = dot / (query_norm * norm)
            # 归一化到 [0, 1]
            sim = (sim + 1) / 2

        if sim >= min_similarity:
            similarities.append(
                {
                    "event_id": event_ids[i],
                    "similarity": float(sim),
                    "window_start": window_info[i][0],
                    "window_end": window_info[i][1],
                }
            )

    # 按相似度排序
    similarities.sort(key=lambda x: x["similarity"], reverse=True)

    return similarities[:top_k]


def find_similar_periods(
    start_date: str, end_date: str, period: str, top_k: int = 5
) -> List[Dict]:
    """
    查找与指定时间段相似的收益率走势（用于API）

    参数:
        start_date: 开始日期
        end_date: 结束日期
        period: 期限
        top_k: 返回前k个结果

    返回:
        [{"date_range": {"start": str, "end": str}, "period": str, "similarity_score": float, ...}, ...]
    """
    from backend.yield_db import get_yield_series, convert_period_to_db

    # 获取查询时间段的收益率数据
    query_data = get_yield_series(start_date, end_date, period)

    if len(query_data) < 2:
        return []

    query_values = [d["value"] for d in query_data]
    query_changes, query_norm = calculate_daily_changes(query_values)

    if query_norm == 0:
        return []

    query_vec = np.array(query_changes, dtype=np.float32)

    # 从数据库查找所有可能的窗口（滑动窗口）
    conn = get_db_connection()
    cursor = conn.cursor()

    db_period = convert_period_to_db(period)
    window_size = len(query_data)

    # 获取所有可能的窗口
    cursor.execute(
        """
        SELECT DISTINCT date
        FROM yield_data
        WHERE period = ?
        ORDER BY date ASC
    """,
        (db_period,),
    )

    all_dates = [row[0] for row in cursor.fetchall()]

    similarities = []

    # 滑动窗口查找相似时间段
    for i in range(len(all_dates) - window_size + 1):
        window_start = all_dates[i]
        window_end = all_dates[i + window_size - 1]

        # 跳过查询时间段本身
        if window_start == start_date and window_end == end_date:
            continue

        # 获取该窗口的收益率数据
        window_data = get_yield_series(window_start, window_end, period)

        if len(window_data) != window_size:
            continue

        window_values = [d["value"] for d in window_data]
        window_changes, window_norm = calculate_daily_changes(window_values)

        if window_norm == 0:
            continue

        # 计算相似度
        window_vec = np.array(window_changes, dtype=np.float32)
        dot = np.dot(window_vec, query_vec)
        sim = dot / (query_norm * window_norm)
        sim = (sim + 1) / 2  # 归一化

        similarities.append(
            {
                "date_range": {"start": window_start, "end": window_end},
                "period": period,
                "similarity_score": float(sim),
                "daily_changes": window_changes,
            }
        )

    conn.close()

    # 按相似度排序
    similarities.sort(key=lambda x: x["similarity_score"], reverse=True)

    return similarities[:top_k]


def compute_multi_similarity(
    news_id: int,
    period: str = "10年",
    text_weight: float = 0.6,
    yield_weight: float = 0.4,
    top_k: int = 5,
    window_after: int = 14,
) -> List[Dict]:
    """
    计算新闻的多维相似度（文本 + 收益率走势）
    """

    import time
    import numpy as np
    from backend.vector_store import get_faiss_store

    def _now():
        return time.perf_counter()

    t0 = _now()
    print(f"[TIME] compute_multi_similarity start | news_id={news_id}")

    # ========== 1. FAISS 文本相似度 ==========
    t_faiss = _now()
    store = get_faiss_store()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT content FROM news WHERE id = ?", (news_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        print("[TIME] query news not found")
        return []

    query_content = row[0]

    candidate_count = max(top_k * 10, 20)
    text_results = store.search(query_content, top_k=candidate_count)
    text_results = [r for r in text_results if r["news_id"] != news_id]

    print(
        f"[TIME] FAISS search = {_now() - t_faiss:.3f}s | "
        f"candidates={len(text_results)}"
    )

    if not text_results:
        return []

    # ========== 2. 查询新闻 event_id ==========
    t_event = _now()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT event_id FROM events WHERE news_id = ?", (news_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        print("[TIME] no event_id for query news")
        return []

    query_event_id = row[0]
    print(f"[TIME] load query event_id = {_now() - t_event:.3f}s")

    # ========== 3. 查询新闻特征 ==========
    t_query_feat = _now()
    query_feature = load_event_feature(
        query_event_id, period, window_before=14, window_after=0
    )
    print(
        f"[TIME] load query feature = {_now() - t_query_feat:.3f}s | "
        f"hit={bool(query_feature)}"
    )

    if not query_feature:
        t_compute_q = _now()
        query_feature = compute_event_feature_vector(
            query_event_id, period, window_before=14, window_after=0
        )
        print(f"[TIME] compute query feature = {_now() - t_compute_q:.3f}s")

        if query_feature:
            save_event_feature(query_feature)

    if not query_feature:
        return []

    query_vec = np.array(query_feature["feature_vector"], dtype=np.float32)
    query_norm = query_feature["norm"]
    if query_norm == 0:
        return []

    # ========== 4. 批量加载候选 event 信息 ==========
    t_events = _now()
    candidate_news_ids = [r["news_id"] for r in text_results]
    placeholders = ",".join(["?"] * len(candidate_news_ids))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"""
        SELECT news_id, event_id, event_date
        FROM events
        WHERE news_id IN ({placeholders})
        """,
        candidate_news_ids,
    )

    news_to_event_info = {}
    for row in cursor.fetchall():
        nid, eid, edate = row
        news_to_event_info[nid] = {"event_id": eid, "event_date": edate}

    conn.close()
    print(
        f"[TIME] load candidate events = {_now() - t_events:.3f}s | "
        f"rows={len(news_to_event_info)}"
    )

    # ========== 5. 收益率相似度循环（重点） ==========
    t_loop = _now()
    combined_results = []
    date_to_yield_sim = {}

    cnt_feature_load = 0
    cnt_feature_compute = 0

    for text_result in text_results:
        candidate_news_id = text_result["news_id"]
        text_sim = text_result["score"]

        event_info = news_to_event_info.get(candidate_news_id)

        if not event_info:
            yield_sim = 0.0
        else:
            candidate_event_id = event_info["event_id"]
            candidate_event_date = event_info["event_date"]

            if candidate_event_date in date_to_yield_sim:
                yield_sim = date_to_yield_sim[candidate_event_date]
            else:
                candidate_feature = load_event_feature(
                    candidate_event_id,
                    period,
                    window_before=14,
                    window_after=0,
                )

                if candidate_feature:
                    cnt_feature_load += 1
                else:
                    cnt_feature_compute += 1
                    candidate_feature = compute_event_feature_vector(
                        candidate_event_id,
                        period,
                        window_before=14,
                        window_after=0,
                    )
                    if candidate_feature:
                        save_event_feature(candidate_feature)

                if not candidate_feature:
                    yield_sim = 0.0
                else:
                    candidate_vec = np.array(
                        candidate_feature["feature_vector"], dtype=np.float32
                    )
                    candidate_norm = candidate_feature["norm"]

                    if len(candidate_vec) != len(query_vec) or candidate_norm == 0:
                        yield_sim = 0.0
                    else:
                        dot = np.dot(candidate_vec, query_vec)
                        cos_sim = dot / (query_norm * candidate_norm)
                        yield_sim = (cos_sim + 1) / 2

                date_to_yield_sim[candidate_event_date] = yield_sim

        combined_sim = text_weight * text_sim + yield_weight * yield_sim

        combined_results.append(
            {
                "news_id": candidate_news_id,
                "text_similarity": float(text_sim),
                "yield_similarity": float(yield_sim),
                "combined_similarity": float(combined_sim),
            }
        )

    print(
        f"[TIME] yield similarity loop = {_now() - t_loop:.3f}s | "
        f"load_feature={cnt_feature_load}, "
        f"compute_feature={cnt_feature_compute}, "
        f"unique_dates={len(date_to_yield_sim)}"
    )

    # ========== 6. 排序 ==========
    t_sort = _now()
    combined_results.sort(key=lambda x: x["combined_similarity"], reverse=True)
    print(f"[TIME] sort results = {_now() - t_sort:.3f}s")

    # ========== 7. 加载标题 / 日期 ==========
    t_meta = _now()
    conn = get_db_connection()
    cursor = conn.cursor()

    for result in combined_results[:top_k]:
        cursor.execute(
            "SELECT title, publish_date FROM news WHERE id = ?",
            (result["news_id"],),
        )
        row = cursor.fetchone()
        result["title"] = row[0] if row and row[0] else ""
        result["publish_date"] = row[1] if row and row[1] else ""

    conn.close()
    print(f"[TIME] load news meta = {_now() - t_meta:.3f}s")

    print(f"[TIME] TOTAL = {_now() - t0:.3f}s")

    return combined_results[:top_k]


def compute_news_yield_features(
    news_id: int, period: str = "10年", window_after: int = 14
) -> Optional[Dict]:
    """
    计算新闻的收益率特征（用于前端绘图）

    返回:
        {
            "period_start": str,
            "period_end": str,
            "relative_changes": List[float],
            ...
        }
    """
    # 找到对应的event_id
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT event_id FROM events WHERE news_id = ?", (news_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    event_id = row[0]

    # 计算特征（前14天 + 后N天）
    feature = compute_event_feature_vector(
        event_id, period, window_before=14, window_after=window_after
    )

    if not feature:
        return None

    return {
        "period_start": feature["window_start_date"],
        "period_end": feature["window_end_date"],
        "relative_changes": feature["feature_vector"],
    }

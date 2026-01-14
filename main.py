from fastapi import FastAPI, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import pandas as pd
import sqlite3
from datetime import datetime
from backend.vector_store import FaissStore
from pathlib import Path
from backend.config import DB_PATH, BOND_XLSX
from backend.yield_similarity import find_similar_periods, compute_multi_similarity
from backend.yield_db import get_yield_series
from backend.config import PERIOD_MAP

store = FaissStore()

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"


app = FastAPI(title="Bond Yield Backend")


# 运行命令
# uvicorn backend:app --reload


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 工具函数 ----------


def get_db():
    return sqlite3.connect(DB_PATH)


# ---------- API ----------


@app.get("/api/yields")
def get_yields(start: str, end: str, type: str = Query("10年")):
    """从数据库获取收益率数据（使用新的Long Format表结构）"""
    # 使用新的 yield_db 模块
    from backend.yield_db import get_yield_series

    try:
        data = get_yield_series(start, end, type)
        return data
    except Exception as e:
        # 如果表不存在，返回错误信息
        return {
            "error": f"数据库表不存在或数据未初始化: {str(e)}. 请运行 python init_yield_db.py 初始化数据库"
        }


@app.get("/api/news")
def get_news(date: str = Query(...)):
    conn = get_db()
    cur = conn.cursor()

    # 使用 LEFT JOIN，即使没有 analysis 数据也能返回新闻
    # 使用 publish_date 字段进行匹配（更可靠）
    cur.execute(
        """
        SELECT n.id, n.title, n.publish_time, 
               COALESCE(a.direction, '中性') as direction,
               COALESCE(a.horizon, '短期') as horizon,
               COALESCE(a.reason, '待分析') as reason,
               COALESCE(a.model, 'default') as model
        FROM news n
        LEFT JOIN analysis a ON a.news_id = n.id AND a.model = 'default'
        WHERE n.publish_date = ?
        ORDER BY n.publish_time ASC
        """,
        (date,),
    )

    rows = cur.fetchall()
    conn.close()

    return [
        {
            "id": r[0],
            "title": r[1],
            "publish_time": r[2],
            "direction": r[3],
            "horizon": r[4],
            "reason": r[5],
            "model": r[6],
        }
        for r in rows
    ]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/news/similar")
def similar_news(news_id: int, top_k: int = 5):
    # 1️⃣ 查原新闻正文
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT content FROM news WHERE id=?", (news_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return []

    content = row[0]

    # 2️⃣ 生成 embedding
    query_emb = store.model.encode(
        [content],
        normalize_embeddings=True,
        convert_to_numpy=True,
    ).astype("float32")

    # 3️⃣ FAISS 相似搜索
    results = store.search_by_vector(query_emb, top_k + 1)

    out = []
    for r in results:
        nid = r["news_id"]
        score = r["score"]

        if nid == news_id:
            continue  # 排除自己

        cur.execute("SELECT title FROM news WHERE id=?", (nid,))
        row = cur.fetchone()
        if row:
            out.append({"news_id": nid, "score": round(score, 3), "title": row[0]})

        if len(out) >= top_k:
            break

    conn.close()
    return out


@app.get("/api/news/{news_id}")
def get_news_detail(news_id: int):
    conn = get_db()
    cur = conn.cursor()

    # 使用 LEFT JOIN 获取新闻和分析数据
    cur.execute(
        """
        SELECT
            n.id,
            n.title,
            n.publish_time,
            n.content,
            COALESCE(a.direction, '中性') as direction,
            COALESCE(a.horizon, '短期') as horizon,
            COALESCE(a.reason, '待分析') as reason,
            COALESCE(a.model, 'default') as model
        FROM news n
        LEFT JOIN analysis a ON a.news_id = n.id AND a.model = 'default'
        WHERE n.id = ?
        """,
        (news_id,),
    )

    row = cur.fetchone()
    if not row:
        conn.close()
        return {}

    # 查询关联的因子
    cur.execute(
        """
        SELECT
            f.code,
            f.name,
            f.category,
            nf.direction,
            nf.intensity,
            nf.driver,
            nf.evidence
        FROM news_factor nf
        JOIN factor f ON nf.factor_id = f.id
        WHERE nf.news_id = ? AND nf.model = ?
        ORDER BY nf.intensity DESC, f.code ASC
        """,
        (news_id, row[7] or "default"),
    )

    factor_rows = cur.fetchall()
    factors = [
        {
            "code": r[0],
            "name": r[1] or r[0],
            "category": r[2],
            "direction": r[3],
            "intensity": r[4] or 0.0,
            "driver": r[5],
            "evidence": r[6],
        }
        for r in factor_rows
    ]

    conn.close()

    return {
        "id": row[0],
        "title": row[1],
        "publish_time": row[2],
        "content": row[3],
        "direction": row[4],
        "horizon": row[5],
        "reason": row[6],
        "model": row[7],
        "factors": factors,
    }


# ---------- 新增API：收益率相似度搜索 ----------


class SimilarPeriodsRequest(BaseModel):
    start_date: str
    end_date: str
    periods: str  # 单一期限，如 "10年"
    top_k: int = 5


@app.post("/api/yields/similar")
def get_similar_periods(request: SimilarPeriodsRequest):
    """
    查找与指定时间段相似的收益率走势

    参数：
    - start_date: 开始日期 (YYYY-MM-DD)
    - end_date: 结束日期 (YYYY-MM-DD)
    - periods: 期限，如 "10年"
    - top_k: 返回前k个最相似的结果
    """
    try:
        results = find_similar_periods(
            start_date=request.start_date,
            end_date=request.end_date,
            period=request.periods,
            top_k=request.top_k,
        )
        return results
    except Exception as e:
        return {"error": str(e)}


# ---------- 新增API：新闻多维相似度 ----------


class MultiSimilarityRequest(BaseModel):
    news_id: int
    period: str = "10年"
    text_weight: float = 0.6
    yield_weight: float = 0.4
    top_k: int = 5
    window_after: int = 14


@app.post("/api/news/similar/multi")
def get_multi_similarity(request: MultiSimilarityRequest):
    """
    计算新闻的多维相似度（文本 + 收益率走势）

    参数：
    - news_id: 查询新闻ID
    - period: 期限，如 "10年"
    - text_weight: 文本相似度权重（默认0.6）
    - yield_weight: 收益率相似度权重（默认0.4）
    - top_k: 返回前k个最相似的结果
    - window_after: 新闻发布后N个交易日（默认14）
    """
    try:
        results = compute_multi_similarity(
            news_id=request.news_id,
            period=request.period,
            text_weight=request.text_weight,
            yield_weight=request.yield_weight,
            top_k=request.top_k,
            window_after=request.window_after,
        )
        return results
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/news/{news_id}/yield")
def get_news_yield_data(
    news_id: int,
    period: str = Query("10年"),
    window_after: int = Query(14),
):
    """
    获取新闻发布后的收益率数据

    用于前端绘制收益率走势图

    参数：
    - window_after: 新闻发布后N个交易日（默认14）
    """
    from backend.yield_similarity import compute_news_yield_features
    from backend.yield_db import get_yield_series

    feature = compute_news_yield_features(
        news_id=news_id,
        period=period,
        window_after=window_after,
    )

    if not feature:
        return {"error": "无法计算收益率特征"}

    # 获取新闻发布日期
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT publish_date FROM news WHERE id = ?", (news_id,))
    row = cur.fetchone()
    conn.close()

    publish_date = row[0] if row else None

    # 获取完整的收益率序列用于绘图
    data = get_yield_series(feature["period_start"], feature["period_end"], period)

    return {
        "news_id": news_id,
        "period": period,
        "publish_date": publish_date,
        "data": data,
        "relative_changes": feature["relative_changes"],
        "window_after": window_after,
    }

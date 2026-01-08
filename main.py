from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import sqlite3
from datetime import datetime
from backend.vector_store import FaissStore
from pathlib import Path
from backend.config import DB_PATH, BOND_XLSX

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


def load_bonds():
    df = pd.read_excel(BOND_XLSX)
    df.rename(columns={"日期": "date"}, inplace=True)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


# ---------- API ----------


@app.get("/api/yields")
def get_yields(start: str, end: str, type: str = Query("10年")):
    df = load_bonds()
    start_d = datetime.fromisoformat(start).date()
    end_d = datetime.fromisoformat(end).date()

    df = df[(df["date"] >= start_d) & (df["date"] <= end_d)]
    df = df.sort_values("date")

    return [{"date": r["date"].isoformat(), "value": r[type]} for _, r in df.iterrows()]


@app.get("/api/news")
def get_news(date: str = Query(...)):
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT n.id, n.title, n.publish_time, a.direction, a.horizon, a.reason
        FROM bond_yield_analysis a
        JOIN news n ON a.news_id = n.id
        WHERE date(n.publish_time) = ?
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

    cur.execute(
        """
        SELECT
            id,
            title,
            publish_time,
            content
        FROM news
        WHERE id = ?
        """,
        (news_id,),
    )

    row = cur.fetchone()
    conn.close()

    if not row:
        return {}

    return {
        "id": row[0],
        "title": row[1],
        "publish_time": row[2],
        "content": row[3],
    }

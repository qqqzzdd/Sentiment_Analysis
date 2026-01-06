from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import sqlite3
from datetime import datetime

DB_PATH = "data/bond_yield.db"
BOND_XLSX = "data/GovernmentBonds.xlsx"

app = FastAPI(title="Bond Yield Backend")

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

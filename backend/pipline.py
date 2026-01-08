import json
import sqlite3
import os
import re
from datetime import datetime
from backend.vector_store import FaissStore
from pathlib import Path
from backend.config import NEWS_PATH, ANALYSIS_PATH, DB_PATH

# from analyzer import analyze_bond_yield  # 先不用


# ---------- 时间清洗 ----------
def parse_publish_time(raw: str):
    """
    兼容：
    - 2025-12-29 11:14 星期一
    - 2025年12月31日 16:37:19
    - 2025-12-31 16:37
    """

    raw = raw.strip()

    # 去掉“星期X”
    raw = re.sub(r"\s+星期.+$", "", raw)

    # 中文日期 → 标准格式
    raw = raw.replace("年", "-").replace("月", "-").replace("日", "")

    # 尝试多种格式
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt, dt.date().isoformat()
        except ValueError:
            continue

    # 如果还失败，直接抛出，方便你定位脏数据
    raise ValueError(f"无法解析时间格式: {raw}")


# ---------- 初始化数据库 ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 新闻表（给前端用）
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS news (
            id INTEGER PRIMARY KEY,
            title TEXT,
            publish_time TEXT,
            publish_date TEXT,
            content TEXT,
            source TEXT,
            url TEXT,
            hash TEXT
        )
        """
    )

    # 因子表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS factor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,          -- 如: USD_RESERVE_DECLINE
            name TEXT,                 -- 中文名：美元储备地位下降
            category TEXT,             -- 宏观 / 货币 / 风险偏好
            description TEXT           -- 因子定义（给 LLM / 前端）
        );
        """
    )

    # 新闻和因子关联表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS news_factor (
            news_id INTEGER,
            factor_id INTEGER,

            -- 因子属性
            direction TEXT,        -- positive / negative / neutral
            intensity REAL,        -- 0 ~ 1
            driver TEXT,           -- fact / opinion / forecast
            evidence TEXT,         -- 关键证据句

            model TEXT,            -- 哪个模型打的标签
            created_at TEXT,

            PRIMARY KEY (news_id, factor_id, model),
            FOREIGN KEY (news_id) REFERENCES news(id),
            FOREIGN KEY (factor_id) REFERENCES factor(id)
        );
        """
    )

    # 分析表（先占位）
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bond_yield_analysis (
            news_id INTEGER PRIMARY KEY,
            direction TEXT,
            horizon TEXT,
            reason TEXT,
            model TEXT,
            created_at TEXT,

            PRIMARY KEY (news_id, model)
        )
        """
    )

    conn.commit()
    return conn


# ---------- 读取新闻 ----------
def load_news():
    with open(NEWS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


# ---------- 主流程 ----------
def main():
    os.makedirs("data", exist_ok=True)

    store = FaissStore()
    conn = init_db()
    cur = conn.cursor()

    for news in load_news():
        news_id = news["id"]

        # ===== 1️⃣ 新闻入库（核心）=====
        dt, d = parse_publish_time(news["publish_time"])

        cur.execute(
            """
            INSERT OR REPLACE INTO news
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                news_id,
                news.get("title"),
                dt.isoformat(sep=" "),
                d,
                news.get("content"),
            ),
        )

        # ===== 2️⃣ 向量入库（可选，但建议保留）=====
        store.add(
            news_id,
            f"{news.get('title', '')} {news.get('content', '')}",
        )

        # ===== 3️⃣ 分析表占位（不跑模型）=====
        record = {
            "news_id": news_id,
            "direction": None,
            "horizon": None,
            "reason": None,
            "model": None,
            "created_at": datetime.now().isoformat(),
        }

        cur.execute(
            """
            INSERT OR IGNORE INTO bond_yield_analysis
            VALUES (:news_id, :direction, :horizon, :reason, :model, :created_at)
            """,
            record,
        )

        print(f"✓ 新闻入库完成 news_id={news_id}")

    conn.commit()
    store.save()
    conn.close()


if __name__ == "__main__":
    main()

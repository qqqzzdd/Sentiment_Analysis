# 添加项目根目录到 Python 路径
import sys
from pathlib import Path
import json
import sqlite3
import os
import re
import hashlib
from datetime import datetime

from backend.vector_store import get_faiss_store
from backend.config import (
    NEWS_PATH,
    DB_PATH,
    get_all_factors,
)

project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


# ---------- 工具函数 ----------
def parse_publish_time(raw: str):
    raw = raw.strip()
    raw = re.sub(r"\s+星期.+$", "", raw)
    raw = raw.replace("年", "-").replace("月", "-").replace("日", "")
    formats = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]
    for fmt in formats:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt, dt.date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"无法解析时间格式: {raw}")


def calc_news_hash(title: str, content: str) -> str:
    raw = f"{title or ''}{content or ''}".encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def load_news():
    with open(NEWS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


# ---------- 预定义因子初始化 ----------
def init_predefined_factors(cur):
    """初始化预定义因子到 factor 表"""
    factors = get_all_factors()

    for f in factors:
        cur.execute(
            """
            INSERT OR IGNORE INTO factor (code, name, category, subcategory, factor_type, description)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                f["code"],
                f["name"],
                f["category"],
                f["subcategory"],
                f["factor_type"],
                None,  # description 暂时为空
            ),
        )

    print(f"✅ 预定义因子初始化完成，共 {len(factors)} 个因子")


# ---------- 数据库初始化 ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # ---------- news ----------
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

    # ---------- factor ----------
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS factor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT,
            category TEXT,
            subcategory TEXT,
            factor_type TEXT,
            description TEXT
        )
    """
    )

    # 👉 关键：字段迁移（兼容旧库）
    cur.execute("PRAGMA table_info(factor)")
    factor_cols = {row[1] for row in cur.fetchall()}

    if "subcategory" not in factor_cols:
        print("[DB MIGRATION] add column factor.subcategory")
        cur.execute("ALTER TABLE factor ADD COLUMN subcategory TEXT")

    # ---------- news_factor ----------
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS news_factor (
            news_id INTEGER,
            factor_id INTEGER,
            direction TEXT,
            driver TEXT,
            evidence TEXT,
            model TEXT,
            created_at TEXT,
            PRIMARY KEY (news_id, factor_id, model),
            FOREIGN KEY (news_id) REFERENCES news(id),
            FOREIGN KEY (factor_id) REFERENCES factor(id)
        )
    """
    )

    # ---------- index ----------
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_news_factor_factor_id ON news_factor(factor_id)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_news_factor_news_id ON news_factor(news_id)"
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_factor_code ON factor(code)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_factor_category ON factor(category)")

    # ⚠️ subcategory 字段存在后再建
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_factor_subcategory ON factor(subcategory)"
    )

    # ---------- predefined factors ----------
    init_predefined_factors(cur)

    # ---------- analysis ----------
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis (
            news_id INTEGER,
            direction TEXT,
            horizon TEXT,
            reason TEXT,
            model TEXT,
            predictions TEXT,
            created_at TEXT,
            PRIMARY KEY (news_id, model)
        )
    """
    )

    conn.commit()
    return conn


# ---------- 新闻入库 ----------
def ingest_news(conn, store) -> list:
    """新闻入库，返回新闻ID列表"""
    cur = conn.cursor()
    news_list = []

    for news in load_news():
        news_id = news["id"]
        dt, publish_date = parse_publish_time(news["publish_time"])
        news_hash = calc_news_hash(news.get("title"), news.get("content"))

        cur.execute(
            """
            INSERT OR IGNORE INTO news
            (id, title, publish_time, publish_date, content, source, url, hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                news_id,
                news.get("title"),
                dt.isoformat(sep=" "),
                publish_date,
                news.get("content"),
                news.get("source"),
                news.get("url"),
                news_hash,
            ),
        )
        store.add(news_id, f"{news.get('title', '')} {news.get('content', '')}")
        news_list.append(news_id)

    conn.commit()
    return news_list


# ---------- 主流程 ----------
def ingest_news_pipeline():
    """
    新闻入库流程

    注意: 分析和收益率处理已移至独立模块，可单独运行
    """
    os.makedirs("data", exist_ok=True)

    conn = init_db()
    store = get_faiss_store()

    # 新闻入库
    print("新闻入库中...")
    news_list = ingest_news(conn, store)
    print(f"新闻入库完成，共 {len(news_list)} 条")

    conn.commit()
    store.save()
    conn.close()


if __name__ == "__main__":
    ingest_news_pipeline()

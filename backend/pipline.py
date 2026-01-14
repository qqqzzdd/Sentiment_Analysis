import json
import sqlite3
import os
import re
import hashlib
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.vector_store import FaissStore
from backend.config import NEWS_PATH, DB_PATH
from backend.analyzer import analyze_bond_yield  # 新增


# ---------- 时间解析 ----------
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


# ---------- 初始化数据库 ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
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
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS factor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            name TEXT,
            category TEXT,
            description TEXT
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS news_factor (
            news_id INTEGER,
            factor_id INTEGER,
            direction TEXT,
            intensity REAL,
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
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS analysis (
            news_id INTEGER,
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


def load_news():
    with open(NEWS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


# ---------- 主流程 ----------
def ingest_news_pipeline():
    os.makedirs("data", exist_ok=True)

    conn = init_db()
    cur = conn.cursor()
    store = FaissStore()

    for news in load_news():
        news_id = news["id"]

        # 时间 + hash
        dt, publish_date = parse_publish_time(news["publish_time"])
        news_hash = calc_news_hash(news.get("title"), news.get("content"))

        # ----- 新闻入库 -----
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

        # ----- 向量入库 -----
        store.add(news_id, f"{news.get('title','')} {news.get('content','')}")

        # ----- 使用默认分析结果（暂时跳过分析） -----
        # analysis = analyze_bond_yield(news)  # 暂时注释掉分析
        analysis = {
            "direction": "中性",
            "horizon": "短期",
            "reason": "自动占位分析（模型尚未启用）",
            "model": "default",
            "factors": [
                {
                    "code": "LIQUIDITY",
                    "name": "流动性环境",
                    "category": "macro",
                    "direction": "中性",
                    "intensity": 0.2,
                    "driver": "市场资金面暂无明显变化",
                    "evidence": "Shibor 与国债回购利率保持稳定",
                },
                {
                    "code": "POLICY_EXPECTATION",
                    "name": "政策预期",
                    "category": "policy",
                    "direction": "偏多",
                    "intensity": 0.3,
                    "driver": "市场对稳增长政策仍有预期",
                    "evidence": "近期政策表态偏向托底经济",
                },
            ],
        }

        # ----- 写 analysis -----
        cur.execute(
            """
            INSERT OR REPLACE INTO analysis
            (news_id, direction, horizon, reason, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """,
            (
                news_id,
                analysis.get("direction"),
                analysis.get("horizon"),
                analysis.get("reason"),
                analysis.get("model") or "default",
                datetime.now().isoformat(),
            ),
        )

        # ----- 写 news_factor -----
        factors = analysis.get("factors") or []
        for f in factors:
            factor_code = f.get("code")
            if not factor_code:
                continue  # 跳过没有 code 的因子

            # 确保因子存在于 factor 表中，如果不存在则创建
            cur.execute(
                """
                INSERT OR IGNORE INTO factor (code, name, category, description)
                VALUES (?, ?, ?, ?)
                """,
                (
                    factor_code,
                    f.get("name") or factor_code,
                    f.get("category"),
                    f.get("description"),
                ),
            )

            # 获取因子ID
            cur.execute("SELECT id FROM factor WHERE code = ?", (factor_code,))
            factor_row = cur.fetchone()
            if not factor_row:
                print(f"警告: 无法获取因子ID for code={factor_code}")
                continue

            factor_id = factor_row[0]

            # 插入 news_factor 关联
            cur.execute(
                """
                INSERT OR REPLACE INTO news_factor
                (news_id, factor_id, direction, intensity, driver, evidence, model, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    news_id,
                    factor_id,
                    f.get("direction"),
                    f.get("intensity") or 0.0,
                    f.get("driver"),
                    f.get("evidence"),
                    analysis.get("model") or "default",
                    datetime.now().isoformat(),
                ),
            )

        print(f"✓ 新闻分析完成 news_id={news_id}")

    conn.commit()
    store.save()
    conn.close()


if __name__ == "__main__":
    ingest_news_pipeline()

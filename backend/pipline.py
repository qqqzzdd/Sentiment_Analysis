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
from backend.config import NEWS_PATH, DB_PATH, BOND_XLSX, PERIOD_MAP, get_all_factors, get_factor_codes
from backend.analyzer import (
    analyze_bond_yield,
    MODEL_NAME as ANALYZER_MODEL_NAME,
)
from backend.yield_db import (
    init_yield_tables,
    import_yield_data_from_excel,
    init_events_from_news,
)
from backend.yield_similarity import compute_all_event_features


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


def get_default_analysis():
    """获取默认分析结果"""
    return {
        "direction": "中性",
        "horizon": "短期",
        "reason": "自动占位分析（已达到分析数量上限）",
        "model": "default",
        "factors": [
            {
                "code": "LIQUIDITY_ADEQUACY",
                "name": "流动性合理充裕感",
                "category": "MARKET",
                "type": "conceptual",
                "direction": "neutral",
                "logic_impact": "市场资金面暂无明显变化",
            },
            {
                "code": "RATE_CUT_EXPECTATION",
                "name": "降息/降准预期",
                "category": "POLICY",
                "type": "conceptual",
                "direction": "neutral",
                "logic_impact": "市场对稳增长政策仍有预期",
            },
        ],
        "predictions": {},
    }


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

    init_yield_tables(cur)
    conn.commit()
    return conn


def init_yield_database(import_excel: bool = True, precompute_features: bool = False):
    """初始化收益率数据库"""
    if import_excel:
        if not BOND_XLSX.exists():
            print(f"⚠️  Excel文件不存在: {BOND_XLSX}")
            return
        try:
            import_yield_data_from_excel(BOND_XLSX)
        except Exception as e:
            print(f"⚠️  收益率数据导入失败: {e}")

    try:
        init_events_from_news()
    except Exception as e:
        print(f"⚠️  事件表初始化失败: {e}")

    if precompute_features:
        window_before = 14
        window_after = 0
        for period in PERIOD_MAP.keys():
            try:
                compute_all_event_features(
                    period=period,
                    window_before=window_before,
                    window_after=window_after,
                )
            except Exception as e:
                print(f"⚠️  预计算失败 {period}: {e}")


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
        store.add(news_id, f"{news.get('title','')} {news.get('content','')}")
        news_list.append(news_id)

    conn.commit()
    return news_list


# ---------- 保存分析结果 ----------
def save_analysis_result(conn, news_id: int, analysis: dict):
    """保存分析结果到数据库"""
    cur = conn.cursor()
    predictions_json = json.dumps(analysis.get("predictions", {}), ensure_ascii=False)

    cur.execute(
        """
        INSERT OR REPLACE INTO analysis
        (news_id, direction, horizon, reason, model, predictions, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        (
            news_id,
            analysis.get("direction"),
            analysis.get("horizon"),
            analysis.get("reason"),
            analysis.get("model") or ANALYZER_MODEL_NAME,
            predictions_json,
            datetime.now().isoformat(),
        ),
    )

    # 保存因子
    factors = analysis.get("factors") or []
    valid_factor_codes = get_factor_codes()  # 获取预定义因子代码集合
    
    for f in factors:
        factor_code = f.get("code")
        if not factor_code:
            continue
        
        # 验证因子是否在预定义列表中
        if factor_code not in valid_factor_codes:
            print(f"⚠️  因子 {factor_code} 不在预定义列表中，跳过")
            continue

        # 查找预定义因子
        cur.execute("SELECT id FROM factor WHERE code = ?", (factor_code,))
        factor_row = cur.fetchone()
        if not factor_row:
            # 如果因子不存在（理论上不应该发生，因为已经预初始化了）
            print(f"⚠️  因子 {factor_code} 未找到，跳过")
            continue

        factor_id = factor_row[0]
        logic_impact = f.get("logic_impact") or f.get("driver") or ""
        evidence = f.get("evidence") or logic_impact

        cur.execute(
            """
            INSERT OR REPLACE INTO news_factor
            (news_id, factor_id, direction, driver, evidence, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                news_id,
                factor_id,
                f.get("direction"),
                logic_impact,
                evidence,
                analysis.get("model") or "default",
                datetime.now().isoformat(),
            ),
        )


# ---------- 分析新闻 ----------
def analyze_news_batch(conn, news_list: list, max_analysis_count: int) -> tuple:
    """批量分析新闻，返回统计信息"""
    analysis_count = 0
    skipped_count = 0
    default_count = 0
    cur = conn.cursor()

    for news_id in news_list:
        # 检查是否已分析
        cur.execute(
            """
            SELECT COUNT(*) FROM analysis 
            WHERE news_id = ? AND model = ?
            """,
            (news_id, ANALYZER_MODEL_NAME),
        )
        if cur.fetchone()[0] > 0:
            skipped_count += 1
            continue

        # 分析或使用默认结果
        if analysis_count < max_analysis_count:
            try:
                print(
                    f"分析新闻 {news_id} ({analysis_count + 1}/{max_analysis_count})..."
                )
                analysis = analyze_bond_yield(news_id, period="10年")
                analysis["model"] = ANALYZER_MODEL_NAME

                # 保存到文件
                output_dir = Path("data") / "analysis_results"
                output_dir.mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = output_dir / f"analysis_{news_id}_{timestamp}.json"
                with open(output_file, "w", encoding="utf-8") as f:
                    json.dump(analysis, f, ensure_ascii=False, indent=2)

                analysis_count += 1
            except Exception as e:
                print(f"⚠️  分析失败 news_id={news_id}: {e}")
                analysis = {
                    "direction": "中性",
                    "horizon": "短期",
                    "reason": f"分析失败: {str(e)}",
                    "model": "default",
                    "factors": [],
                    "predictions": {},
                }
                analysis_count += 1
        else:
            analysis = get_default_analysis()
            default_count += 1

        save_analysis_result(conn, news_id, analysis)

    return analysis_count, skipped_count, default_count


# ---------- 主流程 ----------
def ingest_news_pipeline(
    max_analysis_count: int = 10,
):
    """
    新闻入库和分析流程

    参数:
        max_analysis_count: 本次运行最多分析的新闻数量
        init_yield_db: 是否初始化收益率数据库
        precompute_features: 是否预计算特征向量
    """
    os.makedirs("data", exist_ok=True)

    conn = init_db()
    store = FaissStore()

    # 新闻入库
    print("新闻入库中...")
    news_list = ingest_news(conn, store)
    print(f"新闻入库完成，共 {len(news_list)} 条")

    init_yield_database(import_excel=True, precompute_features=True)

    # 分析新闻
    print("开始分析新闻...")
    analysis_count, skipped_count, default_count = analyze_news_batch(
        conn, news_list, max_analysis_count
    )

    # 统计信息
    print(
        f"\n处理统计: 实际分析={analysis_count}, 默认分析={default_count}, 跳过={skipped_count}"
    )

    conn.commit()
    store.save()
    conn.close()


if __name__ == "__main__":
    ingest_news_pipeline()

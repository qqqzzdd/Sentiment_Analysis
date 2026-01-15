"""
收益率数据库模块 - 使用 Long Format 表结构
支持高效的收益率查询和事件研究
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Optional, Tuple, Dict
from pathlib import Path
from backend.config import DB_PATH, BOND_XLSX, PERIOD_MAP, PERIOD_REVERSE_MAP


# 注意：PERIOD_MAP在config.py中定义为 {"3月": "m3", ...}
# 但数据库中使用长格式，period字段存储为 "3M", "6M", "1Y" 等
# 需要转换函数
def convert_period_to_db(period: str) -> str:
    """将中文期限转换为数据库格式"""
    # 先尝试从PERIOD_MAP获取
    if period in PERIOD_MAP:
        db_period = PERIOD_MAP[period]
        # 转换为大写格式：m3 -> 3M, y10 -> 10Y
        if db_period.startswith("m"):
            return db_period[1:] + "M"
        elif db_period.startswith("y"):
            return db_period[1:] + "Y"
        return db_period.upper()
    # 如果已经是数据库格式，直接返回
    return period.upper()


def convert_period_from_db(db_period: str) -> str:
    """从数据库格式转换为中文"""
    # 尝试反向查找
    for chinese, db_val in PERIOD_MAP.items():
        if convert_period_to_db(chinese) == db_period.upper():
            return chinese
    return db_period


def get_db_connection():
    """获取数据库连接"""
    return sqlite3.connect(DB_PATH)


def init_yield_tables():
    """
    初始化收益率相关数据库表（Long Format）

    表结构：
    1. yield_data: 收益率长表（date, period, value）
    2. events: 新闻事件表（event_id, event_date）
    3. event_features: 事件特征向量表（event_id, period, window_before, window_after, feature_vector, norm）
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. 收益率数据表（Long Format）
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS yield_data (
            date TEXT NOT NULL,
            period TEXT NOT NULL,
            value REAL NOT NULL,
            PRIMARY KEY (date, period)
        )
    """
    )

    # 创建索引以加速查询
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_yield_date ON yield_data(date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_yield_period ON yield_data(period)")
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_yield_date_period ON yield_data(date, period)"
    )

    # 2. 新闻事件表
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            event_id INTEGER PRIMARY KEY,
            event_date TEXT NOT NULL,
            news_id INTEGER,
            FOREIGN KEY (news_id) REFERENCES news(id)
        )
    """
    )

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date)")

    # 3. 事件特征向量表（用于相似度计算）
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS event_features (
            event_id INTEGER NOT NULL,
            period TEXT NOT NULL,
            window_before INTEGER NOT NULL,
            window_after INTEGER NOT NULL,
            feature_vector TEXT NOT NULL,  -- JSON array: [Δd1, Δd2, ...]
            norm REAL NOT NULL,
            window_start_date TEXT NOT NULL,
            window_end_date TEXT NOT NULL,
            PRIMARY KEY (event_id, period, window_before, window_after),
            FOREIGN KEY (event_id) REFERENCES events(event_id)
        )
    """
    )

    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_event_features_period ON event_features(period)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_event_features_event ON event_features(event_id)"
    )

    conn.commit()
    conn.close()
    print("✅ 收益率数据库表初始化完成")


def import_yield_data_from_excel(excel_path: Path = BOND_XLSX):
    """
    从Excel文件导入收益率数据到Long Format表

    Excel格式：
    - 第一列：日期
    - 后续列：各期限收益率（3月、6月、1年、2年、3年、5年、7年、10年、30年）
    """
    print(f"📊 开始从 {excel_path} 导入收益率数据...")

    # 读取Excel文件
    df = pd.read_excel(excel_path)

    # 检查列名
    print(f"Excel列名: {df.columns.tolist()}")

    # 假设第一列是日期，其他列是各期限收益率
    date_col = df.columns[0]
    df[date_col] = pd.to_datetime(df[date_col])

    # 期限列映射（Excel列名 -> 数据库period值）
    # 使用转换函数
    period_columns = {}
    for chinese_period in PERIOD_MAP.keys():
        period_columns[chinese_period] = convert_period_to_db(chinese_period)

    # 如果列名不同，尝试自动匹配
    actual_period_map = {}
    for col in df.columns[1:]:  # 跳过日期列
        col_clean = str(col).strip()
        # 尝试匹配
        for chinese, db_period in period_columns.items():
            if chinese in col_clean or db_period in col_clean:
                actual_period_map[col] = db_period
                break

    if not actual_period_map:
        # 如果没匹配到，使用默认映射（按顺序）
        default_periods = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "30Y"]
        for i, col in enumerate(df.columns[1:]):
            if i < len(default_periods):
                actual_period_map[col] = default_periods[i]

    print(f"期限映射: {actual_period_map}")

    # 转换为Long Format
    long_data = []
    for _, row in df.iterrows():
        date_str = row[date_col].strftime("%Y-%m-%d")

        for col, period in actual_period_map.items():
            value = row[col]
            # 跳过NaN值
            if pd.notna(value):
                long_data.append(
                    {"date": date_str, "period": period, "value": float(value)}
                )

    # 前值填充：对于每个期限，用前一个有效值填充缺失值
    long_df = pd.DataFrame(long_data)
    long_df = long_df.sort_values(["period", "date"])

    # 按期限分组，前值填充
    filled_data = []
    for period, group in long_df.groupby("period"):
        group = group.sort_values("date").copy()
        group["value"] = group["value"].ffill()  # 前值填充（新版本pandas使用ffill()）
        filled_data.append(group)

    long_df = pd.concat(filled_data, ignore_index=True)

    # 导入数据库
    conn = get_db_connection()
    cursor = conn.cursor()

    # 清空现有数据（可选）
    cursor.execute("DELETE FROM yield_data")

    # 批量插入
    long_df.to_sql("yield_data", conn, if_exists="append", index=False)

    conn.commit()
    conn.close()

    print(f"✅ 成功导入 {len(long_df)} 条收益率记录")
    print(f"   日期范围: {long_df['date'].min()} ~ {long_df['date'].max()}")
    print(f"   期限数量: {long_df['period'].nunique()}")


def get_yield_series(start_date: str, end_date: str, period: str) -> List[Dict]:
    """
    获取指定时间范围和期限的收益率序列

    参数:
        start_date: 开始日期 (YYYY-MM-DD)
        end_date: 结束日期 (YYYY-MM-DD)
        period: 期限，如 "10年" 或 "10Y"

    返回:
        [{"date": "2022-01-12", "value": 2.5}, ...]
    """
    # 转换期限格式
    db_period = convert_period_to_db(period)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT date, value
        FROM yield_data
        WHERE date >= ? AND date <= ? AND period = ?
        ORDER BY date ASC
    """,
        (start_date, end_date, db_period),
    )

    rows = cursor.fetchall()
    conn.close()

    return [{"date": row[0], "value": float(row[1])} for row in rows]


def get_yield_dataframe(
    start_date: str, end_date: str, periods: Optional[List[str]] = None
) -> pd.DataFrame:
    """
    获取指定时间范围的收益率DataFrame（支持多期限）

    参数:
        start_date: 开始日期
        end_date: 结束日期
        periods: 期限列表，如 ["10年", "5年"]，None表示所有期限

    返回:
        DataFrame with columns: date, period, value
    """
    conn = get_db_connection()

    if periods:
        # 转换期限格式
        db_periods = [PERIOD_MAP.get(p, p) for p in periods]
        placeholders = ",".join(["?"] * len(db_periods))
        query = f"""
            SELECT date, period, value
            FROM yield_data
            WHERE date >= ? AND date <= ? AND period IN ({placeholders})
            ORDER BY date ASC, period ASC
        """
        params = [start_date, end_date] + db_periods
    else:
        query = """
            SELECT date, period, value
            FROM yield_data
            WHERE date >= ? AND date <= ?
            ORDER BY date ASC, period ASC
        """
        params = [start_date, end_date]

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    return df


def get_event_yield_window(
    event_date: str, window_before: int = 14, window_after: int = 7, period: str = "10Y"
) -> Tuple[List[Dict], str, str]:
    """
    获取事件前后时间窗口的收益率数据

    参数:
        event_date: 事件日期 (YYYY-MM-DD)
        window_before: 事件前N个交易日
        window_after: 事件后N个交易日
        period: 期限

    返回:
        (收益率数据列表, 窗口开始日期, 窗口结束日期)
    """
    # 转换期限格式
    db_period = convert_period_to_db(period)

    # 获取所有交易日（按日期排序）
    conn = get_db_connection()
    cursor = conn.cursor()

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
    conn.close()

    # 检查是否有收益率数据
    if not all_dates:
        print(f"⚠️  期限 {period} 没有收益率数据")
        return [], None, None

    # 找到事件日期在交易日列表中的位置
    try:
        event_idx = all_dates.index(event_date)
    except ValueError:
        # 如果事件日期不是交易日，找最近的交易日
        event_dt = datetime.strptime(event_date, "%Y-%m-%d")
        closest_date = min(
            all_dates,
            key=lambda x: abs((datetime.strptime(x, "%Y-%m-%d") - event_dt).days),
        )
        event_idx = all_dates.index(closest_date)
        print(f"⚠️  事件日期 {event_date} 不是交易日，使用最近交易日 {closest_date}")

    # 计算窗口范围
    start_idx = max(0, event_idx - window_before)
    end_idx = min(len(all_dates), event_idx + window_after + 1)

    window_start = all_dates[start_idx]
    window_end = all_dates[end_idx - 1]

    # 获取收益率数据
    yield_data = get_yield_series(window_start, window_end, period)

    return yield_data, window_start, window_end


def calculate_daily_changes(yield_values: List[float]) -> Tuple[List[float], float]:
    """
    计算逐日变化序列和L2范数

    参数:
        yield_values: 收益率序列 [y1, y2, y3, ..., yn]

    返回:
        (逐日变化序列 [Δd1, Δd2, ...], L2范数)
    """
    if len(yield_values) < 2:
        return [], 0.0

    changes = [
        yield_values[i] - yield_values[i - 1] for i in range(1, len(yield_values))
    ]
    norm = np.linalg.norm(changes)

    return changes, float(norm)


def init_events_from_news():
    """
    从news表初始化events表
    假设news表有publish_date字段
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 检查news表是否存在
    cursor.execute(
        """
        SELECT name FROM sqlite_master 
        WHERE type='table' AND name='news'
    """
    )

    if not cursor.fetchone():
        print("⚠️  news表不存在，跳过事件初始化")
        conn.close()
        return

    # 从news表导入事件
    cursor.execute(
        """
        INSERT OR IGNORE INTO events (event_id, event_date, news_id)
        SELECT id, publish_date, id
        FROM news
        WHERE publish_date IS NOT NULL
    """
    )

    count = cursor.rowcount
    conn.commit()
    conn.close()

    print(f"✅ 从news表初始化了 {count} 个事件")


if __name__ == "__main__":
    # 测试
    init_yield_tables()
    import_yield_data_from_excel()
    init_events_from_news()

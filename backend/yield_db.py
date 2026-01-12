"""
收益率数据库模块
负责从Excel导入数据，建立收益率表和特征表
"""

import sqlite3
import pandas as pd
import json
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple, Optional
from backend.config import DB_PATH, BOND_XLSX, PERIOD_MAP, PERIOD_REVERSE_MAP
from backend.yield_vector_store import YieldVectorStore, YIELD_WINDOW_SIZE


def init_yield_tables():
    """初始化收益率相关表"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 1. 原始收益率表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS government_bonds (
            date TEXT PRIMARY KEY,
            m3 REAL,
            m6 REAL,
            y1 REAL,
            y2 REAL,
            y3 REAL,
            y5 REAL,
            y7 REAL,
            y10 REAL,
            y30 REAL
        )
    """
    )

    # 2. 收益率逐日走势特征表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS yield_trend_features (
            start_date TEXT,
            end_date TEXT,
            window_size INTEGER,
            period TEXT,
            daily_changes TEXT,
            norm REAL,
            PRIMARY KEY (start_date, end_date, window_size, period)
        )
    """
    )

    # 3. 新闻收益率特征表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS news_yield_trend_features (
            news_id INTEGER PRIMARY KEY,
            period TEXT,
            window_before INTEGER,
            window_after INTEGER,
            daily_changes TEXT,
            norm REAL,
            period_start TEXT,
            period_end TEXT,
            FOREIGN KEY (news_id) REFERENCES news(id)
        )
    """
    )

    # 创建索引以加速查询
    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_yield_trend_period_window 
        ON yield_trend_features(period, window_size)
    """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_news_yield_period 
        ON news_yield_trend_features(period)
    """
    )

    conn.commit()
    conn.close()


def import_from_excel():
    """从Excel导入数据到government_bonds表，使用前值填充策略"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 读取Excel
    df = pd.read_excel(BOND_XLSX)
    df.rename(columns={"日期": "date"}, inplace=True)
    df["date"] = pd.to_datetime(df["date"]).dt.date

    # 按日期排序
    df = df.sort_values("date")

    # 前值填充：对于每个期限列，使用前一个有效值填充缺失值
    period_cols = ["3月", "6月", "1年", "2年", "3年", "5年", "7年", "10年", "30年"]
    for col in period_cols:
        df[col] = df[col].ffill()  # 使用ffill()方法替代fillna(method='ffill')

    # 插入数据
    for _, row in df.iterrows():
        cur.execute(
            """
            INSERT OR REPLACE INTO government_bonds
            (date, m3, m6, y1, y2, y3, y5, y7, y10, y30)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                row["date"].isoformat(),
                row.get("3月"),
                row.get("6月"),
                row.get("1年"),
                row.get("2年"),
                row.get("3年"),
                row.get("5年"),
                row.get("7年"),
                row.get("10年"),
                row.get("30年"),
            ),
        )

    conn.commit()
    conn.close()
    print(f"✓ 已导入 {len(df)} 条收益率数据")


def get_yield_series(start_date: str, end_date: str, period: str) -> List[float]:
    """
    获取指定时间范围和期限的收益率序列

    Args:
        start_date: 开始日期 (YYYY-MM-DD)
        end_date: 结束日期 (YYYY-MM-DD)
        period: 期限，如 "10年" 或 "y10"

    Returns:
        收益率序列（按日期排序）
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 转换期限格式
    if period in PERIOD_MAP:
        db_period = PERIOD_MAP[period]
    elif period in PERIOD_REVERSE_MAP:
        db_period = period
    else:
        conn.close()
        raise ValueError(f"未知期限: {period}")

    # 使用参数化查询避免SQL注入，但字段名需要单独处理
    query = f"""
        SELECT date, {db_period} 
        FROM government_bonds
        WHERE date >= ? AND date <= ?
        ORDER BY date ASC
    """
    cur.execute(query, (start_date, end_date))

    rows = cur.fetchall()
    conn.close()

    # 返回收益率值列表（过滤None值）
    return [float(row[1]) for row in rows if row[1] is not None]


def calculate_relative_changes(
    yields: List[float], normalize: bool = True
) -> Tuple[List[float], float]:
    """
    计算相对于窗口起始日（第0日）的收益率变化序列，并进行标准化处理

    Args:
        yields: 收益率序列（第0日为起始日）
        normalize: 是否进行L2标准化

    Returns:
        (relative_changes, norm)
        relative_changes: [y(t1)-y(t0), y(t2)-y(t0), y(t3)-y(t0), ...]
        norm: L2范数（标准化前）
    """
    if len(yields) < 1:
        return [], 0.0

    if len(yields) == 1:
        return [0.0], 0.0

    # 计算相对于起始日（第0日）的变化
    base_yield = yields[0]
    changes = [yields[i] - base_yield for i in range(len(yields))]

    # 计算L2范数（标准化前）
    norm = float(np.linalg.norm(changes))

    # L2标准化处理
    if normalize and norm > 0:
        changes = [c / norm for c in changes]

    return changes, norm


def calculate_daily_changes(yields: List[float]) -> Tuple[List[float], float]:
    """
    计算逐日变化序列和L2范数（保留用于向后兼容）

    Args:
        yields: 收益率序列

    Returns:
        (daily_changes, norm)
        daily_changes: [y(t2)-y(t1), y(t3)-y(t2), ...]
        norm: L2范数
    """
    if len(yields) < 2:
        return [], 0.0

    changes = [yields[i] - yields[i - 1] for i in range(1, len(yields))]
    norm = float(np.linalg.norm(changes))

    return changes, norm


def precompute_trend_features(window_sizes: List[int] = [7, 14, 30, 60]):
    """
    预计算所有窗口大小的收益率走势特征

    Args:
        window_sizes: 窗口大小列表，如 [7, 14, 30, 60]
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 获取所有日期
    cur.execute("SELECT date FROM government_bonds ORDER BY date ASC")
    all_dates = [row[0] for row in cur.fetchall()]

    if len(all_dates) == 0:
        print("⚠ 没有收益率数据，请先导入数据")
        conn.close()
        return

    # 获取所有期限
    periods = list(PERIOD_MAP.values())

    total_features = 0

    for window_size in window_sizes:
        for i in range(len(all_dates) - window_size + 1):
            start_date = all_dates[i]
            end_date = all_dates[i + window_size - 1]

            for period in periods:
                # 检查是否已存在
                cur.execute(
                    """
                    SELECT 1 FROM yield_trend_features
                    WHERE start_date = ? AND end_date = ? 
                    AND window_size = ? AND period = ?
                """,
                    (start_date, end_date, window_size, period),
                )

                if cur.fetchone():
                    continue  # 已存在，跳过

                # 获取收益率序列
                yields = get_yield_series(start_date, end_date, period)

                if len(yields) < window_size:
                    continue  # 数据不足

                # 计算daily_changes
                changes, norm = calculate_daily_changes(yields)

                if len(changes) == 0:
                    continue

                # 插入特征
                cur.execute(
                    """
                    INSERT OR REPLACE INTO yield_trend_features
                    (start_date, end_date, window_size, period, daily_changes, norm)
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (
                        start_date,
                        end_date,
                        window_size,
                        period,
                        json.dumps(changes),
                        norm,
                    ),
                )

                total_features += 1

    conn.commit()
    conn.close()
    print(f"✓ 已预计算 {total_features} 个走势特征")


def precompute_yield_vectors():
    """
    预计算14日窗口的收益率变化向量并存储到向量数据库
    使用相对于窗口起始日的变化，并进行L2标准化
    """
    store = YieldVectorStore()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 获取所有日期
    cur.execute("SELECT date FROM government_bonds ORDER BY date ASC")
    all_dates = [row[0] for row in cur.fetchall()]

    if len(all_dates) == 0:
        print("⚠ 没有收益率数据，请先导入数据")
        conn.close()
        return

    # 获取所有期限（中文格式）
    periods = list(PERIOD_MAP.keys())

    total_vectors = 0

    # 遍历所有可能的14日窗口
    # 窗口包括：起始日（第0日）+ 后续14个交易日（第1日到第14日）
    for i in range(len(all_dates) - YIELD_WINDOW_SIZE):
        start_date = all_dates[i]  # 第0日（窗口起始日）
        # 获取起始日后第14个交易日
        end_date = None
        for j in range(i + 1, len(all_dates)):
            if j - i == YIELD_WINDOW_SIZE:
                end_date = all_dates[j]
                break

        if not end_date:
            continue  # 无法找到足够的交易日

        for period in periods:
            # 获取收益率序列（从起始日到第14个交易日，共15个数据点）
            yields = get_yield_series(start_date, end_date, period)

            # 确保有15个数据点（起始日 + 后续14个交易日）
            if len(yields) != YIELD_WINDOW_SIZE + 1:
                continue

            # 计算相对于起始日的变化（已标准化）
            # calculate_relative_changes会计算所有点相对于起始日的变化
            all_changes, _ = calculate_relative_changes(yields, normalize=True)

            # 提取从第1个交易日到第14个交易日的变化（去掉起始日自身）
            relative_changes = all_changes[1 : YIELD_WINDOW_SIZE + 1]

            # 确保向量长度为14
            if len(relative_changes) != YIELD_WINDOW_SIZE:
                continue

            # 添加到向量数据库
            try:
                store.add_vector(
                    period, relative_changes, start_date, end_date, news_id=None
                )
                total_vectors += 1
            except Exception as e:
                print(f"⚠ 添加向量失败: {period}, {start_date}-{end_date}, {e}")
                continue

    # 保存所有期限的索引
    for period in periods:
        try:
            store.save(period)
        except Exception as e:
            print(f"⚠ 保存索引失败: {period}, {e}")

    conn.close()
    print(f"✓ 已预计算 {total_vectors} 个收益率向量（14日窗口）")


def get_trend_feature(
    start_date: str, end_date: str, window_size: int, period: str
) -> Optional[dict]:
    """
    获取指定窗口的特征

    Returns:
        {
            "daily_changes": List[float],
            "norm": float
        } or None
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 转换期限格式
    if period in PERIOD_MAP:
        db_period = PERIOD_MAP[period]
    elif period in PERIOD_REVERSE_MAP:
        db_period = period
    else:
        conn.close()
        return None

    cur.execute(
        """
        SELECT daily_changes, norm
        FROM yield_trend_features
        WHERE start_date = ? AND end_date = ? 
        AND window_size = ? AND period = ?
    """,
        (start_date, end_date, window_size, db_period),
    )

    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    return {"daily_changes": json.loads(row[0]), "norm": row[1]}


def get_all_trading_dates() -> List[str]:
    """
    获取所有交易日列表（从数据库中的实际交易日）

    Returns:
        交易日列表，按日期升序排列 (YYYY-MM-DD)
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT date FROM government_bonds ORDER BY date ASC")
    dates = [row[0] for row in cur.fetchall()]

    conn.close()
    return dates


def get_trading_date_before(base_date: str, n_trading_days: int) -> Optional[str]:
    """
    获取指定日期之前的第N个交易日

    Args:
        base_date: 基准日期 (YYYY-MM-DD)
        n_trading_days: 向前查找的交易日数量（不包括基准日期本身）

    Returns:
        交易日日期 (YYYY-MM-DD)，如果找不到则返回None
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 获取所有小于基准日期的交易日，按降序排列
    cur.execute(
        """
        SELECT date FROM government_bonds
        WHERE date < ?
        ORDER BY date DESC
    """,
        (base_date,),
    )

    dates = [row[0] for row in cur.fetchall()]
    conn.close()

    if len(dates) == 0:
        return None

    # 向前查找第N个交易日（索引从0开始，所以是n_trading_days - 1）
    target_idx = n_trading_days - 1
    if target_idx < 0 or target_idx >= len(dates):
        return None  # 数据不足

    return dates[target_idx]


def get_trading_date_after(base_date: str, n_trading_days: int) -> Optional[str]:
    """
    获取指定日期之后的第N个交易日

    Args:
        base_date: 基准日期 (YYYY-MM-DD)
        n_trading_days: 向后查找的交易日数量（不包括基准日期本身）

    Returns:
        交易日日期 (YYYY-MM-DD)，如果找不到则返回None
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # 获取所有大于基准日期的交易日，按升序排列
    cur.execute(
        """
        SELECT date FROM government_bonds
        WHERE date > ?
        ORDER BY date ASC
    """,
        (base_date,),
    )

    dates = [row[0] for row in cur.fetchall()]
    conn.close()

    if len(dates) == 0:
        return None

    # 向后查找第N个交易日（索引从0开始，所以是n_trading_days - 1）
    target_idx = n_trading_days - 1
    if target_idx < 0 or target_idx >= len(dates):
        return None  # 数据不足

    return dates[target_idx]


if __name__ == "__main__":
    # 初始化表
    print("初始化收益率数据库表...")
    init_yield_tables()

    # 导入数据
    print("从Excel导入数据...")
    import_from_excel()

    # 预计算特征
    print("预计算走势特征（这可能需要一些时间）...")
    precompute_trend_features([7, 14, 30, 60])

    print("✓ 收益率数据库初始化完成")

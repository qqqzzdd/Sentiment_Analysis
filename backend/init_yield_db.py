"""
初始化收益率数据库脚本
- 创建数据库表结构（Long Format）
- 从Excel导入收益率数据
- 从news表初始化events表
- 预计算事件特征向量（可选）
"""

import sys
from pathlib import Path

from backend.yield_db import (
    init_yield_tables,
    import_yield_data_from_excel,
    init_events_from_news,
)
from backend.yield_similarity import compute_all_event_features
from backend.config import BOND_XLSX, PERIOD_MAP


def main():
    """主函数：初始化收益率数据库"""
    print("=" * 60)
    print("📊 收益率数据库初始化")
    print("=" * 60)

    # 1. 初始化数据库表结构
    print("\n1️⃣  初始化数据库表结构...")
    init_yield_tables()

    # 2. 从Excel导入收益率数据
    print("\n2️⃣  导入收益率数据...")
    if not BOND_XLSX.exists():
        print(f"⚠️  Excel文件不存在: {BOND_XLSX}")
        print("   请确保 data/GovernmentBonds.xlsx 文件存在")
        return

    import_yield_data_from_excel(BOND_XLSX)

    # 3. 从news表初始化events表
    print("\n3️⃣  初始化事件表...")
    init_events_from_news()

    # 4. 询问是否预计算特征向量
    print("\n4️⃣  特征向量预计算（可选）...")
    print("   预计算可以加速相似度查询，但需要一些时间")
    print(f"   将预计算所有期限: {', '.join(PERIOD_MAP.keys())}")
    print("   时间窗口: 前14天")

    response = (
        input("   是否现在预计算所有事件的特征向量？(y/n，默认n): ").strip().lower()
    )

    if response == "y":
        window_before = 14  # 固定为14天
        window_after = 0

        print(f"\n   开始预计算所有期限的特征向量...")
        print(f"   时间窗口: 前{window_before}天, 后{window_after}天")
        print(f"   期限列表: {', '.join(PERIOD_MAP.keys())}")
        print("-" * 60)

        # 遍历所有期限进行预计算
        total_periods = len(PERIOD_MAP)
        for idx, period in enumerate(PERIOD_MAP.keys(), 1):
            print(f"\n[{idx}/{total_periods}] 正在预计算期限: {period}")
            compute_all_event_features(
                period=period, window_before=window_before, window_after=window_after
            )

        print("\n" + "-" * 60)
        print("✅ 所有期限的特征向量预计算完成！")
    else:
        print("   跳过预计算，特征向量将在首次查询时计算")

    print("\n" + "=" * 60)
    print("✅ 数据库初始化完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()

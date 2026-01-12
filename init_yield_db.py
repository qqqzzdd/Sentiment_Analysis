"""
收益率数据库初始化脚本
运行此脚本以初始化收益率数据库和特征表
"""
from backend.yield_db import init_yield_tables, import_from_excel, precompute_trend_features, precompute_yield_vectors

if __name__ == "__main__":
    print("=" * 60)
    print("收益率数据库初始化")
    print("=" * 60)
    
    # 1. 初始化表
    print("\n[1/3] 初始化数据库表...")
    init_yield_tables()
    print("✓ 数据库表初始化完成")
    
    # 2. 导入数据
    print("\n[2/3] 从Excel导入收益率数据...")
    try:
        import_from_excel()
        print("✓ 数据导入完成")
    except Exception as e:
        print(f"✗ 数据导入失败: {e}")
        print("请确保 data/GovernmentBonds.xlsx 文件存在")
        exit(1)
    
    # 3. 预计算收益率向量（14日窗口，使用向量数据库）
    print("\n[3/3] 预计算收益率向量（14日窗口，向量数据库）...")
    print("窗口大小: 14个交易日（固定）")
    print("计算方式: 相对于窗口起始日的变化，L2标准化")
    try:
        precompute_yield_vectors()
        print("✓ 收益率向量预计算完成")
    except Exception as e:
        print(f"✗ 收益率向量预计算失败: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
    
    print("\n" + "=" * 60)
    print("✓ 收益率数据库初始化完成！")
    print("=" * 60)

"""
Yield Data Pipeline Module

Handles yield data import, event initialization, and feature precomputation.
Can be run independently from the main pipeline.
"""

import sys
from pathlib import Path

from backend.config import BOND_XLSX, PERIOD_MAP
from backend.yield_db import (
    import_yield_data_from_excel,
    init_events_from_news,
)
from backend.yield_similarity import compute_all_event_features

# Add project root to path
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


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


def run_yield_pipeline(import_excel: bool = True, precompute_features: bool = False):
    """独立运行收益率数据处理流程"""
    print("开始收益率数据处理...")
    init_yield_database(
        import_excel=import_excel, precompute_features=precompute_features
    )
    print("收益率数据处理完成")


if __name__ == "__main__":
    # Example usage
    run_yield_pipeline(import_excel=True, precompute_features=True)

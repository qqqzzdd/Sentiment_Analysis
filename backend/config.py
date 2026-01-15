# backend/config.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

NEWS_PATH = DATA_DIR / "news.jsonl"
ANALYSIS_PATH = DATA_DIR / "analysis.jsonl"
DB_PATH = DATA_DIR / "News.db"
BOND_XLSX = DATA_DIR / "GovernmentBonds.xlsx"
INDEX_PATH = DATA_DIR / "faiss.index"
ID_MAP_PATH = DATA_DIR / "id_map.json"

# 收益率向量索引路径（按期限存储）
YIELD_INDEX_DIR = DATA_DIR / "yield_indices"

# 期限映射：中文 -> 数据库字段名
PERIOD_MAP = {
    "3月": "m3",
    "6月": "m6",
    "1年": "y1",
    "2年": "y2",
    "3年": "y3",
    "5年": "y5",
    "7年": "y7",
    "10年": "y10",
    "30年": "y30",
}

# 反向映射：数据库字段名 -> 中文
PERIOD_REVERSE_MAP = {v: k for k, v in PERIOD_MAP.items()}

# ========== 分析模型配置 ==========
# 模型优先级：按顺序查询分析结果，优先级从高到低
# 格式: [模型名称1, 模型名称2, ...]
ANALYSIS_MODEL_PRIORITY = [
    "deepseek",  # DeepSeek API分析（优先级最高）
    "default",   # 默认占位分析（优先级最低）
]

# 模型配置：定义每个模型的元信息
ANALYSIS_MODELS = {
    "deepseek": {
        "name": "DeepSeek",
        "description": "基于DeepSeek API的智能分析",
        "enabled": True,
    },
    "default": {
        "name": "默认分析",
        "description": "默认占位分析结果",
        "enabled": True,
    },
}

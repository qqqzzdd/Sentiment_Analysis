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

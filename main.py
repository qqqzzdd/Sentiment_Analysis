from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional
import sqlite3
import json
from openai import OpenAI
from backend.vector_store import get_faiss_store
from pathlib import Path
from backend.config import (
    DB_PATH,
    ANALYSIS_MODEL_PRIORITY,
    FACTOR_DEFINITIONS,
    get_all_factors,
)
from backend.yield_similarity import find_similar_periods, compute_multi_similarity
from backend.yield_db import get_yield_series
from backend.tools import NewsSearchTool
from backend.tool_executors import NewsSearchExecutor
from backend.factor_candidate_pool import get_candidate_pool
from backend.factor_similarity import get_similarity_engine
from backend.analyzer import analyze_bond_yield
from backend.analysis.analyzer_runner import save_analysis_result

# DeepSeek API 配置
DEEPSEEK_API_KEY = "sk-3cc0a4ab97b44814b44060d96ee2528c"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
deepseek_client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"


app = FastAPI(title="Bond Yield Backend")


# 运行命令
# uvicorn backend:app --reload


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 工具函数 ----------


def get_db():
    return sqlite3.connect(DB_PATH)


# ---------- API ----------


@app.on_event("startup")
def load_faiss_on_startup():
    print("[STARTUP] loading FaissStore...")
    store = get_faiss_store()
    print(f"[STARTUP] FaissStore loaded | vectors={store.size()}, dim={store.dim}")


@app.get("/api/yields")
def get_yields(start: str, end: str, type: str = Query("10年")):
    """从数据库获取收益率数据（使用新的Long Format表结构）"""
    # 使用新的 yield_db 模块

    try:
        data = get_yield_series(start, end, type)
        return data
    except Exception as e:
        # 如果表不存在，返回错误信息
        return {
            "error": f"数据库表不存在或数据未初始化: {str(e)}. 请运行 python init_yield_db.py 初始化数据库"
        }


@app.get("/api/news")
def get_news(date: str = Query(...)):
    conn = get_db()
    cur = conn.cursor()

    # 使用 LEFT JOIN，即使没有 analysis 数据也能返回新闻
    # 根据模型优先级选择分析结果（使用子查询选择优先级最高的模型）
    # 构建CASE语句的优先级映射
    priority_cases = "".join(
        [f"WHEN '{m}' THEN {i} " for i, m in enumerate(ANALYSIS_MODEL_PRIORITY)]
    )

    cur.execute(
        f"""
        SELECT n.id, n.title, n.publish_time, 
               COALESCE(a.direction, '中性') as direction,
               COALESCE(a.horizon, '短期') as horizon,
               COALESCE(a.reason, '待分析') as reason,
               COALESCE(a.model, 'default') as model
        FROM news n
        LEFT JOIN analysis a ON a.news_id = n.id 
            AND a.model = (
                SELECT model FROM analysis 
                WHERE news_id = n.id 
                ORDER BY CASE model
                    {priority_cases}
                    ELSE 999
                END
                LIMIT 1
            )
        WHERE n.publish_date = ?
        ORDER BY n.publish_time ASC
        """,
        (date,),
    )

    rows = cur.fetchall()
    conn.close()

    return [
        {
            "id": r[0],
            "title": r[1],
            "publish_time": r[2],
            "direction": r[3],
            "horizon": r[4],
            "reason": r[5],
            "model": r[6],
        }
        for r in rows
    ]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/news/similar")
def similar_news(news_id: int, top_k: int = 5):
    # 1️⃣ 查原新闻正文
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("SELECT content FROM news WHERE id=?", (news_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return []

    content = row[0]

    # 2️⃣ 生成 embedding（使用单例）
    store = get_faiss_store()
    query_emb = store.model.encode(
        [content],
        normalize_embeddings=True,
        convert_to_numpy=True,
    ).astype("float32")

    # 3️⃣ FAISS 相似搜索
    results = store.search_by_vector(query_emb, top_k + 1)

    out = []
    for r in results:
        nid = r["news_id"]
        score = r["score"]

        if nid == news_id:
            continue  # 排除自己

        cur.execute("SELECT title FROM news WHERE id=?", (nid,))
        row = cur.fetchone()
        if row:
            out.append({"news_id": nid, "score": round(score, 3), "title": row[0]})

        if len(out) >= top_k:
            break

    conn.close()
    return out


@app.get("/api/news/{news_id}")
def get_news_detail(news_id: int):
    conn = get_db()
    cur = conn.cursor()

    # 先查询新闻基本信息
    cur.execute(
        """
        SELECT id, title, publish_time, content
        FROM news
        WHERE id = ?
        """,
        (news_id,),
    )
    news_row = cur.fetchone()
    if not news_row:
        conn.close()
        return {}

    # 根据config中定义的模型优先级顺序查询分析结果
    analysis_row = None

    for model_name in ANALYSIS_MODEL_PRIORITY:
        cur.execute(
            """
            SELECT direction, horizon, reason, model, predictions
            FROM analysis
            WHERE news_id = ? AND model = ?
            LIMIT 1
            """,
            (news_id, model_name),
        )
        row = cur.fetchone()
        if row:
            analysis_row = row
            break  # 找到第一个可用的分析结果就停止

    # 解析分析结果
    if analysis_row:
        direction = analysis_row[0] or "中性"
        horizon = analysis_row[1] or "短期"
        reason = analysis_row[2] or "待分析"
        model = analysis_row[3] or "default"
        predictions_str = analysis_row[4]
    else:
        direction = "中性"
        horizon = "短期"
        reason = "待分析"
        model = "default"
        predictions_str = None

    # 解析predictions JSON
    predictions = {}
    if predictions_str:
        try:
            predictions = json.loads(predictions_str)
        except (json.JSONDecodeError, ValueError):
            predictions = {}

    # 查询关联的因子（根据模型优先级顺序查询）
    factor_rows = []
    for model_name in ANALYSIS_MODEL_PRIORITY:
        cur.execute(
            """
            SELECT
                f.code,
                f.name,
                f.category,
                nf.direction,
                nf.driver,
                nf.evidence,
                nf.factor_type
            FROM news_factor nf
            JOIN factor f ON nf.factor_id = f.id
            WHERE nf.news_id = ? AND nf.model = ?
            ORDER BY
                CASE WHEN nf.factor_type = 'primary' THEN 1
                     WHEN nf.factor_type = 'secondary' THEN 2
                     ELSE 3 END ASC,
                f.code ASC
            """,
            (news_id, model_name),
        )
        rows = cur.fetchall()
        if rows:
            factor_rows = rows
            break  # 找到第一个可用的因子就停止

    factors = [
        {
            "code": r[0],
            "name": r[1] or r[0],
            "category": r[2],
            "direction": r[3],
            "driver": r[4],
            "evidence": r[5],
            "logic_impact": r[4] or r[5],  # driver字段可能包含logic_impact
            "factor_type": r[6] or "primary",  # 添加因子类型，默认primary
        }
        for r in factor_rows
    ]

    conn.close()

    return {
        "id": news_row[0],
        "title": news_row[1],
        "publish_time": news_row[2],
        "content": news_row[3],
        "direction": direction,
        "horizon": horizon,
        "reason": reason,
        "model": model,
        "factors": factors,
        "predictions": predictions,
    }


# ---------- 新增API：收益率相似度搜索 ----------


class SimilarPeriodsRequest(BaseModel):
    start_date: str
    end_date: str
    periods: str  # 单一期限，如 "10年"
    top_k: int = 5


@app.post("/api/yields/similar")
def get_similar_periods(request: SimilarPeriodsRequest):
    """
    查找与指定时间段相似的收益率走势

    参数：
    - start_date: 开始日期 (YYYY-MM-DD)
    - end_date: 结束日期 (YYYY-MM-DD)
    - periods: 期限，如 "10年"
    - top_k: 返回前k个最相似的结果
    """
    try:
        results = find_similar_periods(
            start_date=request.start_date,
            end_date=request.end_date,
            period=request.periods,
            top_k=request.top_k,
        )
        return results
    except Exception as e:
        return {"error": str(e)}


# ---------- 新增API：新闻多维相似度 ----------


class MultiSimilarityRequest(BaseModel):
    news_id: int
    period: str = "10年"
    text_weight: float = 0.6
    yield_weight: float = 0.4
    top_k: int = 5
    window_after: int = 14


@app.post("/api/news/similar/multi")
def get_multi_similarity(request: MultiSimilarityRequest):
    """
    计算新闻的多维相似度（文本 + 收益率走势）

    参数：
    - news_id: 查询新闻ID
    - period: 期限，如 "10年"
    - text_weight: 文本相似度权重（默认0.6）
    - yield_weight: 收益率相似度权重（默认0.4）
    - top_k: 返回前k个最相似的结果
    - window_after: 新闻发布后N个交易日（默认14）
    """
    try:
        results = compute_multi_similarity(
            news_id=request.news_id,
            period=request.period,
            text_weight=request.text_weight,
            yield_weight=request.yield_weight,
            top_k=request.top_k,
            window_after=request.window_after,
        )
        return results
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/factor/{factor_code}/news")
def get_news_by_factor(factor_code: str):
    """
    根据因子代码获取所有包含该因子的新闻

    参数:
        factor_code: 因子代码，如 "CPI", "MANUFACTURING_PMI" 等
    """
    conn = get_db()
    cur = conn.cursor()

    # 先获取因子ID和完整信息
    cur.execute(
        "SELECT id, name, category, subcategory, factor_type FROM factor WHERE code = ?",
        (factor_code,),
    )
    factor_row = cur.fetchone()

    if not factor_row:
        conn.close()
        return {"factor": None, "news": []}

    factor_id = factor_row[0]
    factor_name = factor_row[1] or factor_code
    factor_category = factor_row[2]
    factor_subcategory = factor_row[3]
    factor_type = factor_row[4]

    # 查询所有包含该因子的新闻（按优先级选择分析结果）
    priority_cases = "".join(
        [f"WHEN '{m}' THEN {i} " for i, m in enumerate(ANALYSIS_MODEL_PRIORITY)]
    )

    cur.execute(
        f"""
        SELECT DISTINCT
            n.id,
            n.title,
            n.publish_time,
            n.publish_date,
            COALESCE(a.direction, '中性') as direction,
            COALESCE(a.horizon, '短期') as horizon,
            nf.direction as factor_direction
        FROM news_factor nf
        JOIN news n ON nf.news_id = n.id
        LEFT JOIN analysis a ON a.news_id = n.id 
            AND a.model = (
                SELECT model FROM analysis 
                WHERE news_id = n.id 
                ORDER BY CASE model
                    {priority_cases}
                    ELSE 999
                END
                LIMIT 1
            )
        WHERE nf.factor_id = ?
        ORDER BY n.publish_date DESC, n.publish_time DESC
        """,
        (factor_id,),
    )

    rows = cur.fetchall()
    conn.close()

    news_list = [
        {
            "id": r[0],
            "title": r[1],
            "publish_time": r[2],
            "publish_date": r[3],
            "direction": r[4],
            "horizon": r[5],
            "factor_direction": r[6],
        }
        for r in rows
    ]

    return {
        "factor": {
            "code": factor_code,
            "name": factor_name,
            "category": factor_category,
            "subcategory": factor_subcategory,
            "factor_type": factor_type,
        },
        "news": news_list,
        "count": len(news_list),
    }


@app.get("/api/news/{news_id}/yield")
def get_news_yield_data(
    news_id: int,
    period: str = Query("10年"),
    window_after: int = Query(14),
):
    """
    获取新闻发布后的收益率数据

    用于前端绘制收益率走势图

    参数：
    - window_after: 新闻发布后N个交易日（默认14）
    """
    from backend.yield_similarity import compute_news_yield_features

    feature = compute_news_yield_features(
        news_id=news_id,
        period=period,
        window_after=window_after,
    )

    if not feature:
        return {"error": "无法计算收益率特征"}

    # 获取新闻发布日期
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT publish_date FROM news WHERE id = ?", (news_id,))
    row = cur.fetchone()
    conn.close()

    publish_date = row[0] if row else None

    # 获取完整的收益率序列用于绘图
    data = get_yield_series(feature["period_start"], feature["period_end"], period)

    return {
        "news_id": news_id,
        "period": period,
        "publish_date": publish_date,
        "data": data,
        "relative_changes": feature["relative_changes"],
        "window_after": window_after,
    }


@app.post("/api/news/{news_id}/analyze")
def analyze_news(news_id: int, period: str = Query("10年")):
    """
    分析指定新闻对债券收益率的影响

    调用DeepSeek API进行智能分析，并保存结果到数据库

    参数：
    - news_id: 新闻ID
    - period: 期限，如 "10年"
    """
    conn = get_db()
    try:
        # 检查新闻是否存在
        cur = conn.cursor()
        cur.execute("SELECT id FROM news WHERE id = ?", (news_id,))
        if not cur.fetchone():
            return {"error": "新闻不存在"}

        # 调用分析函数
        analysis_result = analyze_bond_yield(news_id, period)

        # 保存分析结果到数据库
        save_analysis_result(conn, news_id, analysis_result)

        # 提交事务
        conn.commit()

        # 转换numpy类型为Python原生类型，确保JSON序列化成功
        from backend.analysis.analyzer_runner import convert_numpy_types

        serializable_analysis = convert_numpy_types(analysis_result)

        return {
            "success": True,
            "message": "分析完成",
            "analysis": serializable_analysis,
        }

    except Exception as e:
        conn.rollback()
        return {"error": f"分析失败: {str(e)}"}
    finally:
        conn.close()


@app.get("/api/factors")
def get_all_factors_api():
    """
    获取所有预定义因子列表

    返回按 category 和 subcategory 分组的因子树结构
    """
    return {
        "factors": get_all_factors(),
        "structure": FACTOR_DEFINITIONS,
    }


@app.get("/api/factors/by-category/{category}")
def get_factors_by_category(category: str):
    """
    获取指定大类下的所有因子

    参数:
        category: 因子大类，如 "MACRO", "POLICY", "MARKET", "NEWS"
    """
    category_upper = category.upper()
    if category_upper not in FACTOR_DEFINITIONS:
        return {"error": f"未知的因子大类: {category}", "factors": []}

    subcategories = FACTOR_DEFINITIONS[category_upper]
    factors = []
    for subcategory, factor_list in subcategories.items():
        for code, name, factor_type in factor_list:
            factors.append(
                {
                    "code": code,
                    "name": name,
                    "category": category_upper,
                    "subcategory": subcategory,
                    "factor_type": factor_type,
                }
            )

    return {
        "category": category_upper,
        "subcategories": list(subcategories.keys()),
        "factors": factors,
        "count": len(factors),
    }


@app.get("/api/search/news")
def search_news(keyword: str, limit: int = Query(20, le=50)):
    """
    根据关键词搜索新闻

    参数:
        keyword: 搜索关键词
        limit: 返回结果数量限制
    """
    if not keyword or len(keyword.strip()) < 1:
        return {"error": "关键词不能为空", "news": []}

    conn = get_db()
    try:
        # 构建查询，搜索标题和内容
        query = """
            SELECT n.id, n.title, n.publish_time, n.publish_date,
                   COALESCE(a.direction, '中性') as direction,
                   COALESCE(a.horizon, '短期') as horizon,
                   COALESCE(a.reason, '待分析') as reason,
                   COALESCE(a.model, 'default') as model
            FROM news n
            LEFT JOIN analysis a ON a.news_id = n.id
                AND a.model = (
                    SELECT model FROM analysis
                    WHERE news_id = n.id
                    ORDER BY CASE model
                        {priority_cases}
                        ELSE 999
                    END
                    LIMIT 1
                )
            WHERE n.title LIKE ? OR n.content LIKE ?
            ORDER BY n.publish_date DESC, n.publish_time DESC
            LIMIT ?
        """

        # 构建优先级映射
        priority_cases = "".join(
            [f"WHEN '{m}' THEN {i} " for i, m in enumerate(ANALYSIS_MODEL_PRIORITY)]
        )
        query = query.format(priority_cases=priority_cases)

        cur = conn.cursor()
        keyword_param = f"%{keyword.strip()}%"
        cur.execute(query, (keyword_param, keyword_param, limit))

        rows = cur.fetchall()

        news_list = []
        for row in rows:
            news_list.append(
                {
                    "id": row[0],
                    "title": row[1],
                    "publish_time": row[2],
                    "publish_date": row[3],
                    "direction": row[4],
                    "horizon": row[5],
                    "reason": row[6],
                    "model": row[7],
                }
            )

        return {
            "keyword": keyword,
            "news": news_list,
            "count": len(news_list),
        }

    except Exception as e:
        return {"error": f"搜索失败: {str(e)}", "news": []}
    finally:
        conn.close()


# ========== 聊天 API ==========


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    stream: bool = True
    enable_tools: bool = False


CHAT_SYSTEM_PROMPT = """你是一个专业的中国债券市场分析助手，擅长解读宏观经济数据、货币政策、债市行情等。

你的职责：
1. 解答用户关于债券市场、收益率、货币政策、宏观经济等方面的问题
2. 分析新闻事件对债市的潜在影响
3. 解释专业术语和市场逻辑
4. 提供客观的市场分析，不提供具体的投资建议

你可以使用工具来获取真实的金融新闻。当用户在查询新闻、事实、列表、最近发生的事件时，优先考虑使用工具。

工具返回结果后：
- 不要逐条复述新闻
- 进行总结、归纳和重点提示
- 如果工具没有结果，给出解释性回复，不要编造新闻

回复要求：
- 使用专业但易懂的语言
- 结构清晰，可使用 Markdown 格式（标题、列表、加粗等）
- 如涉及因果分析，使用"→"符号展示逻辑链
- 保持客观中立，不做投资建议
"""

CHAT_SYSTEM_PROMPT_WITH_TOOLS = """你是一个专业的中国债券市场分析助手，擅长解读宏观经济数据、货币政策、债市行情等。

你的职责：
1. 解答用户关于债券市场、收益率、货币政策、宏观经济等方面的问题
2. 分析新闻事件对债市的潜在影响
3. 解释专业术语和市场逻辑
4. 提供客观的市场分析，不提供具体的投资建议

你可以使用工具来获取真实的金融新闻。当用户在查询新闻、事实、列表、最近发生的事件时，优先考虑使用工具。

工具返回结果后：
- 不要逐条复述新闻
- 进行总结、归纳和重点提示
- 如果工具没有结果，给出解释性回复，不要编造新闻

回复要求：
- 使用专业但易懂的语言
- 结构清晰，可使用 Markdown 格式（标题、列表、加粗等）
- 如涉及因果分析，使用"→"符号展示逻辑链
- 保持客观中立，不做投资建议
"""


# ========== Forecast Report API ==========


@app.get("/api/forecast")
def get_forecast_report(date: str = Query(None), limit: int = Query(10)):
    """
    获取预测报告

    参数:
        date: 指定日期 (YYYY-MM-DD)，如果不提供则返回最新报告
        limit: 返回的报告数量限制
    """
    conn = get_db()
    cur = conn.cursor()

    if date:
        # 获取指定日期的报告
        cur.execute(
            """
            SELECT trade_date, model_name, prompt_version, forecast_type,
                   prediction, created_at
            FROM forecast_report
            WHERE trade_date = ?
            ORDER BY created_at DESC
        """,
            (date,),
        )
    else:
        # 获取最新日期的所有报告
        cur.execute("""
            SELECT trade_date, model_name, prompt_version, forecast_type,
                   prediction, created_at
            FROM forecast_report
            WHERE trade_date = (
                SELECT trade_date FROM forecast_report
                ORDER BY trade_date DESC LIMIT 1
            )
            ORDER BY forecast_type
        """)

    rows = cur.fetchall()
    conn.close()

    reports = []
    for row in rows:
        prediction = json.loads(row[4]) if row[4] else {}
        reports.append(
            {
                "trade_date": row[0],
                "model_name": row[1],
                "prompt_version": row[2],
                "forecast_type": row[3],
                "prediction": prediction,
                "created_at": row[5],
            }
        )

    return {"reports": reports, "count": len(reports)}


@app.get("/api/forecast/history")
def get_forecast_history(limit: int = Query(30)):
    """
    获取预测报告历史

    参数:
        limit: 返回最近N天的报告
    """
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT DISTINCT trade_date
        FROM forecast_report
        ORDER BY trade_date DESC
        LIMIT ?
    """,
        (limit,),
    )

    dates = [row[0] for row in cur.fetchall()]

    history = []
    for date in dates:
        cur.execute(
            """
            SELECT forecast_type, prediction
            FROM forecast_report
            WHERE trade_date = ?
            ORDER BY forecast_type
        """,
            (date,),
        )

        date_reports = {}
        for row in cur.fetchall():
            prediction = json.loads(row[1]) if row[1] else {}
            date_reports[row[0]] = prediction

        history.append({"date": date, "reports": date_reports})

    conn.close()
    return {"history": history}


# ========== 因子治理 API ==========


@app.get("/api/factor-candidates")
def get_factor_candidates(status: Optional[str] = None, limit: int = Query(50, le=100)):
    """
    获取因子候选列表

    参数:
        status: 状态过滤 (pending/reviewing/approved/rejected/merged)
        limit: 返回数量限制
    """
    try:
        pool = get_candidate_pool()
        candidates = pool.get_candidates(status=status, limit=limit)
        return {"candidates": candidates, "count": len(candidates)}
    except Exception as e:
        return {"error": f"获取候选列表失败: {str(e)}", "candidates": []}


@app.get("/api/factor-candidates/stats")
def get_factor_candidates_stats():
    """获取因子候选池统计信息"""
    try:
        pool = get_candidate_pool()
        stats = pool.get_statistics()
        return stats
    except Exception as e:
        return {"error": f"获取统计信息失败: {str(e)}"}


@app.get("/api/factor-candidates/review-queue")
def get_review_queue():
    """获取审核队列（按优先级排序）"""
    try:
        pool = get_candidate_pool()
        candidates = pool.get_review_queue()
        return {"candidates": candidates, "count": len(candidates)}
    except Exception as e:
        return {"error": f"获取审核队列失败: {str(e)}", "candidates": []}


@app.post("/api/factor-candidates/{candidate_id}/review")
def review_factor_candidate(
    candidate_id: int,
    action: str = Query(..., description="审核操作: approve/reject/merge"),
    reviewer: str = Query(..., description="审核人"),
    notes: Optional[str] = Query(None, description="审核备注"),
):
    """
    审核因子候选

    参数:
        candidate_id: 候选因子ID
        action: 审核操作 (approve/reject/merge)
        reviewer: 审核人
        notes: 审核备注
    """
    try:
        pool = get_candidate_pool()
        success = pool.review_candidate(candidate_id, action, reviewer, notes)

        if success:
            return {"message": f"候选因子 {candidate_id} 审核完成", "action": action}
        else:
            return {"error": f"候选因子 {candidate_id} 审核失败"}

    except Exception as e:
        return {"error": f"审核失败: {str(e)}"}


@app.get("/api/factor-similarity/check")
def check_factor_similarity(
    factor_text: str = Query(..., description="因子文本"),
    top_k: int = Query(5, description="返回最相似的前k个结果"),
):
    """
    检查因子相似度

    参数:
        factor_text: 因子文本描述
        top_k: 返回结果数量
    """
    try:
        engine = get_similarity_engine()
        results = engine.calculate_similarity(factor_text, top_k=top_k)

        # 转换为前端友好的格式
        formatted_results = []
        for result in results:
            formatted_results.append(
                {
                    "factor_code": result.factor_code,
                    "factor_name": result.factor_name,
                    "similarity_score": result.similarity_score,
                    "cosine_similarity": result.cosine_similarity,
                    "keyword_overlap": result.keyword_overlap,
                    "category": result.category,
                    "subcategory": result.subcategory,
                    "factor_type": result.factor_type,
                }
            )

        recommendation = engine.get_similarity_threshold_recommendation(results)

        return {
            "query": factor_text,
            "results": formatted_results,
            "recommendation": recommendation,
        }

    except Exception as e:
        return {"error": f"相似度检查失败: {str(e)}"}


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """
    与 DeepSeek AI 进行对话

    支持流式输出和非流式输出，以及可选的工具调用
    """
    # 选择系统提示
    system_prompt = (
        CHAT_SYSTEM_PROMPT_WITH_TOOLS if request.enable_tools else CHAT_SYSTEM_PROMPT
    )

    # 构建消息列表
    messages = [{"role": "system", "content": system_prompt}]
    for msg in request.messages:
        messages.append({"role": msg.role, "content": msg.content})

    # 工具定义（仅当启用工具时）
    tools = None
    if request.enable_tools:
        news_tool = NewsSearchTool()
        tools = [
            {
                "type": "function",
                "function": {
                    "name": news_tool.name,
                    "description": news_tool.description,
                    "parameters": news_tool.parameters,
                },
            }
        ]

    if request.stream:
        # 流式输出（v1 阶段不支持工具调用时的流式）
        if request.enable_tools:
            return {"error": "Tool calling does not support streaming in v1"}

        async def generate():
            try:
                response = deepseek_client.chat.completions.create(
                    model="deepseek-chat",
                    messages=messages,
                    temperature=0.7,
                    stream=True,
                )

                for chunk in response:
                    if chunk.choices[0].delta.content:
                        content = chunk.choices[0].delta.content
                        # 使用 SSE 格式
                        yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"

                yield "data: [DONE]\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
    else:
        # 非流式输出
        try:
            # 第一次 API 调用（可能包含工具）
            response = deepseek_client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                temperature=0.7,
                tools=tools,
                tool_choice="auto" if request.enable_tools else None,
            )

            assistant_message = response.choices[0].message
            tool_calls = (
                assistant_message.tool_calls
                if hasattr(assistant_message, "tool_calls")
                else None
            )

            # 检查是否有工具调用
            if request.enable_tools and tool_calls:
                # 执行工具调用（v1 只支持单个工具）
                tool_call = tool_calls[0]
                tool_name = tool_call.function.name
                tool_args = json.loads(tool_call.function.arguments)

                # 执行工具
                if tool_name == "search_news":
                    executor = NewsSearchExecutor()
                    tool_result = executor.execute(**tool_args)
                else:
                    return {"error": f"Unknown tool: {tool_name}"}

                # 将工具结果注入到对话中
                messages.append(
                    {
                        "role": "assistant",
                        "content": assistant_message.content or "",
                        "tool_calls": [tool_call],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "content": tool_result.llm_input,
                        "tool_call_id": tool_call.id,
                    }
                )

                # 第二次 API 调用获取最终回复
                final_response = deepseek_client.chat.completions.create(
                    model="deepseek-chat",
                    messages=messages,
                    temperature=0.7,
                )

                return {
                    "content": final_response.choices[0].message.content,
                    "usage": {
                        "prompt_tokens": (
                            response.usage.prompt_tokens if response.usage else 0
                        )
                        + (
                            final_response.usage.prompt_tokens
                            if final_response.usage
                            else 0
                        ),
                        "completion_tokens": (
                            response.usage.completion_tokens if response.usage else 0
                        )
                        + (
                            final_response.usage.completion_tokens
                            if final_response.usage
                            else 0
                        ),
                        "total_tokens": (
                            response.usage.total_tokens if response.usage else 0
                        )
                        + (
                            final_response.usage.total_tokens
                            if final_response.usage
                            else 0
                        ),
                    },
                    "tool_result": tool_result.ui_payload,  # 前端显示用
                }
            else:
                # 无工具调用，直接返回结果
                return {
                    "content": assistant_message.content,
                    "usage": {
                        "prompt_tokens": response.usage.prompt_tokens
                        if response.usage
                        else 0,
                        "completion_tokens": response.usage.completion_tokens
                        if response.usage
                        else 0,
                        "total_tokens": response.usage.total_tokens
                        if response.usage
                        else 0,
                    },
                }
        except Exception as e:
            return {"error": str(e)}

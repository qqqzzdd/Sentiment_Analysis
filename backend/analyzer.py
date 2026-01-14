"""
债券收益率分析模块 - 使用 DeepSeek API
集成收益率相似度数据和文本相似新闻数据
"""

import json
import sqlite3
from typing import Dict, Optional, List
from openai import OpenAI
from backend.config import DB_PATH
from backend.yield_similarity import (
    compute_event_feature_vector,
    find_similar_events_vectorized,
)
from backend.yield_db import (
    get_db_connection,
    get_yield_series,
)
from backend.vector_store import FaissStore

# DeepSeek API配置
DEEPSEEK_API_KEY = "sk-3cc0a4ab97b44814b44060d96ee2528c"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# 创建客户端
client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)


def get_news_by_id(news_id: int) -> Optional[Dict]:
    """从数据库获取新闻信息"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, title, content, publish_date FROM news WHERE id = ?", (news_id,)
    )
    row = cur.fetchone()
    conn.close()

    if not row:
        return None

    return {
        "id": row[0],
        "title": row[1],
        "content": row[2],
        "publish_date": row[3],
    }


def format_yield_data_for_prompt(yield_data: List[Dict]) -> str:
    """格式化收益率数据为prompt文本"""
    if not yield_data:
        return "无数据"

    lines = []
    for d in yield_data:
        date = d.get("date", "")
        value = d.get("value", 0.0)
        lines.append(f"  {date}: {value:.3f}%")

    return "\n".join(lines)


def calculate_daily_changes_bp(yield_data: List[Dict]) -> List[float]:
    """计算逐日变化（BP）"""
    if len(yield_data) < 2:
        return []

    changes = []
    for i in range(1, len(yield_data)):
        prev_value = yield_data[i - 1]["value"]
        curr_value = yield_data[i]["value"]
        change_bp = (curr_value - prev_value) * 100  # 转换为BP（基点）
        changes.append(change_bp)

    return changes


def analyze_bond_yield(news_id: int, period: str = "10年") -> dict:
    """
    分析新闻对国债收益率的影响

    参数:
        news_id: 新闻ID（整数）
        period: 期限，如 "10年"

    返回:
        分析结果字典
    """
    if not news_id:
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": "无法获取新闻ID",
            "factors": [],
            "predictions": {},
        }

    # 从数据库获取完整的新闻信息
    news_info = get_news_by_id(news_id)
    if not news_info:
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": "无法获取新闻信息",
            "factors": [],
            "predictions": {},
        }

    publish_date = news_info.get("publish_date")
    if not publish_date:
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": "无法获取新闻发布日期",
            "factors": [],
            "predictions": {},
        }

    # ========== 第一部分：获取收益率相似的历史数据 ==========
    # 1.1 获取当前新闻前14个交易日的收益率数据
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT event_id FROM events WHERE news_id = ?", (news_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": "无法找到对应的事件ID",
            "factors": [],
            "predictions": {},
        }

    current_event_id = row[0]

    # 计算当前事件前14天的特征向量
    current_feature = compute_event_feature_vector(
        current_event_id, period, window_before=14, window_after=0
    )

    similar_yield_data = None
    similar_events = None
    similar_feature_full = None

    if current_feature:
        # 1.2 找到历史中最相似的收益率变动（前14天）
        similar_events = find_similar_events_vectorized(
            current_event_id, period, window_before=14, top_k=1, min_similarity=0.0
        )

        if similar_events:
            similar_event_id = similar_events[0]["event_id"]

            # 1.3 获取相似事件及其后14天的收益率数据
            similar_feature_full = compute_event_feature_vector(
                similar_event_id, period, window_before=14, window_after=14
            )

            if similar_feature_full:
                similar_yield_data = get_yield_series(
                    similar_feature_full["window_start_date"],
                    similar_feature_full["window_end_date"],
                    period,
                )

    # ========== 第二部分：获取文本最相似的新闻及其收益率数据 ==========
    # 2.1 使用向量数据库找到文本最相似的新闻
    store = FaissStore()
    query_content = news_info.get("content", "") or news_info.get("title", "")

    text_similar_news = None
    text_similar_yield_data = None
    text_results = None
    similar_feature_28 = None

    if query_content:
        text_results = store.search(query_content, top_k=1)
        text_results = [r for r in text_results if r["news_id"] != news_id]

        if text_results:
            similar_news_id = text_results[0]["news_id"]

            # 2.2 获取文本相似新闻的完整信息
            text_similar_news = get_news_by_id(similar_news_id)

            # 2.3 获取文本相似新闻前后28个交易日的收益率数据
            if text_similar_news:
                similar_publish_date = text_similar_news.get("publish_date")
                if similar_publish_date:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute(
                        "SELECT event_id FROM events WHERE news_id = ?",
                        (similar_news_id,),
                    )
                    row = cursor.fetchone()
                    conn.close()

                    if row:
                        similar_event_id = row[0]
                        similar_feature_28 = compute_event_feature_vector(
                            similar_event_id, period, window_before=14, window_after=14
                        )

                        if similar_feature_28:
                            text_similar_yield_data = get_yield_series(
                                similar_feature_28["window_start_date"],
                                similar_feature_28["window_end_date"],
                                period,
                            )

    # ========== 第三部分：构建prompt并调用DeepSeek API ==========
    # 构建数据部分
    data_section = ""

    # 当前新闻前14天的收益率数据
    if current_feature:
        current_before_data = get_yield_series(
            current_feature["window_start_date"],
            current_feature["window_end_date"],
            period,
        )
        if current_before_data:
            changes_bp = calculate_daily_changes_bp(current_before_data)
            data_section += f"""
【当前新闻前14个交易日收益率数据】
日期范围: {current_feature["window_start_date"]} 至 {current_feature["window_end_date"]}
收益率序列:
{format_yield_data_for_prompt(current_before_data)}
逐日变化(BP): {[f"{c:.2f}" for c in changes_bp]}
"""

    # 收益率相似的历史数据
    if similar_yield_data and similar_events:
        changes_bp = calculate_daily_changes_bp(similar_yield_data)
        similarity_score = similar_events[0]["similarity"]
        data_section += f"""
【历史相似收益率走势（前14天+后14天）】
相似度: {similarity_score:.3f}
日期范围: {similar_feature_full["window_start_date"]} 至 {similar_feature_full["window_end_date"]}
收益率序列:
{format_yield_data_for_prompt(similar_yield_data)}
逐日变化(BP): {[f"{c:.2f}" for c in changes_bp]}
"""

    # 文本相似新闻及其收益率数据
    if text_similar_news and text_similar_yield_data and text_results:
        changes_bp = calculate_daily_changes_bp(text_similar_yield_data)
        text_similarity_score = text_results[0]["score"]
        data_section += f"""
【文本相似新闻（前后28个交易日）】
相似度: {text_similarity_score:.3f}
新闻标题: {text_similar_news.get("title", "")}
新闻内容: {text_similar_news.get("content", "")[:500]}...
日期范围: {similar_feature_28["window_start_date"]} 至 {similar_feature_28["window_end_date"]}
收益率序列:
{format_yield_data_for_prompt(text_similar_yield_data)}
逐日变化(BP): {[f"{c:.2f}" for c in changes_bp]}
"""

    # 构建完整prompt
    prompt = f"""
你是中国【宏观与债券市场】分析系统，专门分析新闻对国债收益率的影响。

任务：
基于以下信息，分析新闻对【{period}期中国国债收益率】的影响，并给出预测。

当前新闻：
标题：{news_info.get("title", "")}
内容：{news_info.get("content", "")}
发布日期：{publish_date}

{data_section}

严格要求：
1. 所有输出必须是有效的JSON格式
2. 不要输出任何多余文本或markdown代码块标记
3. 不要分析股票市场
4. 如果信息不足，direction 必须为"中性"
5. 因子可以是新闻中出现的宏观/金融概念因子

关于 reason：
- 用 2~4 句中文
- 总字数不超过 120 字
- 偏"投研记录"，不是研报

关于 predictions（预测）：
- 必须给出天、周、月的涨跌BP概率预测
- 每个时间维度需要包含：上涨概率、下跌概率、持平概率（三个概率之和应为1.0，即0.0-1.0之间的浮点数）
- 预测的BP变化范围（预期涨跌幅度，格式：字符串如"[-X, +Y]"）

JSON 输出格式（严格遵守）：
{{
  "direction": "利多 | 利空 | 中性",
  "horizon": "短期 | 中期 | 长期",
  "reason": "原因说明",
  "factors": [
    {{
      "code": "FACTOR_CODE",
      "direction": "positive | negative | neutral",
      "intensity": 0.0
    }}
  ],
  "predictions": {{
    "daily": {{
      "up_probability": 0.0,
      "down_probability": 0.0,
      "neutral_probability": 0.0,
      "expected_bp_range": "[-X, +Y]"
    }},
    "weekly": {{
      "up_probability": 0.0,
      "down_probability": 0.0,
      "neutral_probability": 0.0,
      "expected_bp_range": "[-X, +Y]"
    }},
    "monthly": {{
      "up_probability": 0.0,
      "down_probability": 0.0,
      "neutral_probability": 0.0,
      "expected_bp_range": "[-X, +Y]"
    }}
  }}
}}

因子选择规则：
- factor.code 可以是宏观 / 货币 / 风险 / 市场相关的抽象因子
- 可包含非量化、概念性因子，例如 GOLD_PRICE、FX_RESERVE、MONETARY_POLICY、LIQUIDITY_CONDITION
- direction 表示新闻本身对该因子的趋势或情绪，可以是 positive/negative/neutral
- intensity 可以保持 0.0

判断提示：
- 信用风险、违约、金融压力 → 通常利多国债
- 经济走强、通胀、紧缩预期 → 通常利空国债
- 参考历史相似收益率走势和文本相似新闻的后续表现
"""

    try:
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )

        response_text = response.choices[0].message.content

        # 提取JSON部分
        if "```json" in response_text:
            json_str = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            json_str = response_text.split("```")[1].split("```")[0].strip()
        else:
            json_str = response_text.strip()

        result = json.loads(json_str)

        # 规范化概率值：如果返回的是百分比（0-100），转换为小数（0.0-1.0）
        if "predictions" in result:
            for time_key in ["daily", "weekly", "monthly"]:
                if time_key in result["predictions"]:
                    pred = result["predictions"][time_key]
                    for prob_key in [
                        "up_probability",
                        "down_probability",
                        "neutral_probability",
                    ]:
                        if prob_key in pred:
                            val = pred[prob_key]
                            # 如果值大于1，假设是百分比，转换为小数
                            if isinstance(val, (int, float)) and val > 1:
                                pred[prob_key] = val / 100.0
                            elif isinstance(val, (int, float)) and val <= 1:
                                pred[prob_key] = float(val)

        return result

    except json.JSONDecodeError as e:
        print(f"⚠️  JSON解析失败: {e}")
        print(f"原始响应: {response_text}")
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": f"分析失败: JSON解析错误",
            "factors": [],
            "predictions": {},
        }
    except Exception as e:
        print(f"⚠️  DeepSeek API调用失败: {e}")
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": f"分析失败: {str(e)}",
            "factors": [],
            "predictions": {},
        }

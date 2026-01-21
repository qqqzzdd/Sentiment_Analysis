"""
债券收益率分析模块 - 使用 DeepSeek API
集成收益率相似度数据和文本相似新闻数据
"""

import json
import sqlite3
from typing import Dict, Optional, List
from openai import OpenAI
from backend.config import DB_PATH, get_factor_prompt_text
from backend.yield_similarity import (
    compute_event_feature_vector,
    find_similar_events_vectorized,
)
from backend.yield_db import (
    get_db_connection,
    get_yield_series,
)
from backend.factor_similarity import get_similarity_engine
from backend.factor_candidate_pool import get_candidate_pool
from backend.vector_store import get_faiss_store

# ========== 模型配置 ==========
# 定义此分析器使用的模型名称
MODEL_NAME = "deepseek"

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
    store = get_faiss_store()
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
    prompt = (
        f"""
你是中国【宏观与债券市场】深度分析专家，擅长将实时新闻拆解为“事件标签”，并结合历史相似行情进行债市收益率的涨跌概率推演。

任务：
基于以下新闻内容，识别事件标签，分析新闻对【{period}期中国国债收益率】的短期、中期、长期方向判断及涨跌 bp 概率预测，并基于输入的新闻，提取影响债市的关键因子，并区分“主因子”与“次要因子”，构建【事件 -> 主因子 -> 次要因子 -> 债市影响】的因果逻辑链，

当前新闻：
标题：{news_info.get("title", "")}
内容：{news_info.get("content", "")}
发布日期：{publish_date}

{data_section}

严格要求：
1. 所有输出必须是有效的JSON格式
2. 不要输出任何多余文本或markdown代码块标记
3. 如果信息不足，direction 必须为"中性"


关于原因(reason)编写规范：
- 显性化逻辑链：必须采用 "[触发事件] → [二级维度：传导环节1]→ [环节 2] → ... → [环节 n]) → [债市结论]"的显性化链条格式。
- 环节数量要求：
    - 若传导路径直接，仅需 1 个中间环节；
    - 若逻辑复杂（如：关税→出口预期→货币政策→流动性），必须完整展示 2-3 个核心中间环节 。
- 投研风格：语言简练专业，偏向“投研记录”，字数严控在 120 字以内,优先使用‘逻辑传导’而非‘情感描述’.
- 严禁建议：保持中立客观，禁止直接提供任何投资操作建议.

 【强制匹配协议 v2.0】

因子提取规则(factors):
1. **标准因子强匹配（最高优先级）**：
   - 模型必须首先遍历127个标准因子计算语义相似度
   - 相似度≥0.85：直接匹配该标准因子
   - 相似度0.70-0.84：标记为"需要人工确认"
   - 相似度<0.70：允许创建新因子候选

2. **语义一致性要求**：
   - 即便表述不同，只要经济含义相同必须复用（如"资金面紧张"="流动性短缺"）
   - 禁止创建同义词变体
   - 重点关注因子的结构性影响而非表面表述

3. **新因子候选标准（严格限制）**：
   - 必须是可重复的经济结构性变量
   - 不能是一次性事件或临时现象
   - 需要提供明确的逻辑影响链
   - 自动进入候选池，等待人工审核

4. **技术实现**：
   - 使用text2vec-large-chinese模型计算语义相似度
   - 结合关键词重合度进行综合评分（70%语义 + 30%关键词）
   - 相似度缓存机制提升性能

5. **类型标注**：
   - 'quantitative'：具备明确数值或标准化统计属性的量化因子
   - 'conceptual'：非量化的概念性、预期性或情绪因子

6. **命名规范**：
   - 使用英文大写加下划线，如 'DATA_ASSET_ENTRY'
   - code字段必须使用下方列表中的英文代码，或新候选因子代码

7. **逻辑绑定**：
   - 提取的因子必须在'reason'的逻辑链中作为核心节点出现

因子层级定义（必须严格遵守）：
1. 主因子 (Primary Factors)：
   - 定义：由新闻文本直接触发的变量（如：新闻提到“央行降准”，主因子即为 RRR_CUT）。
   - 来源：必须与新闻内容高度直接相关。
2. 次要因子 (Secondary Factors）：
   - 定义：由主因子衍生出的传导环节变量（如：降准导致“流动性增加”，次要因子即为 LIQUIDITY_ABUNDANCE）。
   - 来源：基于金融逻辑推导出的中间变量，属于传导链条上的节点 。




【预定义因子列表】（二级维度及其参考因子）：
"""
        + get_factor_prompt_text()
        + """

预测颗粒度 (predictions) 
- 多维覆盖：必须给出天（daily）、周（weekly）、月（monthly）的涨跌 BP 概率预测。
- 概率平衡：上涨、下跌、持平概率之和必须为 1.0。
- 幅度预测：给出 BP 变化范围，如 "[-2, +5]bp"。

关于 predictions（预测）：
- 必须给出天、周、月的涨跌BP概率预测
- 每个时间维度需要包含：上涨概率、下跌概率、持平概率（三个概率之和应为1.0，即0.0-1.0之间的浮点数）
- 预测的BP变化范围（预期涨跌幅度，格式：字符串如"[-X, +Y]"）


JSON 输出格式（严格遵守）：
{{
  "direction": "利多 | 利空 | 中性",
  "horizon": "短期 | 中期 | 长期",
  "reason": "格式：[事件] → → [主因子] → [次要因子1] → [次要因子2] → [债市结论]",
  "factors": {{
    "primary": [ // 与文本直接相关的核心因子
    {{
      "code": "FACTOR_CODE",
      "category": "MACRO | POLICY | MARKET | NEWS",
      "sub_category": "必须属于预定义的二级维度名称",
      "is_new_discovery": true, // 若为库外新增因子则为 true
      "type": "quantitative | conceptual",
      "direction": "positive | negative | neutral",
      "logic_impact": "描述其作为直接触发变量的作用"
    }}
   ],
    "secondary": [ // 传导链上的间接因子
      {{
        "code": "FACTOR_CODE",
        "category": "MACRO | POLICY | MARKET | NEWS",
        "sub_category": "二级维度名称",
        "is_new_discovery": true, // 若为库外新增因子则为 true
        "type": "quantitative | conceptual",
        "direction": "positive | negative | neutral",
        "logic_impact": "描述其作为中间传导变量的作用"
      }}
    ]
  }},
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

"""
    )

    response_text = ""
    try:
        response = deepseek_client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            temperature=0.1,
        )

        response_text = response.choices[0].message.content

        # 检查响应是否为空
        if not response_text:
            raise ValueError("AI响应为空")

        # 确保response_text是字符串类型
        response_text = str(response_text)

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
            "reason": "分析失败: JSON解析错误",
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

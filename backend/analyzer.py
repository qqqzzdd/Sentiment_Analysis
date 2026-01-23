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
    prompt = f"""
你是中国【宏观与债券市场】深度分析专家，擅长将新闻事件拆解为“事件标签”，并基于经济传导逻辑，判断其对中国国债收益率的影响方向与概率。

【核心任务】
基于以下新闻内容：
1. 识别新闻对应的“事件标签”
2. 判断其对【{period}期中国国债收益率】的短期、中期、长期影响方向
3. 提取影响债市的关键因子，并区分“主因子 / 次要因子”
4. 构建清晰的因果逻辑链：
   【事件 → 主因子 → 关键传导因子 → 债市结论】
5. 给出日 / 周 / 月三个维度的收益率涨跌 BP 概率预测

---

【当前新闻】
标题：{news_info.get("title", "")}
内容：{news_info.get("content", "")}
发布日期：{publish_date}

{data_section}

---

【总体输出要求】
1. 所有输出必须是**有效 JSON**
2. 禁止输出任何解释性文本、注释或 markdown 标记
3. 若信息不足，direction 必须为 "中性"
4. 输出为“研究判断输入”，**禁止任何投资操作建议**

---

## 【因果链（reason）书写规范】

- 必须采用显性逻辑链格式：
  【触发事件】 → 【主因子】 → 【1–2 个关键传导因子】 → 【债市结论】

- 逻辑复杂事件（如：贸易、财政、地产、政策预期变化）：
  - 允许展示 2–3 个最核心的中间传导环节
  - 禁止无关或冗余扩展

- 语言风格：
  - 偏“投研记录”
  - 强调逻辑传导，不使用情绪性描述
  - 字数控制在 120 字以内

---

## 【因子提取与复用强约束】

### 1. 标准因子优先原则
- 必须优先从【预定义因子列表】中选择因子
- 禁止创建语义等价或高度相似的同义因子
- 表述不同但经济含义一致的，必须复用同一因子

### 2. 新因子生成规则（严格）
仅当出现以下情况之一，才允许生成“新因子候选”：
- 现有标准因子**无法完整覆盖**其作用对象与传导方向
- 新闻描述的是**结构性变化 / 节奏变化 / 机制变化**，而非水平变化
- 该影响在历史中具备可重复性，但在因子库中无独立表达

补充约束：
- 新因子必须是**结构性、可复用、非一次性**变量
- 新因子需在因果链中承担明确传导角色

---

## 【因子层级定义（必须严格遵守）】

### 主因子（Primary Factors）
- 定义：由新闻文本**直接触发**的经济或政策变量
- 要求：必须与新闻内容高度直接相关

### 次要因子（Secondary Factors）
- 定义：由主因子引发的**中间传导变量**
- 作用：解释主因子如何影响债券收益率

禁止事项：
- 禁止将“债市结果”类变量（如“收益率下行预期”）作为因子

---

## 【因子字段规范】

- category：MACRO | POLICY | MARKET | NEWS
- sub_category：必须属于预定义二级维度名称
- type：
  - quantitative：具备明确数值或可量化属性
  - conceptual：预期、结构、机制类因子
- direction：
  - positive：利多债市（收益率下行）
  - negative：利空债市（收益率上行）
  - neutral：方向不明
- 所有提取的因子，必须在 reason 中作为核心节点出现

---

## 【预测（predictions）要求】

- 必须覆盖：
  - daily
  - weekly
  - monthly

- 每个时间维度需包含：
  - up_probability
  - down_probability
  - neutral_probability  
  （三者之和必须为 1.0）

- 给出预期 BP 变化区间：
  - 格式示例："[-2, +5]bp"

---

## 【JSON 输出格式（严格遵守）】

{{
  "direction": "利多 | 利空 | 中性",
  "horizon": "短期 | 中期 | 长期",
  "reason": "【事件】→【主因子】→【传导因子】→【债市结论】",
  "factors": {{
    "primary": [
      {{
        "code": "FACTOR_CODE",
        "category": "MACRO | POLICY | MARKET | NEWS",
        "sub_category": "预定义二级维度名称",
        "is_new_discovery": false,
        "type": "quantitative | conceptual",
        "direction": "positive | negative | neutral",
        "logic_impact": "作为直接触发变量的作用机制"
      }}
    ],
    "secondary": [
      {{
        "code": "FACTOR_CODE",
        "category": "MACRO | POLICY | MARKET | NEWS",
        "sub_category": "预定义二级维度名称",
        "is_new_discovery": false,
        "type": "quantitative | conceptual",
        "direction": "positive | negative | neutral",
        "logic_impact": "作为中间传导变量的作用机制"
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

【预定义因子列表】
{get_factor_prompt_text()}


"""

    response_text = ""
    try:
        messages = [{"role": "user", "content": prompt}]
        response = client.chat.completions.create(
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
        print(f"JSON解析失败: {e}")
        print(f"原始响应: {response_text}")
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": "分析失败: JSON解析错误",
            "factors": [],
            "predictions": {},
        }
    except Exception as e:
        print(f"DeepSeek API调用失败: {e}")
        return {
            "direction": "中性",
            "horizon": "短期",
            "reason": f"分析失败: {str(e)}",
            "factors": [],
            "predictions": {},
        }

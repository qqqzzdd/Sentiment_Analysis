import ollama
import json


def analyze_bond_yield(news: dict) -> dict:
    # ---------- 快速模式：只用标题 + 摘要 ----------
    text = f"""
标题：{news.get("title")}
摘要：{news.get("summary")}
"""

    prompt = f"""
你是中国【宏观与债券市场】分析助手。
·
请在【信息有限】的情况下，
判断下面新闻对【中国国债收益率】的影响。

要求：
- 只给一个核心原因
- 原因不超过 30 个字
- 如果信息不足，判断为“中性”
- 不要展开解释，不要分析股市
（）

请严格输出 JSON，不要输出任何多余文本。

JSON 格式如下：
{{
  "direction": "利多 | 利空 | 中性",
  "horizon": "短期 | 中期 | 长期",
  "reason": "一句话原因，不超过50字"，
  “keyword”:"白银价格"，“贵金属价格"
}}

判断提示：
- 信用风险、违约、金融压力 → 通常【利多】国债
- 经济走强、紧缩预期 → 通常【利空】国债

新闻内容：
{text}
"""

    response = ollama.chat(
        model="qwen3:4b",
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0.2},
    )

    return json.loads(response["message"]["content"])



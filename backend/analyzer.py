import ollama
import json


def analyze_bond_yield(news: dict) -> dict:
    # ---------- 快速模式：只用标题 + 摘要 ----------
    text = f"""
标题：{news.get("title")}
摘要：{news.get("summary")}
内容：{news.get("content")}
"""

    prompt = f"""
你是中国【宏观与债券市场】分析系统，而不是聊天助手。

任务：
在【信息有限】的情况下，
分析以下新闻对【中国国债收益率】的影响，并识别新闻中涉及的相关因子。

严格要求：
1. 所有输出必须是 JSON
2. 不要输出任何多余文本
3. 不要分析股票市场
4. 如果信息不足，direction 必须为“中性”
5. 因子可以是新闻中出现的宏观/金融概念因子，即使无法量化或不直接作用于国债收益率


关于 reason：
- 用 2~4 句中文
- 总字数不超过 120 字
- 偏“投研记录”，不是研报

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
  ]
}}

因子选择规则：
- factor.code 可以是宏观 / 货币 / 风险 / 市场相关的抽象因子
- 可包含非量化、概念性因子，例如 GOLD_PRICE、FX_RESERVE、MONETARY_POLICY、LIQUIDITY_CONDITION
- direction 表示新闻本身对该因子的趋势或情绪，可以是 positive/negative/neutral
- intensity 可以保持 0.0

判断提示：
- 信用风险、违约、金融压力 → 通常利多国债
- 经济走强、通胀、紧缩预期 → 通常利空国债

新闻内容：
{text}
"""

    response = ollama.chat(
        model="qwen3:4b",
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0.2},
    )

    return json.loads(response["message"]["content"])

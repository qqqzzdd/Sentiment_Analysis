"""
Forecast Report Generation Module

This module generates market forecast reports by analyzing news data and yield curves
using LLM models (DeepSeek/Claude) and stores the results in the database.
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

# Configure logging
logger = logging.getLogger(__name__)

# Constants
DB_PATH = Path("data/News.db")
MODEL_NAME = "deepseek"
PROMPT_VERSION = "v1.0"


def get_db_connection() -> sqlite3.Connection:
    """Get database connection with proper configuration."""
    return sqlite3.connect(DB_PATH)


def get_latest_trade_date() -> Optional[str]:
    """
    Get the latest trade date that has news data.

    Returns:
        Latest trade date as string (YYYY-MM-DD) or None if no data.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT publish_date
            FROM news
            ORDER BY publish_date DESC
            LIMIT 1
        """)
        result = cur.fetchone()
        return result[0] if result else None
    except Exception as e:
        logger.error(f"Failed to get latest trade date: {e}")
        return None
    finally:
        conn.close()


def get_news_data(trade_date: str) -> List[str]:
    """
    Get all news content for the given trade date.

    Args:
        trade_date: Date string in YYYY-MM-DD format.

    Returns:
        List of news content strings.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT content
            FROM news
            WHERE publish_date = ?
            ORDER BY publish_time DESC
        """,
            (trade_date,),
        )
        rows = cur.fetchall()
        return [row[0] for row in rows]
    except Exception as e:
        logger.error(f"Failed to get news data for {trade_date}: {e}")
        return []
    finally:
        conn.close()


def get_yield_data(start_date: str, end_date: str) -> Dict[str, List[Dict[str, float]]]:
    """
    Get yield data from start_date to end_date.

    Args:
        start_date: Start date string.
        end_date: End date string.

    Returns:
        Dictionary with periods as keys and list of {date, value} as values.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT period, date, value
            FROM yield_data
            WHERE date BETWEEN ? AND ?
            ORDER BY date, period
        """,
            (start_date, end_date),
        )
        rows = cur.fetchall()

        data = {}
        for period, date, value in rows:
            if period not in data:
                data[period] = []
            data[period].append({"date": date, "value": value})

        return data
    except Exception as e:
        logger.error(f"Failed to get yield data from {start_date} to {end_date}: {e}")
        return {}
    finally:
        conn.close()


def construct_prompt(
    news_texts: List[str], yield_data: Dict[str, List[Dict[str, float]]]
) -> str:
    """
    Construct the LLM prompt from news and yield data.

    Args:
        news_texts: List of news content strings.
        yield_data: Yield data dictionary.

    Returns:
        Formatted prompt string.
    """
    news_section = "\n".join(
        f"- {text[:200]}..." for text in news_texts[:5]
    )  # Limit to 5 news items

    yield_section = ""
    for period, points in yield_data.items():
        if points:
            latest = points[-1]
            yield_section += f"{period}: {latest['value']} (as of {latest['date']})\n"

    prompt = f"""
基于以下债券市场新闻和收益率数据，预测未来市场走势。请提供日、周、月的涨跌概率和基点预测，并给出理由。

新闻摘要：
{news_section}

收益率数据（最新）：
{yield_section}

请以JSON格式返回预测结果，格式如下：
{{
  "day": {{
    "rise_prob": 0.6,
    "fall_prob": 0.4,
    "rise_bp": 5,
    "fall_bp": -3,
    "reason": "理由说明"
  }},
  "week": {{...}},
  "month": {{...}}
}}
"""
    return prompt.strip()


def call_llm(prompt: str) -> str:
    """
    Call LLM API to get prediction. This is a placeholder function.

    Args:
        prompt: The prompt string.

    Returns:
        JSON string response from LLM.
    """
    # Placeholder implementation - replace with actual LLM call
    # For DeepSeek/Claude API integration
    logger.info("Calling LLM with prompt length: %d", len(prompt))

    # Mock response for demonstration
    mock_response = {
        "day": {
            "rise_prob": 0.55,
            "fall_prob": 0.45,
            "rise_bp": 3,
            "fall_bp": -2,
            "reason": "基于新闻分析，市场情绪偏向乐观",
        },
        "week": {
            "rise_prob": 0.60,
            "fall_prob": 0.40,
            "rise_bp": 8,
            "fall_bp": -5,
            "reason": "周度趋势显示上行压力",
        },
        "month": {
            "rise_prob": 0.65,
            "fall_prob": 0.35,
            "rise_bp": 15,
            "fall_bp": -10,
            "reason": "月度宏观因素支撑上涨预期",
        },
    }

    return json.dumps(mock_response, ensure_ascii=False)


def validate_prediction(json_str: str) -> Optional[Dict]:
    """
    Validate and parse the LLM prediction response.

    Args:
        json_str: JSON string from LLM.

    Returns:
        Parsed dictionary or None if invalid.
    """
    try:
        data = json.loads(json_str)
        required_keys = ["day", "week", "month"]
        for key in required_keys:
            if key not in data:
                raise ValueError(f"Missing {key} in prediction")
            period_data = data[key]
            required_fields = ["rise_prob", "fall_prob", "rise_bp", "fall_bp", "reason"]
            for field in required_fields:
                if field not in period_data:
                    raise ValueError(f"Missing {field} in {key} prediction")
        return data
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        logger.error(f"Invalid prediction format: {e}")
        return None


def save_forecast(
    trade_date: str,
    model_name: str,
    prompt_version: str,
    forecast_type: str,
    prediction: Dict,
) -> bool:
    """
    Save forecast result to database, avoiding duplicates.

    Args:
        trade_date: Trade date.
        model_name: Model name.
        prompt_version: Prompt version.
        forecast_type: 'day', 'week', or 'month'.
        prediction: Prediction dictionary.

    Returns:
        True if saved successfully.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor()

        # Check if forecast already exists
        cur.execute(
            """
            SELECT id FROM forecast_report
            WHERE trade_date = ? AND model_name = ? AND prompt_version = ? AND forecast_type = ?
        """,
            (trade_date, model_name, prompt_version, forecast_type),
        )

        if cur.fetchone():
            logger.info(f"Forecast already exists for {trade_date} {forecast_type}")
            return True

        # Insert new forecast
        cur.execute(
            """
            INSERT INTO forecast_report (trade_date, model_name, prompt_version, forecast_type, prediction, created_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'))
        """,
            (
                trade_date,
                model_name,
                prompt_version,
                forecast_type,
                json.dumps(prediction, ensure_ascii=False),
            ),
        )

        conn.commit()
        logger.info(f"Saved forecast for {trade_date} {forecast_type}")
        return True

    except Exception as e:
        logger.error(f"Failed to save forecast: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def main() -> None:
    """Main function to generate forecast report."""
    logger.info("Starting forecast report generation")

    # Get latest trade date
    trade_date = get_latest_trade_date()
    if not trade_date:
        logger.error("No trade date found")
        return

    logger.info(f"Processing trade date: {trade_date}")

    # Get news data
    news_texts = get_news_data(trade_date)
    if not news_texts:
        logger.warning(f"No news data found for {trade_date}")
        return

    # Get yield data (last 20 days + current)
    # Assuming we need T-20 to T, but adjust dates accordingly
    # For simplicity, get last 21 days
    import datetime

    date_obj = datetime.datetime.strptime(trade_date, "%Y-%m-%d")
    start_date = (date_obj - datetime.timedelta(days=20)).strftime("%Y-%m-%d")
    yield_data = get_yield_data(start_date, trade_date)

    # Construct prompt
    prompt = construct_prompt(news_texts, yield_data)

    # Call LLM
    response = call_llm(prompt)

    # Validate response
    prediction = validate_prediction(response)
    if not prediction:
        logger.error("Failed to validate LLM response")
        return

    # Save forecasts
    for forecast_type in ["day", "week", "month"]:
        if forecast_type in prediction:
            success = save_forecast(
                trade_date,
                MODEL_NAME,
                PROMPT_VERSION,
                forecast_type,
                prediction[forecast_type],
            )
            if not success:
                logger.error(f"Failed to save {forecast_type} forecast")

    logger.info("Forecast report generation completed")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()

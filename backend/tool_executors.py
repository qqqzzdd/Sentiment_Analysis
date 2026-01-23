"""
Tool executors for the news retrieval agent.

This module contains the actual implementation of tool execution logic.
"""

import sqlite3
from datetime import datetime, timedelta
from typing import List, Optional
from backend.config import DB_PATH, ANALYSIS_MODEL_PRIORITY
from backend.tools import ToolResult


class NewsSearchExecutor:
    """
    Executor for the NewsSearchTool.
    Reuses existing news API logic with enhanced search capabilities.
    """

    def __init__(self):
        self.db_path = DB_PATH

    def execute(
        self,
        keyword: str,
        date: Optional[str] = None,
        factors: Optional[List[str]] = None,
        limit: int = 5,
    ) -> ToolResult:
        """
        Execute news search with the given parameters.

        Args:
            keyword: Search keyword or phrase
            date: Date filter (YYYY-MM-DD or 'yesterday')
            factors: List of factor codes to filter by
            limit: Maximum number of results

        Returns:
            ToolResult with raw data, llm_input summary, and ui_payload
        """
        conn = sqlite3.connect(self.db_path)
        try:
            # Build query conditions
            conditions = []
            params = []

            # Keyword search in title and content
            if keyword:
                conditions.append("(n.title LIKE ? OR n.content LIKE ?)")
                keyword_param = f"%{keyword}%"
                params.extend([keyword_param, keyword_param])

            # Date filter
            if date:
                if date.lower() == "yesterday":
                    yesterday = (datetime.now() - timedelta(days=1)).strftime(
                        "%Y-%m-%d"
                    )
                    conditions.append("n.publish_date = ?")
                    params.append(yesterday)
                else:
                    conditions.append("n.publish_date = ?")
                    params.append(date)

            # Factor filter
            if factors:
                factor_placeholders = ",".join("?" * len(factors))
                conditions.append(f"""
                    n.id IN (
                        SELECT DISTINCT nf.news_id
                        FROM news_factor nf
                        JOIN factor f ON nf.factor_id = f.id
                        WHERE f.code IN ({factor_placeholders})
                    )
                """)
                params.extend(factors)

            # Build WHERE clause
            where_clause = " AND ".join(conditions) if conditions else "1=1"

            # Build priority-based analysis selection
            priority_cases = "".join(
                [f"WHEN '{m}' THEN {i} " for i, m in enumerate(ANALYSIS_MODEL_PRIORITY)]
            )

            # Main query
            query = f"""
                SELECT n.id, n.title, n.publish_time, n.publish_date, n.content,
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
                WHERE {where_clause}
                ORDER BY n.publish_date DESC, n.publish_time DESC
                LIMIT ?
            """
            params.append(limit)

            cur = conn.cursor()
            cur.execute(query, params)
            rows = cur.fetchall()

            # Convert to structured data
            news_list = []
            for row in rows:
                news_item = {
                    "id": row[0],
                    "title": row[1],
                    "publish_time": row[2],
                    "publish_date": row[3],
                    "content": row[4][:200] + "..."
                    if len(row[4]) > 200
                    else row[4],  # Truncate content
                    "direction": row[5],
                    "horizon": row[6],
                    "reason": row[7],
                    "model": row[8],
                }
                news_list.append(news_item)

            # Build three-layer result
            raw = {
                "keyword": keyword,
                "date": date,
                "factors": factors,
                "limit": limit,
                "results": news_list,
            }

            # LLM input summary
            if not news_list:
                llm_input = f"没有找到包含关键词'{keyword}'的新闻。"
                if date:
                    llm_input += f"日期条件：{date}。"
                if factors:
                    llm_input += f"相关因子：{', '.join(factors)}。"
            else:
                total_count = len(news_list)
                llm_input = f"共找到 {total_count} 条与'{keyword}'相关的新闻。"
                if date:
                    llm_input += f"日期：{date}。"
                if factors:
                    llm_input += f"涉及因子：{', '.join(factors)}。"

                # Add brief summary of key points
                directions = [item["direction"] for item in news_list]
                if len(set(directions)) == 1:
                    llm_input += f"整体情绪倾向：{directions[0]}。"
                else:
                    positive_count = directions.count("正面")
                    negative_count = directions.count("负面")
                    llm_input += f"其中{positive_count}条正面，{negative_count}条负面。"

            # UI payload for frontend cards
            ui_payload = {
                "news": [
                    {
                        "id": item["id"],
                        "title": item["title"],
                        "summary": item["content"],  # Frontend can truncate further
                        "date": item["publish_date"],
                        "source": "金融新闻",  # Could be enhanced with actual source
                        "url": f"/news/{item['id']}",  # Frontend route
                        "direction": item["direction"],
                        "horizon": item["horizon"],
                    }
                    for item in news_list
                ]
            }

            return ToolResult(raw=raw, llm_input=llm_input, ui_payload=ui_payload)

        finally:
            conn.close()

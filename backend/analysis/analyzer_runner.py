"""
News Analysis Runner Module

Handles batch analysis of news articles using LLM models.
Can be run independently from the main pipeline.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
import sys

# Add project root to path
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from backend.analyzer import (
    analyze_bond_yield,
    MODEL_NAME as ANALYZER_MODEL_NAME,
)
from backend.config import get_factor_codes
from backend.factor_similarity import get_similarity_engine
from backend.factor_candidate_pool import get_candidate_pool


def get_default_analysis():
    """获取默认分析结果"""
    return {
        "direction": "中性",
        "horizon": "短期",
        "reason": "自动占位分析（已达到分析数量上限）",
        "model": "default",
        "factors": [
            {
                "code": "LIQUIDITY_ADEQUACY",
                "name": "流动性合理充裕感",
                "category": "MARKET",
                "type": "conceptual",
                "direction": "neutral",
                "logic_impact": "市场资金面暂无明显变化",
            },
            {
                "code": "RATE_CUT_EXPECTATION",
                "name": "降息/降准预期",
                "category": "POLICY",
                "type": "conceptual",
                "direction": "neutral",
                "logic_impact": "市场对稳增长政策仍有预期",
            },
        ],
        "predictions": {},
    }


# ---------- 保存分析结果 ----------
def save_analysis_result(conn, news_id: int, analysis: dict):
    """保存分析结果到数据库，集成相似度检查和候选池管理"""
    cur = conn.cursor()
    predictions_json = json.dumps(analysis.get("predictions", {}), ensure_ascii=False)

    cur.execute(
        """
        INSERT OR REPLACE INTO analysis
        (news_id, direction, horizon, reason, model, predictions, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        (
            news_id,
            analysis.get("direction"),
            analysis.get("horizon"),
            analysis.get("reason"),
            analysis.get("model") or ANALYZER_MODEL_NAME,
            predictions_json,
            datetime.now().isoformat(),
        ),
    )

    # 获取相似度引擎和候选池
    similarity_engine = get_similarity_engine()
    candidate_pool = get_candidate_pool()

    # 处理因子
    factors = analysis.get("factors") or []
    factors_flat = []

    # 展平主因子和次要因子
    if isinstance(factors, dict):
        factors_flat.extend(factors.get("primary", []))
        factors_flat.extend(factors.get("secondary", []))
    else:
        factors_flat = factors

    valid_factor_codes = get_factor_codes()  # 获取预定义因子代码集合

    for f in factors_flat:
        factor_code = f.get("code")
        if not factor_code:
            continue

        is_new_discovery = f.get("is_new_discovery", False)

        if factor_code in valid_factor_codes and not is_new_discovery:
            # 标准因子，直接保存
            cur.execute("SELECT id FROM factor WHERE code = ?", (factor_code,))
            factor_row = cur.fetchone()
            if factor_row:
                factor_id = factor_row[0]
                logic_impact = f.get("logic_impact") or f.get("driver") or ""

                cur.execute(
                    """
                    INSERT OR REPLACE INTO news_factor
                    (news_id, factor_id, direction, driver, evidence, model, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        news_id,
                        factor_id,
                        f.get("direction"),
                        logic_impact,
                        f.get("evidence") or logic_impact,
                        analysis.get("model") or "default",
                        datetime.now().isoformat(),
                    ),
                )
                print(f"✅ 保存标准因子: {factor_code}")
        else:
            # 新因子候选，进行相似度检查
            print(f"🔍 检查新因子候选: {factor_code}")

            # 构建因子文本用于相似度计算
            factor_text = f"{f.get('name', '')} {factor_code}"
            similarity_results = similarity_engine.calculate_similarity(factor_text, top_k=3)

            # 获取推荐操作
            recommendation = similarity_engine.get_similarity_threshold_recommendation(similarity_results)

            if recommendation['recommended_action'] == 'direct_match':
                # 高相似度，直接匹配现有因子
                best_match = recommendation['best_match']
                print(f"🎯 高相似度匹配: {factor_code} → {best_match.factor_code}")

                # 使用匹配的因子
                cur.execute("SELECT id FROM factor WHERE code = ?", (best_match.factor_code,))
                factor_row = cur.fetchone()
                if factor_row:
                    factor_id = factor_row[0]
                    logic_impact = f.get("logic_impact") or f.get("driver") or ""

                    cur.execute(
                        """
                        INSERT OR REPLACE INTO news_factor
                        (news_id, factor_id, direction, driver, evidence, model, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            news_id,
                            factor_id,
                            f.get("direction"),
                            logic_impact,
                            f.get("evidence") or logic_impact,
                            analysis.get("model") or "default",
                            datetime.now().isoformat(),
                        ),
                    )

            elif recommendation['recommended_action'] == 'create_candidate':
                # 低相似度，创建候选因子
                print(f"📝 创建候选因子: {factor_code}")

                # 提交到候选池
                candidate_data = {
                    'code': factor_code,
                    'name': f.get('name', factor_code),
                    'category': f.get('category', 'MACRO'),
                    'subcategory': f.get('sub_category'),
                    'type': f.get('type', 'conceptual'),
                    'logic_impact': f.get('logic_impact', ''),
                }

                extracted_text = f"{analysis.get('title', '')} {analysis.get('content', '')[:200]}"
                candidate = candidate_pool.submit_candidate(
                    candidate_data, news_id, extracted_text, analysis.get("model") or ANALYZER_MODEL_NAME
                )

                print(f"✅ 候选因子已提交: {candidate.code} (ID: {candidate.id})")

            else:
                # 中等相似度，需要人工确认 - 先保存为候选
                print(f"🤔 需要人工确认: {factor_code}")

                candidate_data = {
                    'code': factor_code,
                    'name': f.get('name', factor_code),
                    'category': f.get('category', 'MACRO'),
                    'subcategory': f.get('sub_category'),
                    'type': f.get('type', 'conceptual'),
                    'logic_impact': f.get('logic_impact', ''),
                }

                extracted_text = f"{analysis.get('title', '')} {analysis.get('content', '')[:200]}"
                candidate = candidate_pool.submit_candidate(
                    candidate_data, news_id, extracted_text, analysis.get("model") or ANALYZER_MODEL_NAME
                )

                print(f"✅ 待审核候选因子已提交: {candidate.code} (ID: {candidate.id})")

    # 保存因子
    factors = analysis.get("factors") or []
    valid_factor_codes = get_factor_codes()  # 获取预定义因子代码集合

    for f in factors:
        factor_code = f.get("code")
        if not factor_code:
            continue

        # 验证因子是否在预定义列表中
        if factor_code not in valid_factor_codes:
            print(f"⚠️  因子 {factor_code} 不在预定义列表中，跳过")
            continue

        # 查找预定义因子
        cur.execute("SELECT id FROM factor WHERE code = ?", (factor_code,))
        factor_row = cur.fetchone()
        if not factor_row:
            # 如果因子不存在（理论上不应该发生，因为已经预初始化了）
            print(f"⚠️  因子 {factor_code} 未找到，跳过")
            continue

        factor_id = factor_row[0]
        logic_impact = f.get("logic_impact") or f.get("driver") or ""
        evidence = f.get("evidence") or logic_impact

        cur.execute(
            """
            INSERT OR REPLACE INTO news_factor
            (news_id, factor_id, direction, driver, evidence, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                news_id,
                factor_id,
                f.get("direction"),
                logic_impact,
                evidence,
                analysis.get("model") or "default",
                datetime.now().isoformat(),
            ),
        )


# ---------- 分析新闻 ----------
def analyze_news_batch(conn, news_list: list, max_analysis_count: int) -> tuple:
    """批量分析新闻，返回统计信息"""
    analysis_count = 0
    skipped_count = 0
    default_count = 0
    cur = conn.cursor()

    for news_id in news_list:
        # 检查是否已分析
        cur.execute(
            """
            SELECT COUNT(*) FROM analysis
            WHERE news_id = ? AND model = ?
            """,
            (news_id, ANALYZER_MODEL_NAME),
        )
        if cur.fetchone()[0] > 0:
            skipped_count += 1
            continue

        # 分析或使用默认结果
        if analysis_count < max_analysis_count:
            try:
                print(
                    f"分析新闻 {news_id} ({analysis_count + 1}/{max_analysis_count})..."
                )
                analysis = analyze_bond_yield(news_id, period="10年")
                analysis["model"] = ANALYZER_MODEL_NAME

                analysis_count += 1
            except Exception as e:
                print(f"⚠️  分析失败 news_id={news_id}: {e}")
                analysis = {
                    "direction": "中性",
                    "horizon": "短期",
                    "reason": f"分析失败: {str(e)}",
                    "model": "default",
                    "factors": [],
                    "predictions": {},
                }
                analysis_count += 1
        else:
            analysis = get_default_analysis()
            default_count += 1

        save_analysis_result(conn, news_id, analysis)

    return analysis_count, skipped_count, default_count


def run_analysis_batch(news_list: list, max_count: int = 10, db_path: str = "data/News.db"):
    """独立运行新闻分析批处理"""
    conn = sqlite3.connect(db_path)
    try:
        analysis_count, skipped_count, default_count = analyze_news_batch(
            conn, news_list, max_count
        )
        conn.commit()
        print(
            f"\n分析完成: 实际分析={analysis_count}, 默认分析={default_count}, 跳过={skipped_count}"
        )
        return analysis_count, skipped_count, default_count
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


if __name__ == "__main__":
    # Example usage: analyze all news
    import sqlite3
    from pathlib import Path

    project_root = Path(__file__).resolve().parent.parent.parent
    db_path = project_root / "data" / "News.db"

    if not db_path.exists():
        print(f"Database not found: {db_path}")
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("SELECT id FROM news")
    news_list = [row[0] for row in cur.fetchall()]
    conn.close()

    print(f"Found {len(news_list)} news articles to analyze")
    run_analysis_batch(news_list, max_count=10)
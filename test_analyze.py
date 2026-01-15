import json
from datetime import datetime
from pathlib import Path
from backend.analyzer import analyze_bond_yield


def test_analyze_bond_yield():
    news_id = 2242432
    print(f"正在分析新闻 ID: {news_id}...")

    result = analyze_bond_yield(news_id)

    # 格式化输出
    formatted_result = json.dumps(result, ensure_ascii=False, indent=2)

    # 打印到控制台
    print("\n" + "=" * 60)
    print("分析结果:")
    print("=" * 60)
    print(formatted_result)
    print("=" * 60)

    # 保存到文件
    output_dir = Path("data")
    output_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"analysis_result_{news_id}_{timestamp}.json"

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存到: {output_file}")


if __name__ == "__main__":
    test_analyze_bond_yield()

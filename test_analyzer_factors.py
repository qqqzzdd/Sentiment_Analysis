"""
测试脚本：重复分析新闻ID=2248705，并保存因子分析结果
"""

from backend.analyzer import analyze_bond_yield
import json

def main():
    news_id = 2248705
    N = 5  # 重复分析次数

    results = []

    print(f"开始分析新闻ID {news_id}，重复 {N} 次...")

    for i in range(N):
        print(f"第 {i+1} 次分析...")
        try:
            result = analyze_bond_yield(news_id)
            factors = result.get('factors', [])
            results.append({
                'iteration': i + 1,
                'factors': factors
            })
        except Exception as e:
            print(f"第 {i+1} 次分析失败: {e}")
            results.append({
                'iteration': i + 1,
                'error': str(e),
                'factors': []
            })

    # 保存结果到JSON文件
    output_file = 'factors_results.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"分析完成。结果已保存到 {output_file}")

if __name__ == "__main__":
    main()
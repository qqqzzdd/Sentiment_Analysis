from tavily import TavilyClient

tavily_client = TavilyClient(api_key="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")

response = tavily_client.search(
    query="中国 国债",
    topic="finance",
    search_depth="advanced",
    time_range="year",
    max_results=20,
    include_domains=["wallstreetcn.com"],
    include_usage=True,
)



for r in response["results"]:
    print("标题:", r["title"])
    print("URL:", r["url"])
    print("摘要:", r["content"])
    print("原文:", r.get("raw_content"))
    print("-" * 60)

# 显示找到的新闻总数
print(f"共找到 {len(response['results'])} 条新闻")
print("-" * 60)

print("使用量：", response.get("usage"))
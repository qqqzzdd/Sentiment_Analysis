from backend.analyzer import analyze_bond_yield
import time
import json

def test_analyze_bond_yield():

    for lines in open("data/news.jsonl", "r", encoding="utf-8"):
        time_start = time.time()
        news = json.loads(lines)
        result = analyze_bond_yield(news)
        time_end = time.time()
        print(news["title"])
        print(news["summary"])
        print(f"Time taken: {time_end - time_start} seconds")
        print(result)
        print("-"*20)



if __name__ == "__main__":
    test_analyze_bond_yield()

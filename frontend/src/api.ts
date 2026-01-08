import type { YieldPoint, NewsItem, SimilarNews } from "./types";

const BASE = "http://127.0.0.1:8000/api";

export async function fetchYields(
  start: string,
  end: string,
  type: string
): Promise<YieldPoint[]> {
  const r = await fetch(
    `${BASE}/yields?start=${start}&end=${end}&type=${type}`
  );
  return r.json();
}

export async function fetchNewsByDate(date: string): Promise<NewsItem[]> {
  const r = await fetch(`${BASE}/news?date=${date}`);
  return r.json();
}

export async function fetchNewsById(id: number): Promise<NewsItem> {
  const r = await fetch(`${BASE}/news/${id}`);
  return r.json();
}

export async function fetchSimilarNews(newsId: number): Promise<SimilarNews[]> {
  const r = await fetch(`${BASE}/news/similar?news_id=${newsId}`);
  return r.json();
}

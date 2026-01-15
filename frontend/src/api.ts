import type {
  YieldPoint,
  NewsItem,
  SimilarNews,
  SimilarPeriod,
  MultiSimilarityResult,
  NewsYieldData,
} from "./types";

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

export async function fetchSimilarPeriods(
  startDate: string,
  endDate: string,
  periods: string,
  topK: number = 5
): Promise<SimilarPeriod[]> {
  const r = await fetch(`${BASE}/yields/similar`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      start_date: startDate,
      end_date: endDate,
      periods: periods,
      top_k: topK,
    }),
  });
  return r.json();
}

export async function fetchMultiSimilarity(
  newsId: number,
  period: string = "10年",
  textWeight: number = 0.6,
  yieldWeight: number = 0.4,
  topK: number = 5,
  windowAfter: number = 14
): Promise<MultiSimilarityResult[]> {
  const r = await fetch(`${BASE}/news/similar/multi`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      news_id: newsId,
      period: period,
      text_weight: textWeight,
      yield_weight: yieldWeight,
      top_k: topK,
      window_after: windowAfter,
    }),
  });
  return r.json();
}

export async function fetchNewsYieldData(
  newsId: number,
  period: string = "10年",
  windowAfter: number = 14
): Promise<NewsYieldData> {
  const r = await fetch(
    `${BASE}/news/${newsId}/yield?period=${period}&window_after=${windowAfter}`
  );
  return r.json();
}

export interface FactorNewsItem {
  id: number;
  title: string;
  publish_time: string;
  publish_date: string;
  direction: string;
  horizon: string;
  factor_direction: string;
}

export interface FactorNewsResponse {
  factor: {
    code: string;
    name: string;
    category: string;
  } | null;
  news: FactorNewsItem[];
  count: number;
}

export async function fetchNewsByFactor(
  factorCode: string
): Promise<FactorNewsResponse> {
  const r = await fetch(`${BASE}/factor/${factorCode}/news`);
  return r.json();
}

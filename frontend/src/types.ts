export interface YieldPoint {
  date: string;
  value: number;
}

export interface NewsItem {
  id: number;
  title: string;
  content: string;
  summary?: string;
  publish_time?: string;
  publisher?: string;
}

export interface SimilarNews {
  news_id: number;
  title: string;
  score: number;
}

export interface SimilarPeriod {
  date_range: {
    start: string;
    end: string;
  };
  period: string;
  similarity_score: number;
  daily_changes: number[];
  news_ids: number[];
}

export interface MultiSimilarityResult {
  news_id: number;
  text_similarity: number;
  yield_similarity: number;
  combined_similarity: number;
  period: string;
  title?: string;
  publish_date?: string;
}

export interface NewsYieldData {
  news_id: number;
  period: string;
  publish_date: string;
  data: YieldPoint[];
  daily_changes: number[];
  window_before: number;
  window_after: number;
}

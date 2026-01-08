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

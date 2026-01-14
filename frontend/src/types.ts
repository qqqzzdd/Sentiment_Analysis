export interface YieldPoint {
  date: string;
  value: number;
}

export interface Factor {
  code: string;
  name?: string;
  category?: string;
  direction?: string; // positive | negative | neutral
  intensity?: number;
  driver?: string;
  evidence?: string;
}

export interface NewsItem {
  id: number;
  title: string;
  content: string;
  summary?: string;
  publish_time?: string;
  publisher?: string;
  direction?: string; // 分析方向：看涨、看跌、中性
  horizon?: string; // 分析期限：短期、中期、长期
  reason?: string; // 分析原因
  model?: string; // 分析模型
  factors?: Factor[]; // 相关因子列表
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
  relative_changes: number[];
  window_after: number;
}

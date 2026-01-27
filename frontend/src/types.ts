export interface YieldPoint {
  date: string;
  value: number;
}

export interface Factor {
  code: string;
  name?: string;
  category?: string;
  direction?: string; // positive | negative | neutral
  driver?: string;
  evidence?: string;
  logic_impact?: string; // 因子在推理链中的作用
  factor_type?: string; // primary | secondary
}

export interface Prediction {
  up_probability: number;
  down_probability: number;
  neutral_probability: number;
  expected_bp_range: string;
}

export interface Predictions {
  daily?: Prediction;
  weekly?: Prediction;
  monthly?: Prediction;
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
  predictions?: Predictions; // 预测结果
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

export interface ForecastPrediction {
  rise_prob: number;
  fall_prob: number;
  rise_bp: number;
  fall_bp: number;
  reason: string;
}

export interface ForecastReport {
  trade_date: string;
  model_name: string;
  prompt_version: string;
  forecast_type: string; // 'day', 'week', 'month'
  prediction: ForecastPrediction;
  created_at: string;
}

export interface ForecastResponse {
  reports: ForecastReport[];
  count: number;
}

export interface ForecastHistoryItem {
  date: string;
  reports: {
    day?: ForecastPrediction;
    week?: ForecastPrediction;
    month?: ForecastPrediction;
  };
}

export interface ForecastHistoryResponse {
  history: ForecastHistoryItem[];
}

// Tool-related types
export interface NewsCard {
  id: number;
  title: string;
  summary: string;
  date: string;
  source: string;
  url: string;
  direction?: string;
  horizon?: string;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatResponse {
  content: string;
  usage?: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
  error?: string;
  tool_result?: ToolResultPayload;
}

export interface ToolResultPayload {
  news?: NewsCard[];
}

export interface ChatResponseWithTools extends ChatResponse {
  tool_result?: ToolResultPayload;
}

// ========== Factor Candidate Types ==========

export interface FactorCandidate {
  id: number;
  code: string;
  name: string;
  category: string;
  similarity_score: number;
  ai_recommendation: string;
  status: 'pending' | 'reviewing' | 'approved' | 'rejected' | 'merged';
  reviewer_notes?: string;
  created_at: string;
  reviewed_at?: string;
  reviewed_by?: string;
  news_id: number;
  news_title: string;
}

export interface CandidatesResponse {
  candidates: FactorCandidate[];
  count: number;
  page: number;
  total_pages: number;
}

export interface CandidatesStats {
  total: number;
  pending: number;
  reviewing: number;
  approved: number;
  rejected: number;
  merged: number;
}

export interface ReviewAction {
  action: 'approve' | 'reject' | 'merge' | 'start_review';
  reviewer: string;
  notes?: string;
}

export interface ReviewResponse {
  success: boolean;
  message: string;
  candidate?: FactorCandidate;
}

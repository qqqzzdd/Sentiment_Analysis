import type {
  YieldPoint,
  NewsItem,
  SimilarNews,
  SimilarPeriod,
  MultiSimilarityResult,
  NewsYieldData,
  FactorCandidate,
  CandidatesResponse,
  CandidatesStats,
  ReviewAction,
  ReviewResponse,
  ChatMessage,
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

export interface AnalyzeResponse {
  success: boolean;
  message?: string;
  analysis?: any;
  error?: string;
}

export async function analyzeNews(newsId: number, period: string = "10年"): Promise<AnalyzeResponse> {
  const r = await fetch(`${BASE}/news/${newsId}/analyze?period=${period}`, {
    method: "POST",
  });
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
    subcategory: string;
    factor_type: string;
  } | null;
  news: FactorNewsItem[];
  count: number;
}

export interface FactorDefinition {
  code: string;
  name: string;
  category: string;
  subcategory: string;
  factor_type: string;
}

export interface AllFactorsResponse {
  factors: FactorDefinition[];
  structure: Record<string, Record<string, [string, string, string][]>>;
}

export interface FactorsByCategoryResponse {
  category: string;
  subcategories: string[];
  factors: FactorDefinition[];
  count: number;
}

export async function fetchNewsByFactor(
  factorCode: string
): Promise<FactorNewsResponse> {
  const r = await fetch(`${BASE}/factor/${factorCode}/news`);
  return r.json();
}

export async function fetchAllFactors(): Promise<AllFactorsResponse> {
  const r = await fetch(`${BASE}/factors`);
  return r.json();
}

export async function fetchFactorsByCategory(
  category: string
): Promise<FactorsByCategoryResponse> {
  const r = await fetch(`${BASE}/factors/by-category/${category}`);
  return r.json();
}

// ========== 搜索 API ==========

export interface SearchNewsResponse {
  keyword: string;
  news: NewsItem[];
  count: number;
  error?: string;
}

export async function searchNews(
  keyword: string,
  limit: number = 20
): Promise<SearchNewsResponse> {
  const params = new URLSearchParams({
    keyword: keyword.trim(),
    limit: limit.toString(),
  });
  const r = await fetch(`${BASE}/search/news?${params}`);
  return r.json();
}

// ========== 聊天 API ==========

export interface ChatResponse {
  content: string;
  usage?: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
  error?: string;
  tool_result?: {
    news?: {
      id: number;
      title: string;
      summary: string;
      date: string;
      source: string;
      url: string;
      direction?: string;
      horizon?: string;
    }[];
  };
}

// ========== Forecast Report API ==========

export interface ForecastResponse {
  reports: ForecastReport[];
  count: number;
}

export interface ForecastReport {
  trade_date: string;
  model_name: string;
  prompt_version: string;
  forecast_type: string;
  prediction: {
    rise_prob: number;
    fall_prob: number;
    rise_bp: number;
    fall_bp: number;
    reason: string;
  };
  created_at: string;
}

export interface ForecastHistoryResponse {
  history: ForecastHistoryItem[];
}

export interface ForecastHistoryItem {
  date: string;
  reports: {
    day?: ForecastPrediction;
    week?: ForecastPrediction;
    month?: ForecastPrediction;
  };
}

export interface ForecastPrediction {
  rise_prob: number;
  fall_prob: number;
  rise_bp: number;
  fall_bp: number;
  reason: string;
}

export async function fetchForecastReport(date?: string): Promise<ForecastResponse> {
  const params = date ? `?date=${date}` : '';
  const r = await fetch(`${BASE}/forecast${params}`);
  return r.json();
}

export async function fetchForecastHistory(limit: number = 30): Promise<ForecastHistoryResponse> {
  const r = await fetch(`${BASE}/forecast/history?limit=${limit}`);
  return r.json();
}

/**
 * 发送聊天消息（流式输出）
 * @param messages 消息历史
 * @param onChunk 每收到一个chunk时的回调
 * @param onDone 完成时的回调
 * @param onError 错误时的回调
 * @param enableTools 是否启用工具调用
 */
export async function sendChatMessageStream(
  messages: ChatMessage[],
  onChunk: (content: string) => void,
  onDone: () => void,
  onError: (error: string) => void,
  enableTools: boolean = false
): Promise<void> {
  try {
    const response = await fetch(`${BASE}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        messages,
        stream: true,
        enable_tools: enableTools,
      }),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body?.getReader();
    if (!reader) {
      throw new Error("无法获取响应流");
    }

    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const data = line.slice(6);
          if (data === "[DONE]") {
            onDone();
            return;
          }
          try {
            const parsed = JSON.parse(data);
            if (parsed.content) {
              onChunk(parsed.content);
            }
            if (parsed.error) {
              onError(parsed.error);
              return;
            }
          } catch (e) {
            // 忽略解析错误
          }
        }
      }
    }

    onDone();
  } catch (error) {
    onError(error instanceof Error ? error.message : "未知错误");
  }
}

/**
 * 发送聊天消息（非流式）
 */
export async function sendChatMessage(
  messages: ChatMessage[],
  enableTools: boolean = false
): Promise<ChatResponse> {
  const response = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      messages,
      stream: false,
      enable_tools: enableTools,
    }),
  });

  return response.json();
}

// ========== Factor Candidates API ==========

export async function fetchFactorCandidates(
  status?: string,
  page: number = 1,
  limit: number = 20
): Promise<CandidatesResponse> {
  const params = new URLSearchParams();
  if (status) params.append('status', status);
  params.append('page', page.toString());
  params.append('limit', limit.toString());

  const r = await fetch(`${BASE}/factor-candidates?${params}`);
  return r.json();
}

export async function fetchCandidatesStats(): Promise<CandidatesStats> {
  const r = await fetch(`${BASE}/factor-candidates/stats`);
  return r.json();
}

export async function fetchReviewQueue(): Promise<FactorCandidate[]> {
  const r = await fetch(`${BASE}/factor-candidates/review-queue`);
  return r.json();
}

export async function reviewFactorCandidate(
  candidateId: number,
  action: ReviewAction
): Promise<ReviewResponse> {
  const r = await fetch(`${BASE}/factor-candidates/${candidateId}/review`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(action),
  });
  return r.json();
}

// Re-export types for candidates.ts and chat.ts
export type { FactorCandidate, CandidatesStats, ReviewResponse, ChatMessage };

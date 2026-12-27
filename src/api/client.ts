import type {
  AnalyticsResponse,
  Course,
  CrawlLogEntry,
  CrawlResponse,
  EvaluationResponse,
  HomePayload,
  ImageSearchFilters,
  ImageSearchResponse,
  IndexStatsResponse,
  OcrExtractResponse,
  OcrSearchResponse,
  PlatformRegistryItem,
  RankingModel,
  RelatedImagesResponse,
  SearchHistoryEntry,
  SearchResponse,
  SuggestResponse,
  VerticalSearchResponse,
} from '../types/ir';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export function fetchHome(): Promise<HomePayload> {
  return fetchJson<HomePayload>('/api/home');
}

export interface SearchParams {
  q?: string;
  model?: RankingModel;
  category?: string;
  difficulty?: string;
  provider?: string;
  price?: string;
  language?: string;
  source_type?: string;
  max_weeks?: string;
  sort?: string;
  compare?: boolean;
  expand?: boolean;
  cross_language?: boolean;
  fusion?: 'rrf' | 'linear';
  use_pagerank?: boolean;
  crawler_job_id?: string;
  page?: number;
  page_size?: number;
  skipHistory?: boolean;
  search_type?: 'text' | 'ocr';
}

export function fetchSearch(params: SearchParams): Promise<SearchResponse> {
  const qs = new URLSearchParams();
  if (params.q !== undefined) qs.set('q', params.q);
  if (params.model) qs.set('model', params.model);
  if (params.category && params.category !== 'All') qs.set('category', params.category);
  if (params.difficulty && params.difficulty !== 'All') qs.set('difficulty', params.difficulty);
  if (params.provider && params.provider !== 'All') qs.set('provider', params.provider);
  if (params.price && params.price !== 'All') qs.set('price', params.price);
  if (params.language && params.language !== 'All') qs.set('language', params.language);
  if (params.source_type && params.source_type !== 'All') qs.set('source_type', params.source_type);
  if (params.max_weeks) qs.set('max_weeks', params.max_weeks);
  if (params.sort) qs.set('sort', params.sort);
  if (params.compare) qs.set('compare', 'true');
  if (params.expand !== undefined) qs.set('expand', params.expand ? 'true' : 'false');
  if (params.cross_language) qs.set('cross_language', 'true');
  if (params.fusion) qs.set('fusion', params.fusion);
  if (params.use_pagerank) qs.set('use_pagerank', 'true');
  if (params.crawler_job_id) qs.set('crawler_job_id', params.crawler_job_id);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  if (params.skipHistory) qs.set('skipHistory', 'true');
  if (params.search_type) qs.set('search_type', params.search_type);
  return fetchJson<SearchResponse>(`/api/search?${qs.toString()}`);
}

export function fetchOcrExtract(imageDataUrl: string): Promise<OcrExtractResponse> {
  return fetchJson<OcrExtractResponse>('/api/ocr-extract', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ imageDataUrl }),
  });
}

export function fetchOcrSearch(payload: {
  imageDataUrl?: string;
  editedQuery?: string;
  model?: RankingModel;
  filters?: Record<string, string>;
  expand?: boolean;
  cross_language?: boolean;
  fusion?: 'rrf' | 'linear';
}): Promise<OcrSearchResponse> {
  return fetchJson<OcrSearchResponse>('/api/ocr-search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function fetchCourseDetails(courseId: string): Promise<{ course: Course; similar_courses: Course[] }> {
  return fetchJson<{ course: Course; similar_courses: Course[] }>(`/api/courses/${encodeURIComponent(courseId)}`);
}

export function extractCourseEducationalContent(
  courseId: string,
  options?: { max_lectures?: number; max_readings?: number }
): Promise<{ course: Course }> {
  return fetchJson<{ course: Course }>(`/api/courses/${encodeURIComponent(courseId)}/extract-content`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      max_lectures: options?.max_lectures ?? 6,
      max_readings: options?.max_readings ?? 5,
    }),
  });
}

export function fetchSuggestions(query: string, signal?: AbortSignal): Promise<SuggestResponse> {
  const qs = new URLSearchParams({ q: query });
  return fetchJson<SuggestResponse>(`/api/suggest?${qs.toString()}`, { signal });
}

export function fetchEvaluation(cutoffK = 10): Promise<EvaluationResponse> {
  return fetchJson<EvaluationResponse>(`/api/evaluation?k=${cutoffK}`);
}

export function fetchAnalytics(): Promise<AnalyticsResponse> {
  return fetchJson<AnalyticsResponse>('/api/analytics');
}

export function fetchPlatforms(): Promise<{ platforms: PlatformRegistryItem[] }> {
  return fetchJson<{ platforms: PlatformRegistryItem[] }>('/api/platforms');
}

export function fetchIndexStats(term = ''): Promise<IndexStatsResponse> {
  const qs = term ? `?term=${encodeURIComponent(term)}` : '';
  return fetchJson<IndexStatsResponse>(`/api/index-stats${qs}`);
}

export function triggerCrawl(sources: string[], limitPerSource = 10): Promise<CrawlResponse> {
  return fetchJson<CrawlResponse>('/api/crawl', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sources, limit_per_source: limitPerSource }),
  });
}

export function fetchCrawlLogs(): Promise<{ logs: CrawlLogEntry[]; dataset_meta: HomePayload['dataset_meta'] }> {
  return fetchJson<{ logs: CrawlLogEntry[]; dataset_meta: HomePayload['dataset_meta'] }>('/api/crawl/logs');
}

export function fetchHistory(): Promise<{ history: SearchHistoryEntry[] }> {
  return fetchJson<{ history: SearchHistoryEntry[] }>('/api/history');
}

export function deleteHistoryItem(id: string): Promise<{ history: SearchHistoryEntry[] }> {
  return fetchJson<{ history: SearchHistoryEntry[] }>(`/api/history/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
}

export function clearHistory(): Promise<{ history: SearchHistoryEntry[] }> {
  return fetchJson<{ history: SearchHistoryEntry[] }>('/api/history', {
    method: 'DELETE',
  });
}

export function fetchImageSearch(params: {
  q: string;
  filters?: Partial<ImageSearchFilters>;
  page?: number;
  page_size?: number;
}): Promise<ImageSearchResponse> {
  const qs = new URLSearchParams();
  qs.set('q', params.q);
  if (params.filters?.size && params.filters.size !== 'all') qs.set('size', params.filters.size);
  if (params.filters?.type && params.filters.type !== 'all') qs.set('type', params.filters.type);
  if (params.filters?.color && params.filters.color !== 'all') qs.set('color', params.filters.color);
  if (params.filters?.source && params.filters.source !== 'all') qs.set('source', params.filters.source);
  if (params.filters?.rights && params.filters.rights !== 'all') qs.set('rights', params.filters.rights);
  if (params.filters?.sort) qs.set('sort', params.filters.sort);
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  return fetchJson<ImageSearchResponse>(`/api/images?${qs.toString()}`);
}

export function fetchRelatedImages(params: {
  id: string;
  title: string;
  related_url?: string;
  limit?: number;
}): Promise<RelatedImagesResponse> {
  const qs = new URLSearchParams({
    id: params.id,
    title: params.title,
  });
  if (params.related_url) qs.set('related_url', params.related_url);
  if (params.limit) qs.set('limit', String(params.limit));
  return fetchJson<RelatedImagesResponse>(`/api/images/related?${qs.toString()}`);
}

export function fetchVerticalSearch(params: {
  q: string;
  tab: 'videos' | 'news' | 'books' | 'web';
  page?: number;
  page_size?: number;
}): Promise<VerticalSearchResponse> {
  const qs = new URLSearchParams({
    q: params.q,
    tab: params.tab,
  });
  if (params.page) qs.set('page', String(params.page));
  if (params.page_size) qs.set('page_size', String(params.page_size));
  return fetchJson<VerticalSearchResponse>(`/api/vertical-search?${qs.toString()}`);
}


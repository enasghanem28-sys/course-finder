import type {
  AnalyzeGraphResponse,
  CombineTfidfResponse,
  LinkAnalysisOverview,
  PageRankResponse,
  SpamDemoResponse,
} from '../types/linkAnalysis';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    const message =
      payload && typeof payload === 'object' && 'error' in payload && typeof payload.error === 'string'
        ? payload.error
        : `Request failed (${res.status})`;
    throw new Error(message);
  }
  return payload as T;
}

export function fetchLinkAnalysisOverview(): Promise<LinkAnalysisOverview> {
  return requestJson<LinkAnalysisOverview>('/api/link-analysis/overview');
}

export function fetchExerciseSolution(
  id: 'five_page' | 'eight_page' | 'assignment' | 'slide2_web',
  iterations: number,
  untilConvergence = false
): Promise<PageRankResponse> {
  const qs = new URLSearchParams({
    id,
    iterations: String(iterations),
    until_convergence: untilConvergence ? 'true' : 'false',
  });
  return requestJson<PageRankResponse>(`/api/link-analysis/exercise?${qs.toString()}`);
}

export function runPageRankRequest(payload: {
  graph_id?: string;
  nodes?: string[];
  edges?: [string, string][];
  iterations?: number;
  until_convergence?: boolean;
  max_iterations?: number;
}): Promise<PageRankResponse> {
  return requestJson<PageRankResponse>('/api/link-analysis/pagerank', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function analyzeCustomGraphRequest(payload: {
  graph_id?: string;
  nodes?: string[];
  edges?: [string, string][];
  selected_nodes?: string[];
}): Promise<AnalyzeGraphResponse> {
  return requestJson<AnalyzeGraphResponse>('/api/link-analysis/analyze-graph', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function fetchSpamDemo(farmSize: number, word: string, repeat: number): Promise<SpamDemoResponse> {
  const qs = new URLSearchParams({
    farm_size: String(farmSize),
    word,
    repeat: String(repeat),
  });
  return requestJson<SpamDemoResponse>(`/api/link-analysis/spam?${qs.toString()}`);
}

export function fetchCombineTfidf(
  query: string,
  graphId: 'five_page' | 'eight_page' | 'assignment'
): Promise<CombineTfidfResponse> {
  const qs = new URLSearchParams({ q: query, graph: graphId });
  return requestJson<CombineTfidfResponse>(`/api/link-analysis/combine-tfidf?${qs.toString()}`);
}

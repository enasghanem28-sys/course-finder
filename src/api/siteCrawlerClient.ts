import type {
  CrawledPageDetail,
  CrawlSearchResponse,
  DownloadFormat,
  SiteCrawlSnapshot,
  SiteCrawlSummary,
} from '../types/siteCrawler';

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

export function isSafeHttpUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

export function formatClockTime(isoTimestamp: string): string {
  const date = new Date(isoTimestamp);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export async function listSiteCrawlJobs(): Promise<SiteCrawlSummary[]> {
  const data = await requestJson<{ jobs: SiteCrawlSummary[] }>('/api/site-crawler/jobs');
  return Array.isArray(data.jobs) ? data.jobs : [];
}

export function startSiteCrawl(options: {
  url: string;
  max_pages: number;
  max_depth: number;
  delay_seconds: number;
}): Promise<SiteCrawlSnapshot> {
  return requestJson<SiteCrawlSnapshot>('/api/site-crawler/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  });
}

export function fetchSiteCrawlStatus(jobId: string): Promise<SiteCrawlSnapshot> {
  const qs = new URLSearchParams({ job_id: jobId });
  return requestJson<SiteCrawlSnapshot>(`/api/site-crawler/status?${qs.toString()}`);
}

export function pauseSiteCrawl(jobId: string): Promise<SiteCrawlSnapshot> {
  return requestJson<SiteCrawlSnapshot>('/api/site-crawler/pause', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId }),
  });
}

export function resumeSiteCrawl(jobId: string): Promise<SiteCrawlSnapshot> {
  return requestJson<SiteCrawlSnapshot>('/api/site-crawler/resume', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId }),
  });
}

export function stopSiteCrawl(jobId: string): Promise<SiteCrawlSnapshot> {
  return requestJson<SiteCrawlSnapshot>('/api/site-crawler/stop', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId }),
  });
}

export async function fetchCrawledPageDetail(jobId: string, nodeId: string): Promise<CrawledPageDetail> {
  const qs = new URLSearchParams({ job_id: jobId, node_id: nodeId });
  const data = await requestJson<{ page: CrawledPageDetail }>(`/api/site-crawler/page?${qs.toString()}`);
  return data.page;
}

export function searchCrawledContent(jobId: string, query: string): Promise<CrawlSearchResponse> {
  const qs = new URLSearchParams({ job_id: jobId, q: query });
  return requestJson<CrawlSearchResponse>(`/api/site-crawler/search?${qs.toString()}`);
}

export function getSiteCrawlDownloadUrl(jobId: string, type: DownloadFormat): string {
  const qs = new URLSearchParams({ job_id: jobId, type });
  return `/api/site-crawler/download?${qs.toString()}`;
}

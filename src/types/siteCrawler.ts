export type CrawlStatus = 'running' | 'paused' | 'completed' | 'stopped' | 'error';

export type DownloadFormat = 'csv' | 'json' | 'urls' | 'content';

export interface SiteCrawlSummary {
  job_id: string;
  seed_url: string;
  allowed_host: string;
  status: CrawlStatus;
  crawled_count: number;
  max_pages: number;
  discovered_count: number;
  started_at: string;
  finished_at: string | null;
}

export interface SiteCrawlStats {
  discovered: number;
  crawled: number;
  pending: number;
  failed: number;
  edges: number;
  progress_pct: number;
}

export interface CrawledPageSummary {
  node_id: string;
  url: string;
  short_path: string;
  title: string;
  excerpt: string;
  word_count: number;
  depth: number;
  status_code: number;
  crawled_at: string;
  total_links_count: number;
  internal_links_count: number;
  external_links_count: number;
  in_degree: number;
  out_degree: number;
  incoming_from: string[];
  outgoing_to: string[];
}

export interface ExtractedLink {
  url: string;
  text: string;
  is_internal: boolean;
}

export interface LinkedPageRef {
  node_id: string;
  url: string;
  title: string;
}

export interface CrawledPageDetail extends CrawledPageSummary {
  text: string;
  links: ExtractedLink[];
  internal_links: string[];
  external_links: string[];
  incoming_pages: LinkedPageRef[];
  outgoing_pages: LinkedPageRef[];
}

export interface PendingUrlEntry {
  url: string;
  depth: number;
}

export interface FailedUrlEntry {
  url: string;
  depth: number;
  reason: string;
  category: 'failed' | 'blocked' | 'skipped' | string;
  status_code: number | null;
  timestamp: string;
}

export interface CrawlGraphNode {
  id: string;
  url: string;
  short_path: string;
  title: string;
  depth: number;
  in_degree: number;
  out_degree: number;
}

export interface CrawlGraphData {
  nodes: CrawlGraphNode[];
  edges: Array<[string, string]>;
}

export interface CrawlLogEntry {
  timestamp: string;
  message: string;
}

export interface SiteCrawlSnapshot {
  job_id: string;
  seed_url: string;
  allowed_host: string;
  max_pages: number;
  max_depth: number;
  delay_seconds: number;
  effective_delay: number;
  status: CrawlStatus;
  status_reason: string;
  robots_status: string;
  current_url: string | null;
  started_at: string;
  finished_at: string | null;
  stats: SiteCrawlStats;
  pages: CrawledPageSummary[];
  pending_urls: PendingUrlEntry[];
  pending_truncated: boolean;
  failed_urls: FailedUrlEntry[];
  graph: CrawlGraphData;
  activity_log: CrawlLogEntry[];
}

export interface CrawlSearchHit {
  node_id: string;
  url: string;
  short_path: string;
  title: string;
  depth: number;
  word_count: number;
  in_degree: number;
  out_degree: number;
  score: number;
  match_count: number;
  title_matches: number;
  body_matches: number;
  matched_terms: string[];
  snippet: string;
}

export interface CrawlSearchResponse {
  query: string;
  total_matches: number;
  terms: string[];
  stems: string[];
  results: CrawlSearchHit[];
}

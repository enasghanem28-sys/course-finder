import {
  Download,
  ExternalLink,
  Globe,
  Pause,
  Play,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  fetchSiteCrawlStatus,
  formatClockTime,
  getSiteCrawlDownloadUrl,
  isSafeHttpUrl,
  listSiteCrawlJobs,
  pauseSiteCrawl,
  resumeSiteCrawl,
  startSiteCrawl,
  stopSiteCrawl,
} from '../api/siteCrawlerClient';
import { SiteCrawlGraph } from '../components/site-crawler/SiteCrawlGraph';
import { SiteCrawlPagesList } from '../components/site-crawler/SiteCrawlPagesList';
import { SiteCrawlSearch } from '../components/site-crawler/SiteCrawlSearch';
import type {
  CrawlStatus,
  DownloadFormat,
  SiteCrawlSnapshot,
  SiteCrawlSummary,
} from '../types/siteCrawler';

type WorkspaceTab = 'pages' | 'graph' | 'search' | 'queue';

const EXAMPLE_URLS = [
  'https://example.com',
  'https://books.toscrape.com',
  'https://quotes.toscrape.com',
];

const DOWNLOAD_OPTIONS: Array<{ type: DownloadFormat; label: string }> = [
  { type: 'csv', label: 'CSV Data' },
  { type: 'json', label: 'JSON Data' },
  { type: 'urls', label: 'Discovered URLs' },
  { type: 'content', label: 'Crawled Content' },
];

const STATUS_META: Record<CrawlStatus, { label: string; textClass: string; barFill: string }> = {
  running: { label: 'Crawling in progress', textClass: 'text-blue-700', barFill: '#1D4ED8' },
  paused: { label: 'Paused', textClass: 'text-amber-700', barFill: '#D97706' },
  completed: { label: 'Completed', textClass: 'text-teal-700', barFill: '#0F766E' },
  stopped: { label: 'Stopped', textClass: 'text-slate-700', barFill: '#475569' },
  error: { label: 'Error', textClass: 'text-red-700', barFill: '#DC2626' },
};

export function SiteCrawlerPage() {
  const [urlInput, setUrlInput] = useState('');
  const [maxPages, setMaxPages] = useState(12);
  const [maxDepth, setMaxDepth] = useState(2);
  const [delaySeconds, setDelaySeconds] = useState(0.6);

  const [recentJobs, setRecentJobs] = useState<SiteCrawlSummary[]>([]);
  const [snapshot, setSnapshot] = useState<SiteCrawlSnapshot | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('pages');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [controlBusy, setControlBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pollInFlightRef = useRef(false);
  const previousStatusRef = useRef<CrawlStatus | null>(null);

  const refreshJobList = useCallback(async () => {
    try {
      const jobs = await listSiteCrawlJobs();
      setRecentJobs(jobs);
    } catch {
      // Keep existing list if transient refresh fails
    }
  }, []);

  const loadJob = useCallback(async (jobId: string) => {
    try {
      const data = await fetchSiteCrawlStatus(jobId);
      setSnapshot(data);
      setSelectedNodeId(data.pages[0]?.node_id ?? null);
      previousStatusRef.current = data.status;
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load crawl session.');
    }
  }, []);

  // Load any existing/recent crawl sessions when opening the page
  useEffect(() => {
    let mounted = true;
    listSiteCrawlJobs()
      .then((jobs) => {
        if (!mounted) return;
        setRecentJobs(jobs);
        if (jobs.length > 0) {
          void loadJob(jobs[0].job_id);
        }
      })
      .catch(() => {
        // Ignore initial load error; user can start a fresh crawl
      });
    return () => {
      mounted = false;
    };
  }, [loadJob]);

  // Poll the active crawl session while it is running
  const activeJobId = snapshot?.job_id ?? null;
  const activeStatus = snapshot?.status ?? null;

  useEffect(() => {
    if (!activeJobId || activeStatus !== 'running') {
      return;
    }
    let cancelled = false;
    const poll = async () => {
      if (pollInFlightRef.current || cancelled) return;
      pollInFlightRef.current = true;
      try {
        const next = await fetchSiteCrawlStatus(activeJobId);
        if (cancelled) return;
        setSnapshot(next);
        if (previousStatusRef.current === 'running' && next.status !== 'running') {
          void refreshJobList();
        }
        previousStatusRef.current = next.status;
      } catch {
        // Keep last valid snapshot and retry on next tick
      } finally {
        pollInFlightRef.current = false;
      }
    };

    const timer = window.setInterval(() => {
      void poll();
    }, 750);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeJobId, activeStatus, refreshJobList]);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = urlInput.trim();
    if (!trimmed) {
      setError('Please enter a website URL to start crawling.');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const created = await startSiteCrawl({
        url: trimmed,
        max_pages: maxPages,
        max_depth: maxDepth,
        delay_seconds: delaySeconds,
      });
      setSnapshot(created);
      setSelectedNodeId(null);
      setActiveTab('pages');
      previousStatusRef.current = created.status;
      void refreshJobList();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start crawling that URL.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleControl = async (action: 'pause' | 'resume' | 'stop') => {
    if (!snapshot) return;
    setControlBusy(true);
    setError(null);
    try {
      const updated =
        action === 'pause'
          ? await pauseSiteCrawl(snapshot.job_id)
          : action === 'resume'
          ? await resumeSiteCrawl(snapshot.job_id)
          : await stopSiteCrawl(snapshot.job_id);
      setSnapshot(updated);
      previousStatusRef.current = updated.status;
      void refreshJobList();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Unable to ${action} crawl.`);
    } finally {
      setControlBusy(false);
    }
  };

  const handleOpenPage = (nodeId: string) => {
    setSelectedNodeId(nodeId);
    setActiveTab('pages');
  };

  const handleInspectInGraph = (nodeId: string) => {
    setSelectedNodeId(nodeId);
    setActiveTab('graph');
  };

  const isRunning = snapshot?.status === 'running';
  const isPaused = snapshot?.status === 'paused';
  const statusInfo = snapshot ? STATUS_META[snapshot.status] : null;
  const progressPct = snapshot ? Math.max(0, Math.min(100, snapshot.stats.progress_pct)) : 0;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-8">
      {/* Page Header */}
      <section className="max-w-3xl space-y-2.5">
        <p className="text-xs font-medium text-slate-500">
          Link Analysis · Crawling &amp; Directed Web Graph
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Full Website Crawler
        </h1>
        <p className="text-base text-slate-600 leading-relaxed">
          Enter a public website URL to run a live breadth-first crawl, extract page titles, text, and
          hyperlinks, inspect the directed link graph, search crawled content, and download the results.
        </p>
      </section>

      {/* URL Input & Crawl Controls */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-5">
        <form onSubmit={handleStart} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="site-crawler-url" className="block text-sm font-medium text-slate-900">
              Seed Website URL
            </label>
            <div className="relative">
              <Globe
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="site-crawler-url"
                type="text"
                inputMode="url"
                autoComplete="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://example.com"
                className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-10 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
              />
            </div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span>Try an example:</span>
              {EXAMPLE_URLS.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => setUrlInput(example)}
                  className="font-mono text-blue-700 hover:underline cursor-pointer"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <label className="space-y-1 block">
              <span className="text-xs font-medium text-slate-700">Max pages (1–50)</span>
              <input
                type="number"
                min={1}
                max={50}
                step={1}
                value={maxPages}
                onChange={(e) => setMaxPages(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-mono tabular-nums text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>

            <label className="space-y-1 block">
              <span className="text-xs font-medium text-slate-700">Max crawling depth (0–5)</span>
              <input
                type="number"
                min={0}
                max={5}
                step={1}
                value={maxDepth}
                onChange={(e) => setMaxDepth(Math.max(0, Math.min(5, Number(e.target.value) || 0)))}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-mono tabular-nums text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>

            <label className="space-y-1 block">
              <span className="text-xs font-medium text-slate-700">Request delay in seconds (0.5–5.0)</span>
              <input
                type="number"
                min={0.5}
                max={5.0}
                step={0.1}
                value={delaySeconds}
                onChange={(e) =>
                  setDelaySeconds(Math.max(0.5, Math.min(5.0, Number(e.target.value) || 0.5)))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-mono tabular-nums text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-800 transition-colors disabled:opacity-50 cursor-pointer"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              {submitting ? 'Starting...' : 'Start Crawling'}
            </button>

            <button
              type="button"
              onClick={() => void handleControl('pause')}
              disabled={!isRunning || controlBusy}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              <Pause className="h-4 w-4" aria-hidden="true" />
              Pause
            </button>

            <button
              type="button"
              onClick={() => void handleControl('resume')}
              disabled={!isPaused || controlBusy}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              Resume
            </button>

            <button
              type="button"
              onClick={() => void handleControl('stop')}
              disabled={(!isRunning && !isPaused) || controlBusy}
              className="inline-flex items-center gap-2 rounded-lg border border-red-200 bg-white px-4 py-2.5 text-sm font-medium text-red-700 hover:bg-red-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              <Square className="h-4 w-4" aria-hidden="true" />
              Stop
            </button>
          </div>
        </form>

        <p className="flex items-start gap-2 text-xs text-slate-500">
          <ShieldCheck className="h-4 w-4 shrink-0 text-teal-700 mt-0.5" aria-hidden="true" />
          <span>
            Respects <code className="font-mono text-slate-700">robots.txt</code>, stays within the
            selected website, pauses politely between requests, skips duplicate URLs, and never bypasses
            authentication or restricted pages.
          </span>
        </p>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
            {error}
          </div>
        )}

        {recentJobs.length > 0 && (
          <div className="border-t border-slate-100 pt-4 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-medium text-slate-600">Recent sessions:</span>
            {recentJobs.map((job) => {
              const active = snapshot?.job_id === job.job_id;
              return (
                <button
                  key={job.job_id}
                  type="button"
                  onClick={() => void loadJob(job.job_id)}
                  className={`rounded-md border px-2.5 py-1 font-mono transition-colors cursor-pointer ${
                    active
                      ? 'border-blue-700 bg-blue-50 text-blue-800'
                      : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {job.allowed_host} ({job.crawled_count}/{job.max_pages} · {job.status})
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Live Crawling Dashboard or Initial Guide */}
      {!snapshot ? (
        <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-1.5">
            <p className="text-xs font-mono font-semibold text-blue-700">Step 1 · Discover</p>
            <h2 className="text-sm font-semibold text-slate-900">Start from a seed URL</h2>
            <p className="text-sm text-slate-600 leading-relaxed">
              Reads <code className="font-mono text-xs">robots.txt</code>, fetches the starting HTML page,
              and extracts every hyperlink while keeping internal links in a queue.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-1.5">
            <p className="text-xs font-mono font-semibold text-teal-700">Step 2 · Crawl &amp; Map</p>
            <h2 className="text-sm font-semibold text-slate-900">Build the directed graph</h2>
            <p className="text-sm text-slate-600 leading-relaxed">
              Visits unvisited internal pages breadth-first up to your page and depth limits. Each page
              becomes a node; each hyperlink becomes a directed edge with in-degree and out-degree.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-1.5">
            <p className="text-xs font-mono font-semibold text-amber-700">Step 3 · Search &amp; Export</p>
            <h2 className="text-sm font-semibold text-slate-900">Inspect and download results</h2>
            <p className="text-sm text-slate-600 leading-relaxed">
              Read extracted page text and links, search across all crawled pages with matching excerpts,
              and export results as CSV, JSON, URL lists, or plain text.
            </p>
          </div>
        </section>
      ) : (
        <div className="space-y-6">
          {/* Progress, Metrics, and Downloads */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs">
                  <span className={`font-semibold ${statusInfo?.textClass ?? 'text-slate-700'}`}>
                    {statusInfo?.label}
                  </span>
                  <span className="text-slate-300">·</span>
                  <span className="font-mono text-slate-600">Host: {snapshot.allowed_host}</span>
                  <span className="text-slate-300">·</span>
                  <span className="font-mono tabular-nums text-slate-500">
                    Limit {snapshot.max_pages} pages · Depth {snapshot.max_depth} · Delay{' '}
                    {snapshot.effective_delay.toFixed(1)}s
                  </span>
                </div>
                {snapshot.status_reason && (
                  <p className="text-sm text-slate-700">{snapshot.status_reason}</p>
                )}
                {isRunning && snapshot.current_url && (
                  <p className="text-xs text-slate-600 break-all">
                    Fetching: <span className="font-mono text-slate-900">{snapshot.current_url}</span>
                  </p>
                )}
                <p className="text-xs text-slate-500">{snapshot.robots_status}</p>
              </div>

              <div className="text-right shrink-0">
                <p className="text-2xl font-bold font-mono tabular-nums text-slate-900">{progressPct}%</p>
                <p className="text-xs text-slate-500">Progress</p>
              </div>
            </div>

            {/* SVG Progress Bar (no inline HTML style) */}
            <svg
              viewBox="0 0 100 2"
              preserveAspectRatio="none"
              className="h-2.5 w-full rounded-full overflow-hidden block"
              role="progressbar"
              aria-valuenow={progressPct}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Crawling progress"
            >
              <rect x="0" y="0" width="100" height="2" fill="#E2E8F0" />
              <rect x="0" y="0" width={progressPct} height="2" fill={statusInfo?.barFill ?? '#1D4ED8'} />
            </svg>

            {/* 5 Summary Counters */}
            <div className="grid grid-cols-2 gap-4 border-t border-slate-100 pt-4 sm:grid-cols-5">
              <div>
                <p className="text-xs text-slate-500">Total discovered</p>
                <p className="mt-0.5 text-2xl font-bold font-mono tabular-nums text-slate-900">
                  {snapshot.stats.discovered}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Successfully crawled</p>
                <p className="mt-0.5 text-2xl font-bold font-mono tabular-nums text-teal-700">
                  {snapshot.stats.crawled}
                  <span className="text-sm font-normal text-slate-400">/{snapshot.max_pages}</span>
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Pending URLs</p>
                <p className="mt-0.5 text-2xl font-bold font-mono tabular-nums text-blue-700">
                  {snapshot.stats.pending}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Failed / Blocked</p>
                <p className="mt-0.5 text-2xl font-bold font-mono tabular-nums text-slate-900">
                  {snapshot.stats.failed}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Directed edges</p>
                <p className="mt-0.5 text-2xl font-bold font-mono tabular-nums text-amber-700">
                  {snapshot.stats.edges}
                </p>
              </div>
            </div>

            {/* Download Actions */}
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              <span className="text-xs font-medium text-slate-600 mr-1">Download results:</span>
              {DOWNLOAD_OPTIONS.map((opt) => (
                <a
                  key={opt.type}
                  href={getSiteCrawlDownloadUrl(snapshot.job_id, opt.type)}
                  download
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100 transition-colors"
                >
                  <Download className="h-3.5 w-3.5 text-slate-600" aria-hidden="true" />
                  {opt.label}
                </a>
              ))}
            </div>
          </section>

          {/* Workspace Tabs */}
          <div className="border-b border-slate-200 overflow-x-auto">
            <nav className="flex items-center gap-1 min-w-max pb-px" aria-label="Crawler views" role="tablist">
              {(
                [
                  { id: 'pages', label: `Crawled Pages (${snapshot.stats.crawled})` },
                  { id: 'graph', label: `Website Graph (${snapshot.stats.crawled})` },
                  { id: 'search', label: 'Search Content' },
                  { id: 'queue', label: `Queue & Failed (${snapshot.stats.pending + snapshot.stats.failed})` },
                ] as const
              ).map((tab) => {
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setActiveTab(tab.id)}
                    className={`border-b-2 px-4 py-3 text-sm font-medium whitespace-nowrap shrink-0 transition-colors cursor-pointer ${
                      active
                        ? 'border-blue-700 text-blue-700'
                        : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900'
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </nav>
          </div>

          {/* Active Tab Content */}
          {activeTab === 'pages' && (
            <SiteCrawlPagesList
              jobId={snapshot.job_id}
              pages={snapshot.pages}
              selectedNodeId={selectedNodeId}
              onSelectNode={setSelectedNodeId}
              onInspectInGraph={handleInspectInGraph}
            />
          )}

          {activeTab === 'graph' && (
            <SiteCrawlGraph
              graph={snapshot.graph}
              selectedNodeId={selectedNodeId}
              onSelectNode={setSelectedNodeId}
              onViewPageContent={handleOpenPage}
            />
          )}

          {activeTab === 'search' && (
            <SiteCrawlSearch
              jobId={snapshot.job_id}
              crawledCount={snapshot.stats.crawled}
              onViewPage={handleOpenPage}
            />
          )}

          {activeTab === 'queue' && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                {/* Pending URLs */}
                <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                  <div className="border-b border-slate-200 px-5 py-3.5">
                    <h2 className="text-sm font-semibold text-slate-900">
                      Pending URLs ({snapshot.stats.pending})
                    </h2>
                    <p className="text-xs text-slate-500">
                      Discovered internal URLs waiting in the breadth-first queue.
                    </p>
                  </div>
                  {snapshot.pending_urls.length === 0 ? (
                    <p className="p-6 text-center text-xs text-slate-500">No pending URLs in the queue.</p>
                  ) : (
                    <div className="max-h-80 overflow-y-auto overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-slate-100 bg-slate-50 text-slate-600">
                          <tr>
                            <th className="px-4 py-2 font-medium">#</th>
                            <th className="px-4 py-2 font-medium">URL</th>
                            <th className="px-4 py-2 font-medium text-right">Depth</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {snapshot.pending_urls.map((item, idx) => (
                            <tr key={item.url}>
                              <td className="px-4 py-2 font-mono tabular-nums text-slate-400">{idx + 1}</td>
                              <td className="px-4 py-2 font-mono text-slate-800 break-all">
                                {isSafeHttpUrl(item.url) ? (
                                  <a
                                    href={item.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 hover:text-blue-700 hover:underline"
                                  >
                                    <span>{item.url}</span>
                                    <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                                  </a>
                                ) : (
                                  item.url
                                )}
                              </td>
                              <td className="px-4 py-2 font-mono tabular-nums text-right text-slate-600">
                                {item.depth}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {snapshot.pending_truncated && (
                        <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
                          Showing the first {snapshot.pending_urls.length} queued URLs. Download Discovered
                          URLs for the complete list.
                        </p>
                      )}
                    </div>
                  )}
                </div>

                {/* Failed / Blocked / Skipped URLs */}
                <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                  <div className="border-b border-slate-200 px-5 py-3.5">
                    <h2 className="text-sm font-semibold text-slate-900">
                      Failed, Blocked &amp; Skipped ({snapshot.stats.failed})
                    </h2>
                    <p className="text-xs text-slate-500">
                      Pages disallowed by robots.txt, inaccessible, redirected externally, or non-HTML.
                    </p>
                  </div>
                  {snapshot.failed_urls.length === 0 ? (
                    <p className="p-6 text-center text-xs text-slate-500">No failed or blocked URLs.</p>
                  ) : (
                    <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                      {snapshot.failed_urls.map((entry, idx) => {
                        const catClass =
                          entry.category === 'failed'
                            ? 'text-red-700'
                            : entry.category === 'blocked'
                            ? 'text-amber-700'
                            : 'text-slate-600';
                        return (
                          <div key={`${entry.url}-${idx}`} className="px-4 py-3 space-y-1 text-xs">
                            <div className="flex items-center justify-between gap-2">
                              <span className={`font-semibold uppercase ${catClass}`}>
                                {entry.category}
                                {entry.status_code ? ` · HTTP ${entry.status_code}` : ''}
                              </span>
                              <span className="font-mono tabular-nums text-slate-400">
                                Depth {entry.depth} · {formatClockTime(entry.timestamp)}
                              </span>
                            </div>
                            <p className="font-mono text-slate-800 break-all">{entry.url}</p>
                            <p className="text-slate-600">{entry.reason}</p>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>

              {/* Activity Log */}
              <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
                <div className="border-b border-slate-200 px-5 py-3.5">
                  <h2 className="text-sm font-semibold text-slate-900">Live Crawl Activity</h2>
                </div>
                {snapshot.activity_log.length === 0 ? (
                  <p className="p-6 text-center text-xs text-slate-500">No crawl events recorded yet.</p>
                ) : (
                  <ul className="max-h-72 overflow-y-auto divide-y divide-slate-100 px-5 py-1 text-xs">
                    {snapshot.activity_log.map((entry, idx) => (
                      <li key={`${entry.timestamp}-${idx}`} className="py-2 flex items-start gap-3">
                        <span className="font-mono tabular-nums text-slate-400 shrink-0">
                          {formatClockTime(entry.timestamp)}
                        </span>
                        <span className="text-slate-700 break-words">{entry.message}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

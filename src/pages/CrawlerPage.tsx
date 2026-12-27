import { AlertCircle, Ban, CheckCircle2, Globe, Loader2, Play, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchCrawlLogs, fetchPlatforms, triggerCrawl } from '../api/client';
import type { CrawlLogEntry, CrawlResponse, PlatformRegistryItem } from '../types/ir';

interface CrawlerPageProps {
  onViewCourse: (courseId: string) => void;
  onSearchCrawled: () => void;
}

export function CrawlerPage({ onViewCourse, onSearchCrawled }: CrawlerPageProps) {
  const [platforms, setPlatforms] = useState<PlatformRegistryItem[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([
    'coursera',
    'udacity',
    'edx',
    'mit_ocw',
    'stanford_see',
    'harvard_pll',
  ]);
  const [limitPerSource, setLimitPerSource] = useState(10);
  const [logs, setLogs] = useState<CrawlLogEntry[]>([]);
  const [totalCrawled, setTotalCrawled] = useState<number>(0);
  const [totalCourses, setTotalCourses] = useState<number>(0);
  const [loadingLogs, setLoadingLogs] = useState(true);
  const [running, setRunning] = useState(false);
  const [lastResult, setLastResult] = useState<CrawlResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = () => {
    setLoadingLogs(true);
    Promise.all([fetchCrawlLogs(), fetchPlatforms()])
      .then(([logRes, platRes]) => {
        setLogs(logRes.logs);
        setTotalCrawled(logRes.dataset_meta.crawled_courses ?? 0);
        setTotalCourses(logRes.dataset_meta.total_courses ?? 0);
        setPlatforms(platRes.platforms || []);
        setLoadingLogs(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load crawler data');
        setLoadingLogs(false);
      });
  };

  useEffect(() => {
    loadData();
  }, []);

  const enabledPlatforms = platforms.filter((p) => p.enabled);
  const disabledPlatforms = platforms.filter((p) => !p.enabled);

  const toggleSource = (id: string) => {
    setSelectedSources((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleRunCrawl = async () => {
    if (selectedSources.length === 0) return;
    setRunning(true);
    setError(null);
    setLastResult(null);
    try {
      const res = await triggerCrawl(selectedSources, limitPerSource);
      setLastResult(res);
      setRunning(false);
      loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Crawl execution failed');
      setRunning(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-10">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2 max-w-3xl">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Verified Educational Web Crawler Console
          </h1>
          <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
            Discovers and extracts real courses from verified educational platforms with{' '}
            <span className="font-mono text-slate-800">robots.txt</span> compliance, SHA-256 content-hash change
            detection, exact HTML/text preservation, and zero fabricated metadata.
          </p>
        </div>

        <button
          type="button"
          onClick={onSearchCrawled}
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:border-blue-700 hover:text-blue-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
        >
          Search Verified Catalog
        </button>
      </div>

      {/* Corpus Summary */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-4 font-mono tabular-nums">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="font-sans text-xs font-medium text-slate-500">Total Indexed Courses</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">{totalCourses || '—'}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="font-sans text-xs font-medium text-slate-500">Verified Crawled Courses</div>
          <div className="mt-1 text-2xl font-semibold text-blue-700">{totalCrawled}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="font-sans text-xs font-medium text-slate-500">Verified Enabled Platforms</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-700">{enabledPlatforms.length || 6}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="font-sans text-xs font-medium text-slate-500">Crawl Runs Logged</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">{logs.length}</div>
        </div>
      </section>

      {/* Enabled Platforms Selection & Trigger */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-slate-100 pb-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-700" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Enabled Educational Platforms ({enabledPlatforms.length})
              </h2>
              <p className="text-xs text-slate-500">
                Verified HTTPS platforms allowing automated catalog/Schema.org extraction with polite delays.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <label htmlFor="crawl-limit" className="text-xs font-medium text-slate-700">
              Max per platform:
            </label>
            <select
              id="crawl-limit"
              value={limitPerSource}
              onChange={(e) => setLimitPerSource(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
            >
              <option value={5}>5 courses</option>
              <option value={10}>10 courses</option>
              <option value={15}>15 courses</option>
              <option value={20}>20 courses</option>
            </select>

            <button
              type="button"
              disabled={running || selectedSources.length === 0}
              onClick={handleRunCrawl}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 disabled:opacity-50 transition-colors whitespace-nowrap cursor-pointer"
            >
              {running ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{running ? 'Crawling Platforms...' : 'Run Incremental Crawl'}</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {enabledPlatforms.map((plat) => {
            const checked = selectedSources.includes(plat.id);
            return (
              <label
                key={plat.id}
                className={`flex flex-col justify-between gap-3 rounded-xl border p-4 cursor-pointer transition-colors ${
                  checked ? 'border-blue-600 bg-blue-50/40' : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                      <Globe className="h-4 w-4 text-blue-700 shrink-0" aria-hidden="true" />
                      <span>{plat.name}</span>
                    </div>
                    <p className="font-mono text-xs text-slate-500">{plat.domain}</p>
                  </div>
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleSource(plat.id)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-700"
                  />
                </div>
                <div className="space-y-1 text-xs text-slate-600">
                  <p>{plat.method}</p>
                  <p className="text-emerald-700 font-medium">{plat.robots_status}</p>
                </div>
              </label>
            );
          })}
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-800 flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        {lastResult && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-emerald-900">
              <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              <span>
                Crawl completed: {lastResult.total_added} added, {lastResult.total_updated ?? 0} updated and indexed.
              </span>
            </div>
            {lastResult.new_courses.length > 0 && (
              <ul className="divide-y divide-emerald-200/70 rounded-lg border border-emerald-200 bg-white text-xs">
                {lastResult.new_courses.slice(0, 15).map((c) => (
                  <li key={c.course_id} className="flex items-start justify-between gap-3 px-3 py-2">
                    <button
                      type="button"
                      dir="auto"
                      onClick={() => onViewCourse(c.course_id)}
                      className="font-medium text-slate-900 hover:text-blue-700 text-start cursor-pointer"
                    >
                      {c.title}
                    </button>
                    <span className="text-slate-500 shrink-0">
                      {c.provider} · {c.category}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      {/* Disabled / Policy-Restricted Platforms (Honest Verification Record) */}
      {disabledPlatforms.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-4">
          <div className="flex items-center gap-2">
            <Ban className="h-5 w-5 text-slate-500" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Disabled Platforms — Policy &amp; Access Verification ({disabledPlatforms.length})
              </h2>
              <p className="text-xs text-slate-500">
                Platforms tested and intentionally disabled to respect robots.txt, anti-bot protections, or client-only rendering. No synthetic fallback courses are fabricated for these domains.
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th className="px-4 py-2.5 font-medium">Platform</th>
                  <th className="px-4 py-2.5 font-medium">Domain</th>
                  <th className="px-4 py-2.5 font-medium">Verification Status</th>
                  <th className="px-4 py-2.5 font-medium">Technical / Policy Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {disabledPlatforms.map((plat) => (
                  <tr key={plat.id}>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{plat.name}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-500">{plat.domain}</td>
                    <td className="px-4 py-2.5 text-amber-800 font-medium">{plat.robots_status}</td>
                    <td className="px-4 py-2.5 text-slate-600">{plat.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Crawl Audit Logs */}
      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-lg font-semibold text-slate-900">Crawler Execution History</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Persisted in SQLite <span className="font-mono">crawl_logs</span> showing discovered URLs, extractions, incremental updates, duplicates skipped, and failures.
          </p>
        </div>

        {loadingLogs ? (
          <div className="p-6 text-xs text-slate-500">Loading crawl logs...</div>
        ) : logs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No crawl runs logged yet. Click "Run Incremental Crawl" above to discover live courses.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th className="px-5 py-3 font-medium">Platform</th>
                  <th className="px-4 py-3 font-medium">Domain</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-3 py-3 font-medium text-right">Discovered</th>
                  <th className="px-3 py-3 font-medium text-right">Extracted</th>
                  <th className="px-3 py-3 font-medium text-right">Added</th>
                  <th className="px-3 py-3 font-medium text-right">Updated</th>
                  <th className="px-3 py-3 font-medium text-right">Skipped</th>
                  <th className="px-3 py-3 font-medium text-right">Failed</th>
                  <th className="px-5 py-3 font-medium">Finished</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {logs.map((log, idx) => (
                  <tr key={log.id ?? idx} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 font-medium text-slate-900">{log.source_name}</td>
                    <td className="px-4 py-3 font-mono text-slate-600">{log.source_domain}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`font-medium capitalize ${
                          log.status === 'success'
                            ? 'text-emerald-700'
                            : log.status === 'partial'
                            ? 'text-amber-700'
                            : 'text-red-700'
                        }`}
                      >
                        {log.status}
                      </span>
                    </td>
                    <td className="px-3 py-3 text-right font-mono">{log.urls_discovered}</td>
                    <td className="px-3 py-3 text-right font-mono">{log.courses_extracted ?? log.courses_added}</td>
                    <td className="px-3 py-3 text-right font-mono font-semibold text-blue-700">
                      {log.courses_added}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-emerald-700">
                      {log.courses_updated ?? 0}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-slate-600">{log.courses_skipped}</td>
                    <td className="px-3 py-3 text-right font-mono text-red-700">
                      {log.failed_extractions ?? log.errors?.length ?? 0}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {new Date(log.finished_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

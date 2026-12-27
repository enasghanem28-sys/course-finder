import {
  ArrowDownLeft,
  ArrowUpRight,
  Check,
  Copy,
  ExternalLink,
  Network,
  Search,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  fetchCrawledPageDetail,
  formatClockTime,
  isSafeHttpUrl,
} from '../../api/siteCrawlerClient';
import type { CrawledPageDetail, CrawledPageSummary } from '../../types/siteCrawler';

interface SiteCrawlPagesListProps {
  jobId: string;
  pages: CrawledPageSummary[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  onInspectInGraph: (nodeId: string) => void;
}

type DetailSubTab = 'text' | 'links';
type LinkFilter = 'all' | 'internal' | 'external';

export function SiteCrawlPagesList({
  jobId,
  pages,
  selectedNodeId,
  onSelectNode,
  onInspectInGraph,
}: SiteCrawlPagesListProps) {
  const [filterText, setFilterText] = useState('');
  const [detail, setDetail] = useState<CrawledPageDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<DetailSubTab>('text');
  const [linkFilter, setLinkFilter] = useState<LinkFilter>('all');
  const [copied, setCopied] = useState(false);

  const activeNodeId = useMemo(() => {
    if (selectedNodeId && pages.some((p) => p.node_id === selectedNodeId)) {
      return selectedNodeId;
    }
    return pages.length > 0 ? pages[0].node_id : null;
  }, [selectedNodeId, pages]);

  // Also refresh when degree counts change on the active page during a live crawl
  const activeSummary = useMemo(
    () => (activeNodeId ? pages.find((p) => p.node_id === activeNodeId) ?? null : null),
    [activeNodeId, pages]
  );

  useEffect(() => {
    setFilterText('');
    setDetailTab('text');
    setLinkFilter('all');
    setCopied(false);
  }, [jobId]);

  useEffect(() => {
    if (!activeNodeId) {
      setDetail(null);
      setDetailError(null);
      return;
    }
    let cancelled = false;
    setLoadingDetail(true);
    setDetailError(null);
    setCopied(false);

    fetchCrawledPageDetail(jobId, activeNodeId)
      .then((data) => {
        if (!cancelled) {
          setDetail(data);
          setLoadingDetail(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDetailError(err instanceof Error ? err.message : 'Unable to load page details.');
          setLoadingDetail(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [jobId, activeNodeId, activeSummary?.in_degree, activeSummary?.out_degree]);

  const filteredPages = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return pages;
    return pages.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        p.url.toLowerCase().includes(q) ||
        p.node_id.toLowerCase().includes(q)
    );
  }, [pages, filterText]);

  const visibleLinks = useMemo(() => {
    if (!detail) return [];
    if (linkFilter === 'internal') return detail.links.filter((l) => l.is_internal);
    if (linkFilter === 'external') return detail.links.filter((l) => !l.is_internal);
    return detail.links;
  }, [detail, linkFilter]);

  const handleCopyText = async () => {
    if (!detail?.text) return;
    try {
      await navigator.clipboard.writeText(detail.text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  if (pages.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
        <p className="text-sm font-medium text-slate-900">No pages crawled yet</p>
        <p className="mt-1 text-sm text-slate-500">
          Each downloaded HTML page will appear here with its title, extracted text, hyperlinks, and link counts.
        </p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* Left Column: Crawled Pages Directory */}
      <div className="rounded-xl border border-slate-200 bg-white lg:col-span-5 flex flex-col overflow-hidden">
        <div className="border-b border-slate-200 p-3.5 space-y-2.5">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="text"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter pages by title, URL, or ID..."
              aria-label="Filter crawled pages"
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </div>
          <p className="text-xs text-slate-500 font-mono tabular-nums">
            Showing {filteredPages.length} of {pages.length} crawled {pages.length === 1 ? 'page' : 'pages'}
          </p>
        </div>

        <div className="divide-y divide-slate-100 max-h-[640px] overflow-y-auto">
          {filteredPages.length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">No pages match your filter.</p>
          ) : (
            filteredPages.map((page) => {
              const selected = page.node_id === activeNodeId;
              return (
                <button
                  key={page.node_id}
                  type="button"
                  onClick={() => onSelectNode(page.node_id)}
                  className={`w-full text-left px-4 py-3.5 transition-colors cursor-pointer space-y-1 ${
                    selected ? 'bg-blue-50/80' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className={`font-mono font-semibold ${selected ? 'text-blue-700' : 'text-slate-900'}`}>
                      {page.node_id}
                    </span>
                    <span className="font-mono tabular-nums text-slate-500">
                      Depth {page.depth} · {page.word_count.toLocaleString()} words
                    </span>
                  </div>
                  <p className="text-sm font-medium text-slate-900 line-clamp-1">{page.title}</p>
                  <p className="text-xs font-mono text-slate-500 line-clamp-1">{page.short_path}</p>
                  <div className="flex items-center gap-3 pt-0.5 text-xs font-mono tabular-nums">
                    <span className="text-teal-700">In {page.in_degree}</span>
                    <span className="text-amber-700">Out {page.out_degree}</span>
                    <span className="text-slate-500">
                      {page.total_links_count} {page.total_links_count === 1 ? 'link' : 'links'}
                    </span>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Right Column: Full Extracted Content & Hyperlinks */}
      <div className="rounded-xl border border-slate-200 bg-white lg:col-span-7 flex flex-col overflow-hidden">
        {detailError ? (
          <div className="p-6 text-sm text-red-700">{detailError}</div>
        ) : !detail && loadingDetail ? (
          <div className="p-10 text-center text-sm text-slate-500">Loading extracted page content...</div>
        ) : detail ? (
          <>
            <div className="border-b border-slate-200 p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 font-mono tabular-nums">
                <span>
                  <strong className="text-slate-900">{detail.node_id}</strong> · HTTP {detail.status_code} · Depth{' '}
                  {detail.depth} · {detail.word_count.toLocaleString()} words
                </span>
                <span>{formatClockTime(detail.crawled_at)}</span>
              </div>

              <h2 className="text-lg font-semibold text-slate-900 leading-snug break-words">
                {detail.title}
              </h2>

              {isSafeHttpUrl(detail.url) ? (
                <a
                  href={detail.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-start gap-1.5 text-xs text-blue-700 hover:underline break-all"
                >
                  <span>{detail.url}</span>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                </a>
              ) : (
                <p className="text-xs text-slate-500 break-all">{detail.url}</p>
              )}

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => onInspectInGraph(detail.node_id)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  <Network className="h-3.5 w-3.5" aria-hidden="true" />
                  Inspect in Graph
                </button>
                <button
                  type="button"
                  onClick={handleCopyText}
                  disabled={!detail.text}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors disabled:opacity-50 cursor-pointer"
                >
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-teal-700" aria-hidden="true" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      Copy Text
                    </>
                  )}
                </button>
              </div>

              {/* Compact Link Metrics */}
              <div className="grid grid-cols-2 gap-3 pt-2 sm:grid-cols-4 border-t border-slate-100">
                <div>
                  <p className="text-xs text-slate-500">Incoming (in-degree)</p>
                  <p className="text-sm font-semibold font-mono tabular-nums text-teal-700">
                    {detail.in_degree}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Outgoing (out-degree)</p>
                  <p className="text-sm font-semibold font-mono tabular-nums text-amber-700">
                    {detail.out_degree}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Internal links</p>
                  <p className="text-sm font-semibold font-mono tabular-nums text-slate-900">
                    {detail.internal_links_count}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">External links</p>
                  <p className="text-sm font-semibold font-mono tabular-nums text-slate-900">
                    {detail.external_links_count}
                  </p>
                </div>
              </div>

              {/* Connected Crawled Pages */}
              {(detail.incoming_pages.length > 0 || detail.outgoing_pages.length > 0) && (
                <div className="grid grid-cols-1 gap-3 pt-1 sm:grid-cols-2">
                  <div className="space-y-1">
                    <p className="inline-flex items-center gap-1 text-xs font-medium text-teal-700">
                      <ArrowDownLeft className="h-3.5 w-3.5" aria-hidden="true" />
                      Incoming from ({detail.incoming_pages.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {detail.incoming_pages.slice(0, 12).map((ref) => (
                        <button
                          key={ref.node_id}
                          type="button"
                          onClick={() => onSelectNode(ref.node_id)}
                          title={ref.title}
                          className="rounded border border-teal-200 bg-teal-50/70 px-1.5 py-0.5 text-xs font-mono text-teal-800 hover:bg-teal-100 cursor-pointer"
                        >
                          {ref.node_id}
                        </button>
                      ))}
                      {detail.incoming_pages.length === 0 && (
                        <span className="text-xs text-slate-400">None</span>
                      )}
                    </div>
                  </div>
                  <div className="space-y-1">
                    <p className="inline-flex items-center gap-1 text-xs font-medium text-amber-700">
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                      Outgoing to ({detail.outgoing_pages.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {detail.outgoing_pages.slice(0, 12).map((ref) => (
                        <button
                          key={ref.node_id}
                          type="button"
                          onClick={() => onSelectNode(ref.node_id)}
                          title={ref.title}
                          className="rounded border border-amber-200 bg-amber-50/70 px-1.5 py-0.5 text-xs font-mono text-amber-800 hover:bg-amber-100 cursor-pointer"
                        >
                          {ref.node_id}
                        </button>
                      ))}
                      {detail.outgoing_pages.length === 0 && (
                        <span className="text-xs text-slate-400">None</span>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Sub-tabs: Extracted Text vs Discovered Hyperlinks */}
            <div className="flex items-center gap-1 border-b border-slate-200 px-5" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={detailTab === 'text'}
                onClick={() => setDetailTab('text')}
                className={`border-b-2 px-3 py-2.5 text-xs font-medium transition-colors cursor-pointer ${
                  detailTab === 'text'
                    ? 'border-blue-700 text-blue-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                Extracted Text
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={detailTab === 'links'}
                onClick={() => setDetailTab('links')}
                className={`border-b-2 px-3 py-2.5 text-xs font-medium transition-colors cursor-pointer ${
                  detailTab === 'links'
                    ? 'border-blue-700 text-blue-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                Discovered Hyperlinks ({detail.links.length})
              </button>
            </div>

            {detailTab === 'text' ? (
              <div className="p-5 max-h-[380px] overflow-y-auto bg-slate-50/40">
                {detail.text ? (
                  <p className="text-sm text-slate-800 leading-relaxed whitespace-pre-wrap break-words">
                    {detail.text}
                  </p>
                ) : (
                  <p className="text-sm text-slate-500">No visible text content was extracted from this page.</p>
                )}
              </div>
            ) : (
              <div className="p-4 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  {(
                    [
                      { id: 'all', label: `All (${detail.links.length})` },
                      { id: 'internal', label: `Internal (${detail.internal_links_count})` },
                      { id: 'external', label: `External (${detail.external_links_count})` },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setLinkFilter(item.id)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                        linkFilter === item.id
                          ? 'border-blue-700 bg-blue-50 text-blue-700'
                          : 'border-slate-200 bg-white text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>

                {visibleLinks.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">No hyperlinks in this category.</p>
                ) : (
                  <ul className="divide-y divide-slate-100 max-h-[340px] overflow-y-auto">
                    {visibleLinks.map((link) => (
                      <li key={link.url} className="py-2.5 flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1 space-y-0.5">
                          <p className="text-xs font-medium text-slate-900 line-clamp-1">{link.text}</p>
                          {isSafeHttpUrl(link.url) ? (
                            <a
                              href={link.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-xs font-mono text-blue-700 hover:underline break-all"
                            >
                              {link.url}
                            </a>
                          ) : (
                            <p className="text-xs font-mono text-slate-500 break-all">{link.url}</p>
                          )}
                        </div>
                        <span
                          className={`text-xs font-medium shrink-0 ${
                            link.is_internal ? 'text-blue-700' : 'text-slate-500'
                          }`}
                        >
                          {link.is_internal ? 'Internal' : 'External'}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}

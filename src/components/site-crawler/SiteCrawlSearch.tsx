import { ExternalLink, FileText, Search, X } from 'lucide-react';
import { Fragment, useEffect, useState } from 'react';
import { isSafeHttpUrl, searchCrawledContent } from '../../api/siteCrawlerClient';
import type { CrawlSearchResponse } from '../../types/siteCrawler';

interface SiteCrawlSearchProps {
  jobId: string;
  crawledCount: number;
  onViewPage: (nodeId: string) => void;
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function HighlightedText({ text, terms }: { text: string; terms: string[] }) {
  const cleanTerms = Array.from(
    new Set(terms.map((t) => t.trim()).filter((t) => t.length >= 2))
  ).sort((a, b) => b.length - a.length);

  if (!text || cleanTerms.length === 0) {
    return <>{text}</>;
  }

  const pattern = new RegExp(`(${cleanTerms.map(escapeRegExp).join('|')})`, 'gi');
  const lowerSet = new Set(cleanTerms.map((t) => t.toLowerCase()));
  const parts = text.split(pattern);

  return (
    <>
      {parts.map((part, idx) =>
        lowerSet.has(part.toLowerCase()) ? (
          <mark
            key={idx}
            className="rounded-xs bg-amber-100 px-0.5 font-medium text-slate-900"
          >
            {part}
          </mark>
        ) : (
          <Fragment key={idx}>{part}</Fragment>
        )
      )}
    </>
  );
}

export function SiteCrawlSearch({ jobId, crawledCount, onViewPage }: SiteCrawlSearchProps) {
  const [queryInput, setQueryInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<CrawlSearchResponse | null>(null);

  useEffect(() => {
    setQueryInput('');
    setResponse(null);
    setError(null);
    setLoading(false);
  }, [jobId]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = queryInput.trim();
    if (!trimmed) {
      setResponse(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await searchCrawledContent(jobId, trimmed);
      setResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to search crawled content.');
    } finally {
      setLoading(false);
    }
  };

  const handleClear = () => {
    setQueryInput('');
    setResponse(null);
    setError(null);
  };

  return (
    <div className="space-y-5">
      <form
        onSubmit={handleSearch}
        className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
      >
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="text"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              maxLength={120}
              disabled={crawledCount === 0}
              placeholder={
                crawledCount === 0
                  ? 'Crawl at least one page before searching...'
                  : 'Search inside extracted page titles, text, and URLs...'
              }
              aria-label="Search crawled website content"
              className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-10 pr-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none disabled:bg-slate-50 disabled:text-slate-400"
            />
            {queryInput && (
              <button
                type="button"
                onClick={handleClear}
                aria-label="Clear search query"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
          <button
            type="submit"
            disabled={loading || crawledCount === 0 || !queryInput.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-800 transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
            {loading ? 'Searching...' : 'Search Content'}
          </button>
        </div>
        <p className="text-xs text-slate-500">
          Matches exact words, phrases, and normalized word stems across all{' '}
          <span className="font-mono tabular-nums font-medium text-slate-700">{crawledCount}</span> crawled{' '}
          {crawledCount === 1 ? 'page' : 'pages'}.
        </p>
      </form>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}

      {crawledCount === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-900">No crawled content yet</p>
          <p className="mt-1 text-sm text-slate-500">
            Wait for pages to finish downloading, then search their extracted text here.
          </p>
        </div>
      ) : response === null ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-900">Search inside this crawl session</p>
          <p className="mt-1 text-sm text-slate-500">
            Enter a keyword or phrase above to find matching crawled pages and relevant excerpts.
          </p>
        </div>
      ) : response.total_matches === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
          <p className="text-sm font-medium text-slate-900">
            No matching pages for &ldquo;{response.query}&rdquo;
          </p>
          <p className="mt-1 text-sm text-slate-500">
            Try a shorter keyword or crawl more pages from this website.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">
            Found{' '}
            <span className="font-mono tabular-nums font-semibold text-slate-900">
              {response.total_matches}
            </span>{' '}
            matching {response.total_matches === 1 ? 'page' : 'pages'} for &ldquo;{response.query}&rdquo;
          </p>

          <div className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white">
            {response.results.map((hit) => {
              const highlightList = [...hit.matched_terms, ...response.terms, response.query];
              return (
                <article key={hit.node_id} className="p-5 space-y-2">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-2 text-xs text-slate-500">
                        <span className="font-mono font-semibold text-slate-900">{hit.node_id}</span>
                        <span>·</span>
                        <span className="font-mono tabular-nums">Depth {hit.depth}</span>
                        <span>·</span>
                        <span className="font-mono tabular-nums">
                          {hit.match_count} {hit.match_count === 1 ? 'match' : 'matches'}
                        </span>
                      </div>
                      <h3 className="text-base font-semibold text-slate-900 leading-snug">
                        <HighlightedText text={hit.title} terms={highlightList} />
                      </h3>
                      {isSafeHttpUrl(hit.url) ? (
                        <a
                          href={hit.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs text-blue-700 hover:underline break-all"
                        >
                          <span>{hit.url}</span>
                          <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                        </a>
                      ) : (
                        <p className="text-xs text-slate-500 break-all">{hit.url}</p>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => onViewPage(hit.node_id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors cursor-pointer shrink-0"
                    >
                      <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                      View Full Content
                    </button>
                  </div>

                  {hit.snippet && (
                    <p className="text-sm text-slate-700 leading-relaxed">
                      <HighlightedText text={hit.snippet} terms={highlightList} />
                    </p>
                  )}

                  <p className="text-xs text-slate-500 font-mono tabular-nums pt-0.5">
                    In-degree {hit.in_degree} · Out-degree {hit.out_degree} · {hit.word_count.toLocaleString()} words
                  </p>
                </article>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

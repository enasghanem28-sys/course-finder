import { ArrowDown, ArrowRight, ArrowUp, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchCombineTfidf } from '../../api/linkAnalysisClient';
import type { CombineTfidfResponse } from '../../types/linkAnalysis';

interface RankingComparisonSectionProps {
  onViewCourse: (courseId: string) => void;
}

const SAMPLE_QUERIES = ['machine learning', 'python', 'algorithms', 'data', 'web'];

export function RankingComparisonSection({ onViewCourse }: RankingComparisonSectionProps) {
  const [queryInput, setQueryInput] = useState<string>('machine learning');
  const [graphId, setGraphId] = useState<'five_page' | 'eight_page' | 'assignment'>('five_page');
  const [data, setData] = useState<CombineTfidfResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const runComparison = (q: string, gId: 'five_page' | 'eight_page' | 'assignment') => {
    setLoading(true);
    setError(null);
    fetchCombineTfidf(q, gId)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Unable to run comparison');
        setLoading(false);
      });
  };

  useEffect(() => {
    runComparison('machine learning', 'five_page');
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    runComparison(queryInput, graphId);
  };

  const handleGraphChange = (next: 'five_page' | 'eight_page' | 'assignment') => {
    setGraphId(next);
    runComparison(queryInput, next);
  };

  return (
    <div className="space-y-10">
      {/* Slide 13: Two types of connectivity-based ranking */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slide 13 · Query-independent vs. query-dependent</p>
          <h2 className="text-xl font-bold text-slate-900">Two Types of Connectivity-Based Ranking</h2>
        </div>

        <div className="grid grid-cols-1 gap-8 md:grid-cols-2">
          {/* Query-independent: PageRank */}
          <div className="space-y-4">
            <h3 className="text-lg font-bold text-amber-700">Query-independent</h3>
            <p className="text-sm text-slate-700 leading-relaxed">
              One quality score per page, with{' '}
              <span className="font-semibold text-red-700">no specific query</span>. Computed once, ahead of time.
            </p>
            <div className="flex items-center gap-3 py-1">
              <div className="flex-1 rounded-lg bg-blue-700 px-3 py-3 text-center text-xs font-semibold text-white">
                Web graph
              </div>
              <ArrowRight className="h-4 w-4 text-slate-500 shrink-0" aria-hidden="true" />
              <div className="flex-1 rounded-lg bg-amber-600 px-3 py-3 text-center text-xs font-semibold text-white">
                Score
              </div>
            </div>
            <p className="text-sm font-semibold text-slate-900">
              Example: <span className="text-amber-700">PageRank Algorithm</span>
            </p>
          </div>

          {/* Query-dependent: HITS */}
          <div className="space-y-4 md:border-l md:border-slate-200 md:pl-8">
            <h3 className="text-lg font-bold text-teal-800">Query-dependent</h3>
            <p className="text-sm text-slate-700 leading-relaxed">
              Score measures quality and relevance{' '}
              <span className="font-semibold text-red-700">to the given query</span>, for some of the pages.
            </p>
            <div className="flex items-center gap-3 py-1">
              <div className="flex-1 rounded-lg bg-blue-700 px-3 py-3 text-center text-xs font-semibold text-white">
                Query + graph
              </div>
              <ArrowRight className="h-4 w-4 text-slate-500 shrink-0" aria-hidden="true" />
              <div className="flex-1 rounded-lg bg-teal-700 px-3 py-3 text-center text-xs font-semibold text-white">
                Score
              </div>
            </div>
            <p className="text-sm font-semibold text-slate-900">
              Example: <span className="text-teal-800">HITS Algorithm</span>
            </p>
          </div>
        </div>
      </section>

      {/* Slide 15: PageRank — the big picture */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div>
          <p className="text-xs font-medium text-slate-500">Slides 14–15 · At query time</p>
          <h2 className="text-xl font-bold text-slate-900">PageRank: The Big Picture</h2>
        </div>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
          <div className="space-y-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-blue-700 font-mono text-xs font-bold text-white">
              1
            </span>
            <h3 className="text-base font-bold text-slate-900">Analyse links once</h3>
            <p className="text-sm text-slate-600">Give every page a score. No query is needed.</p>
          </div>
          <div className="space-y-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-amber-600 font-mono text-xs font-bold text-white">
              2
            </span>
            <h3 className="text-base font-bold text-slate-900">A user searches</h3>
            <p className="text-sm text-slate-600">Find the pages that match the query.</p>
          </div>
          <div className="space-y-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-teal-700 font-mono text-xs font-bold text-white">
              3
            </span>
            <h3 className="text-base font-bold text-slate-900">Rank the matches</h3>
            <p className="text-sm text-slate-600">
              <strong className="text-slate-900">Combine</strong> PageRank with text relevance (TF-IDF).
            </p>
          </div>
        </div>

        <div className="rounded-lg bg-slate-900 px-5 py-4 text-sm text-slate-100 leading-relaxed">
          <span className="font-semibold text-amber-300">Why it is great:</span> it separates high-quality from
          low-quality pages, and the costly link analysis is done once, then reused for every query. Used by Google.
        </div>
      </section>

      {/* Live Demo: Combine PageRank with Existing TF-IDF */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="text-xs font-medium text-slate-500">Reuses existing TF-IDF retrieval engine</p>
            <h2 className="text-xl font-bold text-slate-900">
              Combining PageRank with Text Relevance (TF-IDF)
            </h2>
            <p className="text-xs text-slate-600 mt-1">
              Search your indexed courses with TF-IDF and compare the order against combining with precomputed PageRank.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: 'five_page', label: '5-Page Graph' },
                { id: 'eight_page', label: '8-Page Graph' },
                { id: 'assignment', label: '4-Page Graph' },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => handleGraphChange(opt.id)}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  graphId === opt.id
                    ? 'border-blue-700 bg-blue-50 text-blue-700'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1 max-w-md">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              placeholder="Enter a course query (e.g. python)..."
              maxLength={120}
              aria-label="Search query for TF-IDF and PageRank comparison"
              className="w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            Compare Rankings
          </button>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-slate-500">Try:</span>
            {SAMPLE_QUERIES.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => {
                  setQueryInput(q);
                  runComparison(q, graphId);
                }}
                className="rounded border border-slate-200 px-2 py-1 text-slate-700 hover:bg-slate-50 whitespace-nowrap cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>
        </form>

        {error && (
          <p className="text-xs font-medium text-red-700" role="alert">
            {error}
          </p>
        )}

        {loading && !data && <p className="text-xs text-slate-500">Loading TF-IDF and PageRank scores...</p>}

        {data && (
          <div className="space-y-6">
            {/* Step 1: Precomputed query-independent PageRank strip */}
            <div className="border-t border-slate-200 pt-4 space-y-2">
              <p className="text-xs font-semibold text-slate-900">
                Step 1 — Query-independent PageRank on {data.graph.title} (stays identical for every query):
              </p>
              <div className="flex flex-wrap gap-4 font-mono text-xs tabular-nums text-slate-700">
                {data.pagerank_all_nodes.map((n) => (
                  <span key={n.node}>
                    <strong className="text-slate-900">{n.node}</strong>: {n.decimal.toFixed(4)}
                  </span>
                ))}
              </div>
            </div>

            {/* Step 2 & 3: Combined ranking table */}
            {data.ranked_results.length === 0 ? (
              <p className="text-sm text-slate-600 py-4">
                No courses matched &ldquo;{data.query}&rdquo; in the existing TF-IDF index. Try another query such as
                &ldquo;python&rdquo; or &ldquo;algorithms&rdquo;.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full text-left text-xs sm:text-sm border-collapse">
                  <thead className="bg-slate-50 border-b border-slate-200 text-xs font-semibold text-slate-600">
                    <tr>
                      <th className="px-4 py-3">Combined Rank</th>
                      <th className="px-4 py-3">Node</th>
                      <th className="px-4 py-3">Course (Existing Index)</th>
                      <th className="px-4 py-3 text-right">TF-IDF (Rank)</th>
                      <th className="px-4 py-3 text-right">PageRank (Rank)</th>
                      <th className="px-4 py-3 text-right">TF-IDF &times; PageRank</th>
                      <th className="px-4 py-3 text-right">Shift vs. TF-IDF</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 tabular-nums">
                    {data.ranked_results.map((row) => (
                      <tr key={row.course_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-mono font-bold text-slate-900">#{row.combined_rank}</td>
                        <td className="px-4 py-3 font-mono font-semibold text-blue-700">{row.node}</td>
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => onViewCourse(row.course_id)}
                            className="font-medium text-slate-900 hover:text-blue-700 hover:underline text-left cursor-pointer"
                          >
                            {row.title}
                          </button>
                          <div className="text-xs text-slate-500">
                            {row.provider}
                            {row.category ? ` · ${row.category}` : ''}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-700 whitespace-nowrap">
                          {row.tfidf_score.toFixed(4)}{' '}
                          <span className="text-slate-500">(#{row.tfidf_rank})</span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-amber-800 whitespace-nowrap">
                          {row.pagerank_score.toFixed(4)}{' '}
                          <span className="text-slate-500">(#{row.pagerank_rank})</span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-semibold text-teal-800 whitespace-nowrap">
                          {row.combined_score.toFixed(4)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-xs whitespace-nowrap">
                          {row.rank_shift > 0 ? (
                            <span className="inline-flex items-center gap-0.5 font-semibold text-teal-700">
                              <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                              +{row.rank_shift}
                            </span>
                          ) : row.rank_shift < 0 ? (
                            <span className="inline-flex items-center gap-0.5 font-semibold text-red-700">
                              <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                              {row.rank_shift}
                            </span>
                          ) : (
                            <span className="text-slate-400">0</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Contrast: Query-dependent HITS subset */}
            {data.hits_subset.scores.length > 0 && (
              <div className="border-t border-slate-200 pt-4 space-y-2">
                <p className="text-xs font-semibold text-slate-900">
                  Query-dependent HITS view on the matched subset ({data.hits_subset.nodes.length} pages, Slide 7 &amp; 13):
                </p>
                <div className="flex flex-wrap gap-5 font-mono text-xs tabular-nums text-slate-700">
                  {data.hits_subset.scores.map((s) => (
                    <span key={s.node}>
                      <strong className="text-slate-900">{s.node}</strong> · in-degree (authority) {s.authority_score} ·
                      out-degree (hub) {s.hub_score}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-1 text-xs text-slate-500 border-t border-slate-100 pt-3 leading-relaxed">
              <p>{data.combination_note}</p>
              <p>{data.mapping_note}</p>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

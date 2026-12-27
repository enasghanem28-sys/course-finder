import { BarChart3, CheckCircle2, MinusCircle, XCircle } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchAnalytics, fetchEvaluation } from '../api/client';
import type {
  AnalyticsResponse,
  EvalModelKey,
  EvaluationResponse,
  QueryEvaluation,
  RankingModel,
} from '../types/ir';

interface EvaluationPageProps {
  onViewCourse: (courseId: string) => void;
  onRunQuery: (query: string, model: RankingModel) => void;
}

const MODEL_LABELS: Record<EvalModelKey, string> = {
  hybrid: 'Hybrid (RRF)',
  hybrid_linear: 'Hybrid (Linear)',
  semantic: 'Semantic Search',
  bm25: 'Okapi BM25',
  cosine: 'Cosine Similarity',
  vsm: 'Vector Space Model',
  tfidf: 'TF-IDF',
  boolean: 'Boolean Retrieval',
};

function DistributionBarChart({
  title,
  items,
  colorClass = 'bg-blue-700',
}: {
  title: string;
  items: Array<{ name: string; count: number }>;
  colorClass?: string;
}) {
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      {items.length === 0 ? (
        <p className="text-xs text-slate-500">No data available.</p>
      ) : (
        <div className="space-y-2.5">
          {items.slice(0, 8).map((item) => {
            const pct = Math.max(4, Math.round((item.count / max) * 100));
            return (
              <div key={item.name} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-slate-700 truncate" title={item.name}>
                    {item.name}
                  </span>
                  <span className="font-mono font-semibold text-slate-900 tabular-nums shrink-0">
                    {item.count}
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                  <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${pct}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function PrecisionRecallChart({ queryEval }: { queryEval: QueryEvaluation }) {
  const width = 460;
  const height = 220;
  const pad = { top: 18, right: 20, bottom: 34, left: 44 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const points = queryEval.pr_curve;

  const toX = (k: number) => pad.left + ((k - 1) / Math.max(9, 1)) * innerW;
  const toY = (val: number) => pad.top + (1 - val) * innerH;

  const precPath = points
    .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${toX(pt.k).toFixed(1)} ${toY(pt.precision).toFixed(1)}`)
    .join(' ');
  const recPath = points
    .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${toX(pt.k).toFixed(1)} ${toY(pt.recall).toFixed(1)}`)
    .join(' ');

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span className="font-medium text-slate-900">Precision &amp; Recall across Rank Cutoff k (1–10)</span>
        <div className="flex items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2 w-4 bg-blue-700 rounded-sm" aria-hidden="true" />
            <span>Precision@k</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2 w-4 bg-emerald-600 rounded-sm" aria-hidden="true" />
            <span>Recall@k</span>
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full max-w-lg rounded-lg border border-slate-200 bg-slate-50/50"
        role="img"
        aria-label={`Precision and Recall chart for ${queryEval.query_id}`}
      >
        {[0, 0.25, 0.5, 0.75, 1.0].map((tick) => {
          const y = toY(tick);
          return (
            <g key={tick}>
              <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#E2E8F0" strokeWidth="1" />
              <text x={pad.left - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#64748B" fontFamily="JetBrains Mono">
                {tick.toFixed(2)}
              </text>
            </g>
          );
        })}

        {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((k) => {
          const x = toX(k);
          return (
            <text
              key={k}
              x={x}
              y={height - 10}
              textAnchor="middle"
              fontSize="10"
              fill="#64748B"
              fontFamily="JetBrains Mono"
            >
              k={k}
            </text>
          );
        })}

        {points.length > 1 && (
          <>
            <path d={precPath} fill="none" stroke="#1D4ED8" strokeWidth="2.25" />
            <path d={recPath} fill="none" stroke="#059669" strokeWidth="2.25" strokeDasharray="4 3" />
          </>
        )}

        {points.map((pt) => (
          <g key={pt.k}>
            <circle cx={toX(pt.k)} cy={toY(pt.precision)} r="3.5" fill="#1D4ED8" />
            <circle cx={toX(pt.k)} cy={toY(pt.recall)} r="3.5" fill="#059669" />
          </g>
        ))}
      </svg>
    </div>
  );
}

export function EvaluationPage({ onViewCourse, onRunQuery }: EvaluationPageProps) {
  const [data, setData] = useState<EvaluationResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<EvalModelKey>('hybrid');
  const [selectedQueryId, setSelectedQueryId] = useState<string>('Q01');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    Promise.all([fetchEvaluation(10), fetchAnalytics().catch(() => null)])
      .then(([evalRes, analyticsRes]) => {
        if (mounted) {
          setData(evalRes);
          setAnalytics(analyticsRes);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to load evaluation metrics');
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-6">
        <div className="h-10 w-72 rounded bg-slate-200 animate-pulse" />
        <div className="h-56 rounded-xl border border-slate-200 bg-white animate-pulse" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
          {error || 'Evaluation metrics unavailable.'}
        </div>
      </div>
    );
  }

  const activeModelReport = data.by_model[selectedModel] || data.by_model.cosine;
  const selectedQueryEval =
    activeModelReport?.queries.find((q) => q.query_id === selectedQueryId) ||
    activeModelReport?.queries[0];

  const runnableModel: RankingModel = selectedModel === 'hybrid_linear' ? 'hybrid' : selectedModel;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-10">
      {/* Header */}
      <div className="space-y-2 max-w-3xl">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          IR Retrieval Evaluation &amp; Dataset Analytics
        </h1>
        <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
          All metrics are computed live by <span className="font-mono text-slate-800">ir_engine/evaluation.py</span> across{' '}
          <span className="font-semibold text-slate-900 tabular-nums">{data.num_queries}</span> benchmark queries over{' '}
          <span className="font-semibold text-slate-900 tabular-nums">{data.total_corpus_courses}</span> verified courses
          at cutoff <span className="font-mono">K={data.cutoff_k}</span> (reporting MAP, MRR, nDCG@10, P@5, P@10, Recall, F1, and measured latency).
        </p>
      </div>

      {/* Live Dataset & Crawler Analytics Section */}
      {analytics && (
        <section className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-blue-700" aria-hidden="true" />
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  Live Corpus, Crawler &amp; Query Analytics
                </h2>
                <p className="text-xs text-slate-500">
                  Real-time distributions aggregated directly from SQLite course records, crawl logs, and user searches.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-4 text-xs font-mono tabular-nums text-slate-600">
              <span>
                Courses: <strong className="text-slate-900">{analytics.total_courses}</strong>
              </span>
              <span>
                Crawl Success Rate:{' '}
                <strong className="text-emerald-700">{analytics.crawling_stats.success_rate_pct}%</strong>
              </span>
              <span>
                Crawl Runs: <strong className="text-slate-900">{analytics.crawling_stats.total_runs}</strong>
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            <DistributionBarChart
              title="Courses per Verified Platform"
              items={analytics.courses_per_platform}
              colorClass="bg-blue-700"
            />
            <DistributionBarChart
              title="Courses per Computer Science Category"
              items={analytics.courses_per_category}
              colorClass="bg-indigo-600"
            />
            <DistributionBarChart
              title="Courses per Language"
              items={analytics.courses_per_language}
              colorClass="bg-emerald-600"
            />
            <DistributionBarChart
              title="Difficulty Level Distribution"
              items={analytics.difficulty_distribution}
              colorClass="bg-amber-600"
            />
            <DistributionBarChart
              title="Price & Access Distribution"
              items={analytics.price_distribution}
              colorClass="bg-slate-700"
            />
            <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">
                Extraction Completeness &amp; Top Searches
              </h3>
              <div className="space-y-2 text-xs">
                {analytics.extraction_completeness.map((ex) => (
                  <div key={ex.name} className="flex items-center justify-between">
                    <span className="capitalize text-slate-600">Extraction: {ex.name}</span>
                    <span className="font-mono font-semibold text-slate-900 tabular-nums">{ex.count}</span>
                  </div>
                ))}
              </div>
              <div className="border-t border-slate-100 pt-3 space-y-1.5">
                <div className="text-xs font-semibold text-slate-700">Most Searched Queries</div>
                {analytics.most_searched_topics.length === 0 ? (
                  <p className="text-xs text-slate-500">No search queries recorded yet.</p>
                ) : (
                  <ul className="space-y-1 text-xs">
                    {analytics.most_searched_topics.slice(0, 5).map((t) => (
                      <li key={t.query} className="flex items-center justify-between gap-2">
                        <span className="truncate text-slate-700" dir="auto">{t.query}</span>
                        <span className="font-mono text-slate-500 tabular-nums shrink-0">{t.count}×</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Model Comparison Summary Table */}
      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4 flex flex-col gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Retrieval Model Benchmark Comparison</h2>
            <p className="text-xs text-slate-500">
              Select any model row or tab to inspect per-query Precision-Recall curves, MRR, nDCG@10, and relevance judgments.
            </p>
          </div>
          <div className="flex flex-wrap gap-1 rounded-lg bg-slate-100 p-1">
            {(Object.keys(MODEL_LABELS) as EvalModelKey[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setSelectedModel(m)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  selectedModel === m ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {MODEL_LABELS[m]}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <th className="px-6 py-3">Ranking Model</th>
                <th className="px-3 py-3 text-right">MAP</th>
                <th className="px-3 py-3 text-right">MRR</th>
                <th className="px-3 py-3 text-right">nDCG@10</th>
                <th className="px-3 py-3 text-right">P@5</th>
                <th className="px-3 py-3 text-right">P@10</th>
                <th className="px-3 py-3 text-right">Recall</th>
                <th className="px-3 py-3 text-right">F1</th>
                <th className="px-6 py-3 text-right">Time (ms)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              {data.model_comparison.map((row) => {
                const isSelected = row.model === selectedModel;
                return (
                  <tr
                    key={row.model}
                    onClick={() => setSelectedModel(row.model)}
                    className={`cursor-pointer transition-colors ${
                      isSelected ? 'bg-blue-50/60' : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="px-6 py-3.5 font-medium text-slate-900 whitespace-nowrap">
                      {MODEL_LABELS[row.model]}
                      {isSelected && <span className="ml-2 text-xs text-blue-700 font-normal">(Active)</span>}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono font-semibold text-blue-700">
                      {row.map.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono text-slate-800">
                      {row.mrr.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono font-semibold text-slate-900">
                      {row.mean_ndcg.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono text-slate-800">
                      {row.mean_precision_at_5.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono text-slate-800">
                      {row.mean_precision_at_10.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono text-slate-800">
                      {row.mean_recall.toFixed(4)}
                    </td>
                    <td className="px-3 py-3.5 text-right font-mono text-slate-900">
                      {row.mean_f1.toFixed(4)}
                    </td>
                    <td className="px-6 py-3.5 text-right font-mono text-slate-600">
                      {row.mean_response_time_ms.toFixed(2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Per-Query Breakdown + Document Judgment Inspector */}
      {selectedQueryEval && (
        <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
          <section className="lg:col-span-6 rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="text-base font-semibold text-slate-900">
                Benchmark Query Results ({MODEL_LABELS[selectedModel]})
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Click any query to inspect its Precision-Recall curve, nDCG@10, MRR, and retrieved documents.
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-4 py-2.5 font-medium">ID</th>
                    <th className="px-3 py-2.5 font-medium">Query</th>
                    <th className="px-2.5 py-2.5 font-medium text-right">P@5</th>
                    <th className="px-2.5 py-2.5 font-medium text-right">nDCG</th>
                    <th className="px-2.5 py-2.5 font-medium text-right">MRR</th>
                    <th className="px-4 py-2.5 font-medium text-right">AP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular-nums">
                  {activeModelReport.queries.map((q) => {
                    const active = q.query_id === selectedQueryEval.query_id;
                    return (
                      <tr
                        key={q.query_id}
                        onClick={() => setSelectedQueryId(q.query_id)}
                        className={`cursor-pointer transition-colors ${
                          active ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="px-4 py-2.5 font-mono text-slate-500">{q.query_id}</td>
                        <td className="px-3 py-2.5 font-medium text-slate-900" dir="auto">
                          {q.query}
                        </td>
                        <td className="px-2.5 py-2.5 text-right font-mono">{q.precision_at_5.toFixed(2)}</td>
                        <td className="px-2.5 py-2.5 text-right font-mono">{q.ndcg_at_k.toFixed(3)}</td>
                        <td className="px-2.5 py-2.5 text-right font-mono">{q.reciprocal_rank.toFixed(2)}</td>
                        <td className="px-4 py-2.5 text-right font-mono font-semibold text-blue-700">
                          {q.average_precision.toFixed(3)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="lg:col-span-6 rounded-xl border border-slate-200 bg-white p-5 sm:p-6 space-y-6">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between border-b border-slate-200 pb-4">
              <div className="space-y-1">
                <div className="text-xs font-mono text-slate-500">
                  {selectedQueryEval.query_id} · {MODEL_LABELS[selectedModel]} · {selectedQueryEval.response_time_ms.toFixed(2)} ms
                </div>
                <h2 className="text-lg font-semibold text-slate-900" dir="auto">
                  "{selectedQueryEval.query}"
                </h2>
                <p className="text-xs text-slate-600">{selectedQueryEval.description}</p>
              </div>
              <button
                type="button"
                onClick={() => onRunQuery(selectedQueryEval.query, runnableModel)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:border-blue-700 hover:text-blue-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                Run in Search
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 font-mono tabular-nums">
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="font-sans text-xs text-slate-500">P@10</div>
                <div className="mt-0.5 text-sm font-semibold text-slate-900">
                  {selectedQueryEval.precision.toFixed(3)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="font-sans text-xs text-slate-500">Recall</div>
                <div className="mt-0.5 text-sm font-semibold text-slate-900">
                  {selectedQueryEval.recall.toFixed(3)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="font-sans text-xs text-slate-500">MRR</div>
                <div className="mt-0.5 text-sm font-semibold text-slate-900">
                  {selectedQueryEval.reciprocal_rank.toFixed(3)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="font-sans text-xs text-slate-500">nDCG@10</div>
                <div className="mt-0.5 text-sm font-semibold text-slate-900">
                  {selectedQueryEval.ndcg_at_k.toFixed(3)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                <div className="font-sans text-xs text-slate-500">AP</div>
                <div className="mt-0.5 text-sm font-semibold text-blue-700">
                  {selectedQueryEval.average_precision.toFixed(3)}
                </div>
              </div>
            </div>

            <PrecisionRecallChart queryEval={selectedQueryEval} />

            <div className="space-y-4">
              <div className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                  <span>Relevant &amp; Retrieved — True Positives ({selectedQueryEval.tp_count})</span>
                </h3>
                {selectedQueryEval.relevant_retrieved.length === 0 ? (
                  <p className="text-xs text-slate-500">No relevant courses retrieved in top {selectedQueryEval.cutoff_k}.</p>
                ) : (
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-xs">
                    {selectedQueryEval.relevant_retrieved.map((doc) => (
                      <li key={doc.course_id} className="flex items-start justify-between gap-3 px-3 py-2">
                        <button
                          type="button"
                          dir="auto"
                          onClick={() => onViewCourse(doc.course_id)}
                          className="text-start text-slate-800 hover:text-blue-700 cursor-pointer"
                        >
                          <span className="font-mono text-slate-400 mr-1.5">#{doc.rank}</span>
                          {doc.title}
                        </button>
                        <span className="font-mono text-emerald-700 shrink-0 tabular-nums">
                          Relevant · {doc.score.toFixed(3)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                  <XCircle className="h-4 w-4 text-amber-600" aria-hidden="true" />
                  <span>Outside Benchmark Rel Set — Top {selectedQueryEval.cutoff_k} ({selectedQueryEval.fp_count})</span>
                </h3>
                {selectedQueryEval.irrelevant_retrieved.length === 0 ? (
                  <p className="text-xs text-slate-500">Zero non-benchmark courses in top {selectedQueryEval.cutoff_k}.</p>
                ) : (
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-xs">
                    {selectedQueryEval.irrelevant_retrieved.map((doc) => (
                      <li key={doc.course_id} className="flex items-start justify-between gap-3 px-3 py-2">
                        <button
                          type="button"
                          dir="auto"
                          onClick={() => onViewCourse(doc.course_id)}
                          className="text-start text-slate-800 hover:text-blue-700 cursor-pointer"
                        >
                          <span className="font-mono text-slate-400 mr-1.5">#{doc.rank}</span>
                          {doc.title}
                        </button>
                        <span className="font-mono text-amber-700 shrink-0 tabular-nums">
                          {doc.score.toFixed(3)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {selectedQueryEval.relevant_missed.length > 0 && (
                <div className="space-y-2">
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                    <MinusCircle className="h-4 w-4 text-slate-500" aria-hidden="true" />
                    <span>Relevant Outside Top {selectedQueryEval.cutoff_k} ({selectedQueryEval.fn_count})</span>
                  </h3>
                  <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-xs">
                    {selectedQueryEval.relevant_missed.map((doc) => (
                      <li key={doc.course_id} className="flex items-start justify-between gap-3 px-3 py-2">
                        <button
                          type="button"
                          dir="auto"
                          onClick={() => onViewCourse(doc.course_id)}
                          className="text-start text-slate-700 hover:text-blue-700 cursor-pointer"
                        >
                          {doc.title}
                        </button>
                        <span className="font-mono text-slate-500 shrink-0 tabular-nums">
                          {doc.rank ? `Rank #${doc.rank}` : 'Not retrieved'}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

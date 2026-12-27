import { RotateCcw, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { clearHistory, deleteHistoryItem, fetchHistory } from '../api/client';
import type { RankingModel, SearchHistoryEntry } from '../types/ir';

interface HistoryPageProps {
  onRerunSearch: (query: string, category?: string, model?: RankingModel) => void;
}

export function HistoryPage({ onRerunSearch }: HistoryPageProps) {
  const [history, setHistory] = useState<SearchHistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    fetchHistory()
      .then((res) => {
        if (mounted) {
          setHistory(res.history);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to load search history');
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const handleDelete = async (id: string) => {
    try {
      const res = await deleteHistoryItem(id);
      setHistory(res.history);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete entry');
    }
  };

  const handleClearAll = async () => {
    try {
      const res = await clearHistory();
      setHistory(res.history);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to clear history');
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8 space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1.5">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">Search History</h1>
          <p className="text-sm text-slate-600">
            Recent text and OCR image queries executed against the hybrid IR engine, including active retrieval models and match counts.
          </p>
        </div>

        {history.length > 0 && (
          <button
            type="button"
            onClick={handleClearAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:border-red-500 hover:text-red-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Clear History</span>
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-20 rounded-xl border border-slate-200 bg-white animate-pulse" />
          ))}
        </div>
      ) : history.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center space-y-3">
          <h2 className="text-base font-semibold text-slate-900">No search history recorded yet</h2>
          <p className="text-sm text-slate-600 max-w-md mx-auto">
            Execute a keyword, semantic, hybrid, Boolean, or OCR image query to see your retrieval log, ranking model, and match counts here.
          </p>
          <button
            type="button"
            onClick={() => onRerunSearch('machine learning')}
            className="inline-flex items-center justify-center rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 transition-colors cursor-pointer"
          >
            Try Sample Search
          </button>
        </div>
      ) : (
        <div className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white overflow-hidden">
          {history.map((entry) => {
            const activeCategory = entry.filters?.category && entry.filters.category !== 'All'
              ? entry.filters.category
              : undefined;
            return (
              <div
                key={entry.id}
                className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between hover:bg-slate-50/60 transition-colors"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      dir="auto"
                      onClick={() => onRerunSearch(entry.query, activeCategory, entry.model)}
                      className="text-base font-semibold text-slate-900 hover:text-blue-700 transition-colors text-start cursor-pointer"
                    >
                      "{entry.query}"
                    </button>
                    {entry.correctedQuery && (
                      <span className="text-xs text-amber-800">
                        (Suggested: {entry.correctedQuery})
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500 font-mono tabular-nums">
                    <span className="font-sans font-medium text-blue-700 uppercase">{entry.model}</span>
                    {entry.searchType === 'ocr' && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span className="font-sans font-medium text-slate-700">OCR Image</span>
                      </>
                    )}
                    <span aria-hidden="true">·</span>
                    <span>{Number.isFinite(entry.totalMatches) ? entry.totalMatches : 0} matches</span>
                    <span aria-hidden="true">·</span>
                    <span>
                      Top score: {typeof entry.topScore === 'number' && Number.isFinite(entry.topScore) ? entry.topScore.toFixed(3) : '0.000'}
                    </span>
                    {activeCategory && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span className="font-sans">Category: {activeCategory}</span>
                      </>
                    )}
                    <span aria-hidden="true">·</span>
                    <span className="font-sans">
                      {!Number.isNaN(Date.parse(entry.timestamp)) ? new Date(entry.timestamp).toLocaleString() : 'Unknown time'}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => onRerunSearch(entry.query, activeCategory, entry.model)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:border-blue-700 hover:text-blue-700 transition-colors cursor-pointer"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Re-run</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(entry.id)}
                    aria-label={`Remove "${entry.query}" from history`}
                    className="inline-flex items-center justify-center rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:border-red-300 hover:text-red-700 transition-colors cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

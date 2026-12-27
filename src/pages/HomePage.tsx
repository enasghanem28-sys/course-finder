import { Camera, Image as ImageIcon, Search } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { fetchHome } from '../api/client';
import { OcrSearchModal } from '../components/OcrSearchModal';
import { SearchBar } from '../components/SearchBar';
import type { HomePayload, OcrSearchResponse, RankingModel, SearchTab, SuggestResponse } from '../types/ir';

interface HomePageProps {
  onSearch: (query: string, category?: string, model?: RankingModel, tab?: SearchTab) => void;
  onOcrSearchComplete: (payload: {
    imageDataUrl: string;
    extractedText: string;
    confidence: number;
    ocrResponse: OcrSearchResponse;
    model: RankingModel;
  }) => void;
  onViewCourse: (courseId: string) => void;
}

const SEARCH_MODES: Array<{ id: RankingModel; label: string; title: string }> = [
  { id: 'hybrid', label: 'Hybrid', title: 'BM25 + Semantic Sentence Transformer (Reciprocal Rank Fusion)' },
  { id: 'semantic', label: 'Semantic', title: 'Dense Sentence Transformer cosine similarity' },
  { id: 'bm25', label: 'BM25', title: 'Okapi BM25 probabilistic ranking' },
  { id: 'cosine', label: 'Cosine', title: 'L2-normalized TF-IDF Cosine Similarity' },
  { id: 'vsm', label: 'VSM', title: 'Pivoted length-normalized Vector Space Model' },
  { id: 'tfidf', label: 'TF-IDF', title: 'Classic additive TF × IDF' },
  { id: 'boolean', label: 'Boolean', title: 'Exact AND / OR / NOT Boolean retrieval' },
];

const SUGGESTED_QUERIES = [
  '"machine learning" python',
  'الذكاء الاصطناعي وتعلم الآلة',
  'algorithms data structures',
  'python AND NOT mobile',
  'machin lerning',
];

export function HomePage({ onSearch, onOcrSearchComplete }: HomePageProps) {
  const [query, setQuery] = useState('');
  const [selectedModel, setSelectedModel] = useState<RankingModel>('hybrid');
  const [ocrOpen, setOcrOpen] = useState(false);
  const [homeData, setHomeData] = useState<HomePayload | null>(null);
  const [liveSuggest, setLiveSuggest] = useState<SuggestResponse | null>(null);

  useEffect(() => {
    let mounted = true;
    fetchHome()
      .then((payload) => {
        if (mounted) setHomeData(payload);
      })
      .catch(() => {
        // Silently degrade footer count if catalog overview fails
      });
    return () => {
      mounted = false;
    };
  }, []);

  const handleSuggestResult = useCallback((res: SuggestResponse | null) => {
    setLiveSuggest(res);
  }, []);

  const dynamicRelated = (liveSuggest?.suggestions || [])
    .filter((s) => s.type !== 'Correction' && s.text.toLowerCase() !== query.trim().toLowerCase())
    .slice(0, 5)
    .map((s) => s.text);

  const displayedSuggestions = dynamicRelated.length > 0 ? dynamicRelated : SUGGESTED_QUERIES;
  const hasSpellingHint =
    liveSuggest?.spelling?.has_correction &&
    liveSuggest.spelling.corrected_query.toLowerCase() !== query.trim().toLowerCase();

  return (
    <div className="bg-white min-h-[calc(100vh-11rem)] flex flex-col items-center justify-center px-4 py-12 sm:px-6">
      <div className="w-full max-w-2xl flex flex-col items-center space-y-6">
        {/* Clean Centered Brand Lockup */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center justify-center gap-3">
            <svg
              aria-hidden="true"
              className="h-9 w-9 text-blue-700 shrink-0"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <rect x="3" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="3" width="7" height="7" rx="1.5" />
              <rect x="3" y="14" width="7" height="7" rx="1.5" />
              <circle cx="17.5" cy="17.5" r="3.5" />
            </svg>
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-slate-900">
              Course Finder
            </h1>
          </div>
          <p className="text-sm text-slate-500">
            Verified CS Course Search · Coursera, Udacity, edX, MIT OCW, Stanford SEE &amp; Harvard Online
          </p>
        </div>

        {/* Prominent Centered Search Bar */}
        <div className="w-full space-y-4">
          <SearchBar
            value={query}
            onChange={setQuery}
            onSubmit={(q) => onSearch(q, 'All', selectedModel)}
            onOpenOcr={() => setOcrOpen(true)}
            onSuggestResult={handleSuggestResult}
            size="lg"
            showSubmitButton={false}
            autoFocus
            placeholder="Search courses by keywords, natural-language questions, or Boolean logic..."
          />

          {/* Google-Style Action Buttons */}
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => onSearch(query, 'All', selectedModel)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-5 py-2.5 text-sm font-medium text-slate-800 hover:border-slate-300 hover:bg-slate-100 transition-colors cursor-pointer whitespace-nowrap"
            >
              <Search className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span>{query.trim() ? 'Search Courses' : 'Browse All Courses'}</span>
            </button>
            <button
              type="button"
              onClick={() => onSearch(query.trim() || 'machine learning', 'All', selectedModel, 'images')}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-5 py-2.5 text-sm font-medium text-slate-800 hover:border-slate-300 hover:bg-slate-100 transition-colors cursor-pointer whitespace-nowrap"
            >
              <ImageIcon className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span>Search Images</span>
            </button>
            <button
              type="button"
              onClick={() => setOcrOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-5 py-2.5 text-sm font-medium text-slate-800 hover:border-slate-300 hover:bg-slate-100 transition-colors cursor-pointer whitespace-nowrap"
            >
              <Camera className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span>Search by Image (OCR)</span>
            </button>
          </div>
        </div>

        {/* Dynamic Live Spell Correction */}
        {hasSpellingHint && liveSuggest?.spelling && (
          <p className="text-sm text-slate-600 text-center">
            Did you mean:{' '}
            <button
              type="button"
              onClick={() => onSearch(liveSuggest.spelling.corrected_query, 'All', selectedModel)}
              className="font-semibold italic text-blue-700 hover:underline cursor-pointer"
            >
              {liveSuggest.spelling.corrected_query}
            </button>
          </p>
        )}

        {/* Search Intelligence Mode Selector */}
        <div className="w-full flex flex-col items-center gap-2 pt-1">
          <div
            role="group"
            aria-label="Ranking model"
            className="flex flex-wrap items-center justify-center gap-1 rounded-lg bg-slate-100 p-1"
          >
            {SEARCH_MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                title={m.title}
                onClick={() => setSelectedModel(m.id)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  selectedModel === m.id
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {m.label}
                {m.id === 'hybrid' && (
                  <span className="ml-1 text-[11px] font-normal text-slate-400">(Default)</span>
                )}
              </button>
            ))}
          </div>
        </div>

        {/* Dynamic Related Query Suggestions & Curated Examples */}
        <div className="w-full pt-2 text-center space-y-3">
          <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 text-xs text-slate-500">
            <span className="font-medium text-slate-700">
              {dynamicRelated.length > 0 ? 'Related queries:' : 'Try searching:'}
            </span>
            {displayedSuggestions.map((sample) => (
              <button
                key={sample}
                type="button"
                onClick={() => onSearch(sample, 'All', selectedModel)}
                className="text-blue-700 hover:underline cursor-pointer whitespace-nowrap"
              >
                {sample}
              </button>
            ))}
          </div>

          {homeData && homeData.facets.categories.length > 0 && (
            <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs text-slate-500">
              <span className="text-slate-400">Fields:</span>
              {homeData.facets.categories.slice(0, 6).map((cat, idx) => (
                <span key={cat.name} className="inline-flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => onSearch('', cat.name, selectedModel)}
                    className="hover:text-blue-700 hover:underline cursor-pointer whitespace-nowrap"
                  >
                    {cat.name}
                  </button>
                  {idx < 5 && <span aria-hidden="true" className="text-slate-300">·</span>}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Quiet Corpus Coverage Summary */}
        {homeData && (
          <p className="pt-4 text-xs text-slate-400 text-center tabular-nums">
            {homeData.index_stats.total_documents} courses indexed · {homeData.facets.providers.length} educational
            platforms · {(homeData.index_stats.dense_embeddings ?? 0).toLocaleString()} semantic embeddings
          </p>
        )}
      </div>

      <OcrSearchModal
        open={ocrOpen}
        model={selectedModel}
        onClose={() => setOcrOpen(false)}
        onApplyOcrResult={(res) => onOcrSearchComplete({ ...res, model: selectedModel })}
      />
    </div>
  );
}

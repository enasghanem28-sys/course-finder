import {
  BookMarked,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Globe,
  Image as ImageIcon,
  ImageUp,
  Languages,
  Newspaper,
  ScanText,
  Search,
  SlidersHorizontal,
  Video,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { fetchSearch } from '../api/client';
import { CourseCard } from '../components/CourseCard';
import { ImageResultsView } from '../components/ImageResultsView';
import { OcrSearchModal } from '../components/OcrSearchModal';
import { SearchBar } from '../components/SearchBar';
import { InlineImagesStrip, VerticalResultsView } from '../components/VerticalResultsView';
import type {
  ImageResultItem,
  OcrSearchResponse,
  RankingModel,
  SearchResponse,
  SearchTab,
} from '../types/ir';

export interface OcrContextState {
  imageDataUrl: string;
  extractedText: string;
  confidence: number;
  ocrResponse: OcrSearchResponse;
}

interface SearchPageProps {
  initialQuery: string;
  initialCategory: string;
  initialModel: RankingModel;
  initialTab?: SearchTab;
  initialSourceType?: string;
  initialOcrContext?: OcrContextState | null;
  onClearInitialOcr?: () => void;
  onViewCourse: (courseId: string) => void;
  onUrlSync: (query: string, category: string, model: RankingModel, tab: SearchTab) => void;
}

const VERTICAL_TABS: Array<{ id: SearchTab; label: string; icon: typeof Search }> = [
  { id: 'all', label: 'All', icon: Search },
  { id: 'courses', label: 'Courses', icon: BookOpen },
  { id: 'images', label: 'Images', icon: ImageIcon },
  { id: 'videos', label: 'Videos', icon: Video },
  { id: 'news', label: 'News', icon: Newspaper },
  { id: 'books', label: 'Books', icon: BookMarked },
  { id: 'web', label: 'Web', icon: Globe },
];

const MODEL_OPTIONS: Array<{ id: RankingModel; label: string; desc: string }> = [
  { id: 'hybrid', label: 'Hybrid (Default)', desc: 'BM25 + Semantic Sentence Transformer via Reciprocal Rank Fusion' },
  { id: 'semantic', label: 'Semantic', desc: 'Dense Sentence Transformer cosine similarity (all-MiniLM-L6-v2)' },
  { id: 'bm25', label: 'BM25', desc: 'Okapi BM25 probabilistic term saturation & length normalization' },
  { id: 'cosine', label: 'Cosine', desc: 'L2-normalized TF-IDF vectors' },
  { id: 'vsm', label: 'VSM', desc: 'Pivoted length-normalized Vector Space Model' },
  { id: 'tfidf', label: 'TF-IDF', desc: 'Unnormalized additive TF × IDF' },
  { id: 'boolean', label: 'Boolean', desc: 'Exact AND / OR / NOT set matching' },
];

const PAGE_SIZE = 10;

export function SearchPage({
  initialQuery,
  initialCategory,
  initialModel,
  initialTab,
  initialSourceType = 'All',
  initialOcrContext = null,
  onClearInitialOcr,
  onViewCourse,
  onUrlSync,
}: SearchPageProps) {
  const [activeTab, setActiveTab] = useState<SearchTab>(
    initialTab || (initialQuery.trim() ? 'all' : 'courses')
  );
  const [selectedImageFromStrip, setSelectedImageFromStrip] = useState<ImageResultItem | null>(null);
  const [inputQuery, setInputQuery] = useState(initialQuery);
  const [activeQuery, setActiveQuery] = useState(initialQuery);
  const [model, setModel] = useState<RankingModel>(initialModel || 'hybrid');
  const [fusion, setFusion] = useState<'rrf' | 'linear'>('rrf');
  const [expandQuery, setExpandQuery] = useState(true);
  const [crossLanguage, setCrossLanguage] = useState(false);
  const [usePageRank, setUsePageRank] = useState(false);
  const [category, setCategory] = useState(initialCategory || 'All');
  const [difficulty, setDifficulty] = useState('All');
  const [provider, setProvider] = useState('All');
  const [price, setPrice] = useState('All');
  const [language, setLanguage] = useState('All');
  const [sourceType, setSourceType] = useState(initialSourceType || 'All');
  const [maxWeeks, setMaxWeeks] = useState('');
  const [sortBy, setSortBy] = useState('relevance');
  const [page, setPage] = useState(1);
  const [compareModels, setCompareModels] = useState(false);
  const [showPipeline, setShowPipeline] = useState(false);
  const [toolsOpen, setToolsOpen] = useState(true);
  const [dismissedSpellingFor, setDismissedSpellingFor] = useState<string>('');

  const [ocrOpen, setOcrOpen] = useState(false);
  const [ocrContext, setOcrContext] = useState<OcrContextState | null>(initialOcrContext);

  const [data, setData] = useState<SearchResponse | null>(
    initialOcrContext?.ocrResponse.search_response || null
  );
  const [loading, setLoading] = useState(!initialOcrContext);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setInputQuery(initialQuery);
    setActiveQuery(initialQuery);
    setCategory(initialCategory || 'All');
    setModel(initialModel || 'hybrid');
    setActiveTab(initialTab || (initialQuery.trim() ? 'all' : 'courses'));
    setSourceType(initialSourceType || 'All');
    setPage(1);
    if (initialOcrContext) {
      setOcrContext(initialOcrContext);
      if (initialOcrContext.ocrResponse.search_response) {
        setData(initialOcrContext.ocrResponse.search_response);
        setLoading(false);
      }
    }
  }, [initialQuery, initialCategory, initialModel, initialTab, initialSourceType, initialOcrContext]);

  const isCourseTab = activeTab === 'all' || activeTab === 'courses';

  useEffect(() => {
    if (!isCourseTab) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchSearch({
      q: activeQuery,
      model,
      category,
      difficulty,
      provider,
      price,
      language,
      source_type: sourceType,
      max_weeks: maxWeeks,
      sort: sortBy,
      compare: compareModels,
      expand: expandQuery,
      fusion,
      cross_language: crossLanguage,
      use_pagerank: usePageRank,
      search_type: ocrContext ? 'ocr' : 'text',
      page,
      page_size: PAGE_SIZE,
    })
      .then((res) => {
        if (!cancelled) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Search request failed');
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [
    isCourseTab,
    activeQuery,
    model,
    fusion,
    expandQuery,
    crossLanguage,
    usePageRank,
    category,
    difficulty,
    provider,
    price,
    language,
    sourceType,
    maxWeeks,
    sortBy,
    compareModels,
    page,
    ocrContext,
  ]);

  const executeQuery = (q: string) => {
    setOcrContext(null);
    onClearInitialOcr?.();
    setDismissedSpellingFor('');
    setPage(1);
    setInputQuery(q);
    setActiveQuery(q);
    onUrlSync(q, category, model, activeTab);
  };

  const handleTabChange = (nextTab: SearchTab) => {
    setActiveTab(nextTab);
    onUrlSync(activeQuery, category, model, nextTab);
  };

  const handleModelChange = (nextModel: RankingModel) => {
    setModel(nextModel);
    setPage(1);
    onUrlSync(activeQuery, category, nextModel, activeTab);
  };

  const handleCategoryChange = (nextCat: string) => {
    setCategory(nextCat);
    setPage(1);
    onUrlSync(activeQuery, nextCat, model, activeTab);
  };

  const resetFilters = () => {
    setCategory('All');
    setDifficulty('All');
    setProvider('All');
    setPrice('All');
    setLanguage('All');
    setSourceType('All');
    setMaxWeeks('');
    setSortBy('relevance');
    setCrossLanguage(false);
    setPage(1);
    onUrlSync(activeQuery, 'All', model, activeTab);
  };

  const activeFilterCount = [
    category !== 'All',
    difficulty !== 'All',
    provider !== 'All',
    price !== 'All',
    language !== 'All',
    sourceType !== 'All',
    maxWeeks !== '',
    crossLanguage,
  ].filter(Boolean).length;

  const hasActiveFilters = activeFilterCount > 0;

  const queryTerms = useMemo(() => {
    const phraseMatches = Array.from(activeQuery.matchAll(/"([^"]+)"/g)).map((m) => m[1].trim());
    const baseTerms = activeQuery
      .replace(/[()"]/g, ' ')
      .split(/\s+/)
      .filter((w) => w.length >= 2 && !['AND', 'OR', 'NOT'].includes(w));
    const expanded = (data?.expanded_terms || []).map((e) => e.term);
    return Array.from(new Set([...phraseMatches, ...baseTerms, ...expanded]));
  }, [activeQuery, data?.expanded_terms]);

  const facets = data?.facets;
  const totalPages = data?.total_pages ?? 1;
  const showSpellingBanner =
    data?.spelling?.has_correction && dismissedSpellingFor !== activeQuery;

  const pageNumbers = useMemo(() => {
    const pages: number[] = [];
    const maxButtons = 7;
    let start = Math.max(1, page - 3);
    const end = Math.min(totalPages, start + maxButtons - 1);
    if (end - start + 1 < maxButtons) {
      start = Math.max(1, end - maxButtons + 1);
    }
    for (let i = start; i <= end; i++) {
      pages.push(i);
    }
    return pages;
  }, [page, totalPages]);

  return (
    <div className="bg-white min-h-[calc(100vh-11rem)]">
      {/* Google-Style Top Search Header & Mode Tabs */}
      <div className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 pt-5 sm:px-6 lg:px-8 space-y-4">
          <div className="max-w-3xl space-y-1.5">
            <SearchBar
              value={inputQuery}
              onChange={setInputQuery}
              onSubmit={executeQuery}
              onOpenOcr={() => setOcrOpen(true)}
              size="md"
            />
            <p className="text-[11px] text-slate-400 px-1">
              Supports English &amp; Arabic · Use <span className="font-mono text-slate-500">"exact phrase"</span> for exact phrase search or <span className="font-mono text-slate-500">AND / OR / NOT</span> for Boolean queries
            </p>
          </div>

          {/* Google-Style Search Vertical Tabs (All, Courses, Images, Videos, News, Books, Web) */}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div
              role="tablist"
              aria-label="Search verticals"
              className="flex items-center gap-6 overflow-x-auto"
            >
              {VERTICAL_TABS.map((vt) => {
                const Icon = vt.icon;
                const active = activeTab === vt.id;
                return (
                  <button
                    key={vt.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => handleTabChange(vt.id)}
                    className={`inline-flex items-center gap-1.5 border-b-2 pb-2.5 text-sm font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                      active
                        ? 'border-blue-700 text-blue-700 font-semibold'
                        : 'border-transparent text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{vt.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2 pb-2">
              {(isCourseTab || activeTab === 'images') && (
                <button
                  type="button"
                  onClick={() => setToolsOpen((prev) => !prev)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                    toolsOpen || (isCourseTab && hasActiveFilters)
                      ? 'bg-blue-50 text-blue-700'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {activeTab === 'images'
                      ? 'Tools'
                      : `Filters${activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}`}
                  </span>
                </button>
              )}

              <button
                type="button"
                onClick={() => setOcrOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors whitespace-nowrap cursor-pointer"
              >
                <ImageUp className="h-3.5 w-3.5" aria-hidden="true" />
                <span>OCR</span>
              </button>

              {isCourseTab && activeQuery.trim() && (
                <>
                  <button
                    type="button"
                    onClick={() => setCompareModels((prev) => !prev)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                      compareModels
                        ? 'bg-blue-50 text-blue-700'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    Compare
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowPipeline((prev) => !prev)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                      showPipeline
                        ? 'bg-blue-50 text-blue-700'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    Pipeline
                  </button>
                </>
              )}
            </div>
          </div>

          {/* IR Retrieval Model Selector (visible on All & Courses tabs) */}
          {isCourseTab && (
            <div className="border-t border-slate-100 pt-2.5 pb-2 flex items-center gap-3 overflow-x-auto">
              <span className="text-[11px] font-medium text-slate-400 whitespace-nowrap shrink-0">
                IR Model:
              </span>
              <div
                role="group"
                aria-label="Retrieval models"
                className="flex items-center gap-1.5"
              >
                {MODEL_OPTIONS.map((opt) => {
                  const active = model === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      title={opt.desc}
                      onClick={() => handleModelChange(opt.id)}
                      className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                        active
                          ? 'bg-blue-50 text-blue-700 font-semibold'
                          : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Google-Style Compact Search Tools / Filter Bar (Courses & All tabs) */}
        {isCourseTab && toolsOpen && (
          <div className="border-t border-slate-100 bg-slate-50/70">
            <div className="mx-auto max-w-6xl px-4 py-2.5 sm:px-6 lg:px-8 flex flex-wrap items-center gap-2 text-xs">
              <select
                aria-label="Filter by category"
                value={category}
                onChange={(e) => handleCategoryChange(e.target.value)}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="All">Category: All</option>
                {facets?.categories.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name} ({c.count})
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by difficulty"
                value={difficulty}
                onChange={(e) => {
                  setDifficulty(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="All">Difficulty: All</option>
                <option value="Beginner">Beginner</option>
                <option value="Intermediate">Intermediate</option>
                <option value="Advanced">Advanced</option>
              </select>

              <select
                aria-label="Filter by price"
                value={price}
                onChange={(e) => {
                  setPrice(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="All">Price: All</option>
                <option value="Free">Free</option>
                <option value="Paid">Paid</option>
              </select>

              <select
                aria-label="Filter by educational platform"
                value={provider}
                onChange={(e) => {
                  setProvider(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="All">Platform: All</option>
                {facets?.providers.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name} ({p.count})
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by language"
                value={language}
                onChange={(e) => {
                  setLanguage(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="All">Language: All</option>
                {(facets?.languages || []).map((l) => (
                  <option key={l.name} value={l.name}>
                    {l.name} ({l.count})
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by duration"
                value={maxWeeks}
                onChange={(e) => {
                  setMaxWeeks(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="">Duration: Any</option>
                {facets?.durations.map((d) => (
                  <option key={d.max_weeks} value={String(d.max_weeks)}>
                    {d.label}
                  </option>
                ))}
              </select>

              <select
                aria-label="Sort results"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value);
                  setPage(1);
                }}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
              >
                <option value="relevance">Sort: Relevance</option>
                <option value="newest">Sort: Recently Added</option>
                <option value="rating">Sort: Highest Rated</option>
                <option value="price_asc">Sort: Price (Low–High)</option>
                <option value="duration_asc">Sort: Duration (Shortest)</option>
                <option value="duration_desc">Sort: Duration (Longest)</option>
                <option value="title">Sort: Title (A–Z)</option>
              </select>

              {model === 'hybrid' && (
                <select
                  aria-label="Hybrid fusion method"
                  value={fusion}
                  onChange={(e) => {
                    setFusion(e.target.value as 'rrf' | 'linear');
                    setPage(1);
                  }}
                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
                >
                  <option value="rrf">Fusion: RRF</option>
                  <option value="linear">Fusion: Linear</option>
                </select>
              )}

              <button
                type="button"
                onClick={() => {
                  setExpandQuery((prev) => !prev);
                  setPage(1);
                }}
                className={`rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  expandQuery
                    ? 'border-blue-200 bg-blue-50 text-blue-800'
                    : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                }`}
              >
                Expansion: {expandQuery ? 'On' : 'Off'}
              </button>

              <button
                type="button"
                title="When enabled, allows cross-language retrieval across both English and Arabic courses"
                onClick={() => {
                  setCrossLanguage((prev) => !prev);
                  setPage(1);
                }}
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  crossLanguage
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                }`}
              >
                <Languages className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Cross-Lang: {crossLanguage ? 'On' : 'Off'}</span>
              </button>

              <button
                type="button"
                title="Optional query-independent PageRank from real Site Crawler hyperlinks (Chapter 09). Disabled by default."
                onClick={() => {
                  setUsePageRank((prev) => !prev);
                  setPage(1);
                }}
                className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  usePageRank
                    ? 'border-amber-200 bg-amber-50 text-amber-800'
                    : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300'
                }`}
              >
                <span>PageRank: {usePageRank ? 'On' : 'Off'}</span>
              </button>

              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={resetFilters}
                  className="ml-1 text-xs font-medium text-blue-700 hover:underline cursor-pointer whitespace-nowrap"
                >
                  Clear filters
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Main Search Content Area (Switches smoothly across All, Courses, Images, Videos, News, Books, Web) */}
      <div
        className={`mx-auto px-4 py-5 sm:px-6 lg:px-8 space-y-5 ${
          activeTab === 'images' ? 'max-w-[1440px]' : 'max-w-6xl'
        }`}
      >
        {activeTab === 'images' ? (
          <ImageResultsView
            query={activeQuery}
            filtersOpen={toolsOpen}
            initialSelectedImage={selectedImageFromStrip}
            onClearInitialImage={() => setSelectedImageFromStrip(null)}
            onRefineQuery={(q) => executeQuery(q)}
            onViewCourse={onViewCourse}
          />
        ) : activeTab === 'videos' ||
          activeTab === 'news' ||
          activeTab === 'books' ||
          activeTab === 'web' ? (
          <VerticalResultsView query={activeQuery} tab={activeTab} />
        ) : (
          <>
            {/* Optional Expandable Query Pipeline Trace */}
            {showPipeline && data?.pipeline && (
          <section className="max-w-4xl rounded-xl border border-slate-200 bg-slate-50/60 p-4 space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
              Text Preprocessing &amp; Query Pipeline Trace
            </h2>
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-5 text-xs">
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <div className="text-slate-500 mb-0.5">1. Normalized</div>
                <div className="font-mono text-slate-900 break-words" dir="auto">
                  {data.pipeline.normalized || '—'}
                </div>
              </div>
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <div className="text-slate-500 mb-0.5">2. Tokenized</div>
                <div className="font-mono text-slate-900 break-words" dir="auto">
                  [{data.pipeline.tokens.join(', ')}]
                </div>
              </div>
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <div className="text-slate-500 mb-0.5">3. Stop Words</div>
                <div className="font-mono text-slate-700 break-words" dir="auto">
                  {data.pipeline.removed_stopwords.length > 0
                    ? data.pipeline.removed_stopwords.join(', ')
                    : 'None'}
                </div>
              </div>
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <div className="text-slate-500 mb-0.5">4. Lemmatized</div>
                <div className="font-mono text-emerald-700 break-words" dir="auto">
                  {data.pipeline.lemma_mapping?.map((m) => `${m.token}→${m.lemma}`).join(', ') || '—'}
                </div>
              </div>
              <div className="rounded-lg bg-white p-2.5 border border-slate-200">
                <div className="text-slate-500 mb-0.5">5. Stemmed</div>
                <div className="font-mono text-blue-700 break-words" dir="auto">
                  {data.pipeline.stem_mapping.map((m) => `${m.token}→${m.stem}`).join(', ') || '—'}
                </div>
              </div>
            </div>
          </section>
        )}

        {/* Optional Side-by-Side Ranking Model Comparison */}
        {compareModels && data?.model_comparison && (
          <section className="max-w-5xl rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Side-by-Side Retrieval Model Comparison for "{data.query}"
              </h2>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
              {(['hybrid', 'semantic', 'bm25', 'cosine', 'vsm', 'tfidf'] as const).map((mKey) => (
                <div key={mKey} className="rounded-lg border border-slate-200 bg-white p-3.5">
                  <h3 className="text-xs font-semibold text-slate-900 mb-2 uppercase tracking-wide">
                    {mKey === 'hybrid'
                      ? 'Hybrid (BM25 + Semantic)'
                      : mKey === 'semantic'
                      ? 'Semantic (MiniLM)'
                      : mKey === 'bm25'
                      ? 'Okapi BM25'
                      : mKey === 'cosine'
                      ? 'Cosine Similarity'
                      : mKey === 'vsm'
                      ? 'Vector Space Model'
                      : 'TF-IDF'}
                  </h3>
                  <ol className="space-y-1.5 text-xs">
                    {data.model_comparison?.[mKey]?.slice(0, 5).map((item) => (
                      <li key={item.course_id} className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          dir="auto"
                          onClick={() => onViewCourse(item.course_id)}
                          className="text-start text-[#1a0dab] hover:underline cursor-pointer"
                        >
                          <span className="font-mono text-slate-400 mr-1.5 tabular-nums">{item.rank}.</span>
                          {item.title}
                        </button>
                        <span className="font-mono text-slate-500 tabular-nums shrink-0">
                          {item.score.toFixed(3)}
                        </span>
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </div>
          </section>
        )}

        <div className="max-w-[680px] space-y-4">
          {/* Inline Images Strip on "All" Tab */}
          {activeTab === 'all' && activeQuery.trim() && (
            <InlineImagesStrip
              query={activeQuery}
              onSelectImage={(img) => {
                setSelectedImageFromStrip(img);
                handleTabChange('images');
              }}
              onViewAllImages={() => handleTabChange('images')}
            />
          )}

          {/* Google-Style Result Count & Speed */}
          <div className="text-xs text-slate-500 tabular-nums">
            {loading ? (
              <span>Searching index...</span>
            ) : (
              <>
                About <span className="font-medium text-slate-700">{data?.total_matches ?? 0}</span>{' '}
                {data?.total_matches === 1 ? 'result' : 'results'}
                {typeof data?.response_time_ms === 'number' && (
                  <span> ({(data.response_time_ms / 1000).toFixed(3)} seconds)</span>
                )}
                {data?.expanded_terms && data.expanded_terms.length > 0 && (
                  <span className="ml-2 text-slate-400">
                    · Expanded: {data.expanded_terms.map((e) => e.term).join(', ')}
                  </span>
                )}
              </>
            )}
          </div>

          {/* Optional PageRank status / honest limitation note (visible only when opted in) */}
          {usePageRank && data?.pagerank_info && (
            <div
              className={`rounded-lg border px-3.5 py-2.5 text-xs leading-relaxed ${
                data.pagerank_info.applied
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                  : 'border-amber-200 bg-amber-50 text-amber-900'
              }`}
            >
              <span className="font-semibold">
                {data.pagerank_info.applied ? 'Site Crawler PageRank active: ' : 'PageRank notice: '}
              </span>
              <span>{data.pagerank_info.message}</span>
            </div>
          )}

          {/* Google-Style "Did you mean:" Spell Correction */}
          {showSpellingBanner && data?.spelling && (
            <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
              <p className="text-slate-700">
                <span className="text-red-700 font-medium">Did you mean: </span>
                <button
                  type="button"
                  dir="auto"
                  onClick={() => executeQuery(data.spelling.corrected_query)}
                  className="font-semibold italic text-[#1a0dab] hover:underline cursor-pointer"
                >
                  {data.spelling.corrected_query}
                </button>
                {typeof data.spelling.corrected_result_count === 'number' && (
                  <span className="ml-2 text-xs text-slate-500 tabular-nums">
                    ({data.spelling.corrected_result_count} results)
                  </span>
                )}
              </p>
              <button
                type="button"
                onClick={() => setDismissedSpellingFor(activeQuery)}
                className="text-xs text-slate-500 hover:text-slate-800 hover:underline cursor-pointer"
              >
                Ignore
              </button>
            </div>
          )}

          {/* Active OCR Image Search Context */}
          {ocrContext && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 flex flex-col sm:flex-row gap-3.5 items-start justify-between">
              <div className="flex flex-col sm:flex-row gap-3.5 items-start min-w-0">
                <img
                  src={ocrContext.imageDataUrl}
                  alt="Uploaded image used for OCR search"
                  className="h-16 w-28 rounded-lg border border-slate-200 bg-white object-contain shrink-0"
                />
                <div className="space-y-0.5 min-w-0">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                    <ScanText className="h-3.5 w-3.5 text-blue-700" aria-hidden="true" />
                    <span>OCR Query ({ocrContext.confidence.toFixed(1)}% confidence)</span>
                  </div>
                  <p className="font-mono text-xs text-slate-600 break-words" dir="auto">
                    "{ocrContext.extractedText}"
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setOcrContext(null);
                  onClearInitialOcr?.();
                }}
                aria-label="Clear OCR image preview"
                className="rounded-md p-1 text-slate-400 hover:bg-white hover:text-slate-800 cursor-pointer shrink-0"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
              {error}
            </div>
          )}

          {/* Search Results List */}
          {loading ? (
            <div className="space-y-6 pt-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="space-y-2 animate-pulse">
                  <div className="h-3 w-52 rounded bg-slate-200" />
                  <div className="h-5 w-80 rounded bg-slate-200" />
                  <div className="h-4 w-full rounded bg-slate-100" />
                  <div className="h-3 w-64 rounded bg-slate-100" />
                </div>
              ))}
            </div>
          ) : data && data.results.length === 0 ? (
            <div className="py-10 space-y-3">
              <p className="text-base text-slate-900" dir="auto">
                Your search{activeQuery ? ` - "${activeQuery}" -` : ''} did not match any courses.
              </p>
              <ul className="list-disc pl-5 text-sm text-slate-600 space-y-1">
                <li>Check your spelling or try broader Computer Science keywords.</li>
                <li>Switch to <strong>Hybrid</strong> or <strong>Semantic</strong> search for conceptual matching.</li>
                <li>Enable <strong>Cross-Lang</strong> above to search across both English and Arabic courses.</li>
              </ul>
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={resetFilters}
                  className="mt-2 inline-flex items-center justify-center rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
                >
                  Reset All Filters
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="divide-y divide-slate-100">
                {data?.results.map((item) => (
                  <CourseCard
                    key={item.course.course_id}
                    item={item}
                    model={data.model}
                    queryTerms={queryTerms}
                    onViewCourse={onViewCourse}
                  />
                ))}
              </div>

              {/* Google-Style Related Searches Section */}
              {data && data.related_keywords.length > 0 && (
                <section aria-label="Related searches" className="pt-6 border-t border-slate-200 space-y-3">
                  <h2 className="text-base font-medium text-slate-900">Related searches</h2>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {data.related_keywords.slice(0, 6).map((kw) => {
                      const suggestedQuery = activeQuery.trim() ? `${activeQuery.trim()} ${kw}` : kw;
                      return (
                        <button
                          key={kw}
                          type="button"
                          dir="auto"
                          onClick={() => executeQuery(suggestedQuery)}
                          className="flex items-center gap-3 rounded-full bg-slate-100 px-4 py-2.5 text-start text-sm text-slate-800 hover:bg-slate-200/80 transition-colors cursor-pointer"
                        >
                          <Search className="h-4 w-4 shrink-0 text-slate-500" aria-hidden="true" />
                          <span className="truncate font-medium">{suggestedQuery}</span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Google-Style Numbered Pagination */}
              {totalPages > 1 && (
                <nav
                  aria-label="Search results pagination"
                  className="flex flex-wrap items-center justify-center gap-1.5 border-t border-slate-200 pt-6 pb-2"
                >
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => {
                      setPage((p) => Math.max(1, p - 1));
                      window.scrollTo({ top: 0, behavior: 'smooth' });
                    }}
                    className="inline-flex items-center gap-1 rounded-md px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:text-slate-300 disabled:hover:bg-transparent cursor-pointer"
                  >
                    <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    <span>Previous</span>
                  </button>

                  {pageNumbers.map((num) => (
                    <button
                      key={num}
                      type="button"
                      aria-current={num === page ? 'page' : undefined}
                      onClick={() => {
                        setPage(num);
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                      }}
                      className={`min-w-[34px] rounded-md px-2.5 py-1.5 text-sm font-medium tabular-nums transition-colors cursor-pointer ${
                        num === page
                          ? 'bg-blue-700 text-white'
                          : 'text-blue-700 hover:bg-blue-50'
                      }`}
                    >
                      {num}
                    </button>
                  ))}

                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => {
                      setPage((p) => Math.min(totalPages, p + 1));
                      window.scrollTo({ top: 0, behavior: 'smooth' });
                    }}
                    className="inline-flex items-center gap-1 rounded-md px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:text-slate-300 disabled:hover:bg-transparent cursor-pointer"
                  >
                    <span>Next</span>
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  </button>
                </nav>
              )}
            </>
          )}
        </div>
          </>
        )}
      </div>

      <OcrSearchModal
        open={ocrOpen}
        model={model}
        onClose={() => setOcrOpen(false)}
        onApplyOcrResult={(res) => {
          setOcrContext(res);
          setInputQuery(res.extractedText);
          setActiveQuery(res.extractedText);
          setPage(1);
          if (res.ocrResponse.search_response) {
            setData(res.ocrResponse.search_response);
          }
          onUrlSync(res.extractedText, category, model, activeTab);
        }}
      />
    </div>
  );
}

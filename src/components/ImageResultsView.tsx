import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Image as ImageIcon,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { fetchImageSearch, fetchRelatedImages } from '../api/client';
import type {
  ImageColorFilter,
  ImageResultItem,
  ImageRightsFilter,
  ImageSearchFilters,
  ImageSearchResponse,
  ImageSizeFilter,
  ImageTypeFilter,
} from '../types/ir';

interface ImageResultsViewProps {
  query: string;
  filtersOpen: boolean;
  initialSelectedImage?: ImageResultItem | null;
  onClearInitialImage?: () => void;
  onRefineQuery: (newQuery: string) => void;
  onViewCourse?: (courseId: string) => void;
}

const DEFAULT_FILTERS: ImageSearchFilters = {
  size: 'all',
  type: 'all',
  color: 'all',
  source: 'all',
  rights: 'all',
  sort: 'relevance',
};

const COLOR_OPTIONS: Array<{ id: ImageColorFilter; label: string; swatch?: string }> = [
  { id: 'all', label: 'Any color' },
  { id: 'transparent', label: 'Transparent' },
  { id: 'blue', label: 'Blue', swatch: '#2563EB' },
  { id: 'green', label: 'Green', swatch: '#16A34A' },
  { id: 'red', label: 'Red', swatch: '#DC2626' },
  { id: 'yellow', label: 'Yellow', swatch: '#EAB308' },
  { id: 'monochrome', label: 'Black & White', swatch: '#334155' },
];

function isSafeHttpsUrl(url?: string): boolean {
  if (!url) return false;
  try {
    return new URL(url).protocol === 'https:';
  } catch {
    return false;
  }
}

function formatMimeShort(mime?: string): string {
  if (!mime) return '';
  const part = mime.split('/').pop() || '';
  if (part.includes('svg')) return 'SVG';
  if (part.includes('jpeg')) return 'JPG';
  return part.toUpperCase();
}

export function ImageResultsView({
  query,
  filtersOpen,
  initialSelectedImage = null,
  onClearInitialImage,
  onRefineQuery,
  onViewCourse,
}: ImageResultsViewProps) {
  const [filters, setFilters] = useState<ImageSearchFilters>(DEFAULT_FILTERS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<ImageSearchResponse | null>(null);
  const [items, setItems] = useState<ImageResultItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [brokenIds, setBrokenIds] = useState<Set<string>>(new Set());
  const [fallbackToOrigIds, setFallbackToOrigIds] = useState<Set<string>>(new Set());

  const [selected, setSelected] = useState<ImageResultItem | null>(initialSelectedImage);
  const [previewUsingThumb, setPreviewUsingThumb] = useState(false);
  const [related, setRelated] = useState<ImageResultItem[]>([]);
  const [relatedLoading, setRelatedLoading] = useState(false);

  // Sync external initial selection (e.g. clicking an image from the "All" tab strip)
  useEffect(() => {
    if (initialSelectedImage) {
      setSelected(initialSelectedImage);
      setPreviewUsingThumb(false);
      onClearInitialImage?.();
    }
  }, [initialSelectedImage, onClearInitialImage]);

  // Reset to page 1 when query or filters change
  useEffect(() => {
    setPage(1);
    setSelected(null);
  }, [query, filters]);

  useEffect(() => {
    let cancelled = false;
    const isAppend = page > 1;
    if (isAppend) {
      setLoadingMore(true);
    } else {
      setLoading(true);
    }
    setError(null);

    fetchImageSearch({
      q: query.trim() || 'computer science',
      filters,
      page,
      page_size: 24,
    })
      .then((res) => {
        if (cancelled) return;
        setData(res);
        if (isAppend) {
          setItems((prev) => {
            const seen = new Set(prev.map((x) => x.id));
            const seenUrls = new Set(prev.map((x) => x.image_url.toLowerCase()));
            const next = res.results.filter(
              (x) => !seen.has(x.id) && !seenUrls.has(x.image_url.toLowerCase())
            );
            return [...prev, ...next];
          });
        } else {
          setItems(res.results);
          setBrokenIds(new Set());
          setFallbackToOrigIds(new Set());
        }
        setLoading(false);
        setLoadingMore(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Image search failed');
          setLoading(false);
          setLoadingMore(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [query, filters, page]);

  // Fetch Related Images when a specific image is selected in the preview panel
  useEffect(() => {
    if (!selected) {
      setRelated([]);
      return;
    }
    let cancelled = false;
    setRelatedLoading(true);
    setPreviewUsingThumb(false);

    fetchRelatedImages({
      id: selected.id,
      title: selected.title,
      related_url: selected.related_api_url,
      limit: 6,
    })
      .then((res) => {
        if (!cancelled) {
          setRelated(res.related || []);
          setRelatedLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setRelated([]);
          setRelatedLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selected]);

  const visibleItems = useMemo(
    () => items.filter((it) => !brokenIds.has(it.id)),
    [items, brokenIds]
  );

  // Keyboard navigation inside Preview Panel (Escape, ArrowLeft, ArrowRight)
  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelected(null);
        return;
      }
      const idx = visibleItems.findIndex((x) => x.id === selected.id);
      if (idx === -1) return;
      if (e.key === 'ArrowRight' && idx < visibleItems.length - 1) {
        setSelected(visibleItems[idx + 1]);
      } else if (e.key === 'ArrowLeft' && idx > 0) {
        setSelected(visibleItems[idx - 1]);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selected, visibleItems]);

  const activeFilterCount = [
    filters.size !== 'all',
    filters.type !== 'all',
    filters.color !== 'all',
    filters.source !== 'all',
    filters.rights !== 'all',
    filters.sort !== 'relevance',
  ].filter(Boolean).length;

  const selectedIndex = selected ? visibleItems.findIndex((x) => x.id === selected.id) : -1;

  const handleTileImageError = (item: ImageResultItem) => {
    // First try original image_url if thumbnail failed; otherwise hide broken image
    if (!fallbackToOrigIds.has(item.id) && item.thumbnail_url !== item.image_url) {
      setFallbackToOrigIds((prev) => new Set(prev).add(item.id));
    } else {
      setBrokenIds((prev) => new Set(prev).add(item.id));
    }
  };

  return (
    <div className="space-y-4">
      {/* 1. Google Images-Style Horizontal Filter & Refinement Bar */}
      {filtersOpen && (
        <div
          aria-label="Image search filters"
          className="rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 flex flex-wrap items-center gap-2 text-xs"
        >
          <span className="inline-flex items-center gap-1.5 font-medium text-slate-600 mr-1">
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Image Tools</span>
          </span>

          <select
            aria-label="Filter by image size"
            value={filters.size}
            onChange={(e) =>
              setFilters((f) => ({ ...f, size: e.target.value as ImageSizeFilter }))
            }
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            <option value="all">Size: All sizes</option>
            <option value="large">Size: Large (1000px+)</option>
            <option value="medium">Size: Medium (400–999px)</option>
            <option value="small">Size: Small (&lt;400px)</option>
          </select>

          <select
            aria-label="Filter by image type"
            value={filters.type}
            onChange={(e) =>
              setFilters((f) => ({ ...f, type: e.target.value as ImageTypeFilter }))
            }
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            <option value="all">Type: Any type</option>
            <option value="photo">Type: Photo</option>
            <option value="illustration">Type: Illustration</option>
            <option value="diagram">Type: Diagram</option>
          </select>

          <select
            aria-label="Filter by color"
            value={filters.color}
            onChange={(e) =>
              setFilters((f) => ({ ...f, color: e.target.value as ImageColorFilter }))
            }
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            {COLOR_OPTIONS.map((c) => (
              <option key={c.id} value={c.id}>
                Color: {c.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by source website"
            value={filters.source}
            onChange={(e) => setFilters((f) => ({ ...f, source: e.target.value }))}
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            <option value="all">Source: Any source</option>
            <option value="Wikimedia Commons">Wikimedia Commons</option>
            <option value="Openverse">Openverse</option>
            <option value="Wikipedia">Wikipedia</option>
            <option value="Course Platforms">Course Platforms</option>
            {data?.available_sources
              .filter(
                (s) =>
                  !['Wikimedia Commons', 'Openverse', 'Wikipedia', 'Course Platforms'].includes(
                    s.name
                  )
              )
              .map((s) => (
                <option key={s.name} value={s.name}>
                  {s.name} ({s.count})
                </option>
              ))}
          </select>

          <select
            aria-label="Filter by usage rights"
            value={filters.rights}
            onChange={(e) =>
              setFilters((f) => ({ ...f, rights: e.target.value as ImageRightsFilter }))
            }
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            <option value="all">Usage rights: All</option>
            <option value="cc">Creative Commons (Verified)</option>
            <option value="commercial">Commercial &amp; Modification Allowed</option>
            <option value="public_domain">Public Domain / CC0</option>
          </select>

          <select
            aria-label="Sort image results"
            value={filters.sort}
            onChange={(e) =>
              setFilters((f) => ({
                ...f,
                sort: e.target.value as 'relevance' | 'resolution',
              }))
            }
            className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-blue-600 focus:outline-none cursor-pointer"
          >
            <option value="relevance">Sort: Most Relevant</option>
            <option value="resolution">Sort: Highest Resolution</option>
          </select>

          {activeFilterCount > 0 && (
            <button
              type="button"
              onClick={() => setFilters(DEFAULT_FILTERS)}
              className="inline-flex items-center gap-1 ml-1 text-xs font-medium text-blue-700 hover:underline cursor-pointer whitespace-nowrap"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              <span>Clear ({activeFilterCount})</span>
            </button>
          )}
        </div>
      )}

      {/* 2. Search Refinement Chips (Relevant Subtopics & Query Refinements) */}
      {data && data.suggestions.length > 0 && (
        <div
          aria-label="Suggested image search refinements"
          className="flex items-center gap-2 overflow-x-auto pb-1"
        >
          {data.suggestions.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              dir="auto"
              onClick={() => onRefineQuery(suggestion)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-blue-300 hover:bg-blue-50/50 hover:text-blue-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Search className="h-3 w-3 text-slate-400 shrink-0" aria-hidden="true" />
              <span>{suggestion}</span>
            </button>
          ))}
        </div>
      )}

      {/* Result Metrics Line */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 tabular-nums">
        <span>
          {loading ? (
            'Searching real image sources...'
          ) : (
            <>
              Showing <span className="font-medium text-slate-700">{visibleItems.length}</span>{' '}
              verified images
              {typeof data?.response_time_ms === 'number' && (
                <span> ({(data.response_time_ms / 1000).toFixed(2)}s)</span>
              )}
              {data && data.duplicates_removed > 0 && (
                <span className="ml-2 text-slate-400">
                  · {data.duplicates_removed} duplicates filtered
                </span>
              )}
            </>
          )}
        </span>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}

      {/* 3. Main Responsive Masonry Grid + Google Images Side Preview Panel */}
      <div className="flex flex-col lg:flex-row items-start gap-6">
        <div className="min-w-0 flex-1 w-full">
          {loading ? (
            <div className="columns-2 sm:columns-3 md:columns-4 lg:columns-5 gap-4 space-y-4">
              {Array.from({ length: 15 }).map((_, idx) => (
                <div
                  key={idx}
                  className="break-inside-avoid rounded-xl bg-slate-200/80 animate-pulse"
                  style={{ height: `${140 + ((idx * 47) % 130)}px` }}
                />
              ))}
            </div>
          ) : visibleItems.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-8 text-center space-y-3">
              <ImageIcon className="mx-auto h-8 w-8 text-slate-400" aria-hidden="true" />
              <p className="text-sm font-medium text-slate-800">
                No verified images matched "{query.trim() || 'computer science'}" with the active
                filters.
              </p>
              <p className="text-xs text-slate-500">
                Try broadening your query or resetting size, color, type, or usage rights filters.
              </p>
              {activeFilterCount > 0 && (
                <button
                  type="button"
                  onClick={() => setFilters(DEFAULT_FILTERS)}
                  className="inline-flex items-center justify-center rounded-lg bg-blue-700 px-4 py-2 text-xs font-medium text-white hover:bg-blue-800 cursor-pointer"
                >
                  Reset Image Filters
                </button>
              )}
            </div>
          ) : (
            <>
              <div
                className={
                  selected
                    ? 'columns-2 sm:columns-2 md:columns-3 xl:columns-4 gap-4'
                    : 'columns-2 sm:columns-3 md:columns-4 xl:columns-5 gap-4'
                }
              >
                {visibleItems.map((item) => {
                  const isSelected = selected?.id === item.id;
                  const imgSrc = fallbackToOrigIds.has(item.id)
                    ? item.image_url
                    : item.thumbnail_url || item.image_url;
                  const dimsText =
                    item.width && item.height ? `${item.width} × ${item.height}` : '';
                  const mimeShort = formatMimeShort(item.mime);
                  const aspectStyle =
                    item.width && item.height && item.width > 0 && item.height > 0
                      ? {
                          aspectRatio: `${item.width} / ${Math.max(
                            item.height,
                            Math.round(item.width * 0.35)
                          )}`,
                        }
                      : undefined;

                  return (
                    <figure key={item.id} className="break-inside-avoid mb-4 group">
                      <button
                        type="button"
                        onClick={() => setSelected(item)}
                        aria-label={`Preview image: ${item.title}`}
                        className={`relative block w-full overflow-hidden rounded-xl border bg-slate-100 text-left transition-all duration-150 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 ${
                          isSelected
                            ? 'border-blue-600 ring-2 ring-blue-600 ring-offset-2 shadow-md'
                            : 'border-slate-200/80 hover:shadow-md hover:border-slate-300'
                        }`}
                        style={aspectStyle}
                      >
                        <img
                          src={imgSrc}
                          alt={item.title || 'Retrieved search image'}
                          loading="lazy"
                          referrerPolicy="no-referrer"
                          onError={() => handleTileImageError(item)}
                          className="block w-full h-full object-cover transition-transform duration-200 group-hover:scale-[1.02]"
                        />

                        {(dimsText || mimeShort) && (
                          <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/75 via-black/30 to-transparent px-2.5 py-2 opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100 transition-opacity flex items-center justify-between text-[11px] text-white tabular-nums">
                            <span>{dimsText || 'Image'}</span>
                            {mimeShort && <span className="font-mono">{mimeShort}</span>}
                          </div>
                        )}
                      </button>

                      <figcaption className="mt-1.5 px-0.5 space-y-0.5">
                        <button
                          type="button"
                          dir="auto"
                          onClick={() => setSelected(item)}
                          className="block w-full truncate text-start text-xs font-medium text-slate-800 hover:text-blue-700 hover:underline cursor-pointer"
                        >
                          {item.title}
                        </button>
                        <div className="flex items-center gap-1.5 text-[11px] text-slate-500 truncate">
                          <span className="truncate">{item.source_domain || item.source_name}</span>
                          {item.license && (
                            <>
                              <span aria-hidden="true">·</span>
                              <span className="truncate">{item.license}</span>
                            </>
                          )}
                        </div>
                      </figcaption>
                    </figure>
                  );
                })}
              </div>

              {/* Load More Button */}
              {data?.has_more && (
                <div className="pt-6 pb-2 flex justify-center">
                  <button
                    type="button"
                    disabled={loadingMore}
                    onClick={() => setPage((p) => p + 1)}
                    className="inline-flex items-center justify-center rounded-full border border-slate-300 bg-white px-6 py-2.5 text-sm font-medium text-slate-800 hover:bg-slate-50 hover:border-slate-400 disabled:opacity-50 transition-colors cursor-pointer whitespace-nowrap"
                  >
                    {loadingMore ? 'Loading more images...' : 'Load more images'}
                  </button>
                </div>
              )}
            </>
          )}
        </div>

        {/* 4. Google Images-Like Preview Panel (Sticky Right Split on Desktop, Overlay Sheet on Mobile/Tablet) */}
        {selected && (
          <aside
            aria-label="Image preview details"
            className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-950/60 p-0 sm:p-4 lg:static lg:z-auto lg:block lg:bg-transparent lg:p-0 lg:w-[420px] xl:w-[450px] shrink-0 lg:sticky lg:top-20"
          >
            <div className="w-full max-h-[92vh] lg:max-h-[calc(100vh-6rem)] overflow-y-auto rounded-t-2xl sm:rounded-2xl border border-slate-200 bg-white shadow-xl lg:shadow-sm">
              {/* Preview Top Bar */}
              <div className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-slate-200 bg-white/95 backdrop-blur-xs px-4 py-3">
                <div className="min-w-0 flex items-center gap-2">
                  <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-[11px] font-semibold text-slate-700">
                    {(selected.source_name || 'W').charAt(0).toUpperCase()}
                  </span>
                  <div className="min-w-0">
                    <div className="truncate text-xs font-semibold text-slate-900">
                      {selected.source_name}
                    </div>
                    <div className="truncate text-[11px] text-slate-500">
                      {selected.source_domain}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  {selectedIndex >= 0 && (
                    <>
                      <button
                        type="button"
                        disabled={selectedIndex <= 0}
                        onClick={() => setSelected(visibleItems[selectedIndex - 1])}
                        aria-label="Previous image"
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                      >
                        <ChevronLeft className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        disabled={selectedIndex >= visibleItems.length - 1}
                        onClick={() => setSelected(visibleItems[selectedIndex + 1])}
                        aria-label="Next image"
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                      >
                        <ChevronRight className="h-4 w-4" />
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelected(null)}
                    aria-label="Close image preview"
                    className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 cursor-pointer"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {/* Large Image Stage */}
              <div className="bg-slate-950 flex items-center justify-center p-3 min-h-[220px] max-h-[380px]">
                <img
                  src={
                    previewUsingThumb
                      ? selected.thumbnail_url || selected.image_url
                      : selected.image_url || selected.thumbnail_url
                  }
                  alt={selected.title || 'Selected image preview'}
                  referrerPolicy="no-referrer"
                  onError={() => {
                    if (!previewUsingThumb && selected.thumbnail_url) {
                      setPreviewUsingThumb(true);
                    }
                  }}
                  className="max-h-[350px] w-auto max-w-full rounded object-contain"
                />
              </div>

              {/* Exact Image Metadata & Action Buttons */}
              <div className="p-4 space-y-4">
                <div className="space-y-1">
                  <h3 className="text-base font-semibold text-slate-900 leading-snug" dir="auto">
                    {selected.title || 'Untitled Image'}
                  </h3>
                  {selected.description && (
                    <p className="text-xs text-slate-600 leading-relaxed line-clamp-3" dir="auto">
                      {selected.description}
                    </p>
                  )}
                </div>

                {/* Primary Actions: Visit Website & View Original Image */}
                <div className="flex flex-wrap items-center gap-2">
                  {isSafeHttpsUrl(selected.source_page_url) && (
                    <a
                      href={selected.source_page_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap"
                    >
                      <span>Visit Website</span>
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  )}
                  {isSafeHttpsUrl(selected.image_url) && (
                    <a
                      href={selected.image_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap"
                    >
                      <span>View Original Image</span>
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  )}
                  {selected.course_id && onViewCourse && (
                    <button
                      type="button"
                      onClick={() => onViewCourse(selected.course_id!)}
                      className="w-full rounded-lg border border-blue-200 bg-blue-50 px-3.5 py-2 text-xs font-medium text-blue-800 hover:bg-blue-100 transition-colors cursor-pointer"
                    >
                      Open Course Details in Course Finder
                    </button>
                  )}
                </div>

                {/* Strict Unfabricated Metadata Rows */}
                <dl className="divide-y divide-slate-100 border-t border-b border-slate-100 text-xs">
                  <div className="flex items-start justify-between gap-3 py-2">
                    <dt className="text-slate-500 shrink-0">Dimensions</dt>
                    <dd className="text-right font-medium text-slate-800 tabular-nums">
                      {selected.width && selected.height
                        ? `${selected.width.toLocaleString()} × ${selected.height.toLocaleString()} px`
                        : 'Not Available'}
                    </dd>
                  </div>
                  <div className="flex items-start justify-between gap-3 py-2">
                    <dt className="text-slate-500 shrink-0">Format / Type</dt>
                    <dd className="text-right text-slate-800 capitalize">
                      {[formatMimeShort(selected.mime), selected.image_type]
                        .filter(Boolean)
                        .join(' · ') || 'Not Available'}
                    </dd>
                  </div>
                  <div className="flex items-start justify-between gap-3 py-2">
                    <dt className="text-slate-500 shrink-0">Creator</dt>
                    <dd className="text-right text-slate-800 truncate max-w-[240px]" dir="auto">
                      {selected.creator || 'Not Available'}
                    </dd>
                  </div>
                  <div className="flex items-start justify-between gap-3 py-2">
                    <dt className="text-slate-500 shrink-0">Usage Rights</dt>
                    <dd className="text-right text-slate-800">
                      {selected.license ? (
                        isSafeHttpsUrl(selected.license_url) ? (
                          <a
                            href={selected.license_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-700 hover:underline"
                          >
                            {selected.license}
                          </a>
                        ) : (
                          selected.license
                        )
                      ) : (
                        'Not Available'
                      )}
                    </dd>
                  </div>
                  <div className="flex items-start justify-between gap-3 py-2">
                    <dt className="text-slate-500 shrink-0">Source URL</dt>
                    <dd className="text-right truncate max-w-[240px]">
                      {isSafeHttpsUrl(selected.source_page_url) ? (
                        <a
                          href={selected.source_page_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-blue-700 hover:underline"
                          title={selected.source_page_url}
                        >
                          {selected.source_page_url}
                        </a>
                      ) : (
                        <span className="text-slate-500">Not Available</span>
                      )}
                    </dd>
                  </div>
                </dl>

                {/* Related Images Section */}
                <section aria-label="Related images" className="space-y-2.5 pt-1">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold text-slate-900">Related images</h4>
                    {relatedLoading && (
                      <span className="text-[11px] text-slate-400">Loading...</span>
                    )}
                  </div>

                  {relatedLoading ? (
                    <div className="grid grid-cols-3 gap-2">
                      {Array.from({ length: 6 }).map((_, i) => (
                        <div
                          key={i}
                          className="aspect-square rounded-lg bg-slate-100 animate-pulse"
                        />
                      ))}
                    </div>
                  ) : related.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No related images available for this item.
                    </p>
                  ) : (
                    <div className="grid grid-cols-3 gap-2">
                      {related.map((rel) => (
                        <button
                          key={rel.id}
                          type="button"
                          onClick={() => setSelected(rel)}
                          title={rel.title}
                          className="group relative aspect-square overflow-hidden rounded-lg border border-slate-200 bg-slate-100 cursor-pointer focus-visible:outline-2 focus-visible:outline-blue-600"
                        >
                          <img
                            src={rel.thumbnail_url || rel.image_url}
                            alt={rel.title || 'Related image'}
                            loading="lazy"
                            referrerPolicy="no-referrer"
                            className="h-full w-full object-cover transition-transform duration-150 group-hover:scale-105"
                          />
                        </button>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            </div>
          </aside>
        )}
      </div>
    </div>
  );
}

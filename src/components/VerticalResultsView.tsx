import { ExternalLink, Image as ImageIcon, Video } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchImageSearch, fetchVerticalSearch } from '../api/client';
import type { ImageResultItem, VerticalSearchItem } from '../types/ir';

function isSafeHttpsUrl(url?: string): boolean {
  if (!url) return false;
  try {
    return new URL(url).protocol === 'https:';
  } catch {
    return false;
  }
}

interface InlineImagesStripProps {
  query: string;
  onSelectImage: (image: ImageResultItem) => void;
  onViewAllImages: () => void;
}

export function InlineImagesStrip({
  query,
  onSelectImage,
  onViewAllImages,
}: InlineImagesStripProps) {
  const [images, setImages] = useState<ImageResultItem[]>([]);
  const [brokenIds, setBrokenIds] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setImages([]);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setBrokenIds(new Set());

    fetchImageSearch({ q: trimmed, page: 1, page_size: 8 })
      .then((res) => {
        if (!cancelled) {
          setImages((res.results || []).slice(0, 6));
          setLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setImages([]);
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [query]);

  const visible = images.filter((img) => !brokenIds.has(img.id)).slice(0, 5);
  if (!query.trim() || (!loading && visible.length === 0)) {
    return null;
  }

  return (
    <section
      aria-label={`Images for ${query}`}
      className="border-b border-slate-200 pb-5 space-y-3"
    >
      <div className="flex items-center justify-between gap-4">
        <button
          type="button"
          onClick={onViewAllImages}
          className="inline-flex items-center gap-2 text-base font-medium text-slate-900 hover:text-blue-700 cursor-pointer"
        >
          <ImageIcon className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <span dir="auto">Images for {query}</span>
        </button>
        <button
          type="button"
          onClick={onViewAllImages}
          className="text-xs font-medium text-blue-700 hover:underline whitespace-nowrap cursor-pointer"
        >
          View all images
        </button>
      </div>

      {loading ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2.5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <div key={idx} className="h-28 rounded-xl bg-slate-100 animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2.5">
          {visible.map((img) => (
            <button
              key={img.id}
              type="button"
              onClick={() => onSelectImage(img)}
              aria-label={`Open image preview: ${img.title}`}
              className="group relative h-28 overflow-hidden rounded-xl border border-slate-200 bg-slate-100 text-left hover:border-slate-300 hover:shadow-sm transition-all cursor-pointer focus-visible:outline-2 focus-visible:outline-blue-600"
            >
              <img
                src={img.thumbnail_url || img.image_url}
                alt={img.title || 'Image result'}
                loading="lazy"
                referrerPolicy="no-referrer"
                onError={() => setBrokenIds((prev) => new Set(prev).add(img.id))}
                className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
              />
              <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/75 via-black/30 to-transparent px-2 py-1.5">
                <p className="truncate text-[11px] font-medium text-white" dir="auto">
                  {img.title}
                </p>
              </div>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

interface VerticalResultsViewProps {
  query: string;
  tab: 'videos' | 'news' | 'books' | 'web';
}

const TAB_DESCRIPTIONS: Record<VerticalResultsViewProps['tab'], string> = {
  videos: 'Educational videos & lectures from Internet Archive and Wikimedia Commons',
  news: 'Technical articles & academic papers from CrossRef and Hacker News',
  books: 'Computer science & educational books from Open Library',
  web: 'Encyclopedic & technical web references from Wikipedia',
};

export function VerticalResultsView({ query, tab }: VerticalResultsViewProps) {
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<VerticalSearchItem[]>([]);
  const [brokenThumbs, setBrokenThumbs] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [responseMs, setResponseMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(1);
  }, [query, tab]);

  useEffect(() => {
    let cancelled = false;
    const isAppend = page > 1;
    if (isAppend) {
      setLoadingMore(true);
    } else {
      setLoading(true);
    }
    setError(null);

    fetchVerticalSearch({
      q: query.trim() || 'computer science',
      tab,
      page,
      page_size: 12,
    })
      .then((res) => {
        if (cancelled) return;
        const incoming = res.results || [];
        setResponseMs(typeof res.response_time_ms === 'number' ? res.response_time_ms : null);
        setHasMore(incoming.length >= 10);
        if (isAppend) {
          setItems((prev) => {
            const seen = new Set(prev.map((x) => x.id));
            return [...prev, ...incoming.filter((x) => !seen.has(x.id))];
          });
        } else {
          setItems(incoming);
          setBrokenThumbs(new Set());
        }
        setLoading(false);
        setLoadingMore(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Vertical search failed');
          setLoading(false);
          setLoadingMore(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [query, tab, page]);

  return (
    <div className="max-w-[720px] space-y-4">
      <div className="text-xs text-slate-500 tabular-nums">
        {loading ? (
          <span>Searching {tab}...</span>
        ) : (
          <>
            <span>
              Showing <span className="font-medium text-slate-700">{items.length}</span> {tab}{' '}
              {items.length === 1 ? 'result' : 'results'}
            </span>
            {responseMs !== null && <span> ({(responseMs / 1000).toFixed(3)} seconds)</span>}
            <span className="ml-2 text-slate-400">· {TAB_DESCRIPTIONS[tab]}</span>
          </>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-6 pt-2">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="space-y-2 animate-pulse">
              <div className="h-3 w-48 rounded bg-slate-200" />
              <div className="h-5 w-80 rounded bg-slate-200" />
              <div className="h-4 w-full rounded bg-slate-100" />
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="py-10 space-y-2">
          <p className="text-base text-slate-900" dir="auto">
            No {tab} results found for "{query.trim() || 'computer science'}".
          </p>
          <p className="text-sm text-slate-500">
            Try a broader keyword or switch back to Courses or Images.
          </p>
        </div>
      ) : (
        <>
          <div className="divide-y divide-slate-100">
            {items.map((item) => {
              const safeUrl = isSafeHttpsUrl(item.url) ? item.url : '';
              const showThumb =
                Boolean(item.thumbnail_url) &&
                isSafeHttpsUrl(item.thumbnail_url) &&
                !brokenThumbs.has(item.id);
              const metaParts = [item.kind, item.creator, item.published_at].filter(Boolean);

              return (
                <article key={item.id} className="py-4 first:pt-1 space-y-1.5">
                  <div className="flex items-start gap-4">
                    {showThumb && (
                      <div className="relative h-20 w-28 shrink-0 overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
                        <img
                          src={item.thumbnail_url}
                          alt={item.title}
                          loading="lazy"
                          referrerPolicy="no-referrer"
                          onError={() =>
                            setBrokenThumbs((prev) => new Set(prev).add(item.id))
                          }
                          className="h-full w-full object-cover"
                        />
                        {tab === 'videos' && (
                          <span className="pointer-events-none absolute bottom-1 right-1 rounded bg-slate-950/75 p-1 text-white">
                            <Video className="h-3 w-3" aria-hidden="true" />
                          </span>
                        )}
                      </div>
                    )}

                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-1.5 text-xs text-slate-600 truncate">
                        <span className="font-medium text-slate-800">{item.source_name}</span>
                        <span aria-hidden="true">·</span>
                        <span className="truncate text-slate-500">{item.source_domain}</span>
                      </div>

                      {safeUrl ? (
                        <a
                          href={safeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          dir="auto"
                          className="group inline-flex items-baseline gap-1.5 text-lg font-medium text-[#1a0dab] hover:underline leading-snug"
                        >
                          <span>{item.title}</span>
                          <ExternalLink
                            className="h-3.5 w-3.5 shrink-0 text-slate-400 group-hover:text-[#1a0dab]"
                            aria-hidden="true"
                          />
                        </a>
                      ) : (
                        <h3 className="text-lg font-medium text-slate-900 leading-snug" dir="auto">
                          {item.title}
                        </h3>
                      )}

                      {item.snippet && (
                        <p className="text-sm text-slate-600 leading-relaxed line-clamp-2" dir="auto">
                          {item.snippet}
                        </p>
                      )}

                      {metaParts.length > 0 && (
                        <p className="text-xs text-slate-500 pt-0.5 truncate" dir="auto">
                          {metaParts.join(' · ')}
                        </p>
                      )}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>

          {hasMore && (
            <div className="pt-4 pb-2 flex justify-center">
              <button
                type="button"
                disabled={loadingMore}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center justify-center rounded-full border border-slate-300 bg-white px-6 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50 cursor-pointer whitespace-nowrap"
              >
                {loadingMore ? `Loading more ${tab}...` : `Load more ${tab}`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

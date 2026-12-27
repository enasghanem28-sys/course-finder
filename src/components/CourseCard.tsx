import { BadgeCheck, ChevronDown, ChevronUp, ExternalLink } from 'lucide-react';
import { useState } from 'react';
import type { RankingModel, SearchResultItem } from '../types/ir';

interface CourseCardProps {
  item: SearchResultItem;
  model: RankingModel;
  queryTerms: string[];
  onViewCourse: (courseId: string) => void;
}

function isSafeHttpsUrl(url?: string): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

function getHostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

function cleanHighlightTerms(terms: string[]): string[] {
  return Array.from(
    new Set(
      terms
        .map((t) => t.replace(/^"+|"+$/g, '').trim())
        .filter((t) => t.length >= 2 && !['AND', 'OR', 'NOT'].includes(t.toUpperCase()))
    )
  )
    .sort((a, b) => b.length - a.length)
    .slice(0, 16);
}

/**
 * Extracts a short verbatim snippet (~200 chars) from the original course description,
 * centered around the first matching query term when present so matching terms appear in context.
 */
function extractDescriptionSnippet(description: string, terms: string[], maxLen = 200): string {
  const clean = (description || '').replace(/\s+/g, ' ').trim();
  if (!clean) return 'No course description provided by source platform.';
  if (clean.length <= maxLen) return clean;

  const cleanTerms = cleanHighlightTerms(terms);
  let matchIndex = -1;

  if (cleanTerms.length > 0) {
    const lower = clean.toLowerCase();
    for (const term of cleanTerms) {
      const idx = lower.indexOf(term.toLowerCase());
      if (idx !== -1 && (matchIndex === -1 || idx < matchIndex)) {
        matchIndex = idx;
      }
    }
  }

  let start = 0;
  if (matchIndex > 55) {
    const rawStart = Math.max(0, matchIndex - 55);
    const spaceAfter = clean.indexOf(' ', rawStart);
    start = spaceAfter !== -1 && spaceAfter < matchIndex ? spaceAfter + 1 : rawStart;
  }

  let end = Math.min(clean.length, start + maxLen);
  if (end < clean.length) {
    const lastSpace = clean.lastIndexOf(' ', end);
    if (lastSpace > start + 80) {
      end = lastSpace;
    }
  }

  const slice = clean.slice(start, end).trim();
  const prefix = start > 0 ? '... ' : '';
  const suffix = end < clean.length ? ' ...' : '';
  return `${prefix}${slice}${suffix}`;
}

function highlightText(text: string, terms: string[]) {
  const cleanTerms = cleanHighlightTerms(terms);
  if (!cleanTerms.length) return text;

  const escaped = cleanTerms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const regex = new RegExp(`(${escaped.join('|')})`, 'gi');
  const parts = text.split(regex);

  return parts.map((part, idx) => {
    if (cleanTerms.some((t) => part.toLowerCase() === t.toLowerCase())) {
      return (
        <mark
          key={idx}
          className="bg-amber-100/75 text-slate-950 font-semibold px-0.5 rounded-xs"
        >
          {part}
        </mark>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function CourseCard({ item, model, queryTerms, onViewCourse }: CourseCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [logoFailed, setLogoFailed] = useState(false);
  const { course, score, base_score, pagerank_score, matched_terms, hybrid_detail } = item;

  const formatScore = (val: number) => {
    if (model === 'hybrid' || model === 'semantic' || model === 'cosine') return val.toFixed(4);
    if (model === 'boolean') return val >= 1 ? 'Match' : '0.00';
    return val.toFixed(3);
  };

  const displayUrl = course.canonical_url || course.source_url || course.course_url;
  const hasSafeExternalUrl = isSafeHttpsUrl(displayUrl) && !course.is_synthetic;
  const hostname = getHostname(displayUrl);
  const providerInitial = (course.provider || 'C').trim().charAt(0).toUpperCase();
  const rawDescription = course.original_content || course.description;
  const snippet = extractDescriptionSnippet(rawDescription, queryTerms, 200);

  const hasRating = typeof course.rating === 'number' && Number.isFinite(course.rating);
  const priceLabel = course.price
    ? course.price === 'Paid' && typeof course.price_amount === 'number'
      ? `Paid ($${course.price_amount})`
      : course.price
    : 'Price N/A';

  return (
    <article className="py-3.5 max-w-[680px]">
      {/* 1. Educational Platform Logo, Name, Verified Indicator & Original Course URL */}
      <div className="flex items-center gap-2.5 mb-1">
        {course.platform_logo && isSafeHttpsUrl(course.platform_logo) && !logoFailed ? (
          <img
            src={course.platform_logo}
            alt=""
            onError={() => setLogoFailed(true)}
            className="h-7 w-7 shrink-0 rounded-full border border-slate-200 bg-white object-contain p-1"
          />
        ) : (
          <span
            aria-hidden="true"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-xs font-semibold text-slate-700"
          >
            {providerInitial}
          </span>
        )}
        <div className="min-w-0 leading-tight">
          <div className="flex items-center gap-1.5 text-sm text-slate-800">
            <span className="font-medium truncate">{course.provider || 'Educational Platform'}</span>
            {!course.is_synthetic && (
              <span title="Verified official educational platform" className="inline-flex shrink-0">
                <BadgeCheck
                  className="h-3.5 w-3.5 text-emerald-700"
                  aria-label="Verified official source"
                />
              </span>
            )}
            <span aria-hidden="true" className="text-slate-400">·</span>
            <span className="text-xs text-slate-500 truncate">{hostname}</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-slate-500 min-w-0">
            {hasSafeExternalUrl ? (
              <a
                href={displayUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 truncate text-slate-600 hover:text-blue-700 hover:underline"
                title={displayUrl}
              >
                <span className="truncate">{displayUrl}</span>
                <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
              </a>
            ) : (
              <span className="truncate text-slate-500" title={displayUrl}>
                {displayUrl}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* 2. Prominent Clickable Course Title (Opens Dedicated Course Details Page) */}
      <h3 className="text-xl font-medium leading-snug tracking-tight" dir="auto">
        <button
          type="button"
          onClick={() => onViewCourse(course.course_id)}
          className="text-start text-[#1a0dab] hover:underline visited:text-[#681da8] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 rounded-xs"
        >
          {highlightText(course.title, queryTerms)}
        </button>
      </h3>

      {/* 3. Short Verbatim Description Snippet with Highlighted Query Terms */}
      <p className="mt-1 text-sm text-slate-700 leading-relaxed" dir="auto">
        {highlightText(snippet, queryTerms)}
      </p>

      {/* 4. Compact Metadata Line (No Fabricated Values) */}
      <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-500">
        <span>{course.difficulty || 'Level N/A'}</span>
        <span aria-hidden="true">·</span>
        <span className="tabular-nums">{course.duration || 'Duration N/A'}</span>
        <span aria-hidden="true">·</span>
        <span>{priceLabel}</span>
        <span aria-hidden="true">·</span>
        <span>{course.language || 'Language N/A'}</span>
        {hasRating && (
          <>
            <span aria-hidden="true">·</span>
            <span className="tabular-nums">{course.rating!.toFixed(1)} ★</span>
          </>
        )}
        <span aria-hidden="true">·</span>
        <span>{course.category}</span>

        {((matched_terms && matched_terms.length > 0) || hybrid_detail || score > 0) && (
          <>
            <span aria-hidden="true">·</span>
            <button
              type="button"
              onClick={() => setExpanded((prev) => !prev)}
              className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500 hover:text-blue-700 transition-colors cursor-pointer tabular-nums"
            >
              <span>
                {score > 0 ? `${model.toUpperCase()} ${formatScore(score)}` : 'IR breakdown'}
              </span>
              {(matched_terms?.length > 0 || hybrid_detail) &&
                (expanded ? (
                  <ChevronUp className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3 w-3" aria-hidden="true" />
                ))}
            </button>
          </>
        )}
      </div>

      {/* Optional On-Demand IR Term & Fusion Breakdown */}
      {expanded && ((matched_terms && matched_terms.length > 0) || hybrid_detail) && (
        <div className="mt-2.5 space-y-2.5 border-t border-slate-100 pt-2.5">
          {hybrid_detail && (
            <div className="flex flex-wrap gap-5 text-xs font-mono tabular-nums text-slate-600">
              <span>
                BM25: <strong className="text-slate-900">{hybrid_detail.bm25_score.toFixed(3)}</strong>{' '}
                (Rank {hybrid_detail.bm25_rank ? `#${hybrid_detail.bm25_rank}` : '—'})
              </span>
              <span>
                Semantic Cosine:{' '}
                <strong className="text-blue-700">{hybrid_detail.semantic_score.toFixed(4)}</strong> (Rank{' '}
                {hybrid_detail.semantic_rank ? `#${hybrid_detail.semantic_rank}` : '—'})
              </span>
              <span>
                Fusion: <strong className="uppercase">{hybrid_detail.fusion}</strong>
              </span>
            </div>
          )}

          {typeof pagerank_score === 'number' && (
            <div className="flex flex-wrap gap-5 text-xs font-mono tabular-nums text-slate-600">
              <span>
                Base ({model.toUpperCase()}):{' '}
                <strong className="text-slate-900">{(base_score ?? score).toFixed(4)}</strong>
              </span>
              <span>
                PageRank (Site Crawler):{' '}
                <strong className="text-amber-700">{pagerank_score.toFixed(6)}</strong>
              </span>
              <span>
                Combined: <strong className="text-slate-900">{score.toFixed(4)}</strong>
              </span>
            </div>
          )}

          {matched_terms && matched_terms.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-1 pr-3 font-medium">Stem</th>
                    <th className="py-1 pr-3 font-medium">Term</th>
                    <th className="py-1 pr-3 font-medium text-right">TF</th>
                    <th className="py-1 pr-3 font-medium text-right">DF</th>
                    <th className="py-1 pr-3 font-medium text-right">IDF</th>
                    <th className="py-1 pr-3 font-medium text-right">Score</th>
                    <th className="py-1 font-medium">Fields</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono tabular-nums text-slate-700">
                  {matched_terms.map((mt) => (
                    <tr key={mt.stem}>
                      <td className="py-1 pr-3 text-blue-700">
                        {mt.stem}
                        {mt.is_expanded ? ' (exp)' : ''}
                      </td>
                      <td className="py-1 pr-3 font-sans">{mt.term}</td>
                      <td className="py-1 pr-3 text-right">{mt.tf}</td>
                      <td className="py-1 pr-3 text-right">{mt.df}</td>
                      <td className="py-1 pr-3 text-right">{mt.idf.toFixed(4)}</td>
                      <td className="py-1 pr-3 text-right font-semibold text-slate-900">
                        {mt.contribution.toFixed(4)}
                      </td>
                      <td className="py-1 font-sans text-slate-500">{mt.fields.join(', ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

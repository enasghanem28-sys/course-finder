import { Camera, Search, Sparkles, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { fetchSuggestions } from '../api/client';
import type { SuggestResponse } from '../types/ir';

interface SearchBarProps {
  value: string;
  onChange: (val: string) => void;
  onSubmit: (query: string) => void;
  onOpenOcr?: () => void;
  onSuggestResult?: (res: SuggestResponse | null) => void;
  placeholder?: string;
  size?: 'lg' | 'md';
  showSubmitButton?: boolean;
  autoFocus?: boolean;
}

interface SuggestionItem {
  text: string;
  type: string;
  course_id?: string;
}

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function renderHighlightedSuggestion(text: string, query: string) {
  const tokens = Array.from(
    new Set(
      query
        .trim()
        .split(/\s+/)
        .map((t) => t.replace(/^[^\p{L}\p{N}+#]+|[^\p{L}\p{N}+#]+$/gu, ''))
        .filter((t) => t.length >= 2)
    )
  ).sort((a, b) => b.length - a.length);

  if (tokens.length === 0) return text;
  const pattern = new RegExp(`(${tokens.map(escapeRegExp).join('|')})`, 'gi');
  const parts = text.split(pattern);

  return parts.map((part, idx) => {
    const isMatch = tokens.some((tok) => tok.toLowerCase() === part.toLowerCase());
    if (isMatch) {
      return (
        <span key={idx} className="font-semibold text-slate-900">
          {part}
        </span>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function SearchBar({
  value,
  onChange,
  onSubmit,
  onOpenOcr,
  onSuggestResult,
  placeholder = 'Search CS courses, topics, skills, or natural-language questions...',
  size = 'md',
  showSubmitButton = true,
  autoFocus = false,
}: SearchBarProps) {
  const [suggestions, setSuggestions] = useState<SuggestionItem[]>([]);
  const [spellingSuggestion, setSpellingSuggestion] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const suppressNextFetchRef = useRef(false);

  useEffect(() => {
    if (suppressNextFetchRef.current) {
      suppressNextFetchRef.current = false;
      return;
    }

    const trimmed = value.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setSpellingSuggestion(null);
      setOpen(false);
      onSuggestResult?.(null);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const res = await fetchSuggestions(value, controller.signal);
        if (!controller.signal.aborted) {
          onSuggestResult?.(res);
          const hasCorrection =
            res.spelling?.has_correction &&
            res.spelling.corrected_query.toLowerCase() !== trimmed.toLowerCase();
          const alreadyHasCorrectionItem = res.suggestions.some(
            (s) =>
              s.type === 'Correction' ||
              (hasCorrection && s.text.toLowerCase() === res.spelling.corrected_query.toLowerCase())
          );
          setSpellingSuggestion(hasCorrection && !alreadyHasCorrectionItem ? res.spelling.corrected_query : null);
          setSuggestions(res.suggestions);
          setOpen(res.suggestions.length > 0 || Boolean(hasCorrection));
          setActiveIndex(-1);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return;
        }
        if (!controller.signal.aborted) {
          setSuggestions([]);
          setSpellingSuggestion(null);
          setOpen(false);
        }
      }
    }, 150);

    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [value, onSuggestResult]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const combinedItems: SuggestionItem[] = spellingSuggestion
    ? [{ text: spellingSuggestion, type: 'Correction' }, ...suggestions]
    : suggestions;

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setOpen(false);
    onSubmit(value);
  };

  const handleSelectSuggestion = (text: string) => {
    suppressNextFetchRef.current = true;
    onChange(text);
    setOpen(false);
    setActiveIndex(-1);
    onSubmit(text);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || combinedItems.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % combinedItems.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? combinedItems.length - 1 : prev - 1));
    } else if (e.key === 'Enter' && activeIndex >= 0) {
      e.preventDefault();
      handleSelectSuggestion(combinedItems[activeIndex].text);
    } else if (e.key === 'Escape') {
      setOpen(false);
      setActiveIndex(-1);
    }
  };

  const isLarge = size === 'lg';
  const listboxId = 'search-autocomplete-listbox';
  const dropdownOpen = open && combinedItems.length > 0;

  return (
    <div ref={containerRef} className="relative w-full">
      <form
        onSubmit={handleFormSubmit}
        className={`relative flex w-full items-center bg-white border border-slate-300 transition-shadow duration-150 focus-within:border-blue-600 focus-within:shadow-md hover:shadow-sm ${
          dropdownOpen
            ? 'rounded-t-2xl rounded-b-none border-b-slate-200 shadow-md'
            : 'rounded-full'
        }`}
      >
        <Search
          aria-hidden="true"
          className={`pointer-events-none shrink-0 text-slate-400 ${
            isLarge ? 'ml-5 h-5 w-5' : 'ml-4 h-4 w-4'
          }`}
        />

        <input
          type="text"
          role="combobox"
          autoFocus={autoFocus}
          aria-autocomplete="list"
          aria-expanded={dropdownOpen}
          aria-controls={listboxId}
          aria-activedescendant={
            activeIndex >= 0 ? `search-suggestion-${activeIndex}` : undefined
          }
          value={value}
          dir="auto"
          onChange={(e) => {
            suppressNextFetchRef.current = false;
            onChange(e.target.value);
          }}
          onFocus={() => {
            if (combinedItems.length > 0) setOpen(true);
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          aria-label="Search Computer Science courses"
          className={`min-w-0 flex-1 bg-transparent text-slate-900 placeholder:text-slate-400 focus:outline-none ${
            isLarge ? 'py-3.5 px-3.5 text-base' : 'py-2.5 px-3 text-sm'
          }`}
        />

        <div className={`flex items-center gap-1 shrink-0 ${showSubmitButton ? 'pr-1.5' : 'pr-3'}`}>
          {value && (
            <button
              type="button"
              onClick={() => {
                suppressNextFetchRef.current = false;
                onChange('');
                setSuggestions([]);
                setSpellingSuggestion(null);
                setOpen(false);
                onSuggestResult?.(null);
              }}
              aria-label="Clear search input"
              className="rounded-full p-2 text-slate-400 hover:bg-slate-100 hover:text-slate-700 transition-colors cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          )}

          {value && onOpenOcr && (
            <span className="h-5 w-px bg-slate-200 mx-0.5" aria-hidden="true" />
          )}

          {onOpenOcr && (
            <button
              type="button"
              onClick={onOpenOcr}
              title="Search by image (OCR)"
              aria-label="Upload image for OCR course search"
              className="rounded-full p-2 text-slate-500 hover:bg-blue-50 hover:text-blue-700 transition-colors cursor-pointer"
            >
              <Camera className="h-4 w-4" />
            </button>
          )}

          {showSubmitButton && (
            <button
              type="submit"
              aria-label="Search"
              className={`inline-flex items-center justify-center rounded-full bg-blue-700 font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 ${
                isLarge ? 'px-5 py-2 text-sm ml-1' : 'px-4 py-1.5 text-xs ml-1'
              }`}
            >
              Search
            </button>
          )}
        </div>
      </form>

      {dropdownOpen && (
        <ul
          id={listboxId}
          role="listbox"
          className="absolute left-0 right-0 z-50 max-h-80 overflow-y-auto rounded-b-2xl border border-t-0 border-slate-300 bg-white py-2 shadow-lg"
        >
          {combinedItems.map((item, idx) => {
            const isCorrection = item.type === 'Correction';
            return (
              <li key={`${item.type}-${item.text}-${idx}`}>
                <button
                  id={`search-suggestion-${idx}`}
                  type="button"
                  role="option"
                  aria-selected={idx === activeIndex}
                  onClick={() => handleSelectSuggestion(item.text)}
                  className={`flex w-full items-center justify-between gap-3 px-4 py-2 text-left text-sm transition-colors cursor-pointer ${
                    idx === activeIndex ? 'bg-slate-100 text-slate-900' : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="flex min-w-0 flex-1 items-center gap-3">
                    {isCorrection ? (
                      <Sparkles className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
                    ) : (
                      <Search className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
                    )}
                    <span className="min-w-0 flex-1 truncate leading-snug" dir="auto">
                      {isCorrection ? (
                        <span>
                          <span className="text-slate-500 mr-1.5">Did you mean:</span>
                          <span className="font-semibold text-blue-700">{item.text}</span>
                        </span>
                      ) : (
                        renderHighlightedSuggestion(item.text, value)
                      )}
                    </span>
                  </span>
                  <span className="text-xs text-slate-400 shrink-0">{item.type}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

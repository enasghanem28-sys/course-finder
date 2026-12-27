import { Menu, X } from 'lucide-react';
import { useState } from 'react';
import type { SearchTab } from '../types/ir';

export type AppRoute =
  | { page: 'home' }
  | { page: 'search'; query?: string; category?: string; model?: string; tab?: SearchTab }
  | { page: 'course'; courseId: string }
  | { page: 'crawler' }
  | { page: 'evaluation' }
  | { page: 'history' }
  | { page: 'link-analysis' }
  | { page: 'site-crawler' }
  | { page: 'about' };

interface HeaderProps {
  currentPage: AppRoute['page'];
  onNavigate: (path: string) => void;
}

const NAV_LINKS: Array<{ label: string; path: string; page: AppRoute['page'] }> = [
  { label: 'Home', path: '/', page: 'home' },
  { label: 'Search', path: '/search', page: 'search' },
  { label: 'Evaluation', path: '/evaluation', page: 'evaluation' },
  { label: 'Link Analysis', path: '/link-analysis', page: 'link-analysis' },
  { label: 'Site Crawler', path: '/site-crawler', page: 'site-crawler' },
  { label: 'History', path: '/history', page: 'history' },
  { label: 'About', path: '/about', page: 'about' },
];

export function Header({ currentPage, onNavigate }: HeaderProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLinkClick = (e: React.MouseEvent, path: string) => {
    e.preventDefault();
    setMobileOpen(false);
    onNavigate(path);
  };

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 lg:gap-8 px-4 py-3.5 sm:px-6 lg:px-8">
        {/* Zone 1: Brand Wordmark (single clean element) */}
        <a
          href="/"
          onClick={(e) => handleLinkClick(e, '/')}
          className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-600 rounded"
        >
          <svg
            aria-hidden="true"
            className="h-6 w-6 text-blue-700 shrink-0"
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
          <span>Course Finder</span>
        </a>

        {/* Zone 2: Primary Navigation Links */}
        <nav className="hidden lg:flex items-center gap-6 xl:gap-7" aria-label="Main navigation">
          {NAV_LINKS.map((item) => {
            const active = currentPage === item.page || (currentPage === 'course' && item.page === 'search');
            return (
              <a
                key={item.path}
                href={item.path}
                onClick={(e) => handleLinkClick(e, item.path)}
                className={`text-sm font-medium whitespace-nowrap shrink-0 py-1 border-b-2 transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-600 ${
                  active
                    ? 'border-blue-700 text-slate-900'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                {item.label}
              </a>
            );
          })}
        </nav>

        {/* Zone 3: Single Primary Action */}
        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate('/crawler')}
            className={`hidden sm:inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 cursor-pointer ${
              currentPage === 'crawler'
                ? 'bg-slate-900 text-white'
                : 'bg-blue-700 text-white hover:bg-blue-800'
            }`}
          >
            Web Crawler
          </button>

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="inline-flex lg:hidden items-center justify-center rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100 min-h-[40px] min-w-[40px]"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Navigation Drawer */}
      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-3 lg:hidden">
          <nav className="flex flex-col gap-1" aria-label="Mobile navigation">
            {[...NAV_LINKS, { label: 'Web Crawler', path: '/crawler', page: 'crawler' as const }].map((item) => {
              const active = currentPage === item.page;
              return (
                <a
                  key={item.path}
                  href={item.path}
                  onClick={(e) => handleLinkClick(e, item.path)}
                  className={`rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    active ? 'bg-blue-50 text-blue-700' : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {item.label}
                </a>
              );
            })}
          </nav>
        </div>
      )}
    </header>
  );
}

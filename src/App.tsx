import { useCallback, useEffect, useState } from 'react';
import { Footer } from './components/Footer';
import { Header, type AppRoute } from './components/Header';
import { AboutPage } from './pages/AboutPage';
import { CourseDetailPage } from './pages/CourseDetailPage';
import { CrawlerPage } from './pages/CrawlerPage';
import { EvaluationPage } from './pages/EvaluationPage';
import { HistoryPage } from './pages/HistoryPage';
import { HomePage } from './pages/HomePage';
import { LinkAnalysisPage } from './pages/LinkAnalysisPage';
import { SiteCrawlerPage } from './pages/SiteCrawlerPage';
import { SearchPage, type OcrContextState } from './pages/SearchPage';
import type { OcrSearchResponse, RankingModel, SearchTab } from './types/ir';

const VALID_TABS = new Set<SearchTab>(['all', 'courses', 'images', 'videos', 'news', 'books', 'web']);

function parseLocation(): AppRoute {
  const pathname = window.location.pathname.replace(/\/+$/, '') || '/';
  const params = new URLSearchParams(window.location.search);

  if (pathname === '/search') {
    const query = params.get('q') || '';
    const rawTab = (params.get('tab') || '').toLowerCase() as SearchTab;
    const tab: SearchTab = VALID_TABS.has(rawTab)
      ? rawTab
      : query.trim()
      ? 'all'
      : 'courses';
    return {
      page: 'search',
      query,
      category: params.get('category') || 'All',
      model: (params.get('model') as RankingModel) || 'hybrid',
      tab,
    };
  }
  if (pathname.startsWith('/courses/')) {
    const courseId = decodeURIComponent(pathname.slice('/courses/'.length));
    return { page: 'course', courseId };
  }
  if (pathname === '/crawler') return { page: 'crawler' };
  if (pathname === '/evaluation') return { page: 'evaluation' };
  if (pathname === '/history') return { page: 'history' };
  if (pathname === '/link-analysis') return { page: 'link-analysis' };
  if (pathname === '/site-crawler') return { page: 'site-crawler' };
  if (pathname === '/about') return { page: 'about' };
  return { page: 'home' };
}

export default function App() {
  const [route, setRoute] = useState<AppRoute>(() => parseLocation());
  const [pendingOcr, setPendingOcr] = useState<OcrContextState | null>(null);
  const [sourceFilterOverride, setSourceFilterOverride] = useState<string>('All');

  useEffect(() => {
    const onPopState = () => {
      setRoute(parseLocation());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigate = useCallback((path: string, replace = false) => {
    if (replace) {
      window.history.replaceState(null, '', path);
    } else {
      window.history.pushState(null, '', path);
      window.scrollTo({ top: 0, behavior: 'auto' });
    }
    setRoute(parseLocation());
  }, []);

  const goToSearch = useCallback(
    (
      query: string,
      category = 'All',
      model: RankingModel = 'hybrid',
      sourceOverride = 'All',
      tab?: SearchTab
    ) => {
      setPendingOcr(null);
      setSourceFilterOverride(sourceOverride);
      const params = new URLSearchParams();
      if (query.trim()) params.set('q', query.trim());
      if (category && category !== 'All') params.set('category', category);
      if (model && model !== 'hybrid') params.set('model', model);
      if (tab && tab !== 'all') params.set('tab', tab);
      const qs = params.toString();
      navigate(qs ? `/search?${qs}` : '/search');
    },
    [navigate]
  );

  const handleOcrFromHome = useCallback(
    (payload: {
      imageDataUrl: string;
      extractedText: string;
      confidence: number;
      ocrResponse: OcrSearchResponse;
      model: RankingModel;
    }) => {
      setPendingOcr({
        imageDataUrl: payload.imageDataUrl,
        extractedText: payload.extractedText,
        confidence: payload.confidence,
        ocrResponse: payload.ocrResponse,
      });
      setSourceFilterOverride('All');
      const params = new URLSearchParams();
      if (payload.extractedText.trim()) params.set('q', payload.extractedText.trim());
      if (payload.model !== 'hybrid') params.set('model', payload.model);
      const qs = params.toString();
      navigate(qs ? `/search?${qs}` : '/search');
    },
    [navigate]
  );

  const syncSearchUrl = useCallback(
    (query: string, category: string, model: RankingModel, tab?: SearchTab) => {
      const params = new URLSearchParams();
      if (query.trim()) params.set('q', query.trim());
      if (category && category !== 'All') params.set('category', category);
      if (model && model !== 'hybrid') params.set('model', model);
      if (tab && ((query.trim() && tab !== 'all') || (!query.trim() && tab !== 'courses'))) {
        params.set('tab', tab);
      }
      const qs = params.toString();
      const target = qs ? `/search?${qs}` : '/search';
      window.history.replaceState(null, '', target);
    },
    []
  );

  const goToCourse = useCallback(
    (courseId: string) => {
      navigate(`/courses/${encodeURIComponent(courseId)}`);
    },
    [navigate]
  );

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      <Header currentPage={route.page} onNavigate={(path) => navigate(path)} />

      <main className="flex-1">
        {route.page === 'home' && (
          <HomePage
            onSearch={(q, cat, m, tab) => goToSearch(q, cat || 'All', m || 'hybrid', 'All', tab)}
            onOcrSearchComplete={handleOcrFromHome}
            onViewCourse={goToCourse}
          />
        )}

        {route.page === 'search' && (
          <SearchPage
            initialQuery={route.query || ''}
            initialCategory={route.category || 'All'}
            initialModel={(route.model as RankingModel) || 'hybrid'}
            initialTab={route.tab}
            initialSourceType={sourceFilterOverride}
            initialOcrContext={pendingOcr}
            onClearInitialOcr={() => setPendingOcr(null)}
            onViewCourse={goToCourse}
            onUrlSync={syncSearchUrl}
          />
        )}

        {route.page === 'course' && (
          <CourseDetailPage
            courseId={route.courseId}
            onBack={() => {
              if (window.history.length > 1) {
                window.history.back();
              } else {
                navigate('/search');
              }
            }}
            onViewCourse={goToCourse}
            onSearchCategory={(cat) => goToSearch('', cat, 'hybrid')}
          />
        )}

        {route.page === 'crawler' && (
          <CrawlerPage
            onViewCourse={goToCourse}
            onSearchCrawled={() => goToSearch('', 'All', 'hybrid', 'crawled')}
          />
        )}

        {route.page === 'evaluation' && (
          <EvaluationPage
            onViewCourse={goToCourse}
            onRunQuery={(q, m) => goToSearch(q, 'All', m)}
          />
        )}

        {route.page === 'history' && (
          <HistoryPage onRerunSearch={(q, cat, m) => goToSearch(q, cat || 'All', m || 'hybrid')} />
        )}

        {route.page === 'link-analysis' && <LinkAnalysisPage onViewCourse={goToCourse} />}

        {route.page === 'site-crawler' && <SiteCrawlerPage />}

        {route.page === 'about' && <AboutPage onViewCourse={goToCourse} />}
      </main>

      <Footer onNavigate={(path) => navigate(path)} />
    </div>
  );
}

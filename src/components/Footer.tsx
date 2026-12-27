interface FooterProps {
  onNavigate: (path: string) => void;
}

export function Footer({ onNavigate }: FooterProps) {
  const go = (e: React.MouseEvent, path: string) => {
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <footer className="border-t border-slate-200 bg-slate-50/70">
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <div className="space-y-1.5">
            <p className="text-sm font-semibold text-slate-900">
              Course Finder 2.0 — Information Retrieval Search Engine
            </p>
            <p className="text-xs text-slate-500 max-w-xl">
              Powered by a Python positional inverted index, Porter stemmer & lemmatizer, BM25, TF-IDF Cosine Similarity,
              Sentence Transformer semantic search, Hybrid RRF, Tesseract OCR, and multi-platform educational web crawling.
            </p>
          </div>

          <nav className="flex flex-wrap items-center gap-6 text-sm text-slate-600" aria-label="Footer navigation">
            <a href="/" onClick={(e) => go(e, '/')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Home
            </a>
            <a href="/search" onClick={(e) => go(e, '/search')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Search
            </a>
            <a href="/crawler" onClick={(e) => go(e, '/crawler')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Web Crawler
            </a>
            <a href="/evaluation" onClick={(e) => go(e, '/evaluation')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Evaluation
            </a>
            <a href="/link-analysis" onClick={(e) => go(e, '/link-analysis')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Link Analysis
            </a>
            <a href="/site-crawler" onClick={(e) => go(e, '/site-crawler')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              Site Crawler
            </a>
            <a href="/history" onClick={(e) => go(e, '/history')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              History
            </a>
            <a href="/about" onClick={(e) => go(e, '/about')} className="hover:text-slate-900 transition-colors whitespace-nowrap">
              About & IR Architecture
            </a>
          </nav>
        </div>
      </div>
    </footer>
  );
}

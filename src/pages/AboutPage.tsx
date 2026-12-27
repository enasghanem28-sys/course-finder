import { Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { fetchIndexStats } from '../api/client';
import type { IndexStatsResponse } from '../types/ir';

interface AboutPageProps {
  onViewCourse: (courseId: string) => void;
}

const IR_CONCEPTS_MAPPING = [
  { concept: 'Web Crawling', implementation: 'ir_engine/crawler.py → CourseWebCrawler', details: 'Robots.txt-compliant multi-platform crawler over Coursera, Udacity, edX, MIT OCW, Stanford SEE, and Harvard PLL with SHA-256 hash change tracking and SQLite audit logs.' },
  { concept: 'SQLite Persistence', implementation: 'ir_engine/database.py → DatabaseManager', details: 'Stores complete original_html, original_content, ordered content_blocks, canonical URLs, nullable verified metadata, separate search_content, and 384-d embeddings.' },
  { concept: 'Multilingual Preprocessing', implementation: 'ir_engine/preprocessing.py → CSLemmatizer & Arabic Normalizer', details: 'Preserves original text untouched while normalizing English & Arabic (Alef/Teh Marbuta/diacritics), removing bilingual stop words, lemmatizing, and stemming for search.' },
  { concept: 'Positional Inverted Index', implementation: 'ir_engine/inverted_index.py → InvertedIndex', details: 'Maps English and Arabic stems to PostingEntry records storing field-weighted TF, positional offsets for exact "phrase" matching, and versioned disk caching.' },
  { concept: 'Query Expansion & Spelling', implementation: 'ir_engine/query_processor.py → QueryProcessor', details: 'Boolean AST parser (AND/OR/NOT), quoted exact-phrase extraction, script-safe Damerau-Levenshtein spelling correction, CS synonym expansion, and PMI co-occurrence.' },
  { concept: 'Okapi BM25', implementation: 'ir_engine/retrieval.py → _retrieve_lexical(model="bm25")', details: 'Probabilistic ranking with Robertson-Sparck Jones IDF, title-match boost, term saturation k1=1.5, and document length normalization b=0.75.' },
  { concept: 'TF-IDF & Cosine Similarity', implementation: 'ir_engine/retrieval.py (cosine / vsm / tfidf)', details: 'Exact L2-normalized vector cosine similarity, pivoted length VSM, and classic weighted TF-IDF.' },
  { concept: 'Semantic Search', implementation: 'server.ts + ir_engine/retrieval.py (_retrieve_semantic)', details: '384-dimensional Xenova/all-MiniLM-L6-v2 Sentence Transformer embeddings enabling conceptual matching beyond exact keywords.' },
  { concept: 'Hybrid Search (RRF & Linear)', implementation: 'ir_engine/retrieval.py (model="hybrid")', details: 'Fuses BM25 lexical ranks and Sentence Transformer semantic similarity via Reciprocal Rank Fusion (k=60) or Min-Max Linear Fusion.' },
  { concept: 'Multilingual OCR Retrieval', implementation: 'server.ts (/api/ocr-extract, /api/ocr-search) + OcrSearchModal.tsx', details: 'Extracts English and Arabic text from uploaded images via Tesseract.js (eng+ara), lets users review and edit the text, and searches the IR pipeline.' },
  { concept: 'Evaluation & Analytics', implementation: 'ir_engine/evaluation.py + /api/analytics', details: 'Measures Precision@K, Recall@K, F1, MAP, MRR, nDCG@K, and latency across 8 models alongside real-time SQLite corpus and crawler analytics.' },
];

export function AboutPage({ onViewCourse }: AboutPageProps) {
  const [inspectInput, setInspectInput] = useState('algorithms');
  const [indexData, setIndexData] = useState<IndexStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const loadTerm = (term: string) => {
    setLoading(true);
    fetchIndexStats(term)
      .then((res) => {
        setIndexData(res);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => {
    loadTerm('algorithms');
  }, []);

  const handleInspectSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadTerm(inspectInput);
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8 space-y-12">
      {/* Intro */}
      <section className="max-w-3xl space-y-3">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Course Finder 2.0 — IR System Architecture
        </h1>
        <p className="text-base text-slate-600 leading-relaxed">
          Course Finder 2.0 implements the complete Information Retrieval pipeline from polite web crawling and
          positional inverted indexing to Okapi BM25, Sentence Transformer semantic embeddings, Hybrid Reciprocal
          Rank Fusion, Tesseract OCR image search, and TREC-style benchmark evaluation.
        </p>
      </section>

      {/* Live Inverted Index, Lemmatizer & Porter Stemmer Explorer */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 space-y-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Live Positional Inverted Index & Stemmer Explorer
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Test any word to inspect normalization, lemmatization, Porter stemming, BM25 IDF, and positional postings.
            </p>
          </div>

          <form onSubmit={handleInspectSubmit} className="flex items-center gap-2">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                value={inspectInput}
                onChange={(e) => setInspectInput(e.target.value)}
                placeholder="Inspect a term (e.g. matrices)..."
                aria-label="Inspect term in inverted index"
                className="rounded-lg border border-slate-300 bg-white pl-9 pr-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 transition-colors whitespace-nowrap cursor-pointer"
            >
              Inspect Term
            </button>
          </form>
        </div>

        {indexData?.stats && (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 font-mono tabular-nums">
            <div className="rounded-lg bg-slate-50 p-3.5 border border-slate-100">
              <div className="font-sans text-xs text-slate-500">Documents Indexed</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{indexData.stats.total_documents}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5 border border-slate-100">
              <div className="font-sans text-xs text-slate-500">Stemmed Vocabulary</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{indexData.stats.vocabulary_size}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5 border border-slate-100">
              <div className="font-sans text-xs text-slate-500">Total Postings</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{indexData.stats.total_postings}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5 border border-slate-100">
              <div className="font-sans text-xs text-slate-500">Avg Doc Length (stems)</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{indexData.stats.avg_document_length}</div>
            </div>
          </div>
        )}

        {!loading && indexData?.term_inspection && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 pt-2 border-t border-slate-100">
            <div className="lg:col-span-5 space-y-3 text-xs">
              <h3 className="text-sm font-semibold text-slate-900">Term Preprocessing Output</h3>
              <dl className="space-y-2 rounded-lg border border-slate-200 p-4">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Raw Input</dt>
                  <dd className="font-mono text-slate-900">{indexData.trace?.raw}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Normalized</dt>
                  <dd className="font-mono text-slate-900">{indexData.trace?.normalized || '—'}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Lemmatized</dt>
                  <dd className="font-mono font-semibold text-emerald-700">
                    {indexData.trace?.lemmatized_tokens?.join(', ') || '—'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Porter Stem</dt>
                  <dd className="font-mono font-semibold text-blue-700">{indexData.term_inspection.stem || '—'}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Document Frequency (df)</dt>
                  <dd className="font-mono text-slate-900 tabular-nums">{indexData.term_inspection.df}</dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">Smoothed IDF / BM25 IDF</dt>
                  <dd className="font-mono text-slate-900 tabular-nums">
                    {indexData.term_inspection.idf.toFixed(4)} / {(indexData.term_inspection.bm25_idf ?? 0).toFixed(4)}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="lg:col-span-7 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">
                Positional Inverted Index Postings ({indexData.term_inspection.postings.length} courses)
              </h3>
              {indexData.term_inspection.postings.length === 0 ? (
                <p className="text-xs text-slate-500">No postings found for this stem in the corpus.</p>
              ) : (
                <div className="max-h-60 overflow-y-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="px-3 py-2 font-medium">Course ID</th>
                        <th className="px-3 py-2 font-medium text-right">Raw TF</th>
                        <th className="px-3 py-2 font-medium text-right">Weighted TF</th>
                        <th className="px-3 py-2 font-medium">Fields & Positions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                      {indexData.term_inspection.postings.map((p) => (
                        <tr key={p.doc_id} className="hover:bg-slate-50">
                          <td className="px-3 py-2">
                            <button
                              type="button"
                              onClick={() => onViewCourse(p.doc_id)}
                              className="text-blue-700 hover:underline cursor-pointer"
                            >
                              {p.doc_id}
                            </button>
                          </td>
                          <td className="px-3 py-2 text-right">{p.raw_tf}</td>
                          <td className="px-3 py-2 text-right">{p.weighted_tf}</td>
                          <td className="px-3 py-2 font-sans text-slate-600">
                            {p.fields
                              .map((f) =>
                                p.positions?.[f] ? `${f}@[${p.positions[f].slice(0, 3).join(',')}]` : f
                              )
                              .join(', ')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {/* Academic Concept-to-Code Mapping */}
      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-lg font-semibold text-slate-900">
            Academic Information Retrieval Implementation Map
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Direct mapping between classical and neural Information Retrieval modules in Course Finder 2.0.
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold text-slate-600">
                <th className="px-6 py-3">IR Concept</th>
                <th className="px-4 py-3">Source Module & Function</th>
                <th className="px-6 py-3">Algorithmic Implementation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs sm:text-sm">
              {IR_CONCEPTS_MAPPING.map((row) => (
                <tr key={row.concept} className="hover:bg-slate-50/70">
                  <td className="px-6 py-3 font-semibold text-slate-900 whitespace-nowrap">{row.concept}</td>
                  <td className="px-4 py-3 font-mono text-xs text-blue-700 whitespace-nowrap">{row.implementation}</td>
                  <td className="px-6 py-3 text-slate-600 leading-relaxed">{row.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

# Course Finder 2.0 — Advanced Information Retrieval Search Engine

**Course Finder 2.0** is a full-stack academic Information Retrieval (IR) search engine for discovering Computer Science courses across university open courseware platforms (`ocw.mit.edu`, `see.stanford.edu`, `pll.harvard.edu`) and a structured 12-specialization benchmark catalog.

It combines classical IR algorithms in Python (**Web Crawling**, **CS Lemmatization & Porter Stemming**, **Positional Inverted Indexing**, **Boolean Retrieval**, **TF-IDF**, **Vector Space Model**, **Cosine Similarity**, **Okapi BM25**) with **Sentence Transformer Semantic Search** (`Xenova/all-MiniLM-L6-v2`, 384-d embeddings), **Hybrid Search** (Reciprocal Rank Fusion & Linear Fusion), **Tesseract OCR Image Search**, **Multi-Signal Course Recommendations**, and **IR Evaluation** (**Precision@K, Recall@K, F1, MAP, MRR, nDCG@10, Response Time**).

---

## Project Architecture

```text
course-finder/
├── data/
│   ├── courses.db                  # SQLite database (courses, processed_text, 384-d embeddings, crawl logs)
│   ├── courses.json                # 120 structured CS courses across 12 specializations
│   ├── courses.csv                 # CSV mirror of the benchmark course catalog
│   ├── crawled_courses.json        # Snapshot of live-crawled MIT OCW, Stanford SEE, and Harvard PLL courses
│   ├── inverted_index.pkl          # SHA-256-verified serialized positional inverted index
│   └── relevance_judgments.json    # 15 expert-annotated benchmark queries for evaluation
├── ir_engine/                      # Python Information Retrieval Engine (stdlib + sqlite3)
│   ├── __init__.py
│   ├── database.py                 # Thread-safe SQLite manager with parameterized queries
│   ├── crawler.py                  # Polite robots.txt-compliant crawler with domain allowlist & deduplication
│   ├── dataset.py                  # SQLite-backed dataset loader, facet aggregation, catalog reload
│   ├── preprocessing.py            # Normalization, tokenization, stop words, CSLemmatizer, PorterStemmer
│   ├── inverted_index.py           # Positional field-weighted inverted index, BM25 IDF, disk persistence
│   ├── query_processor.py          # Boolean AST, Damerau-Levenshtein spelling, CS synonym+PMI expansion, autocomplete
│   ├── retrieval.py                # Hybrid (RRF/Linear), Semantic (MiniLM/LSA fallback), BM25, Cosine, VSM, TF-IDF, Boolean
│   ├── ranking.py                  # Unified ranking, multi-facet filtering, pagination, score explainability
│   ├── evaluation.py               # Precision@5/10, Recall@10, F1, MAP, MRR, nDCG@10, Latency (ms)
│   └── server.py                   # Python ThreadingHTTPServer JSON API (127.0.0.1:5055)
├── tests/
│   └── test_ir_engine.py           # Automated unittest suite covering all IR modules
├── server.ts                       # Node.js Express gateway: Tesseract OCR, MiniLM embeddings, Python process supervisor
├── requirements.txt                # Python stdlib baseline + optional standalone pure-Python packages
└── src/                            # React + TypeScript + Tailwind CSS frontend
    ├── api/client.ts
    ├── components/                 # Header, Footer, SearchBar, CourseCard, OcrSearchModal
    ├── pages/                      # HomePage, SearchPage, CourseDetailPage, CrawlerPage, EvaluationPage, HistoryPage, AboutPage
    └── types/ir.ts
```

---

## Information Retrieval Pipeline & Algorithms

| Concept | Module | Implementation Summary |
| :--- | :--- | :--- |
| **Web Crawling** | `ir_engine/crawler.py` | Polite `robots.txt`-compliant crawler over an allowlist of `ocw.mit.edu` (sitemap + JSON), `see.stanford.edu` (RFC 9309 404 handling + HTML parsing), and `pll.harvard.edu` (paginated `?page=N` + JSON-LD), with URL and `(title, provider)` deduplication and SQLite crawl logging. |
| **Text Processing** | `ir_engine/preprocessing.py` | Case folding, NFKD ASCII normalization, CS token standardization (`C++` → `cpp`, `Node.js` → `nodejs`), tokenization, stop-word removal, `CSLemmatizer`, and `PorterStemmer`. Original text and `processed_text` are persisted separately in SQLite. |
| **Positional Inverted Index** | `ir_engine/inverted_index.py` | Stores raw TF, field-weighted TF (`title` × 3.0, `topics` × 2.2, `skills` × 2.0, `category` × 1.6, `description` × 1.0), per-field token positions, smoothed IDF, BM25 IDF, document L2 norms, and co-occurrence counts with SHA-256-verified pickle persistence. |
| **Query Processing** | `ir_engine/query_processor.py` | Recursive-descent Boolean AST (`AND`, `OR`, `NOT`, parentheses), Damerau-Levenshtein spelling correction ("Did you mean?" with Accept/Ignore), conservative CS synonym/acronym + high-PMI query expansion, and prefix/substring autocomplete. |
| **Retrieval Models** | `ir_engine/retrieval.py` | Compares **Hybrid (RRF k=60 & Linear Fusion)**, **Semantic Search** (`Xenova/all-MiniLM-L6-v2` 384-d cosine similarity with pure-Python LSA fallback), **Okapi BM25** ($k_1=1.5, b=0.75$), **TF-IDF Cosine**, **VSM** (Singhal pivoted norm), **TF-IDF**, and **Boolean**. |
| **Recommendations** | `ir_engine/retrieval.py` | Multi-signal course similarity combining dense semantic cosine similarity, lexical TF-IDF cosine, shared skills, shared topics, and category match. |
| **OCR Image Search** | `server.ts`, `OcrSearchModal.tsx` | Accepts PNG/JPEG/WEBP uploads (up to 6 MB), extracts text via **Tesseract.js**, preprocesses and runs the full hybrid IR pipeline, displays the uploaded image + extracted text, and highlights matched terms. |
| **Evaluation** | `ir_engine/evaluation.py` | Evaluates all 8 retrieval configurations across 15 benchmark queries in `data/relevance_judgments.json` using **Precision@5**, **Precision@10**, **Recall@10**, **F1**, **MAP**, **MRR**, **nDCG@10**, and **Mean Response Time (ms)**. |

---

## Measured Evaluation Results (149 Courses, K = 10, 15 Queries)

Measured directly against `data/courses.db` (120 benchmark courses + 29 crawled MIT OCW / Stanford SEE / Harvard PLL courses) with `Xenova/all-MiniLM-L6-v2` 384-d embeddings loaded:

| Model | MAP | MRR | nDCG@10 | P@5 | P@10 | Recall@10 | F1 | Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hybrid (Linear Fusion)** | **0.7820** | **1.0000** | **0.8571** | **0.6800** | 0.4533 | 0.8772 | 0.5925 | 5.42 ms |
| **Hybrid (RRF k=60)** | 0.7541 | 0.9667 | 0.8439 | 0.6533 | **0.4600** | **0.8850** | **0.6002** | 5.32 ms |
| **Semantic (MiniLM-L6-v2)** | 0.7495 | **1.0000** | 0.8356 | 0.6400 | 0.4467 | 0.8621 | 0.5835 | 5.31 ms |
| **VSM (Sublinear Pivoted)** | 0.7121 | 0.9667 | 0.7749 | 0.6133 | 0.3933 | 0.7533 | 0.5126 | 1.94 ms |
| **BM25 (k1=1.5, b=0.75)** | 0.7045 | 0.9333 | 0.7642 | 0.6267 | 0.3933 | 0.7533 | 0.5126 | 1.85 ms |
| **TF-IDF Cosine** | 0.6625 | 0.8889 | 0.7362 | 0.5867 | 0.3933 | 0.7500 | 0.5119 | 1.79 ms |
| **TF-IDF** | 0.6337 | 0.9667 | 0.7299 | 0.5333 | 0.3800 | 0.7305 | 0.4958 | 1.81 ms |
| **Boolean** | 0.1103 | 0.4222 | 0.1752 | 0.4333 | 0.4333 | 0.1200 | 0.1822 | **1.57 ms** |

---

## Local Installation & Execution

### Prerequisites
- **Python 3.11+** (standard library only; see `requirements.txt`)
- **Node.js 20+** and **npm**

### Setup & Run

1. Install Node.js dependencies (`tesseract.js`, `@huggingface/transformers`, Express, React, Vite):
   ```bash
   npm install
   ```

2. Run Python IR Engine unit tests (11/11 tests):
   ```bash
   python3 -m unittest discover -s tests -v
   ```

3. Start the full-stack application (Express automatically launches the Python IR engine on `127.0.0.1:5055`, syncs Sentence Transformer embeddings into SQLite, and serves the app on port `3000`):
   ```bash
   npm run dev
   ```
   Open [http://localhost:3000](http://localhost:3000) in your browser.

4. Production build & run:
   ```bash
   npm run build
   NODE_ENV=production npm start
   ```

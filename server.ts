import express from 'express';
import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer as createViteServer } from 'vite';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const IR_HOST = process.env.IR_HOST || '127.0.0.1';
const IR_PORT = Number(process.env.IR_PORT || 5055);
const IR_BASE_URL = `http://${IR_HOST}:${IR_PORT}`;
const HISTORY_FILE = path.join(__dirname, 'data', 'search_history.json');
const EMBEDDING_MODEL = 'Xenova/all-MiniLM-L6-v2';

interface SearchHistoryEntry {
  id: string;
  query: string;
  correctedQuery?: string;
  model: string;
  filters: Record<string, string>;
  totalMatches: number;
  topScore: number;
  searchType?: 'text' | 'ocr';
  timestamp: string;
}

function normalizeHistoryEntry(raw: unknown): SearchHistoryEntry | null {
  if (!raw || typeof raw !== 'object') return null;
  const item = raw as Partial<SearchHistoryEntry>;
  if (typeof item.query !== 'string' || !item.query.trim()) return null;
  const topScore = typeof item.topScore === 'number' && Number.isFinite(item.topScore) ? item.topScore : 0;
  const totalMatches =
    typeof item.totalMatches === 'number' && Number.isFinite(item.totalMatches) ? Math.max(0, Math.trunc(item.totalMatches)) : 0;
  const filters =
    item.filters && typeof item.filters === 'object' && !Array.isArray(item.filters)
      ? (item.filters as Record<string, string>)
      : {};
  const timestamp =
    typeof item.timestamp === 'string' && !Number.isNaN(Date.parse(item.timestamp))
      ? item.timestamp
      : new Date().toISOString();
  const id =
    typeof item.id === 'string' && item.id.trim()
      ? item.id.trim()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

  return {
    id,
    query: item.query.trim(),
    ...(typeof item.correctedQuery === 'string' && item.correctedQuery.trim()
      ? { correctedQuery: item.correctedQuery.trim() }
      : {}),
    model: typeof item.model === 'string' && item.model.trim() ? item.model.trim() : 'hybrid',
    filters,
    totalMatches,
    topScore,
    searchType: item.searchType === 'ocr' ? 'ocr' : 'text',
    timestamp,
  };
}

function readHistory(): SearchHistoryEntry[] {
  try {
    if (!fs.existsSync(HISTORY_FILE)) {
      return [];
    }
    const raw = fs.readFileSync(HISTORY_FILE, 'utf-8').replace(/^\uFEFF/, '').trim();
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .map(normalizeHistoryEntry)
      .filter((entry): entry is SearchHistoryEntry => entry !== null);
  } catch (err) {
    console.warn('[history] Invalid search_history.json detected; returning empty list:', err);
    return [];
  }
}

function writeHistory(entries: SearchHistoryEntry[]): void {
  fs.mkdirSync(path.dirname(HISTORY_FILE), { recursive: true });
  const serialized = `${JSON.stringify(entries.slice(0, 100), null, 2)}\n`;
  const tmpFile = `${HISTORY_FILE}.tmp`;
  try {
    fs.writeFileSync(tmpFile, serialized, 'utf-8');
    fs.renameSync(tmpFile, HISTORY_FILE);
  } catch (err) {
    try {
      if (fs.existsSync(tmpFile)) {
        fs.unlinkSync(tmpFile);
      }
    } catch {
      // ignore cleanup errors
    }
    throw err;
  }
}

function recordSearchHistory(
  queryText: string,
  model: string,
  filters: Record<string, string>,
  payload: {
    model?: string;
    total_matches?: number;
    results?: Array<{ score: number }>;
    spelling?: { has_correction?: boolean; corrected_query?: string };
  },
  searchType: 'text' | 'ocr' = 'text'
): void {
  const clean = queryText.trim();
  if (!clean) return;
  const history = readHistory();
  const rawTopScore = payload.results && payload.results.length > 0 ? payload.results[0].score : 0;
  const topScore = typeof rawTopScore === 'number' && Number.isFinite(rawTopScore) ? rawTopScore : 0;
  const totalMatches =
    typeof payload.total_matches === 'number' && Number.isFinite(payload.total_matches)
      ? Math.max(0, Math.trunc(payload.total_matches))
      : 0;
  const entry: SearchHistoryEntry = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    query: clean,
    ...(payload.spelling?.has_correction && payload.spelling.corrected_query
      ? { correctedQuery: payload.spelling.corrected_query }
      : {}),
    model: payload.model || model,
    filters,
    totalMatches,
    topScore,
    searchType,
    timestamp: new Date().toISOString(),
  };
  const isDup =
    history.length > 0 &&
    history[0].query.toLowerCase() === entry.query.toLowerCase() &&
    history[0].model === entry.model &&
    JSON.stringify(history[0].filters) === JSON.stringify(entry.filters);
  if (!isDup) {
    writeHistory([entry, ...history]);
  }
}

// ---------------------------------------------------------------------------
// Sentence Transformer Embeddings (Xenova/all-MiniLM-L6-v2 via ONNX Runtime)
// ---------------------------------------------------------------------------
type FeatureExtractor = (
  text: string,
  options: { pooling: 'mean'; normalize: boolean }
) => Promise<{ data: Float32Array | number[] }>;

let embedderPromise: Promise<FeatureExtractor | null> | null = null;
let syncInProgress = false;

async function getEmbedder(): Promise<FeatureExtractor | null> {
  if (!embedderPromise) {
    embedderPromise = (async () => {
      try {
        const { pipeline } = await import('@huggingface/transformers');
        const extractor = await pipeline('feature-extraction', EMBEDDING_MODEL, {
          dtype: 'q8',
        });
        console.log(`[embeddings] Loaded ${EMBEDDING_MODEL} (384-d)`);
        return extractor as unknown as FeatureExtractor;
      } catch (err) {
        console.warn('[embeddings] Sentence Transformer unavailable, using Python LSA fallback:', err);
        return null;
      }
    })();
  }
  return embedderPromise;
}

const embeddingCache = new Map<string, number[]>();

async function computeEmbedding(text: string): Promise<number[] | null> {
  const clean = text.trim();
  if (!clean) return null;
  const cacheKey = clean.toLowerCase();
  const cached = embeddingCache.get(cacheKey);
  if (cached) {
    embeddingCache.delete(cacheKey);
    embeddingCache.set(cacheKey, cached);
    return cached;
  }
  const extractor = await getEmbedder();
  if (!extractor) return null;
  const out = await extractor(clean, { pooling: 'mean', normalize: true });
  const vec = Array.from(out.data, (v) => Number(v.toFixed(6)));
  embeddingCache.set(cacheKey, vec);
  if (embeddingCache.size > 120) {
    const oldest = embeddingCache.keys().next().value;
    if (oldest) embeddingCache.delete(oldest);
  }
  return vec;
}

async function syncMissingEmbeddings(): Promise<void> {
  if (syncInProgress) return;
  syncInProgress = true;
  try {
    const extractor = await getEmbedder();
    if (!extractor) return;

    const pendingRes = await fetch(
      `${IR_BASE_URL}/api/embeddings/pending?model_name=${encodeURIComponent(EMBEDDING_MODEL)}`
    );
    if (!pendingRes.ok) return;
    const pending = (await pendingRes.json()) as {
      pending_courses: Array<{ course_id: string; text: string }>;
      pending_queries: string[];
    };

    if (pending.pending_courses.length === 0 && pending.pending_queries.length === 0) {
      return;
    }

    const courseVecs: Array<{ course_id: string; vector: number[] }> = [];
    for (const c of pending.pending_courses) {
      const out = await extractor(c.text, { pooling: 'mean', normalize: true });
      courseVecs.push({
        course_id: c.course_id,
        vector: Array.from(out.data, (v) => Number(v.toFixed(6))),
      });
    }

    const queryVecs: Array<{ query: string; vector: number[] }> = [];
    for (const q of pending.pending_queries) {
      const out = await extractor(q, { pooling: 'mean', normalize: true });
      queryVecs.push({
        query: q,
        vector: Array.from(out.data, (v) => Number(v.toFixed(6))),
      });
    }

    await fetch(`${IR_BASE_URL}/api/embeddings/sync`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model_name: EMBEDDING_MODEL,
        courses: courseVecs,
        queries: queryVecs,
      }),
    });
    console.log(
      `[embeddings] Synced ${courseVecs.length} course vectors & ${queryVecs.length} query vectors`
    );
  } catch (err) {
    console.warn('[embeddings] Sync warning:', err);
  } finally {
    syncInProgress = false;
  }
}

// ---------------------------------------------------------------------------
// Tesseract.js OCR Engine (serialized worker queue)
// ---------------------------------------------------------------------------
let ocrQueue: Promise<unknown> = Promise.resolve();

function hasValidImageMagic(buf: Buffer): boolean {
  if (buf.length < 12) return false;
  const isPng =
    buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47 &&
    buf[4] === 0x0d && buf[5] === 0x0a && buf[6] === 0x1a && buf[7] === 0x0a;
  const isJpeg = buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
  const isWebp =
    buf.subarray(0, 4).toString('ascii') === 'RIFF' &&
    buf.subarray(8, 12).toString('ascii') === 'WEBP';
  return isPng || isJpeg || isWebp;
}

async function runOcrOnBuffer(imageBuffer: Buffer): Promise<{ text: string; confidence: number; languages: string }> {
  if (!hasValidImageMagic(imageBuffer)) {
    throw new Error('Invalid or corrupted image data.');
  }

  const run = async () => {
    const { createWorker } = await import('tesseract.js');
    let languages = 'eng+ara';
    let workerError: Error | null = null;
    const workerOpts = {
      errorHandler: (err: unknown) => {
        workerError = err instanceof Error ? err : new Error(String(err));
      },
    };
    let worker;
    try {
      worker = await createWorker(['eng', 'ara'], 1, workerOpts);
    } catch {
      languages = 'eng';
      worker = await createWorker('eng', 1, workerOpts);
    }
    try {
      const result = await Promise.race([
        worker.recognize(imageBuffer),
        new Promise<never>((_, reject) =>
          setTimeout(() => reject(new Error('OCR recognition timed out')), 25000)
        ),
      ]);
      if (workerError) {
        throw workerError;
      }
      // Preserve line & word order cleanly without dropping Arabic or Unicode characters
      const rawText = (result.data?.text || '')
        .split(/\r?\n/)
        .map((line) => line.replace(/[ \t]+/g, ' ').trim())
        .filter(Boolean)
        .join(' ');
      const confidence = Number(result.data?.confidence || 0);
      return { text: rawText, confidence: Math.round(confidence * 10) / 10, languages };
    } finally {
      await worker.terminate().catch(() => undefined);
    }
  };
  const next = ocrQueue.then(run, run);
  ocrQueue = next.catch(() => undefined);
  return next;
}

// ---------------------------------------------------------------------------
// Python IR Process Supervisor
// ---------------------------------------------------------------------------
let pythonProcess: ChildProcess | null = null;

async function isPythonHealthy(): Promise<boolean> {
  try {
    const res = await fetch(`${IR_BASE_URL}/health`, { signal: AbortSignal.timeout(2500) });
    return res.ok;
  } catch {
    return false;
  }
}

async function ensurePythonEngine(): Promise<void> {
  if (await isPythonHealthy()) {
    return;
  }

  pythonProcess = spawn('python3', ['-m', 'ir_engine.server'], {
    cwd: __dirname,
    env: {
      ...process.env,
      IR_HOST,
      IR_PORT: String(IR_PORT),
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  pythonProcess.stdout?.on('data', (chunk) => {
    process.stdout.write(`[python-ir] ${chunk}`);
  });
  pythonProcess.stderr?.on('data', (chunk) => {
    process.stderr.write(`[python-ir] ${chunk}`);
  });
  pythonProcess.on('exit', (code) => {
    console.error(`[python-ir] exited with code ${code}`);
    pythonProcess = null;
  });

  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    if (await isPythonHealthy()) {
      return;
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error('Python IR engine failed to start within timeout');
}

async function proxyToIR(
  reqPath: string,
  queryString = '',
  init?: RequestInit
): Promise<{ status: number; data: unknown }> {
  if (!(await isPythonHealthy())) {
    await ensurePythonEngine();
  }
  const url = `${IR_BASE_URL}${reqPath}${queryString ? `?${queryString}` : ''}`;
  const response = await fetch(url, init);
  const data = await response.json();
  return { status: response.status, data };
}

async function startServer() {
  await ensurePythonEngine();
  // Warm up Sentence Transformer embeddings in background without blocking boot
  void syncMissingEmbeddings();

  const app = express();
  app.use(express.json({ limit: '8mb' }));

  app.get('/api/health', async (_req, res) => {
    try {
      const { status, data } = await proxyToIR('/health');
      res.status(status).json(data);
    } catch (err) {
      res.status(503).json({ status: 'error', message: String(err) });
    }
  });

  app.get('/api/home', async (_req, res) => {
    try {
      const { status, data } = await proxyToIR('/api/home');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/courses', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/courses', qs);
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/courses/:id', async (req, res) => {
    try {
      const courseId = encodeURIComponent(req.params.id);
      const { status, data } = await proxyToIR(`/api/courses/${courseId}`);
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.post('/api/courses/:id/extract-content', async (req, res) => {
    try {
      const rawId = String(req.params.id || '').trim();
      if (!rawId || rawId.length > 160) {
        res.status(400).json({ error: 'Invalid course ID' });
        return;
      }
      const courseId = encodeURIComponent(rawId);
      const maxLectures = Math.max(1, Math.min(Number(req.body?.max_lectures ?? 6) || 6, 12));
      const maxReadings = Math.max(1, Math.min(Number(req.body?.max_readings ?? 5) || 5, 10));
      const { status, data } = await proxyToIR(
        `/api/courses/${courseId}/extract-content`,
        '',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ max_lectures: maxLectures, max_readings: maxReadings }),
        }
      );
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  // Primary IR Search endpoint (computes Sentence Transformer embedding when needed)
  app.get('/api/search', async (req, res) => {
    try {
      const queryText = String(req.query.q || '').trim();
      const model = String(req.query.model || 'hybrid');
      const compare = String(req.query.compare || 'false') === 'true';
      const expand = String(req.query.expand || 'true') !== 'false';
      const crossLanguage = String(req.query.cross_language || 'false') === 'true';
      const fusion = String(req.query.fusion || 'rrf');
      const sort = String(req.query.sort || 'relevance');
      const page = Number(req.query.page || 1);
      const pageSize = Number(req.query.page_size || 15);
      const usePageRank = String(req.query.use_pagerank || 'false') === 'true';
      const crawlerJobId = typeof req.query.crawler_job_id === 'string' && req.query.crawler_job_id.trim()
        ? req.query.crawler_job_id.trim()
        : null;
      const skipHistory = req.query.skipHistory === 'true';
      const searchType = req.query.search_type === 'ocr' ? 'ocr' : 'text';

      const filters = {
        category: String(req.query.category || 'All'),
        difficulty: String(req.query.difficulty || 'All'),
        provider: String(req.query.provider || 'All'),
        price: String(req.query.price || 'All'),
        language: String(req.query.language || 'All'),
        source_type: String(req.query.source_type || 'All'),
        max_weeks: String(req.query.max_weeks || ''),
      };

      const needsEmbedding =
        Boolean(queryText) && (model === 'semantic' || model === 'hybrid' || compare);
      const queryEmbedding = needsEmbedding ? await computeEmbedding(queryText) : null;

      const { status, data } = await proxyToIR('/api/search', '', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          q: queryText,
          model,
          compare,
          expand,
          cross_language: crossLanguage,
          fusion,
          sort,
          page,
          page_size: pageSize,
          filters,
          query_embedding: queryEmbedding,
          use_pagerank: usePageRank,
          crawler_job_id: crawlerJobId,
        }),
      });

      if (status === 200 && queryText && !skipHistory) {
        recordSearchHistory(queryText, model, filters, data as never, searchType);
      }

      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  // Image OCR Extract-Only endpoint (allows user to review & edit OCR text before searching)
  app.post('/api/ocr-extract', async (req, res) => {
    try {
      const { imageDataUrl } = req.body || {};
      if (typeof imageDataUrl !== 'string') {
        res.status(400).json({ error: 'imageDataUrl string is required' });
        return;
      }

      const match = /^data:image\/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=]+)$/.exec(imageDataUrl);
      if (!match) {
        res.status(400).json({ error: 'Unsupported image format. Please upload PNG, JPEG, or WEBP.' });
        return;
      }

      const imgBuffer = Buffer.from(match[2], 'base64');
      if (imgBuffer.length === 0 || imgBuffer.length > 6 * 1024 * 1024) {
        res.status(400).json({ error: 'Image size must be between 1 byte and 6 MB.' });
        return;
      }

      const ocr = await runOcrOnBuffer(imgBuffer);
      res.status(200).json({
        extracted_text: ocr.text,
        confidence: ocr.confidence,
        languages: ocr.languages,
      });
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  // Image OCR Search endpoint (Tesseract.js -> IR Search Engine, supports optional editedQuery)
  app.post('/api/ocr-search', async (req, res) => {
    try {
      const {
        imageDataUrl,
        editedQuery,
        model = 'hybrid',
        filters = {},
        expand = true,
        fusion = 'rrf',
        cross_language = false,
      } = req.body || {};

      let extractedText = typeof editedQuery === 'string' ? editedQuery.trim() : '';
      let confidence = 100;

      if (!extractedText) {
        if (typeof imageDataUrl !== 'string') {
          res.status(400).json({ error: 'imageDataUrl or editedQuery is required' });
          return;
        }
        const match = /^data:image\/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=]+)$/.exec(imageDataUrl);
        if (!match) {
          res.status(400).json({ error: 'Unsupported image format. Please upload PNG, JPEG, or WEBP.' });
          return;
        }
        const imgBuffer = Buffer.from(match[2], 'base64');
        if (imgBuffer.length === 0 || imgBuffer.length > 6 * 1024 * 1024) {
          res.status(400).json({ error: 'Image size must be between 1 byte and 6 MB.' });
          return;
        }
        const ocr = await runOcrOnBuffer(imgBuffer);
        extractedText = ocr.text;
        confidence = ocr.confidence;
      }

      if (!extractedText) {
        res.status(200).json({
          extracted_text: '',
          confidence,
          search_response: null,
        });
        return;
      }

      const needsEmbedding = model === 'semantic' || model === 'hybrid';
      const queryEmbedding = needsEmbedding ? await computeEmbedding(extractedText) : null;

      const { status, data } = await proxyToIR('/api/search', '', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          q: extractedText,
          model,
          compare: false,
          expand,
          cross_language,
          fusion,
          sort: 'relevance',
          page: 1,
          page_size: 15,
          filters,
          query_embedding: queryEmbedding,
        }),
      });

      if (status === 200) {
        recordSearchHistory(extractedText, String(model), filters, data as never, 'ocr');
      }

      res.status(status).json({
        extracted_text: extractedText,
        confidence,
        search_response: data,
      });
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/suggest', async (req, res) => {
    try {
      const q = String(req.query.q || '');
      const trimmed = q.trim();
      if (!trimmed) {
        res.json({ query: q, suggestions: [], spelling: { has_correction: false, corrected_query: q, corrections: [] } });
        return;
      }

      const historyCounts = new Map<string, { query: string; count: number }>();
      for (const h of readHistory()) {
        const key = h.query.trim().toLowerCase();
        if (!key) continue;
        const existing = historyCounts.get(key);
        if (existing) {
          existing.count += 1;
        } else {
          historyCounts.set(key, { query: h.query.trim(), count: 1 });
        }
      }
      const historyQueries = Array.from(historyCounts.values()).slice(0, 40);
      const queryEmbedding = trimmed.length >= 2 ? await computeEmbedding(trimmed) : null;

      const { status, data } = await proxyToIR('/api/suggest', '', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          q,
          limit: 8,
          query_embedding: queryEmbedding,
          history_queries: historyQueries,
        }),
      });
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/evaluation', async (req, res) => {
    try {
      await syncMissingEmbeddings();
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/evaluation', qs);
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/index-stats', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/index-stats', qs);
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/images', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/images', qs);
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/images/related', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/images/related', qs);
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/vertical-search', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/vertical-search', qs);
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.post('/api/crawl', async (req, res) => {
    try {
      const { status, data } = await proxyToIR('/api/crawl', '', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(req.body || {}),
      });
      if (status === 200) {
        void syncMissingEmbeddings();
      }
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/crawl/logs', async (_req, res) => {
    try {
      const { status, data } = await proxyToIR('/api/crawl/logs');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/platforms', async (_req, res) => {
    try {
      const { status, data } = await proxyToIR('/api/platforms');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/analytics', async (_req, res) => {
    try {
      const { status, data } = await proxyToIR('/api/analytics');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.get('/api/history', (_req, res) => {
    res.json({ history: readHistory() });
  });

  app.delete('/api/history/:id', (req, res) => {
    const history = readHistory().filter((item) => item.id !== req.params.id);
    writeHistory(history);
    res.json({ history });
  });

  app.delete('/api/history', (_req, res) => {
    writeHistory([]);
    res.json({ history: [] });
  });

  app.get('/api/pagerank/status', async (req, res) => {
    try {
      const qs = new URLSearchParams(req.query as Record<string, string>).toString();
      const { status, data } = await proxyToIR('/api/pagerank/status', qs);
      res.setHeader('Cache-Control', 'no-store');
      res.status(status).json(data);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  const LINK_ANALYSIS_GET_PATHS = new Set(['/overview', '/equilibrium', '/exercise', '/spam', '/combine-tfidf']);
  const LINK_ANALYSIS_POST_PATHS = new Set(['/pagerank', '/analyze-graph']);
  app.use('/api/link-analysis', async (req, res) => {
    try {
      const subPath = req.path.replace(/\/+$/, '');
      if (req.method === 'GET' && LINK_ANALYSIS_GET_PATHS.has(subPath)) {
        const qs = new URLSearchParams(req.query as Record<string, string>).toString();
        const { status, data } = await proxyToIR(`/api/link-analysis${subPath}`, qs);
        res.setHeader('Cache-Control', 'no-store');
        res.status(status).json(data);
        return;
      }
      if (req.method === 'POST' && LINK_ANALYSIS_POST_PATHS.has(subPath)) {
        const { status, data } = await proxyToIR(`/api/link-analysis${subPath}`, '', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(req.body || {}),
        });
        res.setHeader('Cache-Control', 'no-store');
        res.status(status).json(data);
        return;
      }
      res.status(404).json({ error: 'Unknown link analysis endpoint' });
    } catch {
      res.status(502).json({ error: 'Unable to reach link analysis service' });
    }
  });

  const SITE_CRAWLER_GET_PATHS = new Set(['/jobs', '/status', '/page', '/search', '/download']);
  const SITE_CRAWLER_POST_PATHS = new Set(['/start', '/pause', '/resume', '/stop']);
  app.use('/api/site-crawler', async (req, res) => {
    try {
      const subPath = req.path.replace(/\/+$/, '');
      const isAllowedGet = req.method === 'GET' && SITE_CRAWLER_GET_PATHS.has(subPath);
      const isAllowedPost = req.method === 'POST' && SITE_CRAWLER_POST_PATHS.has(subPath);
      if (!isAllowedGet && !isAllowedPost) {
        res.status(404).json({ error: 'Unknown site crawler endpoint' });
        return;
      }

      if (!(await isPythonHealthy())) {
        await ensurePythonEngine();
      }

      let queryString = '';
      if (isAllowedGet) {
        const params = new URLSearchParams();
        for (const [key, value] of Object.entries(req.query)) {
          if (typeof value === 'string') {
            params.set(key, value);
          } else if (Array.isArray(value) && typeof value[0] === 'string') {
            params.set(key, value[0]);
          }
        }
        queryString = params.toString();
      }

      const targetUrl = `${IR_BASE_URL}/api/site-crawler${subPath}${queryString ? `?${queryString}` : ''}`;
      const upstream = await fetch(targetUrl, {
        method: req.method,
        headers: isAllowedPost ? { 'Content-Type': 'application/json' } : undefined,
        body: isAllowedPost ? JSON.stringify(req.body || {}) : undefined,
        signal: AbortSignal.timeout(15000),
      });

      const contentType = upstream.headers.get('content-type') || 'application/json; charset=utf-8';
      const contentDisposition = upstream.headers.get('content-disposition');
      res.setHeader('Content-Type', contentType);
      if (contentDisposition) {
        res.setHeader('Content-Disposition', contentDisposition);
      }
      res.setHeader('X-Content-Type-Options', 'nosniff');
      res.setHeader('Cache-Control', 'no-store');

      const buffer = Buffer.from(await upstream.arrayBuffer());
      res.status(upstream.status).send(buffer);
    } catch {
      res.status(502).json({ error: 'Unable to reach site crawler service' });
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.join(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`Course Finder 2.0 server listening on http://localhost:${PORT}`);
  });

  const shutdown = () => {
    server.close();
    if (pythonProcess) {
      pythonProcess.kill('SIGTERM');
    }
    process.exit(0);
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});

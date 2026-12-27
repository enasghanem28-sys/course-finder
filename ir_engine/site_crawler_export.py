"""
Search, Export, and HTTP Route Handlers for the Full Website Crawler.

Reuses preprocess_text from preprocessing.py so crawled-content search shares
the existing multilingual tokenization and stemming without duplicating logic.
Provides safe CSV, JSON, discovered-URL, and extracted-content downloads.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .pagerank_scorer import PAGERANK_SCORER
from .preprocessing import preprocess_text, stem_token, normalize_text
from .site_crawler import (
    CRAWL_MANAGER,
    MAX_DELAY_SECONDS,
    MAX_MAX_DEPTH,
    MAX_MAX_PAGES,
    MIN_DELAY_SECONDS,
    MIN_MAX_DEPTH,
    MIN_MAX_PAGES,
    SiteCrawlJob,
)
from .site_crawler_parser import UnsafeUrlError


JOB_ID_RE = re.compile(r"^[a-f0-9]{16,36}$")
NODE_ID_RE = re.compile(r"^P[0-9]{1,5}$")
WORD_RE = re.compile(r"[A-Za-z0-9\u0600-\u06FF]+")
VALID_DOWNLOAD_TYPES = frozenset({"csv", "json", "urls", "content"})
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
MAX_QUERY_LENGTH = 120

RouteResponse = Tuple[int, str, bytes, Dict[str, str]]


# ---------------------------------------------------------------------------
# Response & Validation Helpers
# ---------------------------------------------------------------------------

def _json_response(status: int, payload: Dict[str, Any]) -> RouteResponse:
    """Serialize a dictionary as UTF-8 JSON with safe default headers."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return (
        status,
        "application/json; charset=utf-8",
        body,
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _first_param(qs: Dict[str, List[str]], name: str, default: str = "") -> str:
    values = qs.get(name)
    if not values:
        return default
    return values[0]


def _lookup_job(job_id: str) -> Tuple[Optional[SiteCrawlJob], Optional[RouteResponse]]:
    """Validate job_id format and fetch the matching session from the manager."""
    if not isinstance(job_id, str) or not JOB_ID_RE.match(job_id):
        return None, _json_response(400, {"error": "Invalid crawl session ID."})
    job = CRAWL_MANAGER.get_job(job_id)
    if job is None:
        return None, _json_response(404, {"error": "Crawl session was not found."})
    return job, None


def _sanitize_filename_part(host: str) -> str:
    """Keep only safe ASCII filename characters when naming downloaded exports."""
    cleaned = re.sub(r"[^a-zA-Z0-9.-]+", "_", host or "").strip("._")
    return cleaned[:60] if cleaned else "website"


def _safe_csv_cell(value: Any) -> str:
    """
    Convert a value to a CSV-safe string.
    Prefixes spreadsheet formula-trigger characters with a single quote so
    crawled website text cannot execute formulas when opened in a spreadsheet.
    """
    if value is None:
        return ""
    text = str(value).replace("\r\n", " ").replace("\n", " ")
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


# ---------------------------------------------------------------------------
# Search Inside Crawled Website Content
# ---------------------------------------------------------------------------

def _build_snippet(text: str, highlight_terms: List[str], window: int = 240) -> str:
    """Return a readable plain-text excerpt centered near the first match."""
    clean = (text or "").strip()
    if not clean:
        return ""
    if len(clean) <= window:
        return clean

    lower_text = clean.lower()
    first_pos = -1
    for term in highlight_terms:
        if not term:
            continue
        idx = lower_text.find(term.lower())
        if idx != -1 and (first_pos == -1 or idx < first_pos):
            first_pos = idx

    if first_pos == -1:
        return clean[:window].rstrip() + "..."

    start = max(0, first_pos - 75)
    end = min(len(clean), start + window)

    # Shift gently to word boundaries so snippets stay easy to read
    if start > 0:
        next_space = clean.find(" ", start, min(start + 20, first_pos))
        if next_space != -1:
            start = next_space + 1
    if end < len(clean):
        prev_space = clean.rfind(" ", max(first_pos + 10, end - 25), end)
        if prev_space != -1:
            end = prev_space

    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end].strip()}{suffix}"


def _collect_surface_matches(
    text: str,
    raw_terms: List[str],
    stem_set: set[str],
    limit: int = 12,
) -> Tuple[int, List[str]]:
    """
    Find words in text matching either an exact raw query term or a shared stem.
    Returns (total_match_count, unique_surface_terms_for_highlighting).
    """
    raw_set = set(raw_terms)
    count = 0
    matched_words: List[str] = []
    seen_lower: set[str] = set()

    for match in WORD_RE.finditer(text or ""):
        word = match.group(0)
        word_lower = word.lower()
        # Fast-path plain ASCII alphanumeric words instead of running full Unicode regex normalization
        if word_lower.isascii() and word_lower.isalnum():
            is_hit = word_lower in raw_set or (bool(stem_set) and stem_token(word_lower) in stem_set)
        else:
            norm_word = normalize_text(word_lower)
            is_hit = word_lower in raw_set or (bool(norm_word) and norm_word in raw_set)
            if not is_hit and stem_set and norm_word:
                is_hit = any(stem_token(part) in stem_set for part in norm_word.split())

        if is_hit:
            count += 1
            if word_lower not in seen_lower and len(matched_words) < limit:
                seen_lower.add(word_lower)
                matched_words.append(word_lower)

    return count, matched_words


def search_crawled_pages(
    job: SiteCrawlJob,
    raw_query: str,
    use_pagerank: bool = False,
) -> Dict[str, Any]:
    """
    Search extracted titles, text, and URLs for a completed or active crawl.
    Combines exact word/phrase matching with preprocess_text stemming.
    When use_pagerank is True, multiplies text relevance by the query-independent
    Slide 17 PageRank score computed from the job's real directed hyperlinks.
    """
    query = (raw_query or "").strip()[:MAX_QUERY_LENGTH]
    if not query:
        return {
            "query": "",
            "total_matches": 0,
            "terms": [],
            "stems": [],
            "results": [],
            "use_pagerank": bool(use_pagerank),
            "pagerank_info": None,
        }

    # Preserve all meaningful user words alongside stems from preprocess_text
    raw_tokens = [
        tok.lower()
        for tok in WORD_RE.findall(query)
        if len(tok) >= 2 or tok.lower() in ("c", "r")
    ]
    query_raw = list(dict.fromkeys(raw_tokens))
    query_stems = list(dict.fromkeys(preprocess_text(query)))

    if not query_raw and not query_stems:
        query_raw = [query.lower()]

    stem_set = set(query_stems)
    phrase_lower = query.lower()
    is_multi_word = len(query_raw) >= 2

    results: List[Dict[str, Any]] = []
    for page in job.get_all_pages_copy():
        title = page.get("title", "")
        text = page.get("text", "")
        url = page.get("url", "")

        title_hits, title_words = _collect_surface_matches(title, query_raw, stem_set)
        body_hits, body_words = _collect_surface_matches(text, query_raw, stem_set)
        url_lower = url.lower()
        url_hits = sum(1 for term in query_raw if term in url_lower)

        phrase_in_title = is_multi_word and phrase_lower in title.lower()
        phrase_in_body = is_multi_word and phrase_lower in text.lower()
        phrase_in_url = is_multi_word and phrase_lower in url_lower

        total_hits = title_hits + body_hits + url_hits
        if total_hits == 0 and not (phrase_in_title or phrase_in_body or phrase_in_url):
            continue

        # Score favors title matches, exact phrases, and matching multiple terms
        distinct_words = list(dict.fromkeys(title_words + body_words + [t for t in query_raw if t in url_lower]))
        score = (
            title_hits * 5.0
            + min(body_hits, 40) * 1.5
            + url_hits * 2.0
            + len(distinct_words) * 3.5
            + (12.0 if phrase_in_title else 0.0)
            + (6.0 if phrase_in_body else 0.0)
            + (3.0 if phrase_in_url else 0.0)
        )

        # Build plain-text snippet (never raw HTML) around the best match
        highlight_terms = list(dict.fromkeys(([phrase_lower] if phrase_in_body else []) + body_words + query_raw))[:14]
        snippet = _build_snippet(text, highlight_terms) if body_hits > 0 or phrase_in_body else page.get("excerpt", "")

        results.append({
            "node_id": page["node_id"],
            "url": url,
            "short_path": page.get("short_path", ""),
            "title": title,
            "depth": page.get("depth", 0),
            "word_count": page.get("word_count", 0),
            "in_degree": page.get("in_degree", 0),
            "out_degree": page.get("out_degree", 0),
            "score": round(score, 2),
            "match_count": total_hits,
            "title_matches": title_hits,
            "body_matches": body_hits,
            "matched_terms": distinct_words[:12],
            "snippet": snippet,
        })

    pagerank_info: Optional[Dict[str, Any]] = None
    if use_pagerank:
        pr = PAGERANK_SCORER.compute_for_job(job)
        pagerank_info = {
            "enabled": True,
            "applied": bool(pr["available"]),
            "available": bool(pr["available"]),
            "status": pr["status"],
            "message": pr["message"],
            "formula": pr["formula"],
            "node_count": pr["node_count"],
            "edge_count": pr["edge_count"],
            "converged": pr["converged"],
            "iterations": pr["iterations"],
            "weight_sum": pr["weight_sum"],
            "combination_formula": "combined_score = base_score * pagerank_score" if pr["available"] else None,
        }
        if pr["available"]:
            pr_scores = pr["scores_by_url"]
            updated_results = []
            for item in results:
                base_score = float(item["score"])
                pr_val = float(pr_scores.get(item["url"], 0.0))
                updated_results.append({
                    **item,
                    "base_score": base_score,
                    "pagerank_score": round(pr_val, 6),
                    "score": round(base_score * pr_val, 6),
                })
            results = updated_results

    results.sort(
        key=lambda item: (
            -item["score"],
            -item["match_count"],
            -item["in_degree"],
            item["depth"],
        )
    )

    return {
        "query": query,
        "total_matches": len(results),
        "terms": query_raw,
        "stems": query_stems,
        "results": results,
        "use_pagerank": bool(use_pagerank),
        "pagerank_info": pagerank_info,
    }


# ---------------------------------------------------------------------------
# Export Generators (CSV, JSON, Discovered URLs, Crawled Content)
# ---------------------------------------------------------------------------

def export_pages_csv(job: SiteCrawlJob) -> bytes:
    """Export all crawled pages and their link metrics as a formula-safe CSV file."""
    buffer = io.StringIO()
    fieldnames = [
        "node_id",
        "url",
        "title",
        "depth",
        "status_code",
        "word_count",
        "in_degree",
        "out_degree",
        "internal_links_count",
        "external_links_count",
        "total_links_count",
        "crawled_at",
        "text_excerpt",
    ]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()

    for page in job.get_all_pages_copy():
        writer.writerow({
            "node_id": _safe_csv_cell(page.get("node_id")),
            "url": _safe_csv_cell(page.get("url")),
            "title": _safe_csv_cell(page.get("title")),
            "depth": _safe_csv_cell(page.get("depth")),
            "status_code": _safe_csv_cell(page.get("status_code")),
            "word_count": _safe_csv_cell(page.get("word_count")),
            "in_degree": _safe_csv_cell(page.get("in_degree")),
            "out_degree": _safe_csv_cell(page.get("out_degree")),
            "internal_links_count": _safe_csv_cell(page.get("internal_links_count")),
            "external_links_count": _safe_csv_cell(page.get("external_links_count")),
            "total_links_count": _safe_csv_cell(page.get("total_links_count")),
            "crawled_at": _safe_csv_cell(page.get("crawled_at")),
            "text_excerpt": _safe_csv_cell(page.get("excerpt")),
        })

    return buffer.getvalue().encode("utf-8")


def export_pages_json(job: SiteCrawlJob) -> bytes:
    """Export full crawled page data, links, graph edges, and session metadata as JSON."""
    snapshot = job.get_status_snapshot()
    payload = {
        "metadata": {
            "job_id": snapshot["job_id"],
            "seed_url": snapshot["seed_url"],
            "allowed_host": snapshot["allowed_host"],
            "status": snapshot["status"],
            "status_reason": snapshot["status_reason"],
            "robots_status": snapshot["robots_status"],
            "max_pages": snapshot["max_pages"],
            "max_depth": snapshot["max_depth"],
            "delay_seconds": snapshot["delay_seconds"],
            "effective_delay": snapshot["effective_delay"],
            "started_at": snapshot["started_at"],
            "finished_at": snapshot["finished_at"],
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "stats": snapshot["stats"],
        },
        "graph": snapshot["graph"],
        "pages": job.get_all_pages_copy(),
        "discovered_urls": job.get_discovered_urls_copy(),
        "failed_urls": job.get_failed_copy(),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def export_urls_txt(job: SiteCrawlJob) -> bytes:
    """Export a clean plain-text list of all discovered URLs grouped by status."""
    discovered = job.get_discovered_urls_copy()
    crawled = [d["url"] for d in discovered if d.get("status") == "crawled"]
    pending = [d["url"] for d in discovered if d.get("status") == "pending"]
    other = [d for d in discovered if d.get("status") not in ("crawled", "pending")]

    lines = [
        f"# Discovered URLs for {job.allowed_host}",
        f"# Seed URL: {job.seed_url}",
        f"# Total discovered: {len(discovered)}",
        "",
        f"# Crawled ({len(crawled)})",
        *crawled,
        "",
        f"# Pending ({len(pending)})",
        *pending,
        "",
        f"# Failed / Blocked / Skipped / Redirected ({len(other)})",
        *[f"{item['url']}  [{item.get('status', 'unknown')}]" for item in other],
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def export_content_txt(job: SiteCrawlJob) -> bytes:
    """Export extracted plain-text content for every successfully crawled page."""
    pages = job.get_all_pages_copy()
    sections = [
        f"Crawled Website Content — {job.allowed_host}",
        f"Seed URL: {job.seed_url}",
        f"Total crawled pages: {len(pages)}",
        "=" * 72,
        "",
    ]
    for page in pages:
        sections.extend([
            f"[{page['node_id']}] {page['title']}",
            f"URL: {page['url']}",
            (
                f"Depth: {page['depth']} | Words: {page['word_count']} | "
                f"In-degree: {page['in_degree']} | Out-degree: {page['out_degree']} | "
                f"Links found: {page['total_links_count']}"
            ),
            "-" * 72,
            page.get("text", "") or "(No visible text extracted)",
            "",
            "=" * 72,
            "",
        ])
    return "\n".join(sections).encode("utf-8")


# ---------------------------------------------------------------------------
# HTTP Route Handlers (Called by ir_engine/server.py)
# ---------------------------------------------------------------------------

def handle_site_crawler_get(path: str, qs: Dict[str, List[str]]) -> Optional[RouteResponse]:
    """Handle GET /api/site-crawler/* endpoints. Returns None for unknown paths."""
    if path == "/api/site-crawler/jobs":
        return _json_response(200, {"jobs": CRAWL_MANAGER.list_jobs()})

    if path == "/api/site-crawler/status":
        job, err = _lookup_job(_first_param(qs, "job_id"))
        if err or job is None:
            return err
        return _json_response(200, job.get_status_snapshot())

    if path == "/api/site-crawler/page":
        job, err = _lookup_job(_first_param(qs, "job_id"))
        if err or job is None:
            return err
        node_id = _first_param(qs, "node_id")
        if not NODE_ID_RE.match(node_id):
            return _json_response(400, {"error": "Invalid page node ID."})
        detail = job.get_page_detail(node_id)
        if detail is None:
            return _json_response(404, {"error": "Crawled page not found."})
        return _json_response(200, {"page": detail})

    if path == "/api/site-crawler/search":
        job, err = _lookup_job(_first_param(qs, "job_id"))
        if err or job is None:
            return err
        query = _first_param(qs, "q", "")
        use_pagerank = _first_param(qs, "use_pagerank", "false").lower() == "true"
        return _json_response(200, search_crawled_pages(job, query, use_pagerank=use_pagerank))

    if path == "/api/site-crawler/download":
        job, err = _lookup_job(_first_param(qs, "job_id"))
        if err or job is None:
            return err
        file_type = _first_param(qs, "type", "").lower()
        if file_type not in VALID_DOWNLOAD_TYPES:
            return _json_response(400, {"error": "Download type must be csv, json, urls, or content."})

        safe_host = _sanitize_filename_part(job.allowed_host)
        if file_type == "csv":
            data = export_pages_csv(job)
            content_type = "text/csv; charset=utf-8"
            filename = f"crawl-{safe_host}-pages.csv"
        elif file_type == "json":
            data = export_pages_json(job)
            content_type = "application/json; charset=utf-8"
            filename = f"crawl-{safe_host}-data.json"
        elif file_type == "urls":
            data = export_urls_txt(job)
            content_type = "text/plain; charset=utf-8"
            filename = f"crawl-{safe_host}-urls.txt"
        else:
            data = export_content_txt(job)
            content_type = "text/plain; charset=utf-8"
            filename = f"crawl-{safe_host}-content.txt"

        return (
            200,
            content_type,
            data,
            {
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

    return None


def _parse_int_option(body: Dict[str, Any], key: str, default: int, low: int, high: int) -> int:
    raw = body.get(key, default)
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be a whole number.")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a whole number between {low} and {high}.") from exc
    if value < low or value > high:
        raise ValueError(f"{key} must be between {low} and {high}.")
    return value


def _parse_float_option(body: Dict[str, Any], key: str, default: float, low: float, high: float) -> float:
    raw = body.get(key, default)
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be a number.")
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a number between {low} and {high}.") from exc
    if not math.isfinite(value) or value < low or value > high:
        raise ValueError(f"{key} must be between {low} and {high}.")
    return value


def handle_site_crawler_post(path: str, body: Dict[str, Any]) -> Optional[RouteResponse]:
    """Handle POST /api/site-crawler/* endpoints. Returns None for unknown paths."""
    if not isinstance(body, dict):
        return _json_response(400, {"error": "Request body must be a JSON object."})

    if path == "/api/site-crawler/start":
        raw_url = body.get("url", "")
        if not isinstance(raw_url, str) or not raw_url.strip():
            return _json_response(400, {"error": "Please enter a website URL to crawl."})
        try:
            max_pages = _parse_int_option(body, "max_pages", 15, MIN_MAX_PAGES, MAX_MAX_PAGES)
            max_depth = _parse_int_option(body, "max_depth", 2, MIN_MAX_DEPTH, MAX_MAX_DEPTH)
            delay_seconds = _parse_float_option(body, "delay_seconds", 0.6, MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
            job = CRAWL_MANAGER.start_job(
                raw_url=raw_url,
                max_pages=max_pages,
                max_depth=max_depth,
                delay_seconds=delay_seconds,
            )
        except (UnsafeUrlError, ValueError) as err:
            return _json_response(400, {"error": str(err)})
        return _json_response(201, job.get_status_snapshot())

    if path == "/api/site-crawler/pause":
        job, err = _lookup_job(body.get("job_id", ""))
        if err or job is None:
            return err
        job.pause()
        return _json_response(200, job.get_status_snapshot())

    if path == "/api/site-crawler/resume":
        job, err = _lookup_job(body.get("job_id", ""))
        if err or job is None:
            return err
        job.resume()
        return _json_response(200, job.get_status_snapshot())

    if path == "/api/site-crawler/stop":
        job, err = _lookup_job(body.get("job_id", ""))
        if err or job is None:
            return err
        job.stop()
        return _json_response(200, job.get_status_snapshot())

    return None

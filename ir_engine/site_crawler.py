"""
Full Website Crawler Engine — Live BFS Crawler with Pause, Resume, and Stop.

Implements the step-by-step crawling process grounded in Lecture 9 (Link Analysis):
  1. Start from the entered Seed URL (each web page is a node).
  2. Check robots.txt and download the page HTML politely.
  3. Extract page title, readable text, and all hyperlinks (directed edges).
  4. Keep internal links belonging to the same website.
  5. Add new, unvisited URLs to the breadth-first queue (up to max depth).
  6. Visit each discovered page until the max page limit is reached or the queue empties.
  7. Never visit the same normalized URL more than once.
  8. Reuse compute_node_degrees from link_analysis.py for in-degree and out-degree.
"""

from __future__ import annotations

import threading
import time
import urllib.error
import urllib.parse
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

from . import site_crawler_parser as parser_mod
from .link_analysis import compute_node_degrees


MIN_MAX_PAGES = 1
MAX_MAX_PAGES = 50
MIN_MAX_DEPTH = 0
MAX_MAX_DEPTH = 5
MIN_DELAY_SECONDS = 0.5
MAX_DELAY_SECONDS = 5.0
MAX_QUEUED_URLS = 1500
MAX_ACTIVITY_LOG = 150
MAX_STORED_JOBS = 6
MAX_ACTIVE_JOBS = 2
MAX_CRAWL_DURATION_SECONDS = 600


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _short_path(url: str) -> str:
    """Return a compact display label for a URL path (e.g. '/about' or '/')."""
    parsed = urllib.parse.urlsplit(url)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    if len(path) > 36:
        return path[:33] + "..."
    return path


class SiteCrawlJob:
    """Represents one independent full-website crawl session with live controls."""

    def __init__(
        self,
        seed_url: str,
        max_pages: int = 15,
        max_depth: int = 2,
        delay_seconds: float = 0.6,
    ) -> None:
        self.job_id = uuid.uuid4().hex
        self.seed_url = seed_url
        self.allowed_host = parser_mod.get_hostname(seed_url)
        self.max_pages = max(MIN_MAX_PAGES, min(int(max_pages), MAX_MAX_PAGES))
        self.max_depth = max(MIN_MAX_DEPTH, min(int(max_depth), MAX_MAX_DEPTH))
        self.delay_seconds = max(MIN_DELAY_SECONDS, min(float(delay_seconds), MAX_DELAY_SECONDS))

        self.status = "running"
        self.status_reason = ""
        self.robots_status = "Checking robots.txt..."
        self.effective_delay = self.delay_seconds
        self.current_url: Optional[str] = None
        self.started_at = _now_iso()
        self.finished_at: Optional[str] = None

        # Organized collections protected by a single re-entrant lock
        self._lock = threading.RLock()
        self._pause_event = threading.Event()
        self._pause_event.set()  # Set = running; cleared = paused
        self._stop_event = threading.Event()

        self.queue: Deque[Tuple[str, int]] = deque()
        self.seen_urls: Set[str] = set()
        self.discovered: Dict[str, Dict[str, Any]] = {}
        self.pages: Dict[str, Dict[str, Any]] = {}
        self.url_by_node_id: Dict[str, str] = {}
        self.redirect_targets: Dict[str, str] = {}
        self.failed: List[Dict[str, Any]] = []
        self.activity_log: List[Dict[str, str]] = []
        self._node_counter = 0

        # Seed the queue with the starting page at depth 0
        self._enqueue_url(self.seed_url, 0)
        self._log(f"Started crawl at {self.seed_url} (limit: {self.max_pages} pages, depth: {self.max_depth}).")

        self._thread = threading.Thread(target=self._run, name=f"site-crawl-{self.job_id[:8]}", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def wait_until_done(self, timeout: float = 15.0) -> None:
        """Helper mainly for tests to wait until the background worker finishes."""
        self._thread.join(timeout=timeout)

    def pause(self) -> bool:
        with self._lock:
            if self.status != "running":
                return False
            self._pause_event.clear()
            self.status = "paused"
            self._log("Crawling paused by user.")
            return True

    def resume(self) -> bool:
        with self._lock:
            if self.status != "paused":
                return False
            self._pause_event.set()
            self.status = "running"
            self._log("Crawling resumed by user.")
            return True

    def stop(self) -> bool:
        with self._lock:
            if self.status in ("completed", "stopped", "error"):
                return False
            self._stop_event.set()
            self._pause_event.set()  # Wake worker if it was paused
            self.status = "stopped"
            self.status_reason = "Stopped by user."
            self.current_url = None
            self.finished_at = _now_iso()
            self._log("Crawling stopped by user.")
            return True

    # ------------------------------------------------------------------
    # Internal Queue, Graph, and Logging Helpers
    # ------------------------------------------------------------------

    def _log(self, message: str) -> None:
        self.activity_log.append({
            "timestamp": _now_iso(),
            "message": message,
        })
        if len(self.activity_log) > MAX_ACTIVITY_LOG:
            self.activity_log = self.activity_log[-MAX_ACTIVITY_LOG:]

    def _enqueue_url(self, url: str, depth: int) -> bool:
        """Add an unseen URL to the queue if within capacity limits."""
        if url in self.seen_urls:
            return False
        if len(self.seen_urls) >= MAX_QUEUED_URLS:
            return False
        self.seen_urls.add(url)
        self.discovered[url] = {
            "url": url,
            "depth": depth,
            "status": "pending",
        }
        self.queue.append((url, depth))
        return True

    def _record_failure(
        self,
        url: str,
        depth: int,
        reason: str,
        category: str = "failed",
        status_code: Optional[int] = None,
    ) -> None:
        self.failed.append({
            "url": url,
            "depth": depth,
            "reason": reason,
            "category": category,
            "status_code": status_code,
            "timestamp": _now_iso(),
        })
        if url in self.discovered:
            self.discovered[url]["status"] = category

    def _build_crawled_edges(self) -> List[List[str]]:
        """
        Return all unique directed edges [source_url, target_url] where both
        pages have been successfully crawled (nodes -> directed edges).
        """
        edges: List[List[str]] = []
        seen_edges: Set[Tuple[str, str]] = set()
        for source_url, page in self.pages.items():
            for raw_target in page["internal_links"]:
                target_url = self.redirect_targets.get(raw_target, raw_target)
                if target_url in self.pages and target_url != source_url:
                    pair = (source_url, target_url)
                    if pair not in seen_edges:
                        seen_edges.add(pair)
                        edges.append([source_url, target_url])
        return edges

    def _recompute_link_degrees(self) -> None:
        """Reuse Link Analysis degree calculation to update in-degree and out-degree."""
        crawled_urls = list(self.pages.keys())
        edges = self._build_crawled_edges()
        degree_rows = compute_node_degrees(crawled_urls, edges)
        degree_map = {row["node"]: row for row in degree_rows}

        for url, page in self.pages.items():
            info = degree_map.get(url)
            if info:
                page["in_degree"] = info["in_degree"]
                page["out_degree"] = info["out_degree"]
                page["incoming_from"] = [self.pages[u]["node_id"] for u in info["incoming_from"] if u in self.pages]
                page["outgoing_to"] = [self.pages[u]["node_id"] for u in info["outgoing_to"] if u in self.pages]

    def _sleep_respecting_controls(self, seconds: float) -> bool:
        """Sleep politely in small increments so Pause and Stop react quickly. Returns False if stopped."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if self._stop_event.is_set():
                return False
            if not self._pause_event.is_set():
                self._pause_event.wait(timeout=0.15)
                if self._stop_event.is_set():
                    return False
                # Shift deadline while paused so pause time does not shorten crawl delay
                deadline = time.monotonic() + 0.1
                continue
            time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
        return not self._stop_event.is_set()

    def _wait_if_paused(self) -> bool:
        """Block while paused. Returns False if the crawl was stopped."""
        while not self._pause_event.is_set():
            if self._stop_event.is_set():
                return False
            self._pause_event.wait(timeout=0.15)
        return not self._stop_event.is_set()

    # ------------------------------------------------------------------
    # Main Background Crawling Loop
    # ------------------------------------------------------------------

    def _run(self) -> None:
        start_clock = time.monotonic()
        robots_parser = None
        robots_loaded = False
        allow_by_default = True
        first_request = True

        try:
            while not self._stop_event.is_set():
                if not self._wait_if_paused():
                    break

                if time.monotonic() - start_clock > MAX_CRAWL_DURATION_SECONDS:
                    with self._lock:
                        self.status = "stopped"
                        self.status_reason = "Reached maximum crawl time limit (10 minutes)."
                        self.current_url = None
                        self.finished_at = _now_iso()
                        self._log(self.status_reason)
                    return

                with self._lock:
                    if len(self.pages) >= self.max_pages:
                        self.status = "completed"
                        self.status_reason = f"Reached maximum page limit ({self.max_pages} pages)."
                        self.current_url = None
                        self.finished_at = _now_iso()
                        self._log(self.status_reason)
                        return

                    if not self.queue:
                        self.status = "completed"
                        self.status_reason = "No pending URLs remain in the queue."
                        self.current_url = None
                        self.finished_at = _now_iso()
                        self._log(self.status_reason)
                        return

                    url, depth = self.queue.popleft()
                    # Skip if an earlier redirect already fetched this exact canonical URL
                    if url in self.pages:
                        continue
                    self.current_url = url
                    is_seed = depth == 0 and len(self.pages) == 0

                # Apply polite delay between page fetches (not before the very first page)
                if not first_request:
                    if not self._sleep_respecting_controls(self.effective_delay):
                        break
                first_request = False

                # Check robots.txt before fetching pages (for seed, load robots.txt first)
                if not robots_loaded:
                    rp, r_status, r_delay, allow_def = parser_mod.load_robots_rules(url)
                    robots_parser = rp
                    allow_by_default = allow_def
                    robots_loaded = True
                    with self._lock:
                        self.robots_status = r_status
                        if r_delay is not None:
                            self.effective_delay = max(self.delay_seconds, min(r_delay, 10.0))
                            self._log(f"{r_status} (using {self.effective_delay:.1f}s delay).")
                        else:
                            self._log(r_status)

                if self._stop_event.is_set():
                    break

                # Verify URL is allowed by robots.txt
                is_allowed = (
                    robots_parser.can_fetch(parser_mod.CRAWLER_USER_AGENT, url)
                    if robots_parser is not None
                    else allow_by_default
                )
                if not is_allowed:
                    with self._lock:
                        self._record_failure(url, depth, "Disallowed by robots.txt", category="blocked")
                        self._log(f"Skipped (robots.txt disallow): {_short_path(url)}")
                    continue

                # Skip obvious non-HTML file extensions (unless it's the seed URL)
                if not is_seed and not parser_mod.is_probable_html_url(url):
                    with self._lock:
                        self._record_failure(url, depth, "Skipped non-HTML file link", category="skipped")
                    continue

                # Download page HTML (seed may redirect e.g. example.com -> www.example.com)
                try:
                    response = parser_mod.fetch_url_safely(
                        url,
                        allowed_host=None if is_seed else self.allowed_host,
                    )
                except parser_mod.ExternalRedirectError as err:
                    with self._lock:
                        self._record_failure(url, depth, f"Redirected to external site ({err.target_url})", category="skipped")
                        self._log(f"Skipped external redirect: {_short_path(url)}")
                    continue
                except parser_mod.UnsafeUrlError as err:
                    with self._lock:
                        self._record_failure(url, depth, str(err), category="blocked")
                        self._log(f"Blocked unsafe URL: {url}")
                    continue
                except urllib.error.HTTPError as err:
                    with self._lock:
                        msg = f"HTTP {err.code}: {err.reason}"
                        if err.code in (401, 403):
                            msg = f"Access restricted (HTTP {err.code}) — not bypassed"
                        self._record_failure(url, depth, msg, category="failed", status_code=err.code)
                        self._log(f"Failed ({msg}): {_short_path(url)}")
                    continue
                except (urllib.error.URLError, TimeoutError, OSError) as err:
                    with self._lock:
                        reason = getattr(err, "reason", str(err))
                        self._record_failure(url, depth, f"Connection error: {reason}", category="failed")
                        self._log(f"Failed to fetch {_short_path(url)}: {reason}")
                    continue

                if self._stop_event.is_set():
                    break

                final_url = response["final_url"]

                # If the seed redirected to a canonical host (e.g. www.), update allowed_host
                if is_seed and final_url != url:
                    old_host = self.allowed_host
                    new_host = parser_mod.get_hostname(final_url)
                    with self._lock:
                        self.allowed_host = new_host
                        self.seed_url = final_url
                        self.seen_urls.add(final_url)
                        if url in self.discovered:
                            self.discovered[url]["status"] = "redirected"
                        self.discovered[final_url] = {"url": final_url, "depth": 0, "status": "pending"}
                        self._log(f"Seed redirected to {final_url} (staying within {new_host}).")
                    url = final_url
                    # Reload robots.txt immediately if the seed redirected to a different host
                    if new_host != old_host:
                        rp, r_status, r_delay, allow_def = parser_mod.load_robots_rules(final_url)
                        robots_parser = rp
                        allow_by_default = allow_def
                        robots_loaded = True
                        with self._lock:
                            self.robots_status = r_status
                            if r_delay is not None:
                                self.effective_delay = max(self.delay_seconds, min(r_delay, 10.0))
                                self._log(f"{r_status} (using {self.effective_delay:.1f}s delay).")
                            else:
                                self._log(r_status)
                    # Re-check robots.txt against the redirected seed URL before storing it
                    seed_redirect_allowed = (
                        robots_parser.can_fetch(parser_mod.CRAWLER_USER_AGENT, url)
                        if robots_parser is not None
                        else allow_by_default
                    )
                    if not seed_redirect_allowed:
                        with self._lock:
                            self._record_failure(url, depth, "Disallowed by robots.txt", category="blocked")
                            self._log(f"Skipped redirected seed (robots.txt disallow): {_short_path(url)}")
                        continue
                elif final_url != url:
                    # Same-site redirect: mark original, remember target, and avoid duplicating the target page
                    with self._lock:
                        self.redirect_targets[url] = final_url
                        if final_url in self.pages:
                            if url in self.discovered:
                                self.discovered[url]["status"] = "redirected"
                            self._recompute_link_degrees()
                            continue
                        self.seen_urls.add(final_url)
                        if url in self.discovered:
                            self.discovered[url]["status"] = "redirected"
                        self.discovered[final_url] = {"url": final_url, "depth": depth, "status": "pending"}
                    url = final_url
                    # Re-check robots.txt on the final redirected URL
                    redirect_allowed = (
                        robots_parser.can_fetch(parser_mod.CRAWLER_USER_AGENT, url)
                        if robots_parser is not None
                        else allow_by_default
                    )
                    if not redirect_allowed:
                        with self._lock:
                            self._record_failure(url, depth, "Disallowed by robots.txt", category="blocked")
                            self._log(f"Skipped redirected page (robots.txt disallow): {_short_path(url)}")
                        continue

                # Confirm the response is HTML before parsing
                if not parser_mod.is_html_content_type(response["content_type"]):
                    with self._lock:
                        ctype = response["content_type"].split(";", 1)[0] or "unknown"
                        self._record_failure(url, depth, f"Non-HTML content ({ctype})", category="skipped", status_code=response["status_code"])
                    continue

                # Extract title, text, and hyperlinks (pass raw_final_url so trailing slashes are kept for relative links)
                extracted = parser_mod.extract_page_content(
                    url,
                    response["body"],
                    self.allowed_host,
                    raw_base_url=response.get("raw_final_url"),
                )

                with self._lock:
                    if self._stop_event.is_set():
                        return
                    if url in self.pages:
                        continue
                    self._node_counter += 1
                    node_id = f"P{self._node_counter}"
                    self.pages[url] = {
                        "node_id": node_id,
                        "url": url,
                        "short_path": _short_path(url),
                        "title": extracted["title"],
                        "text": extracted["text"],
                        "excerpt": extracted["excerpt"],
                        "word_count": extracted["word_count"],
                        "depth": depth,
                        "status_code": response["status_code"],
                        "crawled_at": _now_iso(),
                        "links": extracted["links"],
                        "internal_links": extracted["internal_links"],
                        "external_links": extracted["external_links"],
                        "total_links_count": len(extracted["links"]),
                        "internal_links_count": len(extracted["internal_links"]),
                        "external_links_count": len(extracted["external_links"]),
                        "in_degree": 0,
                        "out_degree": 0,
                        "incoming_from": [],
                        "outgoing_to": [],
                    }
                    self.url_by_node_id[node_id] = url
                    self.discovered[url] = {"url": url, "depth": depth, "status": "crawled"}

                    # Enqueue newly discovered internal links if within max_depth
                    added_count = 0
                    if depth < self.max_depth:
                        for target_url in extracted["internal_links"]:
                            if not parser_mod.is_probable_html_url(target_url):
                                continue
                            if self._enqueue_url(target_url, depth + 1):
                                added_count += 1

                    # Recompute in-degree and out-degree across crawled pages
                    self._recompute_link_degrees()
                    self._log(
                        f"Crawled {node_id} (depth {depth}): {extracted['title'][:60]} — "
                        f"{len(extracted['links'])} links ({added_count} new queued)."
                    )

        except Exception:
            with self._lock:
                self.status = "error"
                self.status_reason = "Crawler stopped due to an unexpected error."
                self.current_url = None
                self.finished_at = _now_iso()
                self._log(self.status_reason)

    # ------------------------------------------------------------------
    # Read-Only Snapshots for the Dashboard, Graph, and Detail View
    # ------------------------------------------------------------------

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "job_id": self.job_id,
                "seed_url": self.seed_url,
                "allowed_host": self.allowed_host,
                "status": self.status,
                "crawled_count": len(self.pages),
                "max_pages": self.max_pages,
                "discovered_count": len(self.discovered),
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }

    def get_status_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            crawled_count = len(self.pages)
            pending_count = len(self.queue)
            failed_count = len(self.failed)
            discovered_count = len(self.discovered)

            if self.status == "completed":
                progress_pct = 100
            else:
                progress_pct = min(100, int(round((crawled_count / max(self.max_pages, 1)) * 100)))

            # Lightweight page summaries (full text is fetched via /page to keep polling fast)
            page_summaries = [
                {
                    "node_id": p["node_id"],
                    "url": p["url"],
                    "short_path": p["short_path"],
                    "title": p["title"],
                    "excerpt": p["excerpt"],
                    "word_count": p["word_count"],
                    "depth": p["depth"],
                    "status_code": p["status_code"],
                    "crawled_at": p["crawled_at"],
                    "total_links_count": p["total_links_count"],
                    "internal_links_count": p["internal_links_count"],
                    "external_links_count": p["external_links_count"],
                    "in_degree": p["in_degree"],
                    "out_degree": p["out_degree"],
                    "incoming_from": list(p["incoming_from"]),
                    "outgoing_to": list(p["outgoing_to"]),
                }
                for p in self.pages.values()
            ]

            graph_nodes = [
                {
                    "id": p["node_id"],
                    "url": p["url"],
                    "short_path": p["short_path"],
                    "title": p["title"],
                    "depth": p["depth"],
                    "in_degree": p["in_degree"],
                    "out_degree": p["out_degree"],
                }
                for p in self.pages.values()
            ]

            graph_edges: List[List[str]] = []
            for p in self.pages.values():
                for target_id in p["outgoing_to"]:
                    graph_edges.append([p["node_id"], target_id])

            pending_list = [{"url": u, "depth": d} for u, d in list(self.queue)[:200]]

            return {
                "job_id": self.job_id,
                "seed_url": self.seed_url,
                "allowed_host": self.allowed_host,
                "max_pages": self.max_pages,
                "max_depth": self.max_depth,
                "delay_seconds": self.delay_seconds,
                "effective_delay": self.effective_delay,
                "status": self.status,
                "status_reason": self.status_reason,
                "robots_status": self.robots_status,
                "current_url": self.current_url,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "stats": {
                    "discovered": discovered_count,
                    "crawled": crawled_count,
                    "pending": pending_count,
                    "failed": failed_count,
                    "edges": len(graph_edges),
                    "progress_pct": progress_pct,
                },
                "pages": page_summaries,
                "pending_urls": pending_list,
                "pending_truncated": pending_count > len(pending_list),
                "failed_urls": list(self.failed),
                "graph": {
                    "nodes": graph_nodes,
                    "edges": graph_edges,
                },
                "activity_log": list(reversed(self.activity_log[-80:])),
            }

    def get_page_detail(self, node_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            url = self.url_by_node_id.get(node_id)
            if not url or url not in self.pages:
                return None
            page = self.pages[url]
            return {
                **page,
                "incoming_pages": [
                    {
                        "node_id": nid,
                        "url": self.url_by_node_id[nid],
                        "title": self.pages[self.url_by_node_id[nid]]["title"],
                    }
                    for nid in page["incoming_from"]
                    if nid in self.url_by_node_id
                ],
                "outgoing_pages": [
                    {
                        "node_id": nid,
                        "url": self.url_by_node_id[nid],
                        "title": self.pages[self.url_by_node_id[nid]]["title"],
                    }
                    for nid in page["outgoing_to"]
                    if nid in self.url_by_node_id
                ],
            }

    def get_all_pages_copy(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(p) for p in self.pages.values()]

    def get_discovered_urls_copy(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self.discovered.values()]

    def get_failed_copy(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self.failed]


class SiteCrawlManager:
    """Thread-safe container keeping recent crawl sessions in memory."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._jobs: Dict[str, SiteCrawlJob] = {}
        self._order: List[str] = []

    def start_job(
        self,
        raw_url: str,
        max_pages: int = 15,
        max_depth: int = 2,
        delay_seconds: float = 0.6,
    ) -> SiteCrawlJob:
        # Validate and resolve DNS before creating the job
        safe_seed = parser_mod.validate_public_url(raw_url, default_scheme="https")

        with self._lock:
            active_count = sum(
                1 for job in self._jobs.values() if job.status in ("running", "paused")
            )
            if active_count >= MAX_ACTIVE_JOBS:
                raise ValueError(
                    f"Up to {MAX_ACTIVE_JOBS} crawl sessions can be active at once. "
                    "Please stop an active crawl before starting another."
                )

            job = SiteCrawlJob(
                seed_url=safe_seed,
                max_pages=max_pages,
                max_depth=max_depth,
                delay_seconds=delay_seconds,
            )
            self._jobs[job.job_id] = job
            self._order.append(job.job_id)

            # Evict the oldest finished job if we exceed the stored session limit
            while len(self._order) > MAX_STORED_JOBS:
                evict_id = next(
                    (jid for jid in self._order if self._jobs[jid].status not in ("running", "paused")),
                    None,
                )
                if evict_id is None:
                    break
                self._order.remove(evict_id)
                self._jobs.pop(evict_id, None)

        job.start()
        return job

    def get_job(self, job_id: str) -> Optional[SiteCrawlJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [self._jobs[jid].get_summary() for jid in reversed(self._order) if jid in self._jobs]


# Shared manager instance used by the HTTP route handlers
CRAWL_MANAGER = SiteCrawlManager()

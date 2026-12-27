"""
Independent Query-Independent PageRank Scorer (Chapter 09 / Lecture 9).

Computes PageRank strictly from real directed hyperlinks discovered by the
existing Site Crawler (CRAWL_MANAGER) using the exact Slide 17 formula already
implemented in link_analysis.py:

    1. Initialize all PageRank weights to 1 / n
    2. Repeat: w_v = sum_{u -> v} (1 / d_out(u)) * w_u
    3. Until weights stop changing (convergence)

Key guarantees:
  - Never invents links between courses or web pages.
  - Never modifies any of the seven existing IR retrieval models.
  - Caches query-independent scores per crawl graph state and reuses them.
  - Reports limitations honestly when crawl data is missing, has too few real
    links, collapses on dangling nodes, or does not overlap catalog URLs.
"""

from __future__ import annotations

import hashlib
import threading
from typing import Any, Dict, List, Optional, Tuple

from .link_analysis import (
    CONVERGENCE_TOLERANCE,
    MAX_CONVERGENCE_ITERATIONS,
    build_adjacency,
    run_pagerank,
)
from .site_crawler import CRAWL_MANAGER, SiteCrawlJob


def _normalize_url_key(url: str) -> str:
    """Normalize a URL for exact, conservative equality matching."""
    return (url or "").strip().rstrip("/").lower()


def _select_crawler_job(
    crawler_job_id: Optional[str] = None,
    manager: Any = None,
) -> Optional[SiteCrawlJob]:
    """Select the requested Site Crawler job, or the most recent job with crawled pages."""
    mgr = manager if manager is not None else CRAWL_MANAGER
    if crawler_job_id:
        job = mgr.get_job(crawler_job_id.strip())
        return job

    jobs_summary = mgr.list_jobs()
    # Prefer the most recent job that already has crawled pages
    for summary in jobs_summary:
        if summary.get("crawled_count", 0) > 0:
            candidate = mgr.get_job(summary["job_id"])
            if candidate is not None:
                return candidate

    # Otherwise return the most recent job so status can report its exact state
    if jobs_summary:
        return mgr.get_job(jobs_summary[0]["job_id"])
    return None


class SiteCrawlerPageRankScorer:
    """Computes and caches query-independent PageRank from real Site Crawler graphs."""

    def __init__(self, manager: Any = None) -> None:
        self._manager = manager if manager is not None else CRAWL_MANAGER
        self._lock = threading.RLock()
        self._cache: Dict[str, Tuple[str, Dict[str, Any]]] = {}

    def _empty_result(
        self,
        status: str,
        message: str,
        job_id: Optional[str] = None,
        seed_url: Optional[str] = None,
        node_count: int = 0,
        edge_count: int = 0,
    ) -> Dict[str, Any]:
        return {
            "available": False,
            "status": status,
            "message": message,
            "source": "site_crawler",
            "formula": "w_v = sum_{u -> v} (1 / d_out(u)) * w_u",
            "job_id": job_id,
            "seed_url": seed_url,
            "node_count": node_count,
            "edge_count": edge_count,
            "dangling_nodes_count": 0,
            "converged": False,
            "iterations": 0,
            "weight_sum": 0.0,
            "scores_by_url": {},
            "degrees_by_url": {},
            "top_pages": [],
            "combination_formula": None,
        }

    def compute_for_job(self, job: SiteCrawlJob) -> Dict[str, Any]:
        """Compute (or return cached) query-independent PageRank for a SiteCrawlJob."""
        snapshot = job.get_status_snapshot()
        graph = snapshot.get("graph") or {}
        raw_nodes: List[Dict[str, Any]] = graph.get("nodes") or []
        raw_edges: List[List[str]] = graph.get("edges") or []

        # Map crawler node IDs (e.g. P1, P2) to their real discovered page URLs
        id_to_url: Dict[str, str] = {}
        id_to_title: Dict[str, str] = {}
        for node in raw_nodes:
            nid = node.get("id")
            url = node.get("url")
            if nid and url:
                id_to_url[nid] = url
                id_to_title[nid] = node.get("title", url)

        url_nodes = list(id_to_url.values())
        url_edges: List[List[str]] = []
        for pair in raw_edges:
            if len(pair) == 2 and pair[0] in id_to_url and pair[1] in id_to_url:
                src_url = id_to_url[pair[0]]
                dst_url = id_to_url[pair[1]]
                if src_url != dst_url:
                    url_edges.append([src_url, dst_url])

        node_count = len(url_nodes)
        edge_count = len(url_edges)

        # Honest limitation checks — never fabricate links
        if node_count < 2 or edge_count == 0:
            return self._empty_result(
                status="insufficient_links",
                message=(
                    f"The Site Crawler graph for {snapshot.get('allowed_host', 'this site')} has "
                    f"{node_count} crawled page{'s' if node_count != 1 else ''} and "
                    f"{edge_count} internal directed link{'s' if edge_count != 1 else ''}. "
                    "At least 2 crawled pages and 1 real directed link are required to compute PageRank."
                ),
                job_id=snapshot.get("job_id"),
                seed_url=snapshot.get("seed_url"),
                node_count=node_count,
                edge_count=edge_count,
            )

        # Cache signature based strictly on the real graph topology
        sig_payload = "|".join(sorted(url_nodes)) + "||" + "|".join(
            sorted(f"{u}->{v}" for u, v in url_edges)
        )
        signature = hashlib.sha256(sig_payload.encode("utf-8")).hexdigest()[:24]
        job_id = snapshot.get("job_id", "")

        with self._lock:
            cached = self._cache.get(job_id)
            if cached and cached[0] == signature:
                return cached[1]

        # Run the exact Chapter 09 Slide 17 iterative algorithm from link_analysis.py
        pr_result = run_pagerank(
            nodes=url_nodes,
            edges=url_edges,
            until_convergence=True,
            max_iterations=MAX_CONVERGENCE_ITERATIONS,
            tolerance=CONVERGENCE_TOLERANCE,
        )
        outgoing_links, incoming_links = build_adjacency(url_nodes, url_edges)
        dangling_count = sum(1 for u in url_nodes if len(outgoing_links.get(u, [])) == 0)

        final_weights = pr_result["history"][-1]["weights"]
        scores_by_url: Dict[str, float] = {
            url: float(final_weights[url]["decimal"]) for url in url_nodes
        }
        degrees_by_url: Dict[str, Dict[str, int]] = {
            url: {
                "in_degree": len(incoming_links.get(url, [])),
                "out_degree": len(outgoing_links.get(url, [])),
            }
            for url in url_nodes
        }
        weight_sum = round(sum(scores_by_url.values()), 6)
        max_weight = max(scores_by_url.values()) if scores_by_url else 0.0

        # Pure Slide 17 formula (no un-lectured damping factor): if all weights drain to 0
        # through dangling nodes, report that honestly instead of inventing edges.
        if max_weight <= 0.0:
            result = self._empty_result(
                status="dangling_collapse",
                message=(
                    f"The crawled graph ({node_count} pages, {edge_count} links, "
                    f"{dangling_count} pages with 0 outgoing links) drained all PageRank weight "
                    "to 0 under the pure Lecture 9 formula (w_v = sum (1/d_out(u)) * w_u). "
                    "Crawl deeper pages with return links to form a connected graph."
                ),
                job_id=job_id,
                seed_url=snapshot.get("seed_url"),
                node_count=node_count,
                edge_count=edge_count,
            )
            result["dangling_nodes_count"] = dangling_count
            result["converged"] = bool(pr_result["converged"])
            result["iterations"] = int(pr_result["iterations_run"])
            with self._lock:
                self._cache[job_id] = (signature, result)
            return result

        url_to_title = {id_to_url[nid]: id_to_title[nid] for nid in id_to_url}
        top_pages = [
            {
                "rank": row["rank"],
                "url": row["node"],
                "title": url_to_title.get(row["node"], row["node"]),
                "pagerank_score": row["decimal"],
                "in_degree": row["in_degree"],
                "out_degree": row["out_degree"],
            }
            for row in pr_result["final_ranking"][:12]
        ]

        result = {
            "available": True,
            "status": "ready",
            "message": (
                f"PageRank computed from real Site Crawler graph "
                f"({node_count} pages, {edge_count} directed links, "
                f"{'converged' if pr_result['converged'] else 'max iterations reached'} "
                f"in {pr_result['iterations_run']} iterations)."
            ),
            "source": "site_crawler",
            "formula": "w_v = sum_{u -> v} (1 / d_out(u)) * w_u",
            "job_id": job_id,
            "seed_url": snapshot.get("seed_url"),
            "node_count": node_count,
            "edge_count": edge_count,
            "dangling_nodes_count": dangling_count,
            "converged": bool(pr_result["converged"]),
            "iterations": int(pr_result["iterations_run"]),
            "weight_sum": weight_sum,
            "scores_by_url": scores_by_url,
            "degrees_by_url": degrees_by_url,
            "top_pages": top_pages,
            "combination_formula": "combined_score = base_score * (1 + pagerank_score / max_pagerank)",
        }

        with self._lock:
            self._cache[job_id] = (signature, result)
        return result

    def get_scores(self, crawler_job_id: Optional[str] = None) -> Dict[str, Any]:
        """Return query-independent PageRank for the requested or latest Site Crawler job."""
        job = _select_crawler_job(crawler_job_id=crawler_job_id, manager=self._manager)
        if job is None:
            return self._empty_result(
                status="no_crawl_data",
                message=(
                    "No Site Crawler graph is available yet. Run a crawl in the Site Crawler "
                    "to discover real directed hyperlinks for PageRank."
                ),
                job_id=crawler_job_id,
            )
        return self.compute_for_job(job)

    def get_public_status(
        self,
        crawler_job_id: Optional[str] = None,
        courses: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Return a compact, JSON-ready status summary without dumping huge full score maps."""
        raw = self.get_scores(crawler_job_id=crawler_job_id)
        matched_courses_count = 0
        if raw["available"] and courses:
            pr_by_norm = {
                _normalize_url_key(url): score
                for url, score in raw["scores_by_url"].items()
            }
            for course in courses:
                if self.lookup_course_score(course, pr_by_norm) is not None:
                    matched_courses_count += 1

        return {
            "available": raw["available"],
            "status": raw["status"],
            "message": raw["message"],
            "source": raw["source"],
            "formula": raw["formula"],
            "job_id": raw["job_id"],
            "seed_url": raw["seed_url"],
            "node_count": raw["node_count"],
            "edge_count": raw["edge_count"],
            "dangling_nodes_count": raw["dangling_nodes_count"],
            "converged": raw["converged"],
            "iterations": raw["iterations"],
            "weight_sum": raw["weight_sum"],
            "matched_courses_count": matched_courses_count,
            "combination_formula": raw["combination_formula"],
            "top_pages": raw["top_pages"],
        }

    @staticmethod
    def lookup_course_score(
        course: Dict[str, Any],
        normalized_pr_map: Dict[str, float],
    ) -> Optional[float]:
        """Match a catalog course to a real crawled URL strictly by exact normalized URL."""
        for field in ("canonical_url", "source_url", "course_url"):
            raw_url = course.get(field)
            if not raw_url:
                continue
            key = _normalize_url_key(str(raw_url))
            if key in normalized_pr_map:
                return normalized_pr_map[key]
        return None

    def apply_to_course_results(
        self,
        items: List[Dict[str, Any]],
        crawler_job_id: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Optionally combine query-independent PageRank with existing course search scores.

        Preserves every item's original retrieval score in `base_score`. If no crawl
        exists, the graph lacks real links, or zero crawled URLs match the returned
        courses, original scores and ordering are left unchanged and reported honestly.
        """
        raw = self.get_scores(crawler_job_id=crawler_job_id)
        if not raw["available"]:
            info = {
                "enabled": True,
                "applied": False,
                "available": False,
                "status": raw["status"],
                "message": raw["message"],
                "source": raw["source"],
                "formula": raw["formula"],
                "job_id": raw["job_id"],
                "seed_url": raw["seed_url"],
                "node_count": raw["node_count"],
                "edge_count": raw["edge_count"],
                "dangling_nodes_count": raw["dangling_nodes_count"],
                "converged": raw["converged"],
                "iterations": raw["iterations"],
                "weight_sum": raw["weight_sum"],
                "matched_results_count": 0,
                "combination_formula": None,
            }
            return items, info

        pr_by_norm = {
            _normalize_url_key(url): score
            for url, score in raw["scores_by_url"].items()
        }
        max_pr = max(raw["scores_by_url"].values()) if raw["scores_by_url"] else 0.0
        matched_count = 0
        updated_items: List[Dict[str, Any]] = []

        for item in items:
            base_score = float(item["score"])
            pr_score = self.lookup_course_score(item["course"], pr_by_norm)
            if pr_score is not None and max_pr > 0.0:
                matched_count += 1
                combined = round(base_score * (1.0 + (pr_score / max_pr)), 6)
                updated_items.append({
                    **item,
                    "base_score": base_score,
                    "pagerank_score": round(pr_score, 6),
                    "score": combined,
                })
            else:
                updated_items.append({
                    **item,
                    "base_score": base_score,
                    "pagerank_score": None,
                    "score": base_score,
                })

        applied = matched_count > 0
        message = (
            raw["message"]
            + (
                f" Applied to {matched_count} matching course URL{'s' if matched_count != 1 else ''}."
                if applied
                else " No crawled URLs matched the returned Course Finder URLs, so original relevance order was preserved."
            )
        )

        info = {
            "enabled": True,
            "applied": applied,
            "available": True,
            "status": "applied" if applied else "no_catalog_overlap",
            "message": message,
            "source": raw["source"],
            "formula": raw["formula"],
            "job_id": raw["job_id"],
            "seed_url": raw["seed_url"],
            "node_count": raw["node_count"],
            "edge_count": raw["edge_count"],
            "dangling_nodes_count": raw["dangling_nodes_count"],
            "converged": raw["converged"],
            "iterations": raw["iterations"],
            "weight_sum": raw["weight_sum"],
            "matched_results_count": matched_count,
            "combination_formula": raw["combination_formula"] if applied else None,
        }
        return updated_items, info


# Shared singleton scorer backed by the live Site Crawler manager
PAGERANK_SCORER = SiteCrawlerPageRankScorer()

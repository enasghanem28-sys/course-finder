"""
Standalone Python HTTP Server for the Course Finder 2.0 IR Engine.

Runs on 127.0.0.1:5055 (or IR_PORT env var) using Python's ThreadingHTTPServer.
Exposes GET and POST endpoints for hybrid/semantic/BM25/TF-IDF/Boolean retrieval,
web crawling, SQLite embeddings synchronization, index inspection, and evaluation.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

from .course_content_extractor import (
    apply_educational_content_to_course,
    extract_course_educational_content,
)
from .crawler import ENABLED_SOURCE_IDS, CourseWebCrawler
from .dataset import DatasetManager
from .evaluation import EvaluationEngine
from .image_search import ImageSearchEngine
from .inverted_index import InvertedIndex
from .preprocessing import build_processed_document_text, preprocess_with_trace
from .query_processor import QueryProcessor
from .ranking import RankingEngine
from .retrieval import RetrievalEngine
from .link_analysis import handle_link_analysis_get, handle_link_analysis_post
from .pagerank_scorer import PAGERANK_SCORER
from .site_crawler_export import handle_site_crawler_get, handle_site_crawler_post


class IREngineService:
    """Thread-safe container holding the initialized IR pipeline components."""

    def __init__(self) -> None:
        self._lock = RLock()
        self.dataset = DatasetManager()
        self.index = InvertedIndex()
        self.index.build_or_load(self.dataset.get_all_courses())
        self.query_processor = QueryProcessor(self.index)
        self.retrieval = RetrievalEngine(self.index, self.query_processor, db=self.dataset.db)
        self.ranking = RankingEngine(self.dataset, self.query_processor, self.retrieval)
        self.evaluation = EvaluationEngine(self.dataset, self.query_processor, self.retrieval)
        self.crawler = CourseWebCrawler(db=self.dataset.db)
        self.image_engine = ImageSearchEngine(dataset_manager=self.dataset)
        self._eval_cache: Optional[Dict[str, Any]] = None

    def rebuild_after_corpus_change(self) -> None:
        with self._lock:
            self.dataset.reload()
            self.index.build(self.dataset.get_all_courses())
            self.index.save_to_disk()
            self.query_processor.refresh_vocab()
            self.retrieval.reload_embeddings()
            self._eval_cache = None

    def reload_embeddings_and_invalidate_eval(self) -> None:
        with self._lock:
            self.retrieval.reload_embeddings()
            self._eval_cache = None

    def get_evaluation(self, cutoff_k: int = 10) -> Dict[str, Any]:
        with self._lock:
            if cutoff_k == 10 and self._eval_cache is not None:
                return self._eval_cache
            report = self.evaluation.evaluate_all_models(cutoff_k=cutoff_k)
            if cutoff_k == 10:
                self._eval_cache = report
            return report


SERVICE = IREngineService()


class IRRequestHandler(BaseHTTPRequestHandler):
    """JSON HTTP request handler exposing Course Finder 2.0 IR engine capabilities."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[ir_engine] {self.address_string()} - {format % args}\n")

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_raw(
        self,
        status: int,
        content_type: str,
        body: bytes,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > 25 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        def param(name: str, default: str = "") -> str:
            vals = qs.get(name)
            return vals[0] if vals else default

        try:
            if path == "/health":
                self._send_json(200, {
                    "status": "ok",
                    "courses_indexed": self.service.index.num_docs,
                    "vocabulary_size": len(self.service.index.index),
                    "dense_embeddings": len(self.service.retrieval.course_embeddings),
                })
                return

            if path == "/api/home":
                self._send_json(200, {
                    "dataset_meta": self.service.dataset.dataset_meta,
                    "facets": self.service.dataset.get_facets(),
                    "recommended": self.service.dataset.get_recommended_courses(limit=4),
                    "recent": self.service.dataset.get_recent_courses(limit=4),
                    "index_stats": {
                        "total_documents": self.service.index.num_docs,
                        "vocabulary_size": len(self.service.index.index),
                        "total_postings": sum(len(p) for p in self.service.index.index.values()),
                        "dense_embeddings": len(self.service.retrieval.course_embeddings),
                    },
                })
                return

            if path == "/api/courses":
                res = self.service.ranking.search(
                    query="",
                    filters={
                        "category": param("category", "All"),
                        "difficulty": param("difficulty", "All"),
                        "provider": param("provider", "All"),
                        "price": param("price", "All"),
                        "language": param("language", "All"),
                        "source_type": param("source_type", "All"),
                        "max_weeks": param("max_weeks", ""),
                    },
                    sort_by=param("sort", "newest"),
                    limit=int(param("limit", "250")),
                )
                self._send_json(200, {
                    "dataset_meta": self.service.dataset.dataset_meta,
                    "facets": self.service.dataset.get_facets(),
                    "total": res["total_matches"],
                    "courses": [r["course"] for r in res["results"]],
                })
                return

            if path.startswith("/api/courses/"):
                course_id = unquote(path.split("/api/courses/", 1)[1]).strip()
                course = self.service.dataset.get_course(course_id)
                if not course or course.get("course_id") != course_id:
                    self._send_json(404, {"error": f"Course '{course_id}' not found"})
                    return
                sim_entries = self.service.retrieval.find_similar_courses(
                    course_id,
                    top_k=4,
                    course_map=self.service.dataset.course_map,
                )
                similar_courses = []
                for entry in sim_entries:
                    sim_course = self.service.dataset.get_course(entry["course_id"])
                    if sim_course:
                        similar_courses.append({
                            **sim_course,
                            "similarity_score": entry["similarity"],
                            "semantic_similarity": entry.get("semantic_similarity"),
                            "lexical_similarity": entry.get("lexical_similarity"),
                            "shared_skills": entry.get("shared_skills", []),
                            "shared_topics": entry.get("shared_topics", []),
                        })
                self._send_json(200, {
                    "course": course,
                    "similar_courses": similar_courses,
                })
                return

            if path == "/api/search":
                q = param("q", "")
                model = param("model", "hybrid")
                compare = param("compare", "false").lower() == "true"
                expand = param("expand", "true").lower() == "true"
                cross_language = param("cross_language", "false").lower() == "true"
                fusion = param("fusion", "rrf")
                sort_by = param("sort", "relevance")
                page = int(param("page", "1"))
                page_size = int(param("page_size", "15"))
                use_pagerank = param("use_pagerank", "false").lower() == "true"
                crawler_job_id = param("crawler_job_id", "") or None
                filters = {
                    "category": param("category", "All"),
                    "difficulty": param("difficulty", "All"),
                    "provider": param("provider", "All"),
                    "price": param("price", "All"),
                    "language": param("language", "All"),
                    "source_type": param("source_type", "All"),
                    "max_weeks": param("max_weeks", ""),
                }
                result = self.service.ranking.search(
                    query=q,
                    model=model,
                    filters=filters,
                    sort_by=sort_by,
                    compare_models=compare,
                    expand_query=expand,
                    fusion=fusion,
                    cross_language=cross_language,
                    page=page,
                    page_size=page_size,
                    use_pagerank=use_pagerank,
                    crawler_job_id=crawler_job_id,
                )
                result["facets"] = self.service.dataset.get_facets()
                self._send_json(200, result)
                return

            if path == "/api/suggest":
                q = param("q", "")
                suggestions = self.service.query_processor.get_autocomplete_suggestions(
                    q,
                    limit=8,
                    courses=self.service.dataset.courses,
                )
                spelling = self.service.query_processor.check_spelling(q)
                self._send_json(200, {
                    "query": q,
                    "suggestions": suggestions,
                    "spelling": spelling,
                })
                return

            if path == "/api/evaluation":
                cutoff_k = int(param("k", "10"))
                self._send_json(200, self.service.get_evaluation(cutoff_k=cutoff_k))
                return

            if path == "/api/index-stats":
                inspect_q = param("term", "")
                payload: Dict[str, Any] = {
                    "stats": self.service.index.get_stats(),
                }
                if inspect_q:
                    payload["trace"] = preprocess_with_trace(inspect_q)
                    payload["term_inspection"] = self.service.index.inspect_term(inspect_q)
                self._send_json(200, payload)
                return

            if path == "/api/crawl/logs":
                logs = self.service.dataset.db.get_crawl_logs(limit=30)
                self._send_json(200, {
                    "logs": logs,
                    "dataset_meta": self.service.dataset.dataset_meta,
                })
                return

            if path == "/api/platforms":
                logs = self.service.dataset.db.get_crawl_logs(limit=60)
                latest_by_domain = {}
                for l in logs:
                    if l["source_domain"] not in latest_by_domain:
                        latest_by_domain[l["source_domain"]] = l
                platforms = []
                for p in CourseWebCrawler.get_platform_registry():
                    last_log = latest_by_domain.get(p["domain"])
                    platforms.append({
                        **p,
                        "last_crawl_date": last_log["finished_at"] if last_log else None,
                        "last_status": last_log["status"] if last_log else ("Ready" if p["enabled"] else "Disabled"),
                        "last_added": last_log["courses_added"] if last_log else 0,
                        "last_updated": last_log["courses_updated"] if last_log else 0,
                    })
                self._send_json(200, {"platforms": platforms})
                return

            if path == "/api/analytics":
                history_path = Path(__file__).resolve().parent.parent / "data" / "search_history.json"
                history_items: List[Dict[str, Any]] = []
                if history_path.exists():
                    try:
                        with open(history_path, "r", encoding="utf-8") as f:
                            parsed_hist = json.load(f)
                        if isinstance(parsed_hist, list):
                            history_items = parsed_hist
                    except Exception:
                        pass
                analytics = self.service.dataset.db.get_analytics(search_history=history_items)
                self._send_json(200, analytics)
                return

            if path == "/api/embeddings/pending":
                model_name = param("model_name", "Xenova/all-MiniLM-L6-v2")
                missing_ids = self.service.dataset.db.get_missing_course_embedding_ids(model_name)
                pending_courses = []
                for cid in missing_ids:
                    c = self.service.dataset.get_course(cid)
                    if c:
                        text = (
                            f"{c['title']}. Category: {c['category']}. "
                            f"Topics: {', '.join(c.get('topics', []))}. "
                            f"Skills: {', '.join(c.get('skills', []))}. "
                            f"{c['description']}"
                        )
                        pending_courses.append({"course_id": cid, "text": text})

                existing_q_vecs = self.service.dataset.db.load_query_embeddings()
                pending_queries = [
                    j["query"]
                    for j in self.service.dataset.relevance_judgments
                    if j["query"] not in existing_q_vecs
                ]
                self._send_json(200, {
                    "model_name": model_name,
                    "pending_courses": pending_courses,
                    "pending_queries": pending_queries,
                })
                return

            if path == "/api/images":
                q = param("q", "")
                size = param("size", "all")
                image_type = param("type", "all")
                color = param("color", "all")
                source = param("source", "all")
                rights = param("rights", "all")
                sort_by = param("sort", "relevance")
                page = int(param("page", "1"))
                page_size = int(param("page_size", "24"))
                res = self.service.image_engine.search_images(
                    query=q,
                    size=size,
                    image_type=image_type,
                    color=color,
                    source=source,
                    rights=rights,
                    sort_by=sort_by,
                    page=page,
                    page_size=page_size,
                )
                self._send_json(200, res)
                return

            if path == "/api/images/related":
                title = param("title", "")
                image_id = param("id", "")
                related_url = param("related_url", "")
                limit = max(1, min(int(param("limit", "8")), 16))
                res = self.service.image_engine.get_related_images(
                    title=title,
                    image_id=image_id,
                    related_api_url=related_url,
                    limit=limit,
                )
                self._send_json(200, res)
                return

            if path == "/api/vertical-search":
                q = param("q", "")
                tab = param("tab", "videos")
                page = int(param("page", "1"))
                page_size = int(param("page_size", "12"))
                res = self.service.image_engine.search_vertical(
                    query=q,
                    tab=tab,
                    page=page,
                    page_size=page_size,
                )
                self._send_json(200, res)
                return

            if path == "/api/pagerank/status":
                crawler_job_id = param("job_id", "") or None
                status_payload = PAGERANK_SCORER.get_public_status(
                    crawler_job_id=crawler_job_id,
                    courses=self.service.dataset.get_all_courses(),
                )
                self._send_json(200, status_payload)
                return

            if path.startswith("/api/link-analysis/"):
                la_res = handle_link_analysis_get(path, qs, self.service)
                if la_res is not None:
                    self._send_json(la_res[0], la_res[1])
                    return

            if path.startswith("/api/site-crawler/"):
                sc_res = handle_site_crawler_get(path, qs)
                if sc_res is not None:
                    self._send_raw(sc_res[0], sc_res[1], sc_res[2], sc_res[3])
                    return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        try:
            body = self._read_json_body()

            if path == "/api/search":
                q = str(body.get("q", ""))
                model = str(body.get("model", "hybrid"))
                compare = bool(body.get("compare", False))
                expand = bool(body.get("expand", True))
                cross_language = bool(body.get("cross_language", False))
                fusion = str(body.get("fusion", "rrf"))
                sort_by = str(body.get("sort", "relevance"))
                page = int(body.get("page", 1))
                page_size = int(body.get("page_size", 15))
                use_pagerank = bool(body.get("use_pagerank", False))
                raw_job_id = body.get("crawler_job_id")
                crawler_job_id = str(raw_job_id).strip() if raw_job_id else None
                query_embedding: Optional[List[float]] = body.get("query_embedding")
                filters = body.get("filters") or {}

                result = self.service.ranking.search(
                    query=q,
                    model=model,
                    filters=filters,
                    sort_by=sort_by,
                    compare_models=compare,
                    expand_query=expand,
                    fusion=fusion,
                    cross_language=cross_language,
                    query_embedding=query_embedding,
                    page=page,
                    page_size=page_size,
                    use_pagerank=use_pagerank,
                    crawler_job_id=crawler_job_id,
                )
                result["facets"] = self.service.dataset.get_facets()
                self._send_json(200, result)
                return

            if path == "/api/suggest":
                q = str(body.get("q", ""))
                limit = max(1, min(int(body.get("limit", 8)), 15))
                query_embedding: Optional[List[float]] = body.get("query_embedding")
                history_queries = body.get("history_queries") or []

                semantic_scores: Optional[Dict[str, float]] = None
                if isinstance(query_embedding, list) and len(query_embedding) > 0 and self.service.retrieval.course_embeddings:
                    q_norm = sum(x * x for x in query_embedding) ** 0.5
                    if q_norm > 0.0:
                        q_unit = [x / q_norm for x in query_embedding]
                        semantic_scores = {
                            cid: sum(a * b for a, b in zip(q_unit, vec))
                            for cid, vec in self.service.retrieval.course_embeddings.items()
                        }

                suggestions = self.service.query_processor.get_autocomplete_suggestions(
                    q,
                    limit=limit,
                    courses=self.service.dataset.courses,
                    semantic_scores=semantic_scores,
                    history_queries=history_queries,
                )
                spelling = self.service.query_processor.check_spelling(q)
                self._send_json(200, {
                    "query": q,
                    "suggestions": suggestions,
                    "spelling": spelling,
                })
                return

            if path == "/api/crawl":
                sources = body.get("sources") or ["coursera", "udacity", "edx", "mit_ocw", "stanford_see", "harvard_pll"]
                clean_sources = [s for s in sources if isinstance(s, str) and s in ENABLED_SOURCE_IDS]
                if not clean_sources:
                    self._send_json(400, {"error": "No valid verified crawler sources specified"})
                    return
                limit = max(1, min(int(body.get("limit_per_source", 10)), 30))
                crawl_result = self.service.crawler.run_crawl(
                    sources=clean_sources,
                    limit_per_source=limit,
                )
                self.service.rebuild_after_corpus_change()
                self._send_json(200, {
                    "total_added": crawl_result["total_added"],
                    "total_updated": crawl_result.get("total_updated", 0),
                    "reports": crawl_result["reports"],
                    "new_courses": [
                        {
                            "course_id": c["course_id"],
                            "title": c["title"],
                            "provider": c["provider"],
                            "category": c["category"],
                            "course_url": c["course_url"],
                        }
                        for c in crawl_result["new_courses"]
                    ],
                    "dataset_meta": self.service.dataset.dataset_meta,
                })
                return

            if path == "/api/embeddings/sync":
                model_name = str(body.get("model_name", "Xenova/all-MiniLM-L6-v2"))
                now = datetime.now(timezone.utc).isoformat()
                course_items = body.get("courses") or []
                query_items = body.get("queries") or []
                saved_courses = self.service.dataset.db.save_course_embeddings(course_items, model_name, now)
                saved_queries = self.service.dataset.db.save_query_embeddings(query_items, model_name, now)
                self.service.reload_embeddings_and_invalidate_eval()
                self._send_json(200, {
                    "saved_courses": saved_courses,
                    "saved_queries": saved_queries,
                    "total_dense_embeddings": len(self.service.retrieval.course_embeddings),
                })
                return

            if path.startswith("/api/courses/") and path.endswith("/extract-content"):
                raw_mid = path[len("/api/courses/") : -len("/extract-content")].strip("/")
                course_id = unquote(raw_mid).strip()
                course = self.service.dataset.db.get_course_by_id(course_id)
                if not course or course.get("course_id") != course_id:
                    self._send_json(404, {"error": f"Course '{course_id}' not found"})
                    return
                source_url = course.get("source_url") or course.get("course_url", "")
                max_lectures = max(1, min(int(body.get("max_lectures", 6)), 12))
                max_readings = max(1, min(int(body.get("max_readings", 5)), 10))
                payload = extract_course_educational_content(
                    source_url,
                    provider=course.get("provider", ""),
                    raw_html="",
                    max_lectures=max_lectures,
                    max_readings=max_readings,
                    delay_seconds=0.25,
                )
                updated_course = dict(course)
                apply_educational_content_to_course(updated_course, payload)
                new_search_content = build_processed_document_text(updated_course)
                self.service.dataset.db.update_course_educational_content(
                    course_id=course_id,
                    modules=updated_course["modules"],
                    readings=updated_course["readings"],
                    videos=updated_course["videos"],
                    transcripts=updated_course["transcripts"],
                    content_metadata=updated_course["content_metadata"],
                    search_content=new_search_content,
                )
                self.service.rebuild_after_corpus_change()
                refreshed = self.service.dataset.get_course(course_id)
                self._send_json(200, {"course": refreshed})
                return

            if path.startswith("/api/link-analysis/"):
                la_res = handle_link_analysis_post(path, body if isinstance(body, dict) else {})
                if la_res is not None:
                    self._send_json(la_res[0], la_res[1])
                    return

            if path.startswith("/api/site-crawler/"):
                sc_res = handle_site_crawler_post(path, body if isinstance(body, dict) else {})
                if sc_res is not None:
                    self._send_raw(sc_res[0], sc_res[1], sc_res[2], sc_res[3])
                    return

            self._send_json(404, {"error": f"Unknown POST endpoint: {path}"})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    @property
    def service(self) -> IREngineService:
        return SERVICE


def main() -> None:
    host = os.environ.get("IR_HOST", "127.0.0.1")
    port = int(os.environ.get("IR_PORT", "5055"))
    server = ThreadingHTTPServer((host, port), IRRequestHandler)
    print(f"Course Finder Python IR Engine listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

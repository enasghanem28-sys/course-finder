"""
Ranking Engine Module for Course Finder 2.0.

Combines retrieval model scores (Hybrid, Semantic, BM25, Cosine, VSM, TF-IDF, Boolean)
with metadata filtering (category, difficulty, platform, price, language, source_type, max_weeks),
pagination, sorting, score explainability, query expansion, and multi-model ranking comparison.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

from .dataset import DatasetManager
from .pagerank_scorer import PAGERANK_SCORER
from .query_processor import QueryProcessor
from .retrieval import RetrievalEngine


class RankingEngine:
    """Orchestrates query processing, retrieval, filtering, pagination, sorting, and comparison."""

    def __init__(
        self,
        dataset: DatasetManager,
        query_processor: QueryProcessor,
        retrieval: RetrievalEngine,
    ) -> None:
        self.dataset = dataset
        self.query_processor = query_processor
        self.retrieval = retrieval

    @staticmethod
    def _matches_filters(course: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        cat = filters.get("category")
        if cat and cat != "All" and (course.get("category") or "").lower() != cat.lower():
            return False

        diff = filters.get("difficulty")
        if diff and diff != "All" and (course.get("difficulty") or "").lower() != diff.lower():
            return False

        prov = filters.get("provider")
        if prov and prov != "All" and (course.get("provider") or "").lower() != prov.lower():
            return False

        price = filters.get("price")
        if price and price != "All" and (course.get("price") or "").lower() != price.lower():
            return False

        lang = filters.get("language")
        if lang and lang != "All":
            course_lang = (course.get("language") or course.get("detected_language") or "").lower()
            if course_lang != lang.lower():
                return False

        src = filters.get("source_type")
        if src and src != "All" and (course.get("source_type") or "crawled").lower() != src.lower():
            return False

        max_weeks = filters.get("max_weeks")
        if max_weeks is not None and max_weeks != "":
            try:
                mw = int(max_weeks)
                dw = course.get("duration_weeks")
                if mw > 0 and (dw is None or dw > mw):
                    return False
            except ValueError:
                pass

        return True

    @staticmethod
    def _sort_results(items: List[Dict[str, Any]], sort_by: str) -> List[Dict[str, Any]]:
        if sort_by == "newest":
            return sorted(
                items,
                key=lambda x: (x["course"].get("crawled_at") or x["course"].get("added_at") or "", x["score"]),
                reverse=True,
            )
        if sort_by == "duration_asc":
            return sorted(
                items,
                key=lambda x: (
                    1 if x["course"].get("duration_weeks") is None else 0,
                    x["course"].get("duration_weeks") or 9999,
                    -x["score"],
                ),
            )
        if sort_by == "duration_desc":
            return sorted(
                items,
                key=lambda x: (
                    1 if x["course"].get("duration_weeks") is None else 0,
                    -(x["course"].get("duration_weeks") or 0),
                    -x["score"],
                ),
            )
        if sort_by == "rating":
            return sorted(
                items,
                key=lambda x: (
                    1 if x["course"].get("rating") is None else 0,
                    -(x["course"].get("rating") or 0.0),
                    -x["score"],
                ),
            )
        if sort_by == "price_asc":
            return sorted(
                items,
                key=lambda x: (
                    1 if x["course"].get("price_amount") is None else 0,
                    x["course"].get("price_amount") if x["course"].get("price_amount") is not None else 999999.0,
                    -x["score"],
                ),
            )
        if sort_by == "title":
            return sorted(items, key=lambda x: (x["course"].get("title") or "").lower())
        return sorted(
            items,
            key=lambda x: (
                -x["score"],
                -(x["course"].get("rating") if x["course"].get("rating") is not None else 0.0),
                -(x["course"].get("enrolled_students") if x["course"].get("enrolled_students") is not None else 0),
            ),
        )

    def search(
        self,
        query: str = "",
        model: str = "hybrid",
        filters: Optional[Dict[str, Any]] = None,
        sort_by: str = "relevance",
        compare_models: bool = False,
        expand_query: bool = False,
        fusion: str = "rrf",
        cross_language: bool = False,
        query_embedding: Optional[List[float]] = None,
        page: int = 1,
        page_size: int = 20,
        limit: Optional[int] = None,
        use_pagerank: bool = False,
        crawler_job_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        filters = filters or {}
        clean_query = (query or "").strip()
        page = max(1, int(page))
        page_size = max(1, min(int(page_size), 200))

        # Browse-only mode when query is empty
        if not clean_query:
            filtered = [
                {
                    "course": c,
                    "score": 0.0,
                    "rank": idx + 1,
                    "matched_terms": [],
                    "hybrid_detail": None,
                }
                for idx, c in enumerate(self.dataset.get_all_courses())
                if self._matches_filters(c, filters)
            ]
            sorted_items = self._sort_results(filtered, sort_by if sort_by != "relevance" else "newest")
            for idx, item in enumerate(sorted_items):
                item["rank"] = idx + 1

            total_matches = len(sorted_items)
            if limit is not None:
                paged = sorted_items[:limit]
                total_pages = 1
            else:
                total_pages = max(1, math.ceil(total_matches / page_size))
                start = (page - 1) * page_size
                paged = sorted_items[start : start + page_size]

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "query": "",
                "model": model,
                "total_matches": total_matches,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "response_time_ms": elapsed_ms,
                "results": paged,
                "pipeline": None,
                "expanded_terms": [],
                "spelling": {"has_correction": False, "corrected_query": "", "corrections": []},
                "related_keywords": [],
                "model_comparison": None,
                "semantic_backend": None,
                "fusion_method": fusion if model == "hybrid" else None,
                "cross_language": cross_language,
            }

        pq = self.query_processor.process_query(clean_query, expand=expand_query)
        q_lang = pq.get("detected_language", "Unknown")

        ret = self.retrieval.retrieve(
            clean_query,
            model=model,
            processed_query=pq,
            query_embedding=query_embedding,
            fusion=fusion,
        )
        scores = ret["scores"]
        breakdowns = ret["breakdowns"]
        hybrid_details = ret.get("hybrid_details", {})

        explicit_lang_filter = filters.get("language") and filters.get("language") != "All"

        matched_items: List[Dict[str, Any]] = []
        for doc_id, score in scores.items():
            course = self.dataset.get_course(doc_id)
            if not course or not self._matches_filters(course, filters):
                continue

            # Keep same-language relevance strict unless cross_language is explicitly enabled
            # or the document shares direct lexical stems with the query
            if (
                not cross_language
                and not explicit_lang_filter
                and q_lang in ("Arabic", "English")
                and model in ("semantic", "hybrid")
                and not breakdowns.get(doc_id)
            ):
                c_lang = course.get("language") or course.get("detected_language") or ""
                if c_lang and c_lang != "Multilingual" and c_lang != q_lang:
                    continue

            matched_items.append({
                "course": course,
                "score": score,
                "matched_terms": breakdowns.get(doc_id, []),
                "hybrid_detail": hybrid_details.get(doc_id),
            })

        pagerank_info: Optional[Dict[str, Any]] = None
        if use_pagerank:
            matched_items, pagerank_info = PAGERANK_SCORER.apply_to_course_results(
                matched_items,
                crawler_job_id=crawler_job_id,
            )

        sorted_items = self._sort_results(matched_items, sort_by)
        for idx, item in enumerate(sorted_items):
            item["rank"] = idx + 1

        total_matches = len(sorted_items)
        if limit is not None:
            paged_results = sorted_items[:limit]
            total_pages = 1
        else:
            total_pages = max(1, math.ceil(total_matches / page_size))
            start = (page - 1) * page_size
            paged_results = sorted_items[start : start + page_size]

        comparison = None
        if compare_models:
            comparison = self._build_model_comparison(
                clean_query, pq, filters, query_embedding=query_embedding, fusion=fusion, top_n=8
            )

        related_keywords = self.query_processor.get_related_keywords(pq["positive_stems"], limit=8)

        spelling = pq["spelling"]
        if spelling["has_correction"]:
            alt_pq = self.query_processor.process_query(spelling["corrected_query"])
            alt_ret = self.retrieval.retrieve(spelling["corrected_query"], model="bm25", processed_query=alt_pq)
            spelling["corrected_result_count"] = len(alt_ret["scores"])

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return {
            "query": clean_query,
            "model": ret["model"],
            "has_boolean": pq["has_boolean"],
            "total_matches": total_matches,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "response_time_ms": elapsed_ms,
            "results": paged_results,
            "pipeline": pq["trace"],
            "expanded_terms": pq["expanded_terms"],
            "spelling": spelling,
            "related_keywords": related_keywords,
            "model_comparison": comparison,
            "semantic_backend": ret.get("semantic_backend"),
            "fusion_method": ret.get("fusion_method"),
            "cross_language": cross_language,
            "use_pagerank": bool(use_pagerank),
            "pagerank_info": pagerank_info,
        }

    def _build_model_comparison(
        self,
        clean_query: str,
        pq: Dict[str, Any],
        filters: Dict[str, Any],
        query_embedding: Optional[List[float]] = None,
        fusion: str = "rrf",
        top_n: int = 8,
    ) -> Dict[str, Any]:
        """Compare top-N ranked lists across Hybrid, Semantic, BM25, Cosine, VSM, and TF-IDF."""
        models_out: Dict[str, List[Dict[str, Any]]] = {}
        for m in ("hybrid", "semantic", "bm25", "cosine", "vsm", "tfidf"):
            r = self.retrieval.retrieve(
                clean_query,
                model=m,
                processed_query=pq,
                query_embedding=query_embedding,
                fusion=fusion,
            )
            items = []
            for doc_id, score in r["scores"].items():
                course = self.dataset.get_course(doc_id)
                if course and self._matches_filters(course, filters):
                    items.append({
                        "course_id": doc_id,
                        "title": course["title"],
                        "category": course["category"],
                        "provider": course["provider"],
                        "score": score,
                    })
            items.sort(key=lambda x: (-x["score"], x["course_id"]))
            for idx, it in enumerate(items[:top_n]):
                it["rank"] = idx + 1
            models_out[m] = items[:top_n]
        return models_out

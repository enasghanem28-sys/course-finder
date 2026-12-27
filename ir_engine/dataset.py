"""
Dataset Management Module for Course Finder.

Uses SQLite (data/courses.db via DatabaseManager) as the primary structured catalog store,
seeded automatically from verified crawled courses in data/crawled_courses.json when empty.
Keeps original_content / original_html and separated search_content (processed_text), manages
benchmark relevance judgments, and exposes catalog facets including platforms, categories,
languages, and extraction statuses.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from .database import DatabaseManager
from .preprocessing import build_processed_document_text, detect_language


DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class DatasetManager:
    """Manages SQLite-backed loading, querying, and faceting of the verified course catalog."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        db: Optional[DatabaseManager] = None,
    ) -> None:
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.db = db or DatabaseManager(self.data_dir / "courses.db")
        self.courses: List[Dict[str, Any]] = []
        self.course_map: Dict[str, Dict[str, Any]] = {}
        self.dataset_meta: Dict[str, Any] = {}
        self.relevance_judgments: List[Dict[str, Any]] = []
        self._load()

    def _seed_if_empty(self) -> None:
        existing_count = self.db.count_courses()
        if existing_count > 0:
            return

        crawled_path = self.data_dir / "crawled_courses.json"
        seed_courses: List[Dict[str, Any]] = []

        if crawled_path.exists():
            try:
                with open(crawled_path, "r", encoding="utf-8") as f:
                    crawled_payload = json.load(f)
                for c in crawled_payload.get("courses", []):
                    c_copy = dict(c)
                    c_copy["is_synthetic"] = False
                    c_copy["source_type"] = "crawled"
                    if not c_copy.get("detected_language"):
                        c_copy["detected_language"] = detect_language(
                            f"{c_copy.get('title', '')} {c_copy.get('original_content') or c_copy.get('description', '')}"
                        )
                    if not c_copy.get("search_content") and not c_copy.get("processed_text"):
                        proc = build_processed_document_text(c_copy)
                        c_copy["processed_text"] = proc
                        c_copy["search_content"] = proc
                    seed_courses.append(c_copy)
            except Exception:
                pass

        if seed_courses:
            self.db.upsert_courses(seed_courses)

    def _load(self) -> None:
        self._seed_if_empty()
        self.courses = self.db.get_all_courses()
        self.course_map = {c["course_id"]: c for c in self.courses}

        synthetic_count = sum(1 for c in self.courses if c.get("is_synthetic", False))
        crawled_count = len(self.courses) - synthetic_count
        providers = sorted({c["provider"] for c in self.courses if c.get("provider")})
        self.dataset_meta = {
            "dataset_name": "Course Finder Verified Multilingual Catalog (SQLite)",
            "is_synthetic": crawled_count == 0 and synthetic_count > 0,
            "notice": (
                f"Indexed {len(self.courses)} verified Computer Science courses in SQLite across "
                f"{len(providers)} educational platforms (Coursera, Udacity, edX, MIT OCW, Stanford SEE, Harvard PLL)."
            ),
            "total_courses": len(self.courses),
            "crawled_courses": crawled_count,
            "synthetic_courses": synthetic_count,
        }

        rel_path = self.data_dir / "relevance_judgments.json"
        if rel_path.exists():
            with open(rel_path, "r", encoding="utf-8") as f:
                rel_payload = json.load(f)
            self.relevance_judgments = rel_payload.get("queries", [])

    def reload(self) -> None:
        """Reload courses from SQLite after crawling or updates."""
        self._load()

    def get_all_courses(self) -> List[Dict[str, Any]]:
        return self.courses

    def get_course(self, course_id: str) -> Optional[Dict[str, Any]]:
        return self.course_map.get(course_id) or self.db.get_course_by_id(course_id)

    def get_recommended_courses(self, limit: int = 4) -> List[Dict[str, Any]]:
        recommended = [c for c in self.courses if c.get("recommended") or not c.get("is_synthetic", False)]
        recommended.sort(
            key=lambda c: (
                0 if not c.get("is_synthetic", False) else 1,
                -(c.get("rating") if c.get("rating") is not None else 0.0),
                -(c.get("enrolled_students") if c.get("enrolled_students") is not None else 0),
            )
        )
        return recommended[:limit]

    def get_recent_courses(self, limit: int = 4) -> List[Dict[str, Any]]:
        recent = sorted(self.courses, key=lambda c: c.get("crawled_at") or c.get("added_at", ""), reverse=True)
        return recent[:limit]

    def get_facets(self) -> Dict[str, Any]:
        cat_counts = Counter(c["category"] for c in self.courses if c.get("category"))
        diff_counts = Counter(c["difficulty"] for c in self.courses if c.get("difficulty"))
        prov_counts = Counter(c["provider"] for c in self.courses if c.get("provider"))
        price_counts = Counter(c["price"] for c in self.courses if c.get("price"))
        lang_counts = Counter(
            (c.get("language") or c.get("detected_language") or "Not Available")
            for c in self.courses
        )
        source_counts = Counter(c.get("source_type", "crawled") for c in self.courses)

        return {
            "categories": [
                {"name": name, "count": count}
                for name, count in sorted(cat_counts.items(), key=lambda x: (-x[1], x[0]))
            ],
            "difficulties": [
                {"name": d, "count": diff_counts.get(d, 0)}
                for d in ["Beginner", "Intermediate", "Advanced"]
                if diff_counts.get(d, 0) > 0
            ],
            "providers": [
                {"name": name, "count": count}
                for name, count in sorted(prov_counts.items(), key=lambda x: (-x[1], x[0]))
            ],
            "prices": [
                {"name": p, "count": price_counts.get(p, 0)}
                for p in ["Free", "Paid"]
                if price_counts.get(p, 0) > 0
            ],
            "languages": [
                {"name": name, "count": count}
                for name, count in sorted(lang_counts.items(), key=lambda x: (-x[1], x[0]))
            ],
            "sources": [
                {"name": name, "count": count}
                for name, count in sorted(source_counts.items(), key=lambda x: (-x[1], x[0]))
            ],
            "durations": [
                {"label": "Up to 4 weeks", "max_weeks": 4},
                {"label": "Up to 6 weeks", "max_weeks": 6},
                {"label": "Up to 8 weeks", "max_weeks": 8},
                {"label": "Up to 12 weeks", "max_weeks": 12},
            ],
        }

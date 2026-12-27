"""
SQLite Persistence Layer for Course Finder.

Stores:
- courses: Complete original course content, HTML/structural blocks, exact source/canonical URLs,
           nullable verified metadata, content_hash, extraction_status, and separated search_content
- course_embeddings: Dense Sentence Transformer (384-d) vectors per course
- query_embeddings: Cached query vectors (e.g. benchmark evaluation queries)
- crawl_logs: Web crawler execution audit log (discovered, extracted, added, updated, skipped, failed)
- search_history: User search query audit log
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "courses.db"

MIGRATION_COLUMNS: Dict[str, str] = {
    "prerequisites": "TEXT NOT NULL DEFAULT ''",
    "instructors_json": "TEXT NOT NULL DEFAULT '[]'",
    "original_html": "TEXT NOT NULL DEFAULT ''",
    "original_content": "TEXT NOT NULL DEFAULT ''",
    "content_blocks_json": "TEXT NOT NULL DEFAULT '[]'",
    "search_content": "TEXT NOT NULL DEFAULT ''",
    "source_url": "TEXT NOT NULL DEFAULT ''",
    "canonical_url": "TEXT NOT NULL DEFAULT ''",
    "detected_language": "TEXT NOT NULL DEFAULT ''",
    "detected_encoding": "TEXT NOT NULL DEFAULT 'utf-8'",
    "extraction_timestamp": "TEXT",
    "content_hash": "TEXT NOT NULL DEFAULT ''",
    "extraction_status": "TEXT NOT NULL DEFAULT 'complete'",
    "metadata_availability_json": "TEXT NOT NULL DEFAULT '{}'",
    "platform_logo": "TEXT NOT NULL DEFAULT ''",
    "learning_objectives_json": "TEXT NOT NULL DEFAULT '[]'",
    "syllabus_json": "TEXT NOT NULL DEFAULT '[]'",
    "review_count": "INTEGER",
    "course_updated_at": "TEXT",
    "modules_json": "TEXT NOT NULL DEFAULT '[]'",
    "readings_json": "TEXT NOT NULL DEFAULT '[]'",
    "videos_json": "TEXT NOT NULL DEFAULT '[]'",
    "transcripts_json": "TEXT NOT NULL DEFAULT '[]'",
    "content_metadata_json": "TEXT NOT NULL DEFAULT '{}'",
}

CRAWL_LOG_MIGRATIONS: Dict[str, str] = {
    "courses_extracted": "INTEGER NOT NULL DEFAULT 0",
    "courses_updated": "INTEGER NOT NULL DEFAULT 0",
    "failed_extractions": "INTEGER NOT NULL DEFAULT 0",
}


class DatabaseManager:
    """Thread-safe SQLite manager using parameterized queries exclusively."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=DELETE;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS courses (
                    course_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    original_html TEXT NOT NULL DEFAULT '',
                    original_content TEXT NOT NULL DEFAULT '',
                    content_blocks_json TEXT NOT NULL DEFAULT '[]',
                    processed_text TEXT NOT NULL DEFAULT '',
                    search_content TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'Computer Science',
                    subcategory TEXT NOT NULL DEFAULT '',
                    topics_json TEXT NOT NULL DEFAULT '[]',
                    skills_json TEXT NOT NULL DEFAULT '[]',
                    learning_objectives_json TEXT NOT NULL DEFAULT '[]',
                    syllabus_json TEXT NOT NULL DEFAULT '[]',
                    prerequisites TEXT NOT NULL DEFAULT '',
                    instructors_json TEXT NOT NULL DEFAULT '[]',
                    difficulty TEXT,
                    provider TEXT NOT NULL,
                    platform_logo TEXT NOT NULL DEFAULT '',
                    duration TEXT,
                    duration_weeks INTEGER,
                    price TEXT,
                    price_amount REAL,
                    language TEXT,
                    detected_language TEXT NOT NULL DEFAULT '',
                    detected_encoding TEXT NOT NULL DEFAULT 'utf-8',
                    course_url TEXT NOT NULL,
                    source_url TEXT NOT NULL DEFAULT '',
                    canonical_url TEXT NOT NULL DEFAULT '',
                    is_synthetic INTEGER NOT NULL DEFAULT 0,
                    source_type TEXT NOT NULL DEFAULT 'crawled',
                    added_at TEXT NOT NULL DEFAULT '',
                    recommended INTEGER NOT NULL DEFAULT 0,
                    rating REAL,
                    review_count INTEGER,
                    enrolled_students INTEGER,
                    crawled_at TEXT,
                    extraction_timestamp TEXT,
                    course_updated_at TEXT,
                    content_hash TEXT NOT NULL DEFAULT '',
                    extraction_status TEXT NOT NULL DEFAULT 'complete',
                    metadata_availability_json TEXT NOT NULL DEFAULT '{}',
                    modules_json TEXT NOT NULL DEFAULT '[]',
                    readings_json TEXT NOT NULL DEFAULT '[]',
                    videos_json TEXT NOT NULL DEFAULT '[]',
                    transcripts_json TEXT NOT NULL DEFAULT '[]',
                    content_metadata_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_courses_category ON courses(category);
                CREATE INDEX IF NOT EXISTS idx_courses_provider ON courses(provider);
                CREATE INDEX IF NOT EXISTS idx_courses_url ON courses(course_url);
                CREATE INDEX IF NOT EXISTS idx_courses_lang ON courses(language);

                CREATE TABLE IF NOT EXISTS course_embeddings (
                    course_id TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    vector_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS query_embeddings (
                    query_text TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    vector_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS crawl_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_name TEXT NOT NULL,
                    source_domain TEXT NOT NULL,
                    status TEXT NOT NULL,
                    urls_discovered INTEGER NOT NULL DEFAULT 0,
                    courses_extracted INTEGER NOT NULL DEFAULT 0,
                    courses_added INTEGER NOT NULL DEFAULT 0,
                    courses_updated INTEGER NOT NULL DEFAULT 0,
                    courses_skipped INTEGER NOT NULL DEFAULT 0,
                    failed_extractions INTEGER NOT NULL DEFAULT 0,
                    errors_json TEXT NOT NULL DEFAULT '[]',
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS search_history (
                    id TEXT PRIMARY KEY,
                    query TEXT NOT NULL,
                    corrected_query TEXT,
                    model TEXT NOT NULL,
                    filters_json TEXT NOT NULL DEFAULT '{}',
                    total_matches INTEGER NOT NULL DEFAULT 0,
                    top_score REAL NOT NULL DEFAULT 0.0,
                    search_type TEXT NOT NULL DEFAULT 'text',
                    timestamp TEXT NOT NULL
                );
                """
            )
            table_info = conn.execute("PRAGMA table_info(courses)").fetchall()
            existing_cols = {r["name"] for r in table_info}
            for col_name, col_def in MIGRATION_COLUMNS.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE courses ADD COLUMN {col_name} {col_def}")

            # Refresh table_info and migrate away legacy NOT NULL constraints on nullable fields
            table_info = conn.execute("PRAGMA table_info(courses)").fetchall()
            nullable_fields = {
                "difficulty",
                "duration",
                "duration_weeks",
                "price",
                "price_amount",
                "language",
                "rating",
                "review_count",
                "enrolled_students",
            }
            needs_nullable_migration = any(
                r["name"] in nullable_fields and int(r["notnull"]) == 1
                for r in table_info
            )
            if needs_nullable_migration:
                conn.execute("PRAGMA foreign_keys=OFF;")
                conn.executescript(
                    """
                    CREATE TABLE courses_v2 (
                        course_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        description TEXT NOT NULL,
                        original_html TEXT NOT NULL DEFAULT '',
                        original_content TEXT NOT NULL DEFAULT '',
                        content_blocks_json TEXT NOT NULL DEFAULT '[]',
                        processed_text TEXT NOT NULL DEFAULT '',
                        search_content TEXT NOT NULL DEFAULT '',
                        category TEXT NOT NULL DEFAULT 'Computer Science',
                        subcategory TEXT NOT NULL DEFAULT '',
                        topics_json TEXT NOT NULL DEFAULT '[]',
                        skills_json TEXT NOT NULL DEFAULT '[]',
                        learning_objectives_json TEXT NOT NULL DEFAULT '[]',
                        syllabus_json TEXT NOT NULL DEFAULT '[]',
                        prerequisites TEXT NOT NULL DEFAULT '',
                        instructors_json TEXT NOT NULL DEFAULT '[]',
                        difficulty TEXT,
                        provider TEXT NOT NULL,
                        platform_logo TEXT NOT NULL DEFAULT '',
                        duration TEXT,
                        duration_weeks INTEGER,
                        price TEXT,
                        price_amount REAL,
                        language TEXT,
                        detected_language TEXT NOT NULL DEFAULT '',
                        detected_encoding TEXT NOT NULL DEFAULT 'utf-8',
                        course_url TEXT NOT NULL,
                        source_url TEXT NOT NULL DEFAULT '',
                        canonical_url TEXT NOT NULL DEFAULT '',
                        is_synthetic INTEGER NOT NULL DEFAULT 0,
                        source_type TEXT NOT NULL DEFAULT 'crawled',
                        added_at TEXT NOT NULL DEFAULT '',
                        recommended INTEGER NOT NULL DEFAULT 0,
                        rating REAL,
                        review_count INTEGER,
                        enrolled_students INTEGER,
                        crawled_at TEXT,
                        extraction_timestamp TEXT,
                        course_updated_at TEXT,
                        content_hash TEXT NOT NULL DEFAULT '',
                        extraction_status TEXT NOT NULL DEFAULT 'complete',
                        metadata_availability_json TEXT NOT NULL DEFAULT '{}',
                        modules_json TEXT NOT NULL DEFAULT '[]',
                        readings_json TEXT NOT NULL DEFAULT '[]',
                        videos_json TEXT NOT NULL DEFAULT '[]',
                        transcripts_json TEXT NOT NULL DEFAULT '[]',
                        content_metadata_json TEXT NOT NULL DEFAULT '{}'
                    );
                    """
                )
                v2_cols = [
                    r["name"]
                    for r in conn.execute("PRAGMA table_info(courses_v2)").fetchall()
                ]
                old_cols = {
                    r["name"]
                    for r in conn.execute("PRAGMA table_info(courses)").fetchall()
                }
                shared_cols = [c for c in v2_cols if c in old_cols]
                col_list = ", ".join(shared_cols)
                conn.execute(
                    f"INSERT INTO courses_v2 ({col_list}) SELECT {col_list} FROM courses"
                )
                conn.execute("DROP TABLE courses")
                conn.execute("ALTER TABLE courses_v2 RENAME TO courses")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_courses_category ON courses(category)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_courses_provider ON courses(provider)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_courses_url ON courses(course_url)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_courses_lang ON courses(language)")
                conn.execute("PRAGMA foreign_keys=ON;")

            crawl_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(crawl_logs)").fetchall()
            }
            for col_name, col_def in CRAWL_LOG_MIGRATIONS.items():
                if col_name not in crawl_cols:
                    conn.execute(f"ALTER TABLE crawl_logs ADD COLUMN {col_name} {col_def}")

    @staticmethod
    def _row_to_course(row: sqlite3.Row) -> Dict[str, Any]:
        keys = set(row.keys())

        def col(name: str, default: Any = None) -> Any:
            return row[name] if name in keys else default

        rating_raw = col("rating")
        review_raw = col("review_count")
        enrolled_raw = col("enrolled_students")
        dur_weeks_raw = col("duration_weeks")
        price_amt_raw = col("price_amount")

        # Never fabricate missing numeric values; keep None when genuinely unavailable
        rating = float(rating_raw) if rating_raw is not None else None
        review_count = int(review_raw) if review_raw is not None else None
        enrolled = int(enrolled_raw) if enrolled_raw is not None else None
        dur_weeks = int(dur_weeks_raw) if dur_weeks_raw is not None and int(dur_weeks_raw) > 0 else None
        price_amt = float(price_amt_raw) if price_amt_raw is not None else None

        orig_content = col("original_content", "") or row["description"]
        source_url = col("source_url", "") or row["course_url"]
        canonical_url = col("canonical_url", "") or source_url
        search_content = col("search_content", "") or col("processed_text", "")

        return {
            "course_id": row["course_id"],
            "title": row["title"],
            "description": row["description"],
            "original_html": col("original_html", "") or "",
            "original_content": orig_content,
            "content_blocks": json.loads(col("content_blocks_json", "[]") or "[]"),
            "processed_text": col("processed_text", "") or search_content,
            "search_content": search_content,
            "category": row["category"] or "Computer Science",
            "subcategory": row["subcategory"] or "",
            "topics": json.loads(row["topics_json"] or "[]"),
            "skills": json.loads(row["skills_json"] or "[]"),
            "learning_objectives": json.loads(col("learning_objectives_json", "[]") or "[]"),
            "syllabus": json.loads(col("syllabus_json", "[]") or "[]"),
            "prerequisites": col("prerequisites", "") or "",
            "instructors": json.loads(col("instructors_json", "[]") or "[]"),
            "difficulty": row["difficulty"] or "",
            "provider": row["provider"],
            "platform_logo": col("platform_logo", "") or "",
            "duration": row["duration"] or "",
            "duration_weeks": dur_weeks,
            "price": row["price"] or "",
            "price_amount": price_amt,
            "language": row["language"] or "",
            "detected_language": col("detected_language", "") or (row["language"] or ""),
            "detected_encoding": col("detected_encoding", "utf-8") or "utf-8",
            "course_url": row["course_url"],
            "source_url": source_url,
            "canonical_url": canonical_url,
            "is_synthetic": bool(row["is_synthetic"]),
            "source_type": row["source_type"] or ("synthetic" if row["is_synthetic"] else "crawled"),
            "added_at": row["added_at"] or "",
            "recommended": bool(row["recommended"]),
            "rating": rating,
            "review_count": review_count,
            "enrolled_students": enrolled,
            "crawled_at": row["crawled_at"],
            "extraction_timestamp": col("extraction_timestamp") or row["crawled_at"],
            "course_updated_at": col("course_updated_at"),
            "content_hash": col("content_hash", "") or "",
            "extraction_status": col("extraction_status", "complete") or "complete",
            "metadata_availability": json.loads(col("metadata_availability_json", "{}") or "{}"),
            "modules": json.loads(col("modules_json", "[]") or "[]"),
            "readings": json.loads(col("readings_json", "[]") or "[]"),
            "videos": json.loads(col("videos_json", "[]") or "[]"),
            "transcripts": json.loads(col("transcripts_json", "[]") or "[]"),
            "content_metadata": json.loads(col("content_metadata_json", "{}") or "{}"),
        }

    def count_courses(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM courses").fetchone()
            return int(row["cnt"]) if row else 0

    def get_all_courses(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM courses ORDER BY course_id ASC").fetchall()
            return [self._row_to_course(r) for r in rows]

    def get_course_by_id(self, course_id: str) -> Optional[Dict[str, Any]]:
        """Direct parameterized exact course_id lookup in SQLite."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM courses WHERE course_id = ?",
                (course_id,),
            ).fetchone()
            return self._row_to_course(row) if row else None

    def get_existing_urls_and_titles(self) -> tuple[set[str], set[tuple[str, str]]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT course_url, canonical_url, title, provider FROM courses").fetchall()
            urls: set[str] = set()
            for r in rows:
                if r["course_url"]:
                    urls.add(str(r["course_url"]).rstrip("/").lower())
                if r["canonical_url"]:
                    urls.add(str(r["canonical_url"]).rstrip("/").lower())
            titles = {
                (str(r["title"]).strip().lower(), str(r["provider"]).strip().lower())
                for r in rows
            }
            return urls, titles

    def get_existing_course_hashes(self) -> Dict[str, str]:
        """Return mapping of canonical/course URL (lowercased) -> content_hash for incremental crawling."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT course_url, canonical_url, content_hash FROM courses"
            ).fetchall()
            hashes: Dict[str, str] = {}
            for r in rows:
                h = str(r["content_hash"] or "")
                if r["course_url"]:
                    hashes[str(r["course_url"]).rstrip("/").lower()] = h
                if r["canonical_url"]:
                    hashes[str(r["canonical_url"]).rstrip("/").lower()] = h
            return hashes

    def purge_synthetic_courses(self) -> int:
        """Remove synthetic courses so the database contains only verified crawled courses."""
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM courses WHERE is_synthetic = 1 OR source_type = 'synthetic'")
            return cur.rowcount

    def upsert_courses(self, courses: List[Dict[str, Any]]) -> Dict[str, int]:
        added = 0
        updated = 0
        with self._lock, self._connect() as conn:
            for c in courses:
                exists = conn.execute(
                    "SELECT 1 FROM courses WHERE course_id = ?",
                    (c["course_id"],),
                ).fetchone()
                if exists:
                    updated += 1
                else:
                    added += 1

                processed_val = c.get("search_content") or c.get("processed_text", "")
                rating_val = float(c["rating"]) if c.get("rating") is not None else None
                review_val = int(c["review_count"]) if c.get("review_count") is not None else None
                enrolled_val = int(c["enrolled_students"]) if c.get("enrolled_students") is not None else None
                dur_weeks_val = int(c["duration_weeks"]) if c.get("duration_weeks") is not None else None
                price_amt_val = float(c["price_amount"]) if c.get("price_amount") is not None else None

                conn.execute(
                    """
                    INSERT INTO courses (
                        course_id, title, description, original_html, original_content,
                        content_blocks_json, processed_text, search_content,
                        category, subcategory, topics_json, skills_json,
                        learning_objectives_json, syllabus_json,
                        prerequisites, instructors_json, difficulty, provider, platform_logo,
                        duration, duration_weeks, price, price_amount,
                        language, detected_language, detected_encoding,
                        course_url, source_url, canonical_url,
                        is_synthetic, source_type, added_at, recommended,
                        rating, review_count, enrolled_students,
                        crawled_at, extraction_timestamp, course_updated_at,
                        content_hash, extraction_status, metadata_availability_json,
                        modules_json, readings_json, videos_json, transcripts_json, content_metadata_json
                    ) VALUES (
                        ?, ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?,
                        ?, ?, ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?,
                        ?, ?, ?, ?, ?
                    )
                    ON CONFLICT(course_id) DO UPDATE SET
                        title = excluded.title,
                        description = excluded.description,
                        original_html = excluded.original_html,
                        original_content = excluded.original_content,
                        content_blocks_json = excluded.content_blocks_json,
                        processed_text = excluded.processed_text,
                        search_content = excluded.search_content,
                        category = excluded.category,
                        subcategory = excluded.subcategory,
                        topics_json = excluded.topics_json,
                        skills_json = excluded.skills_json,
                        learning_objectives_json = excluded.learning_objectives_json,
                        syllabus_json = excluded.syllabus_json,
                        prerequisites = excluded.prerequisites,
                        instructors_json = excluded.instructors_json,
                        difficulty = excluded.difficulty,
                        provider = excluded.provider,
                        platform_logo = excluded.platform_logo,
                        duration = excluded.duration,
                        duration_weeks = excluded.duration_weeks,
                        price = excluded.price,
                        price_amount = excluded.price_amount,
                        language = excluded.language,
                        detected_language = excluded.detected_language,
                        detected_encoding = excluded.detected_encoding,
                        course_url = excluded.course_url,
                        source_url = excluded.source_url,
                        canonical_url = excluded.canonical_url,
                        is_synthetic = excluded.is_synthetic,
                        source_type = excluded.source_type,
                        added_at = excluded.added_at,
                        recommended = excluded.recommended,
                        rating = excluded.rating,
                        review_count = excluded.review_count,
                        enrolled_students = excluded.enrolled_students,
                        crawled_at = excluded.crawled_at,
                        extraction_timestamp = excluded.extraction_timestamp,
                        course_updated_at = excluded.course_updated_at,
                        content_hash = excluded.content_hash,
                        extraction_status = excluded.extraction_status,
                        metadata_availability_json = excluded.metadata_availability_json,
                        modules_json = excluded.modules_json,
                        readings_json = excluded.readings_json,
                        videos_json = excluded.videos_json,
                        transcripts_json = excluded.transcripts_json,
                        content_metadata_json = excluded.content_metadata_json
                    """,
                    (
                        c["course_id"],
                        c["title"],
                        c["description"],
                        c.get("original_html", ""),
                        c.get("original_content", c["description"]),
                        json.dumps(c.get("content_blocks", []), ensure_ascii=False),
                        processed_val,
                        processed_val,
                        c.get("category", "Computer Science"),
                        c.get("subcategory", ""),
                        json.dumps(c.get("topics", []), ensure_ascii=False),
                        json.dumps(c.get("skills", []), ensure_ascii=False),
                        json.dumps(c.get("learning_objectives", []), ensure_ascii=False),
                        json.dumps(c.get("syllabus", []), ensure_ascii=False),
                        c.get("prerequisites", ""),
                        json.dumps(c.get("instructors", []), ensure_ascii=False),
                        c.get("difficulty") or None,
                        c.get("provider", ""),
                        c.get("platform_logo", ""),
                        c.get("duration") or None,
                        dur_weeks_val,
                        c.get("price") or None,
                        price_amt_val,
                        c.get("language") or None,
                        c.get("detected_language", ""),
                        c.get("detected_encoding", "utf-8"),
                        c.get("course_url", ""),
                        c.get("source_url", c.get("course_url", "")),
                        c.get("canonical_url", c.get("course_url", "")),
                        1 if c.get("is_synthetic", False) else 0,
                        c.get("source_type", "crawled"),
                        c.get("added_at", ""),
                        1 if c.get("recommended", False) else 0,
                        rating_val,
                        review_val,
                        enrolled_val,
                        c.get("crawled_at"),
                        c.get("extraction_timestamp") or c.get("crawled_at"),
                        c.get("course_updated_at"),
                        c.get("content_hash", ""),
                        c.get("extraction_status", "complete"),
                        json.dumps(c.get("metadata_availability", {}), ensure_ascii=False),
                        json.dumps(c.get("modules", []), ensure_ascii=False),
                        json.dumps(c.get("readings", []), ensure_ascii=False),
                        json.dumps(c.get("videos", []), ensure_ascii=False),
                        json.dumps(c.get("transcripts", []), ensure_ascii=False),
                        json.dumps(c.get("content_metadata", {}), ensure_ascii=False),
                    ),
                )
        return {"added": added, "updated": updated}

    def update_course_educational_content(
        self,
        course_id: str,
        modules: List[Dict[str, Any]],
        readings: List[Dict[str, Any]],
        videos: List[Dict[str, Any]],
        transcripts: List[Dict[str, Any]],
        content_metadata: Dict[str, Any],
        search_content: Optional[str] = None,
    ) -> bool:
        """
        Update ONLY the extracted educational content columns and search index text
        for an existing course. Never modifies title, description, ratings, price,
        duration, syllabus, or any other existing metadata.
        """
        with self._lock, self._connect() as conn:
            if search_content is not None:
                cur = conn.execute(
                    """
                    UPDATE courses
                    SET modules_json = ?,
                        readings_json = ?,
                        videos_json = ?,
                        transcripts_json = ?,
                        content_metadata_json = ?,
                        processed_text = ?,
                        search_content = ?
                    WHERE course_id = ?
                    """,
                    (
                        json.dumps(modules or [], ensure_ascii=False),
                        json.dumps(readings or [], ensure_ascii=False),
                        json.dumps(videos or [], ensure_ascii=False),
                        json.dumps(transcripts or [], ensure_ascii=False),
                        json.dumps(content_metadata or {}, ensure_ascii=False),
                        search_content,
                        search_content,
                        course_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE courses
                    SET modules_json = ?,
                        readings_json = ?,
                        videos_json = ?,
                        transcripts_json = ?,
                        content_metadata_json = ?
                    WHERE course_id = ?
                    """,
                    (
                        json.dumps(modules or [], ensure_ascii=False),
                        json.dumps(readings or [], ensure_ascii=False),
                        json.dumps(videos or [], ensure_ascii=False),
                        json.dumps(transcripts or [], ensure_ascii=False),
                        json.dumps(content_metadata or {}, ensure_ascii=False),
                        course_id,
                    ),
                )
            return cur.rowcount > 0

    def save_course_embeddings(
        self,
        items: List[Dict[str, Any]],
        model_name: str,
        updated_at: str,
    ) -> int:
        count = 0
        with self._lock, self._connect() as conn:
            for item in items:
                cid = item["course_id"]
                vec = item["vector"]
                if not cid or not isinstance(vec, list) or not vec:
                    continue
                exists = conn.execute(
                    "SELECT 1 FROM courses WHERE course_id = ?",
                    (cid,),
                ).fetchone()
                if not exists:
                    continue
                conn.execute(
                    """
                    INSERT INTO course_embeddings (course_id, model_name, dim, vector_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(course_id) DO UPDATE SET
                        model_name = excluded.model_name,
                        dim = excluded.dim,
                        vector_json = excluded.vector_json,
                        updated_at = excluded.updated_at
                    """,
                    (cid, model_name, len(vec), json.dumps(vec), updated_at),
                )
                count += 1
        return count

    def load_course_embeddings(self) -> Dict[str, List[float]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT course_id, vector_json FROM course_embeddings").fetchall()
            return {r["course_id"]: json.loads(r["vector_json"]) for r in rows}

    def get_missing_course_embedding_ids(self, model_name: str) -> List[str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.course_id
                FROM courses c
                LEFT JOIN course_embeddings e
                  ON c.course_id = e.course_id AND e.model_name = ?
                WHERE e.course_id IS NULL
                ORDER BY c.course_id ASC
                """,
                (model_name,),
            ).fetchall()
            return [r["course_id"] for r in rows]

    def save_query_embeddings(
        self,
        items: List[Dict[str, Any]],
        model_name: str,
        updated_at: str,
    ) -> int:
        count = 0
        with self._lock, self._connect() as conn:
            for item in items:
                qt = (item.get("query") or "").strip()
                vec = item.get("vector")
                if not qt or not isinstance(vec, list) or not vec:
                    continue
                conn.execute(
                    """
                    INSERT INTO query_embeddings (query_text, model_name, dim, vector_json, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(query_text) DO UPDATE SET
                        model_name = excluded.model_name,
                        dim = excluded.dim,
                        vector_json = excluded.vector_json,
                        updated_at = excluded.updated_at
                    """,
                    (qt, model_name, len(vec), json.dumps(vec), updated_at),
                )
                count += 1
        return count

    def load_query_embeddings(self) -> Dict[str, List[float]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT query_text, vector_json FROM query_embeddings").fetchall()
            return {r["query_text"]: json.loads(r["vector_json"]) for r in rows}

    def log_crawl(self, entry: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO crawl_logs (
                    source_name, source_domain, status, urls_discovered,
                    courses_extracted, courses_added, courses_updated,
                    courses_skipped, failed_extractions, errors_json,
                    started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["source_name"],
                    entry["source_domain"],
                    entry["status"],
                    int(entry.get("urls_discovered", 0)),
                    int(entry.get("courses_extracted", 0)),
                    int(entry.get("courses_added", 0)),
                    int(entry.get("courses_updated", 0)),
                    int(entry.get("courses_skipped", 0)),
                    int(entry.get("failed_extractions", 0)),
                    json.dumps(entry.get("errors", [])),
                    entry["started_at"],
                    entry["finished_at"],
                ),
            )

    def get_crawl_logs(self, limit: int = 25) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM crawl_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            out = []
            for r in rows:
                keys = set(r.keys())
                out.append({
                    "id": int(r["id"]),
                    "source_name": r["source_name"],
                    "source_domain": r["source_domain"],
                    "status": r["status"],
                    "urls_discovered": int(r["urls_discovered"]),
                    "courses_extracted": int(r["courses_extracted"]) if "courses_extracted" in keys else int(r["courses_added"]),
                    "courses_added": int(r["courses_added"]),
                    "courses_updated": int(r["courses_updated"]) if "courses_updated" in keys else 0,
                    "courses_skipped": int(r["courses_skipped"]),
                    "failed_extractions": int(r["failed_extractions"]) if "failed_extractions" in keys else len(json.loads(r["errors_json"] or "[]")),
                    "errors": json.loads(r["errors_json"] or "[]"),
                    "started_at": r["started_at"],
                    "finished_at": r["finished_at"],
                })
            return out

    def get_analytics(self, search_history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Compute live dataset, crawler, and query analytics directly from SQLite."""
        courses = self.get_all_courses()
        logs = self.get_crawl_logs(limit=100)

        by_platform = Counter(c["provider"] or "Unknown" for c in courses)
        by_category = Counter(c["category"] or "Uncategorized" for c in courses)
        by_language = Counter(c.get("language") or c.get("detected_language") or "Not Available" for c in courses)
        by_difficulty = Counter(c.get("difficulty") or "Not Available" for c in courses)
        by_price = Counter(c.get("price") or "Not Available" for c in courses)
        by_extraction = Counter(c.get("extraction_status") or "complete" for c in courses)

        total_extracted = sum(max(l["courses_extracted"], l["courses_added"] + l["courses_updated"] + l["courses_skipped"]) for l in logs)
        total_failed = sum(l["failed_extractions"] for l in logs)
        total_attempts = total_extracted + total_failed
        crawl_success_rate = round((total_extracted / total_attempts) * 100.0, 1) if total_attempts > 0 else 100.0

        platform_crawl_stats: Dict[str, Dict[str, Any]] = {}
        for l in logs:
            name = l["source_name"]
            if name not in platform_crawl_stats:
                platform_crawl_stats[name] = {
                    "source_name": name,
                    "source_domain": l["source_domain"],
                    "runs": 0,
                    "urls_discovered": 0,
                    "courses_extracted": 0,
                    "courses_added": 0,
                    "courses_updated": 0,
                    "courses_skipped": 0,
                    "failed_extractions": 0,
                    "last_crawl_date": l["finished_at"],
                    "last_status": l["status"],
                }
            st = platform_crawl_stats[name]
            st["runs"] += 1
            st["urls_discovered"] += l["urls_discovered"]
            st["courses_extracted"] += l["courses_extracted"]
            st["courses_added"] += l["courses_added"]
            st["courses_updated"] += l["courses_updated"]
            st["courses_skipped"] += l["courses_skipped"]
            st["failed_extractions"] += l["failed_extractions"]

        topic_counts: Counter[str] = Counter()
        for h in search_history or []:
            q = str(h.get("query", "")).strip()
            if q:
                topic_counts[q] += 1

        def to_list(counter: Counter[str]) -> List[Dict[str, Any]]:
            return [
                {"name": k, "count": v}
                for k, v in sorted(counter.items(), key=lambda x: (-x[1], x[0]))
            ]

        return {
            "total_courses": len(courses),
            "courses_per_platform": to_list(by_platform),
            "courses_per_category": to_list(by_category),
            "courses_per_language": to_list(by_language),
            "difficulty_distribution": to_list(by_difficulty),
            "price_distribution": to_list(by_price),
            "extraction_completeness": to_list(by_extraction),
            "crawling_stats": {
                "total_runs": len(logs),
                "total_extracted": total_extracted,
                "total_failed": total_failed,
                "success_rate_pct": crawl_success_rate,
                "by_platform": list(platform_crawl_stats.values()),
            },
            "most_searched_topics": [
                {"query": q, "count": cnt}
                for q, cnt in topic_counts.most_common(10)
            ],
        }

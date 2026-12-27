import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

from ir_engine.crawler import (
    ALLOWED_DOMAINS,
    CourseWebCrawler,
    _dedupe_verified_list,
    _parse_iso_duration_weeks,
)
from ir_engine.database import DatabaseManager
from ir_engine.dataset import DatasetManager
from ir_engine.evaluation import EvaluationEngine
from ir_engine.image_search import (
    ImageSearchEngine,
    _classify_rights,
    _is_safe_public_https_url,
    _normalize_size_bucket,
)
from ir_engine.inverted_index import InvertedIndex
from ir_engine.preprocessing import (
    detect_language,
    lemmatize_token,
    normalize_arabic,
    preprocess_text,
    preprocess_with_trace,
    stem_token,
)
from ir_engine.query_processor import QueryProcessor
from ir_engine.ranking import RankingEngine
from ir_engine.retrieval import RetrievalEngine


class TestCourseFinderIREngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = DatasetManager()
        cls.index = InvertedIndex()
        cls.index.build(cls.dataset.get_all_courses())
        cls.qp = QueryProcessor(cls.index)
        cls.retrieval = RetrievalEngine(cls.index, cls.qp, db=cls.dataset.db)
        cls.ranking = RankingEngine(cls.dataset, cls.qp, cls.retrieval)
        cls.evaluation = EvaluationEngine(cls.dataset, cls.qp, cls.retrieval)

    def test_verified_catalog_integrity_and_no_synthetic_courses(self) -> None:
        courses = self.dataset.get_all_courses()
        self.assertGreaterEqual(len(courses), 50)
        providers = {c["provider"] for c in courses}
        self.assertGreaterEqual(len(providers), 5)

        seen_ids = set()
        seen_canon = set()
        for c in courses:
            self.assertFalse(c["is_synthetic"], f"Synthetic course found: {c['course_id']}")
            self.assertIn(c["source_type"], ("crawled", "lecture"))
            self.assertTrue(c["title"])
            self.assertTrue(c["original_content"])
            self.assertTrue(c["search_content"])
            # Preprocessing must stay strictly separated from original_content
            self.assertNotEqual(c["original_content"], c["search_content"])

            if c["source_type"] == "lecture":
                self.assertTrue(c["source_url"].startswith("/assets/") and c["source_url"].endswith(".pdf"))
            else:
                # Valid HTTPS source URL matching allowlisted domain
                parsed_src = urlparse(c["source_url"])
                self.assertEqual(parsed_src.scheme, "https")
                self.assertIn(parsed_src.hostname.lower(), ALLOWED_DOMAINS)
            self.assertNotIn(c["course_id"], seen_ids)
            seen_ids.add(c["course_id"])
            canon = (c["canonical_url"] or c["source_url"]).rstrip("/").lower()
            self.assertNotIn(canon, seen_canon, f"Duplicate canonical URL: {canon}")
            seen_canon.add(canon)

            # Extraction status must reflect actual metadata presence
            self.assertIn(c["extraction_status"], ("complete", "partial", "incomplete"))

    def test_zero_inference_validation_and_duration_parsing(self) -> None:
        # Hours must NOT be estimated into duration_weeks
        dur_str, dur_wks = _parse_iso_duration_weeks("PT20H")
        self.assertEqual(dur_str, "20 hours")
        self.assertIsNone(dur_wks)

        # Months must NOT be multiplied into estimated weeks
        m_str, m_wks = _parse_iso_duration_weeks("P3M")
        self.assertEqual(m_str, "3 months")
        self.assertIsNone(m_wks)

        # Explicit weeks are preserved
        w_str, w_wks = _parse_iso_duration_weeks("P6W")
        self.assertEqual(w_str, "6 weeks")
        self.assertEqual(w_wks, 6)

        # Evidence verification removes fabricated items & deduplicates case-insensitively
        verified = _dedupe_verified_list(
            ["Python", "python", "Quantum Teleportation", "Algorithms"],
            "This course covers Python and Algorithms in detail.",
        )
        self.assertEqual(verified, ["Python", "Algorithms"])

    def test_preprocessing_multilingual_arabic_and_english(self) -> None:
        self.assertEqual(stem_token("networks"), stem_token("networking"))
        self.assertEqual(stem_token("algorithms"), "algorithm")
        self.assertEqual(lemmatize_token("matrices"), "matrix")
        self.assertEqual(lemmatize_token("indices"), "index")
        tokens = preprocess_text("C++ & Node.js for the Web!")
        self.assertIn("cpp", tokens)
        self.assertIn("nodej", tokens)
        self.assertNotIn("for", tokens)

        # Arabic detection & normalization
        self.assertEqual(detect_language("الذكاء الاصطناعي وتعلم الآلة"), "Arabic")
        self.assertEqual(detect_language("Introduction to Machine Learning"), "English")
        self.assertEqual(normalize_arabic("الْذكاء الاصطناعيّ"), "الذكاء الاصطناعي")
        ar_tokens = preprocess_text("مقدمة في الذكاء الاصطناعي وتعلم الآلة")
        self.assertNotIn("في", ar_tokens)
        self.assertTrue(len(ar_tokens) >= 3)

        trace = preprocess_with_trace("building neural networks and matrices")
        self.assertIn("matrix", trace["lemmatized_tokens"])

    def test_exact_phrase_search_and_inverted_index_persistence(self) -> None:
        info = self.index.inspect_term("machine")
        self.assertGreater(info["df"], 0)
        self.assertTrue(len(info["postings"]) > 0)
        self.assertIn("positions", info["postings"][0])

        # Exact quoted phrase search
        phrase_res = self.ranking.search('"machine learning"', model="bm25")
        self.assertGreater(phrase_res["total_matches"], 0)
        for item in phrase_res["results"]:
            c = item["course"]
            blob = " ".join([
                c["title"],
                c["original_content"],
                " ".join(c["topics"]),
                " ".join(c["skills"]),
                " ".join(c["learning_objectives"]),
                " ".join(s.get("title", "") + " " + s.get("description", "") for s in c.get("syllabus", []) if isinstance(s, dict)),
                " ".join(
                    f"{m.get('title', '')} {m.get('description', '')} "
                    + " ".join(f"{l.get('title', '')} {l.get('description', '')}" for l in (m.get("lessons") or []) if isinstance(l, dict))
                    for m in (c.get("modules") or []) if isinstance(m, dict)
                ),
                " ".join(f"{r.get('title', '')} {r.get('content_text', '')}" for r in (c.get("readings") or []) if isinstance(r, dict)),
                " ".join(str(t.get("text", "")) for t in (c.get("transcripts") or []) if isinstance(t, dict)),
            ]).lower()
            self.assertIn("machine learning", blob)

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "test_index.pkl"
            self.index.save_to_disk(cache_path)
            loaded = InvertedIndex()
            ok = loaded.load_from_disk(self.dataset.get_all_courses(), cache_path)
            self.assertTrue(ok)
            self.assertEqual(loaded.num_docs, self.index.num_docs)

    def test_arabic_search_and_cross_language_toggle(self) -> None:
        res_ar = self.ranking.search("الذكاء الاصطناعي", model="hybrid")
        self.assertGreater(res_ar["total_matches"], 0)
        # Script-safe spelling must not corrupt Arabic terms into English words
        self.assertFalse(res_ar["spelling"]["has_correction"])

        # Cross-language off vs on
        res_en_only = self.ranking.search("artificial intelligence", model="hybrid", cross_language=False)
        res_cross = self.ranking.search("artificial intelligence", model="hybrid", cross_language=True)
        self.assertGreater(res_en_only["total_matches"], 0)
        self.assertGreaterEqual(res_cross["total_matches"], res_en_only["total_matches"])

    def test_boolean_cosine_bm25_and_hybrid_models(self) -> None:
        res_bool = self.ranking.search("python AND NOT mobile", model="boolean")
        self.assertGreater(res_bool["total_matches"], 0)
        for item in res_bool["results"]:
            cid = item["course"]["course_id"]
            self.assertNotIn(cid, self.index.get_doc_set(stem_token("mobile")))

        res_cos = self.ranking.search("machine learning python", model="cosine")
        self.assertGreater(res_cos["total_matches"], 0)
        for item in res_cos["results"]:
            self.assertGreaterEqual(item["score"], 0.0)
            self.assertLessEqual(item["score"], 1.0001)

        res_hyb = self.ranking.search("machine learning neural networks", model="hybrid", fusion="rrf")
        self.assertGreater(res_hyb["total_matches"], 0)
        self.assertEqual(res_hyb["fusion_method"], "rrf")
        self.assertIsNotNone(res_hyb["results"][0]["hybrid_detail"])

    def test_course_detail_lookup_isolation_and_analytics(self) -> None:
        courses = self.dataset.get_all_courses()
        c1, c2 = courses[0], courses[1]
        fetched1 = self.dataset.db.get_course_by_id(c1["course_id"])
        fetched2 = self.dataset.db.get_course_by_id(c2["course_id"])
        self.assertIsNotNone(fetched1)
        self.assertIsNotNone(fetched2)
        self.assertEqual(fetched1["course_id"], c1["course_id"])
        self.assertEqual(fetched2["course_id"], c2["course_id"])
        self.assertNotEqual(fetched1["course_id"], fetched2["course_id"])
        self.assertIsNone(self.dataset.db.get_course_by_id("NONEXISTENT-ID-999"))

        analytics = self.dataset.db.get_analytics([])
        self.assertEqual(analytics["total_courses"], len(courses))
        self.assertTrue(len(analytics["courses_per_platform"]) >= 5)

    def test_evaluation_metrics_against_verified_judgments(self) -> None:
        report = self.evaluation.evaluate_all_models(cutoff_k=10)
        self.assertGreaterEqual(report["num_queries"], 10)
        for model_name in ("hybrid", "bm25", "cosine", "vsm", "tfidf"):
            summary = report["by_model"][model_name]["summary"]
            self.assertGreater(summary["map"], 0.25)
            self.assertGreater(summary["mrr"], 0.25)
            self.assertGreater(summary["mean_ndcg"], 0.25)
            self.assertGreater(summary["mean_response_time_ms"], 0.0)

    def test_platform_registry_and_crawler_allowlist_security(self) -> None:
        registry = CourseWebCrawler.get_platform_registry()
        enabled = [p for p in registry if p["enabled"]]
        disabled = [p for p in registry if not p["enabled"]]
        self.assertEqual(len(enabled), 6)
        self.assertGreaterEqual(len(disabled), 6)
        for d in disabled:
            self.assertTrue(d.get("reason"))

        with self.assertRaises(ValueError):
            CourseWebCrawler._validate_url("http://127.0.0.1:8080/admin")
        with self.assertRaises(ValueError):
            CourseWebCrawler._validate_url("https://evil.example.com/courses")
        self.assertEqual(
            CourseWebCrawler._validate_url("https://ocw.mit.edu/robots.txt"),
            "https://ocw.mit.edu/robots.txt",
        )


class TestImageSearchEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.dataset = DatasetManager()
        self.engine = ImageSearchEngine(dataset_manager=self.dataset)

    def test_safe_public_https_url_validation(self) -> None:
        self.assertTrue(_is_safe_public_https_url("https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg"))
        self.assertFalse(_is_safe_public_https_url("http://upload.wikimedia.org/a.jpg"))
        self.assertFalse(_is_safe_public_https_url("https://localhost/image.png"))
        self.assertFalse(_is_safe_public_https_url("https://127.0.0.1/image.png"))
        self.assertFalse(_is_safe_public_https_url("https://192.168.1.5/image.png"))
        self.assertFalse(_is_safe_public_https_url("https://internal.local/image.png"))
        self.assertFalse(_is_safe_public_https_url("javascript:alert(1)"))

    def test_size_rights_filtering_and_deduplication(self) -> None:
        self.assertEqual(_normalize_size_bucket(1200, 800), "large")
        self.assertEqual(_normalize_size_bucket(640, 480), "medium")
        self.assertEqual(_normalize_size_bucket(320, 240), "small")
        self.assertEqual(_normalize_size_bucket(None, None), "")

        self.assertEqual(_classify_rights("CC0 1.0"), "public_domain")
        self.assertEqual(_classify_rights("CC BY-SA 4.0"), "commercial")
        self.assertEqual(_classify_rights("CC BY-NC 4.0"), "cc")
        self.assertEqual(_classify_rights(""), "")

        sample_items = [
            {
                "id": "img-1",
                "title": "Neural network diagram",
                "description": "Multilayer perceptron",
                "image_url": "https://commons.wikimedia.org/img1.png",
                "thumbnail_url": "https://commons.wikimedia.org/t1.png",
                "source_page_url": "https://commons.wikimedia.org/wiki/File:Img1.png",
                "source_name": "Wikimedia Commons",
                "source_domain": "commons.wikimedia.org",
                "width": 1400,
                "height": 900,
                "mime": "image/png",
                "size_bucket": "large",
                "image_type": "diagram",
                "license": "CC BY-SA 4.0",
                "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "rights_bucket": "commercial",
                "creator": "",
                "sha1": "abc123",
                "tags": ["neural network", "diagram"],
                "related_api_url": "",
                "categories_blob": "neural network diagram",
            },
            {
                "id": "img-1-dup-sha",
                "title": "Neural network diagram copy",
                "description": "Same file sha1",
                "image_url": "https://commons.wikimedia.org/img1_copy.png",
                "thumbnail_url": "https://commons.wikimedia.org/t1_copy.png",
                "source_page_url": "https://commons.wikimedia.org/wiki/File:Img1_copy.png",
                "source_name": "Wikimedia Commons",
                "source_domain": "commons.wikimedia.org",
                "width": 1400,
                "height": 900,
                "mime": "image/png",
                "size_bucket": "large",
                "image_type": "diagram",
                "license": "CC BY-SA 4.0",
                "license_url": "",
                "rights_bucket": "commercial",
                "creator": "",
                "sha1": "abc123",
                "tags": [],
                "related_api_url": "",
                "categories_blob": "",
            },
            {
                "id": "img-2-unknown-rights",
                "title": "Course thumbnail",
                "description": "Course preview",
                "image_url": "https://d3njjcbhbojbot.cloudfront.net/course.jpg",
                "thumbnail_url": "https://d3njjcbhbojbot.cloudfront.net/course.jpg",
                "source_page_url": "https://www.coursera.org/learn/ml",
                "source_name": "Coursera",
                "source_domain": "www.coursera.org",
                "width": None,
                "height": None,
                "mime": "image/jpeg",
                "size_bucket": "",
                "image_type": "illustration",
                "license": "",
                "license_url": "",
                "rights_bucket": "",
                "creator": "",
                "sha1": "",
                "tags": [],
                "related_api_url": "",
                "categories_blob": "",
            },
        ]

        deduped, dup_count = self.engine._deduplicate(sample_items)
        self.assertEqual(dup_count, 1)
        self.assertEqual(len(deduped), 2)

        # Filtering by size=large or rights=commercial excludes unverified/missing metadata items
        large_only = self.engine._apply_filters(deduped, "large", "all", "all", "all", "all")
        self.assertEqual([x["id"] for x in large_only], ["img-1"])

        commercial_only = self.engine._apply_filters(deduped, "all", "all", "all", "all", "commercial")
        self.assertEqual([x["id"] for x in commercial_only], ["img-1"])

    def test_course_og_images_never_fabricate_dimensions_or_license(self) -> None:
        course_imgs = self.engine._fetch_course_images("machine learning", limit=5)
        for img in course_imgs:
            self.assertTrue(_is_safe_public_https_url(img["image_url"]))
            self.assertTrue(_is_safe_public_https_url(img["source_page_url"]))
            # Crawled course OG images must not fabricate pixel dimensions or license
            self.assertIsNone(img["width"])
            self.assertIsNone(img["height"])
            self.assertEqual(img["license"], "")


if __name__ == "__main__":
    unittest.main()

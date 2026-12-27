"""
Verification tests for Lecture 9 (Link Analysis: PageRank & HITS) in the Course Finder catalog.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from ir_engine.dataset import DatasetManager
from ir_engine.inverted_index import InvertedIndex
from ir_engine.lecture_content_seed import LECTURE_COURSE_ID, LECTURE_PDF_URL
from ir_engine.query_processor import QueryProcessor
from ir_engine.ranking import RankingEngine
from ir_engine.retrieval import RetrievalEngine


class TestLecture9CatalogIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = DatasetManager()
        cls.index = InvertedIndex()
        cls.index.build(cls.dataset.get_all_courses())
        cls.query_processor = QueryProcessor(cls.index)
        cls.retrieval = RetrievalEngine(cls.index, cls.query_processor, db=cls.dataset.db)
        cls.ranking = RankingEngine(cls.dataset, cls.query_processor, cls.retrieval)

    def test_lecture_9_present_and_existing_courses_preserved(self) -> None:
        courses = self.dataset.get_all_courses()
        crawled = [c for c in courses if c.get("source_type") == "crawled"]
        self.assertEqual(len(crawled), 78)
        lect = self.dataset.get_course(LECTURE_COURSE_ID)
        self.assertIsNotNone(lect)
        assert lect is not None
        self.assertEqual(lect["source_type"], "lecture")
        self.assertFalse(lect["is_synthetic"])
        self.assertEqual(lect["source_url"], LECTURE_PDF_URL)
        self.assertEqual(lect["videos"], [])
        self.assertEqual(lect["transcripts"], [])
        self.assertEqual(len(lect["modules"]), 5)
        self.assertEqual(len(lect["readings"]), 1)

        pdf_path = Path(__file__).resolve().parent.parent / "public" / LECTURE_PDF_URL.lstrip("/")
        self.assertTrue(pdf_path.exists(), f"Missing attached PDF at {pdf_path}")

    def test_equations_and_worked_examples_preserved(self) -> None:
        lect = self.dataset.get_course(LECTURE_COURSE_ID)
        assert lect is not None
        reading_text = lect["readings"][0]["content_text"]
        # Slide 17 equation
        self.assertIn("w_v = sum_{u -> v} (1 / d_out(u)) * w_u", reading_text)
        # Slide 18-19 5-page graph iterations
        self.assertIn("11/30", reading_text)
        self.assertIn("17/60", reading_text)
        self.assertIn("7/60", reading_text)
        # Slide 20-21 8-page graph iterations
        self.assertIn("5/16", reading_text)
        self.assertIn("1/32", reading_text)
        # Slide 22 convergence equilibrium
        self.assertIn("4/13", reading_text)
        self.assertIn("2/13", reading_text)
        self.assertIn("1/13", reading_text)
        # Slide 23 assignment 3 iterations
        self.assertIn("3/8", reading_text)
        self.assertIn("7/16", reading_text)
        self.assertIn("17/48", reading_text)
        self.assertIn("13/48", reading_text)

    def test_searchable_by_all_core_lecture_concepts(self) -> None:
        queries = [
            "PageRank",
            "HITS",
            "hubs",
            "authorities",
            "link analysis",
            "link spam",
            "term spam",
            "bipartite graph",
            "convergence",
            "navigational links",
        ]
        for q in queries:
            res = self.ranking.search(q, model="bm25")
            ids = [item["course"]["course_id"] for item in res["results"]]
            self.assertIn(LECTURE_COURSE_ID, ids, f"Lecture 9 not returned for query: {q}")


if __name__ == "__main__":
    unittest.main()

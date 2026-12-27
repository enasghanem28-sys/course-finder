"""
Tests for the independent Chapter 09 PageRank integration backed strictly by
real Site Crawler directed hyperlinks (Option 1).

Verifies:
  - Honest limitation reporting for no crawl data, insufficient links, and
    dangling-node collapse under the pure Slide 17 formula.
  - Exact Slide 17 PageRank convergence on a connected Site Crawler graph
    matching Slide 22 (A=4/13, B=C=2/13, D..H=1/13).
  - Optional query-independent PageRank combination in Site Crawler search
    and Course Finder search without modifying any of the 7 existing IR models.
  - Zero fabricated links and identical default outputs when use_pagerank=False.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict, List, Optional

from ir_engine.dataset import DatasetManager
from ir_engine.inverted_index import InvertedIndex
from ir_engine.link_analysis import LECTURE_GRAPHS
from ir_engine.pagerank_scorer import SiteCrawlerPageRankScorer
from ir_engine.query_processor import QueryProcessor
from ir_engine.ranking import RankingEngine
from ir_engine.retrieval import AVAILABLE_MODELS, RetrievalEngine
from ir_engine.site_crawler_export import search_crawled_pages


class _FakeJob:
    """Minimal in-memory stand-in matching SiteCrawlJob's read-only snapshot API."""

    def __init__(
        self,
        job_id: str,
        seed_url: str,
        allowed_host: str,
        pages: List[Dict[str, Any]],
        edges: List[List[str]],
    ) -> None:
        self.job_id = job_id
        self.seed_url = seed_url
        self.allowed_host = allowed_host
        self._pages = pages
        self._edges = edges

    def get_summary(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "seed_url": self.seed_url,
            "allowed_host": self.allowed_host,
            "status": "completed",
            "crawled_count": len(self._pages),
            "max_pages": 20,
            "discovered_count": len(self._pages),
        }

    def get_status_snapshot(self) -> Dict[str, Any]:
        in_counts: Dict[str, int] = {p["node_id"]: 0 for p in self._pages}
        out_counts: Dict[str, int] = {p["node_id"]: 0 for p in self._pages}
        for u, v in self._edges:
            if u in out_counts:
                out_counts[u] += 1
            if v in in_counts:
                in_counts[v] += 1

        nodes = [
            {
                "id": p["node_id"],
                "url": p["url"],
                "title": p["title"],
                "in_degree": in_counts[p["node_id"]],
                "out_degree": out_counts[p["node_id"]],
            }
            for p in self._pages
        ]
        return {
            "job_id": self.job_id,
            "seed_url": self.seed_url,
            "allowed_host": self.allowed_host,
            "status": "completed",
            "graph": {
                "nodes": nodes,
                "edges": self._edges,
            },
        }

    def get_all_pages_copy(self) -> List[Dict[str, Any]]:
        snap = self.get_status_snapshot()["graph"]["nodes"]
        deg = {n["id"]: (n["in_degree"], n["out_degree"]) for n in snap}
        out = []
        for p in self._pages:
            in_d, out_d = deg[p["node_id"]]
            out.append({
                **p,
                "short_path": p["url"].split(self.allowed_host)[-1] or "/",
                "excerpt": p["text"][:160],
                "word_count": len(p["text"].split()),
                "depth": 0,
                "in_degree": in_d,
                "out_degree": out_d,
            })
        return out


class _FakeManager:
    def __init__(self, jobs: Optional[List[_FakeJob]] = None) -> None:
        self._jobs = {j.job_id: j for j in (jobs or [])}
        self._order = [j.job_id for j in (jobs or [])]

    def get_job(self, job_id: str) -> Optional[_FakeJob]:
        return self._jobs.get(job_id)

    def list_jobs(self) -> List[Dict[str, Any]]:
        return [self._jobs[jid].get_summary() for jid in reversed(self._order)]


class TestSiteCrawlerPageRankIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dataset = DatasetManager()
        cls.index = InvertedIndex()
        cls.index.build_or_load(cls.dataset.get_all_courses())
        cls.query_processor = QueryProcessor(cls.index)
        cls.retrieval = RetrievalEngine(cls.index, cls.query_processor, db=cls.dataset.db)
        cls.ranking = RankingEngine(cls.dataset, cls.query_processor, cls.retrieval)

    def test_no_crawl_data_reports_honest_limitation(self) -> None:
        scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([]))
        res = scorer.get_public_status(courses=self.dataset.get_all_courses())
        self.assertFalse(res["available"])
        self.assertEqual(res["status"], "no_crawl_data")
        self.assertEqual(res["node_count"], 0)
        self.assertEqual(res["edge_count"], 0)
        self.assertIn("Site Crawler", res["message"])

    def test_insufficient_links_reports_honest_limitation(self) -> None:
        job = _FakeJob(
            job_id="a" * 24,
            seed_url="https://example.org/",
            allowed_host="example.org",
            pages=[{"node_id": "P1", "url": "https://example.org/", "title": "Home", "text": "Algorithms"}],
            edges=[],
        )
        scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([job]))
        res = scorer.get_scores()
        self.assertFalse(res["available"])
        self.assertEqual(res["status"], "insufficient_links")
        self.assertEqual(res["node_count"], 1)
        self.assertEqual(res["edge_count"], 0)

    def test_dangling_node_collapse_reported_without_fake_edges(self) -> None:
        job = _FakeJob(
            job_id="b" * 24,
            seed_url="https://example.org/",
            allowed_host="example.org",
            pages=[
                {"node_id": "P1", "url": "https://example.org/a", "title": "A", "text": "Page A"},
                {"node_id": "P2", "url": "https://example.org/b", "title": "B", "text": "Page B"},
            ],
            edges=[["P1", "P2"]],
        )
        scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([job]))
        res = scorer.get_scores()
        self.assertFalse(res["available"])
        self.assertEqual(res["status"], "dangling_collapse")
        self.assertEqual(res["dangling_nodes_count"], 1)
        self.assertEqual(res["edge_count"], 1)

    def test_slide22_equilibrium_on_crawler_graph(self) -> None:
        g = LECTURE_GRAPHS["eight_page"]
        name_to_id = {name: f"P{idx + 1}" for idx, name in enumerate(g["nodes"])}
        pages = [
            {
                "node_id": name_to_id[name],
                "url": f"https://example.edu/{name.lower()}",
                "title": f"Algorithms Page {name}",
                "text": "Algorithms and data structures lecture notes.",
            }
            for name in g["nodes"]
        ]
        edges = [[name_to_id[u], name_to_id[v]] for u, v in g["edges"]]
        job = _FakeJob(
            job_id="c" * 24,
            seed_url="https://example.edu/a",
            allowed_host="example.edu",
            pages=pages,
            edges=edges,
        )
        scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([job]))
        res = scorer.get_scores()
        self.assertTrue(res["available"])
        self.assertEqual(res["status"], "ready")
        self.assertTrue(res["converged"])
        self.assertAlmostEqual(res["weight_sum"], 1.0, places=4)
        self.assertAlmostEqual(res["scores_by_url"]["https://example.edu/a"], 4 / 13, places=5)
        self.assertAlmostEqual(res["scores_by_url"]["https://example.edu/b"], 2 / 13, places=5)
        self.assertAlmostEqual(res["scores_by_url"]["https://example.edu/c"], 2 / 13, places=5)
        self.assertAlmostEqual(res["scores_by_url"]["https://example.edu/h"], 1 / 13, places=5)

        # Verify Site Crawler search leaves base scores intact when off, multiplies when on
        base_search = search_crawled_pages(job, "algorithms", use_pagerank=False)
        pr_search = search_crawled_pages(job, "algorithms", use_pagerank=True)
        self.assertFalse(base_search["use_pagerank"])
        self.assertTrue(pr_search["use_pagerank"])
        self.assertTrue(pr_search["pagerank_info"]["applied"])
        self.assertEqual(pr_search["results"][0]["url"], "https://example.edu/a")
        self.assertAlmostEqual(
            pr_search["results"][0]["score"],
            round(pr_search["results"][0]["base_score"] * pr_search["results"][0]["pagerank_score"], 6),
            places=5,
        )

    def test_course_catalog_overlap_and_non_overlap(self) -> None:
        all_courses = self.dataset.get_all_courses()
        self.assertGreaterEqual(len(all_courses), 2)
        c1, c2 = all_courses[0], all_courses[1]
        u1 = c1.get("canonical_url") or c1.get("source_url") or c1["course_url"]
        u2 = c2.get("canonical_url") or c2.get("source_url") or c2["course_url"]

        # Real matching URLs in crawler graph -> PageRank applied only to matching URLs
        match_job = _FakeJob(
            job_id="d" * 24,
            seed_url=u1,
            allowed_host="catalog.example",
            pages=[
                {"node_id": "P1", "url": u1, "title": c1["title"], "text": c1["title"]},
                {"node_id": "P2", "url": u2, "title": c2["title"], "text": c2["title"]},
            ],
            edges=[["P1", "P2"], ["P2", "P1"]],
        )
        scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([match_job]))
        items = [
            {"course": c1, "score": 2.0, "matched_terms": []},
            {"course": c2, "score": 1.0, "matched_terms": []},
            {"course": all_courses[2], "score": 1.5, "matched_terms": []},
        ]
        updated, info = scorer.apply_to_course_results(items)
        self.assertTrue(info["applied"])
        self.assertEqual(info["matched_results_count"], 2)
        self.assertAlmostEqual(updated[0]["base_score"], 2.0, places=5)
        self.assertAlmostEqual(updated[0]["pagerank_score"], 0.5, places=5)
        self.assertAlmostEqual(updated[0]["score"], 4.0, places=5)
        # Non-crawled course keeps its exact base score and pagerank_score=None
        self.assertIsNone(updated[2]["pagerank_score"])
        self.assertAlmostEqual(updated[2]["score"], 1.5, places=5)

        # Unrelated crawled domain -> zero overlap, scores left completely unchanged
        other_job = _FakeJob(
            job_id="e" * 24,
            seed_url="https://unrelated.example/1",
            allowed_host="unrelated.example",
            pages=[
                {"node_id": "P1", "url": "https://unrelated.example/1", "title": "One", "text": "One"},
                {"node_id": "P2", "url": "https://unrelated.example/2", "title": "Two", "text": "Two"},
            ],
            edges=[["P1", "P2"], ["P2", "P1"]],
        )
        other_scorer = SiteCrawlerPageRankScorer(manager=_FakeManager([other_job]))
        unchanged, other_info = other_scorer.apply_to_course_results(items)
        self.assertFalse(other_info["applied"])
        self.assertEqual(other_info["status"], "no_catalog_overlap")
        self.assertEqual([it["score"] for it in unchanged], [2.0, 1.0, 1.5])

    def test_all_seven_existing_models_preserved(self) -> None:
        self.assertEqual(
            AVAILABLE_MODELS,
            ("hybrid", "semantic", "bm25", "cosine", "vsm", "tfidf", "boolean"),
        )
        for model in AVAILABLE_MODELS:
            res_default = self.ranking.search(query="machine learning", model=model, page_size=5)
            res_explicit_off = self.ranking.search(
                query="machine learning",
                model=model,
                page_size=5,
                use_pagerank=False,
            )
            self.assertEqual(res_default["model"], model)
            self.assertFalse(res_default["use_pagerank"])
            self.assertIsNone(res_default["pagerank_info"])
            self.assertEqual(
                [(r["rank"], r["course"]["course_id"], r["score"]) for r in res_default["results"]],
                [(r["rank"], r["course"]["course_id"], r["score"]) for r in res_explicit_off["results"]],
            )


if __name__ == "__main__":
    unittest.main()

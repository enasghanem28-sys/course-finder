"""Unit tests for Lecture 9 Link Analysis (exact PDF examples and exercises)."""

import unittest

from ir_engine.dataset import DatasetManager
from ir_engine.inverted_index import InvertedIndex
from ir_engine.link_analysis import (
    LECTURE_GRAPHS,
    analyze_link_farm,
    analyze_term_spam,
    combine_pagerank_with_tfidf,
    compute_hits_lecture_scores,
    compute_node_degrees,
    run_pagerank,
    validate_custom_graph,
    verify_slide22_equilibrium,
)
from ir_engine.query_processor import QueryProcessor
from ir_engine.retrieval import RetrievalEngine


class TestLinkAnalysisLecture9(unittest.TestCase):
    def test_slide2_web_graph_degrees(self) -> None:
        graph = LECTURE_GRAPHS["slide2_web"]
        degrees = {d["node"]: d for d in compute_node_degrees(graph["nodes"], graph["edges"])}
        self.assertEqual((degrees["P1"]["in_degree"], degrees["P1"]["out_degree"]), (0, 1))
        self.assertEqual((degrees["P2"]["in_degree"], degrees["P2"]["out_degree"]), (1, 1))
        self.assertEqual((degrees["P3"]["in_degree"], degrees["P3"]["out_degree"]), (2, 2))
        self.assertEqual((degrees["P4"]["in_degree"], degrees["P4"]["out_degree"]), (1, 0))
        self.assertEqual((degrees["P5"]["in_degree"], degrees["P5"]["out_degree"]), (1, 1))

    def test_slide18_five_page_graph_iterations(self) -> None:
        graph = LECTURE_GRAPHS["five_page"]
        res = run_pagerank(graph["nodes"], graph["edges"], iterations=2)

        start = res["history"][0]["weights"]
        for node in graph["nodes"]:
            self.assertEqual(start[node]["fraction"], "1/5")

        # Slide 18 exact Iteration 1 values
        iter1 = res["history"][1]["weights"]
        self.assertEqual(iter1["v1"]["fraction"], "1/6")
        self.assertEqual(iter1["v2"]["fraction"], "11/30")
        self.assertEqual(iter1["v3"]["fraction"], "1/6")
        self.assertEqual(iter1["v4"]["fraction"], "1/10")
        self.assertEqual(iter1["v5"]["fraction"], "1/5")
        self.assertEqual(res["history"][1]["total_fraction"], "1")

        # Slide 19 exact Iteration 2 values
        iter2 = res["history"][2]["weights"]
        self.assertEqual(iter2["v1"]["fraction"], "2/15")
        self.assertEqual(iter2["v2"]["fraction"], "17/60")
        self.assertEqual(iter2["v3"]["fraction"], "7/60")
        self.assertEqual(iter2["v4"]["fraction"], "1/10")
        self.assertEqual(iter2["v5"]["fraction"], "11/30")
        self.assertEqual(res["history"][2]["total_fraction"], "1")

    def test_slide20_21_eight_page_graph_iterations(self) -> None:
        graph = LECTURE_GRAPHS["eight_page"]
        res = run_pagerank(graph["nodes"], graph["edges"], iterations=2)

        iter1 = res["history"][1]["weights"]
        self.assertEqual(iter1["A"]["fraction"], "1/2")
        self.assertEqual(iter1["B"]["fraction"], "1/16")
        self.assertEqual(iter1["C"]["fraction"], "1/16")
        self.assertEqual(iter1["D"]["fraction"], "1/16")
        self.assertEqual(iter1["E"]["fraction"], "1/16")
        self.assertEqual(iter1["F"]["fraction"], "1/16")
        self.assertEqual(iter1["G"]["fraction"], "1/16")
        self.assertEqual(iter1["H"]["fraction"], "1/8")
        self.assertEqual(res["history"][1]["total_fraction"], "1")

        iter2 = res["history"][2]["weights"]
        self.assertEqual(iter2["A"]["fraction"], "5/16")
        self.assertEqual(iter2["B"]["fraction"], "1/4")
        self.assertEqual(iter2["C"]["fraction"], "1/4")
        self.assertEqual(iter2["D"]["fraction"], "1/32")
        self.assertEqual(iter2["E"]["fraction"], "1/32")
        self.assertEqual(iter2["F"]["fraction"], "1/32")
        self.assertEqual(iter2["G"]["fraction"], "1/32")
        self.assertEqual(iter2["H"]["fraction"], "1/16")
        self.assertEqual(res["history"][2]["total_fraction"], "1")

    def test_slide22_convergence_and_equilibrium(self) -> None:
        eq = verify_slide22_equilibrium()
        self.assertTrue(eq["sums_to_one"])
        self.assertEqual(eq["total_fraction"], "1")
        self.assertTrue(eq["all_unchanged"])

        # Also check iterative PageRank converges to the same 4/13, 2/13, 1/13 values
        graph = LECTURE_GRAPHS["eight_page"]
        conv = run_pagerank(graph["nodes"], graph["edges"], until_convergence=True, max_iterations=150)
        self.assertTrue(conv["converged"])
        final = conv["history"][-1]["weights"]
        self.assertAlmostEqual(final["A"]["decimal"], 4 / 13, places=4)
        self.assertAlmostEqual(final["B"]["decimal"], 2 / 13, places=4)
        self.assertAlmostEqual(final["H"]["decimal"], 1 / 13, places=4)

    def test_slide23_assignment_three_iterations(self) -> None:
        graph = LECTURE_GRAPHS["assignment"]
        self.assertEqual(graph["nodes"], ["0", "1", "2", "3"])
        self.assertEqual(len(graph["edges"]), 8)

        res = run_pagerank(graph["nodes"], graph["edges"], iterations=3)
        self.assertEqual(res["iterations_run"], 3)

        # Iteration 1
        i1 = res["history"][1]["weights"]
        self.assertEqual((i1["0"]["fraction"], i1["1"]["fraction"], i1["2"]["fraction"], i1["3"]["fraction"]), ("3/8", "1/12", "1/3", "5/24"))
        # Iteration 2
        i2 = res["history"][2]["weights"]
        self.assertEqual((i2["0"]["fraction"], i2["1"]["fraction"], i2["2"]["fraction"], i2["3"]["fraction"]), ("7/16", "1/8", "13/48", "1/6"))
        # Iteration 3
        i3 = res["history"][3]["weights"]
        self.assertEqual((i3["0"]["fraction"], i3["1"]["fraction"], i3["2"]["fraction"], i3["3"]["fraction"]), ("17/48", "7/48", "7/24", "5/24"))
        self.assertEqual(res["history"][3]["total_fraction"], "1")

    def test_hits_bipartite_degrees_only(self) -> None:
        graph = LECTURE_GRAPHS["slide8_bipartite"]
        hits = compute_hits_lecture_scores(graph["nodes"], graph["edges"])
        by_node = {row["node"]: row for row in hits["scores"]}
        self.assertEqual((by_node["H1"]["hub_score"], by_node["H1"]["authority_score"]), (2, 0))
        self.assertEqual((by_node["H2"]["hub_score"], by_node["H2"]["authority_score"]), (3, 0))
        self.assertEqual((by_node["A1"]["hub_score"], by_node["A1"]["authority_score"]), (0, 2))
        self.assertEqual((by_node["A2"]["hub_score"], by_node["A2"]["authority_score"]), (0, 3))

    def test_spam_and_validation(self) -> None:
        farm = analyze_link_farm(8)
        self.assertEqual(farm["target_in_degree"], 8)
        term = analyze_term_spam("movie", 1000)
        self.assertEqual(term["visible_matches"], 0)
        self.assertEqual(term["search_engine_matches"], 1000)

        with self.assertRaises(ValueError):
            validate_custom_graph([], [])
        with self.assertRaises(ValueError):
            validate_custom_graph(["A", "B"], [["A", "C"]])
        with self.assertRaises(ValueError):
            validate_custom_graph(["A"], [["A", "A"]])

    def test_combine_pagerank_with_existing_tfidf(self) -> None:
        dataset = DatasetManager()
        index = InvertedIndex()
        index.build_or_load(dataset.get_all_courses())
        qp = QueryProcessor(index)
        retrieval = RetrievalEngine(index, qp, db=dataset.db)

        res1 = combine_pagerank_with_tfidf("python", retrieval, dataset, "five_page")
        res2 = combine_pagerank_with_tfidf("algorithms", retrieval, dataset, "five_page")
        self.assertGreater(len(res1["ranked_results"]), 0)
        # PageRank is query-independent: same scores for both queries
        self.assertEqual(res1["pagerank_all_nodes"], res2["pagerank_all_nodes"])
        # Combined equals TF-IDF * PageRank
        first = res1["ranked_results"][0]
        self.assertAlmostEqual(first["combined_score"], first["tfidf_score"] * first["pagerank_score"], places=3)


if __name__ == "__main__":
    unittest.main()

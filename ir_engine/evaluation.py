"""
Search Evaluation Module for Course Finder 2.0.

Calculates real Information Retrieval evaluation metrics across the 15
benchmark queries and expert relevance judgments in data/relevance_judgments.json:
- Precision@5, Precision@10, and Precision@K
- Recall@K
- F1-Score@K
- Mean Average Precision (MAP)
- Mean Reciprocal Rank (MRR)
- Normalized Discounted Cumulative Gain (nDCG@K)
- Response Time (ms) measured live per query

Compares Hybrid (RRF), Hybrid (Linear), Semantic Search, BM25, Cosine Similarity,
Vector Space Model, TF-IDF, and Boolean Retrieval.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Set

from .dataset import DatasetManager
from .query_processor import QueryProcessor
from .retrieval import RetrievalEngine


EVALUATED_MODELS = (
    "hybrid",
    "hybrid_linear",
    "semantic",
    "bm25",
    "cosine",
    "vsm",
    "tfidf",
    "boolean",
)


class EvaluationEngine:
    """Evaluates retrieval models against relevance judgments with real timing."""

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
    def _precision_at_k(ranked_ids: List[str], relevant_set: Set[str], k: int) -> float:
        if k <= 0:
            return 0.0
        top_k = ranked_ids[:k]
        if not top_k:
            return 0.0
        hits = sum(1 for doc_id in top_k if doc_id in relevant_set)
        return hits / len(top_k)

    @staticmethod
    def _average_precision(ranked_ids: List[str], relevant_set: Set[str]) -> float:
        if not relevant_set:
            return 0.0
        hits = 0
        sum_prec = 0.0
        for idx, doc_id in enumerate(ranked_ids, start=1):
            if doc_id in relevant_set:
                hits += 1
                sum_prec += hits / idx
        return sum_prec / len(relevant_set)

    @staticmethod
    def _reciprocal_rank(ranked_ids: List[str], relevant_set: Set[str]) -> float:
        for idx, doc_id in enumerate(ranked_ids, start=1):
            if doc_id in relevant_set:
                return 1.0 / idx
        return 0.0

    @staticmethod
    def _ndcg_at_k(ranked_ids: List[str], relevant_set: Set[str], k: int) -> float:
        if not relevant_set or k <= 0:
            return 0.0
        dcg = 0.0
        for idx, doc_id in enumerate(ranked_ids[:k], start=1):
            if doc_id in relevant_set:
                dcg += 1.0 / math.log2(idx + 1)
        ideal_hits = min(k, len(relevant_set))
        idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
        return (dcg / idcg) if idcg > 0.0 else 0.0

    @staticmethod
    def _pr_curve_at_cutoffs(ranked_ids: List[str], relevant_set: Set[str], max_k: int = 10) -> List[Dict[str, float]]:
        points = []
        total_rel = max(len(relevant_set), 1)
        hits = 0
        for k in range(1, min(max_k, len(ranked_ids)) + 1):
            if ranked_ids[k - 1] in relevant_set:
                hits += 1
            p = hits / k
            r = hits / total_rel
            points.append({
                "k": k,
                "precision": round(p, 4),
                "recall": round(r, 4),
            })
        return points

    def evaluate_single_query(
        self,
        query_text: str,
        relevant_ids: List[str],
        model: str = "cosine",
        cutoff_k: int = 10,
        query_id: str = "CUSTOM",
        description: str = "",
    ) -> Dict[str, Any]:
        relevant_set = set(relevant_ids)
        t0 = time.perf_counter()
        pq = self.query_processor.process_query(query_text)

        if model == "hybrid_linear":
            ret = self.retrieval.retrieve(query_text, model="hybrid", processed_query=pq, fusion="linear")
        else:
            ret = self.retrieval.retrieve(query_text, model=model, processed_query=pq, fusion="rrf")

        scores = ret["scores"]
        ranked_pairs = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
        ranked_ids = [doc_id for doc_id, _ in ranked_pairs]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        retrieved_at_k = ranked_ids[:cutoff_k]
        retrieved_set_k = set(retrieved_at_k)

        true_positives = [doc_id for doc_id in retrieved_at_k if doc_id in relevant_set]
        false_positives = [doc_id for doc_id in retrieved_at_k if doc_id not in relevant_set]
        false_negatives = [doc_id for doc_id in relevant_ids if doc_id not in retrieved_set_k]

        precision = len(true_positives) / len(retrieved_at_k) if retrieved_at_k else 0.0
        recall = len(true_positives) / len(relevant_set) if relevant_set else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        p_at_5 = self._precision_at_k(ranked_ids, relevant_set, 5)
        p_at_10 = self._precision_at_k(ranked_ids, relevant_set, 10)
        ap = self._average_precision(ranked_ids, relevant_set)
        rr = self._reciprocal_rank(ranked_ids, relevant_set)
        ndcg = self._ndcg_at_k(ranked_ids, relevant_set, cutoff_k)

        def enrich(doc_ids: List[str], is_rel: bool) -> List[Dict[str, Any]]:
            out = []
            for did in doc_ids:
                c = self.dataset.get_course(did)
                if c:
                    out.append({
                        "course_id": did,
                        "title": c["title"],
                        "category": c["category"],
                        "score": scores.get(did, 0.0),
                        "relevant": is_rel,
                        "rank": (ranked_ids.index(did) + 1) if did in ranked_ids else None,
                    })
            return out

        return {
            "query_id": query_id,
            "query": query_text,
            "description": description,
            "model": model,
            "cutoff_k": cutoff_k,
            "total_relevant": len(relevant_set),
            "total_retrieved": len(ranked_ids),
            "retrieved_at_k": len(retrieved_at_k),
            "tp_count": len(true_positives),
            "fp_count": len(false_positives),
            "fn_count": len(false_negatives),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "precision_at_5": round(p_at_5, 4),
            "precision_at_10": round(p_at_10, 4),
            "average_precision": round(ap, 4),
            "reciprocal_rank": round(rr, 4),
            "ndcg_at_k": round(ndcg, 4),
            "response_time_ms": round(elapsed_ms, 3),
            "semantic_backend": ret.get("semantic_backend"),
            "pr_curve": self._pr_curve_at_cutoffs(ranked_ids, relevant_set, max_k=10),
            "relevant_retrieved": enrich(true_positives, True),
            "irrelevant_retrieved": enrich(false_positives, False),
            "relevant_missed": enrich(false_negatives, True),
        }

    def evaluate_model(self, model: str = "cosine", cutoff_k: int = 10) -> Dict[str, Any]:
        judgments = self.dataset.relevance_judgments
        per_query = [
            self.evaluate_single_query(
                query_text=j["query"],
                relevant_ids=j["relevant_ids"],
                model=model,
                cutoff_k=cutoff_k,
                query_id=j["query_id"],
                description=j.get("description", ""),
            )
            for j in judgments
        ]

        n = max(len(per_query), 1)
        macro_p = sum(q["precision"] for q in per_query) / n
        macro_r = sum(q["recall"] for q in per_query) / n
        macro_f1 = sum(q["f1_score"] for q in per_query) / n
        macro_p5 = sum(q["precision_at_5"] for q in per_query) / n
        macro_p10 = sum(q["precision_at_10"] for q in per_query) / n
        map_score = sum(q["average_precision"] for q in per_query) / n
        mrr_score = sum(q["reciprocal_rank"] for q in per_query) / n
        ndcg_score = sum(q["ndcg_at_k"] for q in per_query) / n
        mean_rt = sum(q["response_time_ms"] for q in per_query) / n

        backend_used = next((q.get("semantic_backend") for q in per_query if q.get("semantic_backend")), None)

        return {
            "model": model,
            "num_queries": len(per_query),
            "cutoff_k": cutoff_k,
            "semantic_backend": backend_used,
            "summary": {
                "mean_precision": round(macro_p, 4),
                "mean_recall": round(macro_r, 4),
                "mean_f1": round(macro_f1, 4),
                "mean_precision_at_5": round(macro_p5, 4),
                "mean_precision_at_10": round(macro_p10, 4),
                "map": round(map_score, 4),
                "mrr": round(mrr_score, 4),
                "mean_ndcg": round(ndcg_score, 4),
                "mean_response_time_ms": round(mean_rt, 3),
            },
            "queries": per_query,
        }

    def evaluate_all_models(self, cutoff_k: int = 10) -> Dict[str, Any]:
        """Evaluate and compare Hybrid, Semantic, BM25, Cosine, VSM, TF-IDF, and Boolean models."""
        results = {}
        comparison_rows = []
        for m in EVALUATED_MODELS:
            ev = self.evaluate_model(model=m, cutoff_k=cutoff_k)
            results[m] = ev
            comparison_rows.append({
                "model": m,
                "semantic_backend": ev.get("semantic_backend"),
                **ev["summary"],
            })

        return {
            "cutoff_k": cutoff_k,
            "num_queries": len(self.dataset.relevance_judgments),
            "total_corpus_courses": len(self.dataset.get_all_courses()),
            "dense_embeddings_loaded": len(self.retrieval.course_embeddings),
            "model_comparison": comparison_rows,
            "by_model": results,
        }

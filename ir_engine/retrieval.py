"""
Retrieval Models Module for Course Finder 2.0.

Implements and compares seven retrieval modes over the Inverted Index and Dense Semantic Space:
1. Hybrid Search (`hybrid`):
   Combines BM25 lexical ranking with Sentence Transformer (`all-MiniLM-L6-v2`) semantic
   similarity via Reciprocal Rank Fusion (RRF, k=60) or Min-Max Linear Fusion.
2. Semantic Search (`semantic`):
   Dense cosine similarity over 384-dimensional Sentence Transformer embeddings
   (with pure-Python LSA co-occurrence semantic fallback if embeddings are unavailable).
3. BM25 (`bm25`):
   Okapi BM25 probabilistic ranking (k1=1.5, b=0.75) with Robertson-Sparck Jones IDF
   and field-weighted term frequencies.
4. Cosine Similarity (`cosine`):
   L2-normalized Vector Space Model using sublinear TF-IDF weights in [0, 1].
5. Vector Space Model (`vsm`):
   Pivoted document length normalized TF-IDF dot-product.
6. TF-IDF (`tfidf`):
   Classic additive weighted TF * IDF scoring.
7. Boolean Retrieval (`boolean`):
   Exact Boolean AST set evaluation (AND, OR, NOT, parentheses) over posting lists.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple

from .database import DatabaseManager
from .inverted_index import InvertedIndex
from .query_processor import BooleanASTNode, QueryProcessor


AVAILABLE_MODELS = ("hybrid", "semantic", "bm25", "cosine", "vsm", "tfidf", "boolean")


def _dot(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _l2_normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 0.0:
        return vec
    return [x / norm for x in vec]


class RetrievalEngine:
    """Executes Hybrid, Semantic, BM25, Cosine, VSM, TF-IDF, and Boolean retrieval."""

    def __init__(
        self,
        index: InvertedIndex,
        query_processor: QueryProcessor,
        db: Optional[DatabaseManager] = None,
    ) -> None:
        self.index = index
        self.query_processor = query_processor
        self.db = db
        self.course_embeddings: Dict[str, List[float]] = {}
        self.cached_query_embeddings: Dict[str, List[float]] = {}
        self.embedding_model_name: str = "Xenova/all-MiniLM-L6-v2"
        self.reload_embeddings()

    def reload_embeddings(self) -> None:
        """Load persisted 384-d Sentence Transformer embeddings from SQLite."""
        if self.db is None:
            self.course_embeddings = {}
            self.cached_query_embeddings = {}
            return
        raw_course_vecs = self.db.load_course_embeddings()
        self.course_embeddings = {
            cid: _l2_normalize(vec)
            for cid, vec in raw_course_vecs.items()
            if isinstance(vec, list) and len(vec) > 0
        }
        raw_query_vecs = self.db.load_query_embeddings()
        self.cached_query_embeddings = {
            q.strip().lower(): _l2_normalize(vec)
            for q, vec in raw_query_vecs.items()
            if isinstance(vec, list) and len(vec) > 0
        }

    def has_dense_embeddings(self) -> bool:
        return len(self.course_embeddings) > 0

    def _build_query_vector(
        self,
        positive_stems: List[str],
        expanded_terms: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Dict[str, float], Dict[str, float], float]:
        """
        Build L2-normable TF-IDF query vector plus per-stem multiplier (1.0 for original,
        < 1.0 for expanded terms) so expansion boosts recall gently without overpowering exact matches.
        """
        counts = Counter(positive_stems)
        q_vec: Dict[str, float] = {}
        stem_multipliers: Dict[str, float] = {}

        for stem, tf_q in counts.items():
            if stem in self.index.index:
                w = (1.0 + math.log(tf_q)) * self.index.idf(stem)
                q_vec[stem] = w
                stem_multipliers[stem] = 1.0

        for exp in expanded_terms or []:
            st = exp.get("stem", "")
            wt = float(exp.get("weight", 0.4))
            if st and st not in q_vec and st in self.index.index:
                q_vec[st] = wt * self.index.idf(st)
                stem_multipliers[st] = wt

        q_norm = math.sqrt(sum(w * w for w in q_vec.values()))
        return q_vec, stem_multipliers, (q_norm if q_norm > 0.0 else 1.0)

    def _lsa_query_fallback_scores(
        self,
        positive_stems: List[str],
        candidate_ids: Optional[Set[str]] = None,
    ) -> Dict[str, float]:
        """
        Pure-Python co-occurrence semantic fallback used only if Sentence Transformer
        query embeddings are unavailable (e.g. standalone CLI without Node bridge).
        Expands query profile across top co-occurring corpus stems via PMI weights.
        """
        if not positive_stems:
            return {}
        n = max(self.index.num_docs, 1)
        semantic_q_vec: Dict[str, float] = {}
        for st in set(positive_stems):
            if st in self.index.index:
                semantic_q_vec[st] = semantic_q_vec.get(st, 0.0) + self.index.idf(st)
            df_q = self.index.doc_freq.get(st, 0)
            if df_q == 0:
                continue
            for co_st, co_cnt in self.index.cooccurrence.get(st, {}).items():
                if co_cnt < 2 or co_st in semantic_q_vec:
                    continue
                df_c = self.index.doc_freq.get(co_st, 1)
                pmi = math.log2((co_cnt * n) / (df_q * df_c))
                if pmi > 1.2:
                    semantic_q_vec[co_st] = max(semantic_q_vec.get(co_st, 0.0), 0.35 * min(pmi / 4.0, 1.0) * self.index.idf(co_st))

        q_norm = math.sqrt(sum(w * w for w in semantic_q_vec.values()))
        if q_norm <= 0.0:
            return {}

        doc_ids = candidate_ids if candidate_ids is not None else self.index.all_doc_ids
        scores: Dict[str, float] = {}
        for doc_id in doc_ids:
            d_vec = self.index.doc_vectors.get(doc_id, {})
            d_norm = self.index.doc_norms.get(doc_id, 1.0)
            dot = sum(w * d_vec[t] for t, w in semantic_q_vec.items() if t in d_vec)
            if dot > 0.0:
                scores[doc_id] = round(dot / (q_norm * d_norm), 4)
        return scores

    def _retrieve_lexical(
        self,
        model: str,
        pq: Dict[str, Any],
        candidate_ids: Set[str],
    ) -> Dict[str, Any]:
        positive_stems: List[str] = pq["positive_stems"]
        expanded_terms: List[Dict[str, Any]] = pq.get("expanded_terms", [])

        # Include expanded stems in candidate pool if not Boolean-constrained
        all_candidates = set(candidate_ids)
        if not pq["has_boolean"] and model != "boolean":
            for exp in expanded_terms:
                all_candidates |= self.index.get_doc_set(exp["stem"])

        if not all_candidates:
            return {"scores": {}, "breakdowns": {}}

        q_vec, stem_multipliers, q_norm = self._build_query_vector(positive_stems, expanded_terms)
        scores: Dict[str, float] = {}
        breakdowns: Dict[str, List[Dict[str, Any]]] = {}

        if model == "boolean":
            for doc_id in all_candidates:
                matched_terms = []
                for stem in set(positive_stems):
                    postings = self.index.get_postings(stem)
                    if doc_id in postings:
                        p = postings[doc_id]
                        matched_terms.append({
                            "stem": stem,
                            "term": self.index.stem_to_surface.get(stem, stem),
                            "tf": p.raw_tf,
                            "df": self.index.doc_freq.get(stem, 0),
                            "idf": round(self.index.idf(stem), 4),
                            "contribution": 1.0,
                            "fields": p.fields,
                            "is_expanded": False,
                        })
                scores[doc_id] = 1.0 if not positive_stems else round(1.0 + 0.01 * len(matched_terms), 4)
                breakdowns[doc_id] = matched_terms
            return {"scores": scores, "breakdowns": breakdowns}

        # Okapi BM25 parameters (standard TREC defaults: k1=1.5, b=0.75)
        k1 = 1.5
        b = 0.75
        slope = 0.25
        avgdl = max(self.index.avg_doc_length, 1.0)

        for doc_id in all_candidates:
            d_vec = self.index.doc_vectors.get(doc_id, {})
            d_norm = self.index.doc_norms.get(doc_id, 1.0)
            dl = self.index.doc_lengths.get(doc_id, 1)
            pivoted_norm = (1.0 - slope) + slope * (dl / avgdl)
            bm25_norm = 1.0 - b + b * (dl / avgdl)

            total_score = 0.0
            term_details: List[Dict[str, Any]] = []

            for stem, q_weight in q_vec.items():
                postings = self.index.get_postings(stem)
                if doc_id not in postings:
                    continue
                entry = postings[doc_id]
                mult = stem_multipliers.get(stem, 1.0)
                idf_val = self.index.idf(stem)

                if model == "cosine":
                    d_weight = d_vec.get(stem, 0.0)
                    contrib = (q_weight * d_weight) / (q_norm * d_norm)
                elif model == "vsm":
                    sub_tf = 1.0 + math.log(entry.weighted_tf)
                    contrib = (sub_tf * idf_val * q_weight) / pivoted_norm
                elif model == "bm25":
                    bm25_idf_val = self.index.bm25_idf(stem)
                    tf_val = entry.weighted_tf
                    contrib = mult * bm25_idf_val * ((tf_val * (k1 + 1.0)) / (tf_val + k1 * bm25_norm))
                    if mult >= 1.0 and "title" in entry.fields:
                        contrib += 0.35 * bm25_idf_val
                    idf_val = bm25_idf_val
                else:  # tfidf
                    contrib = mult * entry.weighted_tf * idf_val

                total_score += contrib
                term_details.append({
                    "stem": stem,
                    "term": self.index.stem_to_surface.get(stem, stem),
                    "tf": entry.raw_tf,
                    "weighted_tf": round(entry.weighted_tf, 2),
                    "df": self.index.doc_freq.get(stem, 0),
                    "idf": round(idf_val, 4),
                    "contribution": round(contrib, 4),
                    "fields": entry.fields,
                    "is_expanded": mult < 1.0,
                })

            if total_score > 0.0:
                term_details.sort(key=lambda t: -t["contribution"])
                scores[doc_id] = round(total_score, 4)
                breakdowns[doc_id] = term_details

        return {"scores": scores, "breakdowns": breakdowns}

    def _retrieve_semantic(
        self,
        raw_query: str,
        pq: Dict[str, Any],
        query_embedding: Optional[List[float]] = None,
        allowed_doc_ids: Optional[Set[str]] = None,
    ) -> Tuple[Dict[str, float], str]:
        """
        Compute dense cosine similarity between query embedding and course embeddings.
        Falls back to cached query embedding in SQLite or pure-Python co-occurrence LSA.
        """
        q_vec = query_embedding
        if q_vec is None:
            q_vec = self.cached_query_embeddings.get(raw_query.strip().lower())

        if q_vec and self.course_embeddings:
            q_normed = _l2_normalize(q_vec)
            doc_pool = allowed_doc_ids if allowed_doc_ids is not None else set(self.course_embeddings.keys())
            scores: Dict[str, float] = {}
            for cid in doc_pool:
                c_vec = self.course_embeddings.get(cid)
                if not c_vec or len(c_vec) != len(q_normed):
                    continue
                sim = _dot(q_normed, c_vec)
                if sim > 0.08:
                    scores[cid] = round(sim, 4)
            return scores, self.embedding_model_name

        fallback = self._lsa_query_fallback_scores(pq["positive_stems"], allowed_doc_ids)
        return fallback, "lsa_cooccurrence_fallback"

    def retrieve(
        self,
        raw_query: str,
        model: str = "cosine",
        processed_query: Optional[Dict[str, Any]] = None,
        query_embedding: Optional[List[float]] = None,
        fusion: str = "rrf",
    ) -> Dict[str, Any]:
        """
        Retrieve and score matching course IDs for the given query and model.
        """
        if model not in AVAILABLE_MODELS:
            model = "hybrid"

        pq = processed_query or self.query_processor.process_query(raw_query)
        has_bool: bool = pq["has_boolean"]
        ast: Optional[BooleanASTNode] = pq["ast"]
        positive_stems: List[str] = pq["positive_stems"]
        phrases: List[str] = pq.get("phrases") or []

        # Boolean filter set if Boolean operators exist or model == 'boolean'
        if has_bool or model == "boolean":
            bool_candidates = self.query_processor.evaluate_boolean_ast(ast)
        else:
            bool_candidates = set()
            for stem in set(positive_stems):
                bool_candidates |= self.index.get_doc_set(stem)

        if phrases:
            base_pool = bool_candidates if bool_candidates else self.index.all_doc_ids
            phrase_matched = {
                cid for cid in base_pool
                if all(self.index.match_phrase(ph, cid) for ph in phrases)
            }
            bool_candidates = phrase_matched

        if model in ("cosine", "vsm", "tfidf", "bm25", "boolean"):
            lex = self._retrieve_lexical(model, pq, bool_candidates)
            if phrases:
                lex["scores"] = {k: v for k, v in lex["scores"].items() if k in bool_candidates}
            return {
                "model": model,
                "scores": lex["scores"],
                "breakdowns": lex["breakdowns"],
                "semantic_backend": None,
                "fusion_method": None,
            }

        allowed_pool = bool_candidates if (has_bool or phrases) else None

        if model == "semantic":
            sem_scores, backend = self._retrieve_semantic(
                raw_query, pq, query_embedding=query_embedding, allowed_doc_ids=allowed_pool
            )
            lex_for_explain = self._retrieve_lexical("bm25", pq, set(sem_scores.keys()))
            return {
                "model": "semantic",
                "scores": sem_scores,
                "breakdowns": lex_for_explain["breakdowns"],
                "semantic_backend": backend,
                "fusion_method": None,
                "semantic_scores": sem_scores,
            }

        # Hybrid Search: Combine BM25 + Semantic Similarity
        lex_bm25 = self._retrieve_lexical("bm25", pq, bool_candidates)
        bm25_scores: Dict[str, float] = lex_bm25["scores"]
        if phrases:
            bm25_scores = {k: v for k, v in bm25_scores.items() if k in bool_candidates}
        sem_scores, backend = self._retrieve_semantic(
            raw_query, pq, query_embedding=query_embedding, allowed_doc_ids=allowed_pool
        )

        bm25_ranked = [cid for cid, _ in sorted(bm25_scores.items(), key=lambda x: (-x[1], x[0]))]
        sem_ranked = [cid for cid, _ in sorted(sem_scores.items(), key=lambda x: (-x[1], x[0]))]

        bm25_rank_map = {cid: idx + 1 for idx, cid in enumerate(bm25_ranked)}
        sem_rank_map = {cid: idx + 1 for idx, cid in enumerate(sem_ranked)}

        all_hybrid_ids = set(bm25_scores.keys()) | set(sem_scores.keys())
        if has_bool or phrases:
            all_hybrid_ids &= bool_candidates

        hybrid_scores: Dict[str, float] = {}
        hybrid_details: Dict[str, Dict[str, Any]] = {}

        if fusion == "linear":
            max_bm25 = max(bm25_scores.values()) if bm25_scores else 1.0
            min_bm25 = min(bm25_scores.values()) if bm25_scores else 0.0
            span_bm25 = (max_bm25 - min_bm25) if max_bm25 > min_bm25 else 1.0

            max_sem = max(sem_scores.values()) if sem_scores else 1.0
            min_sem = min(sem_scores.values()) if sem_scores else 0.0
            span_sem = (max_sem - min_sem) if max_sem > min_sem else 1.0

            for cid in all_hybrid_ids:
                norm_bm25 = ((bm25_scores[cid] - min_bm25) / span_bm25) if cid in bm25_scores else 0.0
                norm_sem = ((sem_scores[cid] - min_sem) / span_sem) if cid in sem_scores else 0.0
                score = 0.5 * norm_bm25 + 0.5 * norm_sem
                hybrid_scores[cid] = round(score, 4)
                hybrid_details[cid] = {
                    "bm25_score": bm25_scores.get(cid, 0.0),
                    "bm25_rank": bm25_rank_map.get(cid),
                    "semantic_score": sem_scores.get(cid, 0.0),
                    "semantic_rank": sem_rank_map.get(cid),
                    "fusion": "linear",
                }
        else:
            # Reciprocal Rank Fusion (RRF, k=60)
            rrf_k = 60.0
            for cid in all_hybrid_ids:
                s = 0.0
                if cid in bm25_rank_map:
                    s += 1.0 / (rrf_k + bm25_rank_map[cid])
                if cid in sem_rank_map:
                    s += 1.0 / (rrf_k + sem_rank_map[cid])
                hybrid_scores[cid] = round(s, 5)
                hybrid_details[cid] = {
                    "bm25_score": bm25_scores.get(cid, 0.0),
                    "bm25_rank": bm25_rank_map.get(cid),
                    "semantic_score": sem_scores.get(cid, 0.0),
                    "semantic_rank": sem_rank_map.get(cid),
                    "fusion": "rrf",
                }

        return {
            "model": "hybrid",
            "scores": hybrid_scores,
            "breakdowns": lex_bm25["breakdowns"],
            "hybrid_details": hybrid_details,
            "semantic_backend": backend,
            "fusion_method": fusion,
        }

    def find_similar_courses(
        self,
        course_id: str,
        top_k: int = 4,
        course_map: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Recommend related courses combining:
        - Dense Sentence Transformer semantic similarity (when available)
        - L2-normalized TF-IDF Cosine Similarity
        - Overlapping skills, topics, and category affinity
        """
        target_vec = self.index.doc_vectors.get(course_id)
        if not target_vec:
            return []
        target_norm = self.index.doc_norms.get(course_id, 1.0)
        target_emb = self.course_embeddings.get(course_id)
        target_course = course_map.get(course_id) if course_map else None
        target_skills = set(s.lower() for s in target_course.get("skills", [])) if target_course else set()
        target_topics = set(t.lower() for t in target_course.get("topics", [])) if target_course else set()

        sims: List[Dict[str, Any]] = []
        for other_id, other_vec in self.index.doc_vectors.items():
            if other_id == course_id:
                continue
            other_norm = self.index.doc_norms.get(other_id, 1.0)
            dot = sum(w * other_vec[t] for t, w in target_vec.items() if t in other_vec)
            lex_cos = (dot / (target_norm * other_norm)) if dot > 0.0 else 0.0

            sem_cos = 0.0
            other_emb = self.course_embeddings.get(other_id)
            if target_emb and other_emb and len(target_emb) == len(other_emb):
                sem_cos = max(0.0, _dot(target_emb, other_emb))

            shared_skills: List[str] = []
            shared_topics: List[str] = []
            meta_bonus = 0.0
            if course_map and other_id in course_map and target_course:
                oc = course_map[other_id]
                o_skills = {s.lower(): s for s in oc.get("skills", [])}
                o_topics = {t.lower(): t for t in oc.get("topics", [])}
                shared_skills = [o_skills[k] for k in (target_skills & set(o_skills.keys()))]
                shared_topics = [o_topics[k] for k in (target_topics & set(o_topics.keys()))]
                cat_match = 1.0 if oc.get("category") == target_course.get("category") else 0.0
                skill_jaccard = len(shared_skills) / max(len(target_skills | set(o_skills.keys())), 1)
                meta_bonus = 0.5 * cat_match + 0.5 * skill_jaccard

            if target_emb and other_emb:
                combined = 0.55 * sem_cos + 0.35 * lex_cos + 0.10 * meta_bonus
            else:
                combined = 0.85 * lex_cos + 0.15 * meta_bonus

            if combined > 0.05:
                sims.append({
                    "course_id": other_id,
                    "similarity": round(combined, 4),
                    "semantic_similarity": round(sem_cos, 4) if target_emb and other_emb else None,
                    "lexical_similarity": round(lex_cos, 4),
                    "shared_skills": shared_skills[:4],
                    "shared_topics": shared_topics[:4],
                })

        sims.sort(key=lambda x: -x["similarity"])
        return sims[:top_k]

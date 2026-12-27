"""
Inverted Index Construction Module for Course Finder 2.0.

Builds, persists, and maintains:
1. Field-aware Positional Inverted Index: stemmed_term -> { doc_id: PostingEntry }
   storing raw TF, field-weighted TF, matched fields, and token positions
2. Document frequency table (df) and inverse document frequency (idf)
3. Document length statistics and L2 vector norms for Cosine Similarity
4. Unstemmed vocabulary frequency table (for spelling correction & autocomplete)
5. Term co-occurrence matrix (for PMI-based related keywords & query expansion)
6. Efficient disk persistence (pickle + SHA-256 corpus signature verification)
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import pickle
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .preprocessing import STOP_WORDS, normalize_text, preprocess_text, remove_stopwords, stem_token, tokenize


FIELD_WEIGHTS = {
    "title": 3.2,
    "topics": 2.2,
    "skills": 2.0,
    "learning_objectives": 1.6,
    "category": 1.6,
    "subcategory": 1.4,
    "syllabus": 1.3,
    "lessons": 1.2,
    "description": 1.0,
    "readings": 0.9,
    "transcripts": 0.7,
}

DEFAULT_INDEX_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "inverted_index.pkl"


@dataclass
class PostingEntry:
    """Stores term occurrences, field-weighted frequency, and token positions within a course."""
    doc_id: str
    raw_tf: int = 0
    weighted_tf: float = 0.0
    fields: List[str] = field(default_factory=list)
    positions: Dict[str, List[int]] = field(default_factory=dict)


class InvertedIndex:
    """
    Positional, field-weighted Inverted Index mapping stemmed vocabulary terms
    to course document postings with disk persistence support.
    """

    def __init__(self) -> None:
        self.index: Dict[str, Dict[str, PostingEntry]] = defaultdict(dict)
        self.doc_freq: Dict[str, int] = {}
        self.doc_lengths: Dict[str, int] = {}
        self.doc_vectors: Dict[str, Dict[str, float]] = {}
        self.doc_norms: Dict[str, float] = {}
        self.all_doc_ids: Set[str] = set()
        self.num_docs: int = 0
        self.avg_doc_length: float = 0.0
        self.surface_vocab: Counter[str] = Counter()
        self.stem_to_surface: Dict[str, str] = {}
        self._stem_surface_counts: Dict[str, Counter[str]] = defaultdict(Counter)
        self.cooccurrence: Dict[str, Counter[str]] = defaultdict(Counter)
        self.autocomplete_phrases: List[Dict[str, str]] = []
        self.corpus_ngrams: Counter[str] = Counter()
        self.doc_norm_text: Dict[str, str] = {}
        self.corpus_signature: str = ""

    @staticmethod
    def compute_corpus_signature(courses: List[Dict[str, Any]]) -> str:
        """Compute deterministic SHA-256 signature of course catalog for cache validation."""
        h = hashlib.sha256()
        for c in sorted(courses, key=lambda x: x["course_id"]):
            line = json.dumps(
                [
                    c["course_id"],
                    c.get("title", ""),
                    c.get("original_content") or c.get("description", ""),
                    c.get("category", ""),
                    c.get("topics", []),
                    c.get("skills", []),
                    c.get("learning_objectives", []),
                    len(c.get("modules") or []),
                    len(c.get("readings") or []),
                    len(c.get("transcripts") or []),
                    sum(len(str(r.get("content_text", ""))) for r in (c.get("readings") or []) if isinstance(r, dict)),
                    sum(len(str(t.get("text", ""))) for t in (c.get("transcripts") or []) if isinstance(t, dict)),
                ],
                sort_keys=True,
                ensure_ascii=False,
            )
            h.update(line.encode("utf-8"))
        return h.hexdigest()

    def build(self, courses: List[Dict[str, Any]]) -> None:
        """Index the entire course catalog in a deterministic pass with positional tracking."""
        self.index.clear()
        self.doc_freq.clear()
        self.doc_lengths.clear()
        self.doc_vectors.clear()
        self.doc_norms.clear()
        self.all_doc_ids.clear()
        self.surface_vocab.clear()
        self._stem_surface_counts.clear()
        self.stem_to_surface.clear()
        self.cooccurrence.clear()
        self.autocomplete_phrases.clear()
        self.corpus_ngrams.clear()
        self.doc_norm_text.clear()
        self.corpus_signature = self.compute_corpus_signature(courses)

        seen_phrases: Set[str] = set()
        total_tokens = 0
        connector_words = {"for", "with", "and", "of", "in", "to", "using", "on", "في", "من", "مع"}

        for course in courses:
            doc_id = course["course_id"]
            self.all_doc_ids.add(doc_id)

            for phrase, kind in (
                [(course["title"], "Course")]
                + [(t, "Topic") for t in course.get("topics", [])]
                + [(s, "Skill") for s in course.get("skills", [])]
                + [(course.get("category", ""), "Category")]
                + [(course.get("subcategory", ""), "Subcategory")]
                + [(course.get("provider", ""), "Platform")]
            ):
                if not phrase:
                    continue
                low = phrase.lower()
                if low not in seen_phrases:
                    seen_phrases.add(low)
                    self.autocomplete_phrases.append({"text": phrase, "type": kind})

            orig_body = course.get("original_content") or course.get("description", "")
            syllabus_text = " ".join(
                f"{item.get('title', '')} {item.get('description', '')}"
                if isinstance(item, dict)
                else str(item)
                for item in (course.get("syllabus") or [])
            )

            phrase_src = f"{course.get('title', '')}. {orig_body}"
            norm_src = normalize_text(phrase_src)
            self.doc_norm_text[doc_id] = norm_src
            raw_words = tokenize(norm_src)
            doc_ngrams: Set[str] = set()
            for n in (2, 3):
                for idx in range(len(raw_words) - n + 1):
                    gram = raw_words[idx : idx + n]
                    if gram[0] in STOP_WORDS or gram[-1] in STOP_WORDS:
                        continue
                    if any(len(w) <= 1 and w not in {"c", "r"} for w in gram):
                        continue
                    if n == 3 and gram[1] in STOP_WORDS and gram[1] not in connector_words:
                        continue
                    if all(w in STOP_WORDS for w in gram):
                        continue
                    doc_ngrams.add(" ".join(gram))
            for ng in doc_ngrams:
                self.corpus_ngrams[ng] += 1

            lessons_text_parts: List[str] = []
            for mod in (course.get("modules") or []):
                if isinstance(mod, dict):
                    lessons_text_parts.append(str(mod.get("title", "")))
                    lessons_text_parts.append(str(mod.get("description", "")))
                    for les in (mod.get("lessons") or []):
                        if isinstance(les, dict):
                            lessons_text_parts.append(str(les.get("title", "")))
                            lessons_text_parts.append(str(les.get("description", "")))
            lessons_text = " ".join(p for p in lessons_text_parts if p)

            readings_text = " ".join(
                f"{rd.get('title', '')} {rd.get('content_text', '')}"
                for rd in (course.get("readings") or [])
                if isinstance(rd, dict)
            )
            transcripts_text = " ".join(
                str(tr.get("text", ""))
                for tr in (course.get("transcripts") or [])
                if isinstance(tr, dict)
            )

            field_texts = {
                "title": course.get("title", ""),
                "topics": " ".join(course.get("topics", [])),
                "skills": " ".join(course.get("skills", [])),
                "learning_objectives": " ".join(course.get("learning_objectives", [])),
                "category": course.get("category", ""),
                "subcategory": course.get("subcategory", ""),
                "syllabus": syllabus_text,
                "lessons": lessons_text,
                "description": orig_body,
                "readings": readings_text,
                "transcripts": transcripts_text,
            }

            doc_raw_len = 0
            doc_unique_stems: Set[str] = set()

            for field_name, text in field_texts.items():
                if not text:
                    continue
                weight = FIELD_WEIGHTS[field_name]
                norm = normalize_text(text)
                raw_tokens = tokenize(norm)
                filtered_tokens = remove_stopwords(raw_tokens)
                stemmed = [stem_token(t) for t in filtered_tokens]

                for surf, stem in zip(filtered_tokens, stemmed):
                    self.surface_vocab[surf] += 1
                    self._stem_surface_counts[stem][surf] += 1

                doc_raw_len += len(stemmed)
                for pos, stem in enumerate(stemmed):
                    doc_unique_stems.add(stem)
                    postings = self.index[stem]
                    if doc_id not in postings:
                        postings[doc_id] = PostingEntry(doc_id=doc_id)
                    entry = postings[doc_id]
                    entry.raw_tf += 1
                    entry.weighted_tf += weight
                    if field_name not in entry.fields:
                        entry.fields.append(field_name)
                    if field_name not in entry.positions:
                        entry.positions[field_name] = []
                    entry.positions[field_name].append(pos)

            self.doc_lengths[doc_id] = max(doc_raw_len, 1)
            total_tokens += self.doc_lengths[doc_id]

            unique_list = sorted(doc_unique_stems)
            for i, s1 in enumerate(unique_list):
                for s2 in unique_list[i + 1:]:
                    self.cooccurrence[s1][s2] += 1
                    self.cooccurrence[s2][s1] += 1

        self.num_docs = len(courses)
        self.avg_doc_length = total_tokens / max(self.num_docs, 1)

        for stem, postings in self.index.items():
            self.doc_freq[stem] = len(postings)
            if stem in self._stem_surface_counts:
                self.stem_to_surface[stem] = self._stem_surface_counts[stem].most_common(1)[0][0]
            else:
                self.stem_to_surface[stem] = stem

        for doc_id in self.all_doc_ids:
            self.doc_vectors[doc_id] = {}

        for stem, postings in self.index.items():
            idf_val = self.idf(stem)
            for doc_id, entry in postings.items():
                sublinear_tf = 1.0 + math.log(entry.weighted_tf)
                self.doc_vectors[doc_id][stem] = sublinear_tf * idf_val

        for doc_id, vec in self.doc_vectors.items():
            norm = math.sqrt(sum(w * w for w in vec.values()))
            self.doc_norms[doc_id] = norm if norm > 0.0 else 1.0

    def match_phrase(self, phrase: str, doc_id: str) -> bool:
        """Check exact phrase match using positional adjacency and normalized substring verification."""
        norm_phrase = normalize_text(phrase)
        if not norm_phrase:
            return False
        doc_norm = self.doc_norm_text.get(doc_id, "")
        if doc_norm and f" {norm_phrase} " in f" {doc_norm} ":
            return True
        stems = preprocess_text(phrase)
        if not stems:
            return False
        if len(stems) == 1:
            return doc_id in self.index.get(stems[0], {})
        first_entry = self.index.get(stems[0], {}).get(doc_id)
        if not first_entry:
            return False
        for field_name, start_positions in first_entry.positions.items():
            if field_name in ("category", "subcategory"):
                continue
            for p0 in start_positions:
                matched_all = True
                for offset, st in enumerate(stems[1:], start=1):
                    ent = self.index.get(st, {}).get(doc_id)
                    if not ent or (p0 + offset) not in ent.positions.get(field_name, []):
                        matched_all = False
                        break
                if matched_all:
                    return True
        return False

    def save_to_disk(self, path: Optional[Path] = None) -> None:
        """Persist built inverted index to disk for fast subsequent loads."""
        target = path or DEFAULT_INDEX_CACHE_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format_version": 4,
            "corpus_signature": self.corpus_signature,
            "index": dict(self.index),
            "doc_freq": self.doc_freq,
            "doc_lengths": self.doc_lengths,
            "doc_vectors": self.doc_vectors,
            "doc_norms": self.doc_norms,
            "all_doc_ids": self.all_doc_ids,
            "num_docs": self.num_docs,
            "avg_doc_length": self.avg_doc_length,
            "surface_vocab": self.surface_vocab,
            "stem_to_surface": self.stem_to_surface,
            "cooccurrence": dict(self.cooccurrence),
            "autocomplete_phrases": self.autocomplete_phrases,
            "corpus_ngrams": self.corpus_ngrams,
            "doc_norm_text": self.doc_norm_text,
        }
        tmp_target = target.with_name(f"{target.name}.tmp")
        try:
            with open(tmp_target, "wb") as f:
                pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_target, target)
        except Exception:
            try:
                if tmp_target.exists():
                    tmp_target.unlink()
            except OSError:
                pass
            raise

    def load_from_disk(self, courses: List[Dict[str, Any]], path: Optional[Path] = None) -> bool:
        """Load persisted index if corpus signature matches; return True if loaded."""
        target = path or DEFAULT_INDEX_CACHE_PATH
        if not target.exists():
            return False
        expected_sig = self.compute_corpus_signature(courses)
        try:
            with open(target, "rb") as f:
                payload = pickle.load(f)
            if payload.get("format_version") != 4 or payload.get("corpus_signature") != expected_sig:
                return False
            self.corpus_signature = expected_sig
            self.index = defaultdict(dict, payload["index"])
            self.doc_freq = payload["doc_freq"]
            self.doc_lengths = payload["doc_lengths"]
            self.doc_vectors = payload["doc_vectors"]
            self.doc_norms = payload["doc_norms"]
            self.all_doc_ids = payload["all_doc_ids"]
            self.num_docs = payload["num_docs"]
            self.avg_doc_length = payload["avg_doc_length"]
            self.surface_vocab = payload["surface_vocab"]
            self.stem_to_surface = payload["stem_to_surface"]
            self.cooccurrence = defaultdict(Counter, payload["cooccurrence"])
            self.autocomplete_phrases = payload["autocomplete_phrases"]
            self.corpus_ngrams = payload.get("corpus_ngrams", Counter())
            self.doc_norm_text = payload.get("doc_norm_text", {})
            return True
        except Exception:
            # Remove a corrupted/incompatible cache file so build_or_load regenerates it cleanly
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            return False

    def build_or_load(self, courses: List[Dict[str, Any]], path: Optional[Path] = None) -> bool:
        """Load cached index if valid, otherwise rebuild and save to disk. Returns True if rebuilt."""
        if self.load_from_disk(courses, path):
            return False
        self.build(courses)
        self.save_to_disk(path)
        return True

    def idf(self, stem: str) -> float:
        """Smoothed Inverse Document Frequency: ln((N + 1) / (df + 1)) + 1."""
        df = self.doc_freq.get(stem, 0)
        return math.log((self.num_docs + 1.0) / (df + 1.0)) + 1.0

    def bm25_idf(self, stem: str) -> float:
        """Robertson-Sparck Jones BM25 IDF: ln((N - df + 0.5) / (df + 0.5) + 1)."""
        df = self.doc_freq.get(stem, 0)
        return math.log(((self.num_docs - df + 0.5) / (df + 0.5)) + 1.0)

    def get_postings(self, stem: str) -> Dict[str, PostingEntry]:
        """Return posting dictionary { doc_id: PostingEntry } for a stemmed term."""
        return self.index.get(stem, {})

    def get_doc_set(self, stem: str) -> Set[str]:
        """Return set of document IDs containing the stemmed term."""
        return set(self.index.get(stem, {}).keys())

    def inspect_term(self, raw_term: str) -> Dict[str, Any]:
        """Return full inverted index posting details including positions for a term."""
        stems = preprocess_text(raw_term)
        if not stems:
            return {"raw_term": raw_term, "stem": None, "df": 0, "idf": 0.0, "bm25_idf": 0.0, "postings": []}
        stem = stems[0]
        postings = self.get_postings(stem)
        sorted_postings = sorted(
            postings.values(),
            key=lambda p: (-p.weighted_tf, p.doc_id)
        )
        return {
            "raw_term": raw_term,
            "stem": stem,
            "df": self.doc_freq.get(stem, 0),
            "idf": round(self.idf(stem), 4),
            "bm25_idf": round(self.bm25_idf(stem), 4),
            "postings": [
                {
                    "doc_id": p.doc_id,
                    "raw_tf": p.raw_tf,
                    "weighted_tf": round(p.weighted_tf, 2),
                    "fields": p.fields,
                    "positions": p.positions,
                }
                for p in sorted_postings
            ],
        }

    def get_stats(self) -> Dict[str, Any]:
        """Return summary statistics of the constructed Inverted Index."""
        total_postings = sum(len(p) for p in self.index.values())
        top_terms = sorted(
            self.doc_freq.items(),
            key=lambda x: (-x[1], x[0])
        )[:20]
        return {
            "total_documents": self.num_docs,
            "vocabulary_size": len(self.index),
            "surface_vocabulary_size": len(self.surface_vocab),
            "total_postings": total_postings,
            "avg_document_length": round(self.avg_doc_length, 2),
            "top_indexed_terms": [
                {
                    "stem": stem,
                    "example_word": self.stem_to_surface.get(stem, stem),
                    "df": df,
                    "idf": round(self.idf(stem), 4),
                }
                for stem, df in top_terms
            ],
        }

"""
Query Processing Module for Course Finder 2.0.

Implements:
1. Boolean Query Parser & Evaluator (supports AND, OR, NOT, and parentheses)
2. Consistent Query Preprocessing (normalization, tokenization, stop-word removal, lemmatization, stemming)
3. Query-term weighting & Query Expansion (CS domain synonym/acronym thesaurus + high-PMI terms)
4. Spelling Correction (Damerau-Levenshtein edit distance weighted by corpus frequency)
5. Autocomplete Search Suggestions (prefix and substring matching over courses, topics, skills, platforms)
6. Related Keyword Suggestions (PMI co-occurrence scoring over inverted index)
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

from .inverted_index import InvertedIndex
from .preprocessing import (
    STOP_WORDS,
    detect_language,
    extract_phrases,
    is_arabic_token,
    lemmatize_token,
    normalize_text,
    preprocess_text,
    preprocess_with_trace,
    remove_stopwords,
    stem_token,
    tokenize,
)


BOOLEAN_OPERATORS = {"AND", "OR", "NOT"}

# Careful CS acronym & domain synonym map for conservative query expansion
CS_SYNONYM_MAP: Dict[str, List[str]] = {
    "ml": ["machine", "learning"],
    "ai": ["artificial", "intelligence"],
    "dl": ["deep", "learning"],
    "nlp": ["natural", "language", "processing"],
    "llm": ["language", "model", "transformer"],
    "llms": ["language", "model", "transformer"],
    "ir": ["information", "retrieval"],
    "db": ["database", "sql"],
    "dbms": ["database", "relational"],
    "os": ["operating", "system"],
    "k8s": ["kubernetes", "container"],
    "cv": ["computer", "vision"],
    "dsa": ["algorithms", "data", "structures"],
    "oop": ["object", "oriented"],
    "sec": ["security", "cryptography"],
    "cyber": ["cybersecurity", "security"],
    "dev": ["software", "engineering"],
    "js": ["javascript"],
    "ts": ["typescript"],
    "py": ["python"],
    "tf": ["tensorflow"],
    "nn": ["neural", "network"],
    "cnn": ["convolutional", "neural"],
    "rnn": ["recurrent", "neural"],
    "rl": ["reinforcement", "learning"],
    "rag": ["retrieval", "generation"],
    "api": ["rest", "backend"],
    "sql": ["relational", "database"],
    "docker": ["container"],
    "containers": ["docker", "kubernetes"],
    "crypto": ["cryptography"],
}


@dataclass
class BooleanASTNode:
    kind: str  # "TERM", "AND", "OR", "NOT"
    value: Optional[str] = None
    left: Optional["BooleanASTNode"] = None
    right: Optional["BooleanASTNode"] = None


def _damerau_levenshtein(a: str, b: str) -> int:
    """Compute Damerau-Levenshtein edit distance between two strings."""
    la, lb = len(a), len(b)
    if a == b:
        return 0
    if abs(la - lb) > 2:
        return abs(la - lb)

    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j

    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(
                d[i - 1][j] + 1,
                d[i][j - 1] + 1,
                d[i - 1][j - 1] + cost,
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + cost)
    return d[la][lb]


class QueryProcessor:
    """Processes raw user queries into Boolean ASTs, stemmed/expanded vectors, corrections, and suggestions."""

    def __init__(self, index: InvertedIndex) -> None:
        self.index = index
        self._vocab_words = list(index.surface_vocab.keys())

    def refresh_vocab(self) -> None:
        self._vocab_words = list(self.index.surface_vocab.keys())

    # ------------------------------------------------------------------
    # Spelling Correction
    # ------------------------------------------------------------------
    def correct_word(self, word: str) -> Tuple[str, bool]:
        if not word or word.isdigit() or len(word) <= 2:
            return word, False

        if word in STOP_WORDS or word in self.index.surface_vocab:
            return word, False

        # Common English / conversational query words that should not be force-corrected
        # into unrelated corpus vocabulary (e.g., "become" -> "come").
        non_typo_english = {
            "want", "become", "becoming", "learn", "learning", "know", "need",
            "understand", "explain", "difference", "between", "compare", "comparison",
            "course", "courses", "class", "classes", "tutorial", "tutorials",
            "beginner", "beginners", "intermediate", "advanced", "career", "start",
            "starting", "someone", "anyone", "best", "good", "better", "top",
            "analyze", "analyzing", "scientist", "engineer", "developer", "analyst",
            "build", "building", "create", "creating", "make", "making", "using",
        }
        if word in non_typo_english:
            return word, False

        # Do not "correct" known CS acronyms or valid inflections of indexed words
        if word in CS_SYNONYM_MAP:
            return word, False
        if (
            lemmatize_token(word) in self.index.surface_vocab
            or any(
                inflection in self.index.surface_vocab and lemmatize_token(inflection) == word
                for inflection in (word + "s", word + "es", word + "ed", word + "ing")
            )
        ):
            return word, False

        is_ar = is_arabic_token(word)
        best_word = word
        best_score = -1.0
        max_dist = 1 if len(word) <= 4 else 2

        for cand in self._vocab_words:
            if is_arabic_token(cand) != is_ar:
                continue
            if abs(len(cand) - len(word)) > max_dist:
                continue
            dist = _damerau_levenshtein(word, cand)
            if 0 < dist <= max_dist:
                freq = self.index.surface_vocab[cand]
                score = (1000.0 if dist == 1 else 10.0) + math.log1p(freq)
                if cand[0] == word[0]:
                    score += 5.0
                if score > best_score:
                    best_score = score
                    best_word = cand

        return best_word, (best_word != word)

    def check_spelling(self, raw_query: str) -> Dict[str, Any]:
        if not raw_query.strip():
            return {"has_correction": False, "corrected_query": raw_query, "corrections": []}

        raw_parts = re.findall(r"\(|\)|[^\s()]+", raw_query)
        corrected_parts: List[str] = []
        corrections: List[Dict[str, str]] = []

        for part in raw_parts:
            if part in {"(", ")"} or part in BOOLEAN_OPERATORS or part.startswith('"') or part.endswith('"'):
                corrected_parts.append(part)
                continue

            norm = normalize_text(part)
            subtokens = tokenize(norm)
            if not subtokens:
                corrected_parts.append(part)
                continue

            new_subtokens = []
            changed = False
            for st in subtokens:
                fixed, was_fixed = self.correct_word(st)
                new_subtokens.append(fixed)
                if was_fixed:
                    changed = True
                    corrections.append({"original": st, "suggested": fixed})

            corrected_parts.append(" ".join(new_subtokens) if changed else part)

        corrected_query = " ".join(corrected_parts)
        corrected_query = re.sub(r"\(\s+", "(", corrected_query)
        corrected_query = re.sub(r"\s+\)", ")", corrected_query)

        return {
            "has_correction": len(corrections) > 0,
            "corrected_query": corrected_query,
            "corrections": corrections,
        }

    # ------------------------------------------------------------------
    # Query Expansion
    # ------------------------------------------------------------------
    def expand_query(
        self,
        filtered_tokens: List[str],
        positive_stems: List[str],
        has_boolean: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Carefully expand query using CS synonym/acronym dictionary plus
        conservative high-PMI co-occurrence terms. Returns weighted expansion
        entries without altering Boolean constraints.
        """
        if has_boolean or not positive_stems:
            return []

        existing_stems = set(positive_stems)
        expansions: List[Dict[str, Any]] = []
        seen_stems: Set[str] = set()

        # 1. Domain synonym / acronym expansion (weight 0.55)
        for tok in filtered_tokens:
            for syn in CS_SYNONYM_MAP.get(tok, []):
                st = stem_token(syn)
                if st not in existing_stems and st not in seen_stems and st in self.index.index:
                    seen_stems.add(st)
                    expansions.append({
                        "term": syn,
                        "stem": st,
                        "source": "synonym",
                        "weight": 0.55,
                    })

        # 2. High-PMI corpus co-occurrence expansion (top 2 only, weight 0.30, strict threshold)
        n = max(self.index.num_docs, 1)
        pmi_candidates: Dict[str, float] = {}
        for q_stem in existing_stems:
            df_q = self.index.doc_freq.get(q_stem, 0)
            if df_q == 0:
                continue
            for cand_stem, co_count in self.index.cooccurrence.get(q_stem, {}).items():
                if cand_stem in existing_stems or cand_stem in seen_stems or co_count < 3:
                    continue
                df_c = self.index.doc_freq.get(cand_stem, 1)
                pmi = math.log2((co_count * n) / (df_q * df_c))
                if pmi >= 2.2:
                    pmi_candidates[cand_stem] = pmi_candidates.get(cand_stem, 0.0) + pmi * math.log1p(co_count)

        for cand_stem, _ in sorted(pmi_candidates.items(), key=lambda x: -x[1])[:2]:
            surface = self.index.stem_to_surface.get(cand_stem, cand_stem)
            if len(surface) > 2:
                seen_stems.add(cand_stem)
                expansions.append({
                    "term": surface,
                    "stem": cand_stem,
                    "source": "pmi",
                    "weight": 0.30,
                })

        return expansions[:5]

    # ------------------------------------------------------------------
    # Boolean Query Parsing & Evaluation
    # ------------------------------------------------------------------
    @staticmethod
    def has_boolean_operators(raw_query: str) -> bool:
        tokens = re.findall(r"\b(?:AND|OR|NOT)\b", raw_query)
        return len(tokens) > 0

    def _tokenize_boolean(self, raw_query: str) -> List[Tuple[str, str]]:
        raw_lexemes = re.findall(r"\(|\)|\bAND\b|\bOR\b|\bNOT\b|[^\s()]+", raw_query)
        raw_tokens: List[Tuple[str, str]] = []

        for lex in raw_lexemes:
            if lex == "(":
                raw_tokens.append(("LPAREN", "("))
            elif lex == ")":
                raw_tokens.append(("RPAREN", ")"))
            elif lex in BOOLEAN_OPERATORS:
                raw_tokens.append(("OP", lex))
            else:
                stems = preprocess_text(lex)
                for st in stems:
                    raw_tokens.append(("TERM", st))

        final_tokens: List[Tuple[str, str]] = []
        for tok in raw_tokens:
            if final_tokens:
                prev_type, _ = final_tokens[-1]
                cur_type, cur_val = tok
                prev_is_expr_end = prev_type in ("TERM", "RPAREN")
                cur_is_expr_start = cur_type in ("TERM", "LPAREN") or (cur_type == "OP" and cur_val == "NOT")
                if prev_is_expr_end and cur_is_expr_start:
                    final_tokens.append(("OP", "AND"))
            final_tokens.append(tok)

        return final_tokens

    def parse_boolean_ast(self, raw_query: str) -> Optional[BooleanASTNode]:
        tokens = self._tokenize_boolean(raw_query)
        if not tokens:
            return None
        pos = [0]

        def peek() -> Optional[Tuple[str, str]]:
            return tokens[pos[0]] if pos[0] < len(tokens) else None

        def consume() -> Tuple[str, str]:
            t = tokens[pos[0]]
            pos[0] += 1
            return t

        def parse_or() -> Optional[BooleanASTNode]:
            node = parse_and()
            while peek() == ("OP", "OR"):
                consume()
                right = parse_and()
                if right is not None:
                    node = BooleanASTNode(kind="OR", left=node, right=right)
            return node

        def parse_and() -> Optional[BooleanASTNode]:
            node = parse_not()
            while peek() == ("OP", "AND"):
                consume()
                right = parse_not()
                if right is not None:
                    node = BooleanASTNode(kind="AND", left=node, right=right)
            return node

        def parse_not() -> Optional[BooleanASTNode]:
            if peek() == ("OP", "NOT"):
                consume()
                operand = parse_not()
                if operand is not None:
                    return BooleanASTNode(kind="NOT", left=operand)
                return None
            return parse_primary()

        def parse_primary() -> Optional[BooleanASTNode]:
            tok = peek()
            if tok is None:
                return None
            if tok[0] == "LPAREN":
                consume()
                inner = parse_or()
                if peek() and peek()[0] == "RPAREN":
                    consume()
                return inner
            if tok[0] == "TERM":
                consume()
                return BooleanASTNode(kind="TERM", value=tok[1])
            consume()
            return parse_primary()

        return parse_or()

    def evaluate_boolean_ast(self, node: Optional[BooleanASTNode]) -> Set[str]:
        if node is None:
            return set()
        if node.kind == "TERM":
            return self.index.get_doc_set(node.value or "")
        if node.kind == "NOT":
            inner_set = self.evaluate_boolean_ast(node.left)
            return self.index.all_doc_ids - inner_set
        if node.kind == "AND":
            left_set = self.evaluate_boolean_ast(node.left)
            right_set = self.evaluate_boolean_ast(node.right)
            return left_set & right_set
        if node.kind == "OR":
            left_set = self.evaluate_boolean_ast(node.left)
            right_set = self.evaluate_boolean_ast(node.right)
            return left_set | right_set
        return set()

    def extract_positive_stems(self, node: Optional[BooleanASTNode]) -> List[str]:
        if node is None:
            return []
        if node.kind == "TERM" and node.value:
            return [node.value]
        if node.kind == "NOT":
            return []
        return self.extract_positive_stems(node.left) + self.extract_positive_stems(node.right)

    def process_query(self, raw_query: str, expand: bool = False) -> Dict[str, Any]:
        phrases, unquoted = extract_phrases(raw_query)
        has_bool = self.has_boolean_operators(raw_query)
        lexical_query = re.sub(r"\b(?:AND|OR|NOT)\b", " ", f"{unquoted} {' '.join(phrases)}".strip())
        trace = preprocess_with_trace(lexical_query)
        ast = self.parse_boolean_ast(raw_query.replace('"', ' '))
        positive_stems = self.extract_positive_stems(ast) if has_bool else list(trace["stemmed_tokens"])
        spelling = self.check_spelling(raw_query)
        expanded_terms = self.expand_query(
            list(trace["filtered_tokens"]),
            positive_stems,
            has_boolean=has_bool,
        ) if expand else []

        return {
            "raw_query": raw_query,
            "phrases": phrases,
            "detected_language": detect_language(raw_query),
            "has_boolean": has_bool,
            "ast": ast,
            "positive_stems": positive_stems,
            "expanded_terms": expanded_terms,
            "trace": trace,
            "spelling": spelling,
        }

    # ------------------------------------------------------------------
    # Search Suggestions & Related Keywords
    # ------------------------------------------------------------------
    @staticmethod
    def _ordered_token_prefix_match(query_tokens: List[str], phrase_tokens: List[str]) -> bool:
        """Return True if query tokens prefix-match ordered words inside phrase_tokens."""
        if not query_tokens or len(query_tokens) > len(phrase_tokens):
            return False
        p_idx = 0
        matched = 0
        for qt in query_tokens:
            while p_idx < len(phrase_tokens):
                if phrase_tokens[p_idx].startswith(qt):
                    matched += 1
                    p_idx += 1
                    break
                p_idx += 1
            else:
                return False
        return matched == len(query_tokens)

    @staticmethod
    def _smart_title(phrase: str) -> str:
        acronyms = {
            "ai": "AI", "ml": "ML", "dl": "DL", "nlp": "NLP", "llm": "LLM",
            "llms": "LLMs", "ir": "IR", "db": "DB", "dbms": "DBMS", "os": "OS",
            "k8s": "K8s", "cv": "CV", "dsa": "DSA", "oop": "OOP", "js": "JS",
            "ts": "TS", "nn": "NN", "cnn": "CNN", "rnn": "RNN", "rl": "RL",
            "rag": "RAG", "api": "API", "sql": "SQL", "cs": "CS", "i/o": "I/O",
        }
        lower_connectors = {"for", "and", "or", "with", "in", "on", "to", "of", "vs", "between"}
        words = phrase.split()
        out: List[str] = []
        for idx, w in enumerate(words):
            wl = w.lower()
            if wl in acronyms:
                out.append(acronyms[wl])
            elif idx > 0 and wl in lower_connectors:
                out.append(wl)
            else:
                out.append(w.capitalize())
        return " ".join(out)

    def get_autocomplete_suggestions(
        self,
        raw_query: str,
        limit: int = 8,
        courses: Optional[List[Dict[str, Any]]] = None,
        semantic_scores: Optional[Dict[str, float]] = None,
        history_queries: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        General-purpose, context-aware intelligent autocomplete supporting:
        - Single words, partial words, multi-word phrases, connectors ("machine learning for")
        - Natural-language sentences, questions, goals, comparisons ("difference between AI and ML")
        - Misspelled queries (Damerau-Levenshtein correction)
        - CS acronyms & synonyms ("ml", "ai", "nlp", "dsa")
        - Dense Sentence Transformer semantic similarity + lexical BM25/TF-IDF + history frequency
        """
        q_stripped = raw_query.strip()
        if not q_stripped:
            return []

        ends_with_space = raw_query.endswith(" ")
        q_low = q_stripped.lower()
        pre_words = tokenize(normalize_text(q_low))
        if not pre_words:
            return []

        # If the final token is a short partial word that already prefixes multiple
        # indexed vocabulary words (e.g. "mach" -> "machine", "machinery"), treat it
        # as an in-progress prefix rather than spell-correcting it to "math".
        last_tok = pre_words[-1]
        is_active_prefix = (
            not ends_with_space
            and len(last_tok) <= 5
            and sum(1 for vw in self._vocab_words if vw.startswith(last_tok)) >= 2
        )

        spelling = self.check_spelling(q_stripped)
        if is_active_prefix and spelling["has_correction"]:
            # Avoid rewriting the in-progress prefix token
            filtered_corrs = [c for c in spelling["corrections"] if c["original"] != last_tok]
            if not filtered_corrs:
                spelling = {"has_correction": False, "corrected_query": q_stripped, "corrections": []}

        effective_q = spelling["corrected_query"] if spelling["has_correction"] else q_stripped
        eff_low = effective_q.lower()

        raw_words = tokenize(normalize_text(eff_low))
        if not raw_words:
            return []

        connector_tokens = {"for", "with", "in", "using", "on", "to", "and", "or", "vs", "versus", "between", "of"}
        intent_filler_tokens = {
            "want", "become", "becoming", "learn", "learning", "know", "need", "best", "good",
            "top", "course", "courses", "class", "classes", "tutorial", "tutorials",
            "guide", "difference", "between", "compare", "comparison", "help",
            "find", "looking", "understand", "explain", "way", "start", "starting", "career",
            "job", "path", "someone", "anyone", "study", "studying",
        }
        level_map = {
            "beginner": "Beginner",
            "beginners": "Beginner",
            "intro": "Beginner",
            "introductory": "Beginner",
            "foundation": "Beginner",
            "foundations": "Beginner",
            "basics": "Beginner",
            "intermediate": "Intermediate",
            "advanced": "Advanced",
            "graduate": "Advanced",
        }

        detected_level: Optional[str] = None
        for w in raw_words:
            if w in level_map:
                detected_level = level_map[w]
                break

        is_comparison = any(w in {"difference", "between", "compare", "vs", "versus"} for w in raw_words)

        # Detect trailing connector or partial word after connector (only when not a comparison query)
        trailing_connector: Optional[str] = None
        anchor_words = list(raw_words)
        if not is_comparison:
            if len(raw_words) >= 2 and raw_words[-1] in connector_tokens:
                trailing_connector = raw_words[-1]
                anchor_words = raw_words[:-1]
            elif len(raw_words) >= 3 and not ends_with_space and raw_words[-2] in connector_tokens:
                trailing_connector = raw_words[-2]
                anchor_words = raw_words[:-2]

        trailing_partial = ""
        if not ends_with_space and len(raw_words[-1]) >= 2 and raw_words[-1] not in STOP_WORDS:
            trailing_partial = raw_words[-1]

        # Expand CS acronyms and separate topic content tokens from conversational framing
        content_tokens = remove_stopwords(raw_words)
        expanded_content: List[str] = []
        for tok in content_tokens:
            expanded_content.append(tok)
            for syn in CS_SYNONYM_MAP.get(tok, []):
                if syn not in expanded_content:
                    expanded_content.append(syn)

        topic_tokens = [t for t in expanded_content if t not in intent_filler_tokens and t not in level_map]
        if not topic_tokens:
            topic_tokens = [
                t for t in expanded_content
                if t not in {"want", "become", "becoming", "course", "courses", "best", "good", "top", "beginners", "beginner"}
            ] or []

        # Handle occupational noun -> discipline equivalence ("data scientist" -> "data science")
        extra_stems: List[str] = []
        for t in topic_tokens:
            if t == "scientist":
                extra_stems.append(stem_token("science"))
            elif t == "developer":
                extra_stems.append(stem_token("development"))
            elif t == "analyst":
                extra_stems.append(stem_token("analysis"))
            elif t == "beginners":
                extra_stems.append(stem_token("beginner"))

        query_stems = {stem_token(t) for t in expanded_content}
        topic_stems = {stem_token(t) for t in topic_tokens} | set(extra_stems)

        candidates: List[Tuple[float, str, str, Optional[str]]] = []
        # Tuple: (score, text, type, course_id)

        # 1. Spelling correction candidate
        if spelling["has_correction"] and eff_low != q_low:
            candidates.append((13.0, effective_q, "Correction", None))

        # 2. Search History & Frequently Searched Queries
        for h in history_queries or []:
            hq = str(h.get("query", "")).strip()
            if not hq or hq.lower() == q_low:
                continue
            hq_low = hq.lower()
            freq_boost = min(math.log1p(int(h.get("count", 1))) * 1.2, 3.0)
            hq_tokens = tokenize(normalize_text(hq_low))
            hq_stems = {stem_token(t) for t in remove_stopwords(hq_tokens)}
            h_score = 0.0
            if hq_low.startswith(eff_low) or hq_low.startswith(q_low):
                h_score = 11.5 + freq_boost
            elif eff_low in hq_low:
                h_score = 8.5 + freq_boost
            elif topic_stems and hq_stems:
                ov = len(topic_stems & hq_stems)
                if ov > 0:
                    h_score = 5.0 * (ov / len(topic_stems)) + freq_boost
            if h_score >= 4.0:
                candidates.append((h_score, hq, "History", None))

        # 3. Score Corpus Phrases (Category, Subcategory, Topic, Skill, Platform, Course)
        type_weight = {
            "Category": 1.35,
            "Topic": 1.25,
            "Skill": 1.20,
            "Subcategory": 1.05,
            "Platform": 0.90,
            "Course": 0.85,
        }
        anchor_low = " ".join(anchor_words)

        for item in self.index.autocomplete_phrases:
            text = item["text"]
            kind = item["type"]
            text_low = text.lower()
            p_tokens = tokenize(normalize_text(text_low))
            p_content = remove_stopwords(p_tokens)
            p_stems = {stem_token(t) for t in p_content}
            base_w = type_weight.get(kind, 1.0)
            s = 0.0

            if text_low.startswith(eff_low) or text_low.startswith(q_low):
                s = 12.8 * base_w
            elif self._ordered_token_prefix_match(raw_words, p_tokens):
                s = 10.2 * base_w
            elif f" {eff_low}" in text_low or (len(eff_low) >= 3 and eff_low in text_low):
                s = 7.8 * base_w
            elif anchor_low and trailing_connector and (
                text_low.startswith(anchor_low) or f" {anchor_low}" in text_low
            ):
                s = 6.8 * base_w

            if topic_stems and p_stems:
                overlap = len(topic_stems & p_stems)
                if overlap > 0:
                    coverage = overlap / len(topic_stems)
                    precision = overlap / max(len(p_stems), 1)
                    s = max(s, (5.5 * coverage + 2.8 * precision + 0.6 * overlap) * base_w)

            if trailing_partial and any(pt.startswith(trailing_partial) for pt in p_tokens):
                s += 2.6 * base_w

            if s >= 3.2:
                candidates.append((s, text, kind, None))

        # 4. Mined Corpus Description/Title N-gram Phrases
        for ng, freq in self.index.corpus_ngrams.items():
            if freq < 2:
                continue
            ng_tokens = ng.split()
            ng_stems = {stem_token(t) for t in remove_stopwords(ng_tokens)}
            s = 0.0
            if ng.startswith(eff_low) or ng.startswith(q_low):
                s = 11.4 + min(math.log1p(freq) * 0.7, 2.0)
            elif self._ordered_token_prefix_match(raw_words, ng_tokens):
                s = 9.4 + min(math.log1p(freq) * 0.6, 1.8)
            elif anchor_low and trailing_connector and ng.startswith(anchor_low):
                s = 8.4 + min(math.log1p(freq) * 0.6, 1.8)
            elif topic_stems and ng_stems:
                ov = len(topic_stems & ng_stems)
                if ov > 0:
                    s = 5.2 * (ov / len(topic_stems)) + 2.2 * (ov / len(ng_stems)) + min(math.log1p(freq) * 0.4, 1.2)
            if trailing_partial and any(t.startswith(trailing_partial) for t in ng_tokens):
                s += 2.0
            if s >= 4.2:
                candidates.append((s, self._smart_title(ng), "Query", None))

        # 5. Course-Level Lexical + Semantic Scoring + Context-Aware Query Synthesis
        if courses:
            course_scores: List[Tuple[float, Dict[str, Any]]] = []
            for c in courses:
                cid = c["course_id"]
                lex = 0.0
                matched_topic_stems = 0
                for st in topic_stems:
                    posting = self.index.get_postings(st).get(cid)
                    if posting:
                        matched_topic_stems += 1
                        lex += math.log1p(posting.weighted_tf) * self.index.idf(st)
                if not topic_stems:
                    for st in query_stems:
                        posting = self.index.get_postings(st).get(cid)
                        if posting:
                            lex += math.log1p(posting.weighted_tf) * self.index.idf(st)

                title_low = c.get("title", "").lower()
                blob_low = f"{title_low} {' '.join(c.get('topics', []))} {' '.join(c.get('skills', []))}".lower()
                if trailing_partial and any(w.startswith(trailing_partial) for w in tokenize(normalize_text(blob_low))):
                    lex += 2.0

                sem = float((semantic_scores or {}).get(cid, 0.0))
                lvl_bonus = 2.2 if (detected_level and c.get("difficulty") == detected_level) else 0.0
                intro_bonus = 1.2 if (
                    detected_level == "Beginner"
                    and any(k in title_low for k in ("introduction", "intro", "fundamentals", "foundations", "cs50", "python"))
                ) else 0.0

                # Ensure semantic neighbors cannot override zero topical matches when explicit topic terms exist
                if topic_stems and matched_topic_stems == 0:
                    total_c = (3.0 * sem if sem > 0.30 else 0.0) + lvl_bonus * 0.5
                else:
                    coverage_bonus = (matched_topic_stems / len(topic_stems)) * 2.5 if topic_stems else 0.0
                    total_c = lex * 1.25 + coverage_bonus + (6.5 * sem if sem > 0.22 else 0.0) + lvl_bonus + intro_bonus

                if total_c > 1.5:
                    course_scores.append((total_c, c))

            course_scores.sort(key=lambda x: -x[0])
            top_courses = course_scores[:6]

            topic_counter: Counter[str] = Counter()
            topic_hits: Counter[str] = Counter()
            skill_counter: Counter[str] = Counter()
            skill_hits: Counter[str] = Counter()
            cat_counter: Counter[str] = Counter()
            level_counter: Counter[str] = Counter()

            for c_score, c in top_courses:
                candidates.append((min(c_score * 0.65 + 2.8, 10.6), c["title"], "Course", c["course_id"]))
                cat = c.get("category", "")
                if cat:
                    cat_counter[cat] += c_score
                lvl = c.get("difficulty", "")
                if lvl:
                    level_counter[lvl] += 1
                for t in c.get("topics", []):
                    topic_counter[t] += c_score * 0.65
                    topic_hits[t] += 1
                for sk in c.get("skills", []):
                    skill_counter[sk] += c_score * 0.60
                    skill_hits[sk] += 1

            for cat, c_val in cat_counter.most_common(2):
                candidates.append((min(6.0 + c_val * 0.25, 10.2), cat, "Category", None))

            for top_t, t_val in topic_counter.most_common(6):
                t_stems = {stem_token(w) for w in remove_stopwords(tokenize(normalize_text(top_t.lower())))}
                if topic_hits[top_t] >= 2 or (topic_stems and (topic_stems & t_stems)):
                    candidates.append((min(5.5 + t_val * 0.22, 9.8), top_t, "Topic", None))

            for top_sk, sk_val in skill_counter.most_common(5):
                sk_stems = {stem_token(w) for w in remove_stopwords(tokenize(normalize_text(top_sk.lower())))}
                if skill_hits[top_sk] >= 2 or (topic_stems and (topic_stems & sk_stems)):
                    candidates.append((min(5.2 + sk_val * 0.20, 9.5), top_sk, "Skill", None))

            # Context-Aware Query Synthesis strictly grounded in top matched courses
            if top_courses:
                top_cats = [cat for cat, _ in cat_counter.most_common(3)]
                top_cat = top_cats[0] if top_cats else ""
                top_skills = [sk for sk, _ in skill_counter.most_common(3)]
                top_topics = [tp for tp, _ in topic_counter.most_common(3)]

                # A. Trailing connector completion (e.g. "machine learning for", "python with")
                if trailing_connector and anchor_low:
                    anchor_display = self._smart_title(anchor_low)
                    for phrase_cand, _ in cat_counter.most_common(2):
                        if phrase_cand.lower() != anchor_low:
                            candidates.append((10.8, f"{anchor_display} {trailing_connector} {phrase_cand}", "Query", None))
                    if trailing_connector in {"for", "in"}:
                        if "Beginner" in level_counter:
                            candidates.append((11.2, f"{anchor_display} for Beginners", "Query", None))
                        if "Advanced" in level_counter:
                            candidates.append((9.6, f"{anchor_display} for Advanced Learners", "Query", None))
                    for sk in top_skills[:2]:
                        if sk.lower() not in anchor_low:
                            prep = trailing_connector if trailing_connector in {"with", "using", "in", "and"} else "with"
                            candidates.append((10.3, f"{anchor_display} {prep} {sk}", "Query", None))

                # B. Comparison queries ("difference between AI and ML")
                elif is_comparison:
                    resolved_concepts: List[str] = []
                    for tok in topic_tokens:
                        if tok in CS_SYNONYM_MAP:
                            phrase = self._smart_title(" ".join(CS_SYNONYM_MAP[tok]))
                            if phrase not in resolved_concepts:
                                resolved_concepts.append(phrase)
                    for cat_name in top_cats:
                        if cat_name not in resolved_concepts:
                            resolved_concepts.append(cat_name)
                    if len(resolved_concepts) >= 2:
                        c1, c2 = resolved_concepts[0], resolved_concepts[1]
                        candidates.append((11.4, f"{c1} vs {c2}", "Query", None))
                        candidates.append((10.8, f"Difference Between {c1} and {c2}", "Query", None))
                        candidates.append((10.1, f"{c1} and {c2}", "Query", None))

                # C. Natural-language questions / career goals / level-focused queries
                elif len(raw_words) >= 3 and top_cat:
                    if detected_level:
                        lvl_suffix = "Beginners" if detected_level == "Beginner" else f"{detected_level} Learners"
                        for cat_name in top_cats[:2]:
                            candidates.append((10.9, f"{cat_name} for {lvl_suffix}", "Query", None))
                        if top_skills:
                            candidates.append((10.4, f"{top_skills[0]} for {lvl_suffix}", "Query", None))
                    else:
                        if top_skills:
                            candidates.append((10.4, f"{top_cat} with {top_skills[0]}", "Query", None))
                        if top_topics and top_topics[0].lower() != top_cat.lower():
                            candidates.append((9.8, f"{top_cat} and {top_topics[0]}", "Query", None))
                        candidates.append((9.5, f"{top_cat} Fundamentals", "Query", None))

        # 6. Deduplicate, balance diversity across types, and rank
        candidates.sort(key=lambda x: (-x[0], len(x[1])))
        results: List[Dict[str, Any]] = []
        seen_texts: Set[str] = set()
        type_counts: Counter[str] = Counter()

        # Allow more Course hits only if user is directly prefix-matching a course title
        max_per_type = {"Course": 3, "Query": 4, "Topic": 3, "Skill": 2, "Category": 2, "History": 2, "Correction": 1}

        for score, text, kind, course_id in candidates:
            norm_text = re.sub(r"\s+", " ", text.strip().lower())
            if not norm_text or norm_text in seen_texts:
                continue
            if norm_text == q_low and kind not in {"Course", "History"}:
                continue
            if type_counts[kind] >= max_per_type.get(kind, 3):
                continue
            seen_texts.add(norm_text)
            type_counts[kind] += 1
            entry: Dict[str, Any] = {"text": text, "type": kind}
            if course_id:
                entry["course_id"] = course_id
            results.append(entry)
            if len(results) >= limit:
                break

        # Fill remaining slots if diversity caps prevented reaching limit
        if len(results) < limit:
            for score, text, kind, course_id in candidates:
                norm_text = re.sub(r"\s+", " ", text.strip().lower())
                if not norm_text or norm_text in seen_texts or norm_text == q_low:
                    continue
                seen_texts.add(norm_text)
                entry = {"text": text, "type": kind}
                if course_id:
                    entry["course_id"] = course_id
                results.append(entry)
                if len(results) >= limit:
                    break

        return results

    def get_related_keywords(self, positive_stems: List[str], limit: int = 8) -> List[str]:
        if not positive_stems:
            return []

        query_set = set(positive_stems)
        candidate_scores: Dict[str, float] = {}
        n = max(self.index.num_docs, 1)

        for q_stem in query_set:
            df_q = self.index.doc_freq.get(q_stem, 0)
            if df_q == 0:
                continue
            co_counts = self.index.cooccurrence.get(q_stem, {})
            for cand_stem, co_count in co_counts.items():
                if cand_stem in query_set or co_count < 2:
                    continue
                df_c = self.index.doc_freq.get(cand_stem, 1)
                pmi = math.log2((co_count * n) / (df_q * df_c))
                score = pmi * math.log1p(co_count)
                if score > 0:
                    candidate_scores[cand_stem] = candidate_scores.get(cand_stem, 0.0) + score

        ranked_stems = sorted(candidate_scores.items(), key=lambda x: -x[1])
        keywords: List[str] = []
        seen_surface: Set[str] = set()
        for stem, _ in ranked_stems:
            surface = self.index.stem_to_surface.get(stem, stem)
            if surface not in seen_surface and len(surface) > 2:
                seen_surface.add(surface)
                keywords.append(surface)
            if len(keywords) >= limit:
                break
        return keywords

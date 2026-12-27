"""
Multilingual Text Preprocessing and Language Detection Module for Course Finder.

Implements:
1. Language detection (Arabic, English, Multilingual)
2. Non-destructive normalization (applied ONLY to search_content / queries, NEVER mutating original_content)
   - Arabic normalization (diacritics/tashkeel removal, tatweel removal, alef/teh-marbuta/alef-maksura normalization, Arabic-Indic digits)
   - English/CS normalization (Unicode NFKC, technical token standardization C++ -> cpp, C# -> csharp, Node.js -> nodejs)
3. Tokenization across Latin and Arabic scripts
4. Stop-word removal (curated English + Arabic stop-word lists retaining 'c', 'r')
5. Lemmatization (CS-aware English lemmatizer + lightweight Arabic morphological stemmer)
6. Stemming (Porter Stemmer for English + lightweight Arabic affix stemmer)
7. Quoted exact-phrase extraction ("exact phrase")
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Tuple

# Curated English stop-word list (omits Boolean operators only in query parser before preprocessing)
ENGLISH_STOP_WORDS = frozenset({
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren", "arent", "as", "at", "be", "because", "been", "before",
    "being", "below", "between", "both", "but", "by", "can", "cant", "cannot",
    "could", "couldnt", "did", "didnt", "do", "does", "doesnt", "doing", "dont",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadnt",
    "has", "hasnt", "have", "havent", "having", "he", "hed", "hell", "hes", "her",
    "here", "heres", "hers", "herself", "him", "himself", "his", "how", "hows",
    "i", "id", "ill", "im", "ive", "if", "in", "into", "is", "isnt", "it", "its",
    "itself", "lets", "me", "more", "most", "mustnt", "my", "myself", "no", "nor",
    "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our",
    "ours", "ourselves", "out", "over", "own", "same", "shant", "she", "shed",
    "shell", "shes", "should", "shouldnt", "so", "some", "such", "than", "that",
    "thats", "the", "their", "theirs", "them", "themselves", "then", "there",
    "theres", "these", "they", "theyd", "theyll", "theyre", "theyve", "this",
    "those", "through", "to", "too", "under", "until", "up", "very", "was",
    "wasnt", "we", "wed", "well", "were", "weve", "were", "werent", "what",
    "whats", "when", "whens", "where", "wheres", "which", "while", "who", "whos",
    "whom", "why", "whys", "with", "wont", "would", "wouldnt", "you", "youd",
    "youll", "youre", "youve", "your", "yours", "yourself", "yourselves",
    "also", "using", "use", "used", "learn", "course", "courses", "overview",
    "covering", "covers", "cover", "including", "include", "includes", "build",
    "building", "understand", "understanding", "explore", "exploring"
})

# Normalized Arabic stop-words (pre-normalized with normalize_arabic forms)
ARABIC_STOP_WORDS = frozenset({
    "في", "من", "الي", "علي", "عن", "مع", "ان", "او", "و", "ثم", "بل", "لكن",
    "لا", "لم", "لن", "ما", "ماذا", "منذ", "حتي", "قد", "كان", "كانت", "يكون",
    "تكون", "هذا", "هذه", "هذان", "هؤلاء", "ذلك", "تلك", "اولئك", "الذي", "التي",
    "الذين", "اللذان", "اللتان", "هو", "هي", "هم", "هن", "نحن", "انا", "انت",
    "انتم", "انتن", "كل", "بعض", "غير", "سوي", "مثل", "كما", "حيث", "اذ", "اذا",
    "بين", "خلال", "حول", "تحت", "فوق", "امام", "خلف", "عند", "لدي", "بها", "به",
    "فيها", "فيه", "منها", "منه", "عليها", "عليه", "اليها", "اليه", "التي", "دوره",
    "الدوره", "تدريبيه", "تعلم", "ستتعلم", "سوف", "يمكنك", "ايضا", "فقط", "اكثر",
})

STOP_WORDS = ENGLISH_STOP_WORDS | ARABIC_STOP_WORDS

# Normalization patterns for Computer Science domain tokens before punctuation stripping
TECH_REPLACEMENTS = [
    (re.compile(r"\bc\+\+\b", re.IGNORECASE), " cpp "),
    (re.compile(r"(?<!\w)c\+\+(?!\w)", re.IGNORECASE), " cpp "),
    (re.compile(r"(?<!\w)c#(?!\w)", re.IGNORECASE), " csharp "),
    (re.compile(r"(?<!\w)f#(?!\w)", re.IGNORECASE), " fsharp "),
    (re.compile(r"\.net\b", re.IGNORECASE), " dotnet "),
    (re.compile(r"\bnode\.js\b", re.IGNORECASE), " nodejs "),
    (re.compile(r"\breact\.js\b", re.IGNORECASE), " reactjs "),
    (re.compile(r"\bnext\.js\b", re.IGNORECASE), " nextjs "),
    (re.compile(r"\bvue\.js\b", re.IGNORECASE), " vuejs "),
    (re.compile(r"\btcp/ip\b", re.IGNORECASE), " tcp ip "),
    (re.compile(r"\bci/cd\b", re.IGNORECASE), " cicd "),
    (re.compile(r"\bui/ux\b", re.IGNORECASE), " ui ux "),
    (re.compile(r"\ba/b\b", re.IGNORECASE), " ab "),
]

TOKEN_PATTERN = re.compile(r"[a-z0-9\u0600-\u06ff]+")
ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
ARABIC_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
ARABIC_TATWEEL_RE = re.compile(r"\u0640+")

ARABIC_INDIC_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
ARABIC_LETTER_TRANS = str.maketrans({
    "أ": "ا",
    "إ": "ا",
    "آ": "ا",
    "ٱ": "ا",
    "ى": "ي",
    "ة": "ه",
    "ؤ": "و",
    "ئ": "ي",
})


def is_arabic_token(token: str) -> bool:
    return bool(token and ARABIC_CHAR_RE.search(token))


def detect_language(text: str) -> str:
    """Detect whether text is Arabic, English, Multilingual, or Other without modifying input."""
    if not text or not text.strip():
        return "Unknown"
    ar_count = len(ARABIC_CHAR_RE.findall(text))
    lat_count = len(LATIN_CHAR_RE.findall(text))
    total = ar_count + lat_count
    if total == 0:
        return "Unknown"
    ar_ratio = ar_count / total
    lat_ratio = lat_count / total
    if ar_count >= 8 and lat_count >= 12 and ar_ratio >= 0.15 and lat_ratio >= 0.15:
        return "Multilingual"
    if ar_count > lat_count and ar_ratio >= 0.3:
        return "Arabic"
    if lat_count > 0:
        return "English"
    return "Other"


def normalize_arabic(text: str) -> str:
    """Normalize Arabic characters for indexing/matching ONLY (never applied to stored original text)."""
    if not text:
        return ""
    cleaned = ARABIC_DIACRITICS_RE.sub("", text)
    cleaned = ARABIC_TATWEEL_RE.sub("", cleaned)
    cleaned = cleaned.translate(ARABIC_INDIC_TRANS)
    cleaned = cleaned.translate(ARABIC_LETTER_TRANS)
    return cleaned


def _stem_arabic(token: str) -> str:
    """Lightweight deterministic Arabic prefix/suffix stemmer preserving >=3-char root."""
    w = normalize_arabic(token)
    if len(w) <= 3:
        return w
    # Strip common conjunction/preposition + definite article prefixes
    for pref in ("وال", "بال", "كال", "فال", "لل", "ال"):
        if w.startswith(pref) and len(w) - len(pref) >= 3:
            w = w[len(pref):]
            break
    else:
        for pref in ("و", "ب", "ل", "ك", "ف"):
            if w.startswith(pref) and len(w) >= 5:
                w = w[1:]
                break

    # Strip common plural/feminine/possessive suffixes
    for suf in ("ات", "ون", "ين", "ان", "يه", "ها", "هم", "هن", "كم", "نا", "ه", "ي"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[:-len(suf)]
            break
    return w


def extract_phrases(raw_query: str) -> Tuple[List[str], str]:
    """Extract double-quoted exact phrases and return (phrases, remaining_query)."""
    if not raw_query or '"' not in raw_query:
        return [], raw_query
    phrases = [p.strip() for p in re.findall(r'"([^"]+)"', raw_query) if p.strip()]
    remainder = re.sub(r'"[^"]+"', " ", raw_query).strip()
    return phrases, remainder


class CSLemmatizer:
    """
    Lightweight, deterministic morphological lemmatizer tailored for Computer Science
    and academic terminology (handles irregular plurals, Latin/Greek academic nouns,
    and regular verb/noun inflections without altering canonical CS terms).
    """

    IRREGULAR_MAP = {
        "indices": "index",
        "matrices": "matrix",
        "vertices": "vertex",
        "axes": "axis",
        "analyses": "analysis",
        "bases": "basis",
        "criteria": "criterion",
        "phenomena": "phenomenon",
        "theses": "thesis",
        "hypotheses": "hypothesis",
        "parentheses": "parenthesis",
        "children": "child",
        "mice": "mouse",
        "geese": "goose",
        "data": "data",
        "metadata": "metadata",
        "automata": "automaton",
        "schemas": "schema",
        "schemata": "schema",
        "corpora": "corpus",
        "strata": "stratum",
        "focuses": "focus",
        "foci": "focus",
        "radii": "radius",
        "stimuli": "stimulus",
        "alumni": "alumnus",
        "running": "run",
        "ran": "run",
        "written": "write",
        "wrote": "write",
        "writing": "write",
        "built": "build",
        "taught": "teach",
        "learned": "learn",
        "learnt": "learn",
        "driven": "drive",
        "drove": "drive",
        "found": "find",
        "taken": "take",
        "took": "take",
        "given": "give",
        "gave": "give",
        "made": "make",
        "known": "know",
        "knew": "know",
        "seen": "see",
        "saw": "see",
        "better": "good",
        "best": "good",
    }

    PROTECTED_WORDS = frozenset({
        "kubernetes", "linux", "unix", "pandas", "keras", "pytorch", "tensorflow",
        "postgres", "postgresql", "redis", "nodejs", "reactjs", "nextjs", "vuejs",
        "cpp", "csharp", "fsharp", "https", "http", "dns", "tls", "ssl", "xss",
        "csrf", "owasp", "aws", "saas", "paas", "iaas", "devops", "mlops", "cicd",
        "os", "ios", "macos", "windows", "graphics", "statistics", "mathematics",
        "physics", "robotics", "ethics", "analytics", "dynamics", "semantics",
        "linguistics", "bioinformatics", "econometrics", "distributed", "embedded",
        "supervised", "unsupervised", "reinforcement", "operating", "networking",
        "engineering", "computing", "programming", "learning", "deep", "machine",
        "process", "access", "address", "analysis", "basis", "status", "corpus",
        "canvas", "bias", "class", "loss", "cross", "pass", "less", "bus", "plus",
        "series", "species", "wireless", "serverless", "stateless",
    })

    E_RESTORE_BASES = frozenset({
        "pars", "compil", "comput", "rout", "cach", "cod", "encod", "decod",
        "schedul", "stor", "updat", "delet", "creat", "merg", "solv", "prov",
        "analyz", "visualiz", "optimiz", "paralleliz", "normaliz", "tokeniz",
        "vectoriz", "quantiz", "regulariz", "architect", "structur", "configur",
        "manag", "balanc", "scal", "pipelin", "streamlin", "serv", "retriev",
    })

    def lemmatize(self, token: str) -> str:
        if not token or len(token) <= 2 or token.isdigit():
            return token
        if is_arabic_token(token):
            return _stem_arabic(token)
        w = token.lower()
        if w in self.IRREGULAR_MAP:
            return self.IRREGULAR_MAP[w]
        if w in self.PROTECTED_WORDS:
            return w

        if len(w) > 4 and w.endswith("ies") and not w.endswith(("eies", "aies")):
            return w[:-3] + "y"
        if len(w) > 4 and w.endswith(("ches", "shes", "xes", "zes", "sses")):
            return w[:-2]
        if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "as", "os")):
            return w[:-1]

        if len(w) > 5 and w.endswith("ing"):
            base = w[:-3]
            if base in self.E_RESTORE_BASES:
                return base + "e"
            if len(base) >= 3 and base[-1] == base[-2] and base[-1] not in ("l", "s", "z"):
                return base[:-1]
            if any(ch in "aeiou" for ch in base):
                return base
        if len(w) > 4 and w.endswith("ed"):
            base = w[:-2]
            if base in self.E_RESTORE_BASES:
                return base + "e"
            if len(base) >= 3 and base[-1] == base[-2] and base[-1] not in ("l", "s", "z"):
                return base[:-1]
            if any(ch in "aeiou" for ch in base):
                return base

        return w


class PorterStemmer:
    """
    Pure-Python implementation of Martin Porter's (1980) suffix-stripping algorithm.
    Reduces inflected and derived English words to a consistent root stem.
    """

    def _is_consonant(self, word: str, i: int) -> bool:
        ch = word[i]
        if ch in "aeiou":
            return False
        if ch == "y":
            return i == 0 or not self._is_consonant(word, i - 1)
        return True

    def _measure(self, stem: str) -> int:
        n = len(stem)
        i = 0
        while i < n and self._is_consonant(stem, i):
            i += 1
        m = 0
        while i < n:
            while i < n and not self._is_consonant(stem, i):
                i += 1
            if i >= n:
                break
            while i < n and self._is_consonant(stem, i):
                i += 1
            m += 1
        return m

    def _contains_vowel(self, stem: str) -> bool:
        return any(not self._is_consonant(stem, i) for i in range(len(stem)))

    def _ends_double_consonant(self, word: str) -> bool:
        if len(word) < 2:
            return False
        return word[-1] == word[-2] and self._is_consonant(word, len(word) - 1)

    def _cvc(self, word: str) -> bool:
        if len(word) < 3:
            return False
        if (
            self._is_consonant(word, len(word) - 1)
            and not self._is_consonant(word, len(word) - 2)
            and self._is_consonant(word, len(word) - 3)
        ):
            return word[-1] not in ("w", "x", "y")
        return False

    def _replace_suffix(self, word: str, suffix: str, replacement: str, min_m: int = 0) -> tuple[str, bool]:
        if word.endswith(suffix):
            stem = word[: -len(suffix)] if suffix else word
            if self._measure(stem) > min_m:
                return stem + replacement, True
            return word, True
        return word, False

    def stem(self, word: str) -> str:
        if len(word) <= 2 or word.isdigit():
            return word
        if is_arabic_token(word):
            return _stem_arabic(word)

        w = word
        if w.endswith("sses"):
            w = w[:-2]
        elif w.endswith("ies"):
            w = w[:-2]
        elif w.endswith("ss"):
            pass
        elif w.endswith("s"):
            w = w[:-1]

        step1b_extra = False
        if w.endswith("eed"):
            stem = w[:-3]
            if self._measure(stem) > 0:
                w = w[:-1]
        elif w.endswith("ed"):
            stem = w[:-2]
            if self._contains_vowel(stem):
                w = stem
                step1b_extra = True
        elif w.endswith("ing"):
            stem = w[:-3]
            if self._contains_vowel(stem):
                w = stem
                step1b_extra = True

        if step1b_extra:
            if w.endswith(("at", "bl", "iz")):
                w += "e"
            elif self._ends_double_consonant(w) and not w.endswith(("l", "s", "z")):
                w = w[:-1]
            elif self._measure(w) == 1 and self._cvc(w):
                w += "e"

        if w.endswith("y") and self._contains_vowel(w[:-1]):
            w = w[:-1] + "i"

        step2_rules = [
            ("ational", "ate"), ("tional", "tion"), ("enci", "ence"), ("anci", "ance"),
            ("izer", "ize"), ("abli", "able"), ("alli", "al"), ("entli", "ent"),
            ("eli", "e"), ("ousli", "ous"), ("ization", "ize"), ("ation", "ate"),
            ("ator", "ate"), ("alism", "al"), ("iveness", "ive"), ("fulness", "ful"),
            ("ousness", "ous"), ("aliti", "al"), ("iviti", "ive"), ("biliti", "ble"),
        ]
        for suffix, repl in step2_rules:
            if w.endswith(suffix):
                w, _ = self._replace_suffix(w, suffix, repl, min_m=0)
                break

        step3_rules = [
            ("icate", "ic"), ("ative", ""), ("alize", "al"),
            ("iciti", "ic"), ("ical", "ic"), ("ful", ""), ("ness", ""),
        ]
        for suffix, repl in step3_rules:
            if w.endswith(suffix):
                w, _ = self._replace_suffix(w, suffix, repl, min_m=0)
                break

        step4_suffixes = [
            "al", "ance", "ence", "er", "ic", "able", "ible", "ant",
            "ement", "ment", "ent", "ion", "ou", "ism", "ate", "iti",
            "ous", "ive", "ize",
        ]
        for suffix in step4_suffixes:
            if w.endswith(suffix):
                stem = w[: -len(suffix)]
                if suffix == "ion":
                    if self._measure(stem) > 1 and stem.endswith(("s", "t")):
                        w = stem
                elif self._measure(stem) > 1:
                    w = stem
                break

        if w.endswith("e"):
            stem = w[:-1]
            m = self._measure(stem)
            if m > 1 or (m == 1 and not self._cvc(stem)):
                w = stem

        if self._measure(w) > 1 and self._ends_double_consonant(w) and w.endswith("l"):
            w = w[:-1]

        return w


_STEMMER = PorterStemmer()
_LEMMATIZER = CSLemmatizer()


def normalize_text(text: str) -> str:
    """
    Case-fold Latin text, strip diacritics cleanly while preserving Arabic and Latin scripts,
    standardize CS terms, and strip punctuation. Used ONLY on search_content and queries.
    """
    if not text:
        return ""
    # Fold Latin combining accents without deleting Arabic letters
    decomposed = unicodedata.normalize("NFKC", text)
    latin_folded_chars: List[str] = []
    for ch in decomposed:
        if "A" <= ch <= "Z" or "a" <= ch <= "z" or "0" <= ch <= "9" or "\u0600" <= ch <= "\u06FF" or ch.isspace():
            latin_folded_chars.append(ch)
        else:
            # Strip Latin diacritics by NFKD on non-Arabic characters
            sub = unicodedata.normalize("NFKD", ch)
            for sc in sub:
                if not unicodedata.combining(sc):
                    latin_folded_chars.append(sc)
    normalized = "".join(latin_folded_chars)
    normalized = normalize_arabic(normalized)
    normalized = normalized.lower()
    for pattern, repl in TECH_REPLACEMENTS:
        normalized = pattern.sub(repl, normalized)
    normalized = re.sub(r"[^a-z0-9\u0600-\u06ff\s]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def tokenize(text: str) -> List[str]:
    """Extract normalized alphanumeric Latin and Arabic tokens."""
    return TOKEN_PATTERN.findall(text)


def remove_stopwords(tokens: List[str]) -> List[str]:
    """Filter out common English/Arabic stop words and single-character noise (except 'c', 'r')."""
    return [
        t for t in tokens
        if t not in STOP_WORDS and (len(t) > 1 or t in {"c", "r"})
    ]


def lemmatize_token(token: str) -> str:
    return _LEMMATIZER.lemmatize(token)


def lemmatize_tokens(tokens: List[str]) -> List[str]:
    return [_LEMMATIZER.lemmatize(t) for t in tokens]


def stem_token(token: str) -> str:
    return _STEMMER.stem(token)


def preprocess_text(text: str) -> List[str]:
    """Full multilingual preprocessing pipeline: normalize -> tokenize -> stop-word removal -> stem."""
    norm = normalize_text(text)
    tokens = tokenize(norm)
    filtered = remove_stopwords(tokens)
    return [_STEMMER.stem(t) for t in filtered]


def build_processed_document_text(course: Dict[str, Any]) -> str:
    """
    Build a separated search_content / processed_text representation from raw course fields
    without ever mutating original course title, description, or original_content.
    """
    syllabus_text = " ".join(
        f"{item.get('title', '')} {item.get('description', '')}"
        if isinstance(item, dict)
        else str(item)
        for item in (course.get("syllabus") or [])
    )
    lessons_parts: List[str] = []
    for mod in (course.get("modules") or []):
        if isinstance(mod, dict):
            lessons_parts.append(str(mod.get("title", "")))
            lessons_parts.append(str(mod.get("description", "")))
            for les in (mod.get("lessons") or []):
                if isinstance(les, dict):
                    lessons_parts.append(str(les.get("title", "")))
                    lessons_parts.append(str(les.get("description", "")))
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
    combined = " ".join([
        course.get("title", ""),
        course.get("category", ""),
        course.get("subcategory", ""),
        " ".join(course.get("topics") or []),
        " ".join(course.get("skills") or []),
        " ".join(course.get("learning_objectives") or []),
        syllabus_text,
        " ".join(lessons_parts),
        course.get("original_content") or course.get("description", ""),
        readings_text,
        transcripts_text,
    ])
    return " ".join(preprocess_text(combined))


def preprocess_with_trace(text: str) -> Dict[str, object]:
    """
    Execute preprocessing while preserving intermediate pipeline stages
    for search transparency.
    """
    normalized = normalize_text(text)
    tokens = tokenize(normalized)
    removed_stopwords = [t for t in tokens if t in STOP_WORDS or (len(t) <= 1 and t not in {"c", "r"})]
    filtered_tokens = remove_stopwords(tokens)
    lemmatized_tokens = [_LEMMATIZER.lemmatize(t) for t in filtered_tokens]
    stemmed_tokens = [_STEMMER.stem(t) for t in filtered_tokens]
    lemma_mapping = [{"token": t, "lemma": _LEMMATIZER.lemmatize(t)} for t in filtered_tokens]
    stem_mapping = [{"token": t, "stem": _STEMMER.stem(t)} for t in filtered_tokens]
    return {
        "raw": text,
        "detected_language": detect_language(text),
        "normalized": normalized,
        "tokens": tokens,
        "removed_stopwords": removed_stopwords,
        "filtered_tokens": filtered_tokens,
        "lemmatized_tokens": lemmatized_tokens,
        "lemma_mapping": lemma_mapping,
        "stemmed_tokens": stemmed_tokens,
        "stem_mapping": stem_mapping,
    }

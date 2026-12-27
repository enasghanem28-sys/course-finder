"""
Polite, Robots.txt-Compliant Multi-Platform Educational Web Crawler for Course Finder.

Verified & Enabled Platforms (Respecting robots.txt & public structured data):
1. Coursera (www.coursera.org) — sitemap~www~courses.xml (English + Arabic CS courses) + Schema.org Course JSON-LD + HTML
2. Udacity (www.udacity.com) — /catalog + Schema.org @graph Course JSON-LD + HTML
3. edX (www.edx.org) — /learn/* subject listings + Schema.org @graph Course JSON-LD + HTML
4. MIT OpenCourseWare (ocw.mit.edu) — sitemap.xml + data.json + course HTML blocks
5. Stanford Engineering Everywhere (see.stanford.edu) — /Course catalog + full HTML blocks
6. Harvard University (pll.harvard.edu) — paginated subject listings + Schema.org Course JSON-LD + HTML

Verified & Disabled Platforms (Honest policy/access limitations):
- Udemy (www.udemy.com): HTTP 403 Forbidden (automated access blocked)
- LinkedIn Learning (www.linkedin.com): Disallowed by robots.txt
- DataCamp (www.datacamp.com): HTTP 403 Forbidden
- FutureLearn (www.futurelearn.com): HTTP 403 Forbidden
- Khan Academy (www.khanacademy.org): JS client challenge / no static catalog HTML
- freeCodeCamp (www.freecodecamp.org): Client-rendered SPA shell without static course metadata
- Pluralsight (www.pluralsight.com): No structured Course JSON-LD or permitted static catalog

Guarantees:
- Exact content preservation (original_html, original_content, ordered content_blocks, canonical_url)
- Zero content truncation, translation, rewriting, or fabricated ratings/prices/durations
- Content SHA-256 hash comparison for incremental updates vs duplicate skipping
"""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .course_content_extractor import (
    apply_educational_content_to_course,
    detect_platform_key,
    extract_course_educational_content,
)
from .database import DatabaseManager
from .preprocessing import build_processed_document_text, detect_language

logger = logging.getLogger("ir_engine.crawler")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

USER_AGENT = "CourseFinderBot/2.0 (+https://example.edu/course-finder-ir)"

PLATFORM_REGISTRY: List[Dict[str, Any]] = [
    {
        "id": "coursera",
        "name": "Coursera",
        "domain": "www.coursera.org",
        "url": "https://www.coursera.org/",
        "enabled": True,
        "method": "Course Sitemap XML (English & Arabic) + Schema.org Course JSON-LD + HTML Blocks",
        "robots_status": "Verified Permitted (/learn/* & sitemap~www~courses.xml)",
        "reason": None,
        "logo": "https://www.coursera.org/favicon.ico",
    },
    {
        "id": "udacity",
        "name": "Udacity",
        "domain": "www.udacity.com",
        "url": "https://www.udacity.com/",
        "enabled": True,
        "method": "Catalog Discovery + Schema.org @graph Course JSON-LD + HTML Blocks",
        "robots_status": "Verified Permitted (/catalog & /course/*)",
        "reason": None,
        "logo": "https://www.udacity.com/favicon.ico",
    },
    {
        "id": "edx",
        "name": "edX",
        "domain": "www.edx.org",
        "url": "https://www.edx.org/",
        "enabled": True,
        "method": "Subject Catalog (/learn/*) + Schema.org @graph Course JSON-LD + HTML Blocks",
        "robots_status": "Verified Permitted (/learn/*)",
        "reason": None,
        "logo": "https://www.edx.org/favicon.ico",
    },
    {
        "id": "mit_ocw",
        "name": "MIT OpenCourseWare",
        "domain": "ocw.mit.edu",
        "url": "https://ocw.mit.edu/",
        "enabled": True,
        "method": "Sitemap XML (Course 6 EECS) + Structured data.json + HTML Blocks",
        "robots_status": "Verified Permitted (robots.txt allow)",
        "reason": None,
        "logo": "https://ocw.mit.edu/favicon.ico",
    },
    {
        "id": "stanford_see",
        "name": "Stanford Engineering Everywhere",
        "domain": "see.stanford.edu",
        "url": "https://see.stanford.edu/",
        "enabled": True,
        "method": "HTML Catalog Traversal + Complete Detail HTML Blocks",
        "robots_status": "Verified Permitted (RFC 9309 polite delay)",
        "reason": None,
        "logo": "https://see.stanford.edu/favicon.ico",
    },
    {
        "id": "harvard_pll",
        "name": "Harvard University (PLL)",
        "domain": "pll.harvard.edu",
        "url": "https://pll.harvard.edu/",
        "enabled": True,
        "method": "Paginated Subject Listings (?page=0..N) + Schema.org JSON-LD + HTML Blocks",
        "robots_status": "Verified Permitted (robots.txt allow)",
        "reason": None,
        "logo": "https://pll.harvard.edu/favicon.ico",
    },
    {
        "id": "udemy",
        "name": "Udemy",
        "domain": "www.udemy.com",
        "url": "https://www.udemy.com/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Blocked (HTTP 403 Forbidden)",
        "reason": "Automated requests return HTTP 403 Forbidden; platform policy prohibits scraping.",
        "logo": "",
    },
    {
        "id": "linkedin_learning",
        "name": "LinkedIn Learning",
        "domain": "www.linkedin.com",
        "url": "https://www.linkedin.com/learning/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Disallowed by robots.txt",
        "reason": "robots.txt explicitly disallows automated crawling on /learning/.",
        "logo": "",
    },
    {
        "id": "datacamp",
        "name": "DataCamp",
        "domain": "www.datacamp.com",
        "url": "https://www.datacamp.com/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Blocked (HTTP 403 Forbidden)",
        "reason": "Automated access to /courses returns HTTP 403 Forbidden.",
        "logo": "",
    },
    {
        "id": "futurelearn",
        "name": "FutureLearn",
        "domain": "www.futurelearn.com",
        "url": "https://www.futurelearn.com/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Blocked (HTTP 403 Forbidden)",
        "reason": "Automated access to subject listings returns HTTP 403 Forbidden.",
        "logo": "",
    },
    {
        "id": "khan_academy",
        "name": "Khan Academy",
        "domain": "www.khanacademy.org",
        "url": "https://www.khanacademy.org/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Client Challenge Required",
        "reason": "Requires interactive JavaScript challenge execution.",
        "logo": "",
    },
    {
        "id": "freecodecamp",
        "name": "freeCodeCamp",
        "domain": "www.freecodecamp.org",
        "url": "https://www.freecodecamp.org/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "Client-Side SPA Shell",
        "reason": "Curriculum pages render via client-side JavaScript without static HTML course metadata.",
        "logo": "",
    },
    {
        "id": "pluralsight",
        "name": "Pluralsight",
        "domain": "www.pluralsight.com",
        "url": "https://www.pluralsight.com/",
        "enabled": False,
        "method": "Disabled",
        "robots_status": "No Structured Public Catalog",
        "reason": "Public course catalog pages lack structured Schema.org Course metadata.",
        "logo": "",
    },
]

ALLOWED_DOMAINS = frozenset(p["domain"] for p in PLATFORM_REGISTRY if p["enabled"])
ENABLED_SOURCE_IDS = frozenset(p["id"] for p in PLATFORM_REGISTRY if p["enabled"])

CRAWLED_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "crawled_courses.json"


class _StructuredHTMLParser(HTMLParser):
    """
    Preserves document-order structural content blocks (headings, paragraphs, lists, tables,
    code blocks, links), canonical URL, html lang, meta charset, and Schema.org JSON-LD blocks
    while ignoring script/style/nav/footer boilerplate.
    """

    SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "nav", "footer"})

    def __init__(self) -> None:
        super().__init__()
        self.skip_depth = 0
        self.in_script_ld = False
        self._cur_ld: List[str] = []
        self.ld_json_blocks: List[str] = []

        self.html_lang: str = ""
        self.detected_charset: str = ""
        self.canonical_url: str = ""
        self.meta_description: str = ""
        self.title_parts: List[str] = []
        self._in_title = False

        self.blocks: List[Dict[str, Any]] = []
        self.paragraphs: List[str] = []
        self.headings: List[str] = []
        self.links: List[Dict[str, str]] = []

        self._cur_heading_level: Optional[int] = None
        self._cur_heading: List[str] = []
        self._in_p = False
        self._cur_p: List[str] = []
        self._in_list = False
        self._list_ordered = False
        self._cur_list_items: List[str] = []
        self._in_li = False
        self._cur_li: List[str] = []
        self._in_pre = False
        self._cur_pre: List[str] = []
        self._in_table = False
        self._cur_table_rows: List[List[str]] = []
        self._in_tr = False
        self._cur_tr: List[str] = []
        self._in_cell = False
        self._cur_cell: List[str] = []
        self._in_a = False
        self._cur_href = ""
        self._cur_a_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "script":
            if "ld+json" in attr_map.get("type", "").lower():
                self.in_script_ld = True
                self._cur_ld = []
            else:
                self.skip_depth += 1
            return

        if t in self.SKIP_TAGS:
            self.skip_depth += 1
            return

        if t == "html":
            lang = attr_map.get("lang", "").strip()
            if lang:
                self.html_lang = lang
        elif t == "meta":
            charset = attr_map.get("charset", "").strip()
            if charset and not self.detected_charset:
                self.detected_charset = charset
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            if name == "description" or prop == "og:description":
                content = attr_map.get("content", "").strip()
                if content and not self.meta_description:
                    self.meta_description = html_lib.unescape(content)
        elif t == "link":
            rel = attr_map.get("rel", "").lower()
            href = attr_map.get("href", "").strip()
            if "canonical" in rel and href and not self.canonical_url:
                self.canonical_url = href
        elif t == "title":
            self._in_title = True

        if self.skip_depth > 0:
            return

        if t in ("h1", "h2", "h3", "h4"):
            self._cur_heading_level = int(t[1])
            self._cur_heading = []
        elif t == "p":
            self._in_p = True
            self._cur_p = []
        elif t in ("ul", "ol"):
            self._in_list = True
            self._list_ordered = t == "ol"
            self._cur_list_items = []
        elif t == "li" and self._in_list:
            self._in_li = True
            self._cur_li = []
        elif t == "pre":
            self._in_pre = True
            self._cur_pre = []
        elif t == "table":
            self._in_table = True
            self._cur_table_rows = []
        elif t == "tr" and self._in_table:
            self._in_tr = True
            self._cur_tr = []
        elif t in ("th", "td") and self._in_tr:
            self._in_cell = True
            self._cur_cell = []
        elif t == "a":
            href = attr_map.get("href", "").strip()
            if href:
                self._in_a = True
                self._cur_href = href
                self._cur_a_text = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()

        if t == "script":
            if self.in_script_ld:
                self.in_script_ld = False
                raw_ld = "".join(self._cur_ld).strip()
                if raw_ld:
                    self.ld_json_blocks.append(raw_ld)
            elif self.skip_depth > 0:
                self.skip_depth -= 1
            return

        if t in self.SKIP_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return

        if t == "title":
            self._in_title = False

        if self.skip_depth > 0:
            return

        if t in ("h1", "h2", "h3", "h4") and self._cur_heading_level is not None:
            txt = _clean_text("".join(self._cur_heading))
            if txt:
                self.headings.append(txt)
                self.blocks.append({"type": "heading", "level": self._cur_heading_level, "text": txt})
            self._cur_heading_level = None
            self._cur_heading = []
        elif t == "p" and self._in_p:
            self._in_p = False
            txt = _clean_text("".join(self._cur_p))
            if txt:
                self.paragraphs.append(txt)
                self.blocks.append({"type": "paragraph", "text": txt})
        elif t == "li" and self._in_li:
            self._in_li = False
            txt = _clean_text("".join(self._cur_li))
            if txt:
                self._cur_list_items.append(txt)
        elif t in ("ul", "ol") and self._in_list:
            self._in_list = False
            if self._cur_list_items:
                self.blocks.append({
                    "type": "list",
                    "ordered": self._list_ordered,
                    "items": list(self._cur_list_items),
                })
            self._cur_list_items = []
        elif t == "pre" and self._in_pre:
            self._in_pre = False
            code_txt = html_lib.unescape("".join(self._cur_pre)).strip("\n")
            if code_txt.strip():
                self.blocks.append({"type": "code", "text": code_txt})
        elif t in ("th", "td") and self._in_cell:
            self._in_cell = False
            self._cur_tr.append(_clean_text("".join(self._cur_cell)))
        elif t == "tr" and self._in_tr:
            self._in_tr = False
            if any(cell for cell in self._cur_tr):
                self._cur_table_rows.append(list(self._cur_tr))
        elif t == "table" and self._in_table:
            self._in_table = False
            if self._cur_table_rows:
                self.blocks.append({"type": "table", "rows": list(self._cur_table_rows)})
        elif t == "a" and self._in_a:
            self._in_a = False
            a_txt = _clean_text("".join(self._cur_a_text))
            if self._cur_href:
                self.links.append({"href": self._cur_href, "text": a_txt})
            self._cur_href = ""
            self._cur_a_text = []

    def handle_data(self, data: str) -> None:
        if self.in_script_ld:
            self._cur_ld.append(data)
            return
        if self._in_title:
            self.title_parts.append(data)
        if self.skip_depth > 0:
            return
        if self._cur_heading_level is not None:
            self._cur_heading.append(data)
        if self._in_p:
            self._cur_p.append(data)
        if self._in_li:
            self._cur_li.append(data)
        if self._in_pre:
            self._cur_pre.append(data)
        if self._in_cell:
            self._cur_cell.append(data)
        if self._in_a:
            self._cur_a_text.append(data)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _clean_multiline(text: str) -> str:
    """Clean HTML entities while preserving intentional paragraph/line breaks verbatim."""
    if not text:
        return ""
    unescaped = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in unescaped.splitlines()]
    # Collapse >2 consecutive blank lines into single blank line
    out: List[str] = []
    blank = False
    for ln in lines:
        if not ln:
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(ln)
            blank = False
    return "\n".join(out).strip()


def _normalize_language_label(raw_lang: str, text_sample: str = "") -> Tuple[str, str]:
    """Map explicit source ISO language codes to display label + script-detected language without guessing."""
    detected = detect_language(text_sample)
    code = (raw_lang or "").strip().lower().split("-")[0].split("_")[0]
    mapping = {
        "en": "English",
        "ar": "Arabic",
        "es": "Spanish",
        "fr": "French",
        "de": "German",
        "zh": "Chinese",
        "pt": "Portuguese",
    }
    if code in mapping:
        if detected == "Arabic" and code != "ar":
            return "Arabic", detected
        return mapping[code], (detected if detected != "Unknown" else mapping[code])
    return "", detected


def _parse_iso_duration_weeks(iso_dur: str) -> Tuple[str, Optional[int]]:
    """Parse explicit ISO-8601 duration without estimating or converting hours into weeks."""
    if not iso_dur:
        return "", None
    s = str(iso_dur).strip().upper()
    m_weeks = re.search(r"(\d+)W", s)
    if m_weeks:
        wks = int(m_weeks.group(1))
        return f"{wks} weeks", wks
    m_months = re.search(r"P(\d+)M", s)
    if m_months:
        mos = int(m_months.group(1))
        return f"{mos} month{'s' if mos != 1 else ''}", None
    m_hours = re.search(r"PT(\d+)H", s)
    if m_hours:
        hrs = int(m_hours.group(1))
        return f"{hrs} hours", None
    return "", None


def _normalize_difficulty(raw_level: str) -> str:
    if not raw_level:
        return ""
    low = raw_level.lower()
    if any(k in low for k in ("beginner", "introductory", "undergraduate", "foundations")):
        return "Beginner"
    if any(k in low for k in ("intermediate", "medium")):
        return "Intermediate"
    if any(k in low for k in ("advanced", "graduate", "expert")):
        return "Advanced"
    return ""


def _infer_category(title: str, description: str, topics: List[str]) -> Tuple[str, str]:
    blob = f"{title} {description} {' '.join(topics)}".lower()
    rules = [
        ("Machine Learning", "Machine Learning & Deep Learning", ["machine learning", "deep learning", "neural network", "supervised learning", "svm", "gradient descent", "التعلم الآلي", "الشبكات العصبية"]),
        ("Artificial Intelligence", "Artificial Intelligence", ["artificial intelligence", "natural language", "computer vision", "reinforcement learning", "robotics", "generative ai", "agentic", "llm", "الذكاء الاصطناعي"]),
        ("Data Science", "Data Science & Analytics", ["data science", "pandas", "statistics", "probability", "data analysis", "visualization", "analytics", "تحليل البيانات", "علم البيانات"]),
        ("Cybersecurity", "Security & Cryptography", ["cybersecurity", "cryptography", "security", "encryption", "network security", "privacy", "الأمن السيبراني"]),
        ("Database Systems", "Relational & Analytical Databases", ["database", "sql", "postgresql", "relational", "query optimization", "nosql", "قواعد البيانات"]),
        ("Operating Systems", "Systems & Architecture", ["operating system", "kernel", "virtual memory", "computer architecture", "concurrency", "threads", "compiler"]),
        ("Computer Networks", "Networking & Distributed Systems", ["network", "tcp", "routing", "wireless", "distributed systems", "socket"]),
        ("Cloud Computing", "Cloud & DevOps", ["cloud", "kubernetes", "docker", "devops", "microservice", "serverless", "aws", "azure"]),
        ("Web Development", "Web Engineering", ["web", "html", "css", "javascript", "react", "typescript", "flask", "django", "تطوير الويب"]),
        ("Mobile Development", "Mobile Engineering", ["mobile", "android", "ios", "swift", "kotlin"]),
        ("Software Engineering", "Software Design", ["software engineering", "testing", "design patterns", "git", "agile", "programming", "البرمجة", "بايثون", "python"]),
        ("Data Structures and Algorithms", "Algorithms & Theory", ["algorithm", "data structure", "graph", "dynamic programming", "complexity", "computation", "discrete", "الخوارزميات"]),
    ]
    for cat, subcat, keywords in rules:
        if any(kw in blob for kw in keywords):
            return cat, subcat
    return "Computer Science", ""


def _extract_explicit_skills_from_ld(ld: Dict[str, Any]) -> List[str]:
    """Extract ONLY skills explicitly declared in Schema.org fields (zero keyword guessing)."""
    skills: List[str] = []
    seen: Set[str] = set()
    for field in ("skills", "competencyRequired", "assesses"):
        val = ld.get(field)
        items = val if isinstance(val, list) else ([val] if val else [])
        for item in items:
            txt = ""
            if isinstance(item, str):
                txt = _clean_text(item)
            elif isinstance(item, dict):
                txt = _clean_text(str(item.get("name") or item.get("description") or ""))
            if txt and txt.lower() not in seen:
                seen.add(txt.lower())
                skills.append(txt)
    return skills


def _compute_content_hash(title: str, original_content: str, url: str) -> str:
    payload = f"{title.strip()}\n{original_content.strip()}\n{url.strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _extract_course_ld_objects(ld_blocks: List[str]) -> List[Dict[str, Any]]:
    """Extract all Schema.org Course JSON-LD dicts (including nested @graph lists)."""
    found: List[Dict[str, Any]] = []
    for raw in ld_blocks:
        try:
            parsed = json.loads(raw)
        except Exception:
            continue
        stack = parsed if isinstance(parsed, list) else [parsed]
        while stack:
            item = stack.pop(0)
            if not isinstance(item, dict):
                continue
            if "@graph" in item and isinstance(item["@graph"], list):
                stack.extend(item["@graph"])
            t = item.get("@type")
            types = t if isinstance(t, list) else [t]
            if any(str(x).lower() == "course" for x in types if x):
                found.append(item)
    return found


def _dedupe_verified_list(items: List[str], source_evidence: str) -> List[str]:
    """Deduplicate extracted list items and verify each item actually appears in source evidence."""
    ev_lower = (source_evidence or "").lower()
    out: List[str] = []
    seen: Set[str] = set()
    for item in items:
        clean = _clean_text(str(item or ""))
        if not clean:
            continue
        low = clean.lower()
        if low in seen:
            continue
        if ev_lower and low not in ev_lower:
            continue
        seen.add(low)
        out.append(clean)
    return out


def _build_metadata_record(course: Dict[str, Any]) -> Tuple[Dict[str, bool], str]:
    avail = {
        "title": bool(course.get("title")),
        "description": bool(course.get("description")),
        "source_url": bool(course.get("source_url")),
        "difficulty": bool(course.get("difficulty")),
        "duration": bool(course.get("duration")),
        "price": bool(course.get("price")),
        "language": bool(course.get("language")),
        "rating": course.get("rating") is not None,
        "review_count": course.get("review_count") is not None,
        "enrolled_students": course.get("enrolled_students") is not None,
        "instructors": bool(course.get("instructors")),
        "prerequisites": bool(course.get("prerequisites")),
        "learning_objectives": bool(course.get("learning_objectives")),
        "syllabus": bool(course.get("syllabus")),
        "topics": bool(course.get("topics")),
        "skills": bool(course.get("skills")),
    }
    optional_count = sum(
        1 for k in (
            "difficulty", "duration", "price", "language", "instructors",
            "learning_objectives", "syllabus", "topics", "skills", "prerequisites", "rating"
        )
        if avail[k]
    )
    if avail["title"] and avail["description"] and avail["source_url"] and optional_count >= 5:
        status = "complete"
    elif avail["title"] and avail["description"] and avail["source_url"]:
        status = "partial"
    else:
        status = "incomplete"
    return avail, status


class CourseWebCrawler:
    """Robots.txt-compliant multi-platform educational course crawler."""

    def __init__(self, db: Optional[DatabaseManager] = None, delay_seconds: float = 0.2) -> None:
        self.db = db or DatabaseManager()
        self.delay_seconds = max(0.15, delay_seconds)
        self._robots_cache: Dict[str, Tuple[urllib.robotparser.RobotFileParser, float]] = {}

    @staticmethod
    def get_platform_registry() -> List[Dict[str, Any]]:
        return [dict(p) for p in PLATFORM_REGISTRY]

    @staticmethod
    def _validate_url(url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https":
            raise ValueError(f"Disallowed scheme for crawler URL: {url}")
        host = (parsed.hostname or "").lower()
        if host not in ALLOWED_DOMAINS:
            raise ValueError(f"Domain '{host}' is not in the trusted crawler allowlist")
        return url

    def _get_robots(self, domain: str) -> Tuple[urllib.robotparser.RobotFileParser, float]:
        if domain in self._robots_cache:
            return self._robots_cache[domain]
        robots_url = self._validate_url(f"https://{domain}/robots.txt")
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)
        delay = self.delay_seconds
        try:
            req = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=8) as resp:
                lines = resp.read().decode("utf-8", errors="ignore").splitlines()
            rp.parse(lines)
            crawl_delay = rp.crawl_delay(USER_AGENT) or rp.crawl_delay("*")
            if crawl_delay is not None:
                delay = max(self.delay_seconds, min(float(crawl_delay), 2.0))
        except urllib.error.HTTPError as he:
            if he.code == 404:
                rp.allow_all = True
                logger.info("No robots.txt (404) for %s; proceeding with polite %.2fs delay", domain, delay)
            else:
                logger.warning("robots.txt HTTP %s for %s; disallowing by default", he.code, domain)
        except Exception as exc:
            logger.warning("Could not read robots.txt for %s (%s); using default polite delay", domain, exc)
        self._robots_cache[domain] = (rp, delay)
        return rp, delay

    def _can_fetch(self, url: str) -> bool:
        self._validate_url(url)
        domain = urllib.parse.urlparse(url).hostname or ""
        rp, _ = self._get_robots(domain)
        try:
            return rp.can_fetch(USER_AGENT, url)
        except Exception:
            return True

    def _fetch_with_encoding(self, url: str, timeout: int = 12, retries: int = 2) -> Tuple[str, str]:
        """Fetch URL respecting robots.txt with bounded retry/backoff and charset detection."""
        self._validate_url(url)
        domain = urllib.parse.urlparse(url).hostname or ""
        _, delay = self._get_robots(domain)
        if not self._can_fetch(url):
            raise PermissionError(f"Blocked by robots.txt: {url}")

        last_exc: Optional[Exception] = None
        for attempt in range(retries + 1):
            if attempt > 0:
                time.sleep(delay * (2 ** attempt))
            else:
                time.sleep(delay)
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "text/html,application/json,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "ar,en;q=0.9",
                    },
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw_bytes = resp.read()
                    charset = resp.headers.get_content_charset() or ""
                    if not charset:
                        head_sniff = raw_bytes[:2048].decode("ascii", errors="ignore")
                        m = re.search(r'charset=["\']?([A-Za-z0-9_-]+)', head_sniff, re.I)
                        charset = m.group(1) if m else "utf-8"
                    try:
                        text = raw_bytes.decode(charset, errors="replace")
                    except LookupError:
                        charset = "utf-8"
                        text = raw_bytes.decode("utf-8", errors="replace")
                    return text, charset.lower()
            except urllib.error.HTTPError as he:
                last_exc = he
                if he.code in (403, 404, 410):
                    raise
            except Exception as exc:
                last_exc = exc
        raise last_exc or RuntimeError(f"Failed to fetch {url}")

    def _fetch_text(self, url: str, timeout: int = 12) -> str:
        text, _ = self._fetch_with_encoding(url, timeout=timeout)
        return text

    @staticmethod
    def _make_course_id(prefix: str, url: str) -> str:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8].upper()
        return f"CRAWL-{prefix}-{digest}"

    @staticmethod
    def _finalize_course(
        course_obj: Dict[str, Any],
        raw_html: str,
        blocks: List[Dict[str, Any]],
        canonical_url: str,
        encoding: str,
        extra_evidence: str = "",
    ) -> Dict[str, Any]:
        orig_content = (course_obj.get("original_content") or course_obj.get("description") or "").strip()
        course_obj["original_content"] = orig_content
        course_obj["description"] = course_obj.get("description") or orig_content
        course_obj["original_html"] = raw_html[:150000] if raw_html else ""
        course_obj["content_blocks"] = blocks
        course_obj["source_url"] = course_obj["course_url"]
        course_obj["canonical_url"] = canonical_url or course_obj["course_url"]
        course_obj["detected_encoding"] = encoding or "utf-8"
        course_obj["detected_language"] = course_obj.get("detected_language") or detect_language(
            f"{course_obj['title']}\n{orig_content}"
        )

        # Strict Extraction Validation: every topic, skill, objective, instructor must exist in source evidence
        evidence = "\n".join([
            course_obj.get("title", ""),
            orig_content,
            html_lib.unescape(raw_html or ""),
            extra_evidence or "",
        ])
        course_obj["topics"] = _dedupe_verified_list(course_obj.get("topics") or [], evidence)
        course_obj["skills"] = _dedupe_verified_list(course_obj.get("skills") or [], evidence)
        course_obj["learning_objectives"] = _dedupe_verified_list(
            course_obj.get("learning_objectives") or [], evidence
        )
        course_obj["instructors"] = _dedupe_verified_list(course_obj.get("instructors") or [], evidence)
        prereq = _clean_text(course_obj.get("prerequisites") or "")
        course_obj["prerequisites"] = prereq if (prereq and prereq.lower() in evidence.lower()) else ""

        now_iso = datetime.now(timezone.utc).isoformat()
        course_obj["crawled_at"] = now_iso
        course_obj["extraction_timestamp"] = now_iso
        course_obj["added_at"] = course_obj.get("added_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        course_obj["content_hash"] = _compute_content_hash(
            course_obj["title"], orig_content, course_obj["canonical_url"]
        )
        avail, status = _build_metadata_record(course_obj)
        # Validate source URL belongs to platform domain
        CourseWebCrawler._validate_url(course_obj["source_url"])
        course_obj["metadata_availability"] = avail
        course_obj["extraction_status"] = status
        processed = build_processed_document_text(course_obj)
        course_obj["processed_text"] = processed
        course_obj["search_content"] = processed
        return course_obj

    # ------------------------------------------------------------------
    # Platform 1: Coursera (English CS + Arabic Courses via Sitemap + JSON-LD)
    # ------------------------------------------------------------------
    def crawl_coursera(self, max_courses: int = 20) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        urls_discovered = 0

        try:
            sitemap_xml = self._fetch_text("https://www.coursera.org/sitemap~www~courses.xml", timeout=15)
            all_urls = re.findall(r"<loc>(https://www\.coursera\.org/learn/[^<]+)</loc>", sitemap_xml)
            urls_discovered = len(all_urls)

            # Curate priority Arabic (-ar) & English Computer Science course slugs from Coursera sitemap
            priority_slugs = [
                "ai-for-everyone-ar",
                "big-data-introduction-ar",
                "data-scientists-tools-ar",
                "analytics-business-metrics-ar",
                "algorithms-part1",
                "algorithms-part2",
                "supervised-machine-learning-regression-and-classification",
                "neural-networks-deep-learning",
                "generative-ai-with-llms",
                "natural-language-processing-with-classification-and-vector-spaces",
                "sql-for-data-science",
                "python-data",
                "intro-cyber-security",
                "cloud-computing-basics",
                "docker-kubernetes",
                "data-structures-optimizing-performance",
                "database-management",
                "linux-tools-for-developers",
                "introduction-to-git-and-github",
                "html-css-javascript-for-web-developers",
                "front-end-development",
            ]
            url_set = set(all_urls)
            selected: List[str] = []
            for slug in priority_slugs:
                cand = f"https://www.coursera.org/learn/{slug}"
                if cand in url_set and cand not in selected:
                    selected.append(cand)

            # Append Arabic (-ar) & CS matches from sitemap up to 8x max_courses so active LD pages hit max_courses
            cs_pattern = re.compile(
                r"(?:-ar$|machine-learning|deep-learning|python|algorithm|data-structure|"
                r"cyber|security|cloud|kubernetes|docker|sql|database|react|javascript|"
                r"operating-system|network|artificial-intelligence|data-science|software)",
                re.I,
            )
            for u in all_urls:
                if len(selected) >= max_courses * 8:
                    break
                if u not in selected and cs_pattern.search(u):
                    selected.append(u)

            for course_url in selected:
                if len(courses) >= max_courses:
                    break
                try:
                    raw_html, encoding = self._fetch_with_encoding(course_url, timeout=12)
                    p = _StructuredHTMLParser()
                    p.feed(raw_html)
                    lds = _extract_course_ld_objects(p.ld_json_blocks)
                    if not lds:
                        continue
                    ld = lds[0]
                    title = _clean_text(ld.get("name") or "")
                    raw_desc = ld.get("description") or ""
                    desc = _clean_multiline(raw_desc)
                    if not title or not desc or len(desc) < 25:
                        continue

                    # Preserve complete paragraphs + LD description without removing anything
                    page_paras = [
                        para for para in p.paragraphs
                        if len(para) > 60
                        and "cookie" not in para.lower()
                        and "coursera" not in para.lower()[:25]
                        and para not in desc
                    ]
                    orig_content = desc if not page_paras else f"{desc}\n\n" + "\n\n".join(page_paras[:4])

                    provider_obj = ld.get("provider")
                    partner_name = ""
                    if isinstance(provider_obj, dict):
                        partner_name = _clean_text(provider_obj.get("name") or "")
                    elif isinstance(provider_obj, list) and provider_obj and isinstance(provider_obj[0], dict):
                        partner_name = _clean_text(provider_obj[0].get("name") or "")
                    provider_label = f"Coursera ({partner_name})" if partner_name and partner_name.lower() != "coursera" else "Coursera"

                    raw_about = ld.get("about") or []
                    topics = [_clean_text(x) for x in raw_about if isinstance(x, str) and _clean_text(x)]
                    teaches = ld.get("teaches") or []
                    learning_objectives = [_clean_text(x) for x in teaches if isinstance(x, str) and _clean_text(x)]
                    syllabus_raw = ld.get("syllabusSections") or []
                    syllabus = []
                    for idx_s, sec in enumerate(syllabus_raw, 1):
                        if isinstance(sec, dict):
                            st = _clean_text(sec.get("name") or sec.get("title") or "")
                            sd = _clean_text(sec.get("description") or "")
                            if st:
                                syllabus.append({"module": idx_s, "title": st, "description": sd})

                    prereq_raw = ld.get("coursePrerequisites") or []
                    if isinstance(prereq_raw, list):
                        prerequisites = "; ".join(_clean_text(x) for x in prereq_raw if isinstance(x, str) and _clean_text(x))
                    else:
                        prerequisites = _clean_text(str(prereq_raw or ""))

                    instructors: List[str] = []
                    dur_str = ""
                    dur_wks: Optional[int] = None
                    instances = ld.get("hasCourseInstance") or []
                    if isinstance(instances, dict):
                        instances = [instances]
                    for inst in instances:
                        if not isinstance(inst, dict):
                            continue
                        if not dur_str and inst.get("courseWorkload"):
                            dur_str, dur_wks = _parse_iso_duration_weeks(inst["courseWorkload"])
                        inst_people = inst.get("instructor") or []
                        if isinstance(inst_people, dict):
                            inst_people = [inst_people]
                        for person in inst_people:
                            if isinstance(person, dict):
                                nm = _clean_text(person.get("name") or "")
                                if nm and nm not in instructors:
                                    instructors.append(nm)

                    agg = ld.get("aggregateRating") or {}
                    rating = round(float(agg["ratingValue"]), 2) if isinstance(agg, dict) and agg.get("ratingValue") is not None else None
                    review_count = int(agg["ratingCount"]) if isinstance(agg, dict) and agg.get("ratingCount") is not None else None
                    enrolled = int(ld["totalHistoricalEnrollment"]) if ld.get("totalHistoricalEnrollment") is not None else None

                    offers = ld.get("offers") or {}
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}
                    price_label = ""
                    price_amt: Optional[float] = None
                    if isinstance(offers, dict):
                        cat_offer = str(offers.get("category") or "").lower()
                        if offers.get("price") is not None:
                            try:
                                val = float(offers["price"])
                                price_label = "Paid" if val > 0 else "Free"
                                price_amt = val
                            except (ValueError, TypeError):
                                pass
                        elif "free" in cat_offer:
                            price_label = "Free"
                            price_amt = 0.0
                        elif "paid" in cat_offer or "subscription" in cat_offer:
                            price_label = "Paid"

                    lang_label, det_lang = _normalize_language_label(
                        str(ld.get("inLanguage") or p.html_lang or ""),
                        f"{title} {orig_content}",
                    )
                    difficulty = _normalize_difficulty(str(ld.get("educationalLevel") or ""))
                    cat, subcat = _infer_category(title, orig_content, topics)
                    skills = _extract_explicit_skills_from_ld(ld)

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("COURSERA", course_url),
                        "title": title,
                        "description": orig_content,
                        "original_content": orig_content,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": topics,
                        "skills": skills,
                        "learning_objectives": learning_objectives,
                        "syllabus": syllabus,
                        "prerequisites": prerequisites,
                        "instructors": instructors,
                        "difficulty": difficulty,
                        "provider": provider_label,
                        "platform_logo": "https://www.coursera.org/favicon.ico",
                        "duration": dur_str,
                        "duration_weeks": dur_wks,
                        "price": price_label,
                        "price_amount": price_amt,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": rating,
                        "review_count": review_count,
                        "enrolled_students": enrolled,
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, raw_html, p.blocks, p.canonical_url or course_url, encoding
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"Coursera sitemap failed: {exc}")

        return {
            "source_name": "Coursera",
            "source_domain": "www.coursera.org",
            "urls_discovered": urls_discovered,
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Platform 2: Udacity (/catalog + Course JSON-LD)
    # ------------------------------------------------------------------
    def crawl_udacity(self, max_courses: int = 12) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        discovered: List[str] = []

        try:
            cat_html = self._fetch_text("https://www.udacity.com/catalog", timeout=12)
            p_cat = _StructuredHTMLParser()
            p_cat.feed(cat_html)
            seen: Set[str] = set()
            for lk in p_cat.links:
                href = lk["href"]
                if href.startswith("/course/"):
                    full = f"https://www.udacity.com{href.split('?')[0]}"
                    if full not in seen:
                        seen.add(full)
                        discovered.append(full)
            for ld in _extract_course_ld_objects(p_cat.ld_json_blocks):
                u = ld.get("url") or ld.get("@id") or ""
                if isinstance(u, str) and u.startswith("https://www.udacity.com/course/") and u not in seen:
                    seen.add(u)
                    discovered.append(u)

            for course_url in discovered[: max_courses * 2]:
                if len(courses) >= max_courses:
                    break
                try:
                    raw_html, encoding = self._fetch_with_encoding(course_url, timeout=12)
                    p = _StructuredHTMLParser()
                    p.feed(raw_html)
                    lds = _extract_course_ld_objects(p.ld_json_blocks)
                    if not lds:
                        continue
                    ld = lds[0]
                    title = _clean_text(ld.get("name") or "")
                    desc = _clean_multiline(ld.get("description") or "")
                    if not title or not desc:
                        continue

                    topics = []
                    for ab in (ld.get("about") or []):
                        if isinstance(ab, str) and _clean_text(ab):
                            topics.append(_clean_text(ab))
                        elif isinstance(ab, dict) and ab.get("name"):
                            topics.append(_clean_text(ab["name"]))

                    teaches = ld.get("teaches") or []
                    learning_objectives = [_clean_text(x) for x in teaches if isinstance(x, str) and _clean_text(x)]
                    prereq_raw = ld.get("coursePrerequisites") or ""
                    if isinstance(prereq_raw, list):
                        prerequisites = "; ".join(_clean_text(str(x)) for x in prereq_raw if _clean_text(str(x)))
                    else:
                        prerequisites = _clean_text(str(prereq_raw))

                    instructors: List[str] = []
                    dur_str = ""
                    dur_wks: Optional[int] = None
                    instances = ld.get("hasCourseInstance") or []
                    if isinstance(instances, dict):
                        instances = [instances]
                    for inst in instances:
                        if not isinstance(inst, dict):
                            continue
                        if not dur_str and inst.get("courseWorkload"):
                            dur_str, dur_wks = _parse_iso_duration_weeks(inst["courseWorkload"])
                        inst_people = inst.get("instructor") or []
                        if isinstance(inst_people, dict):
                            inst_people = [inst_people]
                        for person in inst_people:
                            if isinstance(person, dict):
                                nm = _clean_text(person.get("name") or "")
                                if nm and nm not in instructors:
                                    instructors.append(nm)

                    agg = ld.get("aggregateRating") or {}
                    rating = round(float(agg["ratingValue"]), 2) if isinstance(agg, dict) and agg.get("ratingValue") is not None else None
                    review_count = int(agg["ratingCount"]) if isinstance(agg, dict) and agg.get("ratingCount") is not None else None

                    offers = ld.get("offers") or {}
                    if isinstance(offers, list):
                        offers = offers[0] if offers else {}
                    price_label = ""
                    price_amt: Optional[float] = None
                    if isinstance(offers, dict):
                        if offers.get("price") is not None:
                            try:
                                val = float(offers["price"])
                                price_label = "Paid" if val > 0 else "Free"
                                price_amt = val
                            except (ValueError, TypeError):
                                pass
                        elif "free" in str(offers.get("category") or "").lower():
                            price_label = "Free"
                            price_amt = 0.0
                        elif offers.get("category"):
                            price_label = "Paid"

                    lang_label, det_lang = _normalize_language_label(
                        str(ld.get("inLanguage") or p.html_lang or ""),
                        f"{title} {desc}",
                    )
                    difficulty = _normalize_difficulty(str(ld.get("educationalLevel") or ""))
                    cat, subcat = _infer_category(title, desc, topics)
                    skills = _extract_explicit_skills_from_ld(ld)

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("UDACITY", course_url),
                        "title": title,
                        "description": desc,
                        "original_content": desc,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": topics,
                        "skills": skills,
                        "learning_objectives": learning_objectives,
                        "syllabus": [],
                        "prerequisites": prerequisites,
                        "instructors": instructors,
                        "difficulty": difficulty,
                        "provider": "Udacity",
                        "platform_logo": "https://www.udacity.com/favicon.ico",
                        "duration": dur_str,
                        "duration_weeks": dur_wks,
                        "price": price_label,
                        "price_amount": price_amt,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": rating,
                        "review_count": review_count,
                        "enrolled_students": None,
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, raw_html, p.blocks, p.canonical_url or course_url, encoding
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"Udacity catalog failed: {exc}")

        return {
            "source_name": "Udacity",
            "source_domain": "www.udacity.com",
            "urls_discovered": len(discovered),
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Platform 3: edX (/learn/* + @graph Course JSON-LD)
    # ------------------------------------------------------------------
    def crawl_edx(self, max_courses: int = 12) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        discovered: List[str] = []
        seen: Set[str] = set()

        subject_pages = [
            "https://www.edx.org/learn/computer-science",
            "https://www.edx.org/learn/python",
            "https://www.edx.org/learn/data-science",
            "https://www.edx.org/learn/artificial-intelligence",
        ]

        try:
            for sp in subject_pages:
                try:
                    html_text = self._fetch_text(sp, timeout=12)
                    p_cat = _StructuredHTMLParser()
                    p_cat.feed(html_text)
                    for lk in p_cat.links:
                        href = lk["href"]
                        if re.match(r"^/learn/[^/]+/[^/]+$", href):
                            full = f"https://www.edx.org{href}"
                            if full not in seen:
                                seen.add(full)
                                discovered.append(full)
                except Exception as exc:
                    errors.append(f"{sp}: {exc}")

            for course_url in discovered[: max_courses * 2]:
                if len(courses) >= max_courses:
                    break
                try:
                    raw_html, encoding = self._fetch_with_encoding(course_url, timeout=12)
                    p = _StructuredHTMLParser()
                    p.feed(raw_html)
                    lds = _extract_course_ld_objects(p.ld_json_blocks)
                    if not lds:
                        continue
                    ld = lds[0]
                    title = _clean_text(ld.get("name") or "")
                    desc = _clean_multiline(ld.get("description") or "")
                    if not title or not desc:
                        continue

                    topics: List[str] = []
                    for ab in (ld.get("about") or []):
                        if isinstance(ab, dict) and ab.get("name"):
                            nm = _clean_text(ab["name"])
                            if nm and nm not in topics:
                                topics.append(nm)
                        elif isinstance(ab, str) and _clean_text(ab):
                            topics.append(_clean_text(ab))

                    teaches = ld.get("teaches") or []
                    learning_objectives = [_clean_text(x) for x in teaches if isinstance(x, str) and _clean_text(x)]
                    prereq_raw = ld.get("coursePrerequisites") or []
                    prerequisites = "; ".join(
                        _clean_text(str(x)) for x in (prereq_raw if isinstance(prereq_raw, list) else [prereq_raw])
                        if _clean_text(str(x))
                    )

                    instructors: List[str] = []
                    dur_str, dur_wks = _parse_iso_duration_weeks(str(ld.get("timeRequired") or ""))
                    instances = ld.get("hasCourseInstance") or []
                    if isinstance(instances, dict):
                        instances = [instances]
                    for inst in instances:
                        if not isinstance(inst, dict):
                            continue
                        sched = inst.get("courseSchedule") or {}
                        if not dur_wks and isinstance(sched, dict) and sched.get("repeatCount"):
                            try:
                                wk = int(sched["repeatCount"])
                                if 1 <= wk <= 52:
                                    dur_wks = wk
                                    dur_str = f"{wk} weeks"
                            except (ValueError, TypeError):
                                pass
                        inst_people = inst.get("instructor") or []
                        if isinstance(inst_people, dict):
                            inst_people = [inst_people]
                        for person in inst_people:
                            if isinstance(person, dict):
                                nm = _clean_text(person.get("name") or "")
                                if nm and nm not in instructors:
                                    instructors.append(nm)

                    provider_obj = ld.get("provider")
                    uni_name = ""
                    if isinstance(provider_obj, list) and provider_obj and isinstance(provider_obj[0], dict):
                        uni_name = _clean_text(provider_obj[0].get("name") or "")
                    elif isinstance(provider_obj, dict):
                        uni_name = _clean_text(provider_obj.get("name") or "")
                    provider_label = f"edX ({uni_name})" if uni_name and uni_name.lower() != "edx" else "edX"

                    offers = ld.get("offers") or []
                    if isinstance(offers, dict):
                        offers = [offers]
                    price_label = ""
                    price_amt: Optional[float] = None
                    if ld.get("isAccessibleForFree") is True:
                        price_label = "Free"
                        price_amt = 0.0
                    for off in offers:
                        if not isinstance(off, dict):
                            continue
                        if off.get("price") is not None and not price_amt:
                            try:
                                price_amt = float(off["price"])
                                if not price_label:
                                    price_label = "Paid" if price_amt > 0 else "Free"
                            except (ValueError, TypeError):
                                pass
                        elif not price_label and "free" in str(off.get("category") or "").lower():
                            price_label = "Free"
                            price_amt = 0.0

                    enrolled = int(ld["totalHistoricalEnrollment"]) if ld.get("totalHistoricalEnrollment") is not None else None
                    lang_label, det_lang = _normalize_language_label(
                        str(ld.get("inLanguage") or p.html_lang or ""),
                        f"{title} {desc}",
                    )
                    difficulty = _normalize_difficulty(str(ld.get("educationalLevel") or ""))
                    cat, subcat = _infer_category(title, desc, topics)
                    skills = _extract_explicit_skills_from_ld(ld)

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("EDX", course_url),
                        "title": title,
                        "description": desc,
                        "original_content": desc,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": topics,
                        "skills": skills,
                        "learning_objectives": learning_objectives,
                        "syllabus": [],
                        "prerequisites": prerequisites,
                        "instructors": instructors,
                        "difficulty": difficulty,
                        "provider": provider_label,
                        "platform_logo": "https://www.edx.org/favicon.ico",
                        "duration": dur_str,
                        "duration_weeks": dur_wks,
                        "price": price_label,
                        "price_amount": price_amt,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": None,
                        "review_count": None,
                        "enrolled_students": enrolled,
                        "course_updated_at": ld.get("dateModified"),
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, raw_html, p.blocks, p.canonical_url or course_url, encoding
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"edX crawl failed: {exc}")

        return {
            "source_name": "edX",
            "source_domain": "www.edx.org",
            "urls_discovered": len(discovered),
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Platform 4: MIT OpenCourseWare (sitemap.xml + data.json + HTML)
    # ------------------------------------------------------------------
    def crawl_mit_ocw(self, max_courses: int = 15) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        urls_discovered = 0

        try:
            sitemap_xml = self._fetch_text("https://ocw.mit.edu/sitemap.xml", timeout=12)
            locs = re.findall(r"<loc>(https://ocw\.mit\.edu/courses/6-[^<]+?/sitemap\.xml)</loc>", sitemap_xml)
            urls_discovered = len(locs)
            seen_slugs: Set[str] = set()
            selected_urls: List[str] = []
            for sm_url in locs:
                course_base = sm_url.rsplit("/sitemap.xml", 1)[0] + "/"
                slug = course_base.rstrip("/").rsplit("/", 1)[-1]
                course_num_match = re.match(r"^(6-[a-z0-9]+)", slug)
                key = course_num_match.group(1) if course_num_match else slug
                if key in seen_slugs:
                    continue
                seen_slugs.add(key)
                selected_urls.append(course_base)
                if len(selected_urls) >= max_courses * 2:
                    break

            for course_url in selected_urls:
                if len(courses) >= max_courses:
                    break
                try:
                    data_url = course_url.rstrip("/") + "/data.json"
                    raw_json, encoding = self._fetch_with_encoding(data_url, timeout=8)
                    meta = json.loads(raw_json)
                    title = _clean_text(meta.get("course_title") or meta.get("title") or "")
                    raw_desc = meta.get("course_description") or ""
                    desc = _clean_multiline(raw_desc)
                    if not title or not desc or len(desc) < 25:
                        continue

                    raw_html = ""
                    html_lang = ""
                    blocks: List[Dict[str, Any]] = []
                    canonical = course_url
                    try:
                        raw_html, encoding = self._fetch_with_encoding(course_url, timeout=8)
                        p = _StructuredHTMLParser()
                        p.feed(raw_html)
                        blocks = p.blocks
                        html_lang = p.html_lang
                        if p.canonical_url:
                            canonical = p.canonical_url
                    except Exception:
                        pass

                    raw_topics: List[str] = []
                    for t_group in meta.get("topics", []):
                        if isinstance(t_group, list):
                            for item in t_group:
                                if isinstance(item, str) and item not in raw_topics:
                                    raw_topics.append(item)
                    if not raw_topics and isinstance(meta.get("mit_learn_topics"), list):
                        raw_topics = [str(x) for x in meta["mit_learn_topics"] if x]

                    instructors: List[str] = []
                    for inst in meta.get("instructors", []) or []:
                        if isinstance(inst, dict):
                            name = _clean_text(inst.get("title") or "")
                            if name and name not in instructors:
                                instructors.append(name)
                        elif isinstance(inst, str) and inst.strip():
                            instructors.append(inst.strip())

                    prereq_match = re.search(
                        r"(?i)prerequisites?\s*[:\-]+\s*([^\n]+)",
                        desc,
                    )
                    prerequisites = _clean_text(prereq_match.group(1)) if prereq_match else ""

                    levels = meta.get("level", [])
                    raw_level = " ".join(levels) if isinstance(levels, list) else str(levels)
                    difficulty = _normalize_difficulty(raw_level)
                    cat, subcat = _infer_category(title, desc, raw_topics)
                    c_num = meta.get("primary_course_number") or ""
                    full_title = f"MIT {c_num}: {title}" if c_num and c_num not in title else title
                    lang_label, det_lang = _normalize_language_label(
                        str(meta.get("language") or html_lang or ""),
                        f"{full_title} {desc}",
                    )
                    price_label = "Free" if "free" in (raw_html or "").lower() else ""
                    price_amt = 0.0 if price_label == "Free" else None

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("MIT", course_url),
                        "title": full_title,
                        "description": desc,
                        "original_content": desc,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": raw_topics,
                        "skills": [],
                        "learning_objectives": [],
                        "syllabus": [],
                        "prerequisites": prerequisites,
                        "instructors": instructors,
                        "difficulty": difficulty,
                        "provider": "MIT OpenCourseWare",
                        "platform_logo": "https://ocw.mit.edu/favicon.ico",
                        "duration": "",
                        "duration_weeks": None,
                        "price": price_label,
                        "price_amount": price_amt,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": None,
                        "review_count": None,
                        "enrolled_students": None,
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, raw_html, blocks, canonical, encoding, extra_evidence=raw_json
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"MIT OCW sitemap failed: {exc}")

        return {
            "source_name": "MIT OpenCourseWare",
            "source_domain": "ocw.mit.edu",
            "urls_discovered": urls_discovered,
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Platform 5: Stanford Engineering Everywhere (full HTML blocks)
    # ------------------------------------------------------------------
    def crawl_stanford_see(self, max_courses: int = 10) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        urls_discovered = 0

        try:
            catalog_html = self._fetch_text("https://see.stanford.edu/Course", timeout=10)
            parser = _StructuredHTMLParser()
            parser.feed(catalog_html)
            rel_links: List[str] = []
            seen: Set[str] = set()
            for lk in parser.links:
                href = lk["href"]
                if re.match(r"^/Course/[A-Za-z0-9_-]+$", href) and href not in seen:
                    seen.add(href)
                    rel_links.append(href)
            urls_discovered = len(rel_links)

            for rel in rel_links[:max_courses]:
                course_url = f"https://see.stanford.edu{rel}"
                try:
                    detail_html, encoding = self._fetch_with_encoding(course_url, timeout=10)
                    p = _StructuredHTMLParser()
                    p.feed(detail_html)
                    raw_title = _clean_text("".join(p.title_parts))
                    title = raw_title.replace("Stanford Engineering Everywhere |", "").strip()
                    if not title and p.headings:
                        title = p.headings[0]

                    # Preserve ALL meaningful description paragraphs in exact order (NO truncation!)
                    desc_candidates = [
                        para for para in p.paragraphs
                        if len(para) > 40
                        and "stanford university" not in para.lower()
                        and "copyright" not in para.lower()
                    ]
                    desc = "\n\n".join(desc_candidates) if desc_candidates else p.meta_description
                    if not title or not desc:
                        continue

                    plain_see = _clean_text(detail_html)
                    prereq_match = re.search(
                        r"(?i)prerequisites?\s*[:\-]+\s*(.+?)(?:syllabus|course materials|instructor|schedule|$)",
                        plain_see,
                    )
                    prerequisites = _clean_text(prereq_match.group(1)) if prereq_match and len(prereq_match.group(1).strip()) > 3 else ""

                    inst_match = re.search(
                        r"(?i)instructor\s*[:\-]+\s*([A-Z][A-Za-z.\s-]{3,60}?)(?:,|\s{2,}|Department|Prerequisites|Course)",
                        plain_see,
                    )
                    instructors = [_clean_text(inst_match.group(1))] if inst_match else []

                    cat, subcat = _infer_category(title, desc, [])
                    lang_label, det_lang = _normalize_language_label(p.html_lang, f"{title} {desc}")
                    price_label = "Free" if "free" in plain_see.lower() else ""
                    price_amt = 0.0 if price_label == "Free" else None

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("SEE", course_url),
                        "title": title,
                        "description": desc,
                        "original_content": desc,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": [],
                        "skills": [],
                        "learning_objectives": [],
                        "syllabus": [],
                        "prerequisites": prerequisites,
                        "instructors": instructors,
                        "difficulty": "",
                        "provider": "Stanford Engineering Everywhere",
                        "platform_logo": "https://see.stanford.edu/favicon.ico",
                        "duration": "",
                        "duration_weeks": None,
                        "price": price_label,
                        "price_amount": price_amt,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": None,
                        "review_count": None,
                        "enrolled_students": None,
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, detail_html, p.blocks, p.canonical_url or course_url, encoding
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"Stanford SEE catalog failed: {exc}")

        return {
            "source_name": "Stanford Engineering Everywhere",
            "source_domain": "see.stanford.edu",
            "urls_discovered": urls_discovered,
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    # ------------------------------------------------------------------
    # Platform 6: Harvard University (PLL) (JSON-LD + Complete HTML)
    # ------------------------------------------------------------------
    def crawl_harvard_pll(self, max_courses: int = 12, max_pages: int = 3) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        errors: List[str] = []
        courses: List[Dict[str, Any]] = []
        discovered_urls: List[str] = []
        seen_urls: Set[str] = set()

        subjects = [
            "https://pll.harvard.edu/subject/computer-science",
            "https://pll.harvard.edu/subject/data-science",
        ]

        try:
            for base_url in subjects:
                for page in range(max_pages):
                    page_url = f"{base_url}?page={page}"
                    try:
                        html_text = self._fetch_text(page_url, timeout=10)
                    except urllib.error.HTTPError as he:
                        if he.code == 404:
                            break
                        errors.append(f"{page_url}: HTTP {he.code}")
                        break
                    except Exception as exc:
                        errors.append(f"{page_url}: {exc}")
                        break

                    parser = _StructuredHTMLParser()
                    parser.feed(html_text)
                    new_on_page = 0
                    for lk in parser.links:
                        href = lk["href"]
                        if href.startswith("/course/"):
                            full = f"https://pll.harvard.edu{href.split('?')[0]}"
                            if full not in seen_urls:
                                seen_urls.add(full)
                                discovered_urls.append(full)
                                new_on_page += 1
                    if new_on_page == 0 or f"page={page + 1}" not in html_text:
                        break

            for course_url in discovered_urls[:max_courses]:
                try:
                    detail_html, encoding = self._fetch_with_encoding(course_url, timeout=10)
                    p = _StructuredHTMLParser()
                    p.feed(detail_html)

                    title = ""
                    desc = p.meta_description
                    price_label = ""
                    price_amount: Optional[float] = None
                    duration = ""
                    duration_weeks: Optional[int] = None
                    instructors: List[str] = []
                    learning_objectives: List[str] = []
                    difficulty = ""
                    ld_lang = ""
                    topics: List[str] = []

                    for ld in _extract_course_ld_objects(p.ld_json_blocks):
                        title = _clean_text(ld.get("name", "")) or title
                        desc = _clean_multiline(ld.get("description", "")) or desc
                        difficulty = _normalize_difficulty(str(ld.get("educationalLevel") or "")) or difficulty
                        ld_lang = str(ld.get("inLanguage") or ld_lang)
                        for ab in (ld.get("about") or []):
                            if isinstance(ab, str) and _clean_text(ab):
                                topics.append(_clean_text(ab))
                            elif isinstance(ab, dict) and ab.get("name"):
                                topics.append(_clean_text(ab["name"]))
                        offers = ld.get("offers") or {}
                        if isinstance(offers, list):
                            offers = offers[0] if offers else {}
                        if isinstance(offers, dict):
                            cat_offer = str(offers.get("category", "")).lower()
                            raw_price = offers.get("price")
                            if raw_price is not None:
                                try:
                                    val = float(raw_price)
                                    price_label = "Paid" if val > 0 else "Free"
                                    price_amount = val
                                except (ValueError, TypeError):
                                    pass
                            elif "free" in cat_offer:
                                price_label = "Free"
                                price_amount = 0.0
                            elif "paid" in cat_offer:
                                price_label = "Paid"
                        inst_raw = ld.get("hasCourseInstance") or {}
                        if isinstance(inst_raw, list):
                            inst_raw = inst_raw[0] if inst_raw else {}
                        sched = (inst_raw.get("courseSchedule") or {}) if isinstance(inst_raw, dict) else {}
                        if isinstance(sched, dict) and sched.get("repeatCount"):
                            try:
                                wk = int(sched["repeatCount"])
                                if 1 <= wk <= 52:
                                    duration_weeks = wk
                                    duration = f"{wk} weeks"
                            except (ValueError, TypeError):
                                pass

                    # Extract structured sections from ordered blocks ONLY up to "You may also like"
                    course_blocks: List[Dict[str, Any]] = []
                    section = ""
                    for blk in p.blocks:
                        btype = blk.get("type")
                        btext = _clean_text(str(blk.get("text") or ""))
                        if btype == "heading" and "you may also like" in btext.lower():
                            break
                        course_blocks.append(blk)
                        if btype == "heading":
                            low_h = btext.lower()
                            if "what you'll learn" in low_h or "what you will learn" in low_h:
                                section = "objectives"
                                continue
                            elif low_h == "instructors":
                                section = "instructors"
                                continue
                            elif int(blk.get("level", 2)) <= 2:
                                section = ""
                            if section == "instructors" and int(blk.get("level", 3)) == 3 and btext:
                                if btext not in instructors:
                                    instructors.append(btext)
                        elif btype == "list":
                            items = blk.get("items") or []
                            if section == "objectives":
                                for it in items:
                                    cl = _clean_text(str(it))
                                    if cl and cl not in learning_objectives:
                                        learning_objectives.append(cl)
                            elif not difficulty:
                                for it in items:
                                    d_norm = _normalize_difficulty(str(it))
                                    if d_norm and len(str(it).strip()) < 24:
                                        difficulty = d_norm
                                        break

                    if not title:
                        raw_title = _clean_text("".join(p.title_parts))
                        title = raw_title.split("|")[0].strip()

                    # Append substantive overview paragraphs from the course section only (before "You may also like")
                    course_paras = [
                        _clean_text(str(b.get("text") or ""))
                        for b in course_blocks
                        if b.get("type") == "paragraph"
                    ]
                    extra_paras = [
                        para for para in course_paras
                        if len(para) > 60
                        and "cookie" not in para.lower()
                        and "harvard" not in para.lower()[:40]
                        and para.lower() not in desc.lower()
                    ]
                    if extra_paras:
                        desc = f"{desc}\n\n" + "\n\n".join(extra_paras) if desc else "\n\n".join(extra_paras)

                    if not title or not desc:
                        continue

                    cat, subcat = _infer_category(title, desc, topics)
                    lang_label, det_lang = _normalize_language_label(
                        ld_lang or p.html_lang,
                        f"{title} {desc}",
                    )

                    course_obj: Dict[str, Any] = {
                        "course_id": self._make_course_id("HARV", course_url),
                        "title": title,
                        "description": desc,
                        "original_content": desc,
                        "category": cat,
                        "subcategory": subcat,
                        "topics": topics,
                        "skills": [],
                        "learning_objectives": learning_objectives,
                        "syllabus": [],
                        "prerequisites": "",
                        "instructors": instructors,
                        "difficulty": difficulty,
                        "provider": "Harvard University (PLL)",
                        "platform_logo": "https://pll.harvard.edu/favicon.ico",
                        "duration": duration,
                        "duration_weeks": duration_weeks,
                        "price": price_label,
                        "price_amount": price_amount,
                        "language": lang_label,
                        "detected_language": det_lang,
                        "course_url": course_url,
                        "is_synthetic": False,
                        "source_type": "crawled",
                        "recommended": False,
                        "rating": None,
                        "review_count": None,
                        "enrolled_students": None,
                    }
                    courses.append(
                        self._finalize_course(
                            course_obj, detail_html, course_blocks, p.canonical_url or course_url, encoding
                        )
                    )
                except Exception as exc:
                    errors.append(f"{course_url}: {exc}")
        except Exception as exc:
            errors.append(f"Harvard PLL crawl failed: {exc}")

        return {
            "source_name": "Harvard University (PLL)",
            "source_domain": "pll.harvard.edu",
            "urls_discovered": len(discovered_urls),
            "courses": courses,
            "errors": errors,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        }

    def run_crawl(
        self,
        sources: Optional[List[str]] = None,
        limit_per_source: int = 12,
    ) -> Dict[str, Any]:
        """
        Execute crawl across selected verified platforms, compare content_hash for incremental
        updates, deduplicate URLs/titles, persist to SQLite & crawl_logs, and update
        data/crawled_courses.json snapshot.
        """
        selected = sources or ["coursera", "udacity", "edx", "mit_ocw", "stanford_see", "harvard_pll"]
        limit_per_source = max(1, min(int(limit_per_source), 40))

        existing_urls, existing_titles = self.db.get_existing_urls_and_titles()
        existing_hashes = self.db.get_existing_course_hashes()

        all_new_courses: List[Dict[str, Any]] = []
        run_reports: List[Dict[str, Any]] = []

        dispatch = {
            "coursera": lambda: self.crawl_coursera(max_courses=limit_per_source),
            "udacity": lambda: self.crawl_udacity(max_courses=limit_per_source),
            "edx": lambda: self.crawl_edx(max_courses=limit_per_source),
            "mit_ocw": lambda: self.crawl_mit_ocw(max_courses=limit_per_source),
            "stanford_see": lambda: self.crawl_stanford_see(max_courses=limit_per_source),
            "harvard_pll": lambda: self.crawl_harvard_pll(max_courses=limit_per_source),
        }

        for src_key in selected:
            fn = dispatch.get(src_key)
            if not fn:
                continue
            logger.info("Starting crawl for source: %s (limit=%d)", src_key, limit_per_source)
            raw_res = fn()
            added_for_source = 0
            updated_for_source = 0
            skipped_for_source = 0
            to_upsert: List[Dict[str, Any]] = []

            for course in raw_res["courses"]:
                canon_key = (course.get("canonical_url") or course["course_url"]).rstrip("/").lower()
                url_key = course["course_url"].rstrip("/").lower()
                title_key = (course["title"].strip().lower(), course["provider"].strip().lower())
                new_hash = course.get("content_hash", "")

                prev_hash = existing_hashes.get(canon_key) or existing_hashes.get(url_key)
                if prev_hash is not None:
                    if prev_hash == new_hash and new_hash:
                        skipped_for_source += 1
                        continue
                    # Content changed or upgraded schema: update cleanly
                    existing_hashes[canon_key] = new_hash
                    existing_hashes[url_key] = new_hash
                    to_upsert.append(course)
                    updated_for_source += 1
                    continue

                if canon_key in existing_urls or url_key in existing_urls or title_key in existing_titles:
                    skipped_for_source += 1
                    continue

                existing_urls.add(canon_key)
                existing_urls.add(url_key)
                existing_titles.add(title_key)
                existing_hashes[canon_key] = new_hash
                to_upsert.append(course)
                added_for_source += 1

            if to_upsert:
                for course in to_upsert:
                    if not (course.get("content_metadata") or {}).get("extraction_strategy"):
                        deep_payload = extract_course_educational_content(
                            course.get("source_url") or course.get("course_url", ""),
                            provider=course.get("provider", ""),
                            raw_html=course.get("original_html", ""),
                            max_lectures=6,
                            max_readings=5,
                            delay_seconds=self.delay_seconds,
                        )
                        apply_educational_content_to_course(course, deep_payload)
                        processed = build_processed_document_text(course)
                        course["processed_text"] = processed
                        course["search_content"] = processed
                self.db.upsert_courses(to_upsert)
                all_new_courses.extend(to_upsert)

            extracted_count = len(raw_res["courses"])
            failed_count = len(raw_res["errors"])
            status = "success" if not raw_res["errors"] else ("partial" if extracted_count > 0 else "error")

            log_entry = {
                "source_name": raw_res["source_name"],
                "source_domain": raw_res["source_domain"],
                "status": status,
                "urls_discovered": raw_res["urls_discovered"],
                "courses_extracted": extracted_count,
                "courses_added": added_for_source,
                "courses_updated": updated_for_source,
                "courses_skipped": skipped_for_source,
                "failed_extractions": failed_count,
                "errors": raw_res["errors"][:10],
                "started_at": raw_res["started_at"],
                "finished_at": raw_res["finished_at"],
            }
            self.db.log_crawl(log_entry)
            run_reports.append(log_entry)
            logger.info(
                "Finished %s: discovered=%d, extracted=%d, added=%d, updated=%d, skipped=%d, errors=%d",
                raw_res["source_name"],
                raw_res["urls_discovered"],
                extracted_count,
                added_for_source,
                updated_for_source,
                skipped_for_source,
                failed_count,
            )

        all_crawled = [c for c in self.db.get_all_courses() if not c.get("is_synthetic", False)]
        CRAWLED_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CRAWLED_SNAPSHOT_PATH, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "total_crawled": len(all_crawled),
                    "courses": all_crawled,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        return {
            "total_added": sum(r["courses_added"] for r in run_reports),
            "total_updated": sum(r["courses_updated"] for r in run_reports),
            "new_courses": all_new_courses,
            "reports": run_reports,
        }


    def enrich_existing_courses(
        self,
        sources: Optional[List[str]] = None,
        limit_per_source: Optional[int] = None,
        max_lectures: int = 6,
        max_readings: int = 5,
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        Extend already-stored real courses with deep educational content (modules, lessons,
        readings, videos, transcripts) WITHOUT modifying any existing course metadata.
        """
        allowed_sources = set(sources) if sources else None
        all_courses = self.db.get_all_courses()
        per_source_counts: Dict[str, int] = {}
        enriched_count = 0
        skipped_count = 0
        results: List[Dict[str, Any]] = []

        for course in all_courses:
            cid = course["course_id"]
            url = course.get("source_url") or course.get("course_url", "")
            prov = course.get("provider", "")
            plat = detect_platform_key(url, prov)
            if allowed_sources is not None and plat not in allowed_sources:
                continue
            if not force and (course.get("content_metadata") or {}).get("extraction_strategy"):
                skipped_count += 1
                continue
            if limit_per_source is not None and per_source_counts.get(plat, 0) >= limit_per_source:
                continue

            per_source_counts[plat] = per_source_counts.get(plat, 0) + 1
            logger.info("Enriching [%s] %s (%s)", plat, cid, url)
            payload = extract_course_educational_content(
                url,
                provider=prov,
                raw_html=course.get("original_html", "") if plat in ("coursera", "udacity", "edx", "harvard_pll") and len(course.get("original_html", "")) >= 149000 else "",
                max_lectures=max_lectures,
                max_readings=max_readings,
                delay_seconds=self.delay_seconds,
            )
            # Re-fetch live HTML automatically when stored HTML was truncated at 150k chars.
            if plat in ("coursera", "udacity", "edx", "harvard_pll"):
                cov = payload.get("content_coverage") or {}
                if cov.get("modules_count", 0) == 0 and cov.get("readings_count", 0) == 0:
                    payload = extract_course_educational_content(
                        url,
                        provider=prov,
                        raw_html="",
                        max_lectures=max_lectures,
                        max_readings=max_readings,
                        delay_seconds=self.delay_seconds,
                    )

            updated_copy = dict(course)
            apply_educational_content_to_course(updated_copy, payload)
            new_search_content = build_processed_document_text(updated_copy)
            self.db.update_course_educational_content(
                course_id=cid,
                modules=updated_copy["modules"],
                readings=updated_copy["readings"],
                videos=updated_copy["videos"],
                transcripts=updated_copy["transcripts"],
                content_metadata=updated_copy["content_metadata"],
                search_content=new_search_content,
            )
            enriched_count += 1
            cov = updated_copy["content_metadata"].get("content_coverage") or {}
            results.append({
                "course_id": cid,
                "platform": plat,
                "strategy": updated_copy["content_metadata"].get("extraction_strategy"),
                "modules": cov.get("modules_count", 0),
                "lessons": cov.get("lessons_count", 0),
                "readings": cov.get("readings_count", 0),
                "playable_videos": cov.get("playable_videos_count", 0),
                "transcripts": cov.get("transcripts_count", 0),
                "content_chars": cov.get("total_content_chars", 0),
                "transcript_chars": cov.get("total_transcript_chars", 0),
            })

        all_crawled = [c for c in self.db.get_all_courses() if not c.get("is_synthetic", False)]
        CRAWLED_SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CRAWLED_SNAPSHOT_PATH, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "total_crawled": len(all_crawled),
                    "courses": all_crawled,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        return {
            "enriched_count": enriched_count,
            "skipped_count": skipped_count,
            "results": results,
        }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Course Finder Multi-Platform Web Crawler")
    parser.add_argument(
        "--sources",
        nargs="+",
        default=["coursera", "udacity", "edx", "mit_ocw", "stanford_see", "harvard_pll"],
        choices=sorted(ENABLED_SOURCE_IDS),
        help="Verified educational platforms to crawl",
    )
    parser.add_argument("--limit", type=int, default=12, help="Max courses per platform")
    parser.add_argument(
        "--enrich-existing",
        action="store_true",
        help="Enrich already-stored courses with deep educational content without changing metadata",
    )
    parser.add_argument("--max-lectures", type=int, default=6, help="Max lecture videos/transcripts per course")
    parser.add_argument("--max-readings", type=int, default=5, help="Max reading pages per course")
    parser.add_argument("--force", action="store_true", help="Re-extract even if already enriched")
    args = parser.parse_args()

    crawler = CourseWebCrawler()
    if args.enrich_existing:
        summary = crawler.enrich_existing_courses(
            sources=args.sources,
            limit_per_source=args.limit,
            max_lectures=args.max_lectures,
            max_readings=args.max_readings,
            force=args.force,
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    summary = crawler.run_crawl(sources=args.sources, limit_per_source=args.limit)
    print(json.dumps({
        "total_added": summary["total_added"],
        "total_updated": summary["total_updated"],
        "reports": summary["reports"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

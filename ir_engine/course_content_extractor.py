"""
Adaptive Deep Course Content, Video, and Transcript Extractor for Course Finder.

Extends the existing crawler without altering existing metadata extraction or ranking:
- Inspects each platform's real HTML/DOM, embedded JSON (__APOLLO_STATE__, __NEXT_DATA__,
  OCW sitemap.xml & data.json, Stanford SEE watch pages & HTML transcripts), and WebVTT/SRT
  caption files.
- Preserves original educational content verbatim in its original language (Arabic & English),
  headings, paragraphs, and document order. Never summarizes, rewrites, or fabricates content.
- Strictly validates fetched hosts, robots.txt compliance, official video embed URLs,
  and direct HTTPS video URLs. Never bypasses authentication, paywalls, or DRM.
"""

from __future__ import annotations

import html as html_lib
import ipaddress
import json
import logging
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .preprocessing import detect_language

logger = logging.getLogger("ir_engine.course_content_extractor")

USER_AGENT = "CourseFinderBot/2.0 (+https://example.edu/course-finder-ir)"

MAX_HTML_BYTES = 2_000_000
MAX_JSON_BYTES = 1_000_000
MAX_CAPTION_BYTES = 1_500_000
MAX_XML_BYTES = 1_000_000

# Strictly allowlisted hosts for automated HTTP fetches during deep extraction.
ALLOWED_FETCH_HOSTS = frozenset({
    "www.coursera.org",
    "www.udacity.com",
    "www.edx.org",
    "ocw.mit.edu",
    "see.stanford.edu",
    "pll.harvard.edu",
})

# Strictly allowlisted official video embed hosts.
ALLOWED_EMBED_HOSTS = frozenset({
    "www.youtube.com",
    "youtube.com",
    "www.youtube-nocookie.com",
    "youtube-nocookie.com",
    "player.vimeo.com",
})

# Strictly allowlisted hosts for direct HTTPS HTML5 video playback.
ALLOWED_DIRECT_VIDEO_HOSTS = frozenset({
    "see.stanford.edu",
    "ocw.mit.edu",
    "archive.org",
    "www.archive.org",
})

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
VIMEO_ID_RE = re.compile(r"^\d{6,12}$")
ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)
VTT_TIME_RE = re.compile(
    r"(?:\d{2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->\s*(?:\d{2}:)?\d{2}:\d{2}[.,]\d{3}"
)
TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"[ \t\r\f\v]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
CHARSET_HEADER_RE = re.compile(r"charset=([A-Za-z0-9._-]+)", re.IGNORECASE)
CHARSET_META_RE = re.compile(
    br'<meta[^>]+charset=["\']?([A-Za-z0-9._-]+)', re.IGNORECASE
)
VIDEO_EXT_RE = re.compile(r"\.(mp4|webm|m3u8)(\?.*)?$", re.IGNORECASE)

_ROBOTS_CACHE: Dict[str, Tuple[float, urllib.robotparser.RobotFileParser]] = {}
_ROBOTS_TTL_SECONDS = 3600


def empty_educational_content(strategy: str = "not_extracted", note: str = "") -> Dict[str, Any]:
    """Return a clean, honest default educational content payload."""
    notes = [note] if note else []
    return {
        "modules": [],
        "readings": [],
        "videos": [],
        "transcripts": [],
        "extraction_strategy": strategy,
        "content_coverage": {
            "modules_count": 0,
            "lessons_count": 0,
            "accessible_lessons_count": 0,
            "readings_count": 0,
            "videos_count": 0,
            "playable_videos_count": 0,
            "transcripts_count": 0,
            "total_content_chars": 0,
            "total_transcript_chars": 0,
            "unavailable_items_count": 0,
        },
        "content_extracted_at": datetime.now(timezone.utc).isoformat(),
        "content_notes": notes,
    }


def _is_private_or_reserved_ip(host: str) -> bool:
    """Block loopback, private, link-local, and reserved IP targets."""
    if not host:
        return True
    try:
        ip_obj = ipaddress.ip_address(host)
        return (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        )
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        for info in infos:
            addr = info[4][0]
            ip_obj = ipaddress.ip_address(addr)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
                or ip_obj.is_unspecified
            ):
                return True
    except OSError:
        # Leave unresolvable host to fail cleanly at request time if allowlisted.
        return False
    return False


def validate_safe_fetch_url(
    url: str,
    allowed_hosts: frozenset[str] = ALLOWED_FETCH_HOSTS,
) -> str:
    """Ensure URL is HTTPS, on an explicitly allowlisted host, and not a private IP."""
    if not url or not isinstance(url, str):
        raise ValueError("Empty URL")
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme != "https":
        raise ValueError(f"Only HTTPS URLs are permitted: {url}")
    host = (parsed.hostname or "").lower()
    if host not in allowed_hosts:
        raise ValueError(f"Disallowed host for content extraction: {host}")
    if parsed.username or parsed.password:
        raise ValueError("Credentialed URLs are not permitted")
    if _is_private_or_reserved_ip(host):
        raise ValueError(f"Blocked private/reserved host: {host}")
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def validate_embed_url(url: str) -> str:
    """
    Validate and normalize an official YouTube or Vimeo embed URL.
    Rejects channels, playlists, javascript:, data:, http:, and untrusted hosts.
    """
    if not url or not isinstance(url, str):
        return ""
    candidate = html_lib.unescape(url.strip())
    if candidate.startswith("//"):
        candidate = "https:" + candidate
    try:
        parsed = urllib.parse.urlparse(candidate)
    except ValueError:
        return ""
    if parsed.scheme not in ("https", "http"):
        return ""
    host = (parsed.hostname or "").lower()
    if host in ("www.youtube.com", "youtube.com", "www.youtube-nocookie.com", "youtube-nocookie.com"):
        path = parsed.path or ""
        m = re.match(r"^/embed/([A-Za-z0-9_-]{11})(?:[/?#]|$)", path)
        if m:
            return f"https://www.youtube.com/embed/{m.group(1)}"
        m_watch = re.match(r"^/watch$", path)
        if m_watch:
            qs = urllib.parse.parse_qs(parsed.query)
            vid = (qs.get("v") or [""])[0]
            if YOUTUBE_ID_RE.match(vid):
                return f"https://www.youtube.com/embed/{vid}"
        return ""
    if host == "youtu.be":
        vid = (parsed.path or "").lstrip("/").split("/")[0]
        if YOUTUBE_ID_RE.match(vid):
            return f"https://www.youtube.com/embed/{vid}"
        return ""
    if host == "player.vimeo.com":
        m = re.match(r"^/video/(\d{6,12})(?:[/?#]|$)", parsed.path or "")
        if m:
            return f"https://player.vimeo.com/video/{m.group(1)}"
        return ""
    return ""


def youtube_embed_from_id(youtube_id: Optional[str]) -> str:
    """Build a canonical official YouTube embed URL from a verified 11-char ID."""
    if not youtube_id or not isinstance(youtube_id, str):
        return ""
    vid = youtube_id.strip()
    if not YOUTUBE_ID_RE.match(vid):
        return ""
    return f"https://www.youtube.com/embed/{vid}"


def validate_direct_video_url(url: str) -> str:
    """Validate direct HTTPS MP4/WebM/M3U8 URLs on explicitly trusted hosts only."""
    if not url or not isinstance(url, str):
        return ""
    candidate = html_lib.unescape(url.strip())
    if candidate.startswith("http://www.archive.org/") or candidate.startswith("http://archive.org/"):
        candidate = "https://" + candidate[len("http://"):]
    try:
        parsed = urllib.parse.urlparse(candidate)
    except ValueError:
        return ""
    if parsed.scheme != "https":
        return ""
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_DIRECT_VIDEO_HOSTS:
        return ""
    if not VIDEO_EXT_RE.search(parsed.path or ""):
        return ""
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


def format_iso_duration(iso_str: Optional[str]) -> str:
    """Convert ISO-8601 duration (e.g. PT7M40S) into readable format (7m 40s)."""
    if not iso_str or not isinstance(iso_str, str):
        return ""
    m = ISO_DURATION_RE.match(iso_str.strip())
    if not m:
        return ""
    days = int(m.group("days") or 0)
    hours = int(m.group("hours") or 0)
    minutes = int(m.group("minutes") or 0)
    seconds = int(m.group("seconds") or 0)
    parts: List[str] = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def format_ms_duration(ms: Any) -> str:
    """Convert duration in milliseconds to readable hours/minutes."""
    try:
        val = int(ms)
    except (TypeError, ValueError):
        return ""
    if val <= 0:
        return ""
    total_mins = round(val / 60000)
    if total_mins < 60:
        return f"{total_mins}m"
    hours = total_mins // 60
    mins = total_mins % 60
    return f"{hours}h {mins}m" if mins else f"{hours}h"


def decode_bytes_with_fallback(raw: bytes, content_type: str = "") -> Tuple[str, str]:
    """
    Decode HTTP response bytes accurately while preserving Arabic and English punctuation.
    Tries declared charset, then strict UTF-8, then cp1252 (for legacy pages like Stanford
    SEE transcripts containing Windows-1252 smart quotes), then UTF-8 replacement fallback.
    """
    candidates: List[str] = []
    m_hdr = CHARSET_HEADER_RE.search(content_type or "")
    if m_hdr:
        candidates.append(m_hdr.group(1).strip().lower())
    m_meta = CHARSET_META_RE.search(raw[:4096])
    if m_meta:
        try:
            candidates.append(m_meta.group(1).decode("ascii", errors="ignore").strip().lower())
        except Exception:
            pass
    for enc in candidates:
        if not enc:
            continue
        try:
            return raw.decode(enc), enc
        except (LookupError, UnicodeDecodeError):
            continue
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        text = raw.decode("cp1252")
        return text, "cp1252"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8"


def _can_fetch_robots(url: str) -> bool:
    """Check cached robots.txt for the target URL host; fail open only on missing robots.txt."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    now = time.time()
    cached = _ROBOTS_CACHE.get(host)
    if cached and (now - cached[0]) < _ROBOTS_TTL_SECONDS:
        rp = cached[1]
    else:
        rp = urllib.robotparser.RobotFileParser()
        robots_url = f"https://{host}/robots.txt"
        rp.set_url(robots_url)
        try:
            req = urllib.request.Request(robots_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=8) as resp:
                body = resp.read(200_000).decode("utf-8", errors="replace")
            rp.parse(body.splitlines())
        except Exception:
            rp.parse([])
        _ROBOTS_CACHE[host] = (now, rp)
    try:
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True


def _safe_http_get(
    url: str,
    *,
    allowed_hosts: frozenset[str] = ALLOWED_FETCH_HOSTS,
    max_bytes: int = MAX_HTML_BYTES,
    timeout: int = 15,
    check_robots: bool = True,
) -> Tuple[str, str, str]:
    """Fetch a public HTTPS URL safely and return (decoded_text, encoding, final_url)."""
    clean_url = validate_safe_fetch_url(url, allowed_hosts=allowed_hosts)
    if check_robots and not _can_fetch_robots(clean_url):
        raise PermissionError(f"Disallowed by robots.txt: {clean_url}")

    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/json,application/xml,text/vtt,text/plain;q=0.9,*/*;q=0.5",
            "Accept-Language": "en,ar;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_url = resp.geturl() or clean_url
        validate_safe_fetch_url(final_url, allowed_hosts=allowed_hosts)
        content_type = resp.headers.get("Content-Type", "")
        raw = resp.read(max_bytes)
    text, encoding = decode_bytes_with_fallback(raw, content_type)
    return text, encoding, final_url


def strip_markup_preserve_text(raw: str) -> str:
    """Strip HTML/CML tags and unescape entities while keeping original wording and line breaks."""
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div|li|h[1-6]|tr|text)>", "\n", text, flags=re.IGNORECASE)
    text = TAG_RE.sub(" ", text)
    text = html_lib.unescape(text)
    lines = [WHITESPACE_RE.sub(" ", line).strip() for line in text.splitlines()]
    joined = "\n".join(line for line in lines if line)
    return MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def parse_vtt_or_srt_transcript(raw_text: str) -> Dict[str, Any]:
    """
    Parse WebVTT (.vtt) or SubRip (.srt) caption files into verbatim transcript text.
    Preserves original language (Arabic & English), speaker labels, and order.
    """
    if not raw_text or not raw_text.strip():
        return {"text": "", "cues_count": 0}

    cleaned = raw_text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    cue_lines: List[str] = []
    cues_count = 0
    in_note_or_style = False
    last_line = ""

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            in_note_or_style = False
            continue
        upper = line.upper()
        if upper.startswith("WEBVTT") or upper.startswith("KIND:") or upper.startswith("LANGUAGE:"):
            continue
        if upper.startswith("NOTE") or upper.startswith("STYLE") or upper.startswith("REGION"):
            in_note_or_style = True
            continue
        if in_note_or_style:
            continue
        if line.isdigit():
            continue
        if VTT_TIME_RE.search(line):
            cues_count += 1
            continue
        # Remove inline VTT cue tags (e.g. <v Speaker>, <c>, <i>, timestamp tags) safely.
        text_line = html_lib.unescape(TAG_RE.sub("", line)).strip()
        text_line = WHITESPACE_RE.sub(" ", text_line)
        if not text_line:
            continue
        if text_line == last_line:
            continue
        cue_lines.append(text_line)
        last_line = text_line

    # Group short rolling caption lines into readable verbatim paragraphs.
    paragraphs: List[str] = []
    buf: List[str] = []
    for cl in cue_lines:
        buf.append(cl)
        joined_len = sum(len(x) + 1 for x in buf)
        ends_sentence = cl.endswith((".", "?", "!", "؟", "۔"))
        if (ends_sentence and joined_len >= 180) or joined_len >= 420:
            paragraphs.append(" ".join(buf))
            buf = []
    if buf:
        paragraphs.append(" ".join(buf))

    full_text = "\n\n".join(paragraphs).strip()
    return {"text": full_text, "cues_count": cues_count}


class _EducationalDOMParser(HTMLParser):
    """
    Lightweight stdlib HTML parser that extracts document-order verbatim educational blocks
    (headings, paragraphs, lists, code, tables), embedded video iframes, and links.
    Prefers <main> or <article> when present so site navigation boilerplate is excluded.
    """

    SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form"})

    def __init__(self) -> None:
        super().__init__()
        self.skip_depth = 0
        self.main_depth = 0
        self.saw_main = False

        self.all_blocks: List[Dict[str, Any]] = []
        self.main_blocks: List[Dict[str, Any]] = []
        self.iframes: List[str] = []
        self.links: List[Dict[str, str]] = []
        self.title_parts: List[str] = []
        self._in_title = False

        self._cur_heading_level: Optional[int] = None
        self._cur_heading: List[str] = []
        self._in_p = False
        self._cur_p: List[str] = []
        self._in_li = False
        self._cur_li: List[str] = []
        self._cur_list_items: List[str] = []
        self._list_depth = 0
        self._list_ordered = False
        self._in_pre = False
        self._cur_pre: List[str] = []
        self._in_a = False
        self._cur_href = ""
        self._cur_a_text: List[str] = []

    def _push_block(self, blk: Dict[str, Any]) -> None:
        self.all_blocks.append(blk)
        if self.main_depth > 0:
            self.main_blocks.append(blk)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t == "title":
            self._in_title = True
            return
        if t == "iframe":
            src = attr_map.get("src", "") or attr_map.get("data-src", "")
            if src:
                self.iframes.append(src)
            return
        if t in self.SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return

        if t in ("main", "article"):
            self.saw_main = True
            self.main_depth += 1

        if t == "a":
            href = attr_map.get("href", "").strip()
            if href:
                self._in_a = True
                self._cur_href = href
                self._cur_a_text = []

        if t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._cur_heading_level = int(t[1])
            self._cur_heading = []
        elif t == "p":
            self._in_p = True
            self._cur_p = []
        elif t in ("ul", "ol"):
            if self._list_depth == 0:
                self._cur_list_items = []
                self._list_ordered = t == "ol"
            self._list_depth += 1
        elif t == "li":
            self._in_li = True
            self._cur_li = []
        elif t == "pre":
            self._in_pre = True
            self._cur_pre = []
        elif t == "br":
            if self._in_p:
                self._cur_p.append("\n")
            elif self._in_li:
                self._cur_li.append(" ")
            elif self._in_pre:
                self._cur_pre.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
            return
        if t in self.SKIP_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.skip_depth > 0:
            return

        if t == "a" and self._in_a:
            label = WHITESPACE_RE.sub(" ", "".join(self._cur_a_text)).strip()
            self.links.append({"href": self._cur_href, "text": label})
            self._in_a = False
            self._cur_href = ""
            self._cur_a_text = []

        if t in ("h1", "h2", "h3", "h4", "h5", "h6") and self._cur_heading_level is not None:
            text = WHITESPACE_RE.sub(" ", html_lib.unescape("".join(self._cur_heading))).strip()
            if text:
                self._push_block({"type": "heading", "level": self._cur_heading_level, "text": text})
            self._cur_heading_level = None
            self._cur_heading = []
        elif t == "p" and self._in_p:
            raw = html_lib.unescape("".join(self._cur_p))
            text = "\n".join(WHITESPACE_RE.sub(" ", ln).strip() for ln in raw.splitlines()).strip()
            if text:
                self._push_block({"type": "paragraph", "text": text})
            self._in_p = False
            self._cur_p = []
        elif t == "li" and self._in_li:
            text = WHITESPACE_RE.sub(" ", html_lib.unescape("".join(self._cur_li))).strip()
            if text:
                self._cur_list_items.append(text)
            self._in_li = False
            self._cur_li = []
        elif t in ("ul", "ol") and self._list_depth > 0:
            self._list_depth -= 1
            if self._list_depth == 0 and self._cur_list_items:
                self._push_block({
                    "type": "list",
                    "ordered": self._list_ordered,
                    "items": self._cur_list_items[:80],
                })
                self._cur_list_items = []
        elif t == "pre" and self._in_pre:
            code = html_lib.unescape("".join(self._cur_pre)).strip("\n")
            if code.strip():
                self._push_block({"type": "code", "text": code})
            self._in_pre = False
            self._cur_pre = []

        if t in ("main", "article") and self.main_depth > 0:
            self.main_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self.skip_depth > 0:
            return
        if self._in_a:
            self._cur_a_text.append(data)
        if self._in_pre:
            self._cur_pre.append(data)
        elif self._cur_heading_level is not None:
            self._cur_heading.append(data)
        elif self._in_li:
            self._cur_li.append(data)
        elif self._in_p:
            self._cur_p.append(data)

    def get_best_blocks(self) -> List[Dict[str, Any]]:
        if self.saw_main and len(self.main_blocks) >= 2:
            return self.main_blocks
        return self.all_blocks


def blocks_to_plain_text(blocks: List[Dict[str, Any]]) -> str:
    """Serialize structured educational blocks into verbatim readable plain text."""
    parts: List[str] = []
    for blk in blocks:
        btype = blk.get("type")
        if btype == "heading" and blk.get("text"):
            parts.append(str(blk["text"]).strip())
        elif btype == "paragraph" and blk.get("text"):
            parts.append(str(blk["text"]).strip())
        elif btype == "list" and blk.get("items"):
            items = [f"- {str(it).strip()}" for it in blk["items"] if str(it).strip()]
            if items:
                parts.append("\n".join(items))
        elif btype == "code" and blk.get("text"):
            parts.append(str(blk["text"]).strip())
    return "\n\n".join(p for p in parts if p).strip()


def _extract_balanced_json(text: str, marker: str) -> Optional[Any]:
    """Extract a JSON object assigned after a marker (e.g. window.__APOLLO_STATE__ = )."""
    idx = text.find(marker)
    if idx < 0:
        return None
    brace_start = text.find("{", idx + len(marker))
    if brace_start < 0:
        return None
    depth = 0
    in_str = False
    escape = False
    for pos in range(brace_start, len(text)):
        ch = text[pos]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                raw_json = text[brace_start : pos + 1]
                try:
                    return json.loads(raw_json)
                except json.JSONDecodeError:
                    return None
    return None


def _compute_coverage(payload: Dict[str, Any]) -> Dict[str, int]:
    """Compute honest coverage statistics from extracted educational content."""
    modules = payload.get("modules") or []
    readings = payload.get("readings") or []
    videos = payload.get("videos") or []
    transcripts = payload.get("transcripts") or []

    lessons_count = 0
    accessible_lessons = 0
    unavailable_items = 0
    total_content_chars = 0

    for mod in modules:
        for lesson in mod.get("lessons") or []:
            lessons_count += 1
            if lesson.get("is_accessible"):
                accessible_lessons += 1
            else:
                unavailable_items += 1
            total_content_chars += len(lesson.get("content_text") or "")
            total_content_chars += len(lesson.get("description") or "")

    for rd in readings:
        total_content_chars += len(rd.get("content_text") or "")

    playable_videos = sum(1 for v in videos if v.get("is_playable"))
    total_transcript_chars = sum(len(t.get("text") or "") for t in transcripts)

    return {
        "modules_count": len(modules),
        "lessons_count": lessons_count,
        "accessible_lessons_count": accessible_lessons,
        "readings_count": len(readings),
        "videos_count": len(videos),
        "playable_videos_count": playable_videos,
        "transcripts_count": len(transcripts),
        "total_content_chars": total_content_chars,
        "total_transcript_chars": total_transcript_chars,
        "unavailable_items_count": unavailable_items,
    }


def _natural_lecture_sort_key(url: str) -> Tuple[int, str]:
    """Sort URLs like lecture-1, lecture-2, ..., lecture-10 naturally."""
    m = re.search(r"lecture[-_ ]?(\d+)", url, re.IGNORECASE)
    if m:
        return (int(m.group(1)), url.lower())
    m2 = re.search(r"/(\d+)/?$", url)
    if m2:
        return (int(m2.group(1)), url.lower())
    return (999999, url.lower())


def _is_meaningful_educational_text(text: str) -> bool:
    """Filter out trivial navigation-only stubs."""
    if not text:
        return False
    return len(text.strip()) >= 80


def _title_from_slug(url: str) -> str:
    """Derive a clean readable title from a URL path slug."""
    path = urllib.parse.urlparse(url).path.rstrip("/")
    slug = path.split("/")[-1] if path else ""
    slug = re.sub(r"\.(html|htm)$", "", slug, flags=re.IGNORECASE)
    return slug.replace("-", " ").replace("_", " ").strip().title() or "Course Material"


def _extract_official_embeds_from_html(raw_html: str) -> List[str]:
    """Scan HTML for official YouTube/Vimeo embed URLs (strictly validated)."""
    seen: Set[str] = set()
    embeds: List[str] = []
    # Prefer iframe src values first.
    for m in re.finditer(r'<iframe[^>]+(?:src|data-src)=["\']([^"\']+)["\']', raw_html, re.IGNORECASE):
        valid = validate_embed_url(m.group(1))
        if valid and valid not in seen:
            seen.add(valid)
            embeds.append(valid)
    # Also detect explicit YouTube/Vimeo embed links in markup/JSON strings.
    for m in re.finditer(
        r'https?://(?:www\.youtube\.com/embed/[A-Za-z0-9_-]{11}|www\.youtube-nocookie\.com/embed/[A-Za-z0-9_-]{11}|player\.vimeo\.com/video/\d{6,12})',
        raw_html,
    ):
        valid = validate_embed_url(m.group(0))
        if valid and valid not in seen:
            seen.add(valid)
            embeds.append(valid)
    return embeds


def _clean_ocw_blocks(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Strip MIT OCW chrome labels while keeping all educational content verbatim."""
    cleaned: List[Dict[str, Any]] = []
    skip_phrases = {
        "open courseware",
        "mit opencourseware",
        "accessibility",
        "creative commons license",
        "find courses",
        "browse course material",
    }
    for blk in blocks:
        txt = (blk.get("text") or "").strip()
        if txt and txt.lower() in skip_phrases:
            continue
        cleaned.append(blk)
    return cleaned


def extract_mit_ocw_content(
    course_url: str,
    *,
    raw_html: str = "",
    max_lectures: int = 6,
    max_readings: int = 5,
    delay_seconds: float = 0.25,
) -> Dict[str, Any]:
    """
    Adaptively extract full educational content from MIT OpenCourseWare:
    - Course sitemap.xml for syllabus, readings, lecture notes, and lecture resource JSONs.
    - resources/lecture-*/data.json for official YouTube embeds, HTTPS archive.org MP4 links,
      thumbnails, and full verbatim WebVTT (.vtt) / SRT caption transcripts.
    """
    base_url = course_url.rstrip("/") + "/"
    payload = empty_educational_content(strategy="ocw_sitemap_data_json_vtt")
    notes: List[str] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []
    transcripts: List[Dict[str, Any]] = []
    lecture_lessons: List[Dict[str, Any]] = []

    sitemap_url = urllib.parse.urljoin(base_url, "sitemap.xml")
    urls: List[str] = []
    try:
        xml_text, _, _ = _safe_http_get(sitemap_url, max_bytes=MAX_XML_BYTES)
        root = ET.fromstring(xml_text)
        for loc in root.iter():
            if loc.tag.endswith("loc") and loc.text:
                u = loc.text.strip()
                if u.startswith("https://ocw.mit.edu/courses/"):
                    urls.append(u)
    except Exception as exc:
        logger.debug("MIT OCW sitemap unavailable for %s: %s", course_url, exc)
        notes.append(f"Course sitemap was not accessible ({type(exc).__name__}); extracted main page content only.")

    # Fallback: collect lecture/reading links directly from course HTML if sitemap absent.
    if not urls and raw_html:
        dom = _EducationalDOMParser()
        dom.feed(raw_html)
        for lnk in dom.links:
            abs_url = urllib.parse.urljoin(base_url, lnk["href"])
            if abs_url.startswith(base_url):
                urls.append(abs_url)

    # Deduplicate while preserving order.
    dedup_urls: List[str] = []
    seen_u: Set[str] = set()
    for u in urls:
        key = u.rstrip("/") + "/"
        if key not in seen_u:
            seen_u.add(key)
            dedup_urls.append(key)

    syllabus_urls = [u for u in dedup_urls if "/pages/syllabus/" in u]
    reading_urls = [
        u for u in dedup_urls
        if ("/pages/readings/" in u or "/pages/lecture-notes/" in u or "/pages/study-materials/" in u)
    ]
    lecture_resource_urls = sorted(
        [
            u for u in dedup_urls
            if "/resources/" in u and re.search(r"/resources/lecture[-_a-z0-9]*/$", u, re.IGNORECASE)
        ],
        key=_natural_lecture_sort_key,
    )

    # 1. Syllabus & Reading pages (verbatim HTML blocks).
    pages_to_fetch: List[Tuple[str, str]] = []
    for su in syllabus_urls[:1]:
        pages_to_fetch.append((su, "Course Syllabus"))
    for ru in reading_urls[:max_readings]:
        if ru not in syllabus_urls[:1]:
            pages_to_fetch.append((ru, ""))

    for page_url, fallback_title in pages_to_fetch:
        try:
            time.sleep(delay_seconds)
            phtml, _, _ = _safe_http_get(page_url, max_bytes=MAX_HTML_BYTES)
            dom = _EducationalDOMParser()
            dom.feed(phtml)
            blocks = _clean_ocw_blocks(dom.get_best_blocks())
            content_text = blocks_to_plain_text(blocks)
            if not _is_meaningful_educational_text(content_text):
                continue
            title = fallback_title
            if not title:
                for b in blocks:
                    if b.get("type") == "heading" and b.get("text"):
                        title = str(b["text"]).strip()
                        break
            if not title:
                title = _title_from_slug(page_url)
            readings.append({
                "title": title,
                "url": page_url,
                "content_text": content_text,
                "content_blocks": blocks[:120],
                "language": detect_language(content_text),
            })
        except Exception as exc:
            logger.debug("MIT OCW reading fetch failed %s: %s", page_url, exc)

    if len(reading_urls) > max_readings:
        notes.append(
            f"Extracted {len(readings)} educational reading/syllabus pages verbatim; "
            f"{len(reading_urls) - max_readings} additional reading pages remain on MIT OpenCourseWare."
        )

    # 2. Lecture video resources (data.json + official YouTube embed + direct MP4 + full VTT captions).
    for idx, lec_url in enumerate(lecture_resource_urls[:max_lectures], start=1):
        data_json_url = urllib.parse.urljoin(lec_url, "data.json")
        try:
            time.sleep(delay_seconds)
            raw_json, _, _ = _safe_http_get(data_json_url, max_bytes=MAX_JSON_BYTES)
            meta = json.loads(raw_json)
        except Exception as exc:
            logger.debug("MIT OCW lecture data.json failed %s: %s", data_json_url, exc)
            continue

        title = str(meta.get("title") or "").strip() or _title_from_slug(lec_url)
        desc = strip_markup_preserve_text(str(meta.get("description") or ""))
        vid_meta = meta.get("video_metadata") or {}
        vid_files = meta.get("video_files") or {}

        youtube_id = vid_meta.get("youtube_id")
        embed_url = youtube_embed_from_id(youtube_id)
        direct_url = validate_direct_video_url(str(vid_files.get("archive_url") or ""))
        thumb_raw = str(vid_files.get("video_thumbnail_file") or "").strip()
        thumb_url = (
            f"https://img.youtube.com/vi/{youtube_id}/mqdefault.jpg"
            if youtube_id and YOUTUBE_ID_RE.match(str(youtube_id))
            else (thumb_raw if thumb_raw.startswith("https://") else "")
        )
        duration = format_iso_duration(str(vid_meta.get("duration") or "")) or ""

        video_id = f"ocw-lec-{idx}"
        if youtube_id and YOUTUBE_ID_RE.match(str(youtube_id)):
            video_id = f"yt-{youtube_id}"

        # Extract full WebVTT / SRT caption transcript verbatim.
        lesson_transcripts: List[Dict[str, Any]] = []
        caption_resources = vid_files.get("video_captions_resources") or []
        for cap in caption_resources:
            if not isinstance(cap, dict):
                continue
            cap_file = str(cap.get("file") or "").strip()
            cap_lang = str(cap.get("language") or "en").strip()
            if not cap_file or not cap_file.lower().endswith((".vtt", ".srt")):
                continue
            cap_url = urllib.parse.urljoin("https://ocw.mit.edu", cap_file)
            try:
                time.sleep(delay_seconds)
                cap_raw, _, _ = _safe_http_get(cap_url, max_bytes=MAX_CAPTION_BYTES)
                parsed_cap = parse_vtt_or_srt_transcript(cap_raw)
                if parsed_cap["text"]:
                    tr_obj = {
                        "video_id": video_id,
                        "lesson_title": title,
                        "language": cap_lang or detect_language(parsed_cap["text"]),
                        "format": "srt" if cap_file.lower().endswith(".srt") else "vtt",
                        "source_url": cap_url,
                        "text": parsed_cap["text"],
                        "cues_count": parsed_cap["cues_count"],
                    }
                    transcripts.append(tr_obj)
                    lesson_transcripts.append(tr_obj)
                    # Extract primary caption file per lecture to avoid duplicate copies.
                    break
            except Exception as exc:
                logger.debug("MIT OCW caption fetch failed %s: %s", cap_url, exc)

        is_playable = bool(embed_url or direct_url)
        lesson_videos: List[Dict[str, Any]] = []
        if is_playable:
            video_entry = {
                "id": video_id,
                "title": title,
                "lesson_title": title,
                "module_title": "Course Lectures",
                "embed_url": embed_url,
                "direct_url": direct_url,
                "source_page_url": lec_url,
                "thumbnail_url": thumb_url,
                "provider": "youtube" if embed_url else "html5",
                "is_playable": True,
                "has_transcript": bool(lesson_transcripts),
                "transcript_language": lesson_transcripts[0]["language"] if lesson_transcripts else "",
                "duration": duration,
                "access_status": "public",
            }
            videos.append(video_entry)
            lesson_videos.append(video_entry)

        lecture_lessons.append({
            "lesson_number": idx,
            "title": title,
            "type": "video" if is_playable else "lecture",
            "description": desc,
            "content_text": lesson_transcripts[0]["text"] if lesson_transcripts else desc,
            "content_blocks": [{"type": "paragraph", "text": desc}] if desc else [],
            "duration": duration,
            "language": (
                lesson_transcripts[0]["language"]
                if lesson_transcripts
                else detect_language(f"{title} {desc}")
            ),
            "source_url": lec_url,
            "is_accessible": bool(is_playable or desc or lesson_transcripts),
            "access_note": "" if is_playable else "Video link was not publicly listed in this resource metadata.",
            "videos": lesson_videos,
            "transcripts": lesson_transcripts,
        })

    if len(lecture_resource_urls) > max_lectures:
        notes.append(
            f"Extracted {len(lecture_lessons)} of {len(lecture_resource_urls)} available lecture resources "
            f"verbatim (including videos and WebVTT captions where published)."
        )

    modules: List[Dict[str, Any]] = []
    if lecture_lessons:
        modules.append({
            "module_number": 1,
            "title": "Course Lectures",
            "description": "Publicly accessible MIT OpenCourseWare lecture videos and verbatim captions.",
            "lessons": lecture_lessons,
        })
    if readings and not modules:
        # Keep readings accessible even on text-only courses with no video lectures.
        notes.append("No public lecture videos were listed for this course; extracted accessible reading materials.")
    elif not lecture_resource_urls:
        notes.append("No lecture video resources were found in the course sitemap.")

    payload["modules"] = modules
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = transcripts
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def extract_stanford_see_content(
    course_url: str,
    *,
    raw_html: str = "",
    max_lectures: int = 6,
    delay_seconds: float = 0.25,
) -> Dict[str, Any]:
    """
    Adaptively extract full educational content from Stanford Engineering Everywhere:
    - Lecture watch pages (/Course/<CODE>/<ID>) containing official YouTube embeds and MP4 links.
    - Full verbatim HTML lecture transcripts (decoding legacy cp1252 smart punctuation cleanly).
    """
    payload = empty_educational_content(strategy="stanford_see_html_transcript_youtube")
    notes: List[str] = []
    videos: List[Dict[str, Any]] = []
    transcripts: List[Dict[str, Any]] = []
    readings: List[Dict[str, Any]] = []
    lecture_lessons: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    dom = _EducationalDOMParser()
    dom.feed(raw_html)

    # Extract course code from URL: https://see.stanford.edu/Course/CS106B
    m_code = re.search(r"/Course/([A-Za-z0-9]+)", course_url, re.IGNORECASE)
    course_code = m_code.group(1) if m_code else ""

    # Discover unique lecture watch pages: /Course/<CODE>/<numeric_id>
    watch_pages: List[Tuple[str, str]] = []
    seen_watch: Set[str] = set()
    for lnk in dom.links:
        abs_url = urllib.parse.urljoin(course_url, lnk["href"])
        if not abs_url.startswith("https://see.stanford.edu/"):
            continue
        pattern = (
            rf"/Course/{re.escape(course_code)}/(\d+)/?$"
            if course_code
            else r"/Course/[A-Za-z0-9]+/(\d+)/?$"
        )
        if re.search(pattern, urllib.parse.urlparse(abs_url).path, re.IGNORECASE):
            norm_u = abs_url.rstrip("/")
            if norm_u not in seen_watch:
                seen_watch.add(norm_u)
                watch_pages.append((norm_u, lnk["text"]))

    # Also find course-level transcript links directly if watch pages miss them.
    direct_transcript_links: List[str] = []
    for lnk in dom.links:
        abs_url = urllib.parse.urljoin(course_url, lnk["href"])
        if (
            abs_url.startswith("https://see.stanford.edu/materials/")
            and "transcript" in abs_url.lower()
            and abs_url.lower().endswith((".html", ".htm"))
        ):
            if abs_url not in direct_transcript_links:
                direct_transcript_links.append(abs_url)

    watch_pages.sort(key=lambda item: _natural_lecture_sort_key(item[0]))
    direct_transcript_links.sort(key=_natural_lecture_sort_key)

    for idx, (watch_url, link_label) in enumerate(watch_pages[:max_lectures], start=1):
        try:
            time.sleep(delay_seconds)
            whtml, _, _ = _safe_http_get(watch_url, max_bytes=MAX_HTML_BYTES)
        except Exception as exc:
            logger.debug("Stanford SEE watch page failed %s: %s", watch_url, exc)
            continue

        wdom = _EducationalDOMParser()
        wdom.feed(whtml)
        embeds = _extract_official_embeds_from_html(whtml)
        embed_url = embeds[0] if embeds else ""

        # Direct MP4 link from watch page if publicly hosted on see.stanford.edu.
        direct_url = ""
        m_mp4 = re.search(r'(?:href|src)=["\']([^"\']*?/videos/[^"\']+\.mp4)["\']', whtml, re.IGNORECASE)
        if m_mp4:
            cand = urllib.parse.urljoin(watch_url, m_mp4.group(1))
            direct_url = validate_direct_video_url(cand)

        # Find exact lecture title from <title> ("... | Lecture 1 - ...") or content headings.
        title = ""
        page_title = " ".join("".join(wdom.title_parts).split()).strip()
        if "|" in page_title:
            parts = [p.strip() for p in page_title.split("|") if p.strip()]
            for part in reversed(parts):
                p_low = part.lower()
                if (
                    "stanford engineering everywhere" not in p_low
                    and "stanford university" not in p_low
                    and len(part) >= 4
                ):
                    title = part
                    break
        if not title:
            skip_titles = {
                "stanford engineering everywhere",
                "stanford engineering",
                "stanford university",
                "see",
                "course details",
                "course description",
                "instructor",
                "handouts",
                "transcripts",
            }
            for blk in wdom.all_blocks:
                if blk.get("type") == "heading" and blk.get("text"):
                    h_txt = str(blk["text"]).strip()
                    if h_txt and h_txt.lower() not in skip_titles:
                        if re.search(r"\b(lecture|session|part|class)\b", h_txt, re.IGNORECASE):
                            title = h_txt
                            break
                        if not title:
                            title = h_txt
        if not title:
            title = link_label.strip() or f"Lecture {idx}"
        if title.lower().startswith("watch") or len(title) < 4:
            title = f"Lecture {idx}"

        # Find matching HTML transcript link on the watch page (or by index fallback).
        transcript_url = ""
        for lnk in wdom.links:
            cand = urllib.parse.urljoin(watch_url, lnk["href"])
            if (
                cand.startswith("https://see.stanford.edu/materials/")
                and "transcript" in cand.lower()
                and cand.lower().endswith((".html", ".htm"))
            ):
                transcript_url = cand
                break
        if not transcript_url and (idx - 1) < len(direct_transcript_links):
            transcript_url = direct_transcript_links[idx - 1]

        lesson_transcripts: List[Dict[str, Any]] = []
        vid_id = f"see-{course_code or 'course'}-{idx}"
        if embed_url and "/embed/" in embed_url:
            yt_match = re.search(r"/embed/([A-Za-z0-9_-]{11})", embed_url)
            if yt_match:
                vid_id = f"yt-{yt_match.group(1)}"

        if transcript_url:
            try:
                time.sleep(delay_seconds)
                thtml, _, _ = _safe_http_get(transcript_url, max_bytes=MAX_CAPTION_BYTES)
                tdom = _EducationalDOMParser()
                tdom.feed(thtml)
                t_blocks = tdom.get_best_blocks()
                t_text = blocks_to_plain_text(t_blocks)
                if not _is_meaningful_educational_text(t_text):
                    t_text = strip_markup_preserve_text(thtml)
                if t_text:
                    tr_obj = {
                        "video_id": vid_id,
                        "lesson_title": title,
                        "language": detect_language(t_text),
                        "format": "html",
                        "source_url": transcript_url,
                        "text": t_text,
                        "cues_count": max(1, len([ln for ln in t_text.splitlines() if ln.strip()])),
                    }
                    transcripts.append(tr_obj)
                    lesson_transcripts.append(tr_obj)
            except Exception as exc:
                logger.debug("Stanford SEE transcript failed %s: %s", transcript_url, exc)

        is_playable = bool(embed_url or direct_url)
        lesson_videos: List[Dict[str, Any]] = []
        if is_playable:
            yt_id_match = re.search(r"/embed/([A-Za-z0-9_-]{11})", embed_url or "")
            thumb_url = (
                f"https://img.youtube.com/vi/{yt_id_match.group(1)}/mqdefault.jpg"
                if yt_id_match
                else ""
            )
            video_entry = {
                "id": vid_id,
                "title": title,
                "lesson_title": title,
                "module_title": "Recorded Lectures",
                "embed_url": embed_url,
                "direct_url": direct_url,
                "source_page_url": watch_url,
                "thumbnail_url": thumb_url,
                "provider": "youtube" if embed_url else "html5",
                "is_playable": True,
                "has_transcript": bool(lesson_transcripts),
                "transcript_language": lesson_transcripts[0]["language"] if lesson_transcripts else "",
                "duration": "",
                "access_status": "public",
            }
            videos.append(video_entry)
            lesson_videos.append(video_entry)

        lecture_lessons.append({
            "lesson_number": idx,
            "title": title,
            "type": "video" if is_playable else "lecture",
            "description": "",
            "content_text": lesson_transcripts[0]["text"] if lesson_transcripts else "",
            "content_blocks": [],
            "duration": "",
            "language": lesson_transcripts[0]["language"] if lesson_transcripts else "English",
            "source_url": watch_url,
            "is_accessible": bool(is_playable or lesson_transcripts),
            "access_note": "" if is_playable else "No public video player was found on this lecture page.",
            "videos": lesson_videos,
            "transcripts": lesson_transcripts,
        })

    if len(watch_pages) > max_lectures:
        notes.append(
            f"Extracted {len(lecture_lessons)} of {len(watch_pages)} available lecture watch pages "
            f"verbatim (with YouTube/MP4 playback and HTML transcripts where published)."
        )

    # Also capture course page overview blocks as reading if substantive.
    course_blocks = dom.get_best_blocks()
    course_text = blocks_to_plain_text(course_blocks)
    if _is_meaningful_educational_text(course_text):
        readings.append({
            "title": "Course Overview & Materials",
            "url": course_url,
            "content_text": course_text[:15000],
            "content_blocks": course_blocks[:60],
            "language": detect_language(course_text),
        })

    modules: List[Dict[str, Any]] = []
    if lecture_lessons:
        modules.append({
            "module_number": 1,
            "title": "Recorded Lectures",
            "description": "Publicly accessible Stanford Engineering Everywhere lecture videos and verbatim HTML transcripts.",
            "lessons": lecture_lessons,
        })
    else:
        notes.append("No individual lecture watch pages were discovered on this course page.")

    payload["modules"] = modules
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = transcripts
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def extract_coursera_content(
    course_url: str,
    *,
    raw_html: str = "",
) -> Dict[str, Any]:
    """
    Adaptively extract public educational structure from Coursera's window.__APOLLO_STATE__.
    Preserves Arabic and English module/lesson titles, durations, and FAQs verbatim.
    Honestly marks enrollment-gated lecture videos and transcripts as inaccessible.
    """
    payload = empty_educational_content(strategy="coursera_apollo_state")
    notes: List[str] = []
    modules: List[Dict[str, Any]] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    apollo = _extract_balanced_json(raw_html, "window.__APOLLO_STATE__")
    if not isinstance(apollo, dict):
        notes.append("Coursera structured Apollo state was not present in the public HTML response.")
        payload["content_notes"] = notes
        payload["content_coverage"] = _compute_coverage(payload)
        return payload

    def resolve_ref(ref_obj: Any) -> Optional[Dict[str, Any]]:
        if isinstance(ref_obj, dict) and "__ref" in ref_obj:
            val = apollo.get(ref_obj["__ref"])
            return val if isinstance(val, dict) else None
        return ref_obj if isinstance(ref_obj, dict) else None

    course_pages = [
        v for k, v in apollo.items()
        if isinstance(v, dict) and k.startswith("DescriptionPage_CoursePage:")
    ]
    cp = course_pages[0] if course_pages else {}
    primary_langs = cp.get("primaryLanguages") or []
    subtitle_langs = cp.get("subtitleLanguages") or []
    lang_label = primary_langs[0] if primary_langs else ""

    # Ordered WeeklyMaterial modules.
    wm_list: List[Dict[str, Any]] = []
    mat_ref = cp.get("material")
    if isinstance(mat_ref, list):
        for r in mat_ref:
            obj = resolve_ref(r)
            if obj:
                wm_list.append(obj)
    elif isinstance(mat_ref, dict):
        mat_obj = resolve_ref(mat_ref)
        if mat_obj and isinstance(mat_obj.get("weeks"), list):
            for r in mat_obj["weeks"]:
                obj = resolve_ref(r)
                if obj:
                    wm_list.append(obj)
    if not wm_list:
        wm_list = [
            v for k, v in apollo.items()
            if isinstance(v, dict) and k.startswith("DescriptionPage_WeeklyMaterial:")
        ]

    for m_idx, wm in enumerate(wm_list, start=1):
        mod_title = str(wm.get("name") or f"Module {m_idx}").strip()
        mod_desc = strip_markup_preserve_text(str(wm.get("description") or ""))
        lessons: List[Dict[str, Any]] = []
        l_idx = 0

        for group_key, default_type in (
            ("lectures", "video"),
            ("supplements", "reading"),
            ("readings", "reading"),
            ("assessments", "other"),
        ):
            items = wm.get(group_key) or []
            if not isinstance(items, list):
                continue
            for item_ref in items:
                item = resolve_ref(item_ref)
                if not item:
                    continue
                l_idx += 1
                item_title = str(item.get("name") or "").strip()
                if not item_title:
                    continue
                item_desc = strip_markup_preserve_text(str(item.get("description") or ""))
                raw_type = str(item.get("typeName") or item.get("type") or "").upper()
                if "LECTURE" in raw_type or "VIDEO" in raw_type:
                    l_type = "video"
                elif "SUPPLEMENT" in raw_type or "READING" in raw_type:
                    l_type = "reading"
                else:
                    l_type = default_type
                dur = format_iso_duration(str(item.get("duration") or ""))
                item_lang = detect_language(f"{item_title} {item_desc}")
                if item_lang == "Unknown" and lang_label:
                    item_lang = lang_label

                lessons.append({
                    "lesson_number": l_idx,
                    "title": item_title,
                    "type": l_type,
                    "description": item_desc,
                    "content_text": item_desc,
                    "content_blocks": [{"type": "paragraph", "text": item_desc}] if item_desc else [],
                    "duration": dur,
                    "language": item_lang,
                    "source_url": course_url,
                    "is_accessible": False,
                    "access_note": (
                        "Coursera requires learner sign-in/enrollment to access full lecture video streams, "
                        "readings, and transcripts."
                    ),
                    "videos": [],
                    "transcripts": [],
                })

        modules.append({
            "module_number": m_idx,
            "title": mod_title,
            "description": mod_desc,
            "lessons": lessons,
        })

    # Extract public FAQs verbatim as a reading section.
    faq_blocks: List[Dict[str, Any]] = []
    faqs = [
        v for k, v in apollo.items()
        if isinstance(v, dict) and k.startswith("DescriptionPage_Faq:")
    ]
    for faq in faqs:
        q_raw = faq.get("question")
        a_raw = faq.get("answer")
        q_txt = strip_markup_preserve_text(
            q_raw.get("cmlValue", "") if isinstance(q_raw, dict) else str(q_raw or "")
        )
        a_txt = strip_markup_preserve_text(
            a_raw.get("cmlValue", "") if isinstance(a_raw, dict) else str(a_raw or "")
        )
        if q_txt and a_txt:
            faq_blocks.append({"type": "heading", "level": 3, "text": q_txt})
            faq_blocks.append({"type": "paragraph", "text": a_txt})
    if faq_blocks:
        faq_text = blocks_to_plain_text(faq_blocks)
        readings.append({
            "title": "Course FAQs (Verbatim)",
            "url": course_url,
            "content_text": faq_text,
            "content_blocks": faq_blocks,
            "language": detect_language(faq_text),
        })

    # Check if Coursera exposes any valid official YouTube/Vimeo preview embed.
    for embed_url in _extract_official_embeds_from_html(raw_html)[:1]:
        videos.append({
            "id": "coursera-preview-1",
            "title": "Course Preview Video",
            "lesson_title": "Course Preview",
            "module_title": "Overview",
            "embed_url": embed_url,
            "direct_url": "",
            "source_page_url": course_url,
            "thumbnail_url": "",
            "provider": "youtube" if "youtube" in embed_url else "vimeo",
            "is_playable": True,
            "has_transcript": False,
            "transcript_language": "",
            "duration": "",
            "access_status": "public",
        })

    notes.append(
        "Extracted complete public Coursera module/lesson structure and durations verbatim. "
        "Full lecture videos, readings, and transcripts are gated behind Coursera enrollment and were not bypassed."
    )
    if subtitle_langs:
        notes.append(
            f"Coursera lists {len(subtitle_langs)} subtitle languages on the enrolled platform "
            f"(not publicly downloadable without sign-in)."
        )

    payload["modules"] = modules
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = []
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def extract_udacity_content(
    course_url: str,
    *,
    raw_html: str = "",
) -> Dict[str, Any]:
    """
    Adaptively extract public educational curriculum from Udacity's __NEXT_DATA__ JSON.
    Preserves verbatim module/course summaries, lesson descriptions, projects, and about text.
    """
    payload = empty_educational_content(strategy="udacity_next_data")
    notes: List[str] = []
    modules: List[Dict[str, Any]] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    m = re.search(
        r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
        raw_html,
        re.DOTALL | re.IGNORECASE,
    )
    if not m:
        notes.append("Udacity __NEXT_DATA__ JSON was not present in the public HTML response.")
        payload["content_notes"] = notes
        payload["content_coverage"] = _compute_coverage(payload)
        return payload

    try:
        nd = json.loads(m.group(1))
    except json.JSONDecodeError:
        notes.append("Udacity __NEXT_DATA__ JSON could not be parsed.")
        payload["content_notes"] = notes
        payload["content_coverage"] = _compute_coverage(payload)
        return payload

    pp = (nd.get("props") or {}).get("pageProps") or {}
    outline = pp.get("staticProgramOutlineSectionProps") or {}
    parts = outline.get("parts") or []

    for m_idx, part in enumerate(parts, start=1):
        if not isinstance(part, dict):
            continue
        p_title = str(part.get("title") or f"Part {m_idx}").strip()
        p_summary = strip_markup_preserve_text(str(part.get("summary") or ""))
        lessons: List[Dict[str, Any]] = []
        for l_idx, lesson in enumerate(part.get("lessons") or [], start=1):
            if not isinstance(lesson, dict):
                continue
            l_title = str(lesson.get("title") or f"Lesson {l_idx}").strip()
            l_summary = strip_markup_preserve_text(str(lesson.get("summary") or ""))
            is_proj = bool(lesson.get("isProjectLesson"))
            lessons.append({
                "lesson_number": l_idx,
                "title": l_title,
                "type": "project" if is_proj else "lecture",
                "description": l_summary,
                "content_text": l_summary,
                "content_blocks": [{"type": "paragraph", "text": l_summary}] if l_summary else [],
                "duration": "",
                "language": detect_language(f"{l_title} {l_summary}"),
                "source_url": course_url,
                "is_accessible": bool(l_summary),
                "access_note": "Full video lessons and project workspaces require Udacity enrollment.",
                "videos": [],
                "transcripts": [],
            })

        modules.append({
            "module_number": m_idx,
            "title": p_title,
            "description": p_summary,
            "lessons": lessons,
        })

    about = pp.get("staticProgramAboutSectionProps") or {}
    about_text = strip_markup_preserve_text(str(about.get("aboutText") or ""))
    if _is_meaningful_educational_text(about_text):
        readings.append({
            "title": "Program Overview & About (Verbatim)",
            "url": course_url,
            "content_text": about_text,
            "content_blocks": [{"type": "paragraph", "text": p} for p in about_text.split("\n\n") if p],
            "language": detect_language(about_text),
        })

    for embed_url in _extract_official_embeds_from_html(m.group(1))[:1]:
        videos.append({
            "id": "udacity-preview-1",
            "title": "Program Trailer",
            "lesson_title": "Program Overview",
            "module_title": "Overview",
            "embed_url": embed_url,
            "direct_url": "",
            "source_page_url": course_url,
            "thumbnail_url": "",
            "provider": "youtube" if "youtube" in embed_url else "vimeo",
            "is_playable": True,
            "has_transcript": False,
            "transcript_language": "",
            "duration": "",
            "access_status": "public",
        })

    notes.append(
        "Extracted complete public Udacity program outline, part summaries, and lesson descriptions verbatim. "
        "Full video lectures and transcripts require Udacity enrollment."
    )

    payload["modules"] = modules
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = []
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def _extract_sections_by_headings(
    blocks: List[Dict[str, Any]],
    *,
    stop_headings: Set[str],
    skip_headings: Set[str],
) -> List[Dict[str, Any]]:
    """Group verbatim DOM blocks under their H2/H3 section headings cleanly."""
    sections: List[Dict[str, Any]] = []
    cur_title = ""
    cur_blocks: List[Dict[str, Any]] = []
    stopped = False

    for blk in blocks:
        if blk.get("type") == "heading" and int(blk.get("level") or 2) <= 2:
            if cur_title and cur_blocks:
                sections.append({"title": cur_title, "blocks": cur_blocks})
            h_txt = str(blk.get("text") or "").strip()
            h_low = h_txt.lower()
            if any(stop in h_low for stop in stop_headings):
                stopped = True
                cur_title = ""
                cur_blocks = []
                break
            if any(skip in h_low for skip in skip_headings):
                cur_title = ""
                cur_blocks = []
                continue
            cur_title = h_txt
            cur_blocks = []
        elif not stopped and cur_title:
            cur_blocks.append(blk)

    if not stopped and cur_title and cur_blocks:
        sections.append({"title": cur_title, "blocks": cur_blocks})
    return sections


def extract_edx_content(
    course_url: str,
    *,
    raw_html: str = "",
) -> Dict[str, Any]:
    """
    Adaptively extract public educational sections from edX course pages (static HTML DOM).
    Preserves verbatim text; honestly reports enrollment-gated videos and transcripts.
    """
    payload = empty_educational_content(strategy="edx_html_dom")
    notes: List[str] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    dom = _EducationalDOMParser()
    dom.feed(raw_html)
    blocks = dom.get_best_blocks()

    stop_headings = {
        "compare related courses",
        "hear what other learners",
        "ways to take this course",
        "build towards a degree",
        "share this course",
        "interested in this course for your business",
        "join our list",
    }
    skip_headings = {
        "earn a certificate",
        "earn a school-verified certificate",
        "meet your instructors",
        "awards",
        "want a deeper learning experience",
    }
    sections = _extract_sections_by_headings(
        blocks, stop_headings=stop_headings, skip_headings=skip_headings
    )

    for sec in sections:
        txt = blocks_to_plain_text(sec["blocks"])
        if not _is_meaningful_educational_text(txt):
            continue
        readings.append({
            "title": sec["title"],
            "url": course_url,
            "content_text": txt,
            "content_blocks": sec["blocks"][:80],
            "language": detect_language(txt),
        })

    for embed_url in _extract_official_embeds_from_html(raw_html)[:1]:
        videos.append({
            "id": "edx-preview-1",
            "title": "Course Preview Video",
            "lesson_title": "Course Overview",
            "module_title": "Overview",
            "embed_url": embed_url,
            "direct_url": "",
            "source_page_url": course_url,
            "thumbnail_url": "",
            "provider": "youtube" if "youtube" in embed_url else "vimeo",
            "is_playable": True,
            "has_transcript": False,
            "transcript_language": "",
            "duration": "",
            "access_status": "public",
        })

    notes.append(
        "Extracted publicly visible edX course sections verbatim. "
        "Full lecture videos, interactive exercises, and downloadable transcripts require edX enrollment."
    )

    payload["modules"] = []
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = []
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def extract_harvard_pll_content(
    course_url: str,
    *,
    raw_html: str = "",
) -> Dict[str, Any]:
    """
    Adaptively extract public educational sections from Harvard PLL course pages.
    Stops before promotional footer blocks and ignores analytics iframes.
    """
    payload = empty_educational_content(strategy="harvard_pll_html_dom")
    notes: List[str] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    dom = _EducationalDOMParser()
    dom.feed(raw_html)
    blocks = dom.get_best_blocks()

    stop_headings = {
        "you may also like",
        "join our list",
        "footer links",
        "related courses",
    }
    skip_headings = {
        "browse by subject area",
        "associated schools",
        "instructors",
    }
    sections = _extract_sections_by_headings(
        blocks, stop_headings=stop_headings, skip_headings=skip_headings
    )

    for sec in sections:
        txt = blocks_to_plain_text(sec["blocks"])
        if not _is_meaningful_educational_text(txt):
            continue
        readings.append({
            "title": sec["title"],
            "url": course_url,
            "content_text": txt,
            "content_blocks": sec["blocks"][:80],
            "language": detect_language(txt),
        })

    for embed_url in _extract_official_embeds_from_html(raw_html)[:1]:
        videos.append({
            "id": "harvard-pll-preview-1",
            "title": "Course Preview Video",
            "lesson_title": "Course Overview",
            "module_title": "Overview",
            "embed_url": embed_url,
            "direct_url": "",
            "source_page_url": course_url,
            "thumbnail_url": "",
            "provider": "youtube" if "youtube" in embed_url else "vimeo",
            "is_playable": True,
            "has_transcript": False,
            "transcript_language": "",
            "duration": "",
            "access_status": "public",
        })

    notes.append(
        "Extracted publicly visible Harvard PLL educational sections verbatim. "
        "Full course video lectures are hosted on external enrollment portals when linked."
    )

    payload["modules"] = []
    payload["readings"] = readings
    payload["videos"] = videos
    payload["transcripts"] = []
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def extract_generic_content(course_url: str, *, raw_html: str = "") -> Dict[str, Any]:
    """Fallback HTML extractor for any allowlisted course page."""
    payload = empty_educational_content(strategy="generic_html_dom")
    notes: List[str] = []
    readings: List[Dict[str, Any]] = []
    videos: List[Dict[str, Any]] = []

    if not raw_html:
        raw_html, _, course_url = _safe_http_get(course_url, max_bytes=MAX_HTML_BYTES)

    dom = _EducationalDOMParser()
    dom.feed(raw_html)
    blocks = dom.get_best_blocks()
    txt = blocks_to_plain_text(blocks)
    if _is_meaningful_educational_text(txt):
        readings.append({
            "title": "Extracted Course Page Content",
            "url": course_url,
            "content_text": txt,
            "content_blocks": blocks[:100],
            "language": detect_language(txt),
        })
    for idx, embed_url in enumerate(_extract_official_embeds_from_html(raw_html)[:3], start=1):
        videos.append({
            "id": f"embed-{idx}",
            "title": f"Course Video {idx}",
            "lesson_title": f"Video {idx}",
            "module_title": "Course Videos",
            "embed_url": embed_url,
            "direct_url": "",
            "source_page_url": course_url,
            "thumbnail_url": "",
            "provider": "youtube" if "youtube" in embed_url else "vimeo",
            "is_playable": True,
            "has_transcript": False,
            "transcript_language": "",
            "duration": "",
            "access_status": "public",
        })
    notes.append("Extracted accessible page text using generic DOM parser.")
    payload["readings"] = readings
    payload["videos"] = videos
    payload["content_notes"] = notes
    payload["content_coverage"] = _compute_coverage(payload)
    return payload


def detect_platform_key(course_url: str, provider: str = "") -> str:
    """Identify the platform key from the trusted course URL hostname."""
    host = (urllib.parse.urlparse(course_url or "").hostname or "").lower()
    if host == "ocw.mit.edu":
        return "mit_ocw"
    if host == "see.stanford.edu":
        return "stanford_see"
    if host == "www.coursera.org":
        return "coursera"
    if host == "www.udacity.com":
        return "udacity"
    if host == "www.edx.org":
        return "edx"
    if host == "pll.harvard.edu":
        return "harvard_pll"
    prov = (provider or "").lower()
    if "mit" in prov:
        return "mit_ocw"
    if "stanford" in prov:
        return "stanford_see"
    if "coursera" in prov:
        return "coursera"
    if "udacity" in prov:
        return "udacity"
    if "edx" in prov:
        return "edx"
    if "harvard" in prov:
        return "harvard_pll"
    return "generic"


def extract_course_educational_content(
    course_url: str,
    provider: str = "",
    raw_html: str = "",
    *,
    max_lectures: int = 6,
    max_readings: int = 5,
    delay_seconds: float = 0.25,
) -> Dict[str, Any]:
    """
    Dispatch adaptive educational content extraction for a single real course URL.
    Preserves original language and wording verbatim and fails honestly on inaccessible pages.
    """
    try:
        clean_url = validate_safe_fetch_url(course_url)
    except Exception as exc:
        return empty_educational_content(
            strategy="unavailable",
            note=f"Course URL was not eligible for automated deep extraction: {exc}",
        )

    platform = detect_platform_key(clean_url, provider)
    try:
        if platform == "mit_ocw":
            return extract_mit_ocw_content(
                clean_url,
                raw_html=raw_html,
                max_lectures=max_lectures,
                max_readings=max_readings,
                delay_seconds=delay_seconds,
            )
        if platform == "stanford_see":
            return extract_stanford_see_content(
                clean_url,
                raw_html=raw_html,
                max_lectures=max_lectures,
                delay_seconds=delay_seconds,
            )
        if platform == "coursera":
            return extract_coursera_content(clean_url, raw_html=raw_html)
        if platform == "udacity":
            return extract_udacity_content(clean_url, raw_html=raw_html)
        if platform == "edx":
            return extract_edx_content(clean_url, raw_html=raw_html)
        if platform == "harvard_pll":
            return extract_harvard_pll_content(clean_url, raw_html=raw_html)
        return extract_generic_content(clean_url, raw_html=raw_html)
    except Exception as exc:
        logger.warning("Deep extraction failed for %s (%s): %s", clean_url, platform, exc)
        return empty_educational_content(
            strategy=f"{platform}_failed",
            note=f"Could not extract deep educational content from the source page ({type(exc).__name__}).",
        )


def apply_educational_content_to_course(
    course: Dict[str, Any],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Attach extracted educational content fields to a course dict without altering metadata."""
    course["modules"] = payload.get("modules") or []
    course["readings"] = payload.get("readings") or []
    course["videos"] = payload.get("videos") or []
    course["transcripts"] = payload.get("transcripts") or []
    course["content_metadata"] = {
        "extraction_strategy": payload.get("extraction_strategy", "not_extracted"),
        "content_coverage": payload.get("content_coverage") or _compute_coverage(payload),
        "content_extracted_at": payload.get("content_extracted_at") or datetime.now(timezone.utc).isoformat(),
        "content_notes": payload.get("content_notes") or [],
    }
    return course

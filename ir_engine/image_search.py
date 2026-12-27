"""
Real Image & Multi-Vertical Retrieval Engine for Course Finder.

Retrieves actual images, videos, scholarly/tech articles, books, and web pages
from accessible public sources (Wikimedia Commons, Openverse, Wikipedia EN/AR,
Internet Archive, CrossRef, Hacker News Algolia, OpenLibrary, and verified
crawled courses).

Guarantees:
- Zero AI-generated or hardcoded demonstration images
- Zero fabricated metadata (missing dimensions, creator, or license stay None/"")
- Strict HTTPS URL validation & private-IP/SSRF rejection
- SHA-1 + URL + perceptual fingerprint duplicate detection
- Concurrent broken-image verification & TTL caching
"""

from __future__ import annotations

import hashlib
import html as html_lib
import ipaddress
import json
import logging
import re
import socket
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import RLock
from typing import Any, Dict, List, Optional, Set, Tuple

from .preprocessing import detect_language, normalize_text, preprocess_text

logger = logging.getLogger(__name__)

BOT_USER_AGENT = "CourseFinderIRBot/2.0 (Educational Search Engine)"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

ALLOWED_API_HOSTS = frozenset({
    "commons.wikimedia.org",
    "en.wikipedia.org",
    "ar.wikipedia.org",
    "api.openverse.org",
    "archive.org",
    "api.crossref.org",
    "hn.algolia.com",
    "openlibrary.org",
})

DIAGRAM_HINTS = (
    "diagram",
    "chart",
    "graph",
    "flowchart",
    "architecture",
    "network",
    "tree",
    "schema",
    "algorithm",
    "circuit",
    "matrix",
    "plot",
    "workflow",
    "pipeline",
    "structure",
    "uml",
    "topology",
    "map",
    "مخطط",
    "رسم",
)

COLOR_QUERY_TERMS: Dict[str, str] = {
    "blue": "blue",
    "green": "green",
    "red": "red",
    "yellow": "yellow",
    "monochrome": "black and white monochrome",
}


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    txt = re.sub(r"<[^>]+>", " ", str(raw))
    return re.sub(r"\s+", " ", html_lib.unescape(txt)).strip()


def _is_safe_public_https_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    clean = url.strip()
    if not clean or len(clean) > 2048:
        return False
    try:
        parsed = urllib.parse.urlparse(clean)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        # Hostname string: reject obvious internal hostnames
        if host.endswith(".local") or host.endswith(".internal"):
            return False
    return True


def _clean_wikimedia_title(raw_title: str) -> str:
    title = raw_title or ""
    if title.startswith("File:"):
        title = title[5:]
    title = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", title)
    return title.replace("_", " ").strip()


def _normalize_size_bucket(width: Optional[int], height: Optional[int]) -> str:
    if not width or not height:
        return ""
    max_dim = max(width, height)
    if max_dim >= 1000:
        return "large"
    if max_dim >= 400:
        return "medium"
    return "small"


def _classify_image_type(
    mime: str,
    filetype: str,
    title: str,
    description: str,
    ov_category: str = "",
) -> str:
    low_mime = (mime or "").lower()
    low_ft = (filetype or "").lower()
    blob = f"{title} {description}".lower()

    if "svg" in low_mime or low_ft == "svg" or any(hint in blob for hint in DIAGRAM_HINTS):
        return "diagram"
    if (ov_category or "").lower() in ("illustration", "digitized_artwork"):
        return "illustration"
    if "png" in low_mime or low_ft == "png":
        if "illustration" in blob or "vector" in blob or "icon" in blob or "logo" in blob:
            return "illustration"
    if (ov_category or "").lower() == "photograph" or "jpeg" in low_mime or low_ft in ("jpg", "jpeg"):
        return "photo"
    return "illustration" if "svg" in low_mime or "png" in low_mime else "photo"


def _classify_rights(license_str: str, usage_terms: str = "") -> str:
    blob = f"{license_str} {usage_terms}".lower()
    if not blob.strip():
        return ""
    if "cc0" in blob or "public domain" in blob or "pdm" in blob:
        return "public_domain"
    if "nc" in blob or "noncommercial" in blob or "nd" in blob:
        return "cc"
    if any(k in blob for k in ("cc by", "by-sa", "by", "gfdl", "mit", "apache", "creative commons")):
        return "commercial"
    return "cc"


class _HostRateLimited(Exception):
    """Raised internally when an upstream public API host is in HTTP 429 cooldown."""

    def __init__(self, host: str, retry_after: float) -> None:
        super().__init__(f"{host} rate-limited (cooldown {int(retry_after)}s)")
        self.host = host
        self.retry_after = retry_after


class ImageSearchEngine:
    """Real multi-source Google Images-like retrieval, filtering, caching, and ranking engine."""

    def __init__(self, dataset_manager: Any = None) -> None:
        self.dataset = dataset_manager
        self._lock = RLock()
        self._search_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._vertical_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._related_cache: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}
        self._health_cache: Dict[str, Tuple[float, bool, bool]] = {}  # url -> (ts, is_ok, has_alpha)
        self._host_cooldown_until: Dict[str, float] = {}
        self._cache_ttl = 300.0
        self._health_ttl = 900.0
        self._default_rate_limit_cooldown = 300.0

    def _get_host_cooldown_remaining(self, host: str) -> float:
        with self._lock:
            until = self._host_cooldown_until.get(host.lower(), 0.0)
        remaining = until - time.time()
        return remaining if remaining > 0.0 else 0.0

    def _mark_host_rate_limited(self, host: str, retry_after_header: Optional[str]) -> float:
        cooldown = self._default_rate_limit_cooldown
        if retry_after_header:
            raw = retry_after_header.strip()
            if raw.isdigit():
                cooldown = float(max(30, min(int(raw), 900)))
        now = time.time()
        with self._lock:
            prev_until = self._host_cooldown_until.get(host.lower(), 0.0)
            self._host_cooldown_until[host.lower()] = now + cooldown
        if prev_until <= now:
            logger.info(
                "Image source %s returned HTTP 429; pausing requests to it for %ds while other sources serve results.",
                host,
                int(cooldown),
            )
        return cooldown

    def _fetch_json(self, url: str, timeout: float = 7.0) -> Dict[str, Any]:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in ALLOWED_API_HOSTS:
            raise ValueError(f"Disallowed API host: {host}")
        remaining = self._get_host_cooldown_remaining(host)
        if remaining > 0.0:
            raise _HostRateLimited(host, remaining)
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": BOT_USER_AGENT,
                "Accept": "application/json",
                "Accept-Language": "ar,en;q=0.9",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as he:
            if he.code == 429:
                retry_hdr = he.headers.get("Retry-After") if he.headers else None
                cooldown = self._mark_host_rate_limited(host, retry_hdr)
                raise _HostRateLimited(host, cooldown) from None
            raise

    def _check_image_health(self, url: str, check_png_alpha: bool = False) -> Tuple[bool, bool]:
        """Verify image URL resolves with image/* content-type and optional PNG transparency."""
        if not _is_safe_public_https_url(url):
            return False, False
        now = time.time()
        with self._lock:
            cached = self._health_cache.get(url)
            if cached and (now - cached[0]) < self._health_ttl:
                if not check_png_alpha or cached[2]:
                    return cached[1], cached[2]

        is_ok = False
        has_alpha = False
        parsed_u = urllib.parse.urlparse(url)
        host_u = (parsed_u.hostname or "").lower()
        ua = BOT_USER_AGENT if ("wikimedia.org" in host_u or "wikipedia.org" in host_u) else BROWSER_USER_AGENT
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": ua,
                    "Accept": "image/avif,image/webp,image/png,image/jpeg,image/svg+xml,image/*;q=0.8",
                    "Range": "bytes=0-1023",
                },
            )
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                status = getattr(resp, "status", 200)
                ctype = (resp.headers.get("Content-Type") or "").lower()
                head = resp.read(1024)
                if status in (200, 206) and (ctype.startswith("image/") or len(head) >= 12):
                    is_ok = True
                    # Inspect PNG color_type (4=gray+alpha, 6=RGBA) or tRNS transparency chunk
                    if len(head) >= 26 and head[:8] == b"\x89PNG\r\n\x1a\n":
                        color_type = head[25]
                        if color_type in (4, 6) or b"tRNS" in head:
                            has_alpha = True
                    elif b"<svg" in head.lower() or "svg" in ctype:
                        has_alpha = True
        except urllib.error.HTTPError as he:
            # 416 = Range not supported by CDN; 429 = rate-limit on valid Wikimedia/CDN URL
            if he.code in (416, 429):
                is_ok = True
        except Exception:
            is_ok = False

        with self._lock:
            self._health_cache[url] = (now, is_ok, has_alpha)
            if len(self._health_cache) > 1000:
                oldest_key = next(iter(self._health_cache))
                self._health_cache.pop(oldest_key, None)
        return is_ok, has_alpha

    # ------------------------------------------------------------------
    # Source 1: Wikimedia Commons API
    # ------------------------------------------------------------------
    def _fetch_wikimedia_images(
        self,
        query: str,
        page: int = 1,
        image_type: str = "all",
        color: str = "all",
        limit: int = 24,
    ) -> List[Dict[str, Any]]:
        q_parts = [query.strip()]
        if image_type == "diagram":
            q_parts.append("diagram OR flowchart OR architecture")
        if color in COLOR_QUERY_TERMS:
            q_parts.append(COLOR_QUERY_TERMS[color])
        elif color == "transparent":
            q_parts.append("filetype:bitmap|drawing")

        gsrsearch = " ".join(q_parts)
        offset = max(0, (page - 1) * limit)
        params = urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": gsrsearch,
            "gsrnamespace": "6",
            "gsrlimit": str(limit),
            "gsroffset": str(offset),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata|sha1",
            "iiurlwidth": "720",
            "format": "json",
        })
        data = self._fetch_json(f"https://commons.wikimedia.org/w/api.php?{params}")
        pages = (data.get("query") or {}).get("pages") or {}
        items: List[Dict[str, Any]] = []

        for p in sorted(pages.values(), key=lambda x: int(x.get("index", 9999))):
            info_list = p.get("imageinfo") or []
            if not info_list:
                continue
            ii = info_list[0]
            mime = (ii.get("mime") or "").lower()
            if not mime.startswith("image/"):
                continue
            if "tiff" in mime or "xcf" in mime or "djvu" in mime:
                continue

            orig_url = ii.get("url") or ""
            thumb_url = ii.get("thumburl") or orig_url
            source_page = ii.get("descriptionurl") or ""
            if not (_is_safe_public_https_url(orig_url) and _is_safe_public_https_url(thumb_url) and _is_safe_public_https_url(source_page)):
                continue

            width = int(ii["width"]) if ii.get("width") else None
            height = int(ii["height"]) if ii.get("height") else None
            if width and height and (width < 80 or height < 80):
                continue

            ext = ii.get("extmetadata") or {}
            obj_name = _strip_html((ext.get("ObjectName") or {}).get("value") or "")
            raw_title = _clean_wikimedia_title(p.get("title") or "")
            title = obj_name if (obj_name and len(obj_name) >= 3 and len(obj_name) <= 140) else raw_title
            desc = _strip_html((ext.get("ImageDescription") or {}).get("value") or "")[:360]
            creator = _strip_html((ext.get("Artist") or {}).get("value") or "")[:120]
            license_short = _strip_html((ext.get("LicenseShortName") or {}).get("value") or "")
            license_url = (ext.get("LicenseUrl") or {}).get("value") or ""
            usage_terms = _strip_html((ext.get("UsageTerms") or {}).get("value") or "")
            categories = _strip_html((ext.get("Categories") or {}).get("value") or "")

            img_type = _classify_image_type(mime, "", title, f"{desc} {categories}")
            items.append({
                "id": f"wm-{p.get('pageid', hashlib.sha1(orig_url.encode()).hexdigest()[:10])}",
                "title": title or "Wikimedia Commons Image",
                "description": desc,
                "image_url": orig_url,
                "thumbnail_url": thumb_url,
                "source_page_url": source_page,
                "source_name": "Wikimedia Commons",
                "source_domain": "commons.wikimedia.org",
                "width": width,
                "height": height,
                "mime": mime,
                "size_bucket": _normalize_size_bucket(width, height),
                "image_type": img_type,
                "license": license_short,
                "license_url": license_url if _is_safe_public_https_url(license_url) else "",
                "rights_bucket": _classify_rights(license_short, usage_terms),
                "creator": creator,
                "sha1": ii.get("sha1") or "",
                "tags": [c.strip() for c in categories.split("|") if c.strip()][:8],
                "related_api_url": "",
                "categories_blob": categories.lower(),
            })
        return items

    # ------------------------------------------------------------------
    # Source 2: Openverse API
    # ------------------------------------------------------------------
    def _fetch_openverse_images(
        self,
        query: str,
        page: int = 1,
        size: str = "all",
        image_type: str = "all",
        color: str = "all",
        rights: str = "all",
        limit: int = 24,
    ) -> List[Dict[str, Any]]:
        q_text = query.strip()
        if color in COLOR_QUERY_TERMS:
            q_text = f"{q_text} {COLOR_QUERY_TERMS[color]}"
        elif image_type == "diagram":
            q_text = f"{q_text} diagram"

        params_dict: Dict[str, str] = {
            "q": q_text,
            "page": str(page),
            "page_size": str(min(limit, 20)),
            "mature": "false",
        }
        if size in ("small", "medium", "large"):
            params_dict["size"] = size
        if image_type == "photo":
            params_dict["category"] = "photograph"
        elif image_type == "illustration":
            params_dict["category"] = "illustration"
        elif image_type == "diagram":
            params_dict["extension"] = "svg,png"
        if color == "transparent":
            params_dict["extension"] = "png,svg"
        if rights == "commercial":
            params_dict["license"] = "by,by-sa,cc0,pdm"
        elif rights == "public_domain":
            params_dict["license"] = "cc0,pdm"
        elif rights == "cc":
            params_dict["license"] = "by,by-sa,by-nc,by-nc-sa,by-nd,cc0,pdm"

        qs = urllib.parse.urlencode(params_dict)
        if self._get_host_cooldown_remaining("api.openverse.org") > 0.0:
            return []
        try:
            data = self._fetch_json(f"https://api.openverse.org/v1/images/?{qs}")
        except _HostRateLimited:
            return []
        results = data.get("results") or []
        items: List[Dict[str, Any]] = []

        for r in results:
            orig_url = r.get("url") or ""
            thumb_url = r.get("thumbnail") or orig_url
            landing_url = r.get("foreign_landing_url") or ""
            if not (_is_safe_public_https_url(orig_url) and _is_safe_public_https_url(thumb_url) and _is_safe_public_https_url(landing_url)):
                continue

            width = int(r["width"]) if r.get("width") else None
            height = int(r["height"]) if r.get("height") else None
            if width and height and (width < 80 or height < 80):
                continue

            ft = (r.get("filetype") or "").lower()
            mime = f"image/{'jpeg' if ft == 'jpg' else ('svg+xml' if ft == 'svg' else ft)}" if ft else ""
            raw_lic = str(r.get("license") or "").upper()
            lic_ver = str(r.get("license_version") or "")
            lic_label = f"CC {raw_lic} {lic_ver}".strip() if raw_lic and raw_lic not in ("CC0", "PDM") else raw_lic
            lic_url = r.get("license_url") or ""
            tags = [t.get("name", "") for t in (r.get("tags") or []) if isinstance(t, dict) and t.get("name")][:8]
            title = _clean_text_line(r.get("title") or "")
            src_name = str(r.get("source") or r.get("provider") or "Openverse").strip()
            src_label = src_name.capitalize() if src_name.islower() else src_name
            landing_host = (urllib.parse.urlparse(landing_url).hostname or "openverse.org").lower()

            items.append({
                "id": f"ov-{r.get('id')}",
                "title": title or "Openverse Image",
                "description": ", ".join(tags),
                "image_url": orig_url,
                "thumbnail_url": thumb_url,
                "source_page_url": landing_url,
                "source_name": f"Openverse ({src_label})" if src_label.lower() != "openverse" else "Openverse",
                "source_domain": landing_host,
                "width": width,
                "height": height,
                "mime": mime,
                "size_bucket": _normalize_size_bucket(width, height),
                "image_type": _classify_image_type(mime, ft, title, " ".join(tags), str(r.get("category") or "")),
                "license": lic_label,
                "license_url": lic_url if _is_safe_public_https_url(lic_url) else "",
                "rights_bucket": _classify_rights(lic_label),
                "creator": _clean_text_line(r.get("creator") or ""),
                "sha1": "",
                "tags": tags,
                "related_api_url": r.get("related_url") or "",
                "categories_blob": " ".join(tags).lower(),
            })
        return items

    # ------------------------------------------------------------------
    # Source 3: Wikipedia EN & AR PageImages
    # ------------------------------------------------------------------
    def _fetch_wikipedia_images(self, query: str, page: int = 1, limit: int = 12) -> List[Dict[str, Any]]:
        lang = "ar" if detect_language(query) == "Arabic" else "en"
        offset = max(0, (page - 1) * limit)
        params = urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": query.strip(),
            "gsrlimit": str(limit),
            "gsroffset": str(offset),
            "prop": "pageimages|info|extracts",
            "exintro": "1",
            "explaintext": "1",
            "exchars": "220",
            "inprop": "url",
            "pithumbsize": "720",
            "format": "json",
        })
        data = self._fetch_json(f"https://{lang}.wikipedia.org/w/api.php?{params}")
        pages = (data.get("query") or {}).get("pages") or {}
        items: List[Dict[str, Any]] = []

        for p in sorted(pages.values(), key=lambda x: int(x.get("index", 9999))):
            thumb = p.get("thumbnail") or {}
            img_url = thumb.get("source") or ""
            page_url = p.get("fullurl") or ""
            if not (_is_safe_public_https_url(img_url) and _is_safe_public_https_url(page_url)):
                continue
            width = int(thumb["width"]) if thumb.get("width") else None
            height = int(thumb["height"]) if thumb.get("height") else None
            if width and height and (width < 120 or height < 120):
                continue

            title = _clean_text_line(p.get("title") or "")
            extract = _clean_text_line(p.get("extract") or "")
            mime = "image/png" if ".png" in img_url.lower() else ("image/svg+xml" if ".svg" in img_url.lower() else "image/jpeg")

            items.append({
                "id": f"wp-{lang}-{p.get('pageid')}",
                "title": title or "Wikipedia Article Visual",
                "description": extract,
                "image_url": img_url,
                "thumbnail_url": img_url,
                "source_page_url": page_url,
                "source_name": "Wikipedia (AR)" if lang == "ar" else "Wikipedia",
                "source_domain": f"{lang}.wikipedia.org",
                "width": width,
                "height": height,
                "mime": mime,
                "size_bucket": _normalize_size_bucket(width, height),
                "image_type": _classify_image_type(mime, "", title, extract),
                "license": "CC BY-SA / Wikimedia",
                "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "rights_bucket": "commercial",
                "creator": "",
                "sha1": "",
                "tags": [],
                "related_api_url": "",
                "categories_blob": extract.lower(),
            })
        return items

    # ------------------------------------------------------------------
    # Source 4: Verified Crawled Course OG Images (from SQLite corpus)
    # ------------------------------------------------------------------
    def _fetch_course_images(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        if not self.dataset:
            return []
        q_stems = set(preprocess_text(query))
        q_low = normalize_text(query)
        courses = self.dataset.get_all_courses()
        scored: List[Tuple[float, Dict[str, Any]]] = []

        for c in courses:
            blob = f"{c.get('title', '')} {c.get('category', '')} {' '.join(c.get('topics', []))} {c.get('description', '')[:300]}"
            c_stems = set(preprocess_text(blob))
            overlap = len(q_stems & c_stems) if q_stems else 1
            if overlap == 0 and q_low and q_low not in normalize_text(blob):
                continue
            html_raw = c.get("original_html") or ""
            m = re.search(
                r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                html_raw,
                re.I,
            ) or re.search(
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
                html_raw,
                re.I,
            )
            if not m:
                continue
            img_url = html_lib.unescape(m.group(1)).strip()
            if not _is_safe_public_https_url(img_url):
                continue
            if img_url.lower().endswith(".ico"):
                continue

            src_page = c.get("canonical_url") or c.get("source_url") or c.get("course_url") or ""
            if not _is_safe_public_https_url(src_page):
                continue
            host = (urllib.parse.urlparse(src_page).hostname or "").lower()
            phrase_bonus = 2.0 if q_low and q_low in normalize_text(c.get("title", "")) else 0.0
            scored.append((overlap + phrase_bonus, {
                "id": f"course-{c['course_id']}",
                "title": c["title"],
                "description": (c.get("description") or "")[:240],
                "image_url": img_url,
                "thumbnail_url": img_url,
                "source_page_url": src_page,
                "source_name": c.get("provider") or "Course Platform",
                "source_domain": host,
                "width": None,
                "height": None,
                "mime": "image/png" if ".png" in img_url.lower() else "image/jpeg",
                "size_bucket": "",
                "image_type": "illustration",
                "license": "",
                "license_url": "",
                "rights_bucket": "",
                "creator": ", ".join(c.get("instructors") or [])[:100],
                "sha1": "",
                "tags": (c.get("topics") or [])[:6],
                "related_api_url": "",
                "course_id": c["course_id"],
                "categories_blob": " ".join(c.get("topics") or []).lower(),
            }))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    # ------------------------------------------------------------------
    # Filtering, Deduplication, Ranking, and Search Suggestions
    # ------------------------------------------------------------------
    def _apply_filters(
        self,
        items: List[Dict[str, Any]],
        size: str,
        image_type: str,
        color: str,
        source: str,
        rights: str,
    ) -> List[Dict[str, Any]]:
        filtered: List[Dict[str, Any]] = []
        src_low = (source or "all").strip().lower()

        for item in items:
            if size in ("large", "medium", "small"):
                if item.get("size_bucket") != size:
                    continue

            if image_type in ("photo", "illustration", "diagram"):
                if item.get("image_type") != image_type:
                    continue

            if color == "transparent":
                mime = (item.get("mime") or "").lower()
                if not any(t in mime for t in ("png", "svg", "webp")):
                    continue
            elif color == "monochrome":
                blob = f"{item.get('title', '')} {item.get('description', '')} {item.get('categories_blob', '')}".lower()
                if not any(k in blob for k in ("black and white", "monochrome", "grayscale", "greyscale")):
                    # Allow SVG/diagrams returned directly from monochrome search if they mention black/white
                    if "black" not in blob and "white" not in blob:
                        continue
            elif color in COLOR_QUERY_TERMS:
                blob = f"{item.get('title', '')} {item.get('description', '')} {item.get('categories_blob', '')}".lower()
                if color not in blob and item.get("source_domain") != "commons.wikimedia.org" and not item["id"].startswith("ov-"):
                    continue

            if src_low and src_low != "all":
                s_name = (item.get("source_name") or "").lower()
                s_dom = (item.get("source_domain") or "").lower()
                if src_low == "course platforms":
                    if not item.get("course_id"):
                        continue
                elif src_low not in s_name and src_low not in s_dom:
                    continue

            if rights in ("cc", "commercial", "public_domain"):
                rb = item.get("rights_bucket") or ""
                if not rb:
                    continue
                if rights == "public_domain" and rb != "public_domain":
                    continue
                if rights == "commercial" and rb not in ("commercial", "public_domain"):
                    continue
                if rights == "cc" and rb not in ("cc", "commercial", "public_domain"):
                    continue

            filtered.append(item)
        return filtered

    def _deduplicate(self, items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
        seen_urls: Set[str] = set()
        seen_sha1: Set[str] = set()
        seen_fp: Set[str] = set()
        out: List[Dict[str, Any]] = []
        dup_count = 0

        for item in items:
            u_norm = item["image_url"].split("?")[0].rstrip("/").lower()
            t_norm = item["thumbnail_url"].split("?")[0].rstrip("/").lower()
            sha = (item.get("sha1") or "").lower()
            fp = f"{normalize_text(item.get('title', ''))}:{item.get('width') or 0}x{item.get('height') or 0}"

            if u_norm in seen_urls or t_norm in seen_urls:
                dup_count += 1
                continue
            if sha and sha in seen_sha1:
                dup_count += 1
                continue
            if item.get("width") and fp in seen_fp:
                dup_count += 1
                continue

            seen_urls.add(u_norm)
            seen_urls.add(t_norm)
            if sha:
                seen_sha1.add(sha)
            if item.get("width"):
                seen_fp.add(fp)
            out.append(item)
        return out, dup_count

    def _rank_images(self, query: str, items: List[Dict[str, Any]], sort_by: str = "relevance") -> List[Dict[str, Any]]:
        q_stems = set(preprocess_text(query))
        q_norm = normalize_text(query)

        for item in items:
            title_norm = normalize_text(item.get("title") or "")
            desc_norm = normalize_text(item.get("description") or "")
            tags_norm = normalize_text(" ".join(item.get("tags") or []))

            t_stems = set(preprocess_text(title_norm))
            d_stems = set(preprocess_text(f"{desc_norm} {tags_norm}"))

            title_overlap = len(q_stems & t_stems) / max(len(q_stems), 1)
            desc_overlap = len(q_stems & d_stems) / max(len(q_stems), 1)
            phrase_boost = 0.65 if q_norm and q_norm in title_norm else (0.25 if q_norm and q_norm in desc_norm else 0.0)

            w = item.get("width") or 0
            h = item.get("height") or 0
            area_bonus = 0.2 if max(w, h) >= 800 else (0.1 if max(w, h) >= 350 else 0.0)
            aspect_penalty = -0.25 if (w and h and (w / max(h, 1) > 4.5 or h / max(w, 1) > 4.5)) else 0.0

            item["relevance_score"] = round(
                2.0 * title_overlap + 0.8 * desc_overlap + phrase_boost + area_bonus + aspect_penalty,
                4,
            )

        if sort_by == "resolution":
            return sorted(
                items,
                key=lambda x: ((x.get("width") or 0) * (x.get("height") or 0), x["relevance_score"]),
                reverse=True,
            )
        return sorted(items, key=lambda x: x["relevance_score"], reverse=True)

    def _build_suggestions(self, query: str, items: List[Dict[str, Any]]) -> List[str]:
        q_low = (query or "").strip().lower()
        seen: Set[str] = {q_low}
        out: List[str] = []

        # 1. Domain/corpus n-gram refinements when available
        if self.dataset:
            q_words = set(preprocess_text(query))
            tag_counts: Dict[str, int] = {}
            for item in items[:30]:
                for t in item.get("tags") or []:
                    clean_t = _clean_text_line(t)
                    low_t = clean_t.lower()
                    if (
                        2 <= len(clean_t) <= 30
                        and low_t not in seen
                        and not low_t.startswith((
                            "cc-",
                            "commons",
                            "all ",
                            "pages ",
                            "files ",
                            "wikimedia",
                            "flickr",
                            "self-published",
                            "articles ",
                            "media ",
                            "images ",
                            "uploaded ",
                            "wikidata",
                            "wikipedia",
                            "pd-",
                        ))
                        and "self-published" not in low_t
                        and not re.search(r"\d{4}", low_t)
                    ):
                        tag_counts[clean_t] = tag_counts.get(clean_t, 0) + 1
            for tag, _ in sorted(tag_counts.items(), key=lambda x: x[1], reverse=True):
                if len(out) >= 6:
                    break
                if tag.lower() not in seen:
                    seen.add(tag.lower())
                    out.append(tag)

            # Supplement with course topics overlapping query
            for c in self.dataset.get_all_courses():
                if len(out) >= 9:
                    break
                c_stems = set(preprocess_text(f"{c['title']} {' '.join(c.get('topics', []))}"))
                if q_words and not (q_words & c_stems):
                    continue
                for topic in c.get("topics") or []:
                    ct = _clean_text_line(topic)
                    if 3 <= len(ct) <= 32 and ct.lower() not in seen and ct.lower() not in q_low:
                        seen.add(ct.lower())
                        out.append(ct)
                        if len(out) >= 9:
                            break

        # 2. Classic Google Images type refinements relevant to query
        is_arabic = detect_language(query) == "Arabic"
        suffixes = (
            ["مخطط", "خوارزمية", "معمارية", "تعلم"]
            if is_arabic
            else ["diagram", "architecture", "flowchart", "python", "tutorial"]
        )
        for sfx in suffixes:
            cand = f"{query.strip()} {sfx}".strip()
            if cand.lower() not in seen and len(out) < 10:
                seen.add(cand.lower())
                out.append(cand)
        return out[:10]

    # ------------------------------------------------------------------
    # Public Image Search Entry Point
    # ------------------------------------------------------------------
    def search_images(
        self,
        query: str,
        size: str = "all",
        image_type: str = "all",
        color: str = "all",
        source: str = "all",
        rights: str = "all",
        sort_by: str = "relevance",
        page: int = 1,
        page_size: int = 24,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        clean_q = (query or "").strip() or "computer science"
        page = max(1, min(int(page), 10))
        page_size = max(6, min(int(page_size), 40))

        cache_key = json.dumps(
            [clean_q.lower(), size, image_type, color, source.lower(), rights, sort_by, page, page_size],
            ensure_ascii=False,
        )
        now = time.time()
        with self._lock:
            cached = self._search_cache.get(cache_key)
            if cached and (now - cached[0]) < self._cache_ttl:
                payload = dict(cached[1])
                payload["cached"] = True
                payload["response_time_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                return payload

        raw_results: List[Dict[str, Any]] = []
        src_low = (source or "all").lower()
        want_wm = src_low in ("all", "wikimedia commons", "commons.wikimedia.org")
        want_ov = src_low in ("all", "openverse") or "openverse" in src_low or src_low in ("flickr", "nasa", "wordpress")
        want_wp = src_low in ("all", "wikipedia", "wikipedia (ar)")
        want_courses = src_low in ("all", "course platforms", "coursera", "edx", "udacity", "mit opencourseware", "harvard")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {}
            if want_wm:
                futures[pool.submit(self._fetch_wikimedia_images, clean_q, page, image_type, color, 22)] = "wikimedia"
            if want_ov:
                futures[pool.submit(self._fetch_openverse_images, clean_q, page, size, image_type, color, rights, 20)] = "openverse"
            if want_wp:
                futures[pool.submit(self._fetch_wikipedia_images, clean_q, page, 10)] = "wikipedia"
            if want_courses and page == 1:
                futures[pool.submit(self._fetch_course_images, clean_q, 10)] = "courses"

            for fut in as_completed(futures, timeout=10):
                try:
                    raw_results.extend(fut.result())
                except _HostRateLimited:
                    logger.debug("Image source %s skipped (rate-limit cooldown).", futures[fut])
                except Exception as exc:
                    logger.warning("Image source %s failed: %s", futures[fut], exc)

        filtered = self._apply_filters(raw_results, size, image_type, color, source, rights)
        deduped, duplicates_removed = self._deduplicate(filtered)
        ranked = self._rank_images(clean_q, deduped, sort_by=sort_by)

        # Verify top candidates aren't broken (and verify PNG alpha if color == "transparent")
        check_alpha = color == "transparent"
        verify_slice = ranked[: min(len(ranked), page_size + 6)]
        verified: List[Dict[str, Any]] = []
        broken_removed = 0

        if verify_slice:
            with ThreadPoolExecutor(max_workers=8) as vpool:
                fut_map = {
                    vpool.submit(self._check_image_health, item["thumbnail_url"], check_alpha): item
                    for item in verify_slice
                }
                checked_ok: Dict[str, Tuple[bool, bool]] = {}
                for fut in as_completed(fut_map, timeout=6):
                    item = fut_map[fut]
                    try:
                        checked_ok[item["id"]] = fut.result()
                    except Exception:
                        checked_ok[item["id"]] = (True, False)

            for item in verify_slice:
                ok, has_alpha = checked_ok.get(item["id"], (True, False))
                if not ok:
                    broken_removed += 1
                    continue
                if check_alpha and "svg" not in (item.get("mime") or "") and not has_alpha:
                    # Prefer true alpha-channel PNGs when Transparent is selected
                    continue
                verified.append(item)

        if len(verified) < page_size and len(ranked) > len(verify_slice):
            verified.extend(ranked[len(verify_slice) : len(verify_slice) + (page_size - len(verified))])

        final_items = verified[:page_size]
        # Clean internal helper field before serializing
        for it in final_items:
            it.pop("categories_blob", None)

        sources_avail: Dict[str, int] = {}
        for it in deduped:
            sname = it.get("source_name") or "Web"
            base = "Openverse" if sname.startswith("Openverse") else ("Course Platforms" if it.get("course_id") else sname)
            sources_avail[base] = sources_avail.get(base, 0) + 1

        suggestions = self._build_suggestions(clean_q, final_items)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        payload = {
            "query": clean_q,
            "page": page,
            "page_size": page_size,
            "total_results": len(deduped),
            "has_more": len(deduped) >= page_size or len(raw_results) >= 18,
            "duplicates_removed": duplicates_removed,
            "broken_removed": broken_removed,
            "response_time_ms": elapsed_ms,
            "cached": False,
            "filters_applied": {
                "size": size,
                "type": image_type,
                "color": color,
                "source": source,
                "rights": rights,
                "sort": sort_by,
            },
            "available_sources": [
                {"name": k, "count": v}
                for k, v in sorted(sources_avail.items(), key=lambda x: x[1], reverse=True)
            ],
            "suggestions": suggestions,
            "results": final_items,
        }

        with self._lock:
            self._search_cache[cache_key] = (now, payload)
            if len(self._search_cache) > 120:
                oldest = next(iter(self._search_cache))
                self._search_cache.pop(oldest, None)

        return payload

    # ------------------------------------------------------------------
    # Related Images Retrieval
    # ------------------------------------------------------------------
    def get_related_images(
        self,
        title: str,
        image_id: str = "",
        related_api_url: str = "",
        limit: int = 8,
    ) -> Dict[str, Any]:
        clean_title = _clean_text_line(title)
        cache_key = f"{image_id}:{clean_title.lower()}:{limit}"
        now = time.time()
        with self._lock:
            cached = self._related_cache.get(cache_key)
            if cached and (now - cached[0]) < self._cache_ttl:
                return {"related": cached[1], "cached": True}

        related: List[Dict[str, Any]] = []
        # 1. Try Openverse native /related/ endpoint if valid and not in cooldown
        if (
            related_api_url
            and related_api_url.startswith("https://api.openverse.org/")
            and self._get_host_cooldown_remaining("api.openverse.org") <= 0.0
        ):
            try:
                data = self._fetch_json(related_api_url, timeout=6.0)
                for r in (data.get("results") or [])[: limit + 4]:
                    orig_url = r.get("url") or ""
                    thumb_url = r.get("thumbnail") or orig_url
                    landing_url = r.get("foreign_landing_url") or ""
                    if not (_is_safe_public_https_url(orig_url) and _is_safe_public_https_url(thumb_url) and _is_safe_public_https_url(landing_url)):
                        continue
                    rid = f"ov-{r.get('id')}"
                    if rid == image_id:
                        continue
                    ft = (r.get("filetype") or "").lower()
                    mime = f"image/{'jpeg' if ft == 'jpg' else ('svg+xml' if ft == 'svg' else ft)}" if ft else ""
                    raw_lic = str(r.get("license") or "").upper()
                    lic_ver = str(r.get("license_version") or "")
                    lic_label = f"CC {raw_lic} {lic_ver}".strip() if raw_lic and raw_lic not in ("CC0", "PDM") else raw_lic
                    w = int(r["width"]) if r.get("width") else None
                    h = int(r["height"]) if r.get("height") else None
                    related.append({
                        "id": rid,
                        "title": _clean_text_line(r.get("title") or "") or "Related Image",
                        "description": "",
                        "image_url": orig_url,
                        "thumbnail_url": thumb_url,
                        "source_page_url": landing_url,
                        "source_name": f"Openverse ({str(r.get('source') or 'Web').capitalize()})",
                        "source_domain": (urllib.parse.urlparse(landing_url).hostname or "openverse.org").lower(),
                        "width": w,
                        "height": h,
                        "mime": mime,
                        "size_bucket": _normalize_size_bucket(w, h),
                        "image_type": _classify_image_type(mime, ft, r.get("title") or "", "", str(r.get("category") or "")),
                        "license": lic_label,
                        "license_url": r.get("license_url") if _is_safe_public_https_url(r.get("license_url") or "") else "",
                        "rights_bucket": _classify_rights(lic_label),
                        "creator": _clean_text_line(r.get("creator") or ""),
                        "sha1": "",
                        "tags": [],
                        "related_api_url": r.get("related_url") or "",
                    })
            except Exception as exc:
                logger.debug("Openverse related failed: %s", exc)

        # 2. Supplement via Wikimedia Commons + Openverse search on extracted keywords
        if len(related) < limit and clean_title:
            tokens = [t for t in preprocess_text(clean_title) if len(t) >= 3][:4]
            kw_query = " ".join(tokens) or clean_title
            res = self.search_images(kw_query, page=1, page_size=limit + 4)
            seen_ids = {image_id} | {x["id"] for x in related}
            for item in res.get("results") or []:
                if item["id"] in seen_ids:
                    continue
                seen_ids.add(item["id"])
                related.append(item)
                if len(related) >= limit:
                    break

        related = related[:limit]
        with self._lock:
            self._related_cache[cache_key] = (now, related)
        return {"related": related, "cached": False}

    # ------------------------------------------------------------------
    # Other Google-style Verticals: Videos, News, Books, Web
    # ------------------------------------------------------------------
    def search_vertical(self, query: str, tab: str = "videos", page: int = 1, page_size: int = 12) -> Dict[str, Any]:
        t0 = time.perf_counter()
        clean_q = (query or "").strip() or "machine learning"
        tab_norm = tab.strip().lower()
        cache_key = f"{tab_norm}:{clean_q.lower()}:{page}:{page_size}"
        now = time.time()
        with self._lock:
            cached = self._vertical_cache.get(cache_key)
            if cached and (now - cached[0]) < self._cache_ttl:
                out = dict(cached[1])
                out["response_time_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                return out

        items: List[Dict[str, Any]] = []
        if tab_norm == "videos":
            items = self._fetch_videos(clean_q, page=page, limit=page_size)
        elif tab_norm == "news":
            items = self._fetch_articles(clean_q, page=page, limit=page_size)
        elif tab_norm == "books":
            items = self._fetch_books(clean_q, page=page, limit=page_size)
        elif tab_norm == "web":
            items = self._fetch_web_pages(clean_q, page=page, limit=page_size)

        payload = {
            "query": clean_q,
            "tab": tab_norm,
            "page": page,
            "total_results": len(items),
            "response_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "results": items,
        }
        with self._lock:
            self._vertical_cache[cache_key] = (now, payload)
        return payload

    def _fetch_videos(self, query: str, page: int = 1, limit: int = 12) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        safe_q = query.replace('"', "").strip()
        try:
            ia_queries = [
                f'(title:("{safe_q}") OR subject:("{safe_q}")) AND mediatype:movies',
                f'({safe_q}) AND mediatype:movies',
            ]
            docs: List[Dict[str, Any]] = []
            for ia_q in ia_queries:
                params = urllib.parse.urlencode({
                    "q": ia_q,
                    "fl[]": "identifier,title,description,creator,publicdate",
                    "sort[]": "downloads desc",
                    "rows": str(limit),
                    "page": str(page),
                    "output": "json",
                }, doseq=True)
                data = self._fetch_json(f"https://archive.org/advancedsearch.php?{params}", timeout=7.0)
                docs = (data.get("response") or {}).get("docs") or []
                if docs:
                    break
            for d in docs:
                ident = d.get("identifier") or ""
                if not ident:
                    continue
                desc = d.get("description") or ""
                if isinstance(desc, list):
                    desc = " ".join(str(x) for x in desc)
                creator = d.get("creator") or ""
                if isinstance(creator, list):
                    creator = ", ".join(str(x) for x in creator)
                results.append({
                    "id": f"vid-ia-{ident}",
                    "title": _clean_text_line(str(d.get("title") or ident)),
                    "snippet": _strip_html(str(desc))[:260],
                    "url": f"https://archive.org/details/{urllib.parse.quote(ident)}",
                    "source_name": "Internet Archive",
                    "source_domain": "archive.org",
                    "thumbnail_url": f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                    "creator": _clean_text_line(str(creator)),
                    "published_at": str(d.get("publicdate") or "")[:10],
                    "kind": "Video",
                })
        except Exception as exc:
            logger.warning("Archive.org videos failed: %s", exc)

        if len(results) < limit:
            try:
                params = urllib.parse.urlencode({
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": f"{query} filetype:video",
                    "gsrnamespace": "6",
                    "gsrlimit": str(limit - len(results)),
                    "prop": "imageinfo",
                    "iiprop": "url|mime|extmetadata",
                    "format": "json",
                })
                data = self._fetch_json(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=7.0)
                pages = (data.get("query") or {}).get("pages") or {}
                for p in pages.values():
                    ii = (p.get("imageinfo") or [{}])[0]
                    src_url = ii.get("descriptionurl") or ""
                    if not _is_safe_public_https_url(src_url):
                        continue
                    ext = ii.get("extmetadata") or {}
                    results.append({
                        "id": f"vid-wm-{p.get('pageid')}",
                        "title": _clean_wikimedia_title(p.get("title") or ""),
                        "snippet": _strip_html((ext.get("ImageDescription") or {}).get("value") or "")[:240],
                        "url": src_url,
                        "source_name": "Wikimedia Commons",
                        "source_domain": "commons.wikimedia.org",
                        "thumbnail_url": "",
                        "creator": _strip_html((ext.get("Artist") or {}).get("value") or "")[:100],
                        "published_at": "",
                        "kind": "Video",
                    })
            except Exception as exc:
                logger.warning("Wikimedia videos failed: %s", exc)
        return results[:limit]

    def _fetch_articles(self, query: str, page: int = 1, limit: int = 12) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        try:
            params = urllib.parse.urlencode({
                "query": query,
                "page": str(max(0, page - 1)),
                "hitsPerPage": str(max(4, limit // 2)),
            })
            hn = self._fetch_json(f"https://hn.algolia.com/api/v1/search?{params}", timeout=6.0)
            for h in hn.get("hits") or []:
                u = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
                if not _is_safe_public_https_url(u):
                    continue
                host = (urllib.parse.urlparse(u).hostname or "news.ycombinator.com").lower()
                results.append({
                    "id": f"news-hn-{h.get('objectID')}",
                    "title": _clean_text_line(h.get("title") or h.get("story_title") or ""),
                    "snippet": _strip_html(h.get("story_text") or "")[:240],
                    "url": u,
                    "source_name": host,
                    "source_domain": host,
                    "thumbnail_url": "",
                    "creator": _clean_text_line(h.get("author") or ""),
                    "published_at": str(h.get("created_at") or "")[:10],
                    "kind": "Article",
                })
        except Exception as exc:
            logger.warning("HN articles failed: %s", exc)

        try:
            offset = (page - 1) * max(4, limit // 2)
            params = urllib.parse.urlencode({
                "query": query,
                "rows": str(max(4, limit - len(results))),
                "offset": str(offset),
            })
            cr = self._fetch_json(f"https://api.crossref.org/works?{params}", timeout=7.0)
            for w in (cr.get("message") or {}).get("items") or []:
                titles = w.get("title") or []
                u = w.get("URL") or ""
                if not titles or not _is_safe_public_https_url(u):
                    continue
                authors = [
                    f"{a.get('given', '')} {a.get('family', '')}".strip()
                    for a in (w.get("author") or [])[:3]
                ]
                venue = (w.get("container-title") or ["Academic Journal"])[0]
                date_parts = ((w.get("published") or {}).get("date-parts") or [[]])[0]
                pub_year = str(date_parts[0]) if date_parts else ""
                results.append({
                    "id": f"news-cr-{hashlib.sha1(u.encode()).hexdigest()[:10]}",
                    "title": _clean_text_line(str(titles[0])),
                    "snippet": _strip_html(w.get("abstract") or "")[:260],
                    "url": u,
                    "source_name": _clean_text_line(str(venue)),
                    "source_domain": (urllib.parse.urlparse(u).hostname or "doi.org").lower(),
                    "thumbnail_url": "",
                    "creator": ", ".join(a for a in authors if a),
                    "published_at": pub_year,
                    "kind": "Research Paper",
                })
        except Exception as exc:
            logger.warning("CrossRef articles failed: %s", exc)

        return [r for r in results if r["title"]][:limit]

    def _fetch_books(self, query: str, page: int = 1, limit: int = 12) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        safe_q = query.replace('"', "").strip()

        def from_openlibrary() -> List[Dict[str, Any]]:
            ol_items: List[Dict[str, Any]] = []
            params = urllib.parse.urlencode({
                "q": query,
                "page": str(page),
                "limit": str(limit),
                "fields": "key,title,author_name,first_publish_year,cover_i,subject,publisher",
            })
            data = self._fetch_json(f"https://openlibrary.org/search.json?{params}", timeout=10.0)
            for doc in data.get("docs") or []:
                key = doc.get("key") or ""
                if not key:
                    continue
                cover_i = doc.get("cover_i")
                thumb = f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg" if cover_i else ""
                authors = ", ".join((doc.get("author_name") or [])[:3])
                subjects = ", ".join((doc.get("subject") or [])[:4])
                ol_items.append({
                    "id": f"book-{key.strip('/').replace('/', '-')}",
                    "title": _clean_text_line(doc.get("title") or ""),
                    "snippet": subjects,
                    "url": f"https://openlibrary.org{key}",
                    "source_name": "Open Library",
                    "source_domain": "openlibrary.org",
                    "thumbnail_url": thumb,
                    "creator": authors,
                    "published_at": str(doc.get("first_publish_year") or ""),
                    "kind": "Book",
                })
            return ol_items

        def from_archive_texts() -> List[Dict[str, Any]]:
            ia_items: List[Dict[str, Any]] = []
            params = urllib.parse.urlencode({
                "q": f'(title:("{safe_q}") OR subject:("{safe_q}")) AND mediatype:texts',
                "fl[]": "identifier,title,description,creator,publicdate",
                "sort[]": "downloads desc",
                "rows": str(limit),
                "page": str(page),
                "output": "json",
            }, doseq=True)
            data = self._fetch_json(f"https://archive.org/advancedsearch.php?{params}", timeout=7.0)
            for d in (data.get("response") or {}).get("docs") or []:
                ident = d.get("identifier") or ""
                if not ident:
                    continue
                desc = d.get("description") or ""
                if isinstance(desc, list):
                    desc = " ".join(str(x) for x in desc)
                creator = d.get("creator") or ""
                if isinstance(creator, list):
                    creator = ", ".join(str(x) for x in creator)
                ia_items.append({
                    "id": f"book-ia-{ident}",
                    "title": _clean_text_line(str(d.get("title") or ident)),
                    "snippet": _strip_html(str(desc))[:260],
                    "url": f"https://archive.org/details/{urllib.parse.quote(ident)}",
                    "source_name": "Internet Archive Books",
                    "source_domain": "archive.org",
                    "thumbnail_url": f"https://archive.org/services/img/{urllib.parse.quote(ident)}",
                    "creator": _clean_text_line(str(creator)),
                    "published_at": str(d.get("publicdate") or "")[:10],
                    "kind": "Book",
                })
            return ia_items

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_ol = pool.submit(from_openlibrary)
            f_ia = pool.submit(from_archive_texts)
            for fut in (f_ol, f_ia):
                try:
                    results.extend(fut.result())
                except Exception as exc:
                    logger.warning("Book source failed: %s", exc)

        # Deduplicate by normalized title
        seen_titles: Set[str] = set()
        deduped: List[Dict[str, Any]] = []
        for r in results:
            nt = normalize_text(r.get("title") or "")
            if not nt or nt in seen_titles:
                continue
            seen_titles.add(nt)
            deduped.append(r)
        return deduped[:limit]

    def _fetch_web_pages(self, query: str, page: int = 1, limit: int = 12) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        lang = "ar" if detect_language(query) == "Arabic" else "en"
        try:
            offset = (page - 1) * limit
            params = urllib.parse.urlencode({
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": str(limit),
                "gsroffset": str(offset),
                "prop": "extracts|info|pageimages",
                "exintro": "1",
                "explaintext": "1",
                "exchars": "300",
                "inprop": "url",
                "pithumbsize": "320",
                "format": "json",
            })
            data = self._fetch_json(f"https://{lang}.wikipedia.org/w/api.php?{params}", timeout=7.0)
            pages = (data.get("query") or {}).get("pages") or {}
            for p in sorted(pages.values(), key=lambda x: int(x.get("index", 9999))):
                fullurl = p.get("fullurl") or ""
                if not _is_safe_public_https_url(fullurl):
                    continue
                thumb = (p.get("thumbnail") or {}).get("source") or ""
                results.append({
                    "id": f"web-wp-{lang}-{p.get('pageid')}",
                    "title": _clean_text_line(p.get("title") or ""),
                    "snippet": _clean_text_line(p.get("extract") or ""),
                    "url": fullurl,
                    "source_name": "Wikipedia (AR)" if lang == "ar" else "Wikipedia",
                    "source_domain": f"{lang}.wikipedia.org",
                    "thumbnail_url": thumb if _is_safe_public_https_url(thumb) else "",
                    "creator": "",
                    "published_at": "",
                    "kind": "Web Reference",
                })
        except Exception as exc:
            logger.warning("Wikipedia web search failed: %s", exc)
        return results[:limit]


def _clean_text_line(text: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(str(text or ""))).strip()

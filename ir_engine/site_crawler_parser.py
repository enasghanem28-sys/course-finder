"""
URL Validation, Safe HTTP Fetching, robots.txt, and HTML Parsing
for the Full Website Crawler.

Written in simple, beginner-friendly Python using only the standard library.
Includes strict public-URL checks so the crawler only accesses public http/https
websites and never reaches private, loopback, or local-network addresses.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple


CRAWLER_USER_AGENT = "CourseFinderSiteCrawler/1.0 (Educational IR Crawler)"
ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({None, 80, 443})
BLOCKED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home.arpa")
MAX_URL_LENGTH = 2048
MAX_HTML_BYTES = 1_500_000   # 1.5 MB per HTML page
MAX_ROBOTS_BYTES = 262_144   # 256 KB for robots.txt
MAX_REDIRECTS = 5
REQUEST_TIMEOUT_SECONDS = 8
MAX_TEXT_LENGTH = 50_000     # Store up to 50,000 characters of clean text per page

# File extensions that are not HTML web pages (skip adding to the crawl queue)
NON_HTML_EXTENSIONS = frozenset({
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".webm", ".ogg",
    ".zip", ".tar", ".gz", ".rar", ".7z",
    ".css", ".js", ".mjs", ".map", ".json", ".xml", ".rss", ".atom",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".exe", ".dmg", ".apk", ".iso", ".csv",
})


class ExternalRedirectError(Exception):
    """Raised when a page redirects outside the selected website."""

    def __init__(self, target_url: str) -> None:
        super().__init__(f"Redirected outside website to {target_url}")
        self.target_url = target_url


class UnsafeUrlError(ValueError):
    """Raised when a URL is malformed or points to a blocked/private address."""


# ---------------------------------------------------------------------------
# URL Normalization and Public-Network Safety Checks
# ---------------------------------------------------------------------------

def _is_public_ip(ip_text: str) -> bool:
    """Return True only if the IP address is publicly routable on the internet."""
    try:
        ip_obj = ipaddress.ip_address(ip_text)
    except ValueError:
        return False

    # Unwrap IPv4-mapped IPv6 addresses such as ::ffff:127.0.0.1
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    return bool(ip_obj.is_global)


def normalize_url(raw_url: str, default_scheme: Optional[str] = None) -> str:
    """
    Clean a URL by removing #fragments, lowercasing scheme and host,
    removing default ports (:80, :443), and normalizing an empty path to '/'.
    """
    if not isinstance(raw_url, str):
        raise UnsafeUrlError("Please enter a valid website URL.")

    cleaned = raw_url.strip()
    if not cleaned:
        raise UnsafeUrlError("Please enter a website URL.")
    if len(cleaned) > MAX_URL_LENGTH:
        raise UnsafeUrlError("The URL is too long.")

    # Reject control characters or whitespace inside the URL
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in cleaned):
        raise UnsafeUrlError("URLs cannot contain spaces or control characters.")

    # If the user typed 'example.com' with no scheme, prepend https://
    if default_scheme and "://" not in cleaned and ":" not in cleaned.split("/", 1)[0]:
        cleaned = f"{default_scheme}://{cleaned}"

    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeUrlError("Only http:// and https:// website URLs are supported.")

    if parsed.username is not None or parsed.password is not None:
        raise UnsafeUrlError("URLs with embedded usernames or passwords are not allowed.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UnsafeUrlError("The URL must include a valid website domain name.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeUrlError("The URL contains an invalid port number.") from exc

    # Build normalized netloc without default port numbers (bracket IPv6 literals)
    host_for_netloc = f"[{hostname}]" if ":" in hostname else hostname
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host_for_netloc}:{port}"
    else:
        netloc = host_for_netloc

    # Normalize path: keep single leading slash, preserve trailing slash (RFC 3986), and drop #fragment
    path = parsed.path or "/"
    path = re.sub(r"/{2,}", "/", path)

    # Reconstruct without fragment
    return urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))


def validate_public_url(raw_url: str, default_scheme: Optional[str] = None) -> str:
    """
    Normalize a URL and verify it targets a public internet web server.
    Blocks localhost, private IP ranges, link-local addresses, and non-web ports.
    """
    url = normalize_url(raw_url, default_scheme=default_scheme)
    parsed = urllib.parse.urlsplit(url)
    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    if port not in ALLOWED_PORTS:
        raise UnsafeUrlError("Only standard web ports (80 and 443) are allowed.")

    if hostname == "localhost" or hostname.endswith(BLOCKED_HOST_SUFFIXES):
        raise UnsafeUrlError("Local or internal network addresses cannot be crawled.")

    # Direct IP literal check (kept outside try/except because UnsafeUrlError subclasses ValueError)
    is_ip_literal = False
    try:
        ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if not _is_public_ip(hostname):
            raise UnsafeUrlError("Private or loopback IP addresses cannot be crawled.")
        return url

    # Require a dot in domain names so single-label internal hostnames are rejected
    if "." not in hostname:
        raise UnsafeUrlError("Please enter a full public domain name (for example, https://example.com).")

    # Resolve DNS and verify every returned IP address is publicly routable
    lookup_port = port or (443 if parsed.scheme == "https" else 80)
    try:
        addr_info = socket.getaddrinfo(hostname, lookup_port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise UnsafeUrlError(f"Could not resolve domain '{hostname}'.") from exc

    if not addr_info:
        raise UnsafeUrlError(f"Could not resolve domain '{hostname}'.")

    for entry in addr_info:
        ip_text = entry[4][0]
        if not _is_public_ip(ip_text):
            raise UnsafeUrlError(f"Domain '{hostname}' resolves to a non-public IP address and cannot be crawled.")

    return url


def get_hostname(url: str) -> str:
    """Return the lowercase hostname for a URL."""
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def is_same_website(url: str, allowed_host: str) -> bool:
    """Return True if the URL belongs to the same host as the seed website."""
    return get_hostname(url) == allowed_host.lower()


def is_probable_html_url(url: str) -> bool:
    """Return False for URLs ending in common non-HTML file extensions (like .pdf or .jpg)."""
    path = urllib.parse.urlsplit(url).path.lower()
    for ext in NON_HTML_EXTENSIONS:
        if path.endswith(ext):
            return False
    return True


def resolve_hyperlink(base_url: str, raw_href: str) -> Optional[str]:
    """
    Turn a relative or absolute <a href> into a clean http/https URL.
    Returns None for empty, mailto:, tel:, javascript:, or invalid links.
    """
    if not raw_href:
        return None
    href = raw_href.strip()
    if not href or href.startswith("#"):
        return None

    lower_href = href.lower()
    if lower_href.startswith(("javascript:", "mailto:", "tel:", "data:", "blob:", "ftp:", "file:")):
        return None

    joined = urllib.parse.urljoin(base_url, href)
    try:
        return normalize_url(joined)
    except UnsafeUrlError:
        return None


# ---------------------------------------------------------------------------
# Safe HTTP Downloader (Validates Every Redirect Hop and Caps Response Size)
# ---------------------------------------------------------------------------

class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Checks every redirect destination before following it."""

    def __init__(self, allowed_host: Optional[str] = None, max_redirects: int = MAX_REDIRECTS) -> None:
        super().__init__()
        self.allowed_host = allowed_host.lower() if allowed_host else None
        self.max_redirects = max_redirects
        self.redirect_count = 0

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise urllib.error.HTTPError(newurl, code, "Too many redirects", headers, fp)

        resolved = urllib.parse.urljoin(req.full_url, newurl)
        safe_target = validate_public_url(resolved)

        if self.allowed_host and not is_same_website(safe_target, self.allowed_host):
            raise ExternalRedirectError(safe_target)

        return super().redirect_request(req, fp, code, msg, headers, safe_target)


def fetch_url_safely(
    url: str,
    allowed_host: Optional[str] = None,
    max_bytes: int = MAX_HTML_BYTES,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
    user_agent: str = CRAWLER_USER_AGENT,
) -> Dict[str, Any]:
    """
    Download a single public web URL safely with:
      - Public-IP validation before connecting and on every redirect
      - No cookies or authentication headers (never bypasses login walls)
      - Request timeout and maximum byte cap
    """
    safe_url = validate_public_url(url)
    if allowed_host and not is_same_website(safe_url, allowed_host):
        raise ExternalRedirectError(safe_url)

    opener = urllib.request.build_opener(_SafeRedirectHandler(allowed_host=allowed_host))
    request = urllib.request.Request(
        safe_url,
        headers={
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
            "Accept-Language": "en-US,en;q=0.9",
        },
        method="GET",
    )

    with opener.open(request, timeout=timeout) as response:
        final_url = normalize_url(response.geturl())
        status_code = getattr(response, "status", 200)
        content_type = response.headers.get("Content-Type", "")
        charset = response.headers.get_content_charset() or "utf-8"

        # Read at most max_bytes + 1 so large files cannot exhaust memory
        raw_bytes = response.read(max_bytes + 1)
        truncated = len(raw_bytes) > max_bytes
        if truncated:
            raw_bytes = raw_bytes[:max_bytes]

    try:
        body_text = raw_bytes.decode(charset, errors="replace")
    except LookupError:
        body_text = raw_bytes.decode("utf-8", errors="replace")

    return {
        "final_url": final_url,
        "raw_final_url": response.geturl(),
        "status_code": int(status_code),
        "content_type": content_type,
        "body": body_text,
        "truncated": truncated,
    }


def is_html_content_type(content_type: str) -> bool:
    """Return True if an HTTP Content-Type header represents an HTML document."""
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    return mime in ("text/html", "application/xhtml+xml", "")


# ---------------------------------------------------------------------------
# robots.txt Loader (Standard Library urllib.robotparser)
# ---------------------------------------------------------------------------

def load_robots_rules(seed_url: str, user_agent: str = CRAWLER_USER_AGENT) -> Tuple[Optional[urllib.robotparser.RobotFileParser], str, Optional[float], bool]:
    """
    Fetch and parse /robots.txt for the website of seed_url.

    Returns a 4-tuple:
      - parser: RobotFileParser instance (or None if not present / restricted)
      - status_message: clear plain-language description for the dashboard
      - crawl_delay: suggested delay in seconds (if declared), else None
      - allow_by_default: True when crawling is permitted if parser is None
    """
    parsed = urllib.parse.urlsplit(seed_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    host = (parsed.hostname or "").lower()

    try:
        res = fetch_url_safely(
            robots_url,
            allowed_host=host,
            max_bytes=MAX_ROBOTS_BYTES,
            timeout=6,
            user_agent=user_agent,
        )
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None, "No robots.txt found (HTTP 404) — crawling permitted politely", None, True
        if err.code in (401, 403):
            return None, f"robots.txt restricted (HTTP {err.code}) — crawling disallowed", None, False
        if err.code >= 500:
            return None, f"robots.txt unavailable (HTTP {err.code}) — crawling paused/disallowed", None, False
        return None, f"robots.txt returned HTTP {err.code} — crawling permitted politely", None, True
    except (UnsafeUrlError, ExternalRedirectError, urllib.error.URLError, TimeoutError, OSError):
        return None, "Could not reach robots.txt — proceeding cautiously with polite delay", None, True

    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(res["body"].splitlines())

    delay_val: Optional[float] = None
    try:
        raw_delay = parser.crawl_delay(user_agent)
        if raw_delay is not None:
            delay_val = float(raw_delay)
    except (TypeError, ValueError):
        delay_val = None

    return parser, "Loaded robots.txt — rules are respected", delay_val, True


# ---------------------------------------------------------------------------
# HTML Parser: Extract Title, Clean Visible Text, and All Hyperlinks
# ---------------------------------------------------------------------------

class PageContentParser(HTMLParser):
    """
    Simple HTML parser that extracts:
      - Page title (<title>)
      - Readable text (ignoring <script>, <style>, <noscript>, <svg>, <template>)
      - All hyperlinks (<a href="...">anchor text</a>)
    """

    IGNORED_TAGS = frozenset({"script", "style", "noscript", "svg", "template"})
    BLOCK_TAGS = frozenset({
        "p", "div", "br", "li", "tr", "td", "th", "section", "article",
        "header", "footer", "main", "aside", "blockquote", "pre",
        "h1", "h2", "h3", "h4", "h5", "h6",
    })

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignore_depth = 0
        self._in_title = False
        self._in_anchor = False
        self._current_href: Optional[str] = None
        self._current_anchor_parts: List[str] = []

        self.base_href: Optional[str] = None
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []
        self.raw_links: List[Tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag_lower in self.IGNORED_TAGS:
            self._ignore_depth += 1
            return

        if tag_lower == "base" and not self.base_href and attr_map.get("href"):
            self.base_href = attr_map["href"].strip()

        if self._ignore_depth > 0:
            return

        if tag_lower == "title":
            self._in_title = True
        elif tag_lower == "a" and "href" in attr_map:
            self._in_anchor = True
            self._current_href = attr_map["href"].strip()
            self._current_anchor_parts = []

        if tag_lower in self.BLOCK_TAGS:
            self.text_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()

        if tag_lower in self.IGNORED_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return

        if self._ignore_depth > 0:
            return

        if tag_lower == "title":
            self._in_title = False
        elif tag_lower == "a" and self._in_anchor:
            if self._current_href is not None:
                anchor_text = re.sub(r"\s+", " ", "".join(self._current_anchor_parts)).strip()
                self.raw_links.append((self._current_href, anchor_text[:160]))
            self._in_anchor = False
            self._current_href = None
            self._current_anchor_parts = []

        if tag_lower in self.BLOCK_TAGS:
            self.text_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0 or not data:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)
        if self._in_anchor:
            self._current_anchor_parts.append(data)


def extract_page_content(
    page_url: str,
    html_text: str,
    allowed_host: str,
    raw_base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Parse an HTML page and return its title, clean text, and deduplicated hyperlinks.
    Preserves trailing slashes on the base URL so relative links resolve accurately.
    """
    parser = PageContentParser()
    parser.feed(html_text)
    parser.close()

    # Use <base href> if present and http/https; otherwise use the raw fetched page URL
    base_url = raw_base_url or page_url
    if parser.base_href:
        joined_base = urllib.parse.urljoin(base_url, parser.base_href)
        parsed_base = urllib.parse.urlsplit(joined_base)
        if parsed_base.scheme.lower() in ALLOWED_SCHEMES and parsed_base.hostname:
            base_url = urllib.parse.urlunsplit((
                parsed_base.scheme.lower(),
                parsed_base.netloc.lower(),
                parsed_base.path or "/",
                parsed_base.query,
                "",
            ))

    title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip()
    if not title:
        path = urllib.parse.urlsplit(page_url).path or "/"
        title = f"{allowed_host}{path}"
    title = title[:240]

    clean_text = re.sub(r"\s+", " ", "".join(parser.text_parts)).strip()
    if len(clean_text) > MAX_TEXT_LENGTH:
        clean_text = clean_text[:MAX_TEXT_LENGTH]

    links: List[Dict[str, Any]] = []
    seen_targets = set()
    internal_links: List[str] = []
    external_links: List[str] = []

    for raw_href, anchor_text in parser.raw_links:
        resolved = resolve_hyperlink(base_url, raw_href)
        if not resolved or resolved == page_url or resolved in seen_targets:
            continue
        seen_targets.add(resolved)

        internal = is_same_website(resolved, allowed_host)
        links.append({
            "url": resolved,
            "text": anchor_text or resolved,
            "is_internal": internal,
        })
        if internal:
            internal_links.append(resolved)
        else:
            external_links.append(resolved)

    word_count = len(clean_text.split()) if clean_text else 0
    excerpt = clean_text[:240] + ("..." if len(clean_text) > 240 else "")

    return {
        "title": title,
        "text": clean_text,
        "excerpt": excerpt,
        "word_count": word_count,
        "links": links,
        "internal_links": internal_links,
        "external_links": external_links,
    }

"""Unit and local-server integration tests for the Full Website Crawler."""

from __future__ import annotations

import csv
import io
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Tuple
from unittest import mock

from ir_engine import site_crawler as crawler_mod
from ir_engine import site_crawler_export as export_mod
from ir_engine import site_crawler_parser as parser_mod


def _start_test_server(
    routes: Dict[str, Callable[[], Tuple[int, str, bytes, Dict[str, str]]]]
) -> Tuple[ThreadingHTTPServer, int]:
    """Spin up a lightweight local HTTP server on an ephemeral port."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            builder = routes.get(path)
            if builder is None:
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Not Found")
                return
            status, content_type, body, extra = builder()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def _html(body: str) -> Callable[[], Tuple[int, str, bytes, Dict[str, str]]]:
    data = body.encode("utf-8")
    return lambda: (200, "text/html; charset=utf-8", data, {})


class TestSiteCrawler(unittest.TestCase):
    def test_url_normalization(self) -> None:
        self.assertEqual(
            parser_mod.normalize_url("example.com", default_scheme="https"),
            "https://example.com/",
        )
        self.assertEqual(
            parser_mod.normalize_url("HTTPS://Example.COM:443/about/#team"),
            "https://example.com/about/",
        )
        self.assertEqual(
            parser_mod.normalize_url("https://example.com/about#team"),
            "https://example.com/about",
        )
        self.assertEqual(
            parser_mod.normalize_url("http://example.com:80//a//b/"),
            "http://example.com/a/b/",
        )
        self.assertEqual(
            parser_mod.normalize_url("http://[::1]/test"),
            "http://[::1]/test",
        )

    def test_unsafe_and_private_urls_blocked(self) -> None:
        blocked = [
            "",
            "   ",
            "http://127.0.0.1/",
            "http://127.0.0.1:3000/api/health",
            "http://localhost/",
            "http://localhost:8080/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/",
            "http://172.16.0.5/",
            "http://192.168.1.1/",
            "http://100.64.0.1/",
            "http://0.0.0.0/",
            "http://[::1]/",
            "http://[::ffff:127.0.0.1]/",
            "http://user:pass@example.com/",
            "http://example.com:8080/",
            "example.com:8080",
            "javascript:alert(1)",
            "file:///etc/passwd",
            "ftp://example.com/",
            "http://intranet/",
            "http://printer.local/",
            "https://example.com/has space",
        ]
        for raw in blocked:
            with self.subTest(url=raw):
                with self.assertRaises(parser_mod.UnsafeUrlError):
                    parser_mod.validate_public_url(raw, default_scheme="https")

    def test_extract_page_content(self) -> None:
        html = """
        <!doctype html>
        <html>
          <head>
            <title>  Sample   Page </title>
            <base href="/docs/" />
            <style>body { color: red; }</style>
            <script>var secret = "ignore me";</script>
          </head>
          <body>
            <h1>Welcome</h1>
            <p>Pages are nodes and hyperlinks are edges.</p>
            <a href="intro">Intro</a>
            <a href="intro#top">Intro duplicate</a>
            <a href="https://example.com/docs/home">Self link</a>
            <a href="https://other.org/ref">External Ref</a>
            <a href="mailto:test@example.com">Email</a>
            <a href="javascript:void(0)">JS</a>
          </body>
        </html>
        """
        result = parser_mod.extract_page_content(
            "https://example.com/docs/home",
            html,
            "example.com",
        )
        self.assertEqual(result["title"], "Sample Page")
        self.assertIn("Pages are nodes", result["text"])
        self.assertNotIn("ignore me", result["text"])
        self.assertNotIn("color: red", result["text"])
        self.assertEqual(result["internal_links"], ["https://example.com/docs/intro"])
        self.assertEqual(result["external_links"], ["https://other.org/ref"])
        self.assertEqual(len(result["links"]), 2)

    def test_csv_formula_neutralization(self) -> None:
        self.assertEqual(export_mod._safe_csv_cell("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(export_mod._safe_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(export_mod._safe_csv_cell("-2+3"), "'-2+3")
        self.assertEqual(export_mod._safe_csv_cell("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(export_mod._safe_csv_cell("\t=1"), "'\t=1")
        self.assertEqual(export_mod._safe_csv_cell("Normal Title"), "Normal Title")
        self.assertEqual(export_mod._safe_csv_cell("https://example.com"), "https://example.com")

    def test_live_bfs_crawl_robots_degrees_search_and_exports(self) -> None:
        routes: Dict[str, Callable[[], Tuple[int, str, bytes, Dict[str, str]]]] = {
            "/robots.txt": lambda: (
                200,
                "text/plain; charset=utf-8",
                b"User-agent: *\nDisallow: /secret\n",
                {},
            ),
            "/": _html(
                "<html><head><title>=Home</title></head><body>"
                "<p>Welcome to our mini web graph.</p>"
                '<a href="/about">About</a>'
                '<a href="/about#team">About Team</a>'
                '<a href="/blog/post">Post</a>'
                '<a href="/secret">Secret</a>'
                '<a href="/redirect-secret">Redirect Secret</a>'
                '<a href="/missing">Missing</a>'
                '<a href="/restricted">Restricted</a>'
                '<a href="/api-data">JSON</a>'
                '<a href="/report.pdf">PDF</a>'
                '<a href="https://external.example.org/info">External</a>'
                "</body></html>"
            ),
            "/about": _html(
                "<html><head><title>About Us</title></head><body>"
                "<p>Hub and authority link details.</p>"
                '<a href="/">Home</a>'
                '<a href="/deep">Deep Page</a>'
                "</body></html>"
            ),
            "/blog/post": _html(
                "<html><head><title>Graph Notes</title></head><body>"
                "<p>Crawling engines analyze hyperlinks inside a website.</p>"
                '<a href="/about">About</a>'
                "</body></html>"
            ),
            "/deep": _html(
                "<html><head><title>Depth Two</title></head><body>"
                "<p>Reached at depth 2.</p>"
                '<a href="/too-deep">Depth Three</a>'
                "</body></html>"
            ),
            "/too-deep": _html(
                "<html><head><title>Too Deep</title></head><body>Should not crawl.</body></html>"
            ),
            "/secret": _html(
                "<html><head><title>Secret</title></head><body>Disallowed by robots.txt.</body></html>"
            ),
            "/redirect-secret": lambda: (302, "text/plain", b"", {"Location": "/secret"}),
            "/restricted": lambda: (403, "text/plain", b"Forbidden", {}),
            "/api-data": lambda: (200, "application/json", b'{"ok": true}', {}),
        }

        server, port = _start_test_server(routes)
        base = f"http://127.0.0.1:{port}"
        try:
            with mock.patch.object(
                parser_mod,
                "validate_public_url",
                side_effect=lambda u, default_scheme=None: parser_mod.normalize_url(u, default_scheme=default_scheme),
            ):
                job = crawler_mod.SiteCrawlJob(f"{base}/", max_pages=20, max_depth=2, delay_seconds=0.5)
                job.effective_delay = 0.0  # Keep unit test fast
                job.start()
                job.wait_until_done(timeout=10.0)

            snap = job.get_status_snapshot()
            self.assertEqual(snap["status"], "completed")
            crawled_paths = {p["short_path"]: p for p in snap["pages"]}
            self.assertEqual(set(crawled_paths.keys()), {"/", "/about", "/blog/post", "/deep"})
            self.assertEqual(snap["stats"]["crawled"], 4)
            self.assertNotIn("/too-deep", crawled_paths)
            self.assertNotIn("/secret", crawled_paths)

            # Verify exact directed edges & in/out degrees among crawled pages:
            # / -> /about, /blog/post  (out=2, in=1 from /about)
            # /about -> /, /deep       (out=2, in=2 from / and /blog/post)
            # /blog/post -> /about     (out=1, in=1 from /)
            # /deep -> (none crawled)  (out=0, in=1 from /about)
            self.assertEqual((crawled_paths["/"]["in_degree"], crawled_paths["/"]["out_degree"]), (1, 2))
            self.assertEqual((crawled_paths["/about"]["in_degree"], crawled_paths["/about"]["out_degree"]), (2, 2))
            self.assertEqual((crawled_paths["/blog/post"]["in_degree"], crawled_paths["/blog/post"]["out_degree"]), (1, 1))
            self.assertEqual((crawled_paths["/deep"]["in_degree"], crawled_paths["/deep"]["out_degree"]), (1, 0))
            self.assertEqual(snap["stats"]["edges"], 5)

            # Verify robots.txt blocks (direct and via redirect), 404, 403, non-HTML
            failed_by_url = {f["url"]: f for f in snap["failed_urls"]}
            self.assertIn(f"{base}/secret", failed_by_url)
            self.assertEqual(failed_by_url[f"{base}/secret"]["category"], "blocked")
            self.assertEqual(failed_by_url[f"{base}/missing"]["status_code"], 404)
            self.assertEqual(failed_by_url[f"{base}/restricted"]["status_code"], 403)
            self.assertEqual(failed_by_url[f"{base}/api-data"]["category"], "skipped")

            # Verify external link was recorded on '/' without being crawled
            root_detail = job.get_page_detail(crawled_paths["/"]["node_id"])
            self.assertIsNotNone(root_detail)
            assert root_detail is not None
            self.assertIn("https://external.example.org/info", root_detail["external_links"])

            # Verify stemmed search ("crawled" matches "Crawling" via Porter stem "crawl")
            search_res = export_mod.search_crawled_pages(job, "crawled")
            self.assertEqual(search_res["total_matches"], 1)
            self.assertEqual(search_res["results"][0]["short_path"], "/blog/post")

            phrase_res = export_mod.search_crawled_pages(job, "analyze hyperlinks")
            self.assertEqual(phrase_res["total_matches"], 1)

            empty_search = export_mod.search_crawled_pages(job, "   ")
            self.assertEqual(empty_search["total_matches"], 0)

            # Verify CSV export neutralizes leading '=' in '=Home'
            csv_text = export_mod.export_pages_csv(job).decode("utf-8")
            rows = list(csv.DictReader(io.StringIO(csv_text)))
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[0]["title"], "'=Home")

            # Verify JSON export structure
            json_data = json.loads(export_mod.export_pages_json(job).decode("utf-8"))
            self.assertEqual(len(json_data["pages"]), 4)
            self.assertEqual(len(json_data["graph"]["edges"]), 5)
            self.assertIn("discovered_urls", json_data)

            # Verify URLs and content exports
            urls_txt = export_mod.export_urls_txt(job).decode("utf-8")
            self.assertIn(f"{base}/about", urls_txt)
            content_txt = export_mod.export_content_txt(job).decode("utf-8")
            self.assertIn("Crawling engines analyze hyperlinks", content_txt)
        finally:
            server.shutdown()
            server.server_close()

    def test_seed_redirect_to_different_host_reloads_robots(self) -> None:
        server_b, port_b = _start_test_server({
            "/robots.txt": lambda: (200, "text/plain", b"User-agent: *\nDisallow: /\n", {}),
            "/": _html("<html><head><title>Blocked Target</title></head><body>Secret</body></html>"),
        })
        server_a, port_a = _start_test_server({
            "/robots.txt": lambda: (200, "text/plain", b"User-agent: *\nAllow: /\n", {}),
            "/": lambda: (302, "text/plain", b"", {"Location": f"http://localhost:{port_b}/"}),
        })
        try:
            with mock.patch.object(
                parser_mod,
                "validate_public_url",
                side_effect=lambda u, default_scheme=None: parser_mod.normalize_url(u, default_scheme=default_scheme),
            ):
                job = crawler_mod.SiteCrawlJob(f"http://127.0.0.1:{port_a}/", max_pages=5, max_depth=1)
                job.effective_delay = 0.0
                job.start()
                job.wait_until_done(timeout=10.0)

            snap = job.get_status_snapshot()
            self.assertEqual(snap["allowed_host"], "localhost")
            self.assertEqual(snap["stats"]["crawled"], 0)
            self.assertTrue(any(f["category"] == "blocked" for f in snap["failed_urls"]))
        finally:
            server_a.shutdown()
            server_a.server_close()
            server_b.shutdown()
            server_b.server_close()

    def test_trailing_slash_308_redirect_and_relative_links(self) -> None:
        server, port = _start_test_server({
            "/robots.txt": lambda: (404, "text/plain", b"Not Found", {}),
            "/": _html('<a href="/section">Section</a><a href="/section/">Section slash</a>'),
            "/section": lambda: (308, "text/plain", b"", {"Location": "/section/"}),
            "/section/": _html('<title>Section Index</title><a href="item">Item</a>'),
            "/section/item": _html("<title>Section Item</title><p>Resolved inside /section/.</p>"),
        })
        base = f"http://127.0.0.1:{port}"
        try:
            with mock.patch.object(
                parser_mod,
                "validate_public_url",
                side_effect=lambda u, default_scheme=None: parser_mod.normalize_url(u, default_scheme=default_scheme),
            ):
                job = crawler_mod.SiteCrawlJob(f"{base}/", max_pages=10, max_depth=3)
                job.effective_delay = 0.0
                job.start()
                job.wait_until_done(timeout=10.0)

            snap = job.get_status_snapshot()
            self.assertEqual(snap["status"], "completed")
            paths = {p["short_path"] for p in snap["pages"]}
            self.assertEqual(paths, {"/", "/section/", "/section/item"})
            self.assertEqual(snap["stats"]["failed"], 0)
        finally:
            server.shutdown()
            server.server_close()

    def test_max_pages_and_pause_resume_stop_controls(self) -> None:
        routes: Dict[str, Callable[[], Tuple[int, str, bytes, Dict[str, str]]]] = {
            "/robots.txt": lambda: (404, "text/plain", b"Not Found", {}),
            "/": _html('<a href="/p1">1</a><a href="/p2">2</a><a href="/p3">3</a>'),
            "/p1": _html("<p>One</p>"),
            "/p2": _html("<p>Two</p>"),
            "/p3": _html("<p>Three</p>"),
        }
        server, port = _start_test_server(routes)
        base = f"http://127.0.0.1:{port}"
        try:
            with mock.patch.object(
                parser_mod,
                "validate_public_url",
                side_effect=lambda u, default_scheme=None: parser_mod.normalize_url(u, default_scheme=default_scheme),
            ):
                # Max pages cap
                capped = crawler_mod.SiteCrawlJob(f"{base}/", max_pages=2, max_depth=2)
                capped.effective_delay = 0.0
                capped.start()
                capped.wait_until_done(timeout=10.0)
                self.assertEqual(len(capped.pages), 2)
                self.assertEqual(capped.status, "completed")

                # Pause -> resume -> stop lifecycle
                controlled = crawler_mod.SiteCrawlJob(f"{base}/", max_pages=10, max_depth=2, delay_seconds=1.5)
                controlled.start()
                time.sleep(0.1)
                self.assertTrue(controlled.pause())
                self.assertEqual(controlled.status, "paused")
                self.assertTrue(controlled.resume())
                self.assertEqual(controlled.status, "running")
                self.assertTrue(controlled.stop())
                controlled.wait_until_done(timeout=5.0)
                self.assertEqual(controlled.status, "stopped")
        finally:
            server.shutdown()
            server.server_close()

    def test_route_handler_validation(self) -> None:
        self.assertIsNone(export_mod.handle_site_crawler_get("/api/site-crawler/unknown", {}))
        self.assertIsNone(export_mod.handle_site_crawler_post("/api/site-crawler/unknown", {}))

        bad_job = export_mod.handle_site_crawler_get("/api/site-crawler/status", {"job_id": ["../etc"]})
        assert bad_job is not None
        self.assertEqual(bad_job[0], 400)

        missing_job = export_mod.handle_site_crawler_get("/api/site-crawler/status", {"job_id": ["a" * 32]})
        assert missing_job is not None
        self.assertEqual(missing_job[0], 404)

        bad_nan = export_mod.handle_site_crawler_post(
            "/api/site-crawler/start",
            {"url": "https://example.com", "delay_seconds": "nan"},
        )
        assert bad_nan is not None
        self.assertEqual(bad_nan[0], 400)

        bad_local = export_mod.handle_site_crawler_post(
            "/api/site-crawler/start",
            {"url": "http://127.0.0.1:3000"},
        )
        assert bad_local is not None
        self.assertEqual(bad_local[0], 400)


if __name__ == "__main__":
    unittest.main()

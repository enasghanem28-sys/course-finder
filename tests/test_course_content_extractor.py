"""
Unit tests for the adaptive course educational content, video, and transcript extractor.
Verifies:
- Safe URL/embed validation (official YouTube/Vimeo embeds & trusted HTTPS MP4s only)
- Encoding fallback (UTF-8 + Windows-1252 smart punctuation preservation)
- WebVTT/SRT parsing for both English and Arabic captions verbatim
- Coursera __APOLLO_STATE__ extraction (Arabic & English modules/lessons, honest gating)
- Udacity __NEXT_DATA__ extraction (parts, lessons, projects, about text)
- edX & Harvard PLL static HTML section extraction (stops before footers/recommendations)
- Non-destructive SQLite persistence & metadata preservation
- Inverted index searchability inside extracted transcripts and readings
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ir_engine.course_content_extractor import (
    apply_educational_content_to_course,
    decode_bytes_with_fallback,
    extract_coursera_content,
    extract_edx_content,
    extract_harvard_pll_content,
    extract_udacity_content,
    parse_vtt_or_srt_transcript,
    validate_direct_video_url,
    validate_embed_url,
    validate_safe_fetch_url,
    youtube_embed_from_id,
)
from ir_engine.database import DatabaseManager
from ir_engine.inverted_index import InvertedIndex
from ir_engine.preprocessing import build_processed_document_text


class TestCourseContentExtractor(unittest.TestCase):
    def test_validate_safe_fetch_url(self) -> None:
        self.assertEqual(
            validate_safe_fetch_url("https://ocw.mit.edu/courses/6-006/#top"),
            "https://ocw.mit.edu/courses/6-006/",
        )
        with self.assertRaises(ValueError):
            validate_safe_fetch_url("http://ocw.mit.edu/courses/6-006/")
        with self.assertRaises(ValueError):
            validate_safe_fetch_url("https://127.0.0.1/admin")
        with self.assertRaises(ValueError):
            validate_safe_fetch_url("https://evil.example.com/course")
        with self.assertRaises(ValueError):
            validate_safe_fetch_url("https://user:pass@ocw.mit.edu/course")

    def test_validate_embed_url_and_xss_blocking(self) -> None:
        self.assertEqual(
            validate_embed_url("https://www.youtube.com/embed/HtSuA80QTyo?rel=0"),
            "https://www.youtube.com/embed/HtSuA80QTyo",
        )
        self.assertEqual(
            validate_embed_url("https://www.youtube-nocookie.com/embed/kMzH3tfP6f8"),
            "https://www.youtube.com/embed/kMzH3tfP6f8",
        )
        self.assertEqual(
            validate_embed_url("https://player.vimeo.com/video/12345678"),
            "https://player.vimeo.com/video/12345678",
        )
        self.assertEqual(youtube_embed_from_id("HtSuA80QTyo"), "https://www.youtube.com/embed/HtSuA80QTyo")
        self.assertEqual(youtube_embed_from_id("bad"), "")
        # Reject channels, javascript:, data:, and untrusted hosts.
        self.assertEqual(validate_embed_url("https://www.youtube.com/user/edxonline"), "")
        self.assertEqual(validate_embed_url("javascript:alert(1)"), "")
        self.assertEqual(validate_embed_url("data:text/html,<script>alert(1)</script>"), "")
        self.assertEqual(validate_embed_url("https://evil.example.com/embed/HtSuA80QTyo"), "")

    def test_validate_direct_video_url(self) -> None:
        self.assertEqual(
            validate_direct_video_url("http://www.archive.org/download/MIT6/lec01.mp4"),
            "https://www.archive.org/download/MIT6/lec01.mp4",
        )
        self.assertEqual(
            validate_direct_video_url("https://see.stanford.edu/videos/courses/see/CS106B/CS106B-lecture01.mp4"),
            "https://see.stanford.edu/videos/courses/see/CS106B/CS106B-lecture01.mp4",
        )
        self.assertEqual(validate_direct_video_url("https://untrusted.example.com/video.mp4"), "")
        self.assertEqual(validate_direct_video_url("https://see.stanford.edu/page.html"), "")

    def test_decode_bytes_with_cp1252_fallback(self) -> None:
        raw_cp1252 = b"<p>We\x92re going to learn algorithms.</p>"
        decoded, enc = decode_bytes_with_fallback(raw_cp1252, "text/html")
        self.assertEqual(enc, "cp1252")
        self.assertIn("We’re going to learn algorithms.", decoded)

        raw_ar_utf8 = "مرحبا بكم في دورة الذكاء الاصطناعي".encode("utf-8")
        decoded_ar, enc_ar = decode_bytes_with_fallback(raw_ar_utf8, "text/html; charset=utf-8")
        self.assertEqual(enc_ar, "utf-8")
        self.assertEqual(decoded_ar, "مرحبا بكم في دورة الذكاء الاصطناعي")

    def test_parse_vtt_english_and_arabic_verbatim(self) -> None:
        vtt_en = """WEBVTT

00:00:00.050 --> 00:00:02.000
<v Professor>Welcome to Algorithms.</v>

00:00:02.000 --> 00:00:05.000
Today we study peak finding in one dimension.
"""
        parsed_en = parse_vtt_or_srt_transcript(vtt_en)
        self.assertEqual(parsed_en["cues_count"], 2)
        self.assertIn("Welcome to Algorithms.", parsed_en["text"])
        self.assertIn("peak finding in one dimension.", parsed_en["text"])

        srt_ar = """1
00:00:01,000 --> 00:00:04,000
مرحبا بكم في المحاضرة الأولى عن هياكل البيانات.

2
00:00:04,500 --> 00:00:08,000
سنتعلم الأشجار الثنائية والخوارزميات الأساسية.
"""
        parsed_ar = parse_vtt_or_srt_transcript(srt_ar)
        self.assertEqual(parsed_ar["cues_count"], 2)
        self.assertIn("المحاضرة الأولى عن هياكل البيانات", parsed_ar["text"])
        self.assertIn("الأشجار الثنائية", parsed_ar["text"])

    def test_coursera_apollo_state_arabic_and_honest_gating(self) -> None:
        apollo = {
            "DescriptionPage_CoursePage:c1": {
                "__typename": "DescriptionPage_CoursePage",
                "primaryLanguages": ["ar"],
                "subtitleLanguages": ["ar", "en"],
                "material": [{"__ref": "DescriptionPage_WeeklyMaterial:w1"}],
            },
            "DescriptionPage_WeeklyMaterial:w1": {
                "__typename": "DescriptionPage_WeeklyMaterial",
                "name": "ما الذكاء الاصطناعي؟",
                "description": "مقدمة الأسبوع الأول",
                "lectures": [{"__ref": "DescriptionPage_WeeklyMaterialItem:l1"}],
                "assessments": [],
            },
            "DescriptionPage_WeeklyMaterialItem:l1": {
                "__typename": "DescriptionPage_WeeklyMaterialItem",
                "name": "التعلم الآلي",
                "typeName": "LECTURE",
                "duration": "PT6M5S",
            },
            "DescriptionPage_Faq:f1": {
                "__typename": "DescriptionPage_Faq",
                "question": {"cmlValue": "<co-content><text>هل توجد شهادة؟</text></co-content>"},
                "answer": {"cmlValue": "<co-content><text>نعم عند إتمام الدورة.</text></co-content>"},
            },
        }
        html = f"<html><script>window.__APOLLO_STATE__ = {json.dumps(apollo, ensure_ascii=False)};</script></html>"
        payload = extract_coursera_content("https://www.coursera.org/learn/ai-for-everyone-ar", raw_html=html)
        self.assertEqual(payload["extraction_strategy"], "coursera_apollo_state")
        self.assertEqual(len(payload["modules"]), 1)
        self.assertEqual(payload["modules"][0]["title"], "ما الذكاء الاصطناعي؟")
        lesson = payload["modules"][0]["lessons"][0]
        self.assertEqual(lesson["title"], "التعلم الآلي")
        self.assertEqual(lesson["duration"], "6m 5s")
        self.assertFalse(lesson["is_accessible"])
        self.assertEqual(payload["videos"], [])
        self.assertEqual(len(payload["readings"]), 1)
        self.assertIn("نعم عند إتمام الدورة", payload["readings"][0]["content_text"])

    def test_udacity_next_data_extraction(self) -> None:
        nd = {
            "props": {
                "pageProps": {
                    "staticProgramAboutSectionProps": {
                        "aboutText": "This program teaches practical distributed systems engineering with hands-on projects."
                    },
                    "staticProgramOutlineSectionProps": {
                        "parts": [
                            {
                                "title": "Foundations",
                                "summary": "Learn core architecture patterns.",
                                "lessons": [
                                    {"title": "Intro", "summary": "Workspace setup.", "isProjectLesson": False},
                                    {"title": "Capstone", "summary": "Build a service.", "isProjectLesson": True},
                                ],
                            }
                        ]
                    },
                }
            }
        }
        html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(nd)}</script></html>'
        payload = extract_udacity_content("https://www.udacity.com/course/sample--nd100", raw_html=html)
        self.assertEqual(payload["extraction_strategy"], "udacity_next_data")
        self.assertEqual(len(payload["modules"]), 1)
        self.assertEqual(payload["modules"][0]["lessons"][1]["type"], "project")
        self.assertEqual(len(payload["readings"]), 1)

    def test_edx_and_harvard_pll_stop_before_footer(self) -> None:
        html = """
        <html><body><main>
          <h2>About this course</h2>
          <p>This course introduces algorithmic thinking, data structures, C, Python, SQL, and web development for majors and non-majors alike.</p>
          <h2>You may also like</h2>
          <p>Unrelated promotional course recommendation that should never be extracted.</p>
          <iframe src="https://www.googletagmanager.com/ns.html?id=GTM-123"></iframe>
          <iframe src="https://www.youtube.com/embed/8mAITcNt710"></iframe>
        </main></body></html>
        """
        pll = extract_harvard_pll_content("https://pll.harvard.edu/course/cs50-test", raw_html=html)
        self.assertEqual(len(pll["readings"]), 1)
        self.assertNotIn("Unrelated promotional", pll["readings"][0]["content_text"])
        self.assertEqual(len(pll["videos"]), 1)
        self.assertEqual(pll["videos"][0]["embed_url"], "https://www.youtube.com/embed/8mAITcNt710")

        edx_html = """
        <html><body><main>
          <h2>What you'll learn</h2>
          <p>Master computational thinking, recursion, sorting algorithms, graph traversal, and complexity analysis in Python.</p>
          <h2>Compare related courses</h2>
          <p>Promotional comparison widget content excluded.</p>
        </main></body></html>
        """
        edx = extract_edx_content("https://www.edx.org/learn/cs/test", raw_html=edx_html)
        self.assertEqual(len(edx["readings"]), 1)
        self.assertNotIn("Promotional comparison", edx["readings"][0]["content_text"])

    def test_database_metadata_preservation_and_transcript_indexing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db = DatabaseManager(Path(tmpdir) / "test.db")
            course = {
                "course_id": "TEST-1",
                "title": "Algorithms Course",
                "description": "Short original description.",
                "original_content": "Short original description.",
                "category": "Algorithms",
                "subcategory": "Core CS",
                "topics": ["Algorithms"],
                "skills": ["Python"],
                "learning_objectives": [],
                "syllabus": [],
                "provider": "MIT OpenCourseWare",
                "course_url": "https://ocw.mit.edu/courses/test-1/",
                "rating": 4.9,
                "review_count": 120,
                "enrolled_students": 5000,
                "price": "Free",
                "duration": "12 weeks",
                "language": "English",
            }
            db.upsert_courses([course])
            payload = {
                "modules": [
                    {
                        "module_number": 1,
                        "title": "Course Lectures",
                        "description": "",
                        "lessons": [
                            {
                                "lesson_number": 1,
                                "title": "Lecture 1: Peak Finding",
                                "type": "video",
                                "description": "Binary search variant.",
                                "is_accessible": True,
                            }
                        ],
                    }
                ],
                "readings": [
                    {
                        "title": "Syllabus",
                        "url": "https://ocw.mit.edu/courses/test-1/pages/syllabus/",
                        "content_text": "Grading covers problem sets and asymptotic notation.",
                        "language": "English",
                    }
                ],
                "videos": [
                    {
                        "id": "yt-HtSuA80QTyo",
                        "title": "Lecture 1: Peak Finding",
                        "lesson_title": "Lecture 1: Peak Finding",
                        "module_title": "Course Lectures",
                        "embed_url": "https://www.youtube.com/embed/HtSuA80QTyo",
                        "direct_url": "",
                        "source_page_url": "https://ocw.mit.edu/courses/test-1/",
                        "provider": "youtube",
                        "is_playable": True,
                        "has_transcript": True,
                        "access_status": "public",
                    }
                ],
                "transcripts": [
                    {
                        "video_id": "yt-HtSuA80QTyo",
                        "lesson_title": "Lecture 1: Peak Finding",
                        "language": "en",
                        "format": "vtt",
                        "source_url": "https://ocw.mit.edu/courses/test-1/lec1.vtt",
                        "text": "Today we introduce karatsuba multiplication inside the lecture transcript.",
                        "cues_count": 1,
                    }
                ],
                "extraction_strategy": "ocw_sitemap_data_json_vtt",
                "content_coverage": {"modules_count": 1, "lessons_count": 1, "readings_count": 1, "playable_videos_count": 1, "transcripts_count": 1},
                "content_extracted_at": "2026-12-24T00:00:00+00:00",
                "content_notes": [],
            }
            updated = dict(course)
            apply_educational_content_to_course(updated, payload)
            search_txt = build_processed_document_text(updated)
            ok = db.update_course_educational_content(
                course_id="TEST-1",
                modules=updated["modules"],
                readings=updated["readings"],
                videos=updated["videos"],
                transcripts=updated["transcripts"],
                content_metadata=updated["content_metadata"],
                search_content=search_txt,
            )
            self.assertTrue(ok)

            loaded = db.get_course_by_id("TEST-1")
            assert loaded is not None
            # Original metadata must stay 100% intact.
            self.assertEqual(loaded["title"], "Algorithms Course")
            self.assertEqual(loaded["description"], "Short original description.")
            self.assertEqual(loaded["rating"], 4.9)
            self.assertEqual(loaded["review_count"], 120)
            self.assertEqual(loaded["enrolled_students"], 5000)
            self.assertEqual(loaded["price"], "Free")
            self.assertEqual(loaded["duration"], "12 weeks")
            self.assertEqual(len(loaded["videos"]), 1)
            self.assertEqual(len(loaded["transcripts"]), 1)

            # Inverted index must find terms inside transcripts and readings.
            idx = InvertedIndex()
            idx.build([loaded])
            res_tr = idx.inspect_term("karatsuba")
            self.assertEqual(res_tr["df"], 1)
            self.assertIn("transcripts", res_tr["postings"][0]["fields"])
            res_rd = idx.inspect_term("asymptotic")
            self.assertEqual(res_rd["df"], 1)
            self.assertIn("readings", res_rd["postings"][0]["fields"])


if __name__ == "__main__":
    unittest.main()

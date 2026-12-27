"""
Standalone Seed Module for Lecture 9: Link Analysis (PageRank & HITS).

Adds the complete 23-slide lecture PDF (/assets/aistudio/09-_lect_Link_Analysis_6e64572e.pdf)
as an additional educational source in the existing Course Finder SQLite catalog without
modifying any existing courses, schemas, ranking algorithms, or UI layouts.

All content, formulas, examples, and exercises are taken faithfully from the attached PDF.
Exact worked-example fractions are verified directly against ir_engine.link_analysis.
No external course URLs or video links are invented.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .database import DatabaseManager
from .link_analysis import (
    LECTURE_GRAPHS,
    build_adjacency,
    format_fraction,
    initialize_pagerank_fractions,
)
from .preprocessing import build_processed_document_text, detect_language

LECTURE_COURSE_ID = "LECT-LINK-ANALYSIS-9"
LECTURE_PDF_URL = "/assets/aistudio/09-_lect_Link_Analysis_6e64572e.pdf"


def _compute_exact_steps(graph_key: str, iterations: int) -> List[Dict[str, str]]:
    """Compute exact rational PageRank weights using the lecture formula via link_analysis."""
    g = LECTURE_GRAPHS[graph_key]
    nodes: List[str] = g["nodes"]
    edges: List[List[str]] = g["edges"]
    out_links, in_links = build_adjacency(nodes, edges)
    cur = initialize_pagerank_fractions(nodes)
    rows: List[Dict[str, str]] = [
        {"Step": "Start", **{n: format_fraction(cur[n]) for n in nodes}}
    ]
    for step in range(1, iterations + 1):
        nxt = {
            v: sum(cur[u] / len(out_links[u]) for u in in_links[v])
            for v in nodes
        }
        rows.append({"Step": f"Iteration {step}", **{n: format_fraction(nxt[n]) for n in nodes}})
        cur = nxt
    return rows


def _format_table_text(nodes: List[str], rows: List[Dict[str, str]]) -> str:
    header = " | ".join(["Step"] + nodes)
    sep = " | ".join(["---"] * (len(nodes) + 1))
    body = [" | ".join([r["Step"]] + [r[n] for n in nodes]) for r in rows]
    return "\n".join([header, sep] + body)


def build_lecture_9_course() -> Dict[str, Any]:
    """Build the complete verbatim Lecture 9 course record using the existing Course model."""
    now_iso = datetime.now(timezone.utc).isoformat()
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    five_rows = _compute_exact_steps("five_page", 2)
    eight_rows = _compute_exact_steps("eight_page", 2)
    assign_rows = _compute_exact_steps("assignment", 3)

    five_table = _format_table_text(LECTURE_GRAPHS["five_page"]["nodes"], five_rows)
    eight_table = _format_table_text(LECTURE_GRAPHS["eight_page"]["nodes"], eight_rows)
    assign_table = _format_table_text(LECTURE_GRAPHS["assignment"]["nodes"], assign_rows)

    description = (
        "Link Analysis – Lecture 9: PageRank & HITS: how search engines decide which pages matter.\n\n"
        "Complete 23-slide lecture covering: introduction to link analysis, web graphs (pages as nodes and "
        "hyperlinks as directed edges), navigational links vs. content links, link analysis ranking as votes "
        "of confidence, applications of link analysis (crawling, ranking, classification), authorities and hubs, "
        "bipartite graphs, popularity-based ranking vs. link quality, link spam (link farms), term spam "
        "(keyword repetition and hidden text), Google's solution to spam, query-independent ranking (PageRank) "
        "vs. query-dependent ranking (HITS), combining PageRank with text relevance (TF-IDF), the iterative "
        "PageRank equation w_v = sum_{u->v} (1 / d_out(u)) * w_u initialized to 1/n, worked 5-page and 8-page "
        "examples, equilibrium convergence checks, and the 4-page / 8-link assignment for 3 iterations."
    )

    modules: List[Dict[str, Any]] = [
        {
            "module_number": 1,
            "title": "Introduction to Link Analysis & Web Graphs (Slides 1–6)",
            "description": "Web graph representation, two kinds of links, vote-of-confidence ranking, and link analysis uses.",
            "lessons": [
                {
                    "lesson_number": 1,
                    "title": "Slide 1 — Link Analysis (Lecture 9): PageRank & HITS",
                    "type": "lecture",
                    "description": "PageRank & HITS: how search engines decide which pages matter.",
                    "content_text": "Link Analysis\nLecture 9\nPageRank & HITS: how search engines decide which pages matter",
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 2,
                    "title": "Slide 2 — What is link analysis?",
                    "type": "lecture",
                    "description": "The web is a graph: pages are nodes and hyperlinks are directed edges.",
                    "content_text": (
                        "What is link analysis?\n"
                        "- The web is a graph: Pages are nodes and hyperlinks are edges.\n"
                        "- Links carry information: A link says: \"this other page is worth a look\".\n"
                        "- Link analysis: Studying the link structure to make web search better.\n"
                        "Example graph: Nodes P1, P2, P3, P4, P5 with directed edges P1 -> P3, P2 -> P3, P3 -> P4, P3 -> P5, P5 -> P2.\n"
                        "Legend: circle = web page (node), arrow = link (edge)."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 3,
                    "title": "Slide 3 — Two kinds of links: Navigational vs. Content",
                    "type": "lecture",
                    "description": "Navigational links carry little ranking value; content links carry high ranking value.",
                    "content_text": (
                        "Two kinds of links:\n"
                        "1. Navigational links: Help the reader move around inside a site, e.g. \"Back to home\" or \"Next page\". "
                        "Example: a \"Home\" button in a menu. Little ranking value.\n"
                        "2. Content links: Point to pages whose content adds to this page, usually on the same topic and of high quality. "
                        "Example: an article linking to its source. High ranking value."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 4,
                    "title": "Slide 4 — Link analysis ranking",
                    "type": "lecture",
                    "description": "A link is a vote of confidence: p recommends q, so q gains authority.",
                    "content_text": (
                        "Link analysis ranking — A link is a vote of confidence:\n"
                        "p -> q (p recommends q). So q gains authority. Works on any graph: Web, Twitter, Facebook...\n"
                        "1. Model the data as a graph. Pages, users or posts are nodes.\n"
                        "2. Read each edge p to q as a recommendation. p says \"q is important\".\n"
                        "3. Give every node an authority score. Computed from the whole graph of recommendations."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 5,
                    "title": "Slide 5 — What is link analysis used for?",
                    "type": "lecture",
                    "description": "Crawling, Ranking, and Classification.",
                    "content_text": (
                        "What is link analysis used for?\n"
                        "- Crawling: Which pages should we download and add to the collection?\n"
                        "- Ranking: In what order do we show the pages that match a query?\n"
                        "- Classification: Which topic or category does a page belong to?"
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 6,
                    "title": "Slide 6 — Not all pages are equal",
                    "type": "lecture",
                    "description": "A very well-connected page vs. an almost isolated one.",
                    "content_text": (
                        "Not all pages are equal:\n"
                        "What is the simplest way to measure the importance of a page?\n"
                        "First idea: count how many pages link to it (its in-links). Simple, but is it enough? Next slides."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
            ],
        },
        {
            "module_number": 2,
            "title": "Authorities, Hubs, Bipartite Graphs & Popularity Ranking (Slides 7–9)",
            "description": "Authorities (in-degree), Hubs (out-degree), bipartite structure, and why link quality matters.",
            "lessons": [
                {
                    "lesson_number": 1,
                    "title": "Slide 7 — Authorities and hubs",
                    "type": "lecture",
                    "description": "Authority is measured by in-degree; Hub is measured by out-degree.",
                    "content_text": (
                        "Authorities and hubs:\n"
                        "- Authority: Page A is trusted, useful page on a topic. Measured by in-degree: links pointing in.\n"
                        "- Hub: Page H is an index page with many useful links. Measured by out-degree: links going out."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 2,
                    "title": "Slide 8 — Hubs and authorities form a bipartite graph",
                    "type": "lecture",
                    "description": "Mutual reinforcement between hubs and authorities in a bipartite graph.",
                    "content_text": (
                        "Hubs and authorities form a bipartite graph:\n"
                        "Hubs point OUT to many pages. Authorities receive links IN from many hubs.\n"
                        "Good hubs point to good authorities, and good authorities are pointed to by good hubs."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 3,
                    "title": "Slide 9 — Rank by popularity",
                    "type": "lecture",
                    "description": "Counting incoming links equally fails to distinguish low-quality vs. high-quality sources.",
                    "content_text": (
                        "Rank by popularity:\n"
                        "Idea: the more links point to a page, the better (more popular) the page.\n"
                        "Comparison: X (3 links from low-quality pages) = Y (3 links from high-quality pages).\n"
                        "Problem: every link counts the same, so X and Y look equal. Better: a link from an important page is worth more. "
                        "Good authorities are pointed to by good authorities (a recursive definition)."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
            ],
        },
        {
            "module_number": 3,
            "title": "Link Spam, Term Spam & Google's Solution (Slides 10–12)",
            "description": "Link farms, hidden repeated keywords, copied pages, and how PageRank resists spam.",
            "lessons": [
                {
                    "lesson_number": 1,
                    "title": "Slide 10 — Link spam (Link farm)",
                    "type": "lecture",
                    "description": "Artificially boosting PageRank through fake backlink networks.",
                    "content_text": (
                        "Link spam:\n"
                        "- What is it? Building link structures that artificially boost the PageRank of one page.\n"
                        "- Goal: Get many external backlinks, so search engines think the page is popular and authoritative.\n"
                        "- Why it hurts: Pages look important without earning it.\n"
                        "Diagram: A \"link farm\" where 8 outer spam pages point inward to one Target page."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 2,
                    "title": "Slide 11 — Term spam",
                    "type": "lecture",
                    "description": "Manipulating page words via hidden keyword repetition or invisible copied content.",
                    "content_text": (
                        "Term spam:\n"
                        "Manipulating the words on a page so a search engine wrongly thinks it is very relevant to a topic.\n"
                        "1. Repeat a word. Write \"movie\" 1,000 times and set the text color to the background color, so only search engines see it.\n"
                        "2. Copy the top result's contents. Search \"movie\", copy the #1 page into your page, and make the copy invisible.\n"
                        "Hidden text: same color as the background. Search engine sees \"movie\" x1000; but visitors see nothing."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 3,
                    "title": "Slide 12 — Google's solution to spam",
                    "type": "lecture",
                    "description": "Spam tricks -> PageRank -> Trusted ranking (harder to fool).",
                    "content_text": (
                        "Google's solution to spam:\n"
                        "Spam tricks (Fake words and fake links) -> PageRank (Importance from the link structure) -> Trusted ranking (Harder to fool).\n"
                        "PageRank measures the importance of web pages using link analysis. To rank high you need links from pages that are already important, "
                        "which is much harder to fake than adding words."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
            ],
        },
        {
            "module_number": 4,
            "title": "Query-Independent vs. Query-Dependent Ranking & PageRank Algorithm (Slides 13–17)",
            "description": "PageRank vs. HITS, combining PageRank with TF-IDF, bubble example, and iterative formula.",
            "lessons": [
                {
                    "lesson_number": 1,
                    "title": "Slide 13 — Two types of connectivity-based ranking",
                    "type": "lecture",
                    "description": "Query-independent (PageRank) vs. Query-dependent (HITS).",
                    "content_text": (
                        "Two types of connectivity-based ranking:\n"
                        "- Query-independent: One quality score per page, with no specific query. Computed once, ahead of time. "
                        "Web graph -> Score. Example: PageRank Algorithm.\n"
                        "- Query-dependent: Score measures quality and relevance to the given query, for some of the pages. "
                        "Query + graph -> Score. Example: HITS Algorithm."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 2,
                    "title": "Slide 14 — PageRank algorithm",
                    "type": "lecture",
                    "description": "Query-independent link analysis combined with TF-IDF at query time.",
                    "content_text": (
                        "PageRank algorithm (Query-independent link analysis):\n"
                        "- Every page gets a score without any query.\n"
                        "- At query time the score is combined with text relevance (e.g. TF-IDF) to rank matching documents."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 3,
                    "title": "Slide 15 — PageRank: the big picture",
                    "type": "lecture",
                    "description": "1. Analyse links once -> 2. A user searches -> 3. Rank the matches (PageRank + TF-IDF).",
                    "content_text": (
                        "PageRank: the big picture:\n"
                        "1. Analyse links once: Give every page a score. No query is needed.\n"
                        "2. A user searches: Find the pages that match the query.\n"
                        "3. Rank the matches: Combine PageRank with text relevance (TF-IDF).\n"
                        "Why it is great: it separates high-quality from low-quality pages, and the costly link analysis is done once, "
                        "then reused for every query. Used by Google."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 4,
                    "title": "Slide 16 — PageRank: example",
                    "type": "lecture",
                    "description": "Why node C (34.3) with one link from B (38.4) outranks E (8.1).",
                    "content_text": (
                        "PageRank: example (bubble sizes proportional to PageRank):\n"
                        "Values: B = 38.4, C = 34.3, E = 8.1, D = 3.9, F = 3.9, A = 3.3, unlinked purple pages = 1.6 each.\n"
                        "- Bigger bubble = higher PageRank.\n"
                        "- C has one in-link, but it comes from important B, so C is bigger than E.\n"
                        "- Pages nobody links to keep the lowest score (1.6)."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 5,
                    "title": "Slide 17 — Computing PageRank by iteration",
                    "type": "lecture",
                    "description": "Exact PageRank update formula initialized to 1/n until convergence.",
                    "content_text": (
                        "Computing PageRank by iteration:\n"
                        "Initialize all PageRank weights to 1/n.\n"
                        "Repeat:\n"
                        "    w_v = sum_{u -> v} (1 / d_out(u)) * w_u\n"
                        "Until the weights do not change (Convergence).\n\n"
                        "Flowchart: Start: w = 1/n -> Update every weight -> Still changing? (yes -> loop; no -> Converged).\n"
                        "This process converges: the values settle down."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
            ],
        },
        {
            "module_number": 5,
            "title": "Worked Examples, Convergence & Assignment (Slides 18–23)",
            "description": "Exact fraction iterations for the 5-page graph, 8-page graph, equilibrium convergence test, and 4-page / 8-link assignment.",
            "lessons": [
                {
                    "lesson_number": 1,
                    "title": "Slides 18–19 — Worked example: Graph with 5 pages",
                    "type": "lecture",
                    "description": "Step-by-step PageRank update rules for v1..v5 (Start, Iteration 1, Iteration 2).",
                    "content_text": (
                        "Worked example: Graph with 5 pages (v1, v2, v3, v4, v5).\n"
                        "Directed edges: v1->v2, v1->v3, v2->v5, v3->v2, v4->v1, v4->v2, v4->v3, v5->v1, v5->v4.\n"
                        "Update rule (who links to each page? Page 4 links to 3 pages, so each gets 1/3 of w4):\n"
                        "  w1 = (1/3)*w4 + (1/2)*w5\n"
                        "  w2 = (1/2)*w1 + w3 + (1/3)*w4\n"
                        "  w3 = (1/2)*w1 + (1/3)*w4\n"
                        "  w4 = (1/2)*w5\n"
                        "  w5 = w2\n\n"
                        f"{five_table}\n\n"
                        "The total stays 1 after every step."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 2,
                    "title": "Slides 20–21 — PageRank on a bigger graph (8 pages)",
                    "type": "lecture",
                    "description": "Fluid-flow PageRank update on nodes A–H from Start through Iteration 2.",
                    "content_text": (
                        "PageRank on a bigger graph (8 pages: A, B, C, D, E, F, G, H).\n"
                        "Start: all 8 pages have PageRank 1/8. Think of it as a fluid: the total stays 1 and flows along the links.\n"
                        "Edges: A->B, A->C, B->D, B->E, C->F, C->G, D->A, D->H, E->A, E->H, F->A, G->A, H->A.\n"
                        "One update step:\n"
                        "  WA = (1/2)*(1/8) (D) + (1/2)*(1/8) (E) + (1/8) (F) + (1/8) (G) + (1/8) (H) = 4/8 = 1/2\n"
                        "  WB = (1/2)*(1/8) (from A) = 1/16\n"
                        "  WC = (1/2)*(1/8) (from A) = 1/16\n\n"
                        f"{eight_table}"
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 3,
                    "title": "Slide 22 — Convergence: when do we stop?",
                    "type": "lecture",
                    "description": "Equilibrium weights (4/13, 2/13, 2/13, 1/13 each) and the two convergence checks.",
                    "content_text": (
                        "Convergence: when do we stop?\n"
                        "8-page graph equilibrium weights:\n"
                        "  A = 4/13, B = 2/13, C = 2/13, D = 1/13, E = 1/13, F = 1/13, G = 1/13, H = 1/13\n"
                        "Equilibrium test — two checks:\n"
                        "1. The values sum to 1: 4/13 + 2/13 + 2/13 + 5 * (1/13) = 1\n"
                        "2. One more update changes nothing: The same values come back."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
                {
                    "lesson_number": 4,
                    "title": "Slide 23 — Assignment: 4 pages, 8 directed links (3 iterations)",
                    "type": "project",
                    "description": "Apply PageRank for 3 iterations to links: 0 1, 0 2, 0 3, 1 2, 1 3, 2 0, 3 0, 3 2.",
                    "content_text": (
                        "Assignment:\n"
                        "A graph of 4 pages, 8 links as follows: apply PageRank for 3 iterations:\n"
                        "  0 1\n  0 2\n  0 3\n  1 2\n  1 3\n  2 0\n  3 0\n  3 2\n\n"
                        "Out-degrees: d_out(0)=3, d_out(1)=2, d_out(2)=1, d_out(3)=2.\n"
                        "Exact iterative PageRank results (verified using ir_engine.link_analysis):\n\n"
                        f"{assign_table}\n\n"
                        "Every step sums to exactly 1."
                    ),
                    "language": "English",
                    "source_url": LECTURE_PDF_URL,
                    "is_accessible": True,
                    "access_note": "",
                    "videos": [],
                    "transcripts": [],
                },
            ],
        },
    ]

    content_blocks: List[Dict[str, Any]] = [
        {"type": "heading", "level": 2, "text": "Link Analysis – Lecture 9: PageRank & HITS"},
        {
            "type": "paragraph",
            "text": "How search engines decide which pages matter. Complete structured text extracted from the 23-slide lecture PDF.",
        },
        {"type": "heading", "level": 3, "text": "PageRank Iterative Update Formula (Slide 17)"},
        {"type": "code", "text": "Initialize: w_v = 1 / n for every page v\nRepeat:     w_v = sum_{u -> v} (1 / d_out(u)) * w_u\nStop when:  weights do not change (Convergence)"},
        {"type": "heading", "level": 3, "text": "Worked Example: 5-Page Graph (Slides 18–19)"},
        {"type": "table", "rows": [["Step"] + LECTURE_GRAPHS["five_page"]["nodes"]] + [[r["Step"]] + [r[n] for n in LECTURE_GRAPHS["five_page"]["nodes"]] for r in five_rows]},
        {"type": "heading", "level": 3, "text": "Worked Example: 8-Page Graph (Slides 20–21)"},
        {"type": "table", "rows": [["Step"] + LECTURE_GRAPHS["eight_page"]["nodes"]] + [[r["Step"]] + [r[n] for n in LECTURE_GRAPHS["eight_page"]["nodes"]] for r in eight_rows]},
        {"type": "heading", "level": 3, "text": "Equilibrium Check (Slide 22)"},
        {"type": "code", "text": "A = 4/13, B = 2/13, C = 2/13, D = 1/13, E = 1/13, F = 1/13, G = 1/13, H = 1/13\nCheck 1 (sum): 4/13 + 2/13 + 2/13 + 5 * 1/13 = 1\nCheck 2 (fixed point): one more update returns the exact same weights."},
        {"type": "heading", "level": 3, "text": "Assignment: 4 Pages, 8 Links, 3 Iterations (Slide 23)"},
        {"type": "table", "rows": [["Step"] + LECTURE_GRAPHS["assignment"]["nodes"]] + [[r["Step"]] + [r[n] for n in LECTURE_GRAPHS["assignment"]["nodes"]] for r in assign_rows]},
    ]

    formula_reading_text = (
        "Complete Mathematical Formulas & Worked Solutions — Link Analysis (Lecture 9)\n\n"
        "1. PageRank Update Rule (Slide 17)\n"
        "Initialize every page weight to 1 / n.\n"
        "w_v = sum_{u -> v} (1 / d_out(u)) * w_u\n"
        "Repeat until convergence (weights stop changing).\n\n"
        "2. 5-Page Graph Worked Example (Slides 18–19)\n"
        f"{five_table}\n\n"
        "3. 8-Page Graph Worked Example (Slides 20–21)\n"
        f"{eight_table}\n\n"
        "4. Convergence / Equilibrium Check (Slide 22)\n"
        "A = 4/13, B = 2/13, C = 2/13, D = 1/13, E = 1/13, F = 1/13, G = 1/13, H = 1/13\n"
        "Sum check: 4/13 + 2/13 + 2/13 + 5*(1/13) = 1\n"
        "Stability check: one more update returns the exact same values.\n\n"
        "5. Final Assignment: 4 Pages, 8 Directed Links (01, 02, 03, 12, 13, 20, 30, 32) — 3 Iterations (Slide 23)\n"
        f"{assign_table}\n"
    )

    readings: List[Dict[str, Any]] = [
        {
            "title": "Equations, Worked Examples & Assignment Solutions (Slides 17–23)",
            "url": LECTURE_PDF_URL,
            "content_text": formula_reading_text,
            "content_blocks": content_blocks,
            "language": "English",
        }
    ]

    total_lessons = sum(len(m["lessons"]) for m in modules)
    total_content_chars = sum(
        len(les.get("content_text", "")) for m in modules for les in m["lessons"]
    ) + len(formula_reading_text)

    course: Dict[str, Any] = {
        "course_id": LECTURE_COURSE_ID,
        "title": "Link Analysis – Lecture 9: PageRank & HITS",
        "description": description,
        "original_html": "",
        "original_content": description,
        "content_blocks": content_blocks,
        "category": "Information Retrieval",
        "subcategory": "Link Analysis & Web Search",
        "topics": [
            "Link Analysis",
            "Web Graphs",
            "Navigational Links",
            "Content Links",
            "Authorities and Hubs",
            "Bipartite Graphs",
            "Popularity-Based Ranking",
            "Link Spam",
            "Link Farm",
            "Term Spam",
            "Query-Independent Ranking",
            "Query-Dependent Ranking",
            "PageRank Algorithm",
            "HITS Algorithm",
            "TF-IDF",
            "Convergence",
        ],
        "skills": [
            "Web Graph Modeling",
            "In-degree and Out-degree Analysis",
            "Iterative PageRank Calculation",
            "Convergence Equilibrium Checking",
            "Link Spam and Term Spam Identification",
            "Combining PageRank with TF-IDF",
        ],
        "learning_objectives": [
            "Model web pages as nodes and hyperlinks as directed edges.",
            "Distinguish navigational links (little ranking value) from content links (high ranking value).",
            "Explain authorities (in-degree), hubs (out-degree), and their bipartite graph relationship.",
            "Explain why popularity-based link counting differs from recursive link quality.",
            "Identify link spam (link farms), term spam (hidden keyword repetition and invisible copied text), and how PageRank addresses them.",
            "Contrast query-independent ranking (PageRank) with query-dependent ranking (HITS).",
            "Compute PageRank iteratively using w_v = sum_{u->v} (1 / d_out(u)) * w_u starting from 1/n until convergence.",
        ],
        "syllabus": [
            {"module": m["module_number"], "title": m["title"], "description": m["description"]}
            for m in modules
        ],
        "modules": modules,
        "readings": readings,
        "videos": [],
        "transcripts": [],
        "content_metadata": {
            "extraction_strategy": "uploaded_lecture_pdf_slides",
            "content_coverage": {
                "modules_count": len(modules),
                "lessons_count": total_lessons,
                "accessible_lessons_count": total_lessons,
                "readings_count": len(readings),
                "videos_count": 0,
                "playable_videos_count": 0,
                "transcripts_count": 0,
                "total_content_chars": total_content_chars,
                "total_transcript_chars": 0,
                "unavailable_items_count": 0,
            },
            "content_extracted_at": now_iso,
            "content_notes": [
                "Complete 23-slide lecture sourced directly from the uploaded PDF (09-_lect_Link_Analysis_6e64572e.pdf). "
                "Interactive graph visualizations and step-by-step calculators are available on the existing Link Analysis page (/link-analysis). "
                "No video links or external URLs were invented."
            ],
        },
        "prerequisites": "",
        "instructors": [],
        "difficulty": "Intermediate",
        "provider": "Course Lecture Materials (PDF)",
        "platform_logo": "",
        "duration": "",
        "duration_weeks": None,
        "price": "Free",
        "price_amount": None,
        "language": "English",
        "detected_language": detect_language(description),
        "detected_encoding": "utf-8",
        "course_url": LECTURE_PDF_URL,
        "source_url": LECTURE_PDF_URL,
        "canonical_url": LECTURE_PDF_URL,
        "is_synthetic": False,
        "source_type": "lecture",
        "added_at": today_str,
        "recommended": True,
        "rating": None,
        "review_count": None,
        "enrolled_students": None,
        "crawled_at": now_iso,
        "extraction_timestamp": now_iso,
        "course_updated_at": None,
        "content_hash": hashlib.sha256(
            json.dumps([LECTURE_COURSE_ID, description, formula_reading_text], ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "extraction_status": "complete",
        "metadata_availability": {
            "title": True,
            "description": True,
            "syllabus": True,
            "learning_objectives": True,
            "topics": True,
            "skills": True,
            "videos": False,
            "rating": False,
            "enrolled_students": False,
            "duration": False,
        },
    }

    processed = build_processed_document_text(course)
    course["processed_text"] = processed
    course["search_content"] = processed
    return course


def seed_lecture_9(db_path: Path | None = None) -> Dict[str, Any]:
    """Insert or update Lecture 9 in SQLite without touching any existing courses."""
    db = DatabaseManager(db_path) if db_path else DatabaseManager()
    course = build_lecture_9_course()
    result = db.upsert_courses([course])
    return {"course_id": LECTURE_COURSE_ID, **result}


if __name__ == "__main__":
    summary = seed_lecture_9()
    print(json.dumps(summary, indent=2))

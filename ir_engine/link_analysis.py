"""
Link Analysis Module — Lecture 9 (PDF Content Only).

Implements only the concepts, examples, formulas, and exercises explicitly
covered in Lecture 9 (Link Analysis):
  - Web graph representation (pages as nodes, hyperlinks as directed edges)
  - Two kinds of links (navigational links vs. content links)
  - In-degree and out-degree
  - Authorities and hubs (including the bipartite graph)
  - Ranking by popularity vs. link quality
  - Link spam (link farm) and term spam (hidden repeated words / copied page)
  - PageRank algorithm (exact iterative update formula from Slide 17):
        w_v = sum_{u -> v} (1 / d_out(u)) * w_u
        with initial weights w = 1 / n, repeated until convergence
  - HITS algorithm (only what is stated in the lecture: query-dependent,
    Authority measured by in-degree, Hub measured by out-degree)
  - Combining PageRank with text relevance (TF-IDF) by reusing the existing
    RetrievalEngine without duplicating TF-IDF code
  - All lecture exercises (5-page graph, 8-page graph, convergence check,
    and 4-page / 8-link final assignment for 3 iterations)

Written in simple, beginner-friendly Python using only the standard library.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Constants and Safety Limits for User-Submitted Graphs
# ---------------------------------------------------------------------------

MAX_CUSTOM_NODES = 16
MAX_CUSTOM_EDGES = 120
MAX_NODE_LABEL_LENGTH = 20
MAX_ITERATIONS = 60
MAX_CONVERGENCE_ITERATIONS = 200
MAX_EXACT_DENOMINATOR = 10_000_000
CONVERGENCE_TOLERANCE = 1e-6


# ---------------------------------------------------------------------------
# Lecture Graph Definitions (Copied Directly from the PDF Slides)
# ---------------------------------------------------------------------------

LECTURE_GRAPHS: Dict[str, Dict[str, Any]] = {
    # Slide 2: "What is link analysis?" — 5 pages (P1..P5)
    "slide2_web": {
        "id": "slide2_web",
        "title": "Web Graph Example (Slide 2)",
        "slide": 2,
        "description": "Pages are nodes and hyperlinks are directed edges.",
        "nodes": ["P1", "P2", "P3", "P4", "P5"],
        "edges": [
            ["P1", "P3"],
            ["P2", "P3"],
            ["P3", "P4"],
            ["P3", "P5"],
            ["P5", "P2"],
        ],
    },
    # Slide 4: "A link is a vote of confidence"
    "slide4_vote": {
        "id": "slide4_vote",
        "title": "Vote of Confidence (Slide 4)",
        "slide": 4,
        "description": "Edge p to q means p recommends q, so q gains authority.",
        "nodes": ["p", "q"],
        "edges": [["p", "q"]],
    },
    # Slide 7: Authority (5 incoming links)
    "slide7_authority": {
        "id": "slide7_authority",
        "title": "Authority Page (Slide 7)",
        "slide": 7,
        "description": "Page A is a trusted, useful page on a topic. Measured by in-degree: links pointing in.",
        "nodes": ["A", "P1", "P2", "P3", "P4", "P5"],
        "edges": [
            ["P1", "A"],
            ["P2", "A"],
            ["P3", "A"],
            ["P4", "A"],
            ["P5", "A"],
        ],
    },
    # Slide 7: Hub (5 outgoing links)
    "slide7_hub": {
        "id": "slide7_hub",
        "title": "Hub Page (Slide 7)",
        "slide": 7,
        "description": "Page H is an index page with many useful links. Measured by out-degree: links going out.",
        "nodes": ["H", "P1", "P2", "P3", "P4", "P5"],
        "edges": [
            ["H", "P1"],
            ["H", "P2"],
            ["H", "P3"],
            ["H", "P4"],
            ["H", "P5"],
        ],
    },
    # Slide 8: Bipartite graph of 4 Hubs and 4 Authorities
    "slide8_bipartite": {
        "id": "slide8_bipartite",
        "title": "Hubs and Authorities Bipartite Graph (Slide 8)",
        "slide": 8,
        "description": "Good hubs point to good authorities, and good authorities are pointed to by good hubs.",
        "hubs": ["H1", "H2", "H3", "H4"],
        "authorities": ["A1", "A2", "A3", "A4"],
        "nodes": ["H1", "H2", "H3", "H4", "A1", "A2", "A3", "A4"],
        "edges": [
            ["H1", "A1"],
            ["H1", "A2"],
            ["H2", "A1"],
            ["H2", "A2"],
            ["H2", "A3"],
            ["H3", "A2"],
            ["H3", "A3"],
            ["H3", "A4"],
            ["H4", "A3"],
            ["H4", "A4"],
        ],
    },
    # Slides 18–19: Worked example — Graph with 5 pages
    "five_page": {
        "id": "five_page",
        "title": "5-Page Graph Example (Slides 18–19)",
        "slide": 18,
        "description": "Worked example with 5 pages (v1 to v5). Page 4 links to 3 pages, so each gets 1/3 of w4.",
        "nodes": ["v1", "v2", "v3", "v4", "v5"],
        "edges": [
            ["v1", "v2"],
            ["v1", "v3"],
            ["v2", "v5"],
            ["v3", "v2"],
            ["v4", "v1"],
            ["v4", "v2"],
            ["v4", "v3"],
            ["v5", "v1"],
            ["v5", "v4"],
        ],
    },
    # Slides 20–21: PageRank on a bigger graph — 8 pages
    "eight_page": {
        "id": "eight_page",
        "title": "8-Page Graph Example (Slides 20–22)",
        "slide": 20,
        "description": "All 8 pages start with PageRank 1/8. Think of it as a fluid: the total stays 1 and flows along the links.",
        "nodes": ["A", "B", "C", "D", "E", "F", "G", "H"],
        "edges": [
            ["A", "B"],
            ["A", "C"],
            ["B", "D"],
            ["B", "E"],
            ["C", "F"],
            ["C", "G"],
            ["D", "A"],
            ["D", "H"],
            ["E", "A"],
            ["E", "H"],
            ["F", "A"],
            ["G", "A"],
            ["H", "A"],
        ],
    },
    # Slide 23: Final Assignment — 4 pages, 8 directed links
    "assignment": {
        "id": "assignment",
        "title": "Final Assignment: 4 Pages, 8 Links (Slide 23)",
        "slide": 23,
        "description": "A graph of 4 pages and 8 directed links (01, 02, 03, 12, 13, 20, 30, 32). Apply PageRank for 3 iterations.",
        "nodes": ["0", "1", "2", "3"],
        "edges": [
            ["0", "1"],
            ["0", "2"],
            ["0", "3"],
            ["1", "2"],
            ["1", "3"],
            ["2", "0"],
            ["3", "0"],
            ["3", "2"],
        ],
    },
}

# Slide 16: Exact PageRank bubble values displayed in the lecture illustration
SLIDE16_EXAMPLE: Dict[str, Any] = {
    "title": "PageRank Example (Slide 16)",
    "slide": 16,
    "nodes": [
        {"id": "A", "label": "A", "score": 3.3, "group": "A"},
        {"id": "B", "label": "B", "score": 38.4, "group": "B"},
        {"id": "C", "label": "C", "score": 34.3, "group": "C"},
        {"id": "D", "label": "D", "score": 3.9, "group": "D"},
        {"id": "E", "label": "E", "score": 8.1, "group": "E"},
        {"id": "F", "label": "F", "score": 3.9, "group": "F"},
        {"id": "U1", "label": "", "score": 1.6, "group": "unlinked"},
        {"id": "U2", "label": "", "score": 1.6, "group": "unlinked"},
        {"id": "U3", "label": "", "score": 1.6, "group": "unlinked"},
        {"id": "U4", "label": "", "score": 1.6, "group": "unlinked"},
        {"id": "U5", "label": "", "score": 1.6, "group": "unlinked"},
    ],
    "edges": [
        ["D", "A"],
        ["D", "B"],
        ["B", "C"],
        ["C", "B"],
        ["E", "D"],
        ["E", "B"],
        ["E", "F"],
        ["F", "B"],
        ["F", "E"],
        ["U1", "B"],
        ["U1", "E"],
        ["U2", "B"],
        ["U2", "E"],
        ["U3", "B"],
        ["U3", "E"],
        ["U4", "E"],
        ["U5", "E"],
    ],
    "notes": [
        "Bigger bubble = higher PageRank.",
        "C has one in-link, but it comes from important B, so C is bigger than E.",
        "Pages nobody links to keep the lowest score (1.6).",
    ],
}

# Slide 22: Exact equilibrium fractions for the 8-page graph
SLIDE22_EQUILIBRIUM: Dict[str, str] = {
    "A": "4/13",
    "B": "2/13",
    "C": "2/13",
    "D": "1/13",
    "E": "1/13",
    "F": "1/13",
    "G": "1/13",
    "H": "1/13",
}


# ---------------------------------------------------------------------------
# Small Helper Functions for Formatting and Input Validation
# ---------------------------------------------------------------------------

def format_fraction(value: Fraction) -> str:
    """Turn a Python Fraction into a clean string like '1/6' or '1'."""
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def clean_node_name(raw_name: Any) -> str:
    """Validate and trim a single node label."""
    if not isinstance(raw_name, str):
        raise ValueError("Every page name must be text.")
    name = raw_name.strip()
    if not name:
        raise ValueError("Page names cannot be empty.")
    if len(name) > MAX_NODE_LABEL_LENGTH:
        raise ValueError(f"Page name '{name}' is too long (max {MAX_NODE_LABEL_LENGTH} characters).")
    for ch in name:
        if not (ch.isalnum() or ch in (" ", "_", "-")):
            raise ValueError("Page names may only contain letters, numbers, spaces, hyphens, or underscores.")
    return name


def validate_custom_graph(raw_nodes: Any, raw_edges: Any) -> Tuple[List[str], List[List[str]]]:
    """
    Validate user-supplied nodes and directed edges.

    Returns a cleaned (nodes, edges) pair with duplicates removed, or raises
    ValueError with a plain-language message.
    """
    if not isinstance(raw_nodes, list) or len(raw_nodes) == 0:
        raise ValueError("Please provide at least 1 page (node).")
    if len(raw_nodes) > MAX_CUSTOM_NODES:
        raise ValueError(f"Graphs can have at most {MAX_CUSTOM_NODES} pages.")

    nodes: List[str] = []
    seen_nodes = set()
    for item in raw_nodes:
        name = clean_node_name(item)
        if name not in seen_nodes:
            seen_nodes.add(name)
            nodes.append(name)

    if not isinstance(raw_edges, list):
        raise ValueError("Links (edges) must be provided as a list of [from, to] pairs.")
    if len(raw_edges) > MAX_CUSTOM_EDGES:
        raise ValueError(f"Graphs can have at most {MAX_CUSTOM_EDGES} directed links.")

    edges: List[List[str]] = []
    seen_edges = set()
    for pair in raw_edges:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Each link must have exactly two pages: [source, target].")
        source = clean_node_name(pair[0])
        target = clean_node_name(pair[1])
        if source not in seen_nodes or target not in seen_nodes:
            raise ValueError(f"Link {source} -> {target} refers to a page that is not in the graph.")
        if source == target:
            raise ValueError(f"Self-links ({source} -> {target}) are not allowed.")
        key = (source, target)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append([source, target])

    return nodes, edges


# ---------------------------------------------------------------------------
# Graph Structure: Adjacency Lists, In-Degree, and Out-Degree (Slides 2, 6, 7)
# ---------------------------------------------------------------------------

def build_adjacency(nodes: List[str], edges: List[List[str]]) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """
    Build two dictionaries for a directed graph:
      - outgoing_links[u]: list of pages that page u points to
      - incoming_links[v]: list of pages that point to page v
    """
    outgoing_links: Dict[str, List[str]] = {node: [] for node in nodes}
    incoming_links: Dict[str, List[str]] = {node: [] for node in nodes}

    for source, target in edges:
        if source in outgoing_links and target in incoming_links:
            outgoing_links[source].append(target)
            incoming_links[target].append(source)

    return outgoing_links, incoming_links


def count_in_degree(node: str, incoming_links: Dict[str, List[str]]) -> int:
    """Return the in-degree of a page (how many links point IN to it)."""
    return len(incoming_links.get(node, []))


def count_out_degree(node: str, outgoing_links: Dict[str, List[str]]) -> int:
    """Return the out-degree of a page (how many links go OUT from it)."""
    return len(outgoing_links.get(node, []))


def compute_node_degrees(nodes: List[str], edges: List[List[str]]) -> List[Dict[str, Any]]:
    """Compute incoming links, outgoing links, in-degree, and out-degree for every page."""
    outgoing_links, incoming_links = build_adjacency(nodes, edges)
    summary: List[Dict[str, Any]] = []

    for node in nodes:
        in_list = incoming_links[node]
        out_list = outgoing_links[node]
        in_deg = count_in_degree(node, incoming_links)
        out_deg = count_out_degree(node, outgoing_links)
        summary.append({
            "node": node,
            "in_degree": in_deg,
            "out_degree": out_deg,
            "incoming_from": in_list,
            "outgoing_to": out_list,
        })

    return summary


# ---------------------------------------------------------------------------
# PageRank Algorithm — Exact Formula from Slide 17
#   1. Initialize all PageRank weights to 1 / n
#   2. Repeat: w_v = sum_{u -> v} (1 / d_out(u)) * w_u
#   3. Until the weights do not change (Convergence)
# ---------------------------------------------------------------------------

def initialize_pagerank_floats(nodes: List[str]) -> Dict[str, float]:
    """Give every page an initial PageRank weight of 1 / n (as a decimal float)."""
    total_pages = len(nodes)
    initial_value = 1.0 / total_pages
    return {node: initial_value for node in nodes}


def initialize_pagerank_fractions(nodes: List[str]) -> Dict[str, Fraction]:
    """Give every page an exact initial PageRank weight of 1 / n (as a Fraction)."""
    total_pages = len(nodes)
    initial_value = Fraction(1, total_pages)
    return {node: initial_value for node in nodes}


def build_weight_record(
    nodes: List[str],
    float_weights: Dict[str, float],
    exact_weights: Optional[Dict[str, Fraction]],
) -> Dict[str, Dict[str, Any]]:
    """Format decimal and (when available) exact fraction values for each node."""
    record: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        fraction_text = format_fraction(exact_weights[node]) if exact_weights is not None else None
        record[node] = {
            "decimal": round(float_weights[node], 6),
            "fraction": fraction_text,
        }
    return record


def pagerank_single_iteration(
    nodes: List[str],
    outgoing_links: Dict[str, List[str]],
    incoming_links: Dict[str, List[str]],
    current_floats: Dict[str, float],
    current_fractions: Optional[Dict[str, Fraction]] = None,
) -> Tuple[Dict[str, float], Optional[Dict[str, Fraction]], List[Dict[str, Any]]]:
    """
    Perform ONE PageRank update step for all pages at the same time.

    Formula (Slide 17):
        w_v = sum_{u -> v} (1 / d_out(u)) * w_u

    Returns:
      - next_floats: updated decimal weights
      - next_fractions: updated exact Fraction weights (or None if denominators got too large)
      - steps: plain-text calculation breakdown for every page
    """
    next_floats: Dict[str, float] = {}
    next_fractions: Optional[Dict[str, Fraction]] = {} if current_fractions is not None else None
    steps: List[Dict[str, Any]] = []

    for page_v in nodes:
        sources = incoming_links[page_v]
        new_float_value = 0.0
        new_fraction_value = Fraction(0, 1)
        term_details: List[Dict[str, Any]] = []

        for page_u in sources:
            out_deg_u = count_out_degree(page_u, outgoing_links)
            if out_deg_u == 0:
                continue

            # Page u splits its weight equally across all of its outgoing links
            contribution_float = (1.0 / out_deg_u) * current_floats[page_u]
            new_float_value += contribution_float

            share_text = "1" if out_deg_u == 1 else f"1/{out_deg_u}"
            prev_frac_text: Optional[str] = None
            contrib_frac_text: Optional[str] = None

            if current_fractions is not None and next_fractions is not None:
                prev_frac = current_fractions[page_u]
                contrib_frac = Fraction(1, out_deg_u) * prev_frac
                new_fraction_value += contrib_frac
                prev_frac_text = format_fraction(prev_frac)
                contrib_frac_text = format_fraction(contrib_frac)

            term_details.append({
                "from": page_u,
                "out_degree": out_deg_u,
                "share": share_text,
                "prev_decimal": round(current_floats[page_u], 6),
                "prev_fraction": prev_frac_text,
                "contribution_decimal": round(contribution_float, 6),
                "contribution_fraction": contrib_frac_text,
            })

        next_floats[page_v] = new_float_value
        if next_fractions is not None:
            next_fractions[page_v] = new_fraction_value

        # Build easy-to-read formula strings showing each incoming link's share
        if not term_details:
            symbolic_formula = f"w({page_v}) = 0"
            substituted_formula = f"w({page_v}) = 0 (no incoming links)"
        else:
            symbolic_parts = [
                f"w({t['from']})" if t["out_degree"] == 1 else f"(1/{t['out_degree']}) × w({t['from']})"
                for t in term_details
            ]
            substituted_parts = []
            for t in term_details:
                val_text = t["prev_fraction"] if t["prev_fraction"] is not None else f"{t['prev_decimal']:.4f}"
                if t["out_degree"] == 1:
                    substituted_parts.append(f"1 × {val_text}")
                else:
                    substituted_parts.append(f"(1/{t['out_degree']}) × {val_text}")
            symbolic_formula = f"w({page_v}) = " + " + ".join(symbolic_parts)
            result_text = (
                format_fraction(new_fraction_value)
                if next_fractions is not None
                else f"{new_float_value:.6f}"
            )
            substituted_formula = f"w({page_v}) = " + " + ".join(substituted_parts) + f" = {result_text}"

        steps.append({
            "node": page_v,
            "symbolic_formula": symbolic_formula,
            "substituted_formula": substituted_formula,
            "terms": term_details,
            "result_decimal": round(new_float_value, 6),
            "result_fraction": format_fraction(new_fraction_value) if next_fractions is not None else None,
        })

    # Keep exact fractions only while denominators stay compact for fast computation
    if next_fractions is not None:
        largest_denom = max(val.denominator for val in next_fractions.values())
        if largest_denom > MAX_EXACT_DENOMINATOR:
            next_fractions = None

    return next_floats, next_fractions, steps


def max_weight_difference(old_weights: Dict[str, float], new_weights: Dict[str, float]) -> float:
    """Return the largest absolute change across all pages between two iterations."""
    return max(abs(new_weights[node] - old_weights[node]) for node in old_weights)


def has_converged(
    old_weights: Dict[str, float],
    new_weights: Dict[str, float],
    tolerance: float = CONVERGENCE_TOLERANCE,
) -> bool:
    """Check whether PageRank weights have stopped changing within tolerance."""
    return max_weight_difference(old_weights, new_weights) <= tolerance


def run_pagerank(
    nodes: List[str],
    edges: List[List[str]],
    iterations: int = 3,
    until_convergence: bool = False,
    max_iterations: int = MAX_CONVERGENCE_ITERATIONS,
    tolerance: float = CONVERGENCE_TOLERANCE,
) -> Dict[str, Any]:
    """
    Run the iterative PageRank algorithm from Slide 17 and record every step.
    """
    outgoing_links, incoming_links = build_adjacency(nodes, edges)
    current_floats = initialize_pagerank_floats(nodes)
    current_fractions: Optional[Dict[str, Fraction]] = initialize_pagerank_fractions(nodes)

    total_pages = len(nodes)
    history: List[Dict[str, Any]] = [
        {
            "iteration": 0,
            "label": "Start",
            "weights": build_weight_record(nodes, current_floats, current_fractions),
            "total_decimal": round(sum(current_floats.values()), 6),
            "total_fraction": format_fraction(sum(current_fractions.values(), Fraction(0, 1))),
            "max_change": None,
            "converged": False,
            "steps": [
                {
                    "node": node,
                    "symbolic_formula": f"w({node}) = 1 / n",
                    "substituted_formula": f"w({node}) = 1 / {total_pages}",
                    "terms": [],
                    "result_decimal": round(current_floats[node], 6),
                    "result_fraction": format_fraction(current_fractions[node]),
                }
                for node in nodes
            ],
        }
    ]

    limit = max(1, min(max_iterations, MAX_CONVERGENCE_ITERATIONS)) if until_convergence else max(1, min(iterations, MAX_ITERATIONS))
    converged = False
    converged_at: Optional[int] = None

    for step_number in range(1, limit + 1):
        next_floats, next_fractions, step_details = pagerank_single_iteration(
            nodes=nodes,
            outgoing_links=outgoing_links,
            incoming_links=incoming_links,
            current_floats=current_floats,
            current_fractions=current_fractions,
        )

        diff = max_weight_difference(current_floats, next_floats)
        step_converged = has_converged(current_floats, next_floats, tolerance=tolerance)
        if step_converged and converged_at is None:
            converged = True
            converged_at = step_number

        total_fraction_text = (
            format_fraction(sum(next_fractions.values(), Fraction(0, 1)))
            if next_fractions is not None
            else None
        )

        history.append({
            "iteration": step_number,
            "label": f"Iteration {step_number}",
            "weights": build_weight_record(nodes, next_floats, next_fractions),
            "total_decimal": round(sum(next_floats.values()), 6),
            "total_fraction": total_fraction_text,
            "max_change": round(diff, 8),
            "converged": step_converged,
            "steps": step_details,
        })

        current_floats = next_floats
        current_fractions = next_fractions

        if until_convergence and step_converged:
            break

    # Final ranking of pages from highest to lowest weight
    ranked_nodes = sorted(nodes, key=lambda n: (-current_floats[n], n))
    final_ranking = [
        {
            "rank": idx + 1,
            "node": node,
            "decimal": round(current_floats[node], 6),
            "fraction": format_fraction(current_fractions[node]) if current_fractions is not None else None,
            "in_degree": count_in_degree(node, incoming_links),
            "out_degree": count_out_degree(node, outgoing_links),
        }
        for idx, node in enumerate(ranked_nodes)
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "num_pages": total_pages,
        "num_links": len(edges),
        "formula": "w_v = sum_{u -> v} (1 / d_out(u)) * w_u",
        "initial_formula": f"w = 1 / {total_pages}",
        "iterations_run": len(history) - 1,
        "until_convergence": until_convergence,
        "tolerance": tolerance,
        "converged": converged,
        "converged_at": converged_at,
        "degrees": compute_node_degrees(nodes, edges),
        "history": history,
        "final_ranking": final_ranking,
    }


def verify_slide22_equilibrium() -> Dict[str, Any]:
    """
    Verify Slide 22's exact convergence (equilibrium) checks on the 8-page graph:
      Check 1: The values sum to 1 (4/13 + 2/13 + 2/13 + 5 * 1/13 = 1).
      Check 2: One more update changes nothing (the same values come back).
    """
    graph = LECTURE_GRAPHS["eight_page"]
    nodes = graph["nodes"]
    edges = graph["edges"]
    outgoing_links, incoming_links = build_adjacency(nodes, edges)

    given_fractions = {node: Fraction(text) for node, text in SLIDE22_EQUILIBRIUM.items()}
    given_floats = {node: float(val) for node, val in given_fractions.items()}

    # Check 1: sum of all values equals 1
    total_before = sum(given_fractions.values(), Fraction(0, 1))
    sums_to_one = total_before == Fraction(1, 1)

    # Check 2: run exactly one more update step
    after_floats, after_fractions, step_details = pagerank_single_iteration(
        nodes=nodes,
        outgoing_links=outgoing_links,
        incoming_links=incoming_links,
        current_floats=given_floats,
        current_fractions=given_fractions,
    )

    comparisons = []
    all_unchanged = True
    for step in step_details:
        node = step["node"]
        before_frac = given_fractions[node]
        after_frac = after_fractions[node] if after_fractions is not None else None
        unchanged = after_frac == before_frac
        if not unchanged:
            all_unchanged = False
        comparisons.append({
            "node": node,
            "before_fraction": format_fraction(before_frac),
            "before_decimal": round(float(before_frac), 6),
            "after_fraction": format_fraction(after_frac) if after_frac is not None else None,
            "after_decimal": round(after_floats[node], 6),
            "unchanged": unchanged,
            "substituted_formula": step["substituted_formula"],
        })

    return {
        "graph": graph,
        "sums_to_one": sums_to_one,
        "sum_expression": "4/13 + 2/13 + 2/13 + 5 × 1/13 = 13/13 = 1",
        "total_fraction": format_fraction(total_before),
        "all_unchanged": all_unchanged,
        "comparisons": comparisons,
    }


# ---------------------------------------------------------------------------
# HITS Algorithm — Strictly Using Only Lecture 9 Definitions (Slides 7, 8, 13)
# ---------------------------------------------------------------------------

def compute_hits_lecture_scores(
    nodes: List[str],
    edges: List[List[str]],
    selected_nodes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Demonstrate HITS hub and authority scores using ONLY what is stated in the PDF:
      - Authority (Slide 7): trusted, useful page on a topic, measured by in-degree.
      - Hub (Slide 7): index page with many useful links, measured by out-degree.
      - Bipartite idea (Slide 8): good hubs point to good authorities, and good
        authorities are pointed to by good hubs.
      - Query-dependent (Slide 13): score measures quality and relevance to the
        given query, for some of the pages (Query + graph -> Score).

    No iterative HITS formula is invented because the lecture slides do not give one.
    """
    if selected_nodes is not None:
        allowed = set(selected_nodes)
        active_nodes = [n for n in nodes if n in allowed]
        active_edges = [[u, v] for u, v in edges if u in allowed and v in allowed]
    else:
        active_nodes = list(nodes)
        active_edges = [list(e) for e in edges]

    outgoing_links, incoming_links = build_adjacency(active_nodes, active_edges)
    scores: List[Dict[str, Any]] = []

    for node in active_nodes:
        in_deg = count_in_degree(node, incoming_links)
        out_deg = count_out_degree(node, outgoing_links)
        if in_deg > 0 and out_deg > 0:
            role = "Hub & Authority"
        elif in_deg > 0:
            role = "Authority"
        elif out_deg > 0:
            role = "Hub"
        else:
            role = "Isolated"

        scores.append({
            "node": node,
            "authority_score": in_deg,
            "hub_score": out_deg,
            "incoming_from": incoming_links[node],
            "outgoing_to": outgoing_links[node],
            "role": role,
        })

    top_authorities = sorted(scores, key=lambda s: (-s["authority_score"], s["node"]))
    top_hubs = sorted(scores, key=lambda s: (-s["hub_score"], s["node"]))

    return {
        "nodes": active_nodes,
        "edges": active_edges,
        "scores": scores,
        "ranked_by_authority": [s["node"] for s in top_authorities],
        "ranked_by_hub": [s["node"] for s in top_hubs],
        "note": (
            "In Lecture 9, Authority is measured by in-degree (links pointing in) "
            "and Hub is measured by out-degree (links going out). HITS is query-dependent "
            "(Query + graph -> Score). The lecture does not provide an iterative update "
            "formula for HITS, so only these exact lecture definitions are computed."
        ),
    }


# ---------------------------------------------------------------------------
# Link Spam (Slide 10) and Term Spam (Slide 11) Demonstrations
# ---------------------------------------------------------------------------

def analyze_link_farm(num_spam_pages: int = 8) -> Dict[str, Any]:
    """
    Build the Slide 10 'link farm' graph where many created pages all point
    into a single Target page to artificially boost its link count.
    """
    count = max(1, min(int(num_spam_pages), 16))
    spam_nodes = [f"S{i}" for i in range(1, count + 1)]
    nodes = ["Target"] + spam_nodes
    edges = [[spam_node, "Target"] for spam_node in spam_nodes]
    return {
        "num_spam_pages": count,
        "nodes": nodes,
        "edges": edges,
        "target_in_degree": count,
        "summary": (
            f"{count} spam page{'s' if count != 1 else ''} point directly to Target, "
            f"giving it an in-degree of {count} without earning links from already-important pages."
        ),
    }


def analyze_term_spam(word: str = "movie", repeat_count: int = 1000) -> Dict[str, Any]:
    """
    Demonstrate Slide 11 term spam: repeating a word (e.g. 'movie' 1,000 times)
    in the same color as the background so only search engines see it.
    """
    cleaned_word = "".join(ch for ch in (word or "movie").strip() if ch.isalnum() or ch in ("-", "_"))[:24]
    if not cleaned_word:
        cleaned_word = "movie"
    repeats = max(1, min(int(repeat_count), 5000))

    visible_text = "Welcome to our homepage. Read our short notice here."
    visible_words = [w.strip(".,!?").lower() for w in visible_text.split()]
    visible_matches = sum(1 for w in visible_words if w == cleaned_word.lower())

    return {
        "word": cleaned_word,
        "repeat_count": repeats,
        "visible_text": visible_text,
        "visible_word_count": len(visible_words),
        "visible_matches": visible_matches,
        "hidden_matches": repeats,
        "search_engine_matches": visible_matches + repeats,
        "preview_tokens": [cleaned_word] * min(repeats, 36),
    }


# ---------------------------------------------------------------------------
# Combining PageRank with Text Relevance (TF-IDF) — Slides 13, 14, 15
# Reuses the existing RetrievalEngine (model="tfidf") without duplicating it.
# ---------------------------------------------------------------------------

def combine_pagerank_with_tfidf(
    query: str,
    retrieval_engine: Any,
    dataset_manager: Any,
    graph_id: str = "five_page",
) -> Dict[str, Any]:
    """
    Demonstrate Slides 14–15:
      1. Analyse links once: compute PageRank without any query (converged).
      2. A user searches: retrieve matching courses using the existing TF-IDF model.
      3. Rank the matches: combine PageRank with text relevance (TF-IDF).

    Note: The lecture states to combine PageRank with TF-IDF without giving one
    fixed formula. Here we show both raw scores and multiply them
    (combined = TF-IDF * PageRank) so both signals directly affect the order.
    """
    allowed_graphs = ("five_page", "eight_page", "assignment")
    chosen_id = graph_id if graph_id in allowed_graphs else "five_page"
    graph = LECTURE_GRAPHS[chosen_id]
    nodes = graph["nodes"]
    edges = graph["edges"]

    # Step 1: Query-independent PageRank (computed once on the whole graph)
    pr_result = run_pagerank(nodes, edges, until_convergence=True, max_iterations=MAX_CONVERGENCE_ITERATIONS)
    final_weights = pr_result["history"][-1]["weights"]
    pagerank_map = {node: final_weights[node]["decimal"] for node in nodes}

    # Step 2: Run the existing TF-IDF retrieval model for the user's query
    clean_query = (query or "").strip()[:120]
    tfidf_scores: Dict[str, float] = {}
    if clean_query:
        ret = retrieval_engine.retrieve(clean_query, model="tfidf")
        tfidf_scores = ret.get("scores", {})

    # Take the top matching courses (up to the number of nodes in the lecture graph)
    sorted_matches = sorted(tfidf_scores.items(), key=lambda item: (-item[1], item[0]))
    top_matches = sorted_matches[: len(nodes)]

    # Order nodes from lowest to highest PageRank when placing top TF-IDF matches
    # so students can clearly see how combining PageRank with TF-IDF can change rank order.
    nodes_by_pr_asc = sorted(nodes, key=lambda n: (pagerank_map[n], n))

    combined_items: List[Dict[str, Any]] = []
    for idx, (course_id, tfidf_val) in enumerate(top_matches):
        course = dataset_manager.get_course(course_id)
        if not course:
            continue
        assigned_node = nodes_by_pr_asc[idx]
        pr_val = pagerank_map[assigned_node]
        combined_score = round(tfidf_val * pr_val, 4)
        combined_items.append({
            "node": assigned_node,
            "course_id": course_id,
            "title": course.get("title", course_id),
            "provider": course.get("provider", ""),
            "category": course.get("category", ""),
            "tfidf_score": round(tfidf_val, 4),
            "pagerank_score": round(pr_val, 6),
            "combined_score": combined_score,
        })

    # Assign ranks under each ranking criterion
    by_tfidf = sorted(combined_items, key=lambda x: (-x["tfidf_score"], x["course_id"]))
    by_pr = sorted(combined_items, key=lambda x: (-x["pagerank_score"], x["course_id"]))
    by_combined = sorted(combined_items, key=lambda x: (-x["combined_score"], x["course_id"]))

    tfidf_rank = {item["course_id"]: i + 1 for i, item in enumerate(by_tfidf)}
    pr_rank = {item["course_id"]: i + 1 for i, item in enumerate(by_pr)}

    ranked_rows = []
    for idx, item in enumerate(by_combined):
        cid = item["course_id"]
        ranked_rows.append({
            **item,
            "tfidf_rank": tfidf_rank[cid],
            "pagerank_rank": pr_rank[cid],
            "combined_rank": idx + 1,
            "rank_shift": tfidf_rank[cid] - (idx + 1),
        })

    # Also compute query-dependent HITS subset on only the matched nodes (Slide 13)
    matched_node_names = [item["node"] for item in combined_items]
    hits_subset = compute_hits_lecture_scores(nodes, edges, selected_nodes=matched_node_names)

    return {
        "query": clean_query,
        "graph": graph,
        "pagerank_all_nodes": pr_result["final_ranking"],
        "pagerank_iterations": pr_result["iterations_run"],
        "pagerank_converged": pr_result["converged"],
        "total_tfidf_matches": len(sorted_matches),
        "ranked_results": ranked_rows,
        "hits_subset": hits_subset,
        "combination_note": (
            "Slides 14–15 explain that PageRank is combined with TF-IDF text relevance at query time "
            "without giving one fixed weighting formula. This table multiplies the two scores "
            "(Combined = TF-IDF × PageRank) using your existing TF-IDF retrieval engine."
        ),
        "mapping_note": (
            "To demonstrate link analysis without inventing links between real course websites, "
            "the top matching courses are placed onto the nodes of the selected lecture graph."
        ),
    }


# ---------------------------------------------------------------------------
# Lightweight HTTP Route Handlers (Called from ir_engine/server.py)
# ---------------------------------------------------------------------------

def get_overview_payload() -> Dict[str, Any]:
    """Return all static lecture graphs and precomputed Slide 2/7/8/16 data."""
    return {
        "graphs": {
            key: {
                **graph,
                "degrees": compute_node_degrees(graph["nodes"], graph["edges"]),
            }
            for key, graph in LECTURE_GRAPHS.items()
        },
        "slide16_example": SLIDE16_EXAMPLE,
        "slide16_degrees": compute_node_degrees(
            [n["id"] for n in SLIDE16_EXAMPLE["nodes"]],
            SLIDE16_EXAMPLE["edges"],
        ),
        "bipartite_hits": compute_hits_lecture_scores(
            LECTURE_GRAPHS["slide8_bipartite"]["nodes"],
            LECTURE_GRAPHS["slide8_bipartite"]["edges"],
        ),
        "default_link_farm": analyze_link_farm(8),
        "default_term_spam": analyze_term_spam("movie", 1000),
        "equilibrium": verify_slide22_equilibrium(),
        "assignment_solution": run_pagerank(
            LECTURE_GRAPHS["assignment"]["nodes"],
            LECTURE_GRAPHS["assignment"]["edges"],
            iterations=3,
        ),
    }


def _parse_int_param(raw_value: str, default: int) -> int:
    try:
        return int(raw_value)
    except (TypeError, ValueError):
        return default


def handle_link_analysis_get(
    path: str,
    query_params: Dict[str, List[str]],
    service: Any,
) -> Optional[Tuple[int, Dict[str, Any]]]:
    """Handle GET /api/link-analysis/* endpoints. Returns (status, payload) or None."""
    def param(name: str, default: str = "") -> str:
        vals = query_params.get(name)
        return vals[0] if vals else default

    if path == "/api/link-analysis/overview":
        return 200, get_overview_payload()

    if path == "/api/link-analysis/equilibrium":
        return 200, verify_slide22_equilibrium()

    if path == "/api/link-analysis/exercise":
        graph_id = param("id", "five_page")
        if graph_id not in ("five_page", "eight_page", "assignment", "slide2_web"):
            return 400, {"error": "Unknown exercise graph ID."}
        graph = LECTURE_GRAPHS[graph_id]
        default_iters = 3 if graph_id == "assignment" else 2
        iterations = max(1, min(_parse_int_param(param("iterations", str(default_iters)), default_iters), MAX_ITERATIONS))
        until_conv = param("until_convergence", "false").lower() == "true"
        result = run_pagerank(
            graph["nodes"],
            graph["edges"],
            iterations=iterations,
            until_convergence=until_conv,
        )
        result["graph"] = graph
        return 200, result

    if path == "/api/link-analysis/spam":
        farm_size = _parse_int_param(param("farm_size", "8"), 8)
        word = param("word", "movie")
        repeat_count = _parse_int_param(param("repeat", "1000"), 1000)
        return 200, {
            "link_farm": analyze_link_farm(farm_size),
            "term_spam": analyze_term_spam(word, repeat_count),
        }

    if path == "/api/link-analysis/combine-tfidf":
        query_text = param("q", "machine learning")
        graph_id = param("graph", "five_page")
        return 200, combine_pagerank_with_tfidf(
            query=query_text,
            retrieval_engine=service.retrieval,
            dataset_manager=service.dataset,
            graph_id=graph_id,
        )

    return None


def handle_link_analysis_post(
    path: str,
    body: Dict[str, Any],
) -> Optional[Tuple[int, Dict[str, Any]]]:
    """Handle POST /api/link-analysis/* endpoints. Returns (status, payload) or None."""
    if path == "/api/link-analysis/pagerank":
        try:
            preset_id = body.get("graph_id")
            if isinstance(preset_id, str) and preset_id in LECTURE_GRAPHS:
                nodes = list(LECTURE_GRAPHS[preset_id]["nodes"])
                edges = [list(e) for e in LECTURE_GRAPHS[preset_id]["edges"]]
            else:
                nodes, edges = validate_custom_graph(body.get("nodes"), body.get("edges"))

            iterations = max(1, min(_parse_int_param(str(body.get("iterations", 3)), 3), MAX_ITERATIONS))
            until_conv = bool(body.get("until_convergence", False))
            max_iters = max(
                1,
                min(_parse_int_param(str(body.get("max_iterations", MAX_CONVERGENCE_ITERATIONS)), MAX_CONVERGENCE_ITERATIONS), MAX_CONVERGENCE_ITERATIONS),
            )
            result = run_pagerank(
                nodes=nodes,
                edges=edges,
                iterations=iterations,
                until_convergence=until_conv,
                max_iterations=max_iters,
            )
            return 200, result
        except ValueError as err:
            return 400, {"error": str(err)}

    if path == "/api/link-analysis/analyze-graph":
        try:
            preset_id = body.get("graph_id")
            if isinstance(preset_id, str) and preset_id in LECTURE_GRAPHS:
                nodes = list(LECTURE_GRAPHS[preset_id]["nodes"])
                edges = [list(e) for e in LECTURE_GRAPHS[preset_id]["edges"]]
            else:
                nodes, edges = validate_custom_graph(body.get("nodes"), body.get("edges"))

            selected = body.get("selected_nodes")
            cleaned_selected: Optional[List[str]] = None
            if isinstance(selected, list):
                cleaned_selected = [clean_node_name(n) for n in selected if isinstance(n, str)]

            return 200, {
                "nodes": nodes,
                "edges": edges,
                "degrees": compute_node_degrees(nodes, edges),
                "hits": compute_hits_lecture_scores(nodes, edges, selected_nodes=cleaned_selected),
            }
        except ValueError as err:
            return 400, {"error": str(err)}

    return None

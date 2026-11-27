# -*- coding: utf-8 -*-
"""
DevMind -- LangGraph RAG CLI
=============================
Query the DevMind knowledge base through the LangGraph RAG orchestration
pipeline (guardrail_input -> retrieve -> grade_relevance -> generate/abstain).

Usage:
    python scripts/query_graph.py "What computer vision projects does Arjun have?"
    python scripts/query_graph.py --member aashi "healthcare project"
    python scripts/query_graph.py --source repos --json "YOLO"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from rag_graph import DEFAULT_RELEVANCE_THRESHOLD, ask_portfolio_graph  # noqa: E402
from retrieval import VALID_SOURCE_TYPES  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="DevMind LangGraph RAG CLI")
    parser.add_argument("query", type=str, help="Natural language question")
    parser.add_argument("--member", type=str, default=None, help="Filter by member (arjun, hardik, aashi)")
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        choices=sorted(VALID_SOURCE_TYPES),
        help="Filter by source type",
    )
    parser.add_argument("--top-k", type=int, default=5, help="Max chunks to retrieve (default 5)")
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_RELEVANCE_THRESHOLD,
        help=f"Relevance score threshold (default {DEFAULT_RELEVANCE_THRESHOLD})",
    )
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    res = ask_portfolio_graph(
        args.query,
        member=args.member,
        source_type=args.source,
        top_k=args.top_k,
        threshold=args.threshold,
    )

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return

    print(f"\nAnswer:\n{res['answer']}\n")
    if res["citations"]:
        print("Citations:")
        for c in res["citations"]:
            print(
                f"  [{c['index']}] {c['member']} / {c['title']} "
                f"[{c['section']}] (score={c['score']:.3f})"
            )
    if res["degraded"]:
        print("\n[Note: LLM gateway unavailable; returned retrieved chunks instead.]")


if __name__ == "__main__":
    main()


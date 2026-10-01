# -*- coding: utf-8 -*-
"""
DevMind -- Semantic Query Interface (CLI)

Query the ChromaDB vector store and retrieve ranked project chunks.
Retrieval logic lives in scripts/retrieval.py — this file handles only
the CLI surface (argument parsing, pretty-printing).

Usage:
    python scripts/query.py "computer vision safety detection"
    python scripts/query.py --top-k 8 "FastAPI REST API"
    python scripts/query.py --json "deep learning CNN"       # machine-readable
    python scripts/query.py --interactive                    # REPL mode
    python scripts/query.py --list-repos                     # show all indexed repos
    python scripts/query.py --stats                          # collection stats
"""

import argparse
import json
import sys
from pathlib import Path

# Reconfigure stdout for UTF-8 on Windows
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Make sure sibling scripts/ dir is importable regardless of cwd
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from retrieval import DevMindRetriever, DEFAULT_MODEL, VALID_SOURCE_TYPES  # noqa: E402

DEFAULT_TOP_K = 5

# ---------------------------------------------------------------------------
# ANSI colours (disabled if not a tty)
# ---------------------------------------------------------------------------
_USE_COLOR = sys.stdout.isatty()

def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text

BOLD   = lambda t: _c("1", t)
DIM    = lambda t: _c("2", t)
GREEN  = lambda t: _c("32", t)
CYAN   = lambda t: _c("36", t)
YELLOW = lambda t: _c("33", t)
RED    = lambda t: _c("31", t)


# ---------------------------------------------------------------------------
# Pretty print
# ---------------------------------------------------------------------------

def print_results(results: list[dict], query: str, top_k: int):
    if not results:
        print(YELLOW("No results found."))
        return

    print(f"\n{BOLD('Query:')} {CYAN(query)}  {DIM(f'(top {top_k})')}")
    print("-" * 65)

    for i, r in enumerate(results, 1):
        score = r.get("score", r.get("score", 0))
        score_str = GREEN(f"{score:.3f}") if score >= 0.4 else YELLOW(f"{score:.3f}")
        title = r.get("title", r.get("repo", "?"))
        sec   = r.get("section", "")
        print(f"\n{BOLD(f'#{i}')}  {score_str}  {BOLD(title)}  {DIM(f'[{sec}]')}")

        excerpt = r.get("content", r.get("text", ""))
        lines = excerpt.split("\n")
        body_lines = [l for l in lines if not l.startswith("# ") or lines.index(l) > 0]
        body = " ".join(" ".join(body_lines).split())[:300]
        print(f"    {DIM(body)} ...")

    print("\n" + "-" * 65)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="DevMind semantic search — query your project knowledge base",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/query.py "computer vision crowd detection"
  python scripts/query.py --top-k 8 "trading bot strategy"
  python scripts/query.py --json "FastAPI backend"
  python scripts/query.py --interactive
  python scripts/query.py --list-repos
  python scripts/query.py --stats
""",
    )
    parser.add_argument("query", nargs="?", help="Search query string")
    parser.add_argument("--top-k", "-k", type=int, default=DEFAULT_TOP_K,
                        help=f"Number of results to return (default: {DEFAULT_TOP_K})")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help=f"Embedding model (default: {DEFAULT_MODEL})")
    parser.add_argument("--source", choices=sorted(VALID_SOURCE_TYPES),
                        dest="source_type", default=None,
                        help="Filter results to a specific source type")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="Output results as JSON (machine-readable)")
    parser.add_argument("--interactive", "-i", action="store_true",
                        help="Start interactive REPL query mode")
    parser.add_argument("--list-repos", action="store_true",
                        help="List all ingested repo names and exit")
    parser.add_argument("--stats", action="store_true",
                        help="Show collection statistics and exit")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Verbose output (show model loading)")
    args = parser.parse_args()

    # Init engine
    try:
        engine = DevMindRetriever(embed_model=args.model)
    except (FileNotFoundError, RuntimeError) as exc:
        print(RED(f"[ERROR] {exc}"))
        sys.exit(1)

    if args.verbose:
        s = engine.stats()
        print(f"Collection '{s['collection']}' ready ({s['total_chunks']} chunks)\n")

    # -- Stats --
    if args.stats:
        s = engine.stats()
        if args.as_json:
            print(json.dumps(s, indent=2))
        else:
            print(f"\n{BOLD('DevMind Collection Stats')}")
            print(f"  Collection  : {CYAN(s['collection'])}")
            print(f"  Total chunks: {s['total_chunks']}")
            print(f"  Total repos : {s['total_repos']}")
            print(f"  By source   : {s['chunks_by_source']}")
            print(f"  DB path     : {DIM(s['db_path'])}\n")
        return

    # -- List repos --
    if args.list_repos:
        repos = engine.list_repos()
        if args.as_json:
            print(json.dumps(repos, indent=2))
        else:
            print(f"\n{BOLD(f'Indexed repos ({len(repos)}):')} ")
            for r in repos:
                print(f"  - {r}")
            print()
        return

    # -- Interactive REPL --
    if args.interactive:
        print(f"{BOLD('DevMind Interactive Search')}")
        print(f"  {DIM('Type a query and press Enter. Type /quit to exit.')}\n")
        while True:
            try:
                raw = input(f"{CYAN('devmind> ')} ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            if raw.lower() in ("/quit", "/exit", "quit", "exit"):
                break
            if raw.startswith("/k "):
                parts = raw.split(None, 2)
                try:
                    k = int(parts[1])
                    raw = parts[2] if len(parts) > 2 else ""
                except (ValueError, IndexError):
                    print(YELLOW("Usage: /k <number> <query>"))
                    continue
            else:
                k = args.top_k
            if raw:
                results = engine.search(raw, top_k=k, source_type=args.source_type)
                print_results(results, raw, k)
        return

    # -- Single query --
    if not args.query:
        parser.print_help()
        sys.exit(0)

    results = engine.search(args.query, top_k=args.top_k, source_type=args.source_type)

    if args.as_json:
        print(json.dumps(results, indent=2))
    else:
        print_results(results, args.query, args.top_k)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
DevMind MCP Server
==================
Exposes Arjun's project knowledge base as MCP tools so any MCP-compatible
AI client (Claude Desktop, Cursor, etc.) can query it by natural language.

Tools:
    search_portfolio  -- semantic search across all or filtered sources
    list_sources      -- inventory of what's indexed in the knowledge base

Transport: stdio (standard MCP local transport)

Usage (direct test):
    python scripts/mcp_server.py

Register in Claude Desktop — see MCP_SETUP.md.
"""

from __future__ import annotations

import sys
import logging
from pathlib import Path
from typing import Optional

# Make scripts/ importable regardless of working directory
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from mcp.server.fastmcp import FastMCP
from retrieval import DevMindRetriever, VALID_SOURCE_TYPES, DEFAULT_MODEL  # noqa: E402

# ---------------------------------------------------------------------------
# Logging — goes to stderr so it doesn't contaminate the stdio MCP stream
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[DevMind MCP] %(levelname)s: %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy-load the retriever once per server process
# ---------------------------------------------------------------------------
_retriever: Optional[DevMindRetriever] = None

def _get_retriever() -> DevMindRetriever:
    """Return (and cache) the shared retriever instance."""
    global _retriever
    if _retriever is None:
        log.info("Initialising DevMindRetriever with model '%s' ...", DEFAULT_MODEL)
        _retriever = DevMindRetriever(embed_model=DEFAULT_MODEL)
        stats = _retriever.stats()
        log.info(
            "ChromaDB ready — collection '%s', %d chunks.",
            stats["collection"],
            stats["total_chunks"],
        )
    return _retriever


# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------
mcp = FastMCP(
    name="DevMind",
    description=(
        "Knowledge base MCP server for Arjun Singh Bhati's portfolio. "
        "Contains embeddings of GitHub projects, LinkedIn profile, "
        "certifications, and portfolio content. "
        "Use `list_sources` first to understand what is available, "
        "then `search_portfolio` to retrieve relevant information."
    ),
)


@mcp.tool()
def search_portfolio(
    query: str,
    source_type: Optional[str] = None,
    top_k: int = 5,
) -> list[dict]:
    """
    Semantic search over Arjun's knowledge base.

    Args:
        query:       Natural language question or keyword string.
                     Examples: "computer vision safety projects",
                     "Oracle GenAI certification", "internship at UptoSkills"
        source_type: Optional filter. One of:
                       - "repos"        GitHub project summaries
                       - "linkedin"     LinkedIn profile sections
                       - "certificates" Certification summaries
                       - "portfolio"    Portfolio website content
                     Omit to search across all sources.
        top_k:       Number of results to return (default 5, max 20).

    Returns:
        List of matching chunks ordered by relevance, each containing:
            score       (float)  Cosine similarity 0-1. >= 0.4 is a good match.
            source_type (str)    Where the chunk came from.
            title       (str)    Project/file name.
            section     (str)    Document section (e.g. "Description", "Tech Stack").
            content     (str)    Raw chunk text.
    """
    # Validate source_type
    if source_type is not None and source_type not in VALID_SOURCE_TYPES:
        return [{
            "error": (
                f"Invalid source_type '{source_type}'. "
                f"Valid values: {sorted(VALID_SOURCE_TYPES)}"
            )
        }]

    # Clamp top_k
    top_k = max(1, min(top_k, 20))

    try:
        retriever = _get_retriever()
    except (FileNotFoundError, RuntimeError) as exc:
        return [{"error": f"Knowledge base unavailable: {exc}"}]

    try:
        results = retriever.search(query=query, top_k=top_k, source_type=source_type)
    except Exception as exc:
        log.exception("Search failed")
        return [{"error": f"Search error: {exc}"}]

    if not results:
        return [{
            "message": (
                "No results found for this query"
                + (f" in source '{source_type}'" if source_type else "")
                + ". Try a broader query or omit the source_type filter."
            )
        }]

    return results


@mcp.tool()
def list_sources() -> dict:
    """
    Return an inventory of everything indexed in the DevMind knowledge base.

    Use this tool before searching to understand what is available and how
    to formulate effective queries.

    Returns:
        total_chunks   (int)        Total number of indexed text chunks.
        by_source      (dict)       Chunk counts grouped by source type.
        repos          (list[str])  All GitHub project names indexed.
        linkedin       (list[str])  LinkedIn profile sections indexed.
        certificates   (list[str])  Certificate file names indexed.
        portfolio      (list[str])  Portfolio file names indexed.
    """
    try:
        retriever = _get_retriever()
    except (FileNotFoundError, RuntimeError) as exc:
        return {"error": f"Knowledge base unavailable: {exc}"}

    try:
        return retriever.list_sources()
    except Exception as exc:
        log.exception("list_sources failed")
        return {"error": f"Failed to list sources: {exc}"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    log.info("Starting DevMind MCP server on stdio transport ...")
    mcp.run(transport="stdio")

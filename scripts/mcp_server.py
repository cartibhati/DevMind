# -*- coding: utf-8 -*-
"""
DevMind MCP Server
==================
Exposes DevMind team project knowledge base as MCP tools so any MCP-compatible
AI client (Claude Desktop, Cursor, etc.) can query it by natural language.

Tools:
    search_portfolio  -- semantic search across all or filtered sources/members
    list_sources      -- inventory of what's indexed in the team knowledge base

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

BASE_DIR = _SCRIPTS_DIR.parent

from mcp.server.fastmcp import FastMCP
from retrieval import VALID_SOURCE_TYPES, DEFAULT_MODEL  # noqa: E402
from guardrails import GuardrailedRetriever           # noqa: E402
from rag_graph import ask_portfolio_graph             # noqa: E402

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
_retriever: Optional[GuardrailedRetriever] = None

def _get_retriever() -> GuardrailedRetriever:
    """Return (and cache) the shared guardrailed retriever connected to vectordb_merged."""
    global _retriever
    if _retriever is None:
        merged_db = BASE_DIR / "vectordb_merged"
        merged_col = "devmind_team_knowledge"
        log.info("Initialising GuardrailedRetriever with model '%s' on collection '%s' ...", DEFAULT_MODEL, merged_col)
        _retriever = GuardrailedRetriever(
            guardrails_enabled=True,
            mask_pii=True,
            enforce_scoping=True,
            detect_injection=True,
            embed_model=DEFAULT_MODEL,
            db_path=merged_db,
            collection_name=merged_col,
        )
        stats = _retriever.stats()
        log.info(
            "ChromaDB ready — collection '%s', %d chunks across %d members.",
            stats["collection"],
            stats["total_chunks"],
            stats.get("total_members", 1),
        )
    return _retriever

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------
mcp = FastMCP("DevMind")



@mcp.tool()
def search_portfolio(
    query: str,
    source_type: Optional[str] = None,
    member_name: Optional[str] = None,
    top_k: int = 5,
) -> list[dict]:
    """
    Semantic search over the DevMind team knowledge base.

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
        member_name: Optional teammate filter (e.g. "arjun", "hardik", "aashi").
                     Omit to search across the whole team.
        top_k:       Number of results to return (default 5, max 20).

    Returns:
        List of matching chunks ordered by relevance, each containing:
            score       (float)  Cosine similarity 0-1. >= 0.4 is a good match.
            member      (str)    Teammate name (e.g. "arjun", "hardik", "aashi").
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
        results = retriever.search(
            query=query,
            top_k=top_k,
            source_type=source_type,
            member=member_name,
        )
    except Exception as exc:
        log.exception("Search failed")
        return [{"error": f"Search error: {exc}"}]

    if not results:
        filters = []
        if source_type:
            filters.append(f"source '{source_type}'")
        if member_name:
            filters.append(f"member '{member_name}'")
        filter_str = f" with filters ({', '.join(filters)})" if filters else ""
        return [{
            "message": (
                f"No results found for this query{filter_str}. "
                "Try a broader query or remove filters."
            )
        }]

    return results


@mcp.tool()
def list_sources() -> dict:
    """
    Return an inventory of everything indexed in the DevMind team knowledge base.

    Use this tool before searching to understand what is available and how
    to formulate effective queries.

    Returns:
        total_chunks    (int)        Total number of indexed text chunks.
        by_source       (dict)       Chunk counts grouped by source type.
        by_member_name  (dict)       Chunk counts grouped by member name.
        members         (list[str])  All teammate names indexed.
        repos           (list[str])  All GitHub project names indexed.
        linkedin        (list[str])  LinkedIn profile sections indexed.
        certificates    (list[str])  Certificate file names indexed.
        portfolio       (list[str])  Portfolio file names indexed.
    """
    try:
        retriever = _get_retriever()
    except (FileNotFoundError, RuntimeError) as exc:
        return {"error": f"Knowledge base unavailable: {exc}"}

    try:
        inv = retriever.list_sources()
        if "by_member" in inv and "by_member_name" not in inv:
            inv["by_member_name"] = inv["by_member"]
        return inv
    except Exception as exc:
        log.exception("list_sources failed")
        return {"error": f"Failed to list sources: {exc}"}


@mcp.tool()
def ask_portfolio(
    query: str,
    source_type: Optional[str] = None,
    member_name: Optional[str] = None,
    top_k: int = 5,
) -> dict:
    """
    Answer a natural-language question over the DevMind team knowledge base
    using the LangGraph RAG pipeline (guardrails -> retrieval -> relevance grading
    -> cited answer generation, or abstention / chunk fallback if LLM unavailable).
    """
    if source_type is not None and source_type not in VALID_SOURCE_TYPES:
        return {
            "error": (
                f"Invalid source_type '{source_type}'. "
                f"Valid values: {sorted(VALID_SOURCE_TYPES)}"
            )
        }

    top_k = max(1, min(top_k, 20))

    try:
        retriever = _get_retriever()
    except (FileNotFoundError, RuntimeError) as exc:
        return {"error": f"Knowledge base unavailable: {exc}"}

    try:
        return ask_portfolio_graph(
            query=query,
            member=member_name,
            source_type=source_type,
            top_k=top_k,
            retriever=retriever,
        )
    except Exception as exc:
        log.exception("ask_portfolio failed")
        return {"error": f"ask_portfolio error: {exc}"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    log.info("Starting DevMind MCP server on stdio transport ...")
    mcp.run(transport="stdio")

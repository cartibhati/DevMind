# -*- coding: utf-8 -*-
"""
DevMind -- Shared Retrieval Engine
===================================
Core logic for connecting to ChromaDB and performing semantic search.
Imported by both query.py (CLI) and mcp_server.py (MCP tool).

Do not add CLI-specific imports here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import chromadb
from sentence_transformers import SentenceTransformer

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
VECTORDB_DIR = BASE_DIR / "vectordb"
COLLECTION_NAME = "devmind_knowledge"
DEFAULT_MODEL = "all-MiniLM-L6-v2"

# Source tag values stored in ChromaDB metadata
VALID_SOURCE_TYPES = {"repos", "linkedin", "certificates", "portfolio"}


# ---------------------------------------------------------------------------
# Retrieval engine
# ---------------------------------------------------------------------------

class DevMindRetriever:
    """
    Lightweight wrapper around ChromaDB + SentenceTransformer.
    Thread-safe for read operations; a single instance can be reused
    across multiple calls (e.g., a long-running MCP server process).
    """

    def __init__(self, embed_model: str = DEFAULT_MODEL):
        if not VECTORDB_DIR.exists():
            raise FileNotFoundError(
                f"Vector DB not found at '{VECTORDB_DIR}'. "
                "Run `python scripts/vectorize.py` first."
            )

        self.embedder = SentenceTransformer(embed_model)
        self.client = chromadb.PersistentClient(path=str(VECTORDB_DIR))

        try:
            self.collection = self.client.get_collection(name=COLLECTION_NAME)
        except Exception as exc:
            raise RuntimeError(
                f"Could not open ChromaDB collection '{COLLECTION_NAME}': {exc}"
            ) from exc

        self._total = self.collection.count()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        top_k: int = 5,
        source_type: Optional[str] = None,
    ) -> list[dict]:
        """
        Embed *query* and return the top-k semantically closest chunks.

        Args:
            query:       Natural language question or keyword string.
            top_k:       Number of results to return.
            source_type: Optional filter — one of 'repos', 'linkedin',
                         'certificates', 'portfolio'. If None, all
                         sources are searched.

        Returns:
            List of dicts, each with keys:
                score       (float)  cosine similarity 0-1
                source_type (str)    e.g. "repos"
                title       (str)    repo/file name
                section     (str)    document section
                content     (str)    raw chunk text
        """
        if self._total == 0:
            return []

        if source_type and source_type not in VALID_SOURCE_TYPES:
            raise ValueError(
                f"Invalid source_type '{source_type}'. "
                f"Must be one of: {sorted(VALID_SOURCE_TYPES)}"
            )

        emb = self.embedder.encode([query], normalize_embeddings=True).tolist()
        k = min(top_k, self._total)

        query_kwargs: dict = dict(
            query_embeddings=emb,
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )
        if source_type:
            query_kwargs["where"] = {"source": source_type}

        raw = self.collection.query(**query_kwargs)

        results: list[dict] = []
        for doc, meta, dist in zip(
            raw["documents"][0],
            raw["metadatas"][0],
            raw["distances"][0],
        ):
            results.append({
                "score":       round(1 - dist, 4),
                "source_type": meta.get("source", "unknown"),
                "title":       meta.get("repo", "unknown"),
                "section":     meta.get("section", ""),
                "content":     doc,
            })

        return results

    # ------------------------------------------------------------------
    # Inventory
    # ------------------------------------------------------------------

    def list_sources(self) -> dict:
        """
        Return a structured summary of what is indexed in the knowledge base.

        Returns:
            Dict with keys:
                total_chunks   (int)
                by_source      (dict[str, int])  chunk counts per source type
                repos          (list[str])        repo/file names in "repos"
                linkedin       (list[str])        sections in "linkedin"
                certificates   (list[str])        files in "certificates"
                portfolio      (list[str])        files in "portfolio"
        """
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]

        by_source: dict[str, int] = {}
        items_by_source: dict[str, set[str]] = {s: set() for s in VALID_SOURCE_TYPES}

        for m in all_meta:
            src = m.get("source", "unknown")
            by_source[src] = by_source.get(src, 0) + 1
            if src in items_by_source:
                items_by_source[src].add(m.get("repo", "unknown"))

        return {
            "total_chunks":  self._total,
            "by_source":     by_source,
            "repos":         sorted(items_by_source["repos"]),
            "linkedin":      sorted(items_by_source["linkedin"]),
            "certificates":  sorted(items_by_source["certificates"]),
            "portfolio":     sorted(items_by_source["portfolio"]),
        }

    def stats(self) -> dict:
        """Backward-compatible stats dict (used by query.py CLI)."""
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        repos = {m["repo"] for m in all_meta}
        sources: dict[str, int] = {}
        for m in all_meta:
            sources[m["source"]] = sources.get(m["source"], 0) + 1
        return {
            "collection":      COLLECTION_NAME,
            "total_chunks":    self._total,
            "total_repos":     len(repos),
            "chunks_by_source": sources,
            "db_path":         str(VECTORDB_DIR),
        }

    def list_repos(self) -> list[str]:
        """Return sorted unique list of ingested repo names."""
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        return sorted({m["repo"] for m in all_meta})

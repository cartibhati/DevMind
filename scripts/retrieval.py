# -*- coding: utf-8 -*-
"""
DevMind -- Shared Retrieval Engine
===================================
Core logic for connecting to ChromaDB and performing semantic search.
Supports both single-user (vectordb/) and multi-tenant team (vectordb_merged/) stores.

Imported by query.py (CLI), query_team.py, and mcp_server.py (MCP tool).
"""

from __future__ import annotations

from pathlib import Path
import os
from typing import Optional, List, Dict, Any

import chromadb
from sentence_transformers import SentenceTransformer

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

MERGED_VECTORDB_DIR = BASE_DIR / "vectordb_merged"
SINGLE_VECTORDB_DIR = BASE_DIR / "vectordb"
DEMO_VECTORDB_DIR = BASE_DIR / "vectordb_demo"

MERGED_COLLECTION_NAME = "devmind_team_knowledge"
SINGLE_COLLECTION_NAME = "devmind_knowledge"
DEMO_COLLECTION_NAME = "devmind_demo_knowledge"


def resolve_default_db() -> tuple[Path, str]:
    """Resolve (db_path, collection_name) respecting DEVMIND_MODE=local|demo."""
    mode = os.getenv("DEVMIND_MODE", "").strip().lower()
    if mode == "demo":
        return DEMO_VECTORDB_DIR, DEMO_COLLECTION_NAME
    if mode == "local":
        if MERGED_VECTORDB_DIR.exists():
            return MERGED_VECTORDB_DIR, MERGED_COLLECTION_NAME
        return SINGLE_VECTORDB_DIR, SINGLE_COLLECTION_NAME

    if MERGED_VECTORDB_DIR.exists():
        return MERGED_VECTORDB_DIR, MERGED_COLLECTION_NAME
    if SINGLE_VECTORDB_DIR.exists():
        return SINGLE_VECTORDB_DIR, SINGLE_COLLECTION_NAME
    return DEMO_VECTORDB_DIR, DEMO_COLLECTION_NAME


DEFAULT_VECTORDB_DIR, DEFAULT_COLLECTION_NAME = resolve_default_db()

DEFAULT_MODEL = "all-MiniLM-L6-v2"

# Valid source tag values stored in ChromaDB metadata
VALID_SOURCE_TYPES = {"repos", "linkedin", "certificates", "portfolio"}


# ---------------------------------------------------------------------------
# Retrieval engine
# ---------------------------------------------------------------------------

class DevMindRetriever:
    """
    Lightweight wrapper around ChromaDB + SentenceTransformer.
    Thread-safe for read operations; supports multi-tenant querying by member
    and source filtering.
    """

    def __init__(
        self,
        embed_model: str = DEFAULT_MODEL,
        db_path: Optional[Path | str] = None,
        collection_name: Optional[str] = None,
    ):
        if db_path:
            target_db = Path(db_path)
            if collection_name:
                target_col = collection_name
            elif target_db == DEMO_VECTORDB_DIR:
                target_col = DEMO_COLLECTION_NAME
            elif target_db == MERGED_VECTORDB_DIR:
                target_col = MERGED_COLLECTION_NAME
            else:
                target_col = DEFAULT_COLLECTION_NAME
        else:
            target_db, target_col = resolve_default_db()
            if collection_name:
                target_col = collection_name

        if not target_db.exists():
            raise FileNotFoundError(
                f"Vector DB not found at '{target_db}'. "
                "Run `python scripts/build_demo_index.py` (demo) or `python scripts/vectorize.py` (local) first."
            )

        try:
            self.embedder = SentenceTransformer(embed_model, local_files_only=True)
        except Exception:
            self.embedder = SentenceTransformer(embed_model)
        self.client = chromadb.PersistentClient(path=str(target_db))

        try:
            self.collection = self.client.get_collection(name=target_col)
        except Exception as exc:
            # Fallback: check if single collection name exists
            try:
                self.collection = self.client.get_collection(name=SINGLE_COLLECTION_NAME)
                target_col = SINGLE_COLLECTION_NAME
            except Exception:
                raise RuntimeError(
                    f"Could not open ChromaDB collection '{target_col}' in {target_db}: {exc}"
                ) from exc

        self.db_path = target_db
        self.collection_name = target_col
        self._total = self.collection.count()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        top_k: int = 5,
        source_type: Optional[str] = None,
        member: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Embed *query* and return the top-k semantically closest chunks.

        Args:
            query:       Natural language question or keyword string.
            top_k:       Number of results to return.
            source_type: Optional filter — one of 'repos', 'linkedin',
                         'certificates', 'portfolio'.
            member:      Optional teammate filter — e.g. 'arjun', 'hardik', 'aashi'.

        Returns:
            List of dicts, each with keys:
                score       (float)  cosine similarity 0-1
                member      (str)    e.g. "hardik"
                source_type (str)    e.g. "repos"
                title       (str)    repo/file name
                section     (str)    document section
                content     (str)    raw chunk text
        """
        if self._total == 0:
            return []

        where_conditions = []

        if source_type:
            if source_type not in VALID_SOURCE_TYPES:
                raise ValueError(
                    f"Invalid source_type '{source_type}'. "
                    f"Must be one of: {sorted(VALID_SOURCE_TYPES)}"
                )
            where_conditions.append({"source": source_type})

        if member:
            where_conditions.append({"member_name": member.lower()})

        if len(where_conditions) == 1:
            where_clause = where_conditions[0]
        elif len(where_conditions) > 1:
            where_clause = {"$and": where_conditions}
        else:
            where_clause = None

        emb = self.embedder.encode([query], normalize_embeddings=True).tolist()
        k = min(top_k, self._total)

        query_kwargs: dict = dict(
            query_embeddings=emb,
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )
        if where_clause:
            query_kwargs["where"] = where_clause

        try:
            raw = self.collection.query(**query_kwargs)
        except Exception as exc:
            # Handle empty query results or filter mismatches gracefully
            return []

        results: List[Dict[str, Any]] = []
        if raw and raw.get("documents") and len(raw["documents"]) > 0:
            for doc, meta, dist in zip(
                raw["documents"][0],
                raw["metadatas"][0],
                raw["distances"][0],
            ):
                m_info = meta if meta else {}
                results.append({
                    "score":       round(1 - dist, 4),
                    "member":      m_info.get("member_name", m_info.get("member", "arjun")),
                    "source_type": m_info.get("source", m_info.get("source_type", "unknown")),
                    "title":       m_info.get("repo", m_info.get("title", "unknown")),
                    "section":     m_info.get("section", ""),
                    "content":     doc,
                })

        return results

    # ------------------------------------------------------------------
    # Inventory & Stats
    # ------------------------------------------------------------------

    def list_members(self) -> List[str]:
        """Return sorted unique list of member names in the collection."""
        if self._total == 0:
            return []
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        members = {
            m.get("member_name", m.get("member", "arjun"))
            for m in all_meta
            if m
        }
        return sorted(list(members))

    def list_repos(self) -> List[str]:
        """Return sorted unique list of ingested repo names."""
        if self._total == 0:
            return []
        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        return sorted({m.get("repo", "unknown") for m in all_meta if m})

    def list_sources(self) -> Dict[str, Any]:
        """Return structured summary of indexed contents by member and source."""
        if self._total == 0:
            return {
                "total_chunks": 0,
                "by_member": {},
                "by_source": {},
                "members": [],
                "repos": [],
            }

        all_meta = self.collection.get(include=["metadatas"])["metadatas"]
        by_source: Dict[str, int] = {}
        by_member: Dict[str, int] = {}
        items_by_source: Dict[str, set[str]] = {s: set() for s in VALID_SOURCE_TYPES}

        for m in all_meta:
            if not m:
                continue
            src = m.get("source", "unknown")
            mem = m.get("member_name", m.get("member", "arjun"))

            by_source[src] = by_source.get(src, 0) + 1
            by_member[mem] = by_member.get(mem, 0) + 1

            if src in items_by_source:
                items_by_source[src].add(m.get("repo", "unknown"))

        return {
            "total_chunks":  self._total,
            "by_member":     by_member,
            "by_source":     by_source,
            "members":       sorted(list(by_member.keys())),
            "repos":         sorted(items_by_source["repos"]),
            "linkedin":      sorted(items_by_source["linkedin"]),
            "certificates":  sorted(items_by_source["certificates"]),
            "portfolio":     sorted(items_by_source["portfolio"]),
        }

    def stats(self) -> Dict[str, Any]:
        """Return stats dict for CLI display."""
        inv = self.list_sources()
        return {
            "collection":       self.collection_name,
            "total_chunks":     self._total,
            "total_members":    len(inv["members"]),
            "members":          inv["members"],
            "chunks_by_member": inv["by_member"],
            "chunks_by_source": inv["by_source"],
            "total_repos":      len(inv["repos"]),
            "db_path":          str(self.db_path),
        }

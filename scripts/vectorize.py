# -*- coding: utf-8 -*-
"""
DevMind -- Vector Ingestion Script

Reads all processed markdown files from data/processed/ and upserts
them into a persistent ChromaDB collection at vectordb/.

Sources:
    repos        -- data/processed/repos/         (project summaries)
    linkedin     -- data/processed/linkedin/       (profile sections)
    certificates -- data/processed/certificates/  (cert summaries)
    portfolio    -- data/processed/portfolio/      (site summary)

Usage:
    python scripts/vectorize.py                      # ingest everything
    python scripts/vectorize.py --force              # re-embed already-ingested docs
    python scripts/vectorize.py --source repos       # only repos
    python scripts/vectorize.py --source linkedin    # only linkedin
    python scripts/vectorize.py --only Melora Quintern
    python scripts/vectorize.py --model all-MiniLM-L6-v2
    python scripts/vectorize.py --query "LangChain RAG"  # quick test after ingest

Collection: devmind_knowledge  (single unified collection)
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Generator

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPOS_PROCESSED_DIR = PROCESSED_DIR / "repos"
VECTORDB_DIR = BASE_DIR / "vectordb"

DEFAULT_EMBED_MODEL = "all-MiniLM-L6-v2"   # fast, ~22M params, 384-dim
COLLECTION_NAME = "devmind_knowledge"  # unified collection for all sources

ALL_SOURCES = [
    ("repos",        PROCESSED_DIR / "repos"),
    ("linkedin",     PROCESSED_DIR / "linkedin"),
    ("certificates", PROCESSED_DIR / "certificates"),
    ("portfolio",    PROCESSED_DIR / "portfolio"),
]

# Repos or files to exclude from vectorization
EXCLUDED_REPOS = {"AlignMate"}

# Chunking parameters
CHUNK_SIZE = 400        # max tokens (approx chars / 4)
CHUNK_OVERLAP = 60      # token overlap between chunks
MAX_CHARS = CHUNK_SIZE * 4
OVERLAP_CHARS = CHUNK_OVERLAP * 4


# ---------------------------------------------------------------------------
# Markdown section chunker
# ---------------------------------------------------------------------------

def split_markdown_sections(text: str, repo_name: str, source_tag: str = "") -> list[dict]:
    """
    Split a markdown file into semantic chunks based on ## headings.
    Each chunk keeps the H1 title as context prefix so the embedding
    understands which project it's about.

    Returns a list of dicts: {text, section, chunk_index, timeframe}
    """
    # Extract H1 title
    title_match = re.match(r"^#\s+(.+)", text, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else repo_name
    
    # Extract Timeframe
    tf_match = re.search(r"\*\*Timeframe:\*\*\s*(.+)", text, re.IGNORECASE)
    timeframe = tf_match.group(1).strip() if tf_match else ""

    def add_tf_to_text(chunk_txt, section_name):
        if not timeframe:
            return chunk_txt
        if section_name.lower() in ("header", "full", "description"):
            # insert Timeframe after the title line if present
            lines = chunk_txt.splitlines()
            if lines and lines[0].startswith("# "):
                lines.insert(1, f"Timeframe: {timeframe}")
                return "\n".join(lines)
            else:
                return f"Timeframe: {timeframe}\n{chunk_txt}"
        return chunk_txt

    # Split on ## headings
    section_pattern = re.compile(r"^##\s+(.+)$", re.MULTILINE)
    headings = [(m.start(), m.group(1).strip()) for m in section_pattern.finditer(text)]

    chunks = []

    if not headings:
        # No ## sections — treat whole file as one chunk if it has content
        chunk_text = text.strip() if source_tag == "portfolio" else f"# {title}\n\n{text.strip()}"
        clean_lines = [l for l in chunk_text.splitlines() if l.strip() and not l.strip().startswith('#') and 'Timeframe:' not in l]
        if len(clean_lines) > 0:
            chunks.append({
                "text": add_tf_to_text(chunk_text, "full"),
                "section": "full",
                "chunk_index": 0,
                "timeframe": timeframe
            })
        return chunks

    # Add a virtual boundary at the start (preamble before first ##)
    preamble_end = headings[0][0]
    preamble = text[:preamble_end].strip()

    # Add boundaries at each heading
    for i, (start, heading) in enumerate(headings):
        end = headings[i + 1][0] if i + 1 < len(headings) else len(text)
        section_body = text[start:end].strip()
        if source_tag == "portfolio":
            full_chunk = section_body
        else:
            full_chunk = f"# {title}\n\n{section_body}"

        # Skip header-only timeframe chunks
        clean_lines = [l for l in full_chunk.splitlines() if l.strip() and not l.strip().startswith('#') and 'Timeframe:' not in l]
        if len(clean_lines) == 0:
            continue

        # If the section is too long, sub-chunk it
        sub_chunks = _sub_chunk(full_chunk)
        for j, sub in enumerate(sub_chunks):
            chunks.append({
                "text": add_tf_to_text(sub, heading),
                "section": heading,
                "chunk_index": j,
                "timeframe": timeframe
            })

    # Prepend the preamble as its own chunk if substantial (>50 chars after stripping title and timeframe)
    clean_preamble = re.sub(r"^#\s+.*$", "", preamble, flags=re.MULTILINE)
    clean_preamble = re.sub(r"^\*\*Timeframe:\*\*.*$", "", clean_preamble, flags=re.MULTILINE).strip()
    if len(clean_preamble) > 50:
        preamble_text = clean_preamble if source_tag == "portfolio" else f"# {title}\n\n{clean_preamble}"
        chunks.insert(0, {
            "text": add_tf_to_text(preamble_text, "header"),
            "section": "header",
            "chunk_index": 0,
            "timeframe": timeframe
        })

    return chunks


def _sub_chunk(text: str) -> list[str]:
    """Break a text block into overlapping char-level chunks if it's too large."""
    if len(text) <= MAX_CHARS:
        return [text]

    parts = []
    start = 0
    while start < len(text):
        end = start + MAX_CHARS
        parts.append(text[start:end])
        start += MAX_CHARS - OVERLAP_CHARS
    return parts


# ---------------------------------------------------------------------------
# ID generation
# ---------------------------------------------------------------------------

def make_chunk_id(source: str, repo: str, section: str, idx: int) -> str:
    """Generate a deterministic Chroma document ID."""
    safe_section = re.sub(r"[^a-zA-Z0-9_-]", "_", section)[:40]
    return f"{source}__{repo}__{safe_section}__{idx}"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Vectorize processed DevMind docs into ChromaDB")
    parser.add_argument("--model", default=DEFAULT_EMBED_MODEL,
                        help=f"SentenceTransformer model name (default: {DEFAULT_EMBED_MODEL})")
    parser.add_argument("--source", choices=["repos", "linkedin", "certificates", "portfolio", "all"],
                        default="all",
                        help="Which processed source(s) to ingest (default: all)")
    parser.add_argument("--only", nargs="+", metavar="NAME",
                        help="Only ingest these specific file names (without .md)")
    parser.add_argument("--force", action="store_true",
                        help="Re-embed docs that are already in the collection")
    parser.add_argument("--query", type=str, default=None,
                        help="After ingestion, run a quick semantic search with this query")
    parser.add_argument("--top-k", type=int, default=5,
                        help="Number of results for --query (default: 5)")
    args = parser.parse_args()

    print(f"[DevMind Vectorizer]")
    print(f"  Embed model : {args.model}")
    print(f"  DB path     : {VECTORDB_DIR}")
    print(f"  Collection  : {COLLECTION_NAME}")
    print()

    # ---- Load embedding model ----
    print(f"[1/4] Loading embedding model '{args.model}' ...")
    t0 = time.time()
    embedder = SentenceTransformer(args.model)
    print(f"      Done ({time.time() - t0:.1f}s)\n")

    # ---- Connect to ChromaDB ----
    print(f"[2/4] Connecting to ChromaDB at {VECTORDB_DIR} ...")
    VECTORDB_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(VECTORDB_DIR))

    # Migrate old collection name if present
    try:
        client.get_collection("devmind_repos")
        print(f"  [INFO] Found old 'devmind_repos' — data will be re-ingested into '{COLLECTION_NAME}'")
    except Exception:
        pass

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )
    existing_ids = set(collection.get(include=[])["ids"])
    print(f"      Collection '{COLLECTION_NAME}' loaded ({len(existing_ids)} existing chunks)\n")

    # ---- Gather source files ----
    print(f"[3/4] Gathering source files ...")
    sources: list[tuple[str, Path]] = []  # (source_tag, file_path)

    active_sources = ALL_SOURCES if args.source == "all" else [
        (tag, path) for tag, path in ALL_SOURCES if tag == args.source
    ]

    for source_tag, source_dir in active_sources:
        if not source_dir.exists():
            print(f"  [SKIP] {source_dir} not found")
            continue
        md_files = sorted(
            f for f in source_dir.glob("*.md") if f.name != ".gitkeep" and f.stem not in EXCLUDED_REPOS
        )
        if args.only and source_tag == "repos":
            md_files = [f for f in md_files if f.stem in args.only]
        count_before = len(sources)
        sources.extend((source_tag, f) for f in md_files)
        print(f"  {source_tag:<14} {len(sources) - count_before:>3} file(s)")

    print(f"  {'TOTAL':<14} {len(sources):>3} file(s)\n")

    # ---- Chunk, embed, upsert ----
    print(f"[4/4] Chunking, embedding, and upserting ...")

    total_chunks = 0
    skipped_chunks = 0
    new_chunks = 0

    for file_idx, (source_tag, file_path) in enumerate(sources, 1):
        repo_name = file_path.stem
        prefix = f"  [{file_idx:>3}/{len(sources)}] {repo_name}"

        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            print(f"{prefix} -- [WARN] Could not read file: {e}")
            continue

        chunks = split_markdown_sections(text, repo_name, source_tag)
        total_chunks += len(chunks)

        if args.force:
            try:
                collection.delete(where={"repo": repo_name})
            except Exception:
                pass

        ids = []
        docs = []
        metas = []

        for chunk in chunks:
            chunk_id = make_chunk_id(source_tag, repo_name, chunk["section"], chunk["chunk_index"])
            if chunk_id in existing_ids and not args.force:
                skipped_chunks += 1
                continue
            ids.append(chunk_id)
            docs.append(chunk["text"])
            metas.append({
                "source": source_tag,
                "repo": repo_name,
                "section": chunk["section"],
                "chunk_index": chunk["chunk_index"],
                "file": str(file_path),
                "timeframe": chunk.get("timeframe", "")
            })

        if not ids:
            print(f"{prefix} -- already ingested ({len(chunks)} chunks), skipping")
            continue

        # Embed batch
        embeddings = embedder.encode(docs, show_progress_bar=False, normalize_embeddings=True).tolist()

        collection.upsert(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)
        new_chunks += len(ids)
        existing_ids.update(ids)
        print(f"{prefix} -- {len(ids)} chunk(s) upserted")

    print(f"""
[DevMind] Ingestion complete.
  Files processed : {len(sources)}
  Total chunks    : {total_chunks}
  New / updated   : {new_chunks}
  Skipped (exist) : {skipped_chunks}
  Collection size : {len(existing_ids)} chunks
  DB location     : {VECTORDB_DIR}
""")

    # ---- Optional quick query ----
    if args.query:
        print(f"[Query] '{args.query}' (top {args.top_k})")
        print("-" * 60)
        q_emb = embedder.encode([args.query], normalize_embeddings=True).tolist()
        results = collection.query(
            query_embeddings=q_emb,
            n_results=min(args.top_k, len(existing_ids)),
            include=["documents", "metadatas", "distances"],
        )
        for rank, (doc, meta, dist) in enumerate(zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ), 1):
            score = 1 - dist  # cosine similarity
            print(f"\n#{rank}  [{score:.3f}]  {meta['repo']} / {meta['section']}")
            print(f"    {doc[:200].replace(chr(10), ' ')} ...")
        print("-" * 60)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
DevMind -- Demo Vector Index Builder
=====================================
Builds the public-safe fictional demo ChromaDB at `vectordb_demo/`
from `data/demo_corpus/` (collection: `devmind_demo_knowledge`).

Zero API keys required; uses local `all-MiniLM-L6-v2` embeddings.

Usage:
    python scripts/build_demo_index.py
    python scripts/build_demo_index.py --force
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parent.parent
DEMO_CORPUS_DIR = BASE_DIR / "data" / "demo_corpus"
DEMO_VECTORDB_DIR = BASE_DIR / "vectordb_demo"
DEMO_COLLECTION_NAME = "devmind_demo_knowledge"
DEFAULT_MODEL = "all-MiniLM-L6-v2"


def _parse_markdown_sections(text: str, default_section: str = "Overview") -> list[tuple[str, str]]:
    """Split markdown into (section_name, section_text) pairs by ## headings."""
    lines = text.splitlines()
    title_line = ""
    timeframe = ""
    sections: list[tuple[str, str]] = []
    cur_sec = default_section
    cur_buf: list[str] = []

    for line in lines:
        if line.startswith("# ") and not title_line:
            title_line = line
            continue
        if line.startswith("**Timeframe:**") and not timeframe:
            timeframe = line
            continue
        if line.startswith("## "):
            body = "\n".join(cur_buf).strip()
            if body:
                header = f"{title_line}\n" if title_line else ""
                sections.append((cur_sec, f"{header}{body}".strip()))
            cur_sec = line[3:].strip()
            cur_buf = []
        else:
            cur_buf.append(line)

    body = "\n".join(cur_buf).strip()
    if body:
        header = f"{title_line}\n" if title_line else ""
        sections.append((cur_sec, f"{header}{body}".strip()))

    return sections


def build_demo_index(force: bool = False) -> int:
    if not DEMO_CORPUS_DIR.exists():
        raise FileNotFoundError(f"Demo corpus directory not found: {DEMO_CORPUS_DIR}")

    if force and DEMO_VECTORDB_DIR.exists():
        shutil.rmtree(DEMO_VECTORDB_DIR)

    DEMO_VECTORDB_DIR.mkdir(parents=True, exist_ok=True)

    try:
        embedder = SentenceTransformer(DEFAULT_MODEL, local_files_only=True)
    except Exception:
        embedder = SentenceTransformer(DEFAULT_MODEL)

    client = chromadb.PersistentClient(path=str(DEMO_VECTORDB_DIR))
    if force:
        try:
            client.delete_collection(DEMO_COLLECTION_NAME)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=DEMO_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    ids, docs, metas = [], [], []
    for md_file in sorted(DEMO_CORPUS_DIR.rglob("*.md")):
        rel_parts = md_file.relative_to(DEMO_CORPUS_DIR).parts
        if len(rel_parts) < 3:
            continue
        member_name = rel_parts[0].lower()
        source_type = rel_parts[1].lower()
        repo_name = md_file.stem

        raw = md_file.read_text(encoding="utf-8")
        tf_match = re.search(r"\*\*Timeframe:\*\*\s*(.+)", raw)
        timeframe = tf_match.group(1).strip() if tf_match else ""

        sections = _parse_markdown_sections(raw)
        for idx, (sec_name, sec_text) in enumerate(sections):
            chunk_id = f"{member_name}__{source_type}__{repo_name}__{sec_name}__{idx}"
            ids.append(chunk_id)
            docs.append(sec_text)
            metas.append(
                {
                    "member_name": member_name,
                    "source": source_type,
                    "repo": repo_name,
                    "section": sec_name,
                    "chunk_index": idx,
                    "timeframe": timeframe,
                }
            )

    if not docs:
        raise RuntimeError(f"No markdown chunks found under {DEMO_CORPUS_DIR}")

    embeddings = embedder.encode(docs, normalize_embeddings=True).tolist()
    collection.upsert(ids=ids, documents=docs, embeddings=embeddings, metadatas=metas)
    print(f"[Demo Index] Built {len(docs)} chunks in {DEMO_VECTORDB_DIR} (collection='{DEMO_COLLECTION_NAME}')")
    return len(docs)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build fictional DevMind demo vector store")
    parser.add_argument("--force", action="store_true", help="Rebuild vectordb_demo/ from scratch")
    args = parser.parse_args()
    build_demo_index(force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())


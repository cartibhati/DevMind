# -*- coding: utf-8 -*-
"""
DevMind -- Teammate Vector DB Merge Script
===========================================
Combines multiple teammates' personal ChromaDB vector stores from
data/teammates/<member_name>/vectordb/ into one unified multi-tenant
collection in vectordb_merged/ (collection: devmind_team_knowledge).

Requirements:
  1. Input: data/teammates/<member_name>/vectordb/
  2. Reads devmind_knowledge collection from each teammate's store.
  3. Tags every chunk with member_name (folder name).
  4. Inspects & flags metadata inconsistencies across members before merging.
  5. Normalizes metadata field names across members (source/source_type, repo/title).
  6. Writes to new vectordb_merged/ (collection devmind_team_knowledge).
  7. Prints a summary of chunks per member, per source_type, and overall.

Usage:
  python scripts/merge_teammates.py
  python scripts/merge_teammates.py --force
"""

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Set, Any

import chromadb

# Reconfigure stdout for UTF-8 on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = BASE_DIR / "data" / "teammates"
DEFAULT_OUTPUT_DIR = BASE_DIR / "vectordb_merged"
TARGET_COLLECTION_NAME = "devmind_team_knowledge"
SOURCE_COLLECTION_NAME = "devmind_knowledge"


def main():
    parser = argparse.ArgumentParser(
        description="Merge teammates' ChromaDB vector stores into a unified multi-tenant collection."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"Path to teammates folder structure (default: {DEFAULT_INPUT_DIR})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Path to merged ChromaDB output folder (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--collection",
        type=str,
        default=TARGET_COLLECTION_NAME,
        help=f"Merged collection name (default: {TARGET_COLLECTION_NAME})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing merged collection if present",
    )
    parser.add_argument(
        "--no-merge",
        action="store_true",
        help="Disable near-empty chunk consolidation (keep all chunks standalone, for debugging)",
    )
    args = parser.parse_args()


    print("==================================================================")
    print("           DevMind -- Teammate Vector Store Merge Tool            ")
    print("==================================================================")
    print(f"Input directory  : {args.input_dir}")
    print(f"Output directory : {args.output_dir}")
    print(f"Target collection: {args.collection}\n")

    input_dir = args.input_dir
    output_dir = args.output_dir

    if not input_dir.exists():
        print(f"[ERROR] Input directory '{input_dir}' does not exist.")
        sys.exit(1)

    # 1. Discover teammates and locate vectordb folders
    teammate_dirs = [d for d in sorted(input_dir.iterdir()) if d.is_dir()]
    if not teammate_dirs:
        print(f"[ERROR] No teammate subdirectories found under '{input_dir}'.")
        sys.exit(1)

    members_data: Dict[str, Dict[str, Any]] = {}

    print("[1/5] Discovering teammate vector databases...")
    for member_dir in teammate_dirs:
        member_name = member_dir.name.lower()
        db_path = member_dir / "vectordb"
        if not db_path.exists():
            print(f"  [SKIP] '{member_name}': No vectordb folder at {db_path}")
            continue

        try:
            client = chromadb.PersistentClient(path=str(db_path))
            try:
                col = client.get_collection(SOURCE_COLLECTION_NAME)
            except Exception:
                # Fallback: check if there's any collection
                cols = client.list_collections()
                if cols:
                    col_name = cols[0].name if hasattr(cols[0], "name") else str(cols[0])
                    print(f"  [WARN] '{member_name}': '{SOURCE_COLLECTION_NAME}' not found, using '{col_name}'")
                    col = client.get_collection(col_name)
                else:
                    print(f"  [WARN] '{member_name}': No collections found in DB")
                    continue

            raw = col.get(include=["metadatas", "documents", "embeddings"])
            count = len(raw["ids"])
            print(f"  [FOUND] '{member_name}': {count} chunks in '{col.name}' ({db_path})")

            members_data[member_name] = {
                "db_path": db_path,
                "collection_name": col.name,
                "raw": raw,
            }
        except Exception as exc:
            print(f"  [ERROR] '{member_name}': Failed to read ChromaDB: {exc}")

    if not members_data:
        print("\n[ERROR] No valid teammate ChromaDB stores found to merge.")
        sys.exit(1)

    # 2. Inspect metadata schemas and flag inconsistencies
    print("\n[2/5] Inspecting metadata schemas across members...")
    member_keys: Dict[str, Set[str]] = {}
    all_keys: Set[str] = set()

    for m_name, data in members_data.items():
        keys_seen: Set[str] = set()
        metas = data["raw"].get("metadatas", [])
        for m in metas:
            if m:
                keys_seen.update(m.keys())
        member_keys[m_name] = keys_seen
        all_keys.update(keys_seen)
        print(f"  Member '{m_name}' metadata fields ({len(keys_seen)}): {sorted(list(keys_seen))}")

    # Detect inconsistencies
    inconsistencies = []
    for k in all_keys:
        missing_members = [m for m, keys in member_keys.items() if k not in keys]
        if missing_members:
            inconsistencies.append((k, missing_members))

    if inconsistencies:
        print("\n  [FLAGGED INCONSISTENCIES DETECTED]:")
        for k, missing in inconsistencies:
            present = [m for m, keys in member_keys.items() if k in keys]
            print(f"    - Field '{k}': Present in {present}, MISSING in {missing}")
    else:
        print("  [OK] Metadata fields are perfectly uniform across all members.")

    # 3. Normalize & Tag Chunks
    print("\n[3/5] Tagging and normalizing chunk metadata...")
    merged_ids: List[str] = []
    merged_docs: List[str] = []
    merged_embeddings: List[List[float]] = []
    merged_metadatas: List[Dict[str, Any]] = []

    chunks_per_member: Counter = Counter()
    chunks_per_source: Counter = Counter()

    for m_name, data in members_data.items():
        raw = data["raw"]
        ids = raw["ids"]
        docs = raw["documents"]
        embs = raw["embeddings"]
        metas = raw["metadatas"]

        # -----------------------------------------------------------
        # Group all chunks per repo first so we can do consolidation
        # -----------------------------------------------------------
        member_raw_chunks: list[dict] = []
        for idx2, (chunk_id2, doc2, emb2, meta2) in enumerate(zip(ids, docs, embs, metas)):
            clean2 = [l for l in doc2.splitlines()
                      if l.strip() and not l.strip().startswith('#') and 'Timeframe:' not in l]
            if len(clean2) == 0:
                continue  # skip header/timeframe-only
            meta2_copy = dict(meta2) if meta2 else {}
            meta2_copy["member_name"] = m_name
            src2 = meta2_copy.get("source") or meta2_copy.get("source_type") or "unknown"
            meta2_copy["source"] = src2
            meta2_copy["source_type"] = src2
            repo2 = meta2_copy.get("repo") or meta2_copy.get("title") or "unknown"
            meta2_copy["repo"] = repo2
            real_content2 = "\n".join(clean2).strip()
            member_raw_chunks.append({
                "id": chunk_id2,
                "doc": doc2,
                "emb": emb2,
                "meta": meta2_copy,
                "real_len": len(real_content2),
                "section": meta2_copy.get("section", ""),
                "repo": repo2,
            })

        # Build repo → parent chunk mapping (Description or header preferred)
        repo_parent: dict[str, int] = {}  # repo -> index in member_raw_chunks
        for ci, chunk in enumerate(member_raw_chunks):
            sec = chunk["section"].lower()
            if sec in ("description", "header", "full"):
                repo_key = f"{chunk['repo']}__{m_name}"
                if repo_key not in repo_parent:
                    repo_parent[repo_key] = ci

        # Identify near-empty chunks and merge into parent (if available)
        consolidated_into: set[int] = set()  # indices that get absorbed
        for ci, chunk in enumerate(member_raw_chunks):
            if args.no_merge:
                break
            if chunk["real_len"] < 50:
                repo_key = f"{chunk['repo']}__{m_name}"
                parent_idx = repo_parent.get(repo_key)
                if parent_idx is not None and parent_idx != ci:
                    # Append near-empty content to parent doc
                    member_raw_chunks[parent_idx]["doc"] += (
                        f"\n\n{chunk['doc'].strip()}"
                    )
                    consolidated_into.add(ci)

        # Now emit merged chunks
        consolidated_count = 0
        for ci, chunk in enumerate(member_raw_chunks):
            if ci in consolidated_into:
                consolidated_count += 1
                continue  # absorbed into parent
            new_id = f"{m_name}__{chunk['id']}"
            merged_ids.append(new_id)
            merged_docs.append(chunk["doc"])
            merged_embeddings.append(chunk["emb"])
            merged_metadatas.append(chunk["meta"])
            chunks_per_member[m_name] += 1
            chunks_per_source[chunk["meta"]["source"]] += 1

        if consolidated_count > 0:
            print(f"  [Consolidation] '{m_name}': merged {consolidated_count} near-empty chunks into parent chunks.")

    print(f"  Total chunks normalized: {len(merged_ids)}")

    # 4. Write into new vectordb_merged/
    print(f"\n[4/5] Writing to merged collection '{args.collection}' at '{output_dir}'...")
    output_dir.mkdir(parents=True, exist_ok=True)
    merged_client = chromadb.PersistentClient(path=str(output_dir))

    if args.force:
        try:
            merged_client.delete_collection(args.collection)
            print(f"  [INFO] Deleted existing collection '{args.collection}' (--force).")
        except Exception:
            pass

    collection = merged_client.get_or_create_collection(
        name=args.collection,
        metadata={"hnsw:space": "cosine"},
    )

    # Upsert in batches of 100 for safety
    batch_size = 100
    total = len(merged_ids)
    for i in range(0, total, batch_size):
        end = min(i + batch_size, total)
        collection.upsert(
            ids=merged_ids[i:end],
            documents=merged_docs[i:end],
            embeddings=merged_embeddings[i:end],
            metadatas=merged_metadatas[i:end],
        )
        print(f"  Upserted [{end}/{total}] chunks...")

    # 5. Print Summary
    print("\n[5/5] Merge complete! Summary Report:")
    print("=" * 65)
    print("CHUNKS PER MEMBER:")
    for member_name, count in sorted(chunks_per_member.items()):
        print(f"  - {member_name:<15}: {count:>4} chunks")

    print("\nCHUNKS PER SOURCE TYPE:")
    for src_type, count in sorted(chunks_per_source.items()):
        print(f"  - {src_type:<15}: {count:>4} chunks")

    print("-" * 65)
    print(f"TOTAL CHUNKS MERGED : {len(merged_ids)}")
    print(f"TARGET DATABASE     : {output_dir}")
    print(f"COLLECTION NAME     : {args.collection}")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()

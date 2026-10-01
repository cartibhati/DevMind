"""
DevMind Ingestion Script

Handles cleaning raw data sources (repos, certificates, linkedin, portfolio)
and writing processed .txt / .md files to data/processed/.
"""

import os
from pathlib import Path


def main():
    base_dir = Path(__file__).resolve().parent.parent
    raw_dir = base_dir / "data" / "raw"
    processed_dir = base_dir / "data" / "processed"
    vectordb_dir = base_dir / "vectordb"

    print(f"[DevMind] Ingestion script initialized.")
    print(f"  Raw data dir: {raw_dir}")
    print(f"  Processed dir: {processed_dir}")
    print(f"  Vector DB dir: {vectordb_dir}")


if __name__ == "__main__":
    main()

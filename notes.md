# DevMind Working Notes

## Workspace Structure

- `data/raw/`: Raw data source files before ingestion.
  - `repos/`: Cloned/exported repository content.
  - `certificates/`: PDF/image files of certificates.
  - `linkedin/`: LinkedIn PDF export.
  - `portfolio/`: Scraped/copied content from arjuns.tech.
- `data/processed/`: Cleaned `.txt`/`.md` files, formatted and ready for vector chunking.
- `scripts/`: Ingestion, extraction, and pipeline scripts.
- `vectordb/`: Local vector storage (Chroma / Qdrant).

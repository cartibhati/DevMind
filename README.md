# DevMind 🧠

**DevMind** is a personal and team-wide developer knowledge engine powered by Retrieval-Augmented Generation (RAG) and Model Context Protocol (MCP). It ingests your engineering footprint — GitHub repositories, commit history, certifications, LinkedIn experience, and portfolio content — into a vector database to provide high-precision semantic search and natural language querying over your work.

---

## 🗺️ Roadmap: 4-Phase Vision

DevMind is designed to evolve from an individual developer tool into a multi-tenant team intelligence system:

```mermaid
graph LR
    A[Phase 1: Individual Pipelines] --> B[Phase 2: Multi-Tenant Merge]
    B --> C[Phase 3: Continuous Eval]
    C --> D[Phase 4: Red-Teaming & Security]
```

* **Phase 1: Individual Pipelines (Current)**
  Each developer clones DevMind and runs local ingestion pipelines to build their own private `devmind_knowledge` vector store and personal MCP server for Claude Desktop.

* **Phase 2: Multi-Tenant Vector Merge**
  Unifying individual developer collections into a multi-tenant vector database with developer namespaces, cross-project relationship mapping, and team query routing.

* **Phase 3: Continuous Evaluation**
  Automated RAG evaluation suite (context precision, recall, answer relevance, and factual consistency) to continuously benchmark vector retrieval quality.

* **Phase 4: Red-Teaming & Security Controls**
  Adversarial testing, prompt injection resistance, strict secret masking, and role-based access control for team-wide deployments.

---

## ⚡ Quick Start for Teammates

To set up your own personal DevMind pipeline and ingest your personal projects and credentials, see the complete step-by-step guide:

👉 **[TEAMMATE_SETUP.md](TEAMMATE_SETUP.md)**

---

## 🛠️ Architecture & Components

* **Ingestion & Processing (`scripts/`)**: Automated extractors for GitHub repositories, certificate PDFs/images, LinkedIn exports, and Web SPAs.
* **Vector Store (`vectordb/`)**: ChromaDB persistent store embedded with `sentence-transformers` (`all-MiniLM-L6-v2`).
* **MCP Integration (`scripts/mcp_server.py`)**: FastMCP server exposing `search_portfolio` and `list_sources` tools directly to Claude Desktop.
* **Query CLI (`scripts/query.py`)**: Command-line interface for testing semantic search and filtering by source type.

---

## 📄 License

MIT License. See repository contents for details.

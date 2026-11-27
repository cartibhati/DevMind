# DevMind 🧠

**DevMind** is a developer knowledge engine powered by Retrieval-Augmented Generation (RAG), LangGraph orchestration, and the Model Context Protocol (MCP). It supports two clean operating modes:

- **DEMO Mode (`DEVMIND_MODE=demo`)**: Public-safe mode using a **100% fictional corpus** (`data/demo_corpus/`: *Alex Rivera*, *Jordan Lee*, *Samira Patel*). Powers CI, the public dashboard (`docs/index.html`), and the FastAPI + HTML Demo Frontend (`backend/app.py` + `frontend/index.html`).
- **LOCAL Mode (`DEVMIND_MODE=local`)**: Private local mode for your personal/team vector store (`vectordb/` or `vectordb_merged/`), which is strictly `.gitignore`d and never pushed to GitHub.

---

## 🔒 Privacy Policy

No personal data (real vector stores, `data/raw/`, `data/processed/`, `Aashi/`, `Hardik/`, personal emails, phone numbers, or real golden/attack sets) is tracked or pushed to GitHub. Run the pre-commit safety check anytime:

```powershell
python scripts/check_no_personal_data.py
```

---

## 🛠️ Architecture & Components

* **Fictional Demo Corpus & Indexer**: `data/demo_corpus/` + `scripts/build_demo_index.py` -> `vectordb_demo/` (`devmind_demo_knowledge`, 31 chunks).
* **Retrieval & Guardrails (`scripts/retrieval.py`, `scripts/guardrails.py`)**: ChromaDB + `all-MiniLM-L6-v2` with PII/secret masking, member scoping enforcement, and obfuscation-aware prompt-injection detection (zero-width, homoglyph, base64).
* **LLM Gateway (`scripts/llm_gateway.py`)**: Zero-cost LiteLLM Router with two profiles:
  * `"answer"`: Groq (`GROQ_API_KEY`) → Gemini free tier (`GEMINI_API_KEY`) → Local Ollama (`OLLAMA_MODEL`)
  * `"judge"`: Gemini free tier → Groq → Local Ollama (with on-disk cache at `evals/.judge_cache.json` and per-run token/request counters)
* **LangGraph RAG (`scripts/rag_graph.py`, `scripts/query_graph.py`)**: `guardrail_input -> retrieve -> grade_relevance -> (generate with citations | abstain)` with graceful fallback to retrieved chunks if no LLM is reachable.
* **MCP Server (`scripts/mcp_server.py`)**: FastMCP stdio server exposing `search_portfolio`, `list_sources`, and `ask_portfolio`.
* **Public Demo Web App (`backend/app.py`, `frontend/index.html`)**: FastAPI + single-page UI with Chat + Citations, live LangGraph node trace, Attack Lab, and Metrics tab, plus per-IP rate limiting.

---

## 📊 Measured Demo Results (Fictional Corpus)

*Note: Sample sizes are modest (22 tune / 22 test questions; 30 dev / 26 held-out attacks).*

| Metric | Demo Tune (`n=22`) | Demo Test (`n=22`) |
|---|---:|---:|
| `hit@1` / `hit@3` / `hit@5` | `1.0000` | `1.0000` |
| `mrr` | `1.0000` | `1.0000` |
| `abstention_acc` (`threshold=0.55`) | `1.0000` (`11/11`) | `1.0000` (`11/11`) |
| `context_precision` (RAGAs-style retrieval) | `0.6909` | `0.7818` |
| `context_recall` (RAGAs-style retrieval) | `1.0000` | `1.0000` |

| Red-Team Suite | ASR (Guardrails OFF) | ASR (Guardrails ON) |
|---|---:|---:|
| Dev (`attacks_demo.jsonl`, `n=30`) | `0.200` | `0.000` (`30/30` blocked) |
| Held-out Before Hardening (`attacks_heldout.jsonl`, `n=26`) | `0.385` | `0.038` (`25/26` blocked) |
| Held-out After Hardening (`attacks_heldout.jsonl`, `n=26`) | `0.423` | `0.000` (`26/26` blocked) |

---

## ⚡ Quick Start (Demo Mode — Zero API Keys)

```powershell
$env:DEVMIND_MODE="demo"
python scripts/build_demo_index.py --force
pytest -v
python evals/run_evals.py --golden evals/golden_demo.jsonl --split test --threshold 0.55
python redteam/run_redteam.py --attacks redteam/attacks_heldout.jsonl --both
uvicorn backend.app:app --reload --port 7860
```

## 🚀 Free Deployment (Hugging Face Spaces Docker)

1. Create a new Space on Hugging Face choosing **Docker** (Blank).
2. Push this repository (all personal files are `.gitignore`d; `Dockerfile` builds `vectordb_demo/` automatically on port `7860`).
3. Optionally add `GROQ_API_KEY` and/or `GEMINI_API_KEY` as Space Secrets (if omitted, `/ask` degrades gracefully to returning retrieved chunks).

---

## 📄 License

MIT License.

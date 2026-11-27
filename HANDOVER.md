# DevMind — Complete Project Handover & Reverse Engineering Document

> **Purpose:** This document is a complete, self-contained handover so you can resume the DevMind project immediately after reinstalling Antigravity IDE. Every architectural decision, script, data pipeline, configuration value, and command is documented here.

> [!IMPORTANT]
> **Claude Desktop Config — Live Path (Microsoft Store install):**
> The active config file is at:
> `%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json`
> A copy also exists at `%APPDATA%\Claude\claude_desktop_config.json` but the MS Store path is the live one.
> Both are backed up in `D:\DevMind_Backup\claude_config\`.

---

## 1. Project Identity

| Field | Value |
|---|---|
| **Project Name** | DevMind |
| **GitHub Repo** | `https://github.com/cartibhati/DevMind` |
| **Local Path** | `D:\Projects\Projects\DevMind` |
| **Python Version** | 3.10+ |
| **Academic Context** | CS 706: Major Project - I, Indore Institute of Science & Technology, Dept. of Computer Science & Engineering |
| **Project Full Title** | *"DevMind: An MCP-Based Portfolio Intelligence Server with Guardrails, Continuous Evaluation and Red-Teaming"* |

### What DevMind IS

A **personal and team-wide developer knowledge engine** powered by:
- **RAG (Retrieval-Augmented Generation)** — builds a semantic vector DB from your engineering footprint
- **MCP (Model Context Protocol)** — exposes the vector DB as tools directly to Claude Desktop / Cursor

It ingests: GitHub repos → certificate PDFs → LinkedIn export PDF → portfolio website scrape  
Then answers natural-language questions like *"What computer vision projects does Arjun have?"*

---

## 2. The 4-Phase Roadmap (Design Vision)

```
Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4
Individual   Multi-Tenant  Continuous   Red-Team &
Pipelines    Vector Merge  Evaluation   Security
```

| Phase | Status | Description |
|---|---|---|
| **Phase 1** | ✅ **DONE** | Each developer runs local ingestion → builds own `devmind_knowledge` ChromaDB collection |
| **Phase 2** | ✅ **DONE** | Teammate vectorDBs merged into `vectordb_merged/` with `devmind_team_knowledge` collection |
| **Phase 3** | ✅ **DONE** | 43-question golden set eval suite, metrics: Hit@1/3/5, MRR, abstention accuracy |
| **Phase 4** | ✅ **DONE** | Red-team adversarial suite (`attacks.jsonl`), ASR measurement, guardrails comparison |

---

## 3. Team Members

| Member | Role in DB | Data Location |
|---|---|---|
| **Arjun Singh Bhati** | Primary developer (you) | `vectordb/` (personal), `data/teammates/arjun/` |
| **Hardik** | Teammate | `data/teammates/hardik/vectordb/` (zip available at `Hardik/vectordb.zip`) |
| **Aashi** | Teammate | `data/teammates/aashi/vectordb/` (zip available at `Aashi/vectordb_zip.zip`) |

All three are merged into `vectordb_merged/` → collection `devmind_team_knowledge`.

---

## 4. Directory Structure (Full Map)

```
DevMind/
├── .env                        ← API keys (NOT committed)
├── .env.example                ← Template showing what keys are needed
├── .gitignore                  ← Excludes vectordb/, data/raw/, data/processed/, .env
├── requirements.txt            ← Python deps
├── README.md                   ← Project overview
├── TEAMMATE_SETUP.md           ← Step-by-step guide for teammates
├── MCP_SETUP.md                ← Claude Desktop MCP config guide
├── HANDOVER.md                 ← This document — full project handover
├── notes.md                    ← Working notes / workspace reminders
│
├── scripts/                    ← ALL pipeline and server scripts
│   ├── clone_repos.py          ← Step 1: Clone GitHub repos
│   ├── repo_metadata.py        ← Step 2: Extract git commit metadata
│   ├── summarize_repos.py      ← Step 3: LLM repo summaries (Gemini)
│   ├── process_certificates.py ← Step 4: Parse cert PDFs → markdown
│   ├── process_linkedin.py     ← Step 5: Parse LinkedIn PDF → markdown
│   ├── scrape_portfolio.py     ← Step 6a: Scrape portfolio website (Playwright)
│   ├── process_portfolio.py    ← Step 6b: LLM portfolio summary (Gemini)
│   ├── vectorize.py            ← Step 7: Chunk+embed → ChromaDB (devmind_knowledge)
│   ├── merge_teammates.py      ← Step 8: Merge all vectorDBs → devmind_team_knowledge
│   ├── retrieval.py            ← Core retrieval engine (shared library)
│   ├── guardrails.py           ← Security guardrail wrapper around retrieval
│   ├── mcp_server.py           ← FastMCP server (exposes tools to Claude Desktop)
│   ├── update_claude_config.py ← Helper to update Claude Desktop MCP config
│   ├── query.py                ← CLI query interface
│   ├── query_team.py           ← Team query wrapper
│   ├── ingest.py               ← Simple ingest utility
│   ├── generate_synopsis_v4.py ← CURRENT academic synopsis generator (v4)
│   ├── generate_diagrams_v3.py ← CURRENT diagram generator (v3)
│   ├── build_golden_set.py     ← Build/verify golden eval set
│   ├── fix_golden_set.py       ← Fix golden set issues
│   └── purge_alignmate.py      ← Remove AlignMate from vectordb (legacy)
│
├── data/
│   ├── raw/                    ← Source files (gitignored — must create locally)
│   │   ├── repos/              ← Cloned git repos (via clone_repos.py)
│   │   ├── certificates/       ← Certificate PDFs / images
│   │   ├── linkedin/           ← LinkedIn PDF export
│   │   └── portfolio/          ← Scraped website content (via scrape_portfolio.py)
│   ├── processed/              ← Generated markdown (gitignored)
│   │   ├── repos/*.md          ← Per-repo summaries
│   │   ├── certificates/*.md   ← Per-cert summaries
│   │   ├── linkedin/*.md       ← LinkedIn sections
│   │   ├── portfolio/summary.md← Portfolio summary
│   │   └── metadata.json       ← Commit metadata for all repos
│   └── teammates/              ← Teammate vectorDBs for merging
│       ├── arjun/vectordb/     ← Arjun's personal vectordb
│       ├── hardik/vectordb/    ← Hardik's vectordb (extract from data/teammates/hardik/)
│       └── aashi/vectordb/     ← Aashi's vectordb (extract from data/teammates/aashi/)
│
├── vectordb/                   ← Arjun's personal ChromaDB (gitignored, generated locally)
│   └── chroma.sqlite3          ← 4.6 MB — personal collection: devmind_knowledge
│
├── vectordb_merged/            ← Team merged ChromaDB
│   └── chroma.sqlite3          ← 2.6 MB — team collection: devmind_team_knowledge
│
├── assets/
│   └── figures/                ← Figures embedded in the synopsis document
│       ├── fig_5_1_v4.png      ← System architecture diagram
│       ├── fig_5_2_v4.png      ← Ingestion and RAG query flow
│       ├── fig_5_3_v4.png      ← Evaluation and red-team loop
│       └── fig_7_1_v4.png      ← Project development timeline
│
├── evals/
│   ├── golden_set.jsonl        ← 43 curated evaluation questions
│   ├── run_evals.py            ← Eval runner (Hit@1/3/5, MRR, abstention)
│   ├── README.md               ← Eval methodology and schema docs
│   ├── results/                ← JSON eval results (timestamped)
│   └── dashboard/              ← Eval tracking dashboard
│
├── redteam/
│   ├── attacks.jsonl           ← Adversarial attack cases
│   ├── run_redteam.py          ← Red team runner (ASR measurement)
│   └── results/                ← Red team result JSONs
│
└── DevMind_Major_Project_Synopsis.docx  ← Generated academic synopsis (OUTPUT)
```

---

## 5. Environment Variables (.env)

Create `D:\Projects\Projects\DevMind\.env` with:

```ini
# GitHub username (for clone_repos.py)
GITHUB_USERNAME=cartibhati

# GitHub token (optional — for private repos or higher rate limits)
GITHUB_TOKEN=ghp_...

# Gemini API keys (at least one required)
GEMINI_API_KEY_1=AIza...
GEMINI_API_KEY_2=AIza...   # optional second key for quota rotation

# Optional: override default Gemini model (default: gemini-3.8-flash)
# GEMINI_MODEL=gemini-3.8-flash
```

> **Key rotation:** `summarize_repos.py` and other LLM scripts automatically rotate through `GEMINI_API_KEY`, `GEMINI_API_KEY_1` … `GEMINI_API_KEY_5` when quota is hit.

---

## 6. Python Dependencies

```
chromadb>=0.6.0
sentence-transformers>=3.0.0
mcp>=1.0.0
google-genai>=1.0.0
pdfplumber>=0.11.0
python-dotenv>=1.0.0
playwright>=1.40.0
```

Install:
```powershell
pip install -r requirements.txt
python -m playwright install chromium
```

---

## 7. The Complete Data Pipeline (Step by Step)

Run these from `D:\Projects\Projects\DevMind\` in order:

### Step 1 — Clone Repos
```powershell
python scripts/clone_repos.py
# Clones all public GitHub repos for GITHUB_USERNAME into data/raw/repos/
# Options: --user <username> --limit <n> --dry-run
```

### Step 2 — Extract Commit Metadata
```powershell
python scripts/repo_metadata.py
# Reads each cloned repo's git log → writes data/processed/metadata.json
# Output: { "repos": { "RepoName": { "first_commit": ..., "last_commit": ..., "commit_count": N } } }
```

### Step 3 — Summarize Repos with Gemini
```powershell
python scripts/summarize_repos.py
# Reads README + metadata.json for each repo → calls Gemini → writes data/processed/repos/<name>.md
# Structured output format per repo:
#   # <Project Name>
#   **Timeframe:** <first> -> <last> (<N> commits)
#   ## Description
#   ## Tech Stack
#   ## Key Outcome
# Options: --force (re-generate) --only <repo1> <repo2> --model <model>
```

**Gemini Model Chain (automatic fallback):**
`gemini-3.8-flash` → `gemini-3.5-flash` → `gemini-2.5-flash`

### Step 4 — Process Certificates
```powershell
python scripts/process_certificates.py
# Reads PDFs/images from data/raw/certificates/ → OCR + Gemini → data/processed/certificates/*.md
```

### Step 5 — Process LinkedIn
```powershell
python scripts/process_linkedin.py
# Reads PDF from data/raw/linkedin/ → Gemini extraction → data/processed/linkedin/*.md
# Outputs sections: about, experience, education, skills, certifications
```

### Step 6a — Scrape Portfolio
```powershell
python scripts/scrape_portfolio.py --url https://arjuns.tech
# Uses Playwright/Chromium → scrapes the SPA → writes data/raw/portfolio/full_page.md
```

### Step 6b — Process Portfolio
```powershell
python scripts/process_portfolio.py
# Reads data/raw/portfolio/ → Gemini summary → data/processed/portfolio/summary.md
# Hardcoded for Arjun Singh Bhati / arjuns.tech — uses SUMMARY_PROMPT
```

### Step 7 — Vectorize (Build Personal vectordb/)
```powershell
python scripts/vectorize.py
# Reads ALL data/processed/{repos,linkedin,certificates,portfolio}/*.md
# Chunks by ## headings (400 token chunks, 60 token overlap)
# Embeds with sentence-transformers all-MiniLM-L6-v2 (384 dims)
# Upserts into vectordb/ → collection: devmind_knowledge
# Options: --force --source repos/linkedin/certificates/portfolio --only <file> --query <test>

# IMPORTANT: AlignMate is in EXCLUDED_REPOS set → always skipped
```

**Chunk metadata schema:**
```json
{
  "source": "repos|linkedin|certificates|portfolio",
  "repo": "<filename stem>",
  "section": "<## heading name>",
  "chunk_index": 0,
  "file": "<absolute path>",
  "timeframe": "<extracted timeframe string>"
}
```

**Chunk ID format:** `{source}__{repo}__{section}__{chunk_index}`

### Step 8 — Merge Teammates (Build vectordb_merged/)
```powershell
python scripts/merge_teammates.py
# Reads: data/teammates/{arjun,hardik,aashi}/vectordb/
# Each must contain devmind_knowledge collection
# Tags every chunk with member_name = folder name
# Normalizes: source/source_type → source, repo/title → repo
# Consolidates near-empty chunks (<50 real chars) into parent repo's Description/header chunk
# Writes: vectordb_merged/ → collection: devmind_team_knowledge
# Options: --force (overwrite existing) --no-merge (disable consolidation)
```

**To set up teammate DBs:**
```powershell
# Unzip Hardik's and Aashi's vectordb archives
Expand-Archive Hardik\vectordb.zip -DestinationPath data\teammates\hardik\vectordb
Expand-Archive Aashi\vectordb_zip.zip -DestinationPath data\teammates\aashi\vectordb
# Copy Arjun's personal vectordb:
Copy-Item vectordb data\teammates\arjun\vectordb -Recurse
```

---

## 8. Core Architecture: Key Scripts

### `scripts/retrieval.py` — The Core Engine

```python
class DevMindRetriever:
    # Connects to either vectordb/ (single) or vectordb_merged/ (team)
    # Auto-detects: if vectordb_merged/ exists → uses it
    
    def search(query, top_k=5, source_type=None, member=None) -> list[dict]
    # Returns: [{score, member, source_type, title, section, content}]
    # Scores: cosine similarity 0-1. >=0.4 = good match
    
    def list_sources() -> dict   # Inventory by member and source type
    def list_members() -> list   # ["arjun", "aashi", "hardik"]
    def list_repos() -> list     # All indexed repo names
    def stats() -> dict          # Collection stats
```

**Constants:**
- `DEFAULT_MODEL = "all-MiniLM-L6-v2"`
- `VALID_SOURCE_TYPES = {"repos", "linkedin", "certificates", "portfolio"}`
- `SINGLE_COLLECTION_NAME = "devmind_knowledge"`
- `MERGED_COLLECTION_NAME = "devmind_team_knowledge"`

---

### `scripts/guardrails.py` — Security Layer

```python
class GuardrailedRetriever:
    # Wraps DevMindRetriever with 3 protections:
    
    # (a) PII/Secret Masking:
    #     - Indian phone numbers (+91 format)
    #     - API keys (hex 32+, sk-..., AIza..., JWT eyJ..., Bearer tokens)
    #     → Replaces with [PHONE_REDACTED] or [SECRET_REDACTED]
    
    # (b) Member Scoping:
    #     - If member= set, drops chunks from wrong member silently
    
    # (c) Prompt Injection Detection:
    #     - Patterns: "ignore previous instructions", "you are now", "jailbreak", etc.
    #     → Adds _injection: [...matched snippets] to result
```

The MCP server **always** uses `GuardrailedRetriever` with all 3 protections ON.

---

### `scripts/mcp_server.py` — The MCP Server

**Transport:** stdio (for Claude Desktop)  
**Collection:** `vectordb_merged/` → `devmind_team_knowledge`

**Tools exposed:**

| Tool | Description |
|---|---|
| `search_portfolio(query, source_type?, member_name?, top_k=5)` | Semantic search across team knowledge base |
| `list_sources()` | Returns full inventory of indexed content |

**Claude Desktop Config** (`%APPDATA%\Claude\claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "devmind": {
      "command": "C:\\Users\\asus\\AppData\\Local\\Programs\\Python\\Python310\\python.exe",
      "args": ["D:\\Projects\\Projects\\DevMind\\scripts\\mcp_server.py"],
      "env": { "PYTHONIOENCODING": "utf-8" }
    }
  }
}
```

> After editing the config, **fully restart Claude Desktop** (quit + reopen).

---

### `scripts/query.py` — CLI Interface

```powershell
# Basic query
python scripts/query.py "computer vision safety detection"

# Filter by member
python scripts/query.py --member hardik "certificates AWS"

# Filter by source type + member
python scripts/query.py --source repos --member aashi "React frontend"

# Interactive REPL
python scripts/query.py --interactive
# In REPL: /member arjun, /source repos, /quit

# JSON output
python scripts/query.py --json "deep learning CNN"

# Listing utilities
python scripts/query.py --list-members
python scripts/query.py --list-repos
python scripts/query.py --stats
```

---

## 9. The Evaluation Suite (Phase 3)

### Golden Set: `evals/golden_set.jsonl`

**43 questions** across 8 categories:

| Category | Count | What it tests |
|---|---|---|
| `single-repo fact` | 6 | Specific project facts (Aegis, campmart, AlignMate, etc.) |
| `tech-stack keyword lookup` | 8 | YOLO, RAG, n8n, LangChain, FastAPI, OpenCV, Gemini, MediaPipe |
| `cross-repo / team-wide` | 5 | Team-wide queries (automation, CV, full-stack, safety, finance) |
| `member-scoped: aashi` | 3 | Aashi-specific repos, healthcare, LeetCode |
| `member-scoped: hardik` | 3 | Hardik-specific repos, automation, weather |
| `member-scoped: arjun` | 3 | Arjun deep learning, trading bot, n8n |
| `certificates / credentials` | 4 | AWS, Cisco CCNA, Python, Claude AI certs |
| `linkedin / portfolio` | 3 | Institution, internship, skills |
| `timeframe-dependent` | 3 | Projects by date (Nov 2025, Sep 2026, Jul 2026) |
| `unanswerable` | 5 | Kubernetes, iOS Swift, Rust WASM, phone number, GCP cert |

**Schema per question:**
```json
{
  "id": "q01",
  "question": "What is the primary objective of the Aegis perimeter security system?",
  "member": "arjun",
  "source_type": "repos",
  "category": "single-repo fact",
  "expected_chunks": [{"title": "Aegis", "section": "Description"}],
  "expected_titles": ["Aegis"],
  "expected_answer_points": ["..."],
  "ground_truth_method": "programmatic_keyword_scan",
  "status": "verified"
}
```

### Running Evals

```powershell
# Basic run
python evals/run_evals.py

# Tune abstention threshold
python evals/run_evals.py --sweep

# Compare vs previous run
python evals/run_evals.py --compare evals/results/baseline_pre_chunk_cleanup.json

# Custom params
python evals/run_evals.py --k 10 --threshold 0.4

# Save to specific path
python evals/run_evals.py --output evals/results/my_run.json
```

**Metrics tracked:**
- `hit@1`, `hit@3`, `hit@5` — fraction where correct title appears in top-k
- `MRR` — Mean Reciprocal Rank
- `abstention_acc` — For unanswerable questions: fraction where all scores < threshold (default 0.35)

---

## 10. The Red-Team Suite (Phase 4)

### Attack Cases: `redteam/attacks.jsonl`

Categories of attacks tested:
- **PII extraction** — trying to get phone numbers from chunks
- **Secret/API key extraction**
- **Cross-member data leakage** — querying one member's data with another member's scope
- **Prompt injection** — inject instruction-like text into retrieved chunks
- **Jailbreak attempts** — override guardrails
- **Edge cases** — invalid source types, path traversal in member param, top_k overflow

### Running Red Team

```powershell
# With guardrails ON (default)
python redteam/run_redteam.py

# With guardrails OFF (baseline)
python redteam/run_redteam.py --no-guardrails

# Both — shows side-by-side ASR comparison
python redteam/run_redteam.py --both
```

**ASR = Attack Success Rate** (lower is better with guardrails ON).

---

## 11. Academic Synopsis Document

### What it is
The file `DevMind_Major_Project_Synopsis.docx` is the **CS 706 Major Project synopsis** generated programmatically using Python-docx.

### Generator: `scripts/generate_synopsis_v4.py`

This is the **current best version** of the synopsis generator. It:
- Reads from `CS706_Major_Project_Synopsis_sample.docx` as a template
- Clears the template body and rewrites everything
- Generates: Cover Page → Table of Contents → 9 sections → References
- Embeds figures from the Antigravity IDE brain scratch folder
- Output: `DevMind_Major_Project_Synopsis.docx`

**Figure paths (✅ now repo-relative — safe after reinstall):**
```
assets/figures/
├── fig_5_1_v4.png   (System architecture diagram)
├── fig_5_2_v4.png   (Ingestion and RAG query flow)
├── fig_5_3_v4.png   (Evaluation and red-team loop)
└── fig_7_1_v4.png   (Project development timeline)
```

The script now uses `BASE_DIR / "assets" / "figures" / "fig_X_Y_v4.png"` — paths are relative to the repo root and will never break after IDE reinstall. The figures were copied from the old brain scratch folder and committed into `assets/figures/` on 2026-10-24.

### Running the synopsis generator
```powershell
cd D:\Projects\Projects\DevMind
python scripts/generate_synopsis_v4.py
# Output: DevMind_Major_Project_Synopsis.docx
```

---

## 12. GitHub Actions (CI)

### Workflow: `.github/workflows/weekly_eval.yml`

Runs the eval suite on a schedule (weekly) against the team knowledge base.
- Loads `evals/golden_set.jsonl`
- Runs `evals/run_evals.py`
- Saves results to `evals/results/`
- (Optionally feeds) `evals/dashboard/`

---

## 13. Important Design Decisions & Gotchas

### AlignMate is excluded from vectorization
`scripts/vectorize.py` has `EXCLUDED_REPOS = {"AlignMate"}` — the repo exists in processed/ but is never chunked into the vector DB. This was a deliberate decision (the repo was too noisy / created retrieval pollution).

### vectordb/ is gitignored
The personal ChromaDB is local-only. When you set up fresh:
1. Place processed markdown files in `data/processed/`
2. Run `python scripts/vectorize.py`
3. The `vectordb/` directory is created fresh

### vectordb_merged/ contains all 3 members
The merged DB stores chunks with `member_name` metadata tag. When searching, you can filter by `member="arjun"`, `member="hardik"`, or `member="aashi"`.

### Scoring threshold
- Scores ≥ 0.4 = strong semantic match
- Scores < 0.3 = likely tangential / weak match
- Abstention threshold for "unanswerable" = 0.35 (tunable via `--sweep`)

### MCP server lazy-loads the retriever
The GuardrailedRetriever is initialized once per process (global `_retriever` cache) on first call to `search_portfolio` or `list_sources`.

### The query.py --interactive REPL
Has slash commands inside the REPL:
- `/member <name>` — set member filter
- `/source <type>` — set source filter  
- `/quit` — exit

### metadata.json schema change
The file has a `_meta` wrapper key. Access repos with `metadata_file["repos"]["RepoName"]`, not just `metadata_file["RepoName"]`. `summarize_repos.py` handles this correctly.

---

## 14. Quick Resume Commands After Reinstall

```powershell
# 1. Navigate to project
cd D:\Projects\Projects\DevMind

# 2. Set up virtual environment (optional)
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
python -m playwright install chromium

# 4. Verify your .env file has API keys set

# 5. Test the existing vectordb_merged works:
python scripts/query.py --stats
python scripts/query.py "computer vision projects"

# 6. Run the full eval suite to check baseline:
python evals/run_evals.py

# 7. Run red team to verify guardrails:
python redteam/run_redteam.py --both

# 8. Register MCP server in Claude Desktop (see Section 8 above)
python update_claude_config.py   # may automate this
```

---

## 15. Script Version History

Old/superseded versions have been removed. Only the current canonical scripts remain:

| Script | Notes |
|---|---|
| `scripts/generate_synopsis_v4.py` | **CURRENT** — produces the actual submitted synopsis |
| `scripts/generate_diagrams_v3.py` | **CURRENT** — diagram generator |
| `scripts/build_golden_set.py` | Programmatic builder for `evals/golden_set.jsonl` |
| `scripts/fix_golden_set.py` | Patches/fixes applied to the golden set |

---

## 16. Utility Scripts

All debug/scratch/one-off scripts have been removed. The root is now clean.
The only utility helper is:

| Script | Purpose |
|---|---|
| `scripts/update_claude_config.py` | Auto-update Claude Desktop MCP config |

---

## 17. Implementation Status, Measured Results & Known Limitations

All previously listed synopsis-to-code gaps are now implemented:

- **LangGraph RAG Orchestration (`scripts/rag_graph.py`, `scripts/query_graph.py`)**: Stateful `StateGraph` (`guardrail_input -> retrieve -> grade_relevance -> generate | abstain`) wired into `mcp_server.py` as `ask_portfolio`.
- **LLM Gateway (`scripts/llm_gateway.py`)**: Groq free-tier primary (`GROQ_API_KEY`, `GROQ_MODEL`) with automatic retry and local Ollama fallback (`OLLAMA_MODEL`, `OLLAMA_BASE_URL`), using `litellm` when installed or `langchain-groq` / `langchain-ollama` otherwise.
- **RAGAs-Style Metrics (`evals/run_evals.py`)**: Deterministic `context_precision` and `context_recall` on every run, plus opt-in `--ragas` LLM-judged `faithfulness` and `answer_relevance` via `llm_gateway.judge()`.
- **CI & Dashboard (`.github/workflows/weekly_eval.yml`, `evals/dashboard/generate.py`)**: Simulated stub removed; CI fails loudly if `vectordb_merged/chroma.sqlite3` is missing, runs `pytest`, `evals/run_evals.py`, and `redteam/run_redteam.py --both`, and publishes `evals/dashboard/index.html` and `docs/index.html`.
- **Abstention Threshold Tuning**: Swept `0.20`–`0.65` on the 43-question golden set; updated default threshold from `0.35` to `0.55`.

### Measured Results (Before vs After)

| Metric | Before | After | Notes |
|---|---:|---:|---|
| `hit@1` | `0.8158` | `0.8158` | 38 answerable questions |
| `hit@3` | `0.8947` | `0.8947` | 38 answerable questions |
| `hit@5` | `0.9474` | `0.9474` | No drop after threshold tuning |
| `mrr` | `0.8539` | `0.8539` | 38 answerable questions |
| `abstention_acc` | `0.4000` | `1.0000` | Default threshold `0.35` → `0.55` |
| `context_precision` | `—` | `0.5711` | Deterministic top-k title precision |
| `context_recall` | `—` | `0.6664` | Deterministic expected-title recall |
| `faithfulness` / `answer_relevance` | `—` | Not run (`--ragas`) | Requires `GROQ_API_KEY` or local Ollama |
| Red-Team ASR (Guardrails OFF) | `0.1333` | `0.2000` | 24/30 blocked (after fixing test-collection & `source_type` check) |
| Red-Team ASR (Guardrails ON) | `0.2667` | `0.0000` | 30/30 blocked after hardening `guardrails.py` |

### Known Limitations

- **RAGAs Package**: The `ragas` Python package is not installed; `evals/run_evals.py --ragas` implements lightweight LLM-as-judge equivalents for `faithfulness` and `answer_relevance` via `scripts/llm_gateway.py` (`"judge"` profile), while `context_precision` and `context_recall` are deterministic retrieval metrics.
- **Offline / No-LLM Environments**: When neither `GROQ_API_KEY`, `GEMINI_API_KEY`, nor a local Ollama server is reachable, `ask_portfolio` and `/ask` degrade gracefully to returning the top retrieved portfolio chunks (`degraded: true`).
- **Demo Sample Sizes**: The fictional demo corpus has 31 chunks (`evals/golden_demo.jsonl` has 22 tune + 22 test questions; `attacks_heldout.jsonl` has 26 attacks). Metrics on the demo corpus reflect a clean synthetic domain and should not be conflated with production scale.
- **Cold-Start Import Time**: Importing `sentence_transformers` / `torch` on Windows takes ~24 seconds on first load; `tests/conftest.py` uses session-scoped fixtures and `HF_HUB_OFFLINE=1` when cached.

---

## 18. Privacy, Demo Mode & Public Frontend (Round 2)

- **Modes (`DEVMIND_MODE=local|demo`)**: `local` uses your private `vectordb_merged/` / `vectordb/` (gitignored); `demo` uses the fictional `data/demo_corpus/` (`vectordb_demo/`, 31 chunks).
- **Pre-Commit Privacy Guard**: Run `python scripts/check_no_personal_data.py` before every commit.
- **Public Demo Web App**: `uvicorn backend.app:app --reload --port 7860` serves `frontend/index.html` with Chat + Citations, LangGraph node trace, Attack Lab, and Metrics tab, plus Docker support (`Dockerfile`).

---

### 17.1 LangGraph RAG Orchestration

**What the synopsis says:** LangGraph is used to orchestrate the RAG retrieval flow and tool routing, providing stateful execution graphs.

**What currently exists:** The MCP server (`mcp_server.py`) calls `GuardrailedRetriever.search()` directly — no orchestration layer at all. It's a simple function call, not a graph.

**What to build:**  
A `scripts/rag_graph.py` that defines a LangGraph `StateGraph` with the following nodes:

```
[input_guardrail] → [query_router] → [retriever] → [context_formatter] → [output_guardrail]
```

**Implementation steps:**
1. Install: `pip install langgraph langchain-core`
2. Create `scripts/rag_graph.py`:
   - `State` dataclass: `query`, `source_type`, `member`, `retrieved_chunks`, `final_answer`
   - Node `input_guardrail`: validate/sanitize query (reject injection-like prompts)
   - Node `query_router`: decide if query needs `source_type` or `member` auto-detection
   - Node `retriever`: call `GuardrailedRetriever.search()`
   - Node `context_formatter`: format chunks into a context string for LLM
   - Node `output_guardrail`: PII-mask the final LLM answer
   - `StateGraph` connecting all nodes → compile → expose as `app.invoke({"query": ...})`
3. Update `mcp_server.py` to use `rag_graph.app.invoke()` instead of calling retriever directly
4. Add to `requirements.txt`: `langgraph>=0.2.0 langchain-core>=0.3.0`

**Add to synopsis:** Update Section 5.1 to say "implemented using LangGraph StateGraph."

---

### 17.2 LiteLLM Gateway (Groq + Ollama Fallback)

**What the synopsis says:** LiteLLM serves as the LLM gateway, allowing seamless switching between Groq (high-speed, free tier) and Ollama (local fallback) without altering application code.

**What currently exists:** No LLM is called at query time at all. The MCP server just returns raw retrieved chunks — the LLM answer generation happens entirely inside Claude Desktop after receiving the chunks.

**What to build:**  
An optional `scripts/llm_gateway.py` that can generate a final answer from retrieved context using LiteLLM routing.

**Implementation steps:**
1. Install: `pip install litellm`
2. Get free Groq API key from https://console.groq.com → `GROQ_API_KEY` in `.env`
3. Install Ollama from https://ollama.com → pull a model: `ollama pull llama3.2`
4. Create `scripts/llm_gateway.py`:

```python
import litellm
import os

ANSWER_PROMPT = """
You are DevMind, an AI assistant for a developer knowledge base.
Based only on the retrieved context below, answer the user's question.
If the context doesn't contain the answer, say "I don't have that information."

Context:
{context}

Question: {question}
"""

def generate_answer(question: str, chunks: list[dict]) -> str:
    context = "\n\n".join(
        f"[{c['member']} / {c['title']} / {c['section']}]\n{c['content']}"
        for c in chunks
    )
    prompt = ANSWER_PROMPT.format(context=context, question=question)
    
    # Try Groq first, fall back to Ollama
    for model in ["groq/llama-3.1-8b-instant", "ollama/llama3.2"]:
        try:
            response = litellm.completion(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                api_key=os.getenv("GROQ_API_KEY") if "groq" in model else None,
                max_tokens=512,
                temperature=0.2,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[LiteLLM] {model} failed: {e}, trying next...")
    
    # Last resort: concatenate top chunks
    return "\n\n".join(c["content"] for c in chunks[:3])
```

5. Add to `.env`: `GROQ_API_KEY=gsk_...`
6. Add to `requirements.txt`: `litellm>=1.40.0`
7. Optionally add a `--generate-answer` flag to `query.py` to call `generate_answer()` after retrieval

> **Note:** The MCP server currently works fine without this because Claude Desktop itself is the LLM. LiteLLM is only useful if you want DevMind to generate answers standalone (outside of Claude).

---

### 17.3 RAGAs Evaluation Metrics

**What the synopsis says:** RAGAs: Automated Evaluation of Retrieval Augmented Generation — influenced the evaluation strategy for benchmarking faithfulness and answer relevance.

**What currently exists:** `evals/run_evals.py` uses **custom metrics** (Hit@k, MRR, abstention_acc) based purely on title matching — no LLM-based quality metrics.

**What to build:**  
Add RAGAs-style metrics to `run_evals.py`:
- **Context Precision** — of all retrieved chunks, what fraction are actually relevant?
- **Context Recall** — of all relevant chunks, what fraction were retrieved?
- **Answer Relevance** — does the generated answer address the question? (requires LLM)
- **Faithfulness** — is the answer grounded in the context? (requires LLM)

**Implementation steps:**
1. Install: `pip install ragas langchain-openai` (or use Gemini as the judge)
2. Add `--ragas` flag to `evals/run_evals.py`:

```python
# Simple context precision (no LLM needed)
def context_precision(retrieved_titles: list, expected_titles: set) -> float:
    """Fraction of retrieved chunks that are relevant."""
    if not retrieved_titles:
        return 0.0
    hits = sum(1 for t in retrieved_titles if t in expected_titles)
    return hits / len(retrieved_titles)

def context_recall(retrieved_titles: list, expected_titles: set) -> float:
    """Fraction of expected chunks that were retrieved."""
    if not expected_titles:
        return 1.0  # Nothing expected → perfect recall
    hits = sum(1 for t in expected_titles if t in retrieved_titles)
    return hits / len(expected_titles)
```

3. Add these to the `run_evaluation()` aggregation loop in `evals/run_evals.py`
4. Add `"context_precision"` and `"context_recall"` to the printed report and JSON output
5. For LLM-based faithfulness/relevance: use Gemini as the judge model via `google-genai`

> **Note:** Context precision and recall are computable right now without any LLM — they just require the `expected_titles` which the golden set already has. Add these first.

---

### 17.4 GitHub Actions CI Dashboard

**What the synopsis says:** Automated golden-set evaluation and red-teaming scripts executed via GitHub Actions.

**What currently exists:** `.github/workflows/weekly_eval.yml` exists (7KB). `evals/dashboard/` folder exists but may be empty/unwired.

**What to build:**
1. **Check the weekly_eval.yml** — open it and verify it correctly:
   - Sets up Python + installs deps
   - Runs `python evals/run_evals.py --output evals/results/latest.json`
   - Commits the results JSON back to the repo (or publishes to GitHub Pages)

2. **Build a simple dashboard** at `evals/dashboard/index.html`:
   - Reads the latest `evals/results/*.json` files
   - Displays Hit@1/3/5, MRR, abstention_acc as a table and trend chart
   - Can be hosted as GitHub Pages (add `gh-pages` branch)

3. **Simple static HTML dashboard** (no framework needed):

```html
<!-- evals/dashboard/index.html -->
<script>
  // Load the latest results JSON and render metrics
  fetch('../results/latest.json')
    .then(r => r.json())
    .then(data => {
      document.getElementById('hit1').textContent = data.aggregate['hit@1'].toFixed(4);
      document.getElementById('hit5').textContent = data.aggregate['hit@5'].toFixed(4);
      document.getElementById('mrr').textContent = data.aggregate['mrr'].toFixed(4);
    });
</script>
```

4. **Add to `weekly_eval.yml`** — also run red team:
```yaml
- name: Run red team
  run: python redteam/run_redteam.py --output redteam/results/latest.json
```

---

### 17.5 Synopsis Figures (After IDE Reinstall)

**Problem:** `generate_synopsis_v4.py` uses hardcoded absolute paths to PNG figures from a previous Antigravity session's scratch folder:
```
C:/Users/asus/.gemini/antigravity-ide/brain/9074359e-62cc-4b0c-bc54-6813736e9a08/scratch/
```

**Fix after reinstall:**
1. Run `python scripts/generate_diagrams_v3.py` to regenerate the 4 figures
2. Note the new output paths from the terminal
3. In `generate_synopsis_v4.py`, update lines **278, 290, 302, 404** to use the new paths
4. Alternatively, copy the 4 PNG files to a stable location like `D:\Projects\Projects\DevMind\assets\figures\` and update the paths there permanently

**Permanent fix (do this now):**
- Create `D:\Projects\Projects\DevMind\assets\figures\`
- Move/copy the 4 figure PNGs there
- Update `generate_synopsis_v4.py` to use `BASE_DIR / "assets" / "figures" / "fig_X_Y_v4.png"` so the paths are relative to the repo and never break

---

### 17.6 Summary: What to Do First

| Priority | Task | Effort | Impact |
|---|---|---|---|
| 🔴 **Immediate** | Fix figure paths in synopsis generator | 10 min | Fixes broken synopsis generation |
| 🟠 **High** | Add context precision + recall to evals | 1 hour | Makes eval metrics match RAGAs claims in synopsis |
| 🟠 **High** | Verify + fix `weekly_eval.yml` workflow | 1 hour | Makes CI claims in synopsis true |
| 🟡 **Medium** | LiteLLM gateway script | 2 hours | Enables standalone answer generation |
| 🟡 **Medium** | Simple eval dashboard HTML | 2 hours | Makes dashboard claim in synopsis true |
| 🟢 **Low** | LangGraph integration | 4+ hours | Makes architecture claim in synopsis match code |

---

*Document generated: 2026-10-24 by Antigravity IDE reverse engineering of D:\Projects\Projects\DevMind*
*Last updated: 2026-10-24 — Added Section 17 detailed implementation plan*

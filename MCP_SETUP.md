# DevMind MCP Server — Setup Guide

This document explains how to register the **DevMind MCP server** with
Claude Desktop so you can query Arjun's project knowledge base directly
from any Claude conversation.

---

## What this server exposes

| Tool | Description |
|---|---|
| `search_portfolio` | Semantic search across GitHub projects, LinkedIn, certifications, and portfolio content |
| `list_sources` | Returns a full inventory of what is indexed in the team knowledge base |
| `ask_portfolio` | LangGraph-orchestrated Q&A (`guardrail_input -> retrieve -> grade_relevance -> generate/abstain`) with citations and graceful chunk fallback if no LLM is configured |

---

## Prerequisites

1. **Python 3.10+** with dependencies installed:
   ```powershell
   pip install mcp sentence-transformers chromadb
   ```

2. **Vector DB must be populated**:
   - **Local mode** (your private data): run `python scripts/vectorize.py` (or `merge_teammates.py`), and set `DEVMIND_MODE=local` if needed.
   - **Demo mode** (fictional corpus): run `python scripts/build_demo_index.py`, and set `DEVMIND_MODE=demo`.

3. **Claude Desktop** (any version that supports MCP) installed and running.

---

## Registering with Claude Desktop

### 1. Find your Claude Desktop config file

On **Windows**, the config file is located at:

```
%APPDATA%\Claude\claude_desktop_config.json
```

Open it in any text editor (or create it if it doesn't exist).

### 2. Add the DevMind MCP server entry

Add the following JSON snippet inside the `"mcpServers"` object.
Replace the path values if your project is in a different location.

```json
{
  "mcpServers": {
    "devmind": {
      "command": "C:\\Users\\asus\\AppData\\Local\\Programs\\Python\\Python310\\python.exe",
      "args": [
        "D:\\Projects\\Projects\\DevMind\\scripts\\mcp_server.py"
      ],
      "env": {
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

> **Tip:** If `claude_desktop_config.json` already has other MCP servers,
> just add `"devmind": { ... }` as a new key inside the existing
> `"mcpServers"` object — don't replace the whole file.

### 3. Restart Claude Desktop

Fully quit and reopen Claude Desktop. The DevMind server will appear
in the tool list on the next conversation.

---

## Verifying it works

After registering, start a new Claude conversation and ask:

> *"Use the DevMind list_sources tool to show me what's indexed in the knowledge base."*

Then try a search:

> *"Use search_portfolio to find Arjun's projects related to crowd safety detection."*

---

## Tool reference

### `search_portfolio`

| Parameter | Type | Required | Description |
|---|---|---|---|
| `query` | string | ✅ | Natural language question or keywords |
| `source_type` | string | ❌ | Filter to `repos`, `linkedin`, `certificates`, or `portfolio` |
| `top_k` | integer | ❌ | Results to return (default 5, max 20) |

**Example response item:**
```json
{
  "score": 0.728,
  "source_type": "repos",
  "title": "AlignMate-Fullstack",
  "section": "Description",
  "content": "AlignMate is a full-stack, real-time posture detection..."
}
```

Scores ≥ 0.4 are generally strong matches. Scores < 0.3 may be tangential.

---

### `list_sources`

No parameters. Returns:

```json
{
  "total_chunks": 208,
  "by_source": {
    "repos": 182,
    "linkedin": 5,
    "certificates": 15,
    "portfolio": 6
  },
  "members": ["aashi", "arjun", "hardik"]
}
```

### `ask_portfolio`

| Parameter | Type | Required | Description |
|---|---|---|---|
| `query` | string | ✅ | Natural language question |
| `source_type` | string | ❌ | Filter to `repos`, `linkedin`, `certificates`, or `portfolio` |
| `member_name` | string | ❌ | Teammate filter (`arjun`, `hardik`, `aashi`) |
| `top_k` | integer | ❌ | Max chunks to retrieve (default 5, max 20) |

Returns `{query, answer, citations, chunks, abstained, degraded, blocked, block_reason}`. When `GROQ_API_KEY` or local Ollama is unavailable, `degraded` is `true` and `answer` returns the top matching chunks.

---

## Running the server manually (for debugging)

You can start the server directly in a terminal to check for import errors:

```powershell
cd D:\Projects\Projects\DevMind
python scripts/mcp_server.py
```

The server will block waiting for MCP messages on stdin. Press `Ctrl+C` to exit.
Server logs (connection info, errors) are written to **stderr** so they won't
interfere with the MCP stdio stream.

---

## File structure

```
DevMind/
├── scripts/
│   ├── retrieval.py      ← Shared embedding + ChromaDB retrieval engine
│   ├── mcp_server.py     ← MCP server (this file exposes the tools)
│   ├── query.py          ← CLI query tool (imports from retrieval.py)
│   └── vectorize.py      ← Embedding pipeline (run to update the DB)
└── vectordb/             ← ChromaDB persistent storage
```

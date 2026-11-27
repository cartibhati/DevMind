import base64
import json
import zlib
import urllib.request
import os

def generate_mermaid_url(graph_def):
    state = {
        "code": graph_def,
        "mermaid": {"theme": "default"}
    }
    json_str = json.dumps(state)
    b64 = base64.urlsafe_b64encode(json_str.encode('utf-8')).decode('utf-8')
    return f"https://mermaid.ink/img/{b64}?type=png&bgColor=ffffff"

def download_image(url, filename):
    print(f"Downloading {filename}...")
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response, open(filename, 'wb') as out_file:
            out_file.write(response.read())
        print(f"Saved {filename}")
    except Exception as e:
        print(f"Error downloading {filename}: {e}")

# Figure 5.1: Layered System Architecture (TB)
fig_5_1 = """
graph TB
    subgraph Data_Sources
        A1[GitHub Repos]
        A2[Certificate PDFs]
        A3[LinkedIn PDF Export]
        A4[arjuns.tech]
    end
    subgraph Ingestion_Pipeline
        B1[Extract Text]
        B2[Chunk Documents]
        B3[Embed via SentenceTransformers]
    end
    subgraph Vector_Database
        C[(ChromaDB devmind team knowledge)]
    end
    subgraph DevMind_System
        D1[LangGraph Orchestrated RAG]
        D2[MCP Server Interface]
        D3[LiteLLM Gateway]
        D4[Guardrails Input/Output]
    end
    subgraph AI_Clients
        E1[Claude Desktop]
        E2[MCP-Compatible Assistants]
    end

    A1 --> B1
    A2 --> B1
    A3 --> B1
    A4 --> B1
    B1 --> B2
    B2 --> B3
    B3 --> C

    D4 --> D2
    D2 --> D1
    D1 -->|Retrieve| C
    D1 -->|Generate| D3
    D3 -->|Groq or Ollama| D1
    
    Data_Sources -.-> Ingestion_Pipeline
    Ingestion_Pipeline -.-> Vector_Database
    Vector_Database -.-> DevMind_System
    DevMind_System -.-> AI_Clients
"""

# Figure 5.2: Ingestion & RAG Query Flow
fig_5_2 = """
sequenceDiagram
    participant UserClient as MCP Client
    participant Server as DevMind Server
    participant DB as Vector DB
    participant LLM as LiteLLM Gateway
    
    UserClient->>Server: search portfolio
    activate Server
    Server->>Server: Input Guardrails Check
    Server->>DB: Embed Query and Semantic Search
    activate DB
    DB-->>Server: Top-K Relevant Chunks
    deactivate DB
    Server->>LLM: Generate Answer with Context
    activate LLM
    LLM-->>Server: Generated Response
    deactivate LLM
    Server->>Server: Output Guardrails Check
    Server-->>UserClient: Final Formatted Answer
    deactivate Server
"""

# Figure 5.3: Evaluation & Red-Team Loop
fig_5_3 = """
graph LR
    A((GitHub Actions Timer)) -->|Triggers| B[Automated Evaluator]
    B -->|Golden-Set Queries| C(DevMind MCP Server)
    B -->|Adversarial Prompts| C
    C -->|RAG Results| B
    B -->|Metrics Analysis| D[Evaluation Dashboard]
    
    subgraph Dashboard_Metrics
        D1[Retrieval Accuracy or Drift]
        D2[Attack Success Rate ASR]
    end
    D -.-> D1
    D -.-> D2
"""

# Figure 7.1: Gantt Timeline
fig_7_1 = """
gantt
    title DevMind Project Timeline
    dateFormat  YYYY-MM-DD
    axisFormat  %m-%d
    
    section Phase 1
    Analysis and Design     :a1, 2026-02-01, 14d
    
    section Phase 2
    Dev Foundation       :a2, 2026-02-15, 21d
    Dev Continuous Eval  :a3, after a2, 14d
    Dev Red-Teaming      :a4, after a3, 14d
    
    section Phase 3
    Testing and Validation :a5, after a4, 14d
    
    section Phase 4
    Doc and Presentation :a6, after a5, 14d
"""

if __name__ == "__main__":
    download_image(generate_mermaid_url(fig_5_1), "C:/Users/asus/.gemini/antigravity-ide/brain/9074359e-62cc-4b0c-bc54-6813736e9a08/scratch/fig_5_1_v3.png")
    download_image(generate_mermaid_url(fig_5_2), "C:/Users/asus/.gemini/antigravity-ide/brain/9074359e-62cc-4b0c-bc54-6813736e9a08/scratch/fig_5_2_v3.png")
    download_image(generate_mermaid_url(fig_5_3), "C:/Users/asus/.gemini/antigravity-ide/brain/9074359e-62cc-4b0c-bc54-6813736e9a08/scratch/fig_5_3_v3.png")
    download_image(generate_mermaid_url(fig_7_1), "C:/Users/asus/.gemini/antigravity-ide/brain/9074359e-62cc-4b0c-bc54-6813736e9a08/scratch/fig_7_1_v3.png")

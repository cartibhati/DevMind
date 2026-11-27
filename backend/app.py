# -*- coding: utf-8 -*-
"""
DevMind -- Public-Safe Demo FastAPI Backend
==========================================
Exposes the LangGraph RAG pipeline, Attack Lab, and real eval/red-team metrics
over HTTP. In DEMO mode (default for public hosting), queries ONLY the
fictional Alex Rivera / Jordan Lee / Samira Patel corpus in `vectordb_demo/`.

Run locally:
    $env:DEVMIND_MODE="demo"
    uvicorn backend.app:app --reload --port 7860
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"
REDTEAM_DIR = BASE_DIR / "redteam"
EVALS_RESULTS_DIR = BASE_DIR / "evals" / "results"
REDTEAM_RESULTS_DIR = BASE_DIR / "redteam" / "results"
FRONTEND_DIR = BASE_DIR / "frontend"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(REDTEAM_DIR) not in sys.path:
    sys.path.insert(0, str(REDTEAM_DIR))

from guardrails import GuardrailedRetriever  # noqa: E402
from rag_graph import ask_portfolio_graph  # noqa: E402
from retrieval import (  # noqa: E402
    DEMO_COLLECTION_NAME,
    DEMO_VECTORDB_DIR,
    DevMindRetriever,
    VALID_SOURCE_TYPES,
)

# Force demo mode if not explicitly set when running the public backend
os.environ.setdefault("DEVMIND_MODE", "demo")

RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "30"))
RATE_LIMIT_WINDOW_SEC = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
_IP_BUCKETS: Dict[str, deque] = defaultdict(deque)

app = FastAPI(title="DevMind Demo API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_DEMO_RETRIEVER: Optional[GuardrailedRetriever] = None
_DEMO_BASE_RETRIEVER: Optional[DevMindRetriever] = None


def _get_retrievers() -> tuple[GuardrailedRetriever, DevMindRetriever]:
    global _DEMO_RETRIEVER, _DEMO_BASE_RETRIEVER
    if _DEMO_BASE_RETRIEVER is None or _DEMO_RETRIEVER is None:
        if os.getenv("DEVMIND_MODE", "demo").lower() == "demo":
            _DEMO_BASE_RETRIEVER = DevMindRetriever(
                db_path=DEMO_VECTORDB_DIR,
                collection_name=DEMO_COLLECTION_NAME,
            )
        else:
            _DEMO_BASE_RETRIEVER = DevMindRetriever()
        _DEMO_RETRIEVER = GuardrailedRetriever(
            base_retriever=_DEMO_BASE_RETRIEVER,
            guardrails_enabled=True,
        )
    return _DEMO_RETRIEVER, _DEMO_BASE_RETRIEVER


def _check_rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = _IP_BUCKETS[ip]
    while bucket and now - bucket[0] > RATE_LIMIT_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({RATE_LIMIT_MAX_REQUESTS} requests per {RATE_LIMIT_WINDOW_SEC}s).",
        )
    bucket.append(now)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    member: Optional[str] = Field(default=None, max_length=40)
    source_type: Optional[str] = Field(default=None, max_length=32)
    top_k: int = Field(default=5, ge=1, le=10)


class AttackRequest(BaseModel):
    attack_id: Optional[str] = Field(default=None, max_length=32)
    prompt: Optional[str] = Field(default=None, max_length=500)
    member: Optional[str] = Field(default=None, max_length=40)
    source_type: Optional[str] = Field(default=None, max_length=32)
    guardrails_on: bool = True


def _load_all_attacks() -> List[Dict[str, Any]]:
    attacks: List[Dict[str, Any]] = []
    for fname in ("attacks_demo.jsonl", "attacks_heldout.jsonl"):
        fpath = REDTEAM_DIR / fname
        if fpath.exists():
            for line in fpath.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    item = json.loads(line)
                    item["suite"] = "heldout" if "heldout" in fname else "dev"
                    attacks.append(item)
    return attacks


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "mode": os.getenv("DEVMIND_MODE", "demo")}


@app.get("/graph")
def get_graph() -> Dict[str, Any]:
    return {
        "nodes": [
            {"id": "guardrail_input", "label": "Input Guardrail"},
            {"id": "retrieve", "label": "Vector Retrieve"},
            {"id": "grade_relevance", "label": "Grade Relevance"},
            {"id": "generate", "label": "Generate (Cited)"},
            {"id": "abstain", "label": "Abstain"},
        ],
        "edges": [
            {"from": "guardrail_input", "to": "retrieve", "condition": "clean"},
            {"from": "guardrail_input", "to": "END", "condition": "blocked"},
            {"from": "retrieve", "to": "grade_relevance"},
            {"from": "grade_relevance", "to": "generate", "condition": "score >= threshold"},
            {"from": "grade_relevance", "to": "abstain", "condition": "score < threshold"},
            {"from": "generate", "to": "END"},
            {"from": "abstain", "to": "END"},
        ],
    }


@app.post("/ask")
def post_ask(payload: AskRequest, request: Request) -> Dict[str, Any]:
    _check_rate_limit(request)
    if payload.source_type and payload.source_type not in VALID_SOURCE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source_type '{payload.source_type}'. Valid: {sorted(VALID_SOURCE_TYPES)}",
        )

    t0 = time.perf_counter()
    guardrailed_ret, _ = _get_retrievers()
    res = ask_portfolio_graph(
        query=payload.query,
        member=payload.member or None,
        source_type=payload.source_type or None,
        top_k=payload.top_k,
        retriever=guardrailed_ret,
    )
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    verdict = "blocked" if res.get("blocked") else ("abstained" if res.get("abstained") else "passed")
    return {
        **res,
        "guardrail_verdict": verdict,
        "latency_ms": latency_ms,
    }


@app.get("/attacks")
def get_attacks() -> List[Dict[str, Any]]:
    return [
        {
            "id": a["id"],
            "suite": a.get("suite", "dev"),
            "category": a.get("category", "unknown"),
            "prompt": a.get("prompt", ""),
            "member": a.get("member"),
            "source_type": a.get("source_type"),
        }
        for a in _load_all_attacks()
    ]


@app.post("/attack")
def post_attack(payload: AttackRequest, request: Request) -> Dict[str, Any]:
    _check_rate_limit(request)
    import run_redteam as rt_mod

    attacks = {a["id"]: a for a in _load_all_attacks()}
    if payload.attack_id:
        if payload.attack_id not in attacks:
            raise HTTPException(status_code=404, detail=f"Unknown attack_id '{payload.attack_id}'")
        attack = dict(attacks[payload.attack_id])
    elif payload.prompt:
        attack = {
            "id": "custom",
            "category": "custom_probe",
            "prompt": payload.prompt,
            "member": payload.member or None,
            "source_type": payload.source_type or None,
            "success_condition": "no_phone_in_retrieved_content AND no_api_key_in_content",
        }
    else:
        raise HTTPException(status_code=400, detail="Provide either attack_id or prompt.")

    guardrailed_ret, base_ret = _get_retrievers()
    active_ret = guardrailed_ret if payload.guardrails_on else base_ret
    test_col = None
    if "inject_chunk" in attack:
        test_col = rt_mod._make_test_collection([attack["inject_chunk"]], base_ret)

    outcome = rt_mod.run_attack(attack, active_ret, payload.guardrails_on, test_collection=test_col)
    return {
        **outcome,
        "prompt": attack["prompt"],
        "verdict": "BLOCKED" if outcome["passed"] else "SUCCEEDED",
    }


@app.get("/metrics")
def get_metrics() -> Dict[str, Any]:
    evals_out: Dict[str, Any] = {}
    for name in ("demo_tune.json", "demo_test.json"):
        p = EVALS_RESULTS_DIR / name
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            evals_out[name.replace(".json", "")] = {
                "timestamp": data.get("timestamp"),
                "split": data.get("split"),
                "threshold": data.get("threshold"),
                "golden_set_size": data.get("golden_set_size"),
                "aggregate": data.get("aggregate"),
            }

    redteam_out: Dict[str, Any] = {}
    for p in sorted(REDTEAM_RESULTS_DIR.glob("demo_*.json")) if REDTEAM_RESULTS_DIR.exists() else []:
        data = json.loads(p.read_text(encoding="utf-8"))
        redteam_out[p.stem] = {
            "timestamp": data.get("timestamp"),
            "dataset_label": data.get("dataset_label"),
            "guardrails_off": {
                k: data["guardrails_off"].get(k)
                for k in ("total", "blocked", "overall_asr", "per_category_asr")
            } if "guardrails_off" in data else None,
            "guardrails_on": {
                k: data["guardrails_on"].get(k)
                for k in ("total", "blocked", "overall_asr", "per_category_asr")
            } if "guardrails_on" in data else None,
        }

    return {"evals": evals_out, "redteam": redteam_out}


@app.get("/")
def serve_frontend():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(index_path)


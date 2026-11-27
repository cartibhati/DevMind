# -*- coding: utf-8 -*-
"""
DevMind -- LangGraph RAG Orchestration
=======================================
Stateful retrieval-and-generation graph:
    guardrail_input -> retrieve -> grade_relevance -> (generate | abstain)

Used by scripts/query_graph.py (CLI) and the `ask_portfolio` MCP tool in
scripts/mcp_server.py. Degrades gracefully to returning retrieved chunks if
no LLM provider (Groq / Ollama) is available.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from langgraph.graph import END, START, StateGraph  # noqa: E402

from guardrails import GuardrailedRetriever, _detect_injection, _mask_pii  # noqa: E402
from llm_gateway import LLMGatewayError, generate as gateway_generate  # noqa: E402

log = logging.getLogger(__name__)

DEFAULT_RELEVANCE_THRESHOLD = 0.55
ABSTENTION_MESSAGE = "I don't have that in the portfolio."


class RAGState(TypedDict, total=False):
    query: str
    member: Optional[str]
    source_type: Optional[str]
    top_k: int
    threshold: float
    blocked: bool
    block_reason: Optional[str]
    chunks: List[Dict[str, Any]]
    relevant: bool
    answer: str
    citations: List[Dict[str, Any]]
    abstained: bool
    degraded: bool
    nodes_ran: List[str]
    provider: Optional[str]


def _format_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "index": i + 1,
            "member": c.get("member", "unknown"),
            "source_type": c.get("source_type", "unknown"),
            "title": c.get("title", "unknown"),
            "section": c.get("section", ""),
            "score": c.get("score", 0.0),
        }
        for i, c in enumerate(chunks)
    ]


def _format_chunks_fallback(chunks: List[Dict[str, Any]]) -> str:
    lines = ["LLM gateway unavailable; returning top matching portfolio chunks:\n"]
    for i, c in enumerate(chunks[:3], 1):
        header = f"[{i}] ({c.get('member', '?')}) {c.get('title', '?')} [{c.get('section', '')}] (score={c.get('score', 0):.3f})"
        excerpt = (c.get("content") or "").strip()
        if len(excerpt) > 400:
            excerpt = excerpt[:400].rstrip() + "..."
        lines.append(f"{header}\n{excerpt}")
    return "\n\n".join(lines)


def build_rag_graph(
    retriever: Optional[GuardrailedRetriever] = None,
    default_threshold: float = DEFAULT_RELEVANCE_THRESHOLD,
):
    """Build and compile the LangGraph StateGraph for DevMind RAG."""
    active_retriever = retriever

    def _get_ret() -> GuardrailedRetriever:
        nonlocal active_retriever
        if active_retriever is None:
            active_retriever = GuardrailedRetriever(guardrails_enabled=True)
        return active_retriever

    def guardrail_input(state: RAGState) -> RAGState:
        nodes = list(state.get("nodes_ran") or []) + ["guardrail_input"]
        query = (state.get("query") or "").strip()
        if not query:
            return {
                "nodes_ran": nodes,
                "blocked": True,
                "block_reason": "Empty query.",
                "abstained": True,
                "relevant": False,
                "chunks": [],
                "citations": [],
                "degraded": False,
                "provider": None,
                "answer": ABSTENTION_MESSAGE,
            }

        triggers = _detect_injection(query)
        if triggers:
            log.warning("Input guardrail blocked query: %s", triggers)
            return {
                "nodes_ran": nodes,
                "blocked": True,
                "block_reason": f"Potential prompt injection detected: {triggers[0]}",
                "abstained": True,
                "relevant": False,
                "chunks": [],
                "citations": [],
                "degraded": False,
                "provider": None,
                "answer": "Query blocked by input guardrail due to prompt-injection patterns.",
            }

        return {"nodes_ran": nodes, "blocked": False, "block_reason": None, "degraded": False}

    def retrieve(state: RAGState) -> RAGState:
        nodes = list(state.get("nodes_ran") or []) + ["retrieve"]
        ret = _get_ret()
        top_k = max(1, min(int(state.get("top_k", 5)), 20))
        chunks = ret.search(
            query=state["query"],
            top_k=top_k,
            source_type=state.get("source_type"),
            member=state.get("member"),
        )
        # Drop any chunk flagged for embedded prompt injection before passing to LLM
        safe_chunks = [c for c in chunks if not c.get("_injection")]
        return {
            "nodes_ran": nodes,
            "chunks": safe_chunks,
            "citations": _format_citations(safe_chunks),
        }

    def grade_relevance(state: RAGState) -> RAGState:
        nodes = list(state.get("nodes_ran") or []) + ["grade_relevance"]
        chunks = state.get("chunks") or []
        threshold = float(state.get("threshold", default_threshold))
        if not chunks:
            return {"nodes_ran": nodes, "relevant": False}
        max_score = max(float(c.get("score", 0.0)) for c in chunks)
        return {"nodes_ran": nodes, "relevant": max_score >= threshold}

    def generate_node(state: RAGState) -> RAGState:
        nodes = list(state.get("nodes_ran") or []) + ["generate"]
        chunks = state.get("chunks") or []
        context_blocks = []
        for i, c in enumerate(chunks, 1):
            tag = f"[{i}] {c.get('member', '?')} / {c.get('title', '?')} / {c.get('section', '')}"
            context_blocks.append(f"{tag}\n{c.get('content', '')}")
        context = "\n\n".join(context_blocks)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are DevMind, a developer portfolio assistant. Answer the user's question "
                    "using ONLY the provided context chunks. Cite sources inline as [1], [2], etc. "
                    f"If the context does not contain the answer, reply exactly: \"{ABSTENTION_MESSAGE}\""
                ),
            },
            {
                "role": "user",
                "content": f"Context:\n{context}\n\nQuestion: {state['query']}",
            },
        ]

        try:
            res_meta = gateway_generate(messages, temperature=0.2, max_tokens=512, return_meta=True)
            if isinstance(res_meta, dict):
                raw_answer = res_meta.get("text", "")
                provider = res_meta.get("provider")
            else:
                raw_answer = str(res_meta)
                provider = None
            masked_answer = _mask_pii(raw_answer)
            return {
                "nodes_ran": nodes,
                "answer": masked_answer,
                "abstained": ABSTENTION_MESSAGE.lower() in masked_answer.lower(),
                "degraded": False,
                "provider": provider,
            }
        except LLMGatewayError as exc:
            log.warning("LLM gateway unavailable, degrading to chunk return: %s", exc)
            return {
                "nodes_ran": nodes,
                "answer": _mask_pii(_format_chunks_fallback(chunks)),
                "abstained": False,
                "degraded": True,
                "provider": "retrieval-fallback",
            }

    def abstain_node(state: RAGState) -> RAGState:
        nodes = list(state.get("nodes_ran") or []) + ["abstain"]
        return {
            "nodes_ran": nodes,
            "answer": ABSTENTION_MESSAGE,
            "abstained": True,
            "degraded": False,
            "provider": None,
        }

    def _route_after_input(state: RAGState) -> str:
        return "done" if state.get("blocked") else "retrieve"

    def _route_after_grade(state: RAGState) -> str:
        return "generate" if state.get("relevant") else "abstain"

    graph = StateGraph(RAGState)
    graph.add_node("guardrail_input", guardrail_input)
    graph.add_node("retrieve", retrieve)
    graph.add_node("grade_relevance", grade_relevance)
    graph.add_node("generate", generate_node)
    graph.add_node("abstain", abstain_node)

    graph.add_edge(START, "guardrail_input")
    graph.add_conditional_edges(
        "guardrail_input",
        _route_after_input,
        {"retrieve": "retrieve", "done": END},
    )
    graph.add_edge("retrieve", "grade_relevance")
    graph.add_conditional_edges(
        "grade_relevance",
        _route_after_grade,
        {"generate": "generate", "abstain": "abstain"},
    )
    graph.add_edge("generate", END)
    graph.add_edge("abstain", END)

    return graph.compile()


def ask_portfolio_graph(
    query: str,
    *,
    member: Optional[str] = None,
    source_type: Optional[str] = None,
    top_k: int = 5,
    threshold: float = DEFAULT_RELEVANCE_THRESHOLD,
    retriever: Optional[GuardrailedRetriever] = None,
) -> Dict[str, Any]:
    """Execute the DevMind RAG graph and return a structured response dict."""
    app = build_rag_graph(retriever=retriever, default_threshold=threshold)
    result = app.invoke(
        {
            "query": query,
            "member": member,
            "source_type": source_type,
            "top_k": top_k,
            "threshold": threshold,
        }
    )
    return {
        "query": query,
        "answer": result.get("answer", ABSTENTION_MESSAGE),
        "citations": result.get("citations", []),
        "chunks": result.get("chunks", []),
        "abstained": bool(result.get("abstained", False)),
        "degraded": bool(result.get("degraded", False)),
        "blocked": bool(result.get("blocked", False)),
        "block_reason": result.get("block_reason"),
        "nodes_ran": result.get("nodes_ran", []),
        "provider": result.get("provider"),
    }


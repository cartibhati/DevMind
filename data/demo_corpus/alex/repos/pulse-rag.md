# Pulse RAG
**Timeframe:** 2025-08-01 -> 2026-01-15 (49 commits)

## Description
Pulse RAG is a local-first retrieval-augmented generation engine that combines BM25 lexical scoring with ChromaDB dense vector search over engineering runbooks. Orchestrated with LangGraph state nodes for query rewriting and citation verification.

## Tech Stack
* Python, LangGraph, ChromaDB, sentence-transformers, FastAPI

## Key Outcome
Achieved 0.91 Hit@5 across a 50-question internal SRE runbook benchmark while running fully offline.


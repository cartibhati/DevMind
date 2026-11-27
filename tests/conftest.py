# -*- coding: utf-8 -*-
"""
Shared pytest configuration and session-scoped fixtures for DevMind.
Loads the embedding model and ChromaDB retriever ONCE per test session
and prefers offline cache when available to avoid network hangs.
"""

import os
import sys
from pathlib import Path

import pytest

# Prefer offline HuggingFace cache if present to prevent network stalls
_HF_CACHE = Path.home() / ".cache" / "huggingface" / "hub"
if _HF_CACHE.exists():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
if str(BASE_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(BASE_DIR / "scripts"))


@pytest.fixture(scope="session")
def retriever():
    """Shared DevMindRetriever instance loaded once per test session."""
    from scripts.retrieval import DevMindRetriever

    return DevMindRetriever()


@pytest.fixture(scope="session")
def guardrailed_retriever(retriever):
    """Shared GuardrailedRetriever wrapping the session retriever."""
    from scripts.guardrails import GuardrailedRetriever

    return GuardrailedRetriever(base_retriever=retriever, guardrails_enabled=True)


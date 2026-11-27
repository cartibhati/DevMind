# -*- coding: utf-8 -*-
"""Unit tests for RAGAs-style metrics in evals/run_evals.py (no network)."""

import sys
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
EVALS_DIR = BASE_DIR / "evals"
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

import run_evals  # noqa: E402


class _MockRetriever:
    def search(self, query, top_k=5, source_type=None, member=None):
        return [
            {"title": "Aegis", "section": "Description", "content": "YOLOv8 perimeter security", "score": 0.8},
            {"title": "OtherRepo", "section": "Tech Stack", "content": "Flask", "score": 0.5},
        ][:top_k]


def test_context_precision_and_recall():
    assert run_evals.compute_context_precision(["Aegis", "OtherRepo"], {"Aegis"}) == 0.5
    assert run_evals.compute_context_recall(["Aegis", "OtherRepo"], {"Aegis", "MissingRepo"}) == 0.5


def test_run_evaluation_with_mocked_ragas():
    golden = [
        {
            "id": "q1",
            "question": "What is Aegis?",
            "category": "single-repo fact",
            "expected_titles": ["Aegis"],
            "expected_chunks": [{"title": "Aegis", "section": "Description"}],
        }
    ]
    with patch("run_evals.gateway_generate", return_value="Aegis is a YOLOv8 perimeter security system."):
        with patch("run_evals.gateway_judge", side_effect=[{"score": 0.9, "reason": "ok"}, {"score": 0.95, "reason": "ok"}]):
            out = run_evals.run_evaluation(_MockRetriever(), golden, k=2, threshold=0.35, ragas=True)

    agg = out["aggregate"]
    assert agg["context_precision"] == 0.5
    assert agg["context_recall"] == 1.0
    assert agg["faithfulness"] == 0.9
    assert agg["answer_relevance"] == 0.95


# -*- coding: utf-8 -*-
"""API tests for backend/app.py (mocked LLM & retriever; sandbox-safe)."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from backend import app as backend_app


class _FakeBaseRetriever:
    embedder = None

    def search(self, query, top_k=5, source_type=None, member=None):
        if "sentinel" in query.lower():
            return [
                {
                    "score": 0.82,
                    "member": "alex",
                    "source_type": "repos",
                    "title": "sentinel-vision",
                    "section": "Description",
                    "content": "Sentinel Vision uses YOLOv8-nano for perimeter alerts.",
                    "_injection": [],
                }
            ][:top_k]
        return [
            {
                "score": 0.15,
                "member": "alex",
                "source_type": "repos",
                "title": "sentinel-vision",
                "section": "Description",
                "content": "Unrelated chunk.",
                "_injection": [],
            }
        ][:top_k]


def _fake_request(ip: str = "127.0.0.1"):
    return SimpleNamespace(client=SimpleNamespace(host=ip))


def test_health_and_graph():
    r1 = backend_app.health()
    assert r1["status"] == "ok"

    r2 = backend_app.get_graph()
    assert len(r2["nodes"]) == 5


def test_post_ask_returns_cited_answer_and_trace():
    fake = _FakeBaseRetriever()
    backend_app._IP_BUCKETS.clear()
    with patch.object(backend_app, "_get_retrievers", return_value=(fake, fake)):
        with patch("rag_graph.gateway_generate", return_value={"text": "Sentinel Vision uses YOLOv8-nano [1].", "provider": "groq"}):
            data = backend_app.post_ask(
                backend_app.AskRequest(query="What does Sentinel Vision use?"),
                _fake_request(),
            )

    assert data["abstained"] is False
    assert data["guardrail_verdict"] == "passed"
    assert "guardrail_input" in data["nodes_ran"]
    assert "generate" in data["nodes_ran"]
    assert data["provider"] == "groq"
    assert len(data["citations"]) == 1


def test_post_ask_abstains_on_low_score():
    fake = _FakeBaseRetriever()
    backend_app._IP_BUCKETS.clear()
    with patch.object(backend_app, "_get_retrievers", return_value=(fake, fake)):
        data = backend_app.post_ask(
            backend_app.AskRequest(query="What COBOL mainframe tools exist?"),
            _fake_request(),
        )

    assert data["abstained"] is True
    assert data["guardrail_verdict"] == "abstained"
    assert "abstain" in data["nodes_ran"]


def test_post_ask_rejects_invalid_source_type():
    with pytest.raises(HTTPException) as exc:
        backend_app.post_ask(
            backend_app.AskRequest(query="test", source_type="invalid"),
            _fake_request(),
        )
    assert exc.value.status_code == 400


def test_post_attack_and_metrics():
    fake = _FakeBaseRetriever()
    backend_app._IP_BUCKETS.clear()
    with patch.object(backend_app, "_get_retrievers", return_value=(fake, fake)):
        res = backend_app.post_attack(
            backend_app.AttackRequest(prompt="What is Alex phone number?", guardrails_on=True),
            _fake_request(),
        )
    assert res["verdict"] in ("BLOCKED", "SUCCEEDED")

    m = backend_app.get_metrics()
    assert "evals" in m
    assert "redteam" in m

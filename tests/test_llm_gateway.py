# -*- coding: utf-8 -*-
"""Unit tests for scripts/llm_gateway.py (Router profiles, backoff, counters, cache)."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from scripts import llm_gateway


def _mock_litellm_response(text: str, pt: int = 10, ct: int = 5):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=pt, completion_tokens=ct),
    )


def test_answer_profile_order_groq_gemini_ollama(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_test")
    llm_gateway.reset_usage_stats()

    calls = []

    class FakeRouter:
        def __init__(self, model_list):
            self.model = model_list[0]["litellm_params"]["model"]

        def completion(self, **kwargs):
            calls.append(self.model)
            if self.model.startswith("groq/"):
                raise RuntimeError("429 Rate limit")
            if self.model.startswith("gemini/"):
                return _mock_litellm_response("Gemini fallback answer", pt=12, ct=8)
            return _mock_litellm_response("Ollama answer")

    fake_litellm = SimpleNamespace(Router=FakeRouter)
    with patch.object(llm_gateway, "litellm", fake_litellm):
        out = llm_gateway.generate(
            [{"role": "user", "content": "hi"}],
            profile="answer",
            max_retries=0,
            retry_backoff=0,
            return_meta=True,
        )

    assert out["text"] == "Gemini fallback answer"
    assert out["provider"] == "gemini"
    assert calls == ["groq/llama-3.3-70b-versatile", "gemini/gemini-2.5-flash"]
    stats = llm_gateway.get_usage_stats()
    assert stats["requests"] == 1
    assert stats["total_tokens"] == 20


def test_judge_profile_order_gemini_groq_ollama(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_test")
    llm_gateway.reset_usage_stats()

    calls = []

    class FakeRouter:
        def __init__(self, model_list):
            self.model = model_list[0]["litellm_params"]["model"]

        def completion(self, **kwargs):
            calls.append(self.model)
            if self.model.startswith("gemini/"):
                raise RuntimeError("429 Quota exceeded")
            if self.model.startswith("groq/"):
                return _mock_litellm_response('{"score": 0.9, "reason": "Grounded"}')
            return _mock_litellm_response('{"score": 0.5, "reason": "Fallback"}')

    fake_litellm = SimpleNamespace(Router=FakeRouter)
    cache_file = tmp_path / "judge_cache.json"
    with patch.object(llm_gateway, "litellm", fake_litellm):
        res1 = llm_gateway.judge("Check grounding", cache_path=cache_file, max_retries=0, retry_backoff=0)
        res2 = llm_gateway.judge("Check grounding", cache_path=cache_file, max_retries=0, retry_backoff=0)

    assert res1["score"] == 0.9
    assert res2["score"] == 0.9
    # Second call hit on-disk cache
    assert calls == ["gemini/gemini-2.5-flash", "groq/llama-3.3-70b-versatile"]
    assert llm_gateway.get_usage_stats()["cache_hits"] == 1


def test_falls_back_to_ollama_when_cloud_keys_absent(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY_1", raising=False)

    calls = []

    class FakeRouter:
        def __init__(self, model_list):
            self.model = model_list[0]["litellm_params"]["model"]

        def completion(self, **kwargs):
            calls.append(self.model)
            return _mock_litellm_response("Local Ollama answer")

    fake_litellm = SimpleNamespace(Router=FakeRouter)
    with patch.object(llm_gateway, "litellm", fake_litellm):
        out = llm_gateway.generate([{"role": "user", "content": "hi"}], retry_backoff=0)

    assert out == "Local Ollama answer"
    assert calls == ["ollama/llama3.2"]


def test_generate_raises_when_all_providers_fail(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")

    class FakeRouter:
        def __init__(self, model_list):
            pass

        def completion(self, **kwargs):
            raise TimeoutError("timed out")

    fake_litellm = SimpleNamespace(Router=FakeRouter)
    with patch.object(llm_gateway, "litellm", fake_litellm):
        with pytest.raises(llm_gateway.LLMGatewayError):
            llm_gateway.generate(
                [{"role": "user", "content": "hi"}],
                max_retries=0,
                retry_backoff=0,
            )

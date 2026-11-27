# -*- coding: utf-8 -*-
"""
DevMind -- LLM Gateway (LiteLLM Router Profiles + Fallback)
===========================================================
Zero-cost LLM gateway with two routing profiles:
    - "answer" (default): Groq -> Gemini (free tier) -> Local Ollama
    - "judge"  (evals):   Gemini (free tier) -> Groq -> Local Ollama

Features:
    - Uses `litellm.Router` when `litellm` is installed, with a clean
      `langchain_*` / `google-genai` fallback if `litellm` is absent.
    - Exponential backoff on 429 rate limits and transient timeouts.
    - Per-run request and token usage counters (`get_usage_stats()`).
    - On-disk JSON cache for `judge()` outputs (`evals/.judge_cache.json`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

try:
    import litellm  # type: ignore
except ImportError:
    litellm = None  # type: ignore

log = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_JUDGE_CACHE_PATH = BASE_DIR / "evals" / ".judge_cache.json"

DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 2

PROFILES = {
    "answer": ("groq", "gemini", "ollama"),
    "judge": ("gemini", "groq", "ollama"),
}

_USAGE_STATS: Dict[str, Any] = {
    "requests": 0,
    "cache_hits": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0,
    "by_provider": {},
}


class LLMGatewayError(RuntimeError):
    """Raised when all configured LLM providers fail."""


def get_usage_stats() -> Dict[str, Any]:
    """Return a copy of per-run request and token counters."""
    return {
        **_USAGE_STATS,
        "by_provider": dict(_USAGE_STATS["by_provider"]),
    }


def reset_usage_stats() -> None:
    """Reset per-run request and token counters."""
    _USAGE_STATS["requests"] = 0
    _USAGE_STATS["cache_hits"] = 0
    _USAGE_STATS["prompt_tokens"] = 0
    _USAGE_STATS["completion_tokens"] = 0
    _USAGE_STATS["total_tokens"] = 0
    _USAGE_STATS["by_provider"] = {}


def _record_usage(provider: str, prompt_tok: int = 0, comp_tok: int = 0) -> None:
    _USAGE_STATS["requests"] += 1
    _USAGE_STATS["prompt_tokens"] += prompt_tok
    _USAGE_STATS["completion_tokens"] += comp_tok
    _USAGE_STATS["total_tokens"] += prompt_tok + comp_tok
    _USAGE_STATS["by_provider"][provider] = _USAGE_STATS["by_provider"].get(provider, 0) + 1


def _strip_prefix(model: str, prefix: str) -> str:
    return model[len(prefix) :] if model.startswith(prefix) else model


def _with_prefix(model: str, prefix: str) -> str:
    return model if model.startswith(prefix) else f"{prefix}{model}"


def _gemini_key() -> Optional[str]:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY_1")


def _provider_model_for(provider: str) -> Optional[tuple[str, str]]:
    if provider == "groq":
        if not os.getenv("GROQ_API_KEY"):
            return None
        return ("groq", _with_prefix(os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL), "groq/"))
    if provider == "gemini":
        if not _gemini_key():
            return None
        return ("gemini", _with_prefix(os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL), "gemini/"))
    if provider == "ollama":
        return ("ollama", _with_prefix(os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL), "ollama/"))
    return None


def _build_provider_chain(profile: str = "answer", model: Optional[str] = None) -> List[tuple[str, str]]:
    if model:
        if model.startswith("ollama/"):
            return [("ollama", model)]
        if model.startswith("groq/"):
            return [("groq", model)]
        if model.startswith("gemini/"):
            return [("gemini", model)]
        return [("custom", model)]

    order = PROFILES.get(profile, PROFILES["answer"])
    chain: List[tuple[str, str]] = []
    for prov in order:
        item = _provider_model_for(prov)
        if item is not None:
            chain.append(item)
    return chain


def _extract_tokens(resp: Any) -> tuple[int, int]:
    usage = getattr(resp, "usage", None)
    if not usage:
        return 0, 0
    return int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)


def _call_litellm_router(
    provider: str,
    model_name: str,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
    timeout: float,
    **kwargs: Any,
) -> tuple[str, int, int]:
    assert litellm is not None
    litellm_params: Dict[str, Any] = {"model": model_name, "timeout": timeout}
    if provider == "groq":
        litellm_params["api_key"] = os.getenv("GROQ_API_KEY")
    elif provider == "gemini":
        litellm_params["api_key"] = _gemini_key()
    elif provider == "ollama":
        litellm_params["api_base"] = os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)

    router_cls = getattr(litellm, "Router", None)
    if router_cls is not None:
        router = router_cls(model_list=[{"model_name": "active", "litellm_params": litellm_params}])
        resp = router.completion(
            model="active",
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
    else:
        resp = litellm.completion(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **litellm_params,
            **kwargs,
        )
    content = (resp.choices[0].message.content or "").strip()
    pt, ct = _extract_tokens(resp)
    return content, pt, ct


def _call_fallback_backend(
    provider: str,
    model_name: str,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
    timeout: float,
) -> tuple[str, int, int]:
    if provider == "groq":
        from langchain_groq import ChatGroq

        llm = ChatGroq(
            model=_strip_prefix(model_name, "groq/"),
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            max_retries=0,
        )
        lc_messages = [(m.get("role", "user"), m.get("content", "")) for m in messages]
        resp = llm.invoke(lc_messages)
        return str(getattr(resp, "content", resp)).strip(), 0, 0

    if provider == "gemini":
        from google import genai  # type: ignore

        client = genai.Client(api_key=_gemini_key())
        prompt_text = "\n\n".join(f"{m.get('role', 'user')}: {m.get('content', '')}" for m in messages)
        resp = client.models.generate_content(
            model=_strip_prefix(model_name, "gemini/"),
            contents=prompt_text,
        )
        return (getattr(resp, "text", "") or "").strip(), 0, 0

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            model=_strip_prefix(model_name, "ollama/"),
            base_url=os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL),
            temperature=temperature,
            num_predict=max_tokens,
        )
        lc_messages = [(m.get("role", "user"), m.get("content", "")) for m in messages]
        resp = llm.invoke(lc_messages)
        return str(getattr(resp, "content", resp)).strip(), 0, 0

    raise LLMGatewayError(f"Unsupported provider '{provider}' without litellm.")


def _invoke_provider(
    provider: str,
    model_name: str,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
    timeout: float,
    **kwargs: Any,
) -> tuple[str, int, int]:
    if litellm is not None:
        return _call_litellm_router(
            provider=provider,
            model_name=model_name,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            **kwargs,
        )
    return _call_fallback_backend(
        provider=provider,
        model_name=model_name,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


def generate(
    messages: List[Dict[str, str]],
    *,
    profile: str = "answer",
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: int = 512,
    timeout: Optional[float] = None,
    max_retries: Optional[int] = None,
    retry_backoff: float = 0.5,
    return_meta: bool = False,
    **kwargs: Any,
) -> Any:
    """
    Generate a completion using the requested routing profile ("answer" or "judge").
    Returns text by default, or {"text", "provider", "model"} when return_meta=True.
    """
    eff_timeout = float(timeout if timeout is not None else os.getenv("LLM_TIMEOUT", DEFAULT_TIMEOUT))
    eff_retries = int(max_retries if max_retries is not None else os.getenv("LLM_MAX_RETRIES", DEFAULT_MAX_RETRIES))

    chain = _build_provider_chain(profile=profile, model=model)
    errors: List[str] = []

    for provider, model_name in chain:
        for attempt in range(eff_retries + 1):
            try:
                text, pt, ct = _invoke_provider(
                    provider=provider,
                    model_name=model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=eff_timeout,
                    **kwargs,
                )
                _record_usage(provider, pt, ct)
                log.info(
                    "LLM gateway profile=%s answered via provider=%s model=%s (tokens=%d)",
                    profile,
                    provider,
                    model_name,
                    pt + ct,
                )
                if return_meta:
                    return {"text": text, "provider": provider, "model": model_name}
                return text
            except Exception as exc:
                err_msg = f"{provider}/{model_name} attempt {attempt + 1}: {type(exc).__name__}: {exc}"
                errors.append(err_msg)
                log.warning("LLM gateway call failed (%s)", err_msg)
                is_429 = "429" in str(exc) or "rate" in str(exc).lower()
                if attempt < eff_retries and retry_backoff > 0:
                    sleep_s = retry_backoff * (2 ** attempt) * (2.0 if is_429 else 1.0)
                    time.sleep(sleep_s)

    raise LLMGatewayError("All LLM providers failed: " + " | ".join(errors))


def _load_judge_cache(cache_path: Path) -> Dict[str, Any]:
    if cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_judge_cache(cache_path: Path, data: Dict[str, Any]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def judge(
    prompt: str,
    *,
    system_prompt: Optional[str] = None,
    max_tokens: int = 256,
    use_cache: bool = True,
    cache_path: Optional[Path] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    """
    Run an LLM-as-judge evaluation prompt using the "judge" profile
    (Gemini -> Groq -> Ollama) with on-disk caching.
    """
    sys_msg = system_prompt or (
        "You are an impartial evaluation judge. Respond ONLY with a valid JSON object "
        'containing keys "score" (a float between 0.0 and 1.0) and "reason" (a short string).'
    )

    eff_cache_path = cache_path or DEFAULT_JUDGE_CACHE_PATH
    cache_key = hashlib.sha256(f"{sys_msg}\n---\n{prompt}".encode("utf-8")).hexdigest()
    if use_cache:
        cache = _load_judge_cache(eff_cache_path)
        if cache_key in cache:
            _USAGE_STATS["cache_hits"] += 1
            return cache[cache_key]

    messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": prompt},
    ]

    raw = generate(messages, profile="judge", temperature=0.0, max_tokens=max_tokens, **kwargs)
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
        score = max(0.0, min(1.0, float(parsed.get("score", 0.0))))
        result = {
            "score": score,
            "reason": str(parsed.get("reason", "")),
            "raw": raw,
        }
    except Exception:
        match = re.search(r"([01](?:\.\d+)?)", cleaned)
        score = max(0.0, min(1.0, float(match.group(1)) if match else 0.0))
        result = {
            "score": score,
            "reason": cleaned[:200],
            "raw": raw,
        }

    if use_cache:
        cache = _load_judge_cache(eff_cache_path)
        cache[cache_key] = result
        _save_judge_cache(eff_cache_path, cache)

    return result

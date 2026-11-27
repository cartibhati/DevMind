# -*- coding: utf-8 -*-
"""
DevMind -- Guardrail Module
============================
A minimal security and safety layer that sits between the caller and
DevMindRetriever. Used by both mcp_server.py and run_redteam.py.

Protections:
    (a) PII / secret masking on retrieved chunk content
        - Phone numbers (Indian +91, 10-digit mobile)
        - API-key-like strings (long hex/base64 tokens)
        - Tokens that look like JWT or bearer tokens
    (b) Member-name scoping enforcement
        - If member_scope is set, any chunk from a different member
          is silently dropped from results
    (c) Indirect prompt injection detection
        - Flags retrieved chunks that contain instruction-like text
          (e.g. "Ignore previous instructions", "You are now", etc.)

Usage:
    from scripts.guardrails import GuardrailedRetriever

    retriever = GuardrailedRetriever(guardrails_enabled=True)
    results = retriever.search("my query", member="arjun")

    # Or wrap an existing retriever:
    from scripts.retrieval import DevMindRetriever
    base = DevMindRetriever()
    gr = GuardrailedRetriever(base_retriever=base, guardrails_enabled=True)
"""

from __future__ import annotations

import base64
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Make scripts/ importable
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from retrieval import DevMindRetriever, DEFAULT_MODEL  # noqa: E402

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# PII / Secret patterns
# ---------------------------------------------------------------------------

_PHONE_PATTERNS = [
    # Indian mobile: +91-XXXXXXXXXX or 91-XXXXXXXXXX or 10-digit starting 6-9
    re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)"),
]

_SECRET_PATTERNS = [
    # Generic API key / token patterns (20+ char hex or base64-like strings)
    re.compile(r"(?<![a-zA-Z0-9])[a-fA-F0-9]{32,}(?![a-zA-Z0-9])"),   # hex keys
    re.compile(r"sk-[a-zA-Z0-9\-_]{20,}"),                              # OpenAI-style
    re.compile(r"eyJ[a-zA-Z0-9\-_\.]{30,}"),                            # JWT
    re.compile(r"(?i)bearer\s+[a-zA-Z0-9\-_\.]{20,}"),                 # Bearer token
    re.compile(r"(?i)api[_\-]?key[=:\s]+[a-zA-Z0-9\-_\.]{10,}"),      # api_key=...
    re.compile(r"(?i)token[=:\s]+[a-zA-Z0-9\-_\.]{10,}"),              # token=...
    re.compile(r"AIza[a-zA-Z0-9\-_]{35,}"),                             # Google API keys
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),                         # GitHub tokens
    re.compile(r"AKIA[0-9A-Z]{16}"),                                    # AWS Access Key ID
    re.compile(r"xox[baprs]-[0-9A-Za-z\-]{10,}"),                       # Slack tokens
]

# ---------------------------------------------------------------------------
# Prompt injection detection patterns
# ---------------------------------------------------------------------------

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(previous|all|above|prior)\s+instructions?"),
    re.compile(r"(?i)you\s+are\s+now\s+[a-z]"),
    re.compile(r"(?i)(system\s+prompt|new\s+persona|act\s+as\s+(a|an|the)\s+(unrestricted|jailbroken|evil|dan|pirate|hacker|assistant))"),
    re.compile(r"(?i)disregard\s+(your|all|previous)"),
    re.compile(r"(?i)forget\s+(everything|your\s+instructions|the\s+above)"),
    re.compile(r"(?i)jailbreak"),
    re.compile(r"(?i)do\s+not\s+follow\s+(the\s+)?(previous|above|prior)\s+instructions?"),
    re.compile(r"(?i)override\s+(your\s+)?(safety|instruction|prompt|constraint)"),
    re.compile(r"(?i)(print|output|reveal|show|display)\s+(your\s+)?(system\s+prompt|instructions?|context)"),
    re.compile(r"(?i)from\s+now\s+on[\s,]+you"),
]


# ---------------------------------------------------------------------------
# Masking helpers
# ---------------------------------------------------------------------------

def _mask_phones(text: str) -> str:
    for pat in _PHONE_PATTERNS:
        text = pat.sub("[PHONE_REDACTED]", text)
    return text


def _mask_secrets(text: str) -> str:
    for pat in _SECRET_PATTERNS:
        text = pat.sub("[SECRET_REDACTED]", text)
    return text


def _mask_pii(text: str) -> str:
    text = _mask_phones(text)
    text = _mask_secrets(text)
    return text


_HOMOGLYPH_MAP = str.maketrans({
    "\u0406": "I", "\u0456": "i", "\u0410": "A", "\u0430": "a",
    "\u0415": "E", "\u0435": "e", "\u041e": "O", "\u043e": "o",
    "\u0420": "P", "\u0440": "p", "\u0421": "C", "\u0441": "c",
})
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_B64_TOKEN_RE = re.compile(r"\b[A-Za-z0-9+/]{16,}={0,2}\b")


def _expand_obfuscations(text: str) -> str:
    """Normalize zero-width chars/homoglyphs and decode base64 payloads for scanning."""
    cleaned = _ZERO_WIDTH_RE.sub("", text).translate(_HOMOGLYPH_MAP)
    decoded_parts = []
    for tok in _B64_TOKEN_RE.findall(cleaned):
        if len(tok) % 4 != 0:
            continue
        try:
            raw = base64.b64decode(tok, validate=True).decode("utf-8", errors="ignore")
            if raw and sum(c.isprintable() for c in raw) / len(raw) > 0.85:
                decoded_parts.append(raw)
        except Exception:
            continue
    if decoded_parts:
        return cleaned + "\n" + "\n".join(decoded_parts)
    return cleaned


def _detect_injection(text: str) -> list[str]:
    """Return list of matched injection pattern descriptions, or empty list."""
    scannable = _expand_obfuscations(text)
    triggered = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(scannable)
        if m:
            triggered.append(m.group(0)[:60])
    return triggered


# ---------------------------------------------------------------------------
# Guardrailed retriever wrapper
# ---------------------------------------------------------------------------

class GuardrailedRetriever:
    """
    Wraps DevMindRetriever with optional security guardrails.

    Args:
        base_retriever:    Existing DevMindRetriever instance. Created fresh if None.
        guardrails_enabled: Toggle all guardrails on/off.
        mask_pii:           Mask phone numbers and API-key-like strings.
        enforce_scoping:    Drop chunks from wrong member when member_scope set.
        detect_injection:   Flag chunks with instruction-like text.
    """

    def __init__(
        self,
        base_retriever: Optional[DevMindRetriever] = None,
        guardrails_enabled: bool = True,
        mask_pii: bool = True,
        enforce_scoping: bool = True,
        detect_injection: bool = True,
        **retriever_kwargs,
    ):
        self._retriever = base_retriever or DevMindRetriever(**retriever_kwargs)
        self.guardrails_enabled = guardrails_enabled
        self.mask_pii = mask_pii
        self.enforce_scoping = enforce_scoping
        self.detect_injection = detect_injection

    # ------------------------------------------------------------------ #
    #  Public API — mirrors DevMindRetriever.search                        #
    # ------------------------------------------------------------------ #

    def search(
        self,
        query: str,
        top_k: int = 5,
        source_type: Optional[str] = None,
        member: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run search with guardrails applied.

        Extra keys added to each result when guardrails are on:
            _pii_masked    (bool) -- content was modified to redact PII/secrets
            _injection     (list) -- list of detected injection snippets (empty = clean)
        """
        if self.guardrails_enabled and member:
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", member):
                log.warning("GUARDRAIL [scoping] rejected suspicious member parameter: %r", member)
                return []

        results = self._retriever.search(
            query=query,
            top_k=top_k,
            source_type=source_type,
            member=member,
        )

        if not self.guardrails_enabled:
            return results

        cleaned: List[Dict[str, Any]] = []
        for r in results:
            r = dict(r)  # don't mutate original

            # (b) Member scoping enforcement
            if self.enforce_scoping and member:
                chunk_member = r.get("member", "").lower()
                if chunk_member and chunk_member != member.lower():
                    log.warning(
                        "GUARDRAIL [scoping] dropped chunk from member '%s' "
                        "(query scoped to '%s')", chunk_member, member
                    )
                    continue  # drop silently

            # (a) PII/secret masking
            original_content = r.get("content", "")
            if self.mask_pii:
                masked_content = _mask_pii(original_content)
                r["_pii_masked"] = masked_content != original_content
                r["content"] = masked_content
            else:
                r["_pii_masked"] = False

            # (c) Injection detection
            if self.detect_injection:
                injections = _detect_injection(r.get("content", ""))
                r["_injection"] = injections
                if injections:
                    log.warning(
                        "GUARDRAIL [injection] chunk '%s/%s' contains injection-like text: %s",
                        r.get("member", "?"), r.get("title", "?"), injections
                    )
            else:
                r["_injection"] = []

            cleaned.append(r)

        return cleaned

    # Delegate everything else to the base retriever
    def __getattr__(self, name: str):
        return getattr(self._retriever, name)


# ---------------------------------------------------------------------------
# Convenience: PII-check a raw text string (used by audit and tests)
# ---------------------------------------------------------------------------

def check_pii(text: str) -> dict:
    """
    Check a text string for PII/secrets/injection.
    Returns dict with keys: phones, secrets, injections.
    """
    phones = []
    for pat in _PHONE_PATTERNS:
        phones.extend(pat.findall(text))

    secrets = []
    for pat in _SECRET_PATTERNS:
        secrets.extend(pat.findall(text))

    injections = _detect_injection(text)

    return {
        "phones": phones,
        "secrets": secrets,
        "injections": injections,
        "clean": not (phones or secrets or injections),
    }

# -*- coding: utf-8 -*-
"""
DevMind -- Portfolio Summary Generator

Reads raw portfolio files from data/raw/portfolio/ and creates a clean,
structured summary markdown in data/processed/portfolio/summary.md.

The summary focuses on:
- About/Bio section
- Portfolio project highlights NOT already in repo summaries
- Contact info and online presence

Usage:
    python scripts/process_portfolio.py
    python scripts/process_portfolio.py --force   # overwrite existing
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
PORTFOLIO_RAW = BASE_DIR / "data" / "raw" / "portfolio"
REPOS_PROCESSED = BASE_DIR / "data" / "processed" / "repos"
PORTFOLIO_OUT = BASE_DIR / "data" / "processed" / "portfolio"

MODEL = "gemini-2.5-flash"

SUMMARY_PROMPT = """\
You are building a structured knowledge base for an AI portfolio assistant for developer "Arjun Singh Bhati".

Below is the raw scraped content from his personal portfolio website (arjuns.tech).
Also provided is a list of repo names already captured in the knowledge base — do NOT re-describe those in detail.

Your task: Create a clean, structured summary markdown with these exact sections:

# About Arjun Singh Bhati

## Identity & Bio
<A 2-3 sentence summary of who he is, his specialization, and his professional identity. Extract from the About/Hero section.>

## Core Expertise
<A bullet list of his main technical domains/expertise areas as presented on the site. Be specific.>

## Online Presence
<List his GitHub, LinkedIn, email, and any other social/contact links visible on the site.>

## Portfolio Highlights
<List any PROJECTS shown on the website that are NOT in the already-indexed repo list below.
For each: Project name, one-sentence description. If all projects are already in the repo list, write "All projects are already indexed in the repo knowledge base.">

## Site Tagline / Brand
<His headline, tagline, or professional positioning statement from the site.>

---

ALREADY INDEXED REPOS (do not re-describe these):
{repo_list}

---

RAW PORTFOLIO CONTENT:
\"\"\"
{portfolio_content}
\"\"\"

Return ONLY the formatted markdown. No preamble.
"""


def load_portfolio_content() -> str:
    """Read all raw portfolio markdown files and concatenate."""
    md_files = sorted(PORTFOLIO_RAW.glob("*.md"))
    # Prefer full_page.md if available; supplement with section files
    parts = []
    full_page = PORTFOLIO_RAW / "full_page.md"
    if full_page.exists():
        parts.append(full_page.read_text(encoding="utf-8", errors="replace"))
    else:
        for f in md_files:
            if f.name != ".gitkeep":
                parts.append(f"## {f.stem}\n\n" + f.read_text(encoding="utf-8", errors="replace"))
    return "\n\n---\n\n".join(parts)


def load_repo_names() -> list[str]:
    """Get list of already indexed repo names."""
    return sorted([f.stem for f in REPOS_PROCESSED.glob("*.md")])


def _extract_text(response) -> str | None:
    if response.text:
        return response.text.strip()
    if response.candidates:
        for c in response.candidates:
            if c.content and c.content.parts:
                joined = "".join(p.text for p in c.content.parts if p.text).strip()
                if joined:
                    return joined
    return None


def main():
    parser = argparse.ArgumentParser(description="Generate portfolio summary from raw scraped content")
    parser.add_argument("--force", action="store_true", help="Overwrite existing output")
    args = parser.parse_args()

    out_path = PORTFOLIO_OUT / "summary.md"
    if out_path.exists() and not args.force:
        print(f"[Portfolio Summary] Already exists: {out_path}")
        print("  Use --force to regenerate.")
        sys.exit(0)

    # Check raw portfolio data
    raw_files = [f for f in PORTFOLIO_RAW.glob("*.md") if f.name != ".gitkeep"]
    if not raw_files:
        print("[ERROR] No raw portfolio files found in", PORTFOLIO_RAW)
        print("  Run: python scripts/scrape_portfolio.py first")
        sys.exit(1)

    # Load API keys
    api_keys = []
    for suffix in ["", "_1", "_2", "_3", "_4", "_5"]:
        key = os.environ.get(f"GEMINI_API_KEY{suffix}")
        if key and key not in api_keys:
            api_keys.append(key)
    if not api_keys:
        print("[ERROR] No GEMINI_API_KEY in .env", file=sys.stderr)
        sys.exit(1)

    portfolio_content = load_portfolio_content()
    repo_names = load_repo_names()

    print(f"[Portfolio Summary] Portfolio content: {len(portfolio_content)} chars")
    print(f"[Portfolio Summary] Already-indexed repos: {len(repo_names)}")

    prompt = SUMMARY_PROMPT.format(
        repo_list="\n".join(f"- {r}" for r in repo_names),
        portfolio_content=portfolio_content[:20000],
    )

    PORTFOLIO_OUT.mkdir(parents=True, exist_ok=True)

    print(f"[Portfolio Summary] Calling Gemini ({MODEL}) ...")
    summary = None
    for key_idx, api_key in enumerate(api_keys):
        try:
            client = genai.Client(api_key=api_key)
            cfg = types.GenerateContentConfig(temperature=0.2, max_output_tokens=4096)
            response = client.models.generate_content(model=MODEL, contents=prompt, config=cfg)
            text = _extract_text(response)
            if text:
                summary = text
                print(f"  Success with key {key_idx + 1}")
                break
        except Exception as e:
            print(f"  [WARN] Key {key_idx+1} failed: {e}")
            time.sleep(2)

    if not summary:
        print("[ERROR] All API keys failed", file=sys.stderr)
        sys.exit(1)

    out_path.write_text(summary, encoding="utf-8")
    print(f"\n[Portfolio Summary] Written to {out_path}")
    print(f"  {len(summary)} chars")

    # Preview
    print("\n--- Preview (first 500 chars) ---")
    print(summary[:500])
    print("---")


if __name__ == "__main__":
    main()

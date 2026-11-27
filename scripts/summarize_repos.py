# -*- coding: utf-8 -*-
"""
DevMind -- Repo README Summarizer

For every repo in data/raw/repos/, reads the README (any common variant)
and the metadata.json entry, then uses Gemini to produce a structured
markdown summary at data/processed/repos/<repo-name>.md.

Output format per file:
  # <Project Name>
  **Timeframe:** <first_commit> -> <last_commit> (<commit_count> commits)
  ## Description
  <one paragraph>
  ## Tech Stack
  - item ...
  ## Key Outcome
  <one paragraph>

Usage:
    python scripts/summarize_repos.py
    python scripts/summarize_repos.py --force          # re-generate already done files
    python scripts/summarize_repos.py --only Melora AlignMate-Fullstack
    python scripts/summarize_repos.py --model gemini-3.8-flash  # force specific model
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
REPOS_DIR = BASE_DIR / "data" / "raw" / "repos"
METADATA_PATH = BASE_DIR / "data" / "processed" / "metadata.json"
OUT_DIR = BASE_DIR / "data" / "processed" / "repos"

# Each model has its own independent free-tier quota bucket
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
MODEL_CHAIN = [GEMINI_MODEL] + [m for m in ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"] if m != GEMINI_MODEL]

README_NAMES = [
    "README.md", "README.rst", "README.txt", "README",
    "readme.md", "readme.rst", "readme.txt", "readme",
    "Readme.md",
]

PROMPT_TEMPLATE = """\
You are a technical writer creating a concise project summary for a developer portfolio AI system.

Given the README below (and commit metadata), produce a structured markdown document with EXACTLY this format — no extra sections, no commentary outside the structure:

# <Project Name>

**Timeframe:** {first_commit_date} -> {last_commit_date} ({commit_count} commits)

## Description
<One clear paragraph (3-5 sentences) explaining what the project does, the problem it solves, and how it works at a high level. Be specific and factual — extract from the README.>

## Tech Stack
<Bullet list of every distinct technology, library, framework, language, or API used. One per line, no descriptions, just names.>

## Key Outcome
<One paragraph describing the concrete result, achievement, or capability delivered by this project. What can it actually do?>

---

README content:
\"\"\"
{readme_content}
\"\"\"

Repo name: {repo_name}
Commit metadata: first={first_commit}, last={last_commit}, count={commit_count}

Return ONLY the markdown. No preamble, no "Here is the summary", no triple backticks wrapping the output.
"""

NO_README_PROMPT_TEMPLATE = """\
You are a technical writer creating a concise project summary for a developer portfolio AI system.

The repository named "{repo_name}" has no README file. Based only on the repo name and commit metadata, produce a minimal structured markdown document with EXACTLY this format:

# {repo_name}

**Timeframe:** {first_commit_date} -> {last_commit_date} ({commit_count} commits)

## Description
Repository "{repo_name}" -- no README available. Based on the repository name, this appears to be a project related to {inferred_topic}. Full details are unavailable without source inspection.

## Tech Stack
- Unknown (no README available)

## Key Outcome
No README available to determine the key outcome.

Return ONLY the markdown. No preamble, no triple backticks wrapping the output.
"""


def find_readme(repo_dir: Path) -> Path | None:
    for name in README_NAMES:
        candidate = repo_dir / name
        if candidate.exists():
            return candidate
    return None


def format_date(iso: str) -> str:
    return iso[:10] if iso else "unknown"


def infer_topic(repo_name: str) -> str:
    name_lower = repo_name.lower().replace("-", " ").replace("_", " ")
    return f'"{name_lower}"'


def build_prompt(repo_name: str, readme_text: str | None, meta: dict) -> str:
    first = meta.get("first_commit", "unknown")
    last = meta.get("last_commit", "unknown")
    count = meta.get("commit_count", 0)
    first_date = format_date(first)
    last_date = format_date(last)

    if readme_text:
        truncated = readme_text[:12000]
        if len(readme_text) > 12000:
            truncated += "\n\n[README truncated for length]"
        return PROMPT_TEMPLATE.format(
            repo_name=repo_name,
            readme_content=truncated,
            first_commit=first,
            last_commit=last,
            commit_count=count,
            first_commit_date=first_date,
            last_commit_date=last_date,
        )
    else:
        return NO_README_PROMPT_TEMPLATE.format(
            repo_name=repo_name,
            first_commit=first,
            last_commit=last,
            commit_count=count,
            first_commit_date=first_date,
            last_commit_date=last_date,
            inferred_topic=infer_topic(repo_name),
        )


def make_config(model: str) -> types.GenerateContentConfig:
    """Build config -- disable thinking tokens for gemini-3.x models."""
    is_thinking = any(x in model for x in ["gemini-3.", "3.5", "3.8"])
    cfg = types.GenerateContentConfig(
        temperature=0.3,
        max_output_tokens=2048,
    )
    if is_thinking:
        cfg.thinking_config = types.ThinkingConfig(thinking_budget=0)
    return cfg


def extract_text(response) -> str | None:
    """Safely extract text, falling back from .text to candidates[].parts[]."""
    if response.text is not None:
        return response.text.strip()
    if response.candidates:
        for candidate in response.candidates:
            if candidate.content and candidate.content.parts:
                joined = "".join(p.text for p in candidate.content.parts if p.text)
                if joined:
                    return joined.strip()
    return None


class QuotaExhausted(Exception):
    """Raised when the current API key + model has hit its daily quota."""


class ModelUnavailable(Exception):
    """Raised when the model returns 404 -- not available for this account."""


def summarize(client: genai.Client, model: str, prompt: str,
              retries: int = 4, timeout: int = 60) -> str:
    delay = 10
    for attempt in range(1, retries + 1):
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(
                    client.models.generate_content,
                    model=model,
                    contents=prompt,
                    config=make_config(model),
                )
                response = future.result(timeout=timeout)
            text = extract_text(response)
            if text:
                return text
            finish = response.candidates[0].finish_reason if response.candidates else "none"
            raise RuntimeError(f"Empty response (finish_reason={finish})")
        except FuturesTimeoutError:
            print(f"      [TIMEOUT] Attempt {attempt}/{retries}: call exceeded {timeout}s, retrying...")
            time.sleep(5)
        except QuotaExhausted:
            raise  # propagate immediately to trigger model/key rotation
        except ModelUnavailable:
            raise  # propagate immediately to trigger model rotation
        except Exception as e:
            err = str(e)
            is_quota = "429" in err or "RESOURCE_EXHAUSTED" in err or "quota" in err.lower()
            is_404 = "404" in err or "NOT_FOUND" in err
            is_503 = "503" in err or "UNAVAILABLE" in err or "high demand" in err.lower() or "overloaded" in err.lower()
            if is_quota:
                raise QuotaExhausted(err)
            if is_404:
                raise ModelUnavailable(err)  # skip model entirely, don't retry
            if is_503:
                print(f"      [503 HIGH DEMAND] Attempt {attempt}/{retries}: Server overloaded. Retrying in {delay}s...")
                if attempt == retries:
                    raise
                time.sleep(delay)
                delay *= 2
                continue
            print(f"      [ERROR] Attempt {attempt}/{retries}: {err}")
            if attempt == retries:
                raise
            time.sleep(2)
    raise RuntimeError("All retries exhausted")


def main():
    parser = argparse.ArgumentParser(
        description="Generate per-repo markdown summaries using Gemini"
    )
    parser.add_argument(
        "--model", default=None,
        help=f"Force a specific Gemini model. Default: auto-chain through {' -> '.join(MODEL_CHAIN)}"
    )
    parser.add_argument("--force", action="store_true",
                        help="Re-generate already existing summaries")
    parser.add_argument("--only", nargs="+", metavar="REPO",
                        help="Only process these specific repos")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="Seconds to wait between API calls (default: 1)")
    args = parser.parse_args()

    # Load all available API keys
    api_keys = []
    for suffix in ["", "_1", "_2", "_3", "_4", "_5"]:
        key = os.environ.get(f"GEMINI_API_KEY{suffix}")
        if key and key not in api_keys:
            api_keys.append(key)
    if not api_keys:
        print("[ERROR] No GEMINI_API_KEY found. Add GEMINI_API_KEY_1/2/3 to .env.", file=sys.stderr)
        sys.exit(1)

    models_to_try = [args.model] if args.model else MODEL_CHAIN[:]
    print(f"[DevMind] Loaded {len(api_keys)} API key(s).")
    print(f"[DevMind] Model chain: {' -> '.join(models_to_try)}")

    # Mutable state for rotation (captured by closure below)
    state = {
        "model_index": 0,
        "key_index": 0,
        "client": genai.Client(api_key=api_keys[0]),
        "current_model": models_to_try[0],
    }

    def try_with_rotation(prompt: str) -> str:
        """Try every model + key combination until one works or all are exhausted."""
        while state["model_index"] < len(models_to_try):
            model = models_to_try[state["model_index"]]
            state["current_model"] = model
            while state["key_index"] < len(api_keys):
                state["client"] = genai.Client(api_key=api_keys[state["key_index"]])
                try:
                    return summarize(state["client"], model, prompt)
                except QuotaExhausted:
                    print(f"      [QUOTA] {model} / key {state['key_index']+1} exhausted.")
                    state["key_index"] += 1
                except ModelUnavailable:
                    # This key can't access this model (404) -- skip entire model
                    print(f"      [UNAVAIL] {model} not available for this account, skipping model.")
                    state["model_index"] += 1
                    state["key_index"] = 0
                    break  # break inner while, outer while picks up next model
            else:
                # All keys exhausted for this model (quota) -- try next model
                print(f"      [QUOTA] All keys exhausted for {model}, switching model...")
                state["model_index"] += 1
                state["key_index"] = 0
        raise QuotaExhausted("All models and all keys exhausted.")

    # Load metadata
    if not METADATA_PATH.exists():
        print(f"[ERROR] metadata.json not found at {METADATA_PATH}", file=sys.stderr)
        print("  Run: python scripts/repo_metadata.py first.", file=sys.stderr)
        sys.exit(1)

    with open(METADATA_PATH, encoding="utf-8") as f:
        metadata_file = json.load(f)
    all_metadata: dict[str, dict] = metadata_file.get("repos", {})

    # Gather repo dirs
    repo_dirs = sorted(
        [d for d in REPOS_DIR.iterdir() if d.is_dir() and (d / ".git").exists()]
    )
    if args.only:
        repo_dirs = [d for d in repo_dirs if d.name in args.only]
        if not repo_dirs:
            print(f"[ERROR] None of the specified repos found: {args.only}", file=sys.stderr)
            sys.exit(1)

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    total = len(repo_dirs)
    done = skipped = failed = no_readme = 0

    print(f"[DevMind] Summarizing {total} repo(s) ...\n")

    for i, repo_dir in enumerate(repo_dirs, 1):
        name = repo_dir.name
        out_file = OUT_DIR / f"{name}.md"
        prefix = f"  [{i:>2}/{total}] {name}"

        if out_file.exists() and out_file.stat().st_size > 0 and not args.force:
            print(f"{prefix} -- already exists, skipping")
            skipped += 1
            continue


        meta = all_metadata.get(name, {
            "first_commit": "unknown",
            "last_commit": "unknown",
            "commit_count": 0,
        })

        readme_path = find_readme(repo_dir)
        readme_text = None
        if readme_path:
            try:
                readme_text = readme_path.read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                print(f"{prefix} -- [WARN] Could not read README: {e}")
        else:
            no_readme += 1
            print(f"{prefix} -- no README found, generating minimal summary")

        prompt = build_prompt(name, readme_text, meta)
        try:
            summary_md = try_with_rotation(prompt)
            out_file.write_text(summary_md, encoding="utf-8")
            status = "README" if readme_text else "no-readme"
            print(f"{prefix} -- done ({status}) [{state['current_model']}]")
            done += 1
        except QuotaExhausted:
            print(f"{prefix} -- [STOPPED] All models & keys quota exhausted.")
            print("[DevMind] Re-run tomorrow when quotas reset. Already-done files are safe.")
            failed += 1
            break
        except Exception as e:
            print(f"{prefix} -- [FAILED] {e}")
            failed += 1

        if i < total:
            time.sleep(args.delay)

    print(f"""
[DevMind] Done.
  Processed  : {done}
  Skipped    : {skipped}
  No README  : {no_readme}
  Failed     : {failed}
  Output dir : {OUT_DIR}
  Last model : {state['current_model']}
""")


if __name__ == "__main__":
    main()

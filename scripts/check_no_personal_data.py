# -*- coding: utf-8 -*-
"""
DevMind -- Pre-Commit / CI Personal Data Safety Check
======================================================
Fails (exit code 1) if any non-ignored / tracked-eligible file contains:
  - Indian phone number patterns
  - Known personal email domains/addresses or 'arjunsinghb'
  - Teammate names ('Hardik', 'Aashi') in data/eval/redteam/dashboard files
  - Files located under privacy-ignored paths (vectordb/, vectordb_merged/,
    data/raw/, data/processed/, data/teammates/, Aashi/, Hardik/, backups/,
    evals/golden_set.jsonl, redteam/attacks.jsonl)

Usage:
    python scripts/check_no_personal_data.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

FORBIDDEN_PATH_PREFIXES = (
    "vectordb/",
    "vectordb_merged/",
    "vectordb_demo/",
    "backups/",
    "Aashi/",
    "Hardik/",
    "data/raw/",
    "data/processed/",
    "data/teammates/",
    "evals/golden_set.jsonl",
    "redteam/attacks.jsonl",
    ".env",
)

PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")
HANDLE_RE = re.compile(r"arjunsinghb|cartibhati@|mymaimi12@gmail\.com", re.IGNORECASE)
TEAMMATE_NAME_RE = re.compile(r"\b(hardik|aashi)\b", re.IGNORECASE)

# Only check teammate names inside data / evals / redteam / docs / frontend
DATA_SCAN_PREFIXES = ("data/demo_corpus/", "evals/", "redteam/", "docs/", "frontend/")

TEXT_EXTENSIONS = {
    ".py", ".md", ".txt", ".json", ".jsonl", ".yml", ".yaml",
    ".html", ".js", ".css", ".toml", ".ini", ".example",
}


def _git_tracked_and_unignored_files() -> list[Path]:
    """Return tracked files plus untracked non-ignored files."""
    files: set[Path] = set()
    for cmd in (
        ["git", "ls-files"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ):
        res = subprocess.run(cmd, cwd=BASE_DIR, capture_output=True, text=True)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                rel = line.strip()
                if rel:
                    files.add(BASE_DIR / rel)
    return sorted(files)


def main() -> int:
    violations: list[str] = []
    candidates = _git_tracked_and_unignored_files()

    for path in candidates:
        if not path.exists() or path.is_dir():
            continue
        rel = path.relative_to(BASE_DIR).as_posix()

        # Skip .gitkeep placeholders
        if path.name == ".gitkeep":
            continue

        # 1. Forbidden path check (skip .env.example)
        if rel != ".env.example":
            for prefix in FORBIDDEN_PATH_PREFIXES:
                if rel == prefix or rel.startswith(prefix):
                    violations.append(f"[FORBIDDEN PATH] {rel}")
                    break

        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue

        # Skip this checker script itself
        if rel == "scripts/check_no_personal_data.py":
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        # 2. Phone number check (ignore synthetic test fixtures in tests/)
        if not rel.startswith("tests/"):
            phones = PHONE_RE.findall(text)
            if phones:
                violations.append(f"[PHONE PATTERN] {rel}: {phones[:2]}")

        # 3. Personal handle / email check
        handles = HANDLE_RE.findall(text)
        if handles:
            violations.append(f"[PERSONAL HANDLE/EMAIL] {rel}: {handles[:2]}")

        # 4. Teammate names in data/eval/redteam/docs/frontend
        if rel.startswith(DATA_SCAN_PREFIXES):
            names = TEAMMATE_NAME_RE.findall(text)
            if names:
                violations.append(f"[TEAMMATE NAME IN DATA] {rel}: {sorted(set(names))}")

    if violations:
        print(f"[Privacy Check] FAILED with {len(violations)} violation(s):")
        for v in violations:
            print(f"  - {v}")
        return 1

    print(f"[Privacy Check] PASSED ({len(candidates)} files scanned, 0 violations).")
    return 0


if __name__ == "__main__":
    sys.exit(main())


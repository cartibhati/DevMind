# -*- coding: utf-8 -*-
"""
DevMind -- Repo Metadata Extractor

For every git repo in data/raw/repos/, extracts:
  - first_commit  : ISO date of the earliest commit
  - last_commit   : ISO date of the most recent commit
  - commit_count  : total number of commits

Saves output to data/processed/metadata.json as:
  {
    "RepoName": {
      "first_commit": "2024-01-15T10:22:31+05:30",
      "last_commit":  "2025-03-08T18:44:07+05:30",
      "commit_count": 42
    },
    ...
  }

Usage:
    python scripts/repo_metadata.py
    python scripts/repo_metadata.py --repos-dir data/raw/repos --out data/processed/metadata.json
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def run_git(args: list[str], cwd: Path) -> tuple[int, str, str]:
    """Run a git command in cwd. Returns (returncode, stdout, stderr)."""
    result = subprocess.run(
        ["git"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def get_repo_metadata(repo_dir: Path) -> dict | None:
    """
    Extract first_commit, last_commit, commit_count from a git repo.
    Returns None if the directory is not a valid git repo.
    """
    # Sanity check
    if not (repo_dir / ".git").exists():
        return None

    # Total commit count
    rc, stdout, stderr = run_git(["rev-list", "--count", "HEAD"], repo_dir)
    if rc != 0:
        print(f"    [WARN] Could not count commits: {stderr}")
        return None
    commit_count = int(stdout)

    # Most recent commit date (HEAD)
    rc, last_raw, _ = run_git(
        ["log", "-1", "--format=%cI"],  # ISO 8601 strict
        repo_dir,
    )
    if rc != 0 or not last_raw:
        return None

    # Oldest commit date (tail of log)
    rc, first_raw, _ = run_git(
        ["log", "--reverse", "--format=%cI", "--max-count=1"],
        repo_dir,
    )
    if rc != 0 or not first_raw:
        return None

    return {
        "first_commit": first_raw,
        "last_commit": last_raw,
        "commit_count": commit_count,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Extract git commit metadata for all repos and write metadata.json"
    )
    base_dir = Path(__file__).resolve().parent.parent
    parser.add_argument(
        "--repos-dir",
        type=Path,
        default=base_dir / "data" / "raw" / "repos",
        help="Directory containing cloned repos (default: data/raw/repos)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=base_dir / "data" / "processed" / "metadata.json",
        help="Output JSON file path (default: data/processed/metadata.json)",
    )
    args = parser.parse_args()

    repos_dir: Path = args.repos_dir.resolve()
    out_path: Path = args.out.resolve()

    if not repos_dir.exists():
        print(f"[ERROR] Repos directory not found: {repos_dir}", file=sys.stderr)
        sys.exit(1)

    # Gather all subdirectories that look like git repos
    repo_dirs = sorted(
        [d for d in repos_dir.iterdir() if d.is_dir() and (d / ".git").exists()]
    )

    if not repo_dirs:
        print(f"[ERROR] No git repos found in {repos_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"[DevMind] Scanning {len(repo_dirs)} repo(s) in {repos_dir} ...\n")

    col_w = max(len(d.name) for d in repo_dirs) + 2
    header = f"  {'REPO':<{col_w}} {'COMMITS':>8}   {'FIRST COMMIT':<26}  LAST COMMIT"
    print(header)
    print("  " + "-" * (len(header) - 2))

    metadata: dict[str, dict] = {}
    skipped = 0

    for repo_dir in repo_dirs:
        name = repo_dir.name
        info = get_repo_metadata(repo_dir)

        if info is None:
            print(f"  {name:<{col_w}} {'[SKIPPED - not a valid git repo]'}")
            skipped += 1
            continue

        metadata[name] = info
        print(
            f"  {name:<{col_w}} {info['commit_count']:>8}   "
            f"{info['first_commit']:<26}  {info['last_commit']}"
        )

    # Write output
    out_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat()

    output = {
        "_meta": {
            "generated_at": generated_at,
            "total_repos": len(metadata),
            "skipped": skipped,
            "source_dir": str(repos_dir),
        },
        "repos": metadata,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"""
[DevMind] Done.
  Repos processed : {len(metadata)}
  Skipped         : {skipped}
  Output          : {out_path}
""")


if __name__ == "__main__":
    main()

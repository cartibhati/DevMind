# -*- coding: utf-8 -*-
"""
DevMind — GitHub Repo Cloner
Fetches all public repos for a GitHub user and clones them into
data/raw/repos/<repo-name>/. Already-cloned repos are updated via `git pull`.

Usage:
    python scripts/clone_repos.py --user <username>
    python scripts/clone_repos.py
    python scripts/clone_repos.py --dry-run

Requirements:
    - git must be installed and on PATH
    - No GitHub token needed for public repos (rate limit: 60 req/hr)
    - For private repos: set env var GITHUB_TOKEN or pass --token <token>
    - GitHub username can be passed via --user or set as GITHUB_USERNAME in .env
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.request
import urllib.error
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


GITHUB_API = "https://api.github.com"


def fetch_repos(username: str, token: str | None = None) -> list[dict]:
    """Return all repos (public, or all if token provided) for a GitHub user."""
    repos = []
    page = 1
    per_page = 100

    while True:
        url = f"{GITHUB_API}/users/{username}/repos?per_page={per_page}&page={page}&sort=updated"
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", "DevMind-Cloner/1.0")
        if token:
            req.add_header("Authorization", f"Bearer {token}")

        try:
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            print(f"[ERROR] GitHub API returned {e.code}: {body}", file=sys.stderr)
            sys.exit(1)

        if not data:
            break

        repos.extend(data)

        # If we got a full page, there may be more
        if len(data) < per_page:
            break
        page += 1

    return repos


def clone_or_pull(clone_url: str, target_dir: Path, dry_run: bool = False) -> str:
    """
    Clone the repo into target_dir, or `git pull` if it already exists.
    Returns a status string: 'cloned', 'updated', 'skipped', or 'dry-run'.
    """
    if dry_run:
        if target_dir.exists():
            return "dry-run (would pull)"
        return "dry-run (would clone)"

    if target_dir.exists() and (target_dir / ".git").exists():
        # Repo already cloned — pull latest
        result = subprocess.run(
            ["git", "-C", str(target_dir), "pull", "--ff-only"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"    [WARN] git pull failed: {result.stderr.strip()}")
            return "pull-failed"
        msg = result.stdout.strip()
        if "Already up to date" in msg:
            return "up-to-date"
        return "updated"
    elif target_dir.exists():
        # Directory exists but isn't a git repo — skip
        print(f"    [WARN] {target_dir} exists but is not a git repo. Skipping.")
        return "skipped"
    else:
        # Fresh clone
        result = subprocess.run(
            ["git", "clone", clone_url, str(target_dir)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"    [ERROR] git clone failed: {result.stderr.strip()}")
            return "clone-failed"
        return "cloned"


def main():
    github_user_env = os.environ.get("GITHUB_USERNAME")
    parser = argparse.ArgumentParser(
        description="Clone all GitHub repos for a user into data/raw/repos/"
    )
    parser.add_argument(
        "--user",
        default=github_user_env,
        help="GitHub username (defaults to GITHUB_USERNAME from .env)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("GITHUB_TOKEN"),
        help="GitHub personal access token (optional, for private repos or higher rate limits). "
             "Also reads GITHUB_TOKEN env var.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be cloned without actually doing it.",
    )
    args = parser.parse_args()

    if not args.user:
        parser.error(
            "GitHub username is required. Pass --user <username> or set GITHUB_USERNAME in .env"
        )

    base_dir = Path(__file__).resolve().parent.parent
    repos_dir = base_dir / "data" / "raw" / "repos"
    repos_dir.mkdir(parents=True, exist_ok=True)

    print(f"[DevMind] Fetching repos for github.com/{args.user} ...")
    if args.token:
        print("  [+] Using authenticated request (higher rate limit + private repos)")
    else:
        print("  [i] No token -- fetching public repos only (60 req/hr rate limit)")

    repos = fetch_repos(args.user, args.token)
    print(f"  Found {len(repos)} repo(s).\n")

    if args.dry_run:
        print("  [DRY RUN] No changes will be made.\n")

    # Summary counters
    counts = {"cloned": 0, "updated": 0, "up-to-date": 0, "skipped": 0, "failed": 0}

    col_w = max(len(r["name"]) for r in repos) + 2 if repos else 20
    header = f"  {'REPO':<{col_w}} {'STATUS':<18} CLONE URL"
    print(header)
    print("  " + "-" * (len(header) - 2))

    for repo in repos:
        name: str = repo["name"]
        clone_url: str = repo["clone_url"]
        is_fork: bool = repo.get("fork", False)
        is_archived: bool = repo.get("archived", False)

        target_dir = repos_dir / name

        status = clone_or_pull(clone_url, target_dir, dry_run=args.dry_run)

        tags = []
        if is_fork:
            tags.append("fork")
        if is_archived:
            tags.append("archived")
        tag_str = f"  [{', '.join(tags)}]" if tags else ""

        print(f"  {name:<{col_w}} {status:<18} {clone_url}{tag_str}")

        if "cloned" in status:
            counts["cloned"] += 1
        elif "updated" in status:
            counts["updated"] += 1
        elif "up-to-date" in status:
            counts["up-to-date"] += 1
        elif "failed" in status:
            counts["failed"] += 1
        else:
            counts["skipped"] += 1

    print(f"""
[DevMind] Done.
  Cloned:      {counts['cloned']}
  Updated:     {counts['updated']}
  Up-to-date:  {counts['up-to-date']}
  Skipped:     {counts['skipped']}
  Failed:      {counts['failed']}
  Output dir:  {repos_dir}
""")


if __name__ == "__main__":
    main()


#!/usr/bin/env python3
"""Credit GitHub authors for newly merged blueprints.

Runs only on main after a PR merges. Reads the existing authors.json map,
checks which blueprints/<id>/ folders were added by SHA, looks up the merged
PR's GitHub author via `gh api`, and writes updated authors.json. Existing
entries are never overwritten so a later maintenance commit cannot steal
authorship.

Usage:
  tools/credit.py AUTHORS_JSON OWNER/REPO SHA
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def changed_blueprints(sha: str) -> list[str]:
    out = subprocess.run(
        ["git", "diff-tree", "--no-commit-id", "--name-only", "-r", sha],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    ids: set[str] = set()
    for line in out.splitlines():
        parts = line.strip().split("/")
        if len(parts) >= 2 and parts[0] == "blueprints" and parts[1] != ".gitkeep":
            ids.add(parts[1])
    return sorted(ids)


def pr_author(repo: str, sha: str) -> dict | None:
    res = subprocess.run(
        ["gh", "api", f"repos/{repo}/commits/{sha}/pulls", "--jq", ".[0].user"],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip() and res.stdout.strip() != "null":
        user = json.loads(res.stdout)
        return _author_record(user)

    res = subprocess.run(
        ["gh", "api", f"repos/{repo}/commits/{sha}", "--jq", ".author"],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip() and res.stdout.strip() != "null":
        user = json.loads(res.stdout)
        return _author_record(user)
    return None


def _author_record(user: dict) -> dict | None:
    login = user.get("login")
    uid = user.get("id")
    if not isinstance(login, str) or not isinstance(uid, int):
        return None
    return {
        "login": login,
        "id": uid,
        "avatar": f"https://avatars.githubusercontent.com/u/{uid}?v=4",
    }


def main() -> int:
    if len(sys.argv) != 4:
        print("usage: credit.py AUTHORS_JSON OWNER/REPO SHA", file=sys.stderr)
        return 2

    authors_path = Path(sys.argv[1])
    repo = sys.argv[2]
    sha = sys.argv[3]

    authors = json.loads(authors_path.read_text(encoding="utf-8")) if authors_path.exists() else {}
    new_ids = [bp_id for bp_id in changed_blueprints(sha) if bp_id not in authors]
    if not new_ids:
        print("credit: no new blueprints to credit")
        return 0

    author = pr_author(repo, sha)
    if not author:
        print(f"credit: could not resolve GitHub author for {sha}", file=sys.stderr)
        return 1

    for bp_id in new_ids:
        authors[bp_id] = author
        print(f"credit: {bp_id} -> @{author['login']} ({author['id']})")

    authors_path.write_text(json.dumps(authors, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

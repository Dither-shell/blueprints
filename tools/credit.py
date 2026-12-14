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


def all_blueprints() -> list[str]:
    bp_root = Path(__file__).resolve().parent.parent / "blueprints"
    if not bp_root.is_dir():
        return []
    return sorted(
        p.name for p in bp_root.iterdir() if p.is_dir() and not p.name.startswith(".")
    )


def added_commit(bp_id: str) -> str | None:
    out = subprocess.run(
        [
            "git",
            "log",
            "--diff-filter=A",
            "--format=%H",
            "-n",
            "1",
            "--",
            f"blueprints/{bp_id}/blueprint.json",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return out or None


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

    authors = (
        json.loads(authors_path.read_text(encoding="utf-8"))
        if authors_path.exists()
        else {}
    )
    new_ids = [bp_id for bp_id in all_blueprints() if bp_id not in authors]
    if not new_ids:
        print("credit: no new blueprints to credit")
        return 0

    for bp_id in new_ids:
        commit_sha = added_commit(bp_id) or sha
        author = pr_author(repo, commit_sha)
        if not author:
            print(
                f"credit: could not resolve GitHub author for {bp_id} ({commit_sha})",
                file=sys.stderr,
            )
            return 1
        authors[bp_id] = author
        print(f"credit: {bp_id} -> @{author['login']} ({author['id']})")

    authors_path.write_text(
        json.dumps(authors, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

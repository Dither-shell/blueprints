#!/usr/bin/env python3
"""Build index.json for every blueprint and optionally sign it.

The index lists each blueprint's metadata, its author (from authors.json,
which only CI writes) and the SHA-256 and size of every file. Arctic
installs a file only if its hash matches, and trusts the index only if
the ed25519 signature in index.json.sig verifies against the public key
it ships with (keys/index.pub.pem).

Usage:
  tools/build_index.py [--authors FILE] [--out DIR] [--key PRIVATE_PEM]
  tools/build_index.py --verify DIR --pub keys/index.pub.pem
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = 1


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def plugins_used(widgets: list, look: dict | None = None) -> list[dict]:
    """Plugins the styles come from, so Arctic can say so before anything is applied."""
    used: dict[str, dict] = {}
    for w in widgets:
        if "style" not in w:
            continue
        pid, style = w["style"].split("/")
        entry = used.setdefault(pid, {"id": pid, "styles": [], "widgets": 0})
        entry["widgets"] += 1
        if style not in entry["styles"]:
            entry["styles"].append(style)
    # The top bar can come from a plugin too, also when no widget does.
    bar = (look or {}).get("notch", {}).get("barStyle", "")
    if "/" in bar:
        pid, style = bar.split("/")
        used.setdefault(pid, {"id": pid, "styles": [], "widgets": 0})["bar"] = style
    return [used[k] for k in sorted(used)]


def build(authors: dict) -> dict:
    entries = []
    for bp in sorted(p for p in (ROOT / "blueprints").iterdir() if p.is_dir()):
        meta = json.loads((bp / "blueprint.json").read_text(encoding="utf-8"))
        layout = json.loads((bp / "layout.json").read_text(encoding="utf-8"))
        look_file = bp / "look.json"
        look = (
            json.loads(look_file.read_text(encoding="utf-8"))
            if look_file.exists()
            else {}
        )
        files = {}
        for f in sorted(bp.rglob("*")):
            if f.is_file():
                files[f.relative_to(bp).as_posix()] = {
                    "sha256": sha256(f),
                    "size": f.stat().st_size,
                }
        wallpaper = next(name for name in files if name.startswith("wallpaper."))
        kinds = [w["kind"] for w in layout["widgets"]]
        entries.append(
            {
                "id": meta["id"],
                "name": meta["name"],
                "description": meta["description"],
                "tags": meta.get("tags", []),
                "minArctic": meta["minArctic"],
                "ref": meta["ref"],
                "author": authors.get(meta["id"]),
                "video": wallpaper.endswith((".mp4", ".webm")),
                "widgets": len(kinds),
                "stickers": sum(k in ("sticker", "image") for k in kinds),
                "files": files,
            }
        )
        plugins = plugins_used(layout["widgets"], look)
        if plugins:
            entries[-1]["plugins"] = plugins
    return {"format": FORMAT, "blueprints": entries}


def sign(data: bytes, key: Path) -> bytes:
    with tempfile.NamedTemporaryFile() as msg:
        msg.write(data)
        msg.flush()
        raw = subprocess.run(
            [
                "openssl",
                "pkeyutl",
                "-sign",
                "-rawin",
                "-inkey",
                str(key),
                "-in",
                msg.name,
            ],
            check=True,
            capture_output=True,
        ).stdout
    return base64.b64encode(raw) + b"\n"


def verify(data: bytes, sig_b64: bytes, pub: Path) -> bool:
    with tempfile.NamedTemporaryFile() as msg, tempfile.NamedTemporaryFile() as sig:
        msg.write(data)
        msg.flush()
        sig.write(base64.b64decode(sig_b64.strip(), validate=True))
        sig.flush()
        res = subprocess.run(
            [
                "openssl",
                "pkeyutl",
                "-verify",
                "-rawin",
                "-pubin",
                "-inkey",
                str(pub),
                "-in",
                msg.name,
                "-sigfile",
                sig.name,
            ],
            capture_output=True,
        )
    return res.returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--authors", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--key", type=Path)
    ap.add_argument("--verify", type=Path)
    ap.add_argument("--pub", type=Path, default=ROOT / "keys" / "index.pub.pem")
    args = ap.parse_args()

    if args.verify:
        data = (args.verify / "index.json").read_bytes()
        ok = verify(data, (args.verify / "index.json.sig").read_bytes(), args.pub)
        print("signature ok" if ok else "signature INVALID")
        return 0 if ok else 1

    authors = (
        json.loads(args.authors.read_text())
        if args.authors and args.authors.exists()
        else {}
    )
    index = build(authors)
    data = (json.dumps(index, indent=2, ensure_ascii=False) + "\n").encode()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "index.json").write_bytes(data)
    if args.key:
        (args.out / "index.json.sig").write_bytes(sign(data, args.key))
    print(
        f"index: {len(index['blueprints'])} blueprint(s){', signed' if args.key else ''} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

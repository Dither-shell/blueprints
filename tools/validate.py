#!/usr/bin/env python3
"""Validate Arctic blueprints. Every rule here is a security or quality gate.

A blueprint is data only: JSON, raster images and one wallpaper (image or
video). Anything else, anything malformed and anything personal fails, with
a message that says what to change.

Usage:
  tools/validate.py [--changed FILE] [--github] [--report FILE] [DIR ...]

DIR defaults to every folder in blueprints/. --changed takes a file listing
the paths a pull request touches (one per line) and also checks that they
stay inside a single blueprints/<id>/ folder. --github prints workflow
annotations; --report writes a Markdown summary for the PR comment.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageFile

ROOT = Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / "schema" / "catalog.json").read_text())
KINDS = {k["id"]: k for k in CATALOG["kinds"]}

SCHEMA = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,47}$")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,19}$")
FILE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}\.(png|jpg|webp)$")
SEMVER_RE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")
MULTI_ID_RE = re.compile(r"^[a-z]+-[a-z0-9]{1,24}$")
# Matches styleKey and optionId in Arctic-shell's Placement.js.
STYLE_KEY_RE = re.compile(
    r"^[a-z0-9][a-z0-9-]{0,38}\.[a-z0-9][a-z0-9-]{0,47}/[a-z][a-zA-Z0-9]{0,23}\Z"
)
OPTION_ID_RE = re.compile(r"^[a-z][a-zA-Z0-9]{0,23}\Z")
MAX_STYLE_OPTIONS = 12

MB = 1024 * 1024
LIMITS = {
    "json": 256 * 1024,
    "picture": 8 * MB,
    "wallpaper_image": 20 * MB,
    "wallpaper_video": 80 * MB,
    "preview": 4 * MB,
    "total": 120 * MB,
    "pictures": 16,
    "widgets": 40,
    "picture_side": 4096,
    "wallpaper_side": 8192,
    "video_seconds": 300,
}

TOP_FILES = {"blueprint.json", "layout.json", "look.json", "preview.png"}
WALLPAPERS = {
    "wallpaper.jpg",
    "wallpaper.png",
    "wallpaper.webp",
    "wallpaper.mp4",
    "wallpaper.webm",
}
REQUIRED = {"blueprint.json", "layout.json", "preview.png"}

MAGIC = {
    "png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "jpg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
    "mp4": lambda b: b[4:8] == b"ftyp",
    "webm": lambda b: b.startswith(b"\x1a\x45\xdf\xa3"),
}
PIL_FORMATS = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}
VIDEO_CODECS = {"h264", "vp9", "av1"}

# Personal data and secrets that must never be published.
PRIVATE = [
    (re.compile(r"(?i)\b(?:https?|file|ftp)://"), "a link"),
    (re.compile(r"(?:^|[\s\"'])(?:/home/|/root/|/Users/|~/)"), "a home folder path"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "an email address"),
    (
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_\w{20,}"),
        "a GitHub token",
    ),
    (
        re.compile(
            r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abpr]-"
        ),
        "an API key",
    ),
]
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


@dataclass
class Problem:
    path: str
    message: str
    hint: str = ""


@dataclass
class Result:
    problems: list[Problem] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)

    def fail(self, path: Path | str, message: str, hint: str = "") -> None:
        rel = Path(path)
        try:
            rel = rel.resolve().relative_to(ROOT)
        except ValueError:
            pass
        self.problems.append(Problem(str(rel), message, hint))


# ---- JSON -----------------------------------------------------------------


def _no_duplicates(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate key {key!r}")
        seen[key] = value
    return seen


def _no_constants(name):
    raise ValueError(f"{name} is not valid JSON")


def load_json(path: Path, r: Result):
    if path.stat().st_size > LIMITS["json"]:
        r.fail(path, "is larger than 256 KB")
        return None
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8", errors="strict")
        data = json.loads(
            text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants
        )
    except (UnicodeDecodeError, ValueError) as err:
        r.fail(path, f"is not valid JSON: {err}")
        return None
    canonical = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if text != canonical:
        r.fail(
            path,
            "is not formatted canonically",
            "run tools/validate.py --fix, or format with 2-space indent and a final newline",
        )
    scan_strings(path, data, r)
    return data


def scan_strings(path: Path, value, r: Result, where: str = "") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            scan_strings(path, key, r, where)
            scan_strings(path, item, r, f"{where}.{key}" if where else key)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            scan_strings(path, item, r, f"{where}[{i}]")
    elif isinstance(value, str):
        if CONTROL_RE.search(value):
            r.fail(path, f"{where or 'a key'} contains control or invisible characters")
        for pattern, what in PRIVATE:
            if pattern.search(value):
                r.fail(
                    path,
                    f"{where or 'a key'} contains {what}",
                    "blueprints are public: remove personal data, links and secrets",
                )


def expect_keys(
    path: Path, obj, allowed: set[str], required: set[str], r: Result, where: str
) -> bool:
    if not isinstance(obj, dict):
        r.fail(path, f"{where} must be an object")
        return False
    for key in obj.keys() - allowed:
        r.fail(path, f"{where} has an unknown field {key!r}")
    for key in required - obj.keys():
        r.fail(path, f"{where} is missing {key!r}")
    return True


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_ref(path: Path, ref, r: Result, where: str) -> None:
    if not expect_keys(path, ref, {"w", "h"}, {"w", "h"}, r, where):
        return
    for axis in ("w", "h"):
        v = ref.get(axis)
        if not isinstance(v, int) or isinstance(v, bool) or not 320 <= v <= 16384:
            r.fail(path, f"{where}.{axis} must be a whole number of pixels, 320–16384")


def check_text(
    path: Path, value, limit: int, r: Result, where: str, required=True
) -> None:
    if not isinstance(value, str) or (required and not value.strip()):
        r.fail(path, f"{where} must be {'non-empty ' if required else ''}text")
    elif len(value) > limit:
        r.fail(path, f"{where} is longer than {limit} characters")


def check_meta(bp: Path, r: Result):
    path = bp / "blueprint.json"
    data = load_json(path, r)
    if data is None:
        return None
    allowed = {
        "schema",
        "id",
        "name",
        "description",
        "tags",
        "minArctic",
        "ref",
        "license",
        "credits",
    }
    if not expect_keys(
        path,
        data,
        allowed,
        {"schema", "id", "name", "description", "minArctic", "ref"},
        r,
        "blueprint",
    ):
        return None
    if "author" in data:
        r.fail(
            path,
            "must not set author",
            "CI fills the author in from your GitHub account",
        )
    if data.get("schema") != SCHEMA:
        r.fail(path, f"schema must be {SCHEMA}")
    if data.get("id") != bp.name:
        r.fail(path, f"id must match the folder name {bp.name!r}")
    check_text(path, data.get("name"), 48, r, "name")
    check_text(path, data.get("description"), 280, r, "description")
    tags = data.get("tags", [])
    if (
        not isinstance(tags, list)
        or len(tags) > 6
        or not all(isinstance(t, str) and TAG_RE.match(t) for t in tags)
    ):
        r.fail(path, "tags must be up to 6 short lowercase words (a-z, 0-9, -)")
    elif len(set(tags)) != len(tags):
        r.fail(path, "tags repeat")
    if not isinstance(data.get("minArctic"), str) or not SEMVER_RE.match(
        data["minArctic"]
    ):
        r.fail(path, "minArctic must be a version like 0.4.0")
    check_ref(path, data.get("ref"), r, "ref")
    if "license" in data:
        check_text(path, data["license"], 64, r, "license")
    if "credits" in data:
        check_text(path, data["credits"], 280, r, "credits")
    return data


def check_field(
    path: Path, rule: str, value, r: Result, where: str, files: set[str]
) -> None:
    kind, _, arg = rule.partition(":")
    if kind == "bool":
        ok = isinstance(value, bool)
    elif kind == "int":
        lo, hi = (int(x) for x in arg.split(":"))
        ok = (
            isinstance(value, int) and not isinstance(value, bool) and lo <= value <= hi
        )
    elif kind == "enum":
        ok = value in arg.split("|")
    elif kind == "text":
        ok = isinstance(value, str) and len(value) <= int(arg)
    elif kind == "file":
        name = (
            value[len("pictures/") :]
            if isinstance(value, str) and value.startswith("pictures/")
            else None
        )
        ok = bool(name) and FILE_RE.match(name) is not None
        if ok and name not in files:
            r.fail(
                path, f"{where} points to pictures/{name}, which isn't in the blueprint"
            )
            return
    elif kind == "style":
        if not isinstance(value, str) or not STYLE_KEY_RE.match(value):
            r.fail(path, f"{where} must look like '<plugin id>/<style id>'")
        return
    elif kind == "style-options":
        if not isinstance(value, dict):
            r.fail(path, f"{where} must be an object mapping option ids to choice ids")
            return
        if len(value) > MAX_STYLE_OPTIONS:
            r.fail(path, f"{where} has more than {MAX_STYLE_OPTIONS} options")
            return
        for k, v in value.items():
            if (
                not isinstance(k, str)
                or not OPTION_ID_RE.match(k)
                or not isinstance(v, str)
                or not OPTION_ID_RE.match(v)
            ):
                r.fail(
                    path,
                    f"{where}.{k} must use short ids (a letter followed by up to 23 letters or digits)",
                )
        return
    else:
        ok = False
    if not ok:
        r.fail(path, f"{where} is invalid ({rule.replace('|', ', ')})")


def check_layout(bp: Path, r: Result, files: set[str]):
    path = bp / "layout.json"
    data = load_json(path, r)
    if data is None:
        return
    if not expect_keys(
        path,
        data,
        {"schema", "ref", "widgets"},
        {"schema", "ref", "widgets"},
        r,
        "layout",
    ):
        return
    if data.get("schema") != SCHEMA:
        r.fail(path, f"schema must be {SCHEMA}")
    check_ref(path, data.get("ref"), r, "ref")
    widgets = data.get("widgets")
    if not isinstance(widgets, list) or not widgets:
        r.fail(path, "widgets must be a non-empty list")
        return
    if len(widgets) > LIMITS["widgets"]:
        r.fail(path, f"has more than {LIMITS['widgets']} widgets")
    seen, used = set(), set()
    for i, w in enumerate(widgets):
        where = f"widgets[{i}]"
        if not isinstance(w, dict):
            r.fail(path, f"{where} must be an object")
            continue
        spec = KINDS.get(w.get("kind"))
        if not spec:
            r.fail(path, f"{where}.kind {w.get('kind')!r} isn't a widget Arctic has")
            continue
        allowed = (
            {"id", "kind", "x", "y", "scale", "opacity"}
            | set(spec["toggles"])
            | set(spec["fields"])
        )
        if spec["variants"]:
            allowed.add("variant")
        expect_keys(
            path, w, allowed, {"id", "kind", "x", "y", "scale", "opacity"}, r, where
        )
        wid = w.get("id")
        good_id = wid == spec["id"] or (
            spec["multi"]
            and isinstance(wid, str)
            and MULTI_ID_RE.match(wid)
            and wid.startswith(spec["id"] + "-")
        )
        if not good_id:
            r.fail(
                path,
                f"{where}.id {wid!r} must be {spec['id']!r}"
                + (f" or {spec['id']}-<letters/digits>" if spec["multi"] else ""),
            )
        elif wid in seen:
            r.fail(path, f"{where}.id {wid!r} appears twice")
        seen.add(wid)
        for key, lo, hi in (
            ("x", 0, 1),
            ("y", 0, 1),
            ("scale", 0.5, 2),
            ("opacity", 0.3, 1),
        ):
            v = w.get(key)
            if not is_num(v) or not lo <= v <= hi:
                r.fail(path, f"{where}.{key} must be a number from {lo} to {hi}")
        if spec["variants"] and "variant" in w and w["variant"] not in spec["variants"]:
            r.fail(
                path, f"{where}.variant must be one of {', '.join(spec['variants'])}"
            )
        for t in spec["toggles"]:
            if t in w and not isinstance(w[t], bool):
                r.fail(path, f"{where}.{t} must be true or false")
        for key, rule in spec["fields"].items():
            if key in w:
                check_field(path, rule, w[key], r, f"{where}.{key}", files)
                if rule == "file" and isinstance(w[key], str):
                    used.add(w[key].removeprefix("pictures/"))
        if "styleOptions" in w and "style" not in w:
            r.fail(
                path,
                f"{where}.styleOptions requires {where}.style",
                "set style to '<plugin id>/<style id>' or remove styleOptions",
            )
    for name in sorted(files - used):
        r.fail(
            bp / "pictures" / name,
            "isn't used by any widget",
            "remove it, or add a Picture or Sticker that shows it",
        )


def check_look(bp: Path, r: Result) -> None:
    path = bp / "look.json"
    if not path.exists():
        return
    data = load_json(path, r)
    if data is None:
        return
    spec = CATALOG["look"]
    if not expect_keys(path, data, set(spec), set(), r, "look"):
        return
    for section, values in data.items():
        rules = spec.get(section)
        if rules is None:
            continue
        if not expect_keys(path, values, set(rules), set(), r, section):
            continue
        for key, value in values.items():
            rule = rules[key]
            where = f"{section}.{key}"
            if rule == "b":
                ok = isinstance(value, bool)
            elif rule == "accent":
                ok = value in CATALOG["accents"]
            elif rule == "bar":
                ok = isinstance(value, str) and (
                    value in CATALOG["bars"] or STYLE_KEY_RE.match(value) is not None
                )
                if not ok:
                    r.fail(
                        path,
                        f"{where} is invalid",
                        f"use {', '.join(CATALOG['bars'])}, or a plugin's '<plugin id>/<style id>'",
                    )
                    continue
            elif rule == "options":
                check_field(path, "style-options", value, r, where, set())
                bar = values.get("barStyle")
                if not isinstance(bar, str) or "/" not in bar:
                    r.fail(
                        path,
                        f"{where} requires a plugin's {section}.barStyle",
                        "only a plugin's bar has choices; remove it",
                    )
                continue
            elif rule.startswith("n:"):
                _, lo, hi = rule.split(":")
                ok = is_num(value) and float(lo) <= value <= float(hi)
            else:
                ok = False
            if not ok:
                r.fail(path, f"{where} is invalid")


# ---- Files ----------------------------------------------------------------


def check_magic(path: Path, ext: str, r: Result) -> bool:
    with path.open("rb") as fh:
        head = fh.read(16)
    if not MAGIC[ext](head):
        r.fail(path, f"isn't really a .{ext} file (its contents don't match)")
        return False
    return True


def check_image(
    path: Path,
    ext: str,
    max_bytes: int,
    max_side: int,
    r: Result,
    min_size: tuple[int, int] | None = None,
) -> None:
    if path.stat().st_size > max_bytes:
        r.fail(path, f"is larger than {max_bytes // MB} MB")
        return
    if not check_magic(path, ext, r):
        return
    Image.MAX_IMAGE_PIXELS = max_side * max_side
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                fmt, size = im.format, im.size
                frames = getattr(im, "n_frames", 1)
                info = dict(im.info)
                text = dict(getattr(im, "text", {}) or {})
                im.load()
    except Exception as err:  # noqa: BLE001 - any decoder failure is a rejection
        r.fail(path, f"can't be decoded safely: {type(err).__name__}")
        return
    if fmt != PIL_FORMATS[ext]:
        r.fail(path, f"is a {fmt} image named .{ext}")
    if frames > 1:
        r.fail(path, "is animated", "use a still image, or a video wallpaper")
    if max(size) > max_side:
        r.fail(path, f"is {size[0]}×{size[1]}; the limit is {max_side} px per side")
    if min_size and (size[0] < min_size[0] or size[1] < min_size[1]):
        r.fail(
            path,
            f"is {size[0]}×{size[1]}; it needs at least {min_size[0]}×{min_size[1]}",
        )
    meta = sorted(
        k
        for k in info
        if k in ("exif", "xmp", "XML:com.adobe.xmp", "comment", "photoshop")
        or k.startswith("Raw profile")
    )
    if meta or text:
        r.fail(
            path,
            f"carries hidden metadata ({', '.join(meta + sorted(text))})",
            "strip it, e.g. `magick in.png -strip out.png`; Arctic's Share does this for you",
        )


def check_video(path: Path, ext: str, r: Result) -> None:
    if path.stat().st_size > LIMITS["wallpaper_video"]:
        r.fail(path, "is larger than 80 MB")
        return
    if not check_magic(path, ext, r):
        return
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                "--",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        ).stdout
        probe = json.loads(out)
    except (subprocess.SubprocessError, ValueError, OSError) as err:
        r.fail(path, f"can't be read as a video: {type(err).__name__}")
        return
    fmt = probe.get("format", {}).get("format_name", "")
    if ext == "mp4" and "mp4" not in fmt or ext == "webm" and "webm" not in fmt:
        r.fail(path, f"has container {fmt!r}, not {ext}")
    streams = probe.get("streams", [])
    video = [
        s
        for s in streams
        if s.get("codec_type") == "video"
        and not s.get("disposition", {}).get("attached_pic")
    ]
    if len(video) != 1:
        r.fail(path, "must have exactly one video track")
    for s in streams:
        kind = s.get("codec_type")
        if kind == "audio":
            r.fail(
                path,
                "has an audio track",
                "wallpapers play muted: remove it with `ffmpeg -i in.mp4 -an -c copy out.mp4`",
            )
        elif kind not in ("video",) or s.get("disposition", {}).get("attached_pic"):
            r.fail(
                path,
                f"has a {kind or 'unknown'} track; only one video track is allowed",
            )
    for s in video:
        if s.get("codec_name") not in VIDEO_CODECS:
            r.fail(path, f"uses codec {s.get('codec_name')!r}; use h264, vp9 or av1")
        if (
            max(int(s.get("width", 0)), int(s.get("height", 0)))
            > LIMITS["wallpaper_side"]
        ):
            r.fail(path, "is larger than 8192 px per side")
    try:
        duration = float(probe.get("format", {}).get("duration", 0))
    except ValueError:
        duration = 0
    if not 0 < duration <= LIMITS["video_seconds"]:
        r.fail(path, "must be a loop of at most 5 minutes")


def check_blueprint(bp: Path, r: Result) -> None:
    r.checked.append(bp.name)
    if not ID_RE.match(bp.name):
        r.fail(bp, "folder name must be 3–48 lowercase letters, digits or -")
    total = 0
    pictures: set[str] = set()
    wallpapers = []
    for entry in sorted(bp.rglob("*")):
        rel = entry.relative_to(bp)
        if entry.is_symlink():
            r.fail(entry, "is a symlink; only real files are allowed")
            continue
        if any(part.startswith(".") for part in rel.parts):
            r.fail(entry, "is hidden; hidden files aren't allowed")
            continue
        if entry.is_dir():
            if rel.as_posix() != "pictures":
                r.fail(entry, "isn't an allowed folder (only pictures/)")
            continue
        if not entry.is_file():
            r.fail(entry, "isn't a regular file")
            continue
        total += entry.stat().st_size
        name = rel.as_posix()
        if name in TOP_FILES:
            continue
        if name in WALLPAPERS:
            wallpapers.append(entry)
        elif (
            rel.parts[0] == "pictures"
            and len(rel.parts) == 2
            and FILE_RE.match(rel.name)
        ):
            pictures.add(rel.name)
        else:
            r.fail(
                entry,
                "isn't an allowed file",
                "allowed: blueprint.json, layout.json, look.json, preview.png, wallpaper.<jpg|png|webp|mp4|webm>, pictures/<name>.<png|jpg|webp>",
            )
    for need in sorted(REQUIRED):
        if not (bp / need).is_file():
            r.fail(bp / need, "is missing")
    if len(wallpapers) != 1:
        r.fail(bp, "needs exactly one wallpaper.<jpg|png|webp|mp4|webm>")
    if len(pictures) > LIMITS["pictures"]:
        r.fail(bp / "pictures", f"has more than {LIMITS['pictures']} pictures")
    if total > LIMITS["total"]:
        r.fail(bp, "is larger than 120 MB in total")

    for wp in wallpapers:
        ext = wp.suffix[1:]
        if ext in ("mp4", "webm"):
            check_video(wp, ext, r)
        else:
            check_image(
                wp,
                ext,
                LIMITS["wallpaper_image"],
                LIMITS["wallpaper_side"],
                r,
                min_size=(1280, 720),
            )
    preview = bp / "preview.png"
    if preview.is_file():
        check_image(preview, "png", LIMITS["preview"], 3840, r, min_size=(1280, 720))
    for name in sorted(pictures):
        ext = name.rsplit(".", 1)[1]
        check_image(
            bp / "pictures" / name, ext, LIMITS["picture"], LIMITS["picture_side"], r
        )

    if (bp / "blueprint.json").is_file():
        check_meta(bp, r)
    if (bp / "layout.json").is_file():
        check_layout(bp, r, pictures)
    check_look(bp, r)


def check_scope(changed_file: Path, r: Result) -> tuple[set[str], bool]:
    """A blueprint pull request may only add or change files inside one
    blueprint. A pull request that touches no blueprint at all is maintenance
    (tools, workflows, docs): it is allowed here, needs the owner's review like
    every PR, and gets every published blueprint checked instead. Returns the
    blueprint ids touched and whether this is a maintenance PR."""
    ids: set[str] = set()
    outside: list[str] = []
    for line in changed_file.read_text().splitlines():
        path = line.strip()
        if not path:
            continue
        parts = Path(path).parts
        if len(parts) >= 3 and parts[0] == "blueprints" and ".." not in parts:
            ids.add(parts[1])
        else:
            outside.append(path)
    if ids:
        for path in outside:
            r.fail(
                path,
                "is outside blueprints/<id>/",
                "blueprint pull requests may only touch their own folder; tooling changes need a separate PR from a maintainer",
            )
    if len(ids) > 1:
        r.fail(
            "blueprints",
            f"this pull request touches {len(ids)} blueprints ({', '.join(sorted(ids))}); send one per PR",
        )
    return ids, not ids and bool(outside)


def fix_formatting(bp: Path) -> None:
    for name in ("blueprint.json", "layout.json", "look.json"):
        path = bp / name
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )


def report_markdown(r: Result) -> str:
    if not r.problems:
        names = ", ".join(f"`{n}`" for n in r.checked) or "nothing"
        return f"### ✅ Blueprint checks passed\n\nChecked {names}. A maintainer will review it next.\n"
    lines = [
        f"### ❌ Blueprint checks found {len(r.problems)} problem{'s' if len(r.problems) != 1 else ''}",
        "",
        "| File | Problem | How to fix |",
        "| --- | --- | --- |",
    ]
    for p in r.problems:
        cell = lambda s: s.replace("|", "\\|").replace("\n", " ")  # noqa: E731
        lines.append(f"| `{cell(p.path)}` | {cell(p.message)} | {cell(p.hint)} |")
    lines += ["", "Push a fix to this branch and the checks run again."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("dirs", nargs="*", type=Path)
    ap.add_argument("--changed", type=Path)
    ap.add_argument("--github", action="store_true")
    ap.add_argument("--report", type=Path)
    ap.add_argument(
        "--fix",
        action="store_true",
        help="rewrite JSON in canonical formatting, then validate",
    )
    args = ap.parse_args(argv)

    r = Result()
    dirs = list(args.dirs)
    if args.changed:
        ids, maintenance = check_scope(args.changed, r)
        if maintenance:
            dirs += sorted(p for p in (ROOT / "blueprints").iterdir() if p.is_dir())
        dirs += [
            ROOT / "blueprints" / i
            for i in sorted(ids)
            if (ROOT / "blueprints" / i).is_dir()
        ]
    if not dirs and not args.changed:
        dirs = sorted(p for p in (ROOT / "blueprints").iterdir() if p.is_dir())
    for bp in dirs:
        bp = bp.resolve()
        if args.fix:
            fix_formatting(bp)
        check_blueprint(bp, r)

    for p in r.problems:
        if args.github:
            msg = (
                (p.message + (f" — {p.hint}" if p.hint else ""))
                .replace("%", "%25")
                .replace("\r", "")
                .replace("\n", " ")
            )
            print(f"::error file={p.path}::{msg}")
        else:
            print(f"{p.path}: {p.message}" + (f"\n    → {p.hint}" if p.hint else ""))
    if args.report:
        args.report.write_text(report_markdown(r), encoding="utf-8")
    if not r.problems:
        print(f"ok: {len(r.checked)} blueprint(s) valid")
    return 1 if r.problems else 0


if __name__ == "__main__":
    sys.exit(main())

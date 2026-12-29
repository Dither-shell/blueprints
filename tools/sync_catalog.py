#!/usr/bin/env python3
"""Regenerate schema/catalog.json from the Arctic shell sources.

The validator must accept exactly what Arctic's importer accepts, so the
widget kinds, variants and toggles come from Placement.js and the look
settings from Blueprint.js, evaluated with node. Per-kind fields mirror
Placement.read and live in FIELDS below: update them together.

Usage: tools/sync_catalog.py <path to Arctic-shell checkout>
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

NO_GLASS_KINDS = {"dial", "image", "sticker"}

# Native Canvas dimensions are optional on every kind (legacy layouts use scale).
SIZE_FIELDS = {"width": "int:1:1024", "height": "int:1:1024"}
# Plugin widget styles are optional on every kind (Placement.read).
STYLE_FIELDS = {"style": "style", "styleOptions": "style-options"}

# Fields Placement.read keeps per kind, beyond id/kind/x/y/scale/opacity,
# variant and toggles. Types: bool, int:min:max, enum:a|b, text:max, file,
# style, style-options.
FIELDS = {
    "dial": {"face": "enum:dither|minimal|numerals|orbit"},
    "pixel": {
        "clockFont": "enum:slim|clean|pixel",
        "clockTone": "enum:duo|soft|accent|light",
    },
    "profile": {"profileStyle": "enum:silk|contours|aurora"},
    "globe": {"globeInk": "enum:accent|light"},
    "lyrics": {"textOnly": "bool", "lyricStyle": "enum:dither|pixel"},
    "battery": {"meter": "enum:bar|pills"},
    "cpu": {"meter": "enum:bar|pills"},
    "gpu": {"meter": "enum:bar|pills"},
    "ram": {"meter": "enum:bar|pills"},
    "disk": {"meter": "enum:bar|pills"},
    "image": {
        "source": "file",
        "outline": "int:0:12",
        "dithered": "bool",
        "ink": "enum:light|accent",
        "rim": "enum:none|glass|tint|dither",
        "tilt": "int:-15:15",
        "corner": "int:0:60",
        "shadow": "bool",
        "flip": "bool",
        "look": "enum:photo|dither|mono",
        "fit": "enum:crop|fit",
        "frame": "bool",
        "caption": "text:40",
    },
    "sticker": {
        "source": "file",
        "outline": "int:0:12",
        "dithered": "bool",
        "ink": "enum:light|accent",
        "rim": "enum:none|glass|tint|dither",
        "tilt": "int:-15:15",
        "corner": "int:0:60",
        "shadow": "bool",
        "flip": "bool",
        "look": "enum:photo|mono",
    },
}

JS = r"""
const fs = require("fs");
const dir = process.argv[1];
const load = (file, names) => {
    const out = {};
    new Function("out", fs.readFileSync(dir + file, "utf8") + "\n" +
        names.map(n => `out.${n} = ${n};`).join("\n"))(out);
    return out;
};
const p = load("/modules/background/Placement.js", ["catalog"]);
const b = load("/modules/background/Blueprint.js", ["spec", "accents", "barStyles"]);
console.log(JSON.stringify({
    kinds: p.catalog.map(c => ({
        id: c.id,
        multi: c.multi === true,
        variants: (c.variants ?? []).map(v => v.id),
        toggles: (c.toggles ?? []).map(t => t.id),
    })),
    look: b.spec,
    accents: b.accents,
    bars: b.barStyles,
}));
"""


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    shell = Path(sys.argv[1]).resolve()
    raw = subprocess.run(
        ["node", "-e", JS, str(shell)], check=True, capture_output=True, text=True
    ).stdout
    data = json.loads(raw)
    for kind in data["kinds"]:
        fields = {**SIZE_FIELDS, **STYLE_FIELDS, **FIELDS.get(kind["id"], {})}
        if kind["id"] not in NO_GLASS_KINDS:
            fields["glass"] = "enum:off|soft|rim|lens"
        kind["fields"] = fields
    out = ROOT / "schema" / "catalog.json"
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(f"wrote {out.relative_to(ROOT)}: {len(data['kinds'])} kinds")
    return 0


if __name__ == "__main__":
    sys.exit(main())

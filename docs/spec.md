# Arctic Blueprints Specification (Schema v1)

A blueprint is a self-contained, data-only snapshot of an Arctic desktop look.
It contains **no executable code**: only strict JSON, raster images, and one
wallpaper (image or video).

## Directory layout

```
blueprints/<id>/
  blueprint.json       Metadata (required)
  layout.json          Packed Canvas widget layout (required)
  look.json            Allow-listed look settings (optional)
  wallpaper.<ext>      jpg | png | webp | mp4 | webm (required)
  preview.png          Offscreen-rendered desktop preview (required)
  pictures/*.<ext>     Raster images used by sticker / image widgets (optional)
```

No symlinks, hidden files, extra directories, fonts, archives, scripts, or QML
files are allowed.

## Identifiers & filenames

- Blueprint ID (`<id>`): `^[a-z0-9][a-z0-9-]{2,47}$` (must match folder name).
- Picture filenames: `^[a-z0-9][a-z0-9-]{0,47}\.(png|jpg|webp)$`.
- Tags: up to 6 tags, each `^[a-z0-9][a-z0-9-]{0,19}$`.

## Size & media limits

| Asset | Limit |
| --- | --- |
| JSON file | 256 KB |
| Preview PNG | 4 MB |
| Picture / sticker | 8 MB, max 4096 px per side, max 16 files |
| Wallpaper image | 20 MB, max 8192 px per side |
| Wallpaper video | 80 MB, max 8192 px, max 300 s, codecs: `h264`, `vp9`, `av1` |
| Total blueprint folder | 120 MB |
| Widgets | max 40 |

All files are checked by magic bytes and decoded (`Pillow` for images,
`ffprobe` for video). Images must not carry EXIF metadata.

## JSON schemas

- **Duplicate keys**, `NaN`/`Infinity`, unknown fields, and control characters
  are hard errors.
- `layout.json` uses `schema: 1`, `ref: { w, h }` (the widget area it was
  designed on), and `widgets: [...]` validated against `schema/catalog.json`.
  Every `sticker` / `image` `source` must be a bare filename under `pictures/`
  that exists in the blueprint. Any widget may set `style` (`<plugin id>/<style id>`)
  and `styleOptions`; the plugin is optional, and those widgets fall back to
  their normal look when it isn't installed.
  The index lists those plugins (`plugins`), and Arctic asks before it applies
  such a look: install the plugin, or go on with the normal widgets. Nothing
  from a plugin may be inside a blueprint.
- `look.json` contains only allow-listed visual sections (`appearance`,
  `frame`, `notch`, `panel`, `dock`, `osd`, `sidebar`). Personal or backend
  settings (pinned apps, weather location, notes, to-do text, paths, tokens)
  are forbidden.
  `notch.barStyle` is the top bar: one of Arctic's own (`bars` in
  `schema/catalog.json`) or a plugin's `<plugin id>/<style id>`, then with its
  choices in `notch.barOptions`. The plugin is listed in the index like one
  that draws widgets, with `bar` set to the style id. Leave `barStyle` out to
  keep the bar people have.

## Privacy & security

- The privacy scanner rejects URLs, home directory paths (`/home/`, `~/`),
  email addresses, GitHub tokens, and API keys anywhere in JSON.
- Authors are never supplied in `blueprint.json`; CI records the merged PR's
  GitHub account (`login`, `id`, `avatar`) in `authors.json` on the `index`
  branch.
- On merge to `main`, CI builds `index.json` (with SHA-256 and byte size for
  every file) and signs it with an ed25519 key (`index.json.sig`). Arctic
  verifies both the signature and every downloaded file's SHA-256 before
  installing anything.

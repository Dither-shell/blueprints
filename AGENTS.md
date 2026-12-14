# Arctic Blueprints repo

Data repo for shareable Arctic desktop looks (`https://github.com/Dither-shell/blueprints`, public).
The full plan, decisions, security model, and shell integration notes live in
the shell repo: `docs/blueprints.md` on `feat/blueprints` of
`Dither-shell/Arctic-shell`. Read it first.

## Rules

- Blueprints are data only: JSON, raster images, video. Never accept code,
  fonts, archives, symlinks or anything outside `blueprints/<id>/`.
- The validator in CI is the gate: strict schema (unknown keys are errors),
  magic-byte file checks, size caps, image re-encode, ffprobe for video,
  privacy scan, lint, headless render. Every failure must explain itself in
  the PR.
- Signing: option B. CI signs `index.json` with an ed25519 key stored as an
  Actions secret (`BLUEPRINTS_SIGNING_KEY` in the `publish` environment,
  locked to `main` only — never exposed to PR jobs). The public key ships
  inside Arctic at `keys/blueprints-index.pub.pem`.
- Authors come from the PR's GitHub account, filled in by CI (`tools/credit.py`).
- Branch protection on `main`: merges require a passing `validate` check and
  an approving review (`CODEOWNERS` covers `.github/`). Never push directly
  to `main`; open a PR or leave local commits until the user asks to push.

## Keeping `schema/catalog.json` in sync with Arctic-shell

The validator rejects any widget kind, variant, toggle, or field not listed in
`schema/catalog.json`. Whenever a widget or option is added or changed in
`Arctic-shell/modules/background/Placement.js` (or `Blueprint.js`):

1. If you added/changed per-kind fields parsed in `Placement.read` (beyond
   `id`, `kind`, `x`, `y`, `scale`, `opacity`, `variant`, and `toggles`),
   mirror them in `FIELDS` inside `tools/sync_catalog.py`.
2. Regenerate the catalog from the shell checkout that has both `Placement.js`
   and `Blueprint.js` (currently `feat/blueprints`, rebased onto `feat/canvas`):
   ```sh
   python3 tools/sync_catalog.py ../worktrees/arctic-blueprints
   ```
3. Run the full validator suite before committing:
   ```sh
   python3 -m unittest discover -s tools/tests
   python3 tools/validate.py blueprints/soule
   ```

## Status

- Live public repo on GitHub (`Dither-shell/blueprints`), `index` branch
  actively publishing signed `index.json` + `index.json.sig` + `authors.json`.
- `schema/catalog.json` covers all 20 widget kinds (including `calendar`
  variants, `pixel` clock fonts/tones, `profile` styles, `image`/`sticker`
  `rim`, `globe`, and `gpu`).
- Shell side (Phases 1–4: signed marketplace fetch, SHA-256 install, Option A
  wallpaper storage, preview lightbox, share/error modals) is complete on
  `feat/blueprints` (rebased onto `feat/canvas`).
- Next: Phase 5 (`arctic blueprint submit` PR automation in `arctic-cli`).

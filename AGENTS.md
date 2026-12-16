# Arctic Blueprints repo

Data repo for shareable Arctic desktop looks (`https://github.com/Dither-shell/blueprints`, public).
The full plan, decisions, security model, and shell integration notes live in
the shell repo: `docs/blueprints.md` on `main` of `Dither-shell/Arctic-shell`.
Read it first.

## Git: how changes land (read before any commit or push)

- Every change goes through a pull request from a branch, also for admins and
  also for one-line fixes. Never push to `main`, even though admin accounts
  technically can: CI (`validate`) and a review must run first.
- Never force-push, reset or rebase `main`, and never rewrite commits that are
  already on `main`. If something on `main` is wrong, fix it in a new PR.
  History rewrites on `main` are the owner's call only.
- Before starting, check open PRs (`gh pr list`). If one already covers your
  change (a catalog sync, for example), build on it instead of duplicating it.
- Commit as the user only. Do not add `Co-Authored-By` trailers or other AI
  attribution to commits or PR text in this repo.
- Do not push or open a PR until the user asks you to.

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
  an approving review (`CODEOWNERS` covers `.github/`). See the Git section
  above.

## Keeping `schema/catalog.json` in sync with Arctic-shell

The validator rejects any widget kind, variant, toggle, or field not listed in
`schema/catalog.json`. Whenever a widget or option is added or changed in
`Arctic-shell/modules/background/Placement.js` (or `Blueprint.js`):

1. If you added/changed per-kind fields parsed in `Placement.read` (beyond
   `id`, `kind`, `x`, `y`, `scale`, `opacity`, `variant`, and `toggles`),
   mirror them in `FIELDS` inside `tools/sync_catalog.py`.
2. Regenerate the catalog from an up-to-date checkout of Arctic-shell `main`
   (it has both `Placement.js` and `Blueprint.js`), wherever it lives on your
   machine:
   ```sh
   python3 tools/sync_catalog.py /path/to/Arctic-shell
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
  wallpaper storage, preview lightbox, share/error modals) is merged into
  Arctic-shell `main`.
- Next: Phase 5 (`arctic blueprint submit` PR automation in `arctic-cli`).

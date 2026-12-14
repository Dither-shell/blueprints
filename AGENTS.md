# Arctic Blueprints repo

Data repo for shareable Arctic desktop looks. The plan, the user's
decisions, the security model and the status live in the shell repo:
`../worktrees/arctic-blueprints/docs/blueprints.md` (branch
`feat/blueprints` of `Dither-shell/Arctic-shell`). Read it first.

## Rules

- Blueprints are data only: JSON, raster images, video. Never accept code,
  fonts, archives, symlinks or anything outside `blueprints/<id>/`.
- The validator in CI is the gate: strict schema (unknown keys are errors),
  magic-byte file checks, size caps, image re-encode, ffprobe for video,
  privacy scan, lint, headless render. Every failure must explain itself in
  the PR.
- Signing: option B. CI signs `index.json` with an ed25519 key stored as an
  Actions secret, available only to the merge job on `main`, never to PR
  jobs. The public key ships inside Arctic.
- Authors come from the PR's GitHub account, filled in by CI.
- Branch protection: merges need a passing validator and the owner's
  approval. CODEOWNERS covers `.github/`.

## Status

- Local only (do NOT push or create `Dither-shell/blueprints` on GitHub until
  the user asks).
- Phase 2 complete locally: `docs/spec.md`, `schema/catalog.json`,
  `tools/validate.py` (+ 41 unit tests), `tools/build_index.py`,
  `tools/credit.py`, `tools/sync_catalog.py`, `.github/workflows/`
  (`validate.yml`, `comment.yml`, `publish.yml`), `.github/CODEOWNERS`, and
  the first test blueprint `blueprints/soule/`.
- Next: Phase 3 in `worktrees/arctic-blueprints` (shell Blueprints page,
  export/import, animated dither confirmation modal, error modals).

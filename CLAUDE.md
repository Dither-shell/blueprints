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

- Created locally (2026-12-14) with this README only. No GitHub remote yet:
  ask the user before creating `Dither-shell/blueprints` (public).
- Next: `docs/spec.md`, the validator, CI workflows, index builder/signer,
  and the first blueprint (the user's Soule desktop).

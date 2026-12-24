# Money Coach: rules for AI coding assistants

## Git: confirm every commit and every push (owner's rule, 2026-12-23)
- **Never run `git commit` without the owner's explicit yes for that commit.** Before asking, show the files to be committed (or their count and what is excluded) and the commit message.
- **Never run `git push` without a separate, explicit yes for that push.** Before asking, name the remote, the branch and the commits that would be pushed.
- A yes covers only the one commit or push it was given for. An earlier yes, a step in `docs/BUILD_PLAN.md`, or an instruction such as "start Stage 0" is **not** permission to commit or push.

## Git: branch flow (owner's choice, 2026-12-23)
Repository: https://github.com/velvj/money-coach-ai (public).

| Branch | Purpose | Created from | Merges into |
|---|---|---|---|
| `main` | Production: released code only; Phase 2 deploys only from here | — | — |
| `dev` | Development: finished features come together here | `main` | `main`, at the end of each milestone |
| `feature/<brick>-<name>` | One branch per brick of `docs/BUILD_PLAN.md`, e.g. `feature/1.1-schema`, `feature/1.4-auth` | `dev` | `dev` |

- **Feature → `dev`:** through a pull request with CI green, squash-merged (one clean commit per feature).
- **`dev` → `main`:** through a pull request at the end of a milestone, then a tag: `v0.1` (M1) … `v1.0` (M5).
- **Never** commit straight to `main` or `dev` (the only exception: the Stage 0 bootstrap commits made on `main` before `dev` existed), and never force-push them (branch protection on GitHub enforces this).
- Start each brick by updating `dev` and creating its feature branch from it. Delete the feature branch after it is merged.
- The confirm rule above still applies to every commit, push, pull request and merge.

# ADR-0009: CI supply-chain security on a public GitHub repo

- Status: Accepted (2026-12-15). Also settles the PRD's open question on repo name and visibility: **`money-coach`, public**
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
CI ran ruff → mypy → pytest → evals → frontend checks → image build, with no dependency, code, secret or image scanning, and actions referenced by mutable tags. Supply-chain attacks on CI are real: on 2026-03-19 attackers force-pushed malicious commits onto most version tags of `aquasecurity/trivy-action` (CVE-2026-33634, [GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). The advisory's fix is to update or pin to a full commit SHA. On 2026-03-22 malicious Trivy images (0.69.5, 0.69.6) were also published to Docker Hub (same advisory, updated).

## Decision drivers
- Industry-standard scanning that interviewers recognise
- ₹0
- No load on the laptop (3 GB Docker limit)
- Recruiters can read the code

## Options considered

### Option A: Private repo, no scanning
| Dimension | Assessment |
|---|---|
| Complexity | Lowest |
| Cost (₹ / hours / RAM) | ₹0 / 0 h / none |
| Scalability | n/a |
| Team familiarity | High |
| Interview value | Low; recruiters can't see the code |
- Good, because nothing is public.
- Bad, because it offers no protection and no portfolio value.

### Option B: Private repo + paid GitHub security add-ons
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | **Paid** (GitHub Secret Protection / Code Security for private repos) / 2 h / none |
| Scalability | Good |
| Team familiarity | Medium |
| Interview value | Medium |
- Good, because the code stays private.
- Bad, because it breaks the ₹0 rule.

### Option C: Public repo + free GitHub security + open-source scanners
| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost (₹ / hours / RAM) | ₹0 / ~2 h / none (runs on GitHub's runners) |
| Scalability | Good |
| Team familiarity | New |
| Interview value | High |
- Good, because code scanning and secret scanning are enabled for public repositories by default ([GitHub docs](https://docs.github.com/en/get-started/learning-about-github/about-github-advanced-security)), and the code is visible to recruiters.
- Bad, because everything committed is public, so the secret hygiene must be right from the first commit.

## Trade-off analysis
Option C is the only ₹0 option that gives real protection and portfolio value. Its one risk (leaking a secret publicly) is covered by `.gitignore` plus push protection.

## Decision
The repo is **`money-coach`, public**, with:
- **Dependabot:** version and security updates for `uv`, `npm`, `github-actions` and `docker`. uv version updates GA 2025-03-13 ([changelog](https://github.blog/changelog/2025-03-13-dependabot-version-updates-now-support-uv-in-general-availability/)); uv security updates 2025-12-16 ([changelog](https://github.blog/changelog/2025-12-16-dependabot-security-updates-now-support-uv/)).
- **CodeQL** default setup (Python, JavaScript/TypeScript, Actions).
- **Secret scanning with push protection**, so a commit containing a key is blocked before it reaches GitHub.
- **pip-audit** 2.10.1 (PyPA) and **`npm audit --omit=dev`** in CI.
- **Trivy** image scan of the built image. The action is pinned to a full commit SHA, and the Trivy version or image is pinned to a known-good release by digest.
- **Every third-party action pinned to a full 40-character commit SHA**, with the version in a comment. Dependabot keeps the SHAs updated.
- Workflow `permissions:` set to least privilege (read-only by default).
- Before the first commit: `.gitignore` covers `.env`, the key folder (ADR-0008), `data/` and recordings with any real data.

## Consequences
- Easier: vulnerable dependencies and leaked secrets are caught automatically; the security story is recruiter-visible.
- Harder: Dependabot pull requests need reviewing; pinned SHAs are less readable (comments fix this).
- Neutral: CI time grows by a few minutes on GitHub's runners.
- Revisit when: the repo must become private (then budget for GitHub's paid security add-ons or switch to open-source scanners only).

## Confirmation
- A test commit containing a fake key in the GitHub secret format is blocked by push protection.
- CodeQL and Dependabot alerts appear in the Security tab.
- `grep "uses: .*@[0-9a-f]\{40\}"` matches every third-party action.

## Action items
- [ ] Create `money-coach` (public); enable secret scanning push protection, CodeQL default setup, Dependabot alerts
- [ ] `.github/dependabot.yml` (uv, npm, github-actions, docker)
- [ ] CI jobs: pip-audit, npm audit, Trivy (SHA-pinned), least-privilege permissions
- [ ] `.gitignore` before the first commit

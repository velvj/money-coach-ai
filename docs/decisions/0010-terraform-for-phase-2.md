# ADR-0010: Terraform for Phase 2 infrastructure as code

- Status: Accepted (2026-12-15). Stub: the work happens in Phase 2
- Date: 2026-12-15
- Deciders: project owner

## Context and problem statement
Phase 2 deploys Money Coach to Azure (South India region): Container Apps, Static Web Apps, PostgreSQL Flexible Server and so on, plus Cloudflare. It should be created and destroyed with one command, so the $50 credit is spent only during demos. An infrastructure-as-code tool must be chosen, and choosing now keeps Phase 1 decisions (container images, secrets, key mounting) compatible.

## Decision drivers
- Industry adoption and interview value
- Works with Azure and Cloudflare
- ₹0 tooling
- Skills that transfer to other clouds

## Options considered

### Option A: Bicep
| Dimension | Assessment |
|---|---|
| Complexity | Low for Azure |
| Cost (₹ / hours / RAM) | ₹0 / similar / none |
| Scalability | Azure only |
| Team familiarity | New |
| Interview value | Medium (Azure shops) |
- Good, because it is Microsoft's native Azure language with no state file to manage.
- Bad, because it is Azure-only (Cloudflare would need another tool), and it is not listed in the Stack Overflow 2025 survey.

### Option B: Terraform (`azurerm` + `cloudflare` providers)
| Dimension | Assessment |
|---|---|
| Complexity | Medium (state file, providers) |
| Cost (₹ / hours / RAM) | ₹0 / similar / none (runs on the laptop or in CI) |
| Scalability | Multi-cloud, one tool for Azure + Cloudflare |
| Team familiarity | New |
| Interview value | High |
- Good, because it is used by 17.8% of all respondents in the Stack Overflow 2025 survey ([technology](https://survey.stackoverflow.co/2025/technology)), Azure infrastructure postings in India commonly name it, and one tool covers both Azure and Cloudflare.
- Bad, because:
  - The licence is the Business Source License 1.1 from version 1.6.0, announced on 2023-08-10. It is source-available, not open source, but free for managing your own infrastructure.
  - HashiCorp is now owned by IBM (acquisition completed 2025-02-27).

### Option C: OpenTofu
| Dimension | Assessment |
|---|---|
| Complexity | Same as Terraform (compatible fork) |
| Cost (₹ / hours / RAM) | ₹0 / similar / none |
| Scalability | Same |
| Team familiarity | New |
| Interview value | Medium–High |
- Good, because it is open source (MPL 2.0), began under the Linux Foundation in Sept 2023, and has been a CNCF Sandbox project since April 2025.
- Bad, because job postings still mostly say "Terraform".

## Trade-off analysis
Terraform matches what postings ask for and covers Azure and Cloudflare in one tool. Writing plain HCL without HashiCorp-only features keeps the code runnable on OpenTofu, which removes most of the licence risk.

## Decision
We will use **Terraform** with the `azurerm` and `cloudflare` providers for Phase 2. The code stays OpenTofu-compatible (no HashiCorp-only features). The state is local first; remote state in Azure Storage is decided in Phase 2. Versions are chosen from the registries when Phase 2 starts (not pinned now, to avoid stale numbers).

## Consequences
- Easier: one command to create and one to destroy the demo environment; the same skill applies on AWS or GCP.
- Harder: state-file handling (never commit it; it can contain secrets).
- Neutral: `terraform plan` can run in CI with read-only credentials in Phase 2.
- Revisit when: licence terms change again, or the target is Azure-only and Bicep becomes simpler.

## Confirmation
Phase 2: `terraform apply` creates the environment and `terraform destroy` removes it with no leftover billable resources (checked in Azure Cost Management).

## Action items
- [ ] Phase 2: `infra/` folder with `azurerm` + `cloudflare` providers
- [ ] Add `*.tfstate*` and `.terraform/` to `.gitignore` now, before the first commit

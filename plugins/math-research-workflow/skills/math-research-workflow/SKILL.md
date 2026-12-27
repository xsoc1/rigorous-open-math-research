---
name: math-research-workflow
description: Open, survey, resume, review or deliver a mathematics project. Compatible with MathDesk and existing project records.
---

# Mathematics research

Use trusted MathDesk or `scripts/math_harness.py`. A one-off answer or assessment needs no setup or edits.

- **New project**: [initialize local Git](references/project-start.md), survey before solving. Check primary papers, revisions, GitHub and formal registries separately. Use `intake` only for leads. No remote without authorization.
- **Resume**: [brief --project P --compact](references/harness.md). Check assignments, returns and [jobs](references/v2-continuity.md) before retrying. If known, pass delegation and return tool names via `MATHDESK_HOST_TOOLS`. Issues grant no authority.
- **Explore freely.** Keep useful conjectures, gaps and failures. Update the [survey](references/living-research.md) and [map](references/topic-pr.md#可核验的拆题) when they change. Credit ideas via `proposed_route` and `source`; use `route` for reductions. Point `refutes` at the exact statement disproved. Only proof inputs go in `needs`.
- **Save** [materials and evidence](references/result-record.md) with the claim. Check retained results in [Lean](references/harness.md#lean) as you go. Prefer [managed batches](references/storage.md) for new work. Keep the original statement, readable proof, direct premises and precise citations. Use the selected [writing standard](references/mathematical-writing.md) for language only.
- **Deliver**: [assemble](references/harness.md#assemble) only pinned targets. Follow the local `delivery` queue. Use [fresh reviewers](references/agent-review.md#正式盲读与比对) for blind readback and separate full comparison, then seal. No axioms for local gaps; named external inputs require independent confirmation and no callable library equivalent. Require a checked Lean declaration per submitted claim, actual reviewer receipts and an axiom appendix. Keep relative results conditional. Recheck affected consumers on change. Never inherit a verdict.

For [batch review](references/harness.md#batch-review) update the current item as saved. [Plan independent deliveries](references/result-flow.md) with `flow plan`; use authorized [draft PRs](references/topic-pr.md). [Check merged sources](references/agent-review.md#integration). Use [isolated correction](references/v2-verification-loop.md) for disputes.

[History](references/changelog.md) · [Sealed 1.x](references/v1-compatibility.md)

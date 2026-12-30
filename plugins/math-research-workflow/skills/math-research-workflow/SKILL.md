---
name: math-research-workflow
description: Open, survey, resume, review or deliver a mathematics project. Compatible with MathDesk and existing project records.
---

# Mathematics research

Use trusted MathDesk or `scripts/math_harness.py`. A one-off answer or assessment needs no setup or edits.

- **New project**: [initialize local Git](references/project-start.md), survey before solving. Check primary papers, revisions, GitHub and formal registries separately. Use `intake` only for leads. No remote without authorization.
- **Resume**: [brief --project P --compact](references/harness.md). Check assignments, returns and [jobs](references/v2-continuity.md) before retrying. If known, pass delegation and return tool names via `MATHDESK_HOST_TOOLS`. Issues grant no authority.
- **Explore freely.** Keep useful conjectures, gaps and failures. Update the [survey](references/living-research.md) and [map](references/topic-pr.md#可核验的拆题) when they change. Credit ideas via `proposed_route` and `source`; use `route` for reductions. Use `links: [{"type":"refutes","id":"T"}]` for counterexamples, `needs` for direct premises.
- **Write** the statement, proof, direct premises and citations using the selected [style](references/mathematical-writing.md). Add [verification.md](references/result-record.md#verification-note) beside `proof.md`: status, scope and Lean build. Lean is optional. Share only `.lean` sources and disclose whether you compiled them.
- **Deliver**: fill the row from `mathdesk result P --template ID` (add `--question Q1` to link a question), then `mathdesk result P --bind ID --input FILE`. Accept the author's note. No whole-manuscript coverage checks or mandatory independent review. Keep gaps explicit. For optional [Lean](references/harness.md#lean) checks, never assume a local gap as an axiom. Revisit [selected claims](references/agent-review.md) on request.

For [batch review](references/harness.md#batch-review) update the current item as saved. [Plan individual or joint deliveries](references/result-flow.md) with `flow plan`; use authorized [draft PRs](references/topic-pr.md). [Check merged sources](references/agent-review.md#integration). Use [isolated correction](references/v2-verification-loop.md) for disputes.

[History](references/changelog.md) · [Sealed 1.x](references/v1-compatibility.md)

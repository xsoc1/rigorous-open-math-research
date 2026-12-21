---
name: lean-verify
description: Develop Lean 4 proofs, check exact statements and transitive axioms, and prepare reviewed mathematical submissions with complete Lean coverage.
---

# Lean verification

During research use [proof development](references/v2-development.md) for
library search, interface probes, trial/save and durable jobs. Test small
lemmas directly. Warm compiler sessions are fine. No submission paperwork.
For each retained result pin all main statements first. Reuse checked modules;
after each lemma return to its consumer. Check the whole target list with
`lean_develop.py verify` or the workflow's `lean` command. Switch only for a
specific blocker. Isolate the missing lemma; failed automation alone is
not an obstruction. Reuse verified inputs, not assumptions about them.

For a result, write the intended Lean type from the original problem before
checking the [exact declaration](references/v2-verification.md). Inspect
binders, definitions, universes, dependencies and current evidence. A build
or scan cannot replace a proof. An implication proves only the implication.
For registry hits, compare the pinned source: a challenge stub, an older
bound or a different proof may share the title. Timeouts and open leaves
remain unresolved. Preserve failed runs.

**Before submitting mathematics**, follow [submission](references/v2-submission.md).
Map all assertions with `prepare`; use the workflow’s `delivery` for registered drafts.
Supplement separately. Review the whole. Prefer library proofs.
Only an independently confirmed external result with no callable library
equivalent may be a named axiom. Never axiomatize our work or a missing bridge.

Have a fresh subagent read back actual types and definitions blind. A different
fresh reviewer must check the intended mathematics, every cited premise and
library search, and coverage of the complete material. No inherited author
context or self-approval. Missing evidence or review leaves a draft.

Stage shareable definitions in `review/definitions.txt` and original excerpts in
`review/references.md`. Only definitions go to blind reading.
Seal only reviewed bytes (`--desk` includes reports). Keep each root’s axiom closure; cite each
external premise at its original version and locator. Use the generated
appendix. Separate strict, relative and partial coverage; builds are not reviews.
For registered results set `catalog` in the plan to bind reused premises and
return feedback. Recheck changes; keep review and publication separate.

[Release history](references/changelog.md).

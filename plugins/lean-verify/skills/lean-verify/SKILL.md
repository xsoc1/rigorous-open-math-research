---
name: lean-verify
description: Develop Lean 4 proofs, check exact statements and transitive axioms, and document exactly what was checked.
---

# Lean verification

During research use [proof development](references/v2-development.md) for
library search and interface probes. Use `develop check` for diagnostics
with prepared imports, `trial` and `save` for guarded edits. Warm compiler sessions are fine. No submission paperwork.
Pin all main statements first. Return lemmas to their consumers. For
`assemble` candidates check the actual root and every premise. Check requested
targets with workflow `lean` (isolated batches) or `lean_develop.py verify`.
Switch only at a concrete blocker, not a failed tactic.

For a result, write the intended Lean type from the original problem before
checking the [exact declaration](references/v2-verification.md). Inspect
binders, definitions, universes, dependencies and current evidence. A build
or scan cannot replace a proof. An implication proves only the implication.
For registry hits, compare the pinned source: a challenge stub, an older
bound or a different proof may share the title. Timeouts and open leaves
remain unresolved. Preserve failed runs.

MathDesk accepts an author's `verification.md`: status, scope and whether
the optional Lean sources compiled. Submit only `.lean` sources, not build
outputs. A successful build does not imply independent review.

For a requested [declaration review](references/v2-submission.md), check
the chosen statements, premises and actual axiom closures. Prefer library
proofs. Only an independently confirmed external result without a callable
equivalent may be a named axiom. Never axiomatize our work or a missing bridge.
Use fresh, separate readers for blind type reconstruction and comparison.
Retain their actual reports for those declarations only.

[Release history](references/changelog.md).

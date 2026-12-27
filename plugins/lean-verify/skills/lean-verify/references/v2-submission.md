# Review selected Lean declarations

Use this optional process only when independent verification is requested.
For MathDesk submissions provide `verification.md` (status, scope and build
outcome) and any `.lean` sources. No build outputs or independent reports
are required. The procedure below attests only to the chosen declarations.

## 1. Check exactly what will be submitted

Use a project directory containing the Lean project, run evidence and a
separate staged draft. Keep review data and the output outside both the
Lean source tree and the draft. Use trusted installed tools, not scripts
from the material under review.

1. Use the original target to write an independent expected type. Give
   each asserted result its own Lean theorem, including separately claimed
   lemmas, counterexamples, implications and finite observations. Cover the
   exact polarity and scope. Put open questions outside the submission;
   don't silently delete them or rename a partial result as a solution.
2. Prefer a proved library declaration, even via a small adapter. Search
   the pinned imports and relevant external libraries for equivalent
   statements. Check signatures and dependencies, not just names. Record
   versions, commands, hits and exclusions. A missing installation, failed
   search or dependency omitted for convenience is not a negative result.
3. Only for an already established **external** result without a callable
   match, state its exact needed consequence as a named Lean axiom. Keep
   the source, precise locator, independently inspectable confirmation
   and search record. Never allow conjectures, local gaps, the target
   itself, circular imports, compiler trust or proof holes. If uncertain,
   prove the step or leave it open.
4. Run [exact verification](v2-verification.md) separately for each theorem
   and each cited axiom, for example from the Lean plugin directory:

```bash
python scripts/verify_lean_project.py --project P/lean --target-file Main.lean \
  --declaration Demo.result --expected-type '…' --output P/runs/result
```

Use a common target module importing the declarations for roots that share
a premise. Keep the same source snapshot and environment. An external axiom
must have its own matching axiom declaration and be its only extra leaf.
Relative proofs still show `exact_root_passed=false`. Never edit a receipt,
change the strict whitelist or treat an exit code alone as evidence.

## 2. Bind the draft to the checks

Use the workflow export or a staged `brief.json` with `goal` and nonempty
`facts`. Each fact has an ID, kind, statement and an optional list of the
**actual transitive** `external_axioms` from its run. For example:

```json
{"goal":"T","facts":[{"id":"T","kind":"proof","statement":"…",
  "external_axioms":["Cited.Bound"]}]}
```

Example `P/plan.json`, with paths relative to P except `brief` inside `stage`:

```json
{
  "stage": "draft", "brief": "evidence/brief.json",
  "author_ids": ["actual-author-session-id"],
  "roots": {"T":"runs/result/run-manifest.json"},
  "citations": {
    "Cited.Bound": {
      "citation":"Author, work, version", "locator":"Theorem 3, p. 12",
      "confirmation":"sources/bound.txt", "search":"sources/lookup.txt",
      "library_result":"no_callable_match", "manifest":"runs/bound/run-manifest.json"
    }
  }
}
```

For strict proofs omit both external fields. For a full MathDesk result,
use the exact claim statement and point `body` to the proof (`"@proof.md"`).
The default locator for a separate proof is `L1`. Inline bodies bind
the staged brief itself at `fact:T.body` (replace T by the fact ID).
For a section or additional proof set `"proofs":{"T":{"proof.md":"§2"}}`
in the plan, with paths inside the stage. Use the same locators in the claim.
The comparison sheet pins each statement and proof selection. Keep the
original confirmation as the claim's `axioms` attachment; the receipt binds
its version. Old receipts without anchors remain historical for new bindings.

Use project-relative paths
for evidence files and fragments (relative to the offline `evidence/` root
in a workflow export). Include all authors and an
optional `definitions` array of relevant formal definition files without
intent or commentary. Stage the shareable proofs, citations and evidence
explicitly. The seal copies only staged files plus the index and receipt;
retain the full runs and bundles for rechecking. Every staged file goes
to the comparison reviewer, including prose and maps.

### Carry definitions into PR review

When a reviewer needs a definition or an earlier statement, put just the
shareable excerpt alongside the staged brief (inside `evidence/` in an offline
export). Keep attribution, version, locator and any required license.

- `review/definitions.txt`: exact formal definitions only. It joins blind
  readback automatically. Keep claims, intended meanings and proof text out.
- `review/references.md`: the comparison statements and cited originals.
  Only comparison and subsequent review receive this file.

Keep this small `review/` folder beside `LEAN.json`, or retain the complete
seal with `material/`. On a new result, `result_record.py --bind` includes these
exact files as sources. A registered byte-identical source works too.
The plan's ordinary out-of-stage `definitions` remain local. If redistribution
is not allowed, provide a source location and arrange review with access.

### Supplement a paper

If a review finds an extra assertion, leave the original sources, target list
and runs intact. Verify just the new statement and its proof in a separate
source tree with the unchanged inputs it imports. Give it its own target ID
and output. For a change to an old statement or its dependencies, recheck
the affected roots instead. Never splice a new entry into a verified list.

Put the complete set of facts and proof locators in the revised draft.
Instead of copying each manifest path into `roots`, supply `batches` in
the plan, for example:

```json
{"batches":["runs/original/development-result.json","runs/addendum/development-result.json"]}
```

Keep both batches inside the evidence project `P`, outside the staged
material. Target IDs must be disjoint, including any explicit `roots`.
Use the original manifests for individually audited external axioms.
A batch is an index, not a grant of approval. Review and seal recheck every
manifest, its original inputs and actual dependencies.

Use `prepare` in place of `readback` to preview the statement-to-proof
map without starting Lean or creating a packet. A registered project gets
additional line hints for possible claims or missing context. Treat these
as questions, not findings. After adding a theorem, send the combined set
through fresh blind reading and full comparison. Only the new seal covers
the revised manuscript.

### Reusing registered results

A conditional theorem can carry a route in its catalogue. The comparison packet
then pins the original goal, assumptions and any proposed example. For a
counterexample it pins the statements being challenged. Check these links
against the exact theorem in the existing comparison, never in blind readback.
Accepting an implication does not supply its assumptions. A counterexample to
one assumption need not refute the goal.

For a registered goal add `"catalog":"project"` to the plan, the research
folder relative to P (`"."` for P itself). Use the claim ID for the brief goal.
Register the proof, exact statement, authors and direct `needs` first; keep the
Lean sources and verification output under P but outside the stage. Do not
add prior results to the new inventory unless submitting them again.

The comparison includes each reused direct premise's bound proof, Lean source,
machine receipt and cited originals, with proof-term use and the imported
module linked to its build. Prior opinions and author intent stay out of
blind readback. Keep a prebuilt module in its sealed run directory under P,
or compile the registered sources together with the consumer. If a module,
proof, receipt or assumption differs, resolve that difference before dispatch.
An import alone or a handwritten summary does not prove use. Other projects
can continue using a standalone plan.

New catalog plans use `review_index: 3`. For each declaration, trace proof
terms through local helpers to the first registered results. Check their
proof anchors and loaded modules in the comparison. A checked empty premise
set is different from an older receipt without per-declaration evidence.
A premise used only by a secondary theorem travels with the paper, not in
the main theorem's direct needs. A transitive dependency already covered
by a registered result is not a second direct use.
Older plans keep their original format and review scope. The blind input keeps the full
verified type. For a statement with marked quantified premises or branches,
`scope_outline` indexes its kernel binders and relation operands. Treat the
outline as navigation: head names omit arguments. Read the whole type.
The reader identifies existential blocks and complete antecedents separately.
A different reviewer must also compare the mathematical objects and scope in
each conclusion. See the [reply format](../../../../manage-math-research-program/skills/manage-math-research-program/references/v2-review.md#scope-checks).

The comparison includes the staged file map and the matching registered
source of indirect modules compiled here. It does not search unrelated
checkouts or copy a local library. Use the index to resolve
staged proof locations against the catalog by digest and locator. Trace
each application from the consuming theorem to the prior declaration.
Compare the loaded module with the output of the indicated build:
`same-build` uses the consumer's compilation of the pinned source;
`sealed-build` uses the prior sealed output. The prior receipt identifies
the original proof, not the consumer's compilation. The index is generated
from the verified run, never from an author's list of calls.

If an older comparison was returned for missing build evidence, pass its
`--input OLD/plan.json` to `delivery --prepare NEW`. Check the new index,
reuse only an exact matching blind readback and request a fresh comparison.
Any changed Lean source requires fresh machine evidence. To split a previously unindexed lemma, prepare a new comparison from the original inputs and verify its premises. Do not edit the old receipt.

For a new checkout, do not copy an old .olean into a new run or widen the
evidence root. Take the exact registered sources for the dependency closure
and the consumer into an ignored local Lean source tree, preserving module
names. Compile that tree as the consumer's project without an old LEAN_PATH.
Keep the original proof locator, expected type and only direct needs. A
passing type check with an unrelated prebuilt import can still fail the
submission check. Keep that failure and use the new build manifest.

## 3. Dispatch two fresh reviewers, then seal

With MathDesk, replace `python scripts/lean_submission.py` by
`mathdesk submission`, omit `--review-tools M` and use `mathdesk reviewer` for
`python M/research_review.py`. Both commands use the trusted distribution,
even if the project contains similarly named files. No approval is automatic.

When revising prose, use a fresh preparation directory. An existing witnessed
blind readback is offered in `matching_readbacks` only when the new blind
packet has the same identity and passes the original reader checks. Pass
the selected bundle explicitly via `--readback`. When an earlier plan is selected,
a byte-identical public definition keeps its original blind input path.
Both copies are checked. Changed definitions get a new blind input.
The new comparison must
still match every manuscript input. Use `mathdesk flow register` with a
`seal --desk` directory's `registration.json` to preview a separate registered
version. It will not replace the earlier draft or grant it the new verdict.

Let `M` be the trusted manage skill's scripts directory containing
`research_review.py`. Run commands with the same P, plan and M throughout:

```bash
python scripts/lean_submission.py --project P --plan plan.json --review-tools M readback
# Use the review tool, not the paper comparison receiver, for the blind reader. Save bundle B1.
python scripts/lean_submission.py --project P --plan plan.json --review-tools M review --readback B1
# Dispatch a different comparison reviewer. For a catalog use this receiver instead of M's:
python scripts/lean_submission.py --project P --plan plan.json --review-tools M receive --bundle B2 --completion-transcript DONE2.json
python scripts/lean_submission.py --project P --plan plan.json --review-tools M seal --readback B1 --review B2 --out NEW
```

For an external host, `mathdesk reviewer --project P inputs --packet PACKET`
returns an attachment prompt, short input IDs, optional output schema and the
receiver. Line totals are taken from frozen bytes. They help locate proof
ranges; they cannot establish that a range proves a claim. If the final
response is malformed, keep it intact and resolve that handoff first.

At **each** native dispatch, use exactly the returned prompt with a new native
`multi_agent_v1__spawn_agent` (`fork_context:false`) or supported collaboration
adapter (`fork_turns:none`). Save the real `tool`, `arguments` and `result`
object, then the unedited native completion result. Use distinct files:

```bash
python M/research_review.py --project P dispatch --packet PACKET --spawn-transcript SPAWN.json
python M/research_review.py --project P receive --bundle BUNDLE --completion-transcript DONE.json
```

The catalog receiver uses the same verified completion and writes a short,
local-only return note for the matching text and proof in `.research-state/`.
An approval for the active packet retires the note, not the original report.
A delayed comparison for another packet stays in the review library with
`historical: true` on its return; it cannot reopen or clear the active note.
Neither an intake
nor a note confers a grade. After a return, fix the specific gap and submit
a fresh version. No extra review step is required.

The first reviewer translates actual declarations without author intent.
The second checks that reading against the original claims, reviews each
external premise and search, and looks for missing claims in the assembled
material. A reviewer cannot be an author. Retain rejections, correct the
affected inputs and request fresh review. Reuse an unchanged blind reading
when only the prose or citation evidence changes. The receiver validates
coordinator-attested tool records, not a service signature.

`check` in place of `seal` (omit `--out`) rechecks without exporting. The
seal rechecks current machine evidence, both approvals and all input bytes.
For a catalog submission, `seal --desk` additionally collects the two accepted
`report.json` files and a local `registration.json` in the new directory.
Inspect the approved material before sharing. Paths in the sheet are relative to
that directory. Copy those reports, the exact receipt, staged brief and the
listed review sources together. Merge the sheet's files and formal scope into
a **new** result record with project-relative paths alongside its original proof,
Lean sources and citations. Run the regular binder and check the actual grade.
Check relative Markdown links at their actual destination. If a reference file
needs its original directory, bind its byte-identical copy there as a source;
do not edit the reviewed text to repair a path. No chat or dispatch transcript
is part of this handoff.

On a registered submission, the local queue tracks preparation separately
from review and mathematical grade. Use MathDesk's `reviewer dispatch` and
`reviewer receive` with actual tool results, then `submission review`,
`submission receive` and `seal --desk`. A capability hint, a queued handoff or
an author batch cannot stand in for a review. Reusing blind readback requires
the same authors, ordered obligations, relative input paths, roles and bytes.
Retain the rejected version and have the revised paper compared independently.

Both return a short status; on failure stop at `BLOCKED`. Deliver only
the new directory: read `README.md` and `LEAN.json` for the
claim map, formal types, checked versions, reviews and premises. The
appendix derives foundations and additional axioms per theorem from the
checked declarations, not the allowlist. Give the original edition/URL in
`citation` and theorem/page in `locator`; preserve confirmation and library
search for independent inspection. Bind the packet and both reports to
the exact claim when using MathDesk. Never infer prose approval from a build.
`LEAN_STRICT` uses only allowed foundations. `LEAN_WITH_EXTERNAL_AXIOMS`
identifies exactly which proofs rely on citations. Neither command writes
canonical state, commits, publishes or authorizes transmission.

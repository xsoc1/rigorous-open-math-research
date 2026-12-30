# Contributing research

**Finish one reviewable change locally, then submit a draft pull request.** A local commit saves a version. Keep one branch and one PR per contribution. Never push research directly to the default branch.

## Before starting

Read the question, the relevant proofs and existing PRs. A small citation fix needs no issue. When work may overlap, use an issue to agree on the statement, owner and deliverable. Explore independent approaches in parallel, but give each shared manuscript or index one integrator at a time.

Use a research proposal issue for shared decisions only. Give the goal, evidence, needed statements and when to revisit. You may first prove a conditional theorem: put unresolved inputs in its hypotheses in both prose and Lean, not in axioms. Compare quantifiers, assumptions, conclusions and downstream uses. Automated evidence checks do not replace mathematical review.

Confirm the target repository, visibility and actual default branch. Start a topic branch such as `codex/ordered-cover` from the current base. Use an authorized fork if necessary. Isolate unrelated or unfinished work in a separate working tree. For an empty remote, the maintainer establishes a minimal baseline first; the first research change still goes through a PR.

With `research/modules.json`, add one `research/results/<ID>/claim.json`, `proof.md` and `verification.md` per result. Use project-relative paths. Submit only the affected `research/survey/` chapter and its `.sync.json`. The integrator regenerates the GitHub edition. Keep legacy manifests in place.

## What to check locally

| Change | What the reviewer needs |
| --- | --- |
| Literature, documentation or tools | Source, change, checks run and whether any mathematical conclusion changes. |
| Route proposal | Goal, idea, joint conditions and a first test. Record decisions by version and credit later uses with `source`. Merging gives no proof grade. |
| Research draft | Full statement, argument so far, first gap and specific question. Keep unresolved work in draft; do not use it as a premise. |
| Mathematical result | Statement, proof location, direct premises, citations and a verification note. Lean is optional. |
| Correction | Original version, counterexample or error location, affected users and scope of rechecking. Suspend disputed reuse and retain earlier evidence. |

Update affected claims and dependencies. Revise the relevant survey sections and generate the GitHub edition from the same source. Commit selected paths. In a clean checkout, verify proofs, citations, appendices and reproduction instructions. Inspect **every outgoing commit**, including files later deleted. Keep private notes, credentials, caches, session transcripts and non-redistributable sources local.

Put the goal, joint conditions and one example or test in the reduction’s `route`. Use `proposed_route` on an `open` note for an idea still to be proved. Link each counterexample to the precise statement it refutes with `refutes`. Only actual proof inputs belong in `needs`.

### Verification note

Put `verification.md` beside `proof.md`. For example:

~~~text
Verification status: Author checked; no independent review
Scope: Main argument and endpoints. Extension to unbounded intervals has not been checked.
Lean build: no source
~~~

Describe the checks and their limits in your own words. Include references or reproduction steps when relevant. Lean is optional. If you supply Lean, register the `.lean` sources and choose `not compiled`, `compiled`, `passed`, `partial` or `failed`. Keep binaries, caches and run directories local.

Add `--question Q1` to `mathdesk result . --template ID` to link an existing question. Route targets, conditions and examples must match the original statements. Sync a missing question first; never turn it into a premise. Check `flow plan` for references and joint submissions.

Use `mathdesk result . --bind ID` to register the new version. It picks up the adjacent note; in older layouts add an entry in `files` with `"role":"note","locator":"Verification note"`. Accept the author's account. No paper-wide formalization or independent review is required. Request a review of selected claims later if needed. Reports have no expiry date; each refers to a particular version.

## Proposing a merge

1. When authorized, push only the topic branch. Match its remote tip to the local candidate. Look for an open PR by source repository, branch and target before opening a draft. Address feedback on the same branch and identify the fixes. Reconcile an uncertain response on GitHub before retrying.
2. Title the PR by what changed. Use the [submission template](.github/pull_request_template.md); omit irrelevant fields. Reference partial progress with e.g. “Related to #12” and leave the problem open. Return the PR link, candidate commit and unresolved items.
3. Mark ready once the record is complete. Check the current base and head. If a question remains, request review of that version and identify the specific issue or evidence needed.
4. Only an authorized maintainer merges after feedback, required checks and reviews are resolved. Reconcile shared records by stable claim and original, never by replacing the entire index or splicing generated pages. Recheck the actual mainline, downstream claims and survey before reuse. Merging does not raise a mathematical review level.

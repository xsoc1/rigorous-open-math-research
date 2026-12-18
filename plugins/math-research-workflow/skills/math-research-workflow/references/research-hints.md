# Research hints by question

Open the section that could change the decision. These are leads, not tasks or evidence. Deliver the supported result before chasing optional leads.

## survey · No match, or news ahead of the paper?

Try problem numbers, Chinese and English aliases, conclusion fragments, notation variants or a failed special case. Search the [math digest](https://xsoc1.github.io/math-frontier-digest/) or [repository](https://github.com/xsoc1/math-frontier-digest) across editions for authors and original links. If the site fails, search the [static index](https://raw.githubusercontent.com/xsoc1/math-frontier-digest/main/stories.js) as text, never execute it. Pin the historical revision for retrospective checks.

Revised result? Compare [arXiv](https://arxiv.org/archive/math) versions and comments, journal errata, author pages, talks and [Zenodo](https://zenodo.org/). Follow citations via [zbMATH](https://zbmath.org/). Locate the actual changed statement and argument.

No paper? Search [GitHub](https://github.com/search?type=repositories) names, descriptions and READMEs by topic, method or conclusion, across new repositories and recent updates to older ones. Trace fixes or refutations from releases, issues and PRs to source at a pinned commit.

Disputed? Follow [MathOverflow](https://mathoverflow.net/), [Lean Zulip](https://leanprover.zulipchat.com/#narrow/channel/579630-Project-announcements), mathlib PRs, other prover communities, author blogs and public discussion to the objection and reply. Registries may cover only an older bound; see lean.

Only news? Use societies, institutes, conferences and team announcements such as CMS, IAS, Axiom Math, OpenAI, Anthropic and Google DeepMind, or [Hexagon](https://hexagonmath.org/), [AI Proof Watch](https://aiproofwatch.com/) and [AI Proved What?](https://aiprovedwhat.com/) to locate originals. Reposts can share a single source. Cite the version and passage read; a miss does not establish novelty.

## reuse · Does the old result transfer?

Search replacements, failed routes, local assets and cross-project catalogs by conclusion and key hypothesis, not just title. Read the original proof and current revision. Compare objects, quantifier order, normalization and dependencies. A similar name may signal only an analogy.

A pointwise constant need not be uniform. Isolate that bridge and check earlier counterexamples before importing the claim. Discovery is not acceptance.

## proof · Which step really is immediate?

Isolate a suspect implication. Try boundaries, equality, low dimension or exchanging roles. Positive semidefiniteness alone does not give strict positivity: does the constrained subspace contain a nonzero kernel vector?

Not finding a counterexample is not a proof. A counterexample to a step need not refute the target itself.

## compute · What separates the computation from a proof?

Compare the strict margin to a rigorous error bound. A small residual need not imply a root; a grid can miss an endpoint. Could rational elimination, interval enclosures or a replayable certificate cover the missing region?

Keep replay inputs, command and domain. Locate the bridge from discrete output to the theorem, such as existence, uniqueness or indexing of roots.

## correct · Why do two accounts conflict?

Compare originals to the first divergence in definition, assumption, version or dependency. Trace downstream uses. Suspend affected citations while preserving valid parts and the first rejection reason.

Cross-link the replacement and old version. Recheck affected deductions. Changed text cannot inherit sign-off; restoration needs independent review of the new version.

## lean · What did the machine establish?

Prioritize reused premises. Check retained results in Lean now against the original type and inspect axioms. Save blocked targets, reason and revisit condition. Continue independent or explicitly conditional exploration.

Use [Formal Conjectures](https://github.com/google-deepmind/formal-conjectures), [Palomar](https://palomar-registry.org/) and the project to locate targets and revisions. Compare definitions, full elaborated types, proof bodies, build receipts and #print axioms. Distinguish a placeholder, a special case, a different proof and the claimed route.

Prefer callable library theorems. Only independently confirmed external citations without callable equivalents qualify as named external axioms, never local gaps. Match every submitted claim to its theorem. Require independent blind type readback and checks of sources, library searches and coverage.

## resume · Should an interrupted task run again?

Reconcile the original request ID against job records, working tree, artifacts and receipts. Silence is not failure. Check the original before redispatch; unrelated work can continue.

If an artifact exists but verification is missing, resume at verification instead of deriving it again. Check which version any receipt covers.

## handoff · What does the next reader need?

As you save useful material, merge by path in `state/materials.json`. Example:
`{"schema":"mathdesk/materials-v1","items":[{"path":"literature/survey.md","claims":["Q1"],"group":"文献","title":"Boundary conditions","usage":"Section 2 covers regular endpoints only."}]}`.
Add IDs, not duplicate paths. Use 文献 (sources), 工具卡 (tools), 复核 (checks), 计算 (code), 实验数据 (data), 笔记 (notes), 手稿 (drafts) or 历史与实验 (trials, superseded or blocked work). Keep reading links out of proof dependencies.

Put the conditional result, source locator and extent of verification where readers start. Separate author claims, mathematical proof, compilation and independent review. Refresh the overview on changed conclusions and the map on changed dependencies.

If unresolved, leave the disagreement and one discriminating action, e.g. “The source gives only semidefiniteness; intersect the constraint space with the kernel.” Stop when resolved.

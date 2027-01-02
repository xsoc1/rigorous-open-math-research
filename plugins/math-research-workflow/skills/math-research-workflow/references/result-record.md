# One result, one reading record

Link useful material [as you work](#reading-links). Start with one row:

~~~sh
mathdesk result P --template even-square
# Save the filled row as UTF-8 JSON outside the project index.
mathdesk result P --bind even-square --input row.json
~~~

The template is a single object in both layouts. With `research/modules.json`, registration writes `research/results/even-square/claim.json`. Otherwise it appends to `state/claims.json`. Edit the proof and verification paths to match your files. Use `--input -` for standard input. A rejected row creates no claim. Never wrap it in `schema` or `claims`.

Add `--question Q1` to `--template even-square` for an existing question. The command fills `"links":[{"type":"question","id":"Q1"}]` without adding a premise.

<a id="markdown"></a>
## Write a result without JSON escaping

Start from a saved `proof.md` in the result folder. For a reduction, select the question, open conditions and proved inputs separately. Each `--condition` and `--need` may be repeated. Omit them for an unconditional result.

~~~sh
mathdesk result P --template Bound --markdown --question Q1 --condition Limit --need Estimate
mathdesk result P --draft Bound --input form.md
mathdesk result P --bind Bound --input form.md
~~~

Save the first command's output as UTF-8 `form.md` outside the project index. Keep the generated ID and check the title and source paths. Write ordinary Markdown and LaTeX, e.g. `$x\ge 0$`. The Chinese labels have these meanings:

- `@@陈述`: full statement. `@@检验`: one test of the proposed reduction, only if you gave conditions.
- `核验状态` and `Lean 编译`: choose the actual review and build outcomes. `@@范围`: one line saying what was checked. Add `@@依据` for citations and details. When attaching an existing note, do not request a second one.
- `Lean 源码`: one line per source, project-relative path with an optional `| Namespace.lemma`. A single file in the adjacent `verification/` directory is offered for confirmation. List every intended file; never treat “compiled” as “passed”.
- `反例针对：Q` declares a counterexample to Q. `修订：T` identifies the earlier result T. Put either optional field above `@@陈述`. Use `相关结果：A、B` for reading links. Changing their order does not change the registration. Do not use these fields to name premises.
- `随稿数据`: repeat for each supporting file, e.g. `随稿数据：verification/rows.tsv | rows 2–40`. Here `verification/` is relative to the paper. Other paths are project-relative. A link does not attach a file. A table bound to an actual proof premise travels with the premise. Do not list a file for unrelated background reading.
- `@@综述`: optional body of one new section in a modular project with a living survey. The title, claim link, section path and sync record are generated. Use the normal `research` command for edits to existing sections.

`--draft` saves the selected originals and their context under `.research-state/result-drafts/`. Inspect line hints and attach any missing data. The `draft` path in the reply is project-relative. Pass that file to `--bind` to select this revision. Reusing the original form or stdin checks the latest local preview for that ID, including any survey section. To select an earlier preview, pass its saved file. If the question, condition, premise or files changed, compare them, edit the working copy and preview again. Recheck older drafts that lack this context. Once registered, revise under a new ID linked by `corrects`.

If a long session is only filling the form, the author can pass the finished manuscript and prefilled form to a fresh context. Preserve the proof scope and the actual build outcome. This is not independent review.

A short title
should let a reader predict what is true. Prefer “光滑对称单阱也能使 λ₃/λ₂ 大于 9/4”
to “反例 3” or “单阱问题”. Aim for 15–30 Chinese characters where natural.
Keep decisive qualifiers; put full quantifiers and definitions in `text`.
Use inline $…$ or display $$…$$. The proof belongs in the linked paper.

Use `purpose` for the reader's question "What does this step establish?".
For a table or certificate identify the target, inputs and units,
how to read the rows, and the inference they justify. Name the step
still needed to reach the parent result. For example: “两端函数值异号说明
区间中有根；要确定它是第几个特征值，还要数零点。” This optional reading
note is not a premise, proof or part of the Lean seal. Keep the entire
mathematical assertion in `text`. Code, successful compilation and a
reviewed theorem covering the claim are three different states.

Example for a modular project:

```json
{
  "id": "even-square",
  "kind": "lemma",
  "title": "偶整数的平方必为四的倍数",
  "text": "对任意整数 $n$, 若 $2 \\mid n$, 则 $4 \\mid n^2$.",
  "needs": [],
  "files": [
    {"role":"proof","path":"research/results/even-square/proof.md","locator":"L7"},
    {"role":"note","path":"research/results/even-square/verification.md","locator":"核验说明"}
  ]
}
```

Use a project-relative path and a real line or section (e.g. `§2`).
Keep original source and review locations in `files` as `source` and
`review`. Open questions and methods may have only a `note` or `source`;
describe the obstacle in `gap`. No invented proof or review status.
Use `"needs":["Lemma"]` for direct proof inputs. Reverse references are automatic.
Use `"links":[{"type":"refutes","id":"T"}]` to identify the exact statement contradicted. Neither `dependencies` nor a top-level `refutes` records an edge.
Other link types are `question`, `source`, `related`, `specializes`, `generalizes`,
`corrects` and `part` (uses a local step). None makes a premise.
Save a [route](topic-pr.md#可核验的拆题) or the exact target of a counterexample
on its own record. Reverse links come from the current catalogue. A proposed
route uses `proposed_route` on an `open` note instead of a proved result. The [CLI](harness.md#map)
can add missing links during the usual handoff.

If the unbound record is already **in** the project, omit `--input`. From the workflow plugin root run:

```text
python scripts/result_record.py PROJECT --bind even-square
```

Use `lemma`, `result`, `counterexample` or `method` for a proof. On an unbound row, `--bind`
normalizes `theorem` to `result`. Only a sole `research/results/ID/proof.md` defaults to
`L1`. Give an explicit locator for an excerpt. Use `links[].type`, not `rel`, and key
`research.sources` by source ID. Correct any field error before binding. A CLI-only “Bound draft” with no note is not a submitted result. For new deliverables, prefer `--input` so a missing note stops the write. Use `link` for separate reading material.

This binds the new record, anchor, files and direct premise versions.
Keep the old version and issue a fresh ID linked by `corrects` when
mathematics or evidence changes. Never delete a binding to re-sign changed
work. A title edit is harmless. Mark withdrawn work `kind: withdrawn`;
readers of dependent results must recheck it. A binding detects drift;
it does not authorize a submission.

## Verification note

When there is no note yet, `--bind ID --input FILE` can create `verification.md` beside a single `proof.md`. Include this input-only field on the result row, or use the equivalent form in Desk:

~~~json
"write_note": {"status":"Author checked, not independently reviewed","scope":"Only the endpoint estimates","build":"none","details":"See the cited lemma, p. 3."}
~~~

Choose exactly one build value: `none`, `unbuilt`, `compiled`, `passed`, `partial` or `failed`. Use `details` for references and build instructions. If a note already exists, omit `write_note` and attach the original. No result or independent review is inferred from a compiler log.

The only verification document required for a new submission is `verification.md`.
Keep the statement, proof and direct premises in their usual record. For example:

~~~text
核验状态：作者自查，未外部复核
核验范围：已检查递推式。两个参数例尚未复算。
Lean 编译：未编译
~~~

Use the three fields once each. Write the status and scope in your own words.
For the last line, use 无源码, 未编译, 已编译, 编译通过, 部分通过 or 编译失败.
Without Lean, write 无源码. The English fields are `Verification status:`, `Scope:`
and `Lean build:` (no source, not compiled, compiled, passed, partial, failed).
References, assumptions, limitations and instructions can follow in Markdown.

Bind a new record with `mathdesk result P --bind ID`. With one `proof.md`,
the command includes its adjacent `verification.md` or `核验说明.md`. For a
different path add a file with `"role":"note","locator":"Verification note"`. List each optional
`.lean` source as `lean`; keep build products, logs and machine runs local.
No targets, compiler receipts, whole-manuscript checks or independent reports
are required for a note. Use `mathdesk result P --evidence ID` to read
`verification`. `reported` records the author's account, never a machine
attestation. Later reviews concern a selected claim and version.

## Review appendix

The following evidence layers are optional. They describe existing independent
records and additional checks, not requirements for submitting a new proof.

For retained claims, collect evidence where it arises. No new ledger or
check on scratch work. Never set a grade in the claim.

1. **At first use** record the [original](living-research.md) in the normal
   `research` update: title, `version`, precise `locator` (theorem/page),
   `url` or local `path`, and `impact` (step justified and limits). Include
   the actual claim ID in `claims` and `depends` with `status: used`. Bind a
   local original as `source`. Use `disputed` for a contested premise. Reading
   links and a bibliography alone are not reviewed citations.
2. **For independent prose review**, prepare a new draft ID, list the
   writers' `author_ids` and run `python scripts/result_record.py PROJECT
   --review-input ID`. Give a fresh reader this JSON and the frozen originals,
   not earlier verdicts. It supplies `schema: mathdesk/natural-review-v1`,
   `claim`, `statement`, `proofs` (path → digest), `inputs` with locations
   and `references` keyed by the source IDs already registered for this claim.
   The reader retains these fields and adds `reviewer` (independent identity),
   `verdict`, `coverage` (`full` or `partial`), `reason` describing checked
   steps and limits, and `citations`: one `{title,locator,url,usage}` per
   new original actually checked, including edition in title. For a source
   already listed, return its key instead, e.g. `"citations":["paper"]`.
   Full review must address every registered direct source; mark partial
   if any remains unchecked.
   Use `[]` only if none. Writer identities are required for new prose passes.
   Bind the returned JSON as `review`. Preserve returns. The record detects
   drift; it is not authentication or a substitute for isolated review.
3. **As Lean runs**, keep the matched targets and their actual closures.
   At seal use the [formal record](#attach-only-existing-sealed-evidence) and both independent
   reports. The appendix maps each root to its foundations and cited premises.
   Missing evidence means unknown, not an empty closure.
4. **At delivery** `--bind ID` reports the level. Read the full appendix
   with `python scripts/result_record.py PROJECT --evidence ID` (`"*"` for
   all visible results). Fix missing originals before delivery. A changed
   proof, report or premise needs rechecking; do not relabel an old version.

**未外部复核** includes author checks and local builds. **已自然语言复核**
requires independent approval of the current statement and entire proof.
**已 Lean 复核** requires full matching sealed coverage plus blind readback
and independent comparison. Show relative premises even at this level.
Keep partial checks visible only for their stated scope. Display both forms
of review when present. Derive the appendix on demand, never retype it.

## Reading links

Save the researcher's reason to read a file, **not** a second copy.
Use the question ID while the problem is open. When a result uses the
same material, add its ID too. Keep referenced map IDs (including Q1)
when first moving to a claims list. Never infer links from a directory,
similar titles, a handoff ID or a shared author.

For example, a finite scan helps compare candidates but cannot prove optimality:

```json
{"materials":[
  {"path":"experiments/grid.csv","claims":["Q1"],"group":"实验数据",
   "title":"有限网格上的最小谱隙","usage":"只比较表内参数. 无法排除网格外的更小值."}
]}
```

- **During work:** include this `materials` field in the normal CLI
  `record` input. To add links without making a handoff, send just this
  object to `python scripts/math_harness.py link --project PROJECT` via
  stdin or `--input FILE`. Use the existing visible IDs, not aliases.
- **New result:** put `materials` on the unbound claim alongside `files`,
  omitting `claims` inside each item. The usual `--bind` takes the ID from
  the claim and moves these links out of the draft. For an existing
  entry a path alone suffices, e.g. `"materials":[{"path":"experiments/grid.csv"}]`.
  For a bound claim use `link`, never rebind just to add reading.
- **Private reading:** link files in `research/work/local/` or ignored by Git through
  `link` or `record`. They are indexed in `.research-state/materials.json`, never in
  the shared claim. Tickets with local inputs and their continuation stay local.
  Link a separate public copy to share it.
- **Files only:** merge shared material into `state/materials.json`, shaped as
  `{"schema":"mathdesk/materials-v1","items":[...]}`. Use the same items
  with explicit `claims`. One row per project-relative path with forward
  slashes. Union the IDs. Preserve unrelated rows. Reconcile conflicting
  titles or limits with the actual source; the CLI will not overwrite them.

Choose 文献 (sources), 工具卡 (reusable tools), 复核 (review notes), 计算
(code), 实验数据 (data), 笔记 (notes), 手稿 (manuscripts), or 历史与实验
(history and trials). Use a descriptive title (≤180 characters) and
`usage` (≤500) with locator, relevance and the important limit. Prefer
the active original. For useful failures, name the obstruction. Quarantined,
withdrawn and superseded items are history only; check current gates
before reuse. Skip caches, repeated snapshots, agent prompts and raw Lean.
If no concrete relation is known, leave the file unlinked.

Only `files` binds proof, sources required for the argument and actual
verification records. Reading links do not affect `needs`, versions,
review, Lean coverage or the exported proof packet. Check the link in
both directions at handoff. Do not start a log for every edit.

## Attach only existing sealed evidence

For a checked result add the matching proof text and evidence to a **new**
record. Include `lean` (exact file), `build` (sealed LEAN.json),
`readback` and `review` (the approved reports under their packet-and-reviewer
directories), and `axioms` for external inputs. Match the precise root and
actual statement, not merely an adjacent theorem in the same file. Supply
`formal` before binding. Example for a local calculation:

```json
{"root":"D12table","declaration":"BVE.Gap.certificate","coverage":"partial",
 "scope":"仅六次整数外包和有理比较. 实传输、射击根和谱编号仍由解析证明给出.",
 "assumptions":{}}
```

New bindings match `full` against the reviewed root's exact statement and
all `proof_files` and `proof_locators`. Match the staged `body` (`L1` for a
standalone file or `fact:T.body` for inline fact T) or plan's explicit anchors.
Bind the originals of direct proof premises before their consumers. For each external premise attach the checked confirmation as
`axioms`. Old sealed packets without these anchors cannot be reattached to
certify new full results. Local build JSON must identify the exact declaration
and `source_sha256` for its author-only closure to be shown.

Use `full` only for the exact covered assertion. For relative results map
each qualified external axiom to its mathematical assumption in plain
language in `assumptions`. A reviewer must compare the words with the
formal type. The desk checks bound versions, root, closure, reports and
scope, not mathematical equivalence. An unsealed Lean file is pending;
without formal evidence the result is unformalized. Do not copy status
strings. Only the Lean plugin's seal and independent checks govern formal
submissions. Keep the generated reading record outside the sealed packet.

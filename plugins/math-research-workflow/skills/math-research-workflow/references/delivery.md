# Hand research to a reader

Apply [math-writing](mathematical-writing.md) to mathematical text.
Use the requested format. For a short update give the change, exact gap and
a direct proof link. Don't build a packet for routine work.

For long projects include the [current survey](living-research.md) with notation
and cited sources. For Git, [check the generated edition and selected paths](living-research.md#github)
from a clean copy before authorized publication. Resolve stale sections against the original proofs or label
what remains open. The survey is a reading companion, not a substitute for
the exact proof packet. New implications need their own verification.

For a substantial handoff, write for someone without the chat. Lead with the
original target, strongest result and key idea. If open, give the exact missing
implication, what each serious approach achieved or ruled out, and a question
where human judgment matters. Never substitute an easier target. Keep useful
results even off the main route. Keep scheduling separate from truth.

For each result give a short title that predicts the conclusion, then the
full statement (objects, quantifiers, hypotheses, conclusion). Keep the
proof and its exact location separate. Distinguish premises from context.
On projects using MathDesk, update the [result record](result-record.md)
and check the [reading links](result-record.md#reading-links) saved during research.
Use the same statement in all views; keep IDs, prompts,
Lean source and receipts out of reading prose. Say exactly which step is
checked, under which external assumptions and what remains analytical.

Select just the relevant statements, proofs, dependency edges and evidence.
Follow project IDs and current correction gates. For Blueprint, use the active
manage gateway's snapshot and math-frontier views; inspect actual sources.
Carry source versions, locators and replays in the evidence, not run chatter
in the prose. No canonical writes. Never promote disputed material.

For one result, this is the entire UTF-8 `brief.json` format:

```json
{"title":"…","goal":"Q1","result":"…","idea":"…","facts":[
  {"id":"Q1","label":"…","kind":"proof","statement":"@claim.tex","body":"@proof.tex"}]}
```

Use actual titles and results. `disproof` for a negative answer. Use TeX text
or `@project/relative.tex` fragments. Chinese by default, `"lang":"en"` for
English. Only for open goals, multiple results, reusable steps or evidence read the
[extended format](delivery-format.md). Run the installed tool directly;
skip examples and implementation unless debugging. From the plugin root:

```text
python scripts/deliver.py --project DIR --brief brief.json --out NEW --pdf
```

Use trusted TeX only. Omit `--pdf` for sources.
Hand over the brief, standalone proof draft when present, map and evidence.
Link the reader entry from the existing project pages when authorized.

Read the rendered pages. Check the target against the original, every bridge,
citation and open condition. This export is a draft. For formal submission,
use the installed Lean plugin's `references/v2-submission.md` and
`scripts/lean_submission.py`. Set `stage` to the exported directory and
`brief` to `evidence/brief.json` (or the actual selection path). Seal only
after [fresh review](v2-verification-loop.md) of the assembled text.
For a requested blind
handoff give a new reader only the packet: recover the problem, evidence,
gap and one next deduction. This tests usability, not independent approval.

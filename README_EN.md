# Math Research

[中文](README.md) | [Use and migration](docs/v2.0-guide.md) | [Implementation and validation](docs/v2.0-implementation-status.md)

**[Download MathDesk 0.7.0 for Windows x64](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.7.0/MathDesk.exe)** · For personal research and study. One executable includes all four plugins, the map, Git and the public math-frontier-digest archive. [Quick start](desktop/README.md).

Use Codex to identify the strongest known result, isolate the mathematical gap and leave reusable evidence for the next researcher.

> Use $math-research-workflow to start an independent project on a uniform spectral gap for a given graph family. Survey and map the dependencies first. Stop before solving.

**New projects** start with a focused survey before solving. For a short survey, read first and create the local Git repository and pages in one pass. For a longer investigation, initialize first to save progress. Read `README.md` for the answer and scope, `research_map.md` for dependencies, `literature/survey.md` for sources and `state/RESUME.md` for the next step. No automatic remote, commit or publication.

**Continuations** reuse the existing layout and current progress. **One-off questions** need no repository.

**When stuck**, open [research hints by question](plugins/math-research-workflow/skills/math-research-workflow/references/research-hints.md). New projects carry `research_hints.md`; older projects can use `hint reuse --lang en` without migration.

**External hosts** can use the [research harness](plugins/math-research-workflow/skills/math-research-workflow/references/harness.md) via a JSON CLI or optional stdio MCP tools. Exchange draft results, inspect source changes and export offline snapshots without a particular model, chat history or service.

[Current flow](docs/pipeline-full-flow.md) · [Opening survey](plugins/math-research-workflow/skills/math-research-workflow/references/project-start.md) · [Map and README example](plugins/math-research-workflow/skills/math-research-workflow/references/project-pages.md)

For a [research handoff](plugins/math-research-workflow/skills/math-research-workflow/references/delivery.md), ask for a brief, standalone arguments, a dependency map and replayable evidence. These share one selection of results. Ordinary questions do not run the exporter.

## What the plugins support

| Research need | Support |
| --- | --- |
| Find and use previously read literature | Preserve source content, versions and locators; read bounded segments; rebuild tool pointers |
| Let agents record interpretations and questions | Searchable free-form annotations tied to card versions, with provenance and scope |
| Respond to errors found by later audits | Quarantine affected versions and dependencies, repair active cards, and restore each card after independent review |
| Learn from successful and failed routes | Preserve transformations, constructions, programs, obstructions and reconsideration conditions; compare routes when useful |
| Keep the human involved | An editable understanding page distinguishing explanations, candidate ideas, intuition and open decisions |
| Continue after a session or quota interruption | Current progress, atomic snapshots, actual job identities and full logs, with stale-write and duplicate-dispatch protection |
| Use Lean during research | Compiler feedback, exact declarations and transitive axioms, separating execution, semantics, root closure and evidence identity |

For a useful step buried in a proof, annotate the obstacle, move and locator on the original card. [Search by obstacle](plugins/manage-math-research-program/skills/manage-math-research-program/references/task-context.md) for up to three leads. Check the proof before citing a step separately or selecting it for a brief. [Example](plugins/math-research-workflow/assets/handoff/brief.json): when to revisit a failed cutoff.

## Choose a component

Components can be installed and used independently.

| Plugin / Skill | Use it for |
| --- | --- |
| `$math-research-workflow` | Local starts, surveys, research maps, strategy, collaboration and continuity |
| `$rigorous-open-math-research` | Proofs, counterexamples, constructions and argument review |
| `$manage-math-research-program` | Literature, annotated tools, research experience and project understanding |
| `$lean-verify` | Lean feedback, precise target checks and reproducible verification |

Example:

> Use $manage-math-research-program to extract reusable tools from these proofs and failed approaches. Preserve their conditions and evidence pointers, and update our understanding of the problem.

## Install

This release uses workflow `2.4.0` for coordination and delivery, rigorous `2.1.1` for mathematical reasoning, manage `2.2.0` for sources and maps and Lean `2.3.0` for [claim-by-claim submission checks](plugins/lean-verify/skills/lean-verify/references/v2-submission.md). Project starts require Git with `git init --initial-branch`. The commands below install published marketplace versions, not local edits. Check the loaded path and each component's `.codex-plugin/plugin.json`.

```bash
codex plugin marketplace add xsoc1/rigorous-open-math-research
codex plugin add math-research-workflow@math-research
codex plugin add rigorous-open-math-research@math-research
codex plugin add manage-math-research-program@math-research
codex plugin add lean-verify@math-research
```

For routine work install only what you need. Formal submission uses both Lean and manage for independent review. To upgrade, run `codex plugin marketplace upgrade math-research`, then reinstall the desired components. Start a new task after installation to load the updated skills and tools, as described in the [official plugin documentation](https://learn.chatgpt.com/docs/plugins). Tools use Python 3.10+; library indexing uses PyYAML; Lean operations use the project's pinned Lean/Lake environment.

Install the whole plugin rather than copying `SKILL.md` alone: executable helpers also live under the plugin's `scripts/` and `runtime/` directories. The [DSH adaptation](https://github.com/xsoc1/math-research-dsh) consumes this repository through a one-way synchronization process.

## Research outcome repository

[Sturm-Liouville theory research](https://github.com/Zhongshan-Big-Jun/Sturm-Liouville-theory-research) uses these plugins for long-term human-agent research. It contains spectral theory proofs, open problems, failed routes, tools, computational certificates and a partial Lean development.

The plugins assist organization, exploration and verification. Contributions, mathematical status and scope are documented by that repository's actual proofs and audits. Plugin use does not imply that all results have been formalized.

## Evidence and scope

[Blind handoff and runnable example](docs/reader-handoff-20261212.md) follows an incomplete estimate through a new reader's matching bound and separate manuscript review.

[GPT-6.3 Astra project starts](docs/workflow-opening-astra-20261212.md) compares repository creation, evidence handling, navigation and observed cost on the same brief.

[Proof strategy and collaboration on GPT-6.3 Astra](docs/astra-research-decisions-20261212.md) compares a baseline with three prompt revisions and shows how an independent enumeration checked a general formula.

See the version-specific [Lean development and knowledge reuse](docs/v2.1-joint-development.md) and [independent review and correction records](docs/v2.0.1-verification-corrections.md).

The [implementation record](docs/v2.0-implementation-status.md) distinguishes features, executed tests, migration replays and experimental scope. The [migration guide](docs/v2.0-guide.md) covers existing cards, annotations, checkpoints and verification evidence.

The frozen [L1](benchmarks/codex-20260906-l1/CONCLUSIONS.md) and [Q9](benchmarks/codex-20260908-q9/CONCLUSIONS.md) comparisons are historical 1.x experiments, not evidence of 2.0 speedups or new discoveries. All Q9 arms passed proof review; the blank arm was fastest. Evaluate 2.0 through actual reuse, correct scope and progress over a long-running project.

The [Fuse / Prove2Me report](docs/lean-verification-platform-research-2026-09-09.md) informs the design. Local implementation does not imply production integration with either service or independent reproduction of the complete Kakeya or FLT formalizations.

## Development

When cloning with Git on Windows, enable long paths for archived review packets: `git -c core.longpaths=true clone https://github.com/xsoc1/rigorous-open-math-research.git`. CI sets the same option through the Git process environment.

```bash
python3 -X utf8 scripts/validate_all.py
python3 -X utf8 tests/test_project_start.py
python3 -X utf8 tests/test_delivery.py
python3 -X utf8 tests/test_research_state.py
```

[CI](.github/workflows/validate.yml) runs the other behavior checks. Tests should check actual behavior rather than the presence of prompt keywords. Historical protocol validation explicitly uses `validate_pipeline.py --legacy-v1`.

| Path | Contents |
| --- | --- |
| `plugins/` | Installable components, concise entries and on-demand helpers |
| `tests/`, `scripts/` | Behavior checks, maintenance tools and experiment harnesses |
| `docs/` | Guides, implementation evidence, research and historical designs |
| `benchmarks/` | Frozen tasks, runs, proofs, audits and cost evidence |
| `AGENTS.md` | Maintenance methods and current session summary |

[Design](docs/v2.0-refactor-plan.md) | [Cleanup record](docs/v2.0-cleanup.json) | [Maintenance history](AGENTS_HISTORY.md)

## License and attribution

Code and documentation use the [MIT license](LICENSE). Method attribution is preserved in component references and research reports. Third-party papers, software and names retain their own licenses and attribution; no endorsement is implied.

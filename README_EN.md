# MathDesk

[中文](README.md) | [Use and migration](docs/v2.0-guide.md) | [Implementation and validation](docs/v2.0-implementation-status.md)

**[Download MathDesk 0.10.0 · Windows x64](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.10.0/MathDesk.exe)** · [Headless CLI](https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v0.10.0/MathDesk-CLI.zip) · [Release notes](https://github.com/xsoc1/rigorous-open-math-research/releases/tag/mathdesk-v0.10.0) · For personal research and study.

Researchers read proofs, choose routes and review contributions. External agents use the same project files and evidence checks without starting the desktop, installing separate skills or connecting an MCP server.

The Windows executable includes the full command line. For a terminal-only machine, extract [MathDesk CLI](cli/README.md) and use Python 3.10+. No project migration is needed.

```sh
python3 -I -B -X utf8 cli/mathdesk.py brief --project "/path/to/project" --compact
```

On Windows use `MathDesk.exe --cli` instead of the Python entry. Omit `--compact` for the full brief. Both modes check the same evidence.

- **Read a proof.** Run `MathDesk.exe` and try the cycle graph example, or open a project folder. Coming from 0.8.5 or earlier? Quit from the system tray and replace the EXE once. Later releases install through **更新并重启** (Update and restart) without resetting your workspace. [Quick start (Chinese)](desktop/README.md#开始阅读)
- **Find the next gap.** In 研究地图 → 追踪主问题, switch between goals and hover over a route to see its conditions. Compare a counterexample with the exact statement it challenges in 反例对照. [Share a reduction](plugins/math-research-workflow/skills/math-research-workflow/references/topic-pr.md#可核验的拆题)
- **Propose an idea.** Under [研究贡献 → 路线提案](desktop/README.md#路线提案与证明组装), describe a goal, approach, conditions and first test. Others can take it further.
- **Submit a result.** Write `proof.md`, then use the [Markdown form](plugins/math-research-workflow/skills/math-research-workflow/references/result-record.md#markdown) to state the claim and what you checked. Use `反例针对` for the statement a counterexample refutes and `直接前提` for premises you used. Recheck the original if a target changed after preview.
- **Lean is optional.** Attach just the `.lean` sources and describe the build. You can submit uncompiled code or report a failed build. The desk accepts the author's note without testing manuscript coverage.
- **Review later.** Read the note in 交付核对 or on the PR. When needed, select a version and claim to review. Records refer to particular materials and do not expire with time.
- **Reuse.** Open 资产检索 → 命题与复用 to trace each source back to its article and export premise sources even if the article has no Lean file. The [CLI](cli/README.md) can transfer the same materials between projects.
- **Collaborate.** Finish changes locally and open a draft PR from a topic branch. Triage research proposals and reviews, compare hypotheses and find affected proofs. GitHub evidence checks are opt-in. Hand a claimed issue to your local assistant or invite collaborators to review published proofs on GitHub. Read each claim’s review status and evidence at the PR revision. Maintainers can confirm merges and fast-forward a clean default branch. [Compare versions and request review](desktop/README.md#github).
- **Connect an agent.** Use 接入助手 → 复制接入说明, or give the agent the command and the task. The same panel lets you select a text-only [writing standard](https://github.com/xsoc1/math-writing). The [public digest](https://github.com/xsoc1/math-frontier-digest) is a discovery source for agents, not a verdict.

**Two results share a survey section?** [Preview them together](desktop/README.md#按整稿交付) with their common premises. Check which papers should carry each notation. Follow flagged file references to the exact line before creating a branch. A ready batch keeps its component articles out of the pending list. Moving an unchanged citation between the central index and an article does not require a new proof version. Resolve competing edits to the same section first. Local reading links stay on this machine. For fast Lean diagnostics, use [develop check](plugins/lean-verify/skills/lean-verify/references/v2-development.md#quick-compiler-feedback).

**What changed?** MathDesk checks the proof, its context and the files being delivered separately. Reordering reading links does not require a new proof. Confirmation checks the selected inputs again and validates the actual staged files.

**Co-writing?** Include the paper’s survey section when exporting. The recipient can accept it now or later, with a fresh sync record in their project. Leave this off to reuse just the result. Both parties need 0.9.15 or later for the optional section.

## Start with a question

> Use MathDesk to start an independent project on a uniform spectral gap for a given graph family. Survey and map the dependencies first. Stop before solving.

**New projects** start with a focused survey before solving. For a short survey, read first and create the local Git repository and pages in one pass. For a longer investigation, initialize first to save progress. Read `README.md` for the answer and scope, `research_map.md` for dependencies, `literature/survey.md` for sources and `state/RESUME.md` for the next step. No automatic remote, commit or publication.

**Continuations** reuse the existing layout and current progress. **One-off questions** need no repository.

**When stuck**, open [research hints by question](plugins/math-research-workflow/skills/math-research-workflow/references/research-hints.md). New projects carry `research_hints.md`; older projects can use `hint reuse --lang en` without migration.

**External hosts** can use the [research harness](plugins/math-research-workflow/skills/math-research-workflow/references/harness.md) via a JSON CLI or optional stdio MCP tools. Exchange draft results, inspect source changes and export offline snapshots without a particular model, chat history or service.

[Current flow](docs/pipeline-full-flow.md) · [Opening survey](plugins/math-research-workflow/skills/math-research-workflow/references/project-start.md) · [Map and README example](plugins/math-research-workflow/skills/math-research-workflow/references/project-pages.md)

For a [research handoff](plugins/math-research-workflow/skills/math-research-workflow/references/delivery.md), ask for a brief, standalone arguments, a dependency map and replayable evidence. These share one selection of results. Ordinary questions do not run the exporter.

## Research tasks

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

Independent review is scoped to the requested version and questions. Earlier type readbacks, review reports and axiom appendices remain available. A reported status, an independent review and a merge are distinct.

**Reclaim local space.** Open the project switcher → 存储管理. Inspect a legacy output folder before archiving completed batches. Restore to the original paths without overwriting edits. Project files and pending work stay in place. The [CLI](plugins/math-research-workflow/skills/math-research-workflow/references/storage.md) can also share version-pinned Lean dependencies without sharing mutable build outputs.

## Choose a component

Use `mathdesk guide` for the short entry. Request one of `workflow`, `methods`, `assets`, `lean` or `writing` as needed. Older skill names still work.

| Plugin / Skill | Use it for |
| --- | --- |
| `$math-research-workflow` | Local starts, surveys, research maps, strategy, collaboration and continuity |
| `$rigorous-open-math-research` | Proofs, counterexamples, constructions and argument review |
| `$manage-math-research-program` | Literature, annotated tools, research experience and project understanding |
| `$lean-verify` | Lean feedback, precise target checks and reproducible verification |

Example:

> Use $manage-math-research-program to extract reusable tools from these proofs and failed approaches. Preserve their conditions and evidence pointers, and update our understanding of the problem.

## Optional Codex entry

Once MathDesk is available on the host, Codex can use one short guide. It does not install another runtime. Give the assistant the absolute path to a trusted launcher if it is not on PATH.

```bash
codex plugin marketplace add xsoc1/rigorous-open-math-research
codex plugin add mathdesk@math-research
```

**Upgrading.** Keep existing checkouts, `MathDesk.exe --cli`, `--plugin-root` and all four legacy plugin IDs. Update the application once. Users of the independent Codex cache can upgrade the marketplace and reinstall individual IDs; use the same release of the workflow and Lean adapters for formal work and include manage for independent review. [Version manifest](mathdesk.json) · [DSH adaptation](https://github.com/xsoc1/math-research-dsh).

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

[Research kernel (Chinese)](docs/research-kernel.md): how proof identity, context and delivery plans differ, and how to test a relation across adapters.

When cloning with Git on Windows, enable long paths for archived review packets: `git -c core.longpaths=true clone https://github.com/xsoc1/rigorous-open-math-research.git`. CI sets the same option through the Git process environment.

```bash
python3 -X utf8 scripts/release_version.py
python3 -X utf8 scripts/validate_all.py
python3 -X utf8 tests/test_mathdesk.py
python3 -X utf8 tests/test_project_start.py
python3 -X utf8 tests/test_delivery.py
python3 -X utf8 tests/test_research_state.py
```

[CI](.github/workflows/validate.yml) runs the other behavior checks. Tests should check actual behavior rather than the presence of prompt keywords. Historical protocol validation explicitly uses `validate_pipeline.py --legacy-v1`.

| Path | Contents |
| --- | --- |
| `core/`, [`cli/`](cli/README.md) | Shared project reader, evidence and command-line entry |
| [`agent/mathdesk/`](agent/mathdesk/skills/mathdesk/SKILL.md) | Optional host guidance |
| [`desktop/`](desktop/README.md) | Windows interface, workspace, example and single-file packaging |
| `plugins/` | Installable components, concise entries and on-demand helpers |
| `tests/`, `scripts/` | Behavior checks, maintenance tools and experiment harnesses |
| `docs/` | Guides, implementation evidence, research and historical designs |
| `benchmarks/` | Frozen tasks, runs, proofs, audits and cost evidence |
| `AGENTS.md` | Maintenance methods and current session summary |

[Design](docs/v2.0-refactor-plan.md) | [Cleanup record](docs/v2.0-cleanup.json) | [Maintenance history](AGENTS_HISTORY.md)

## License and attribution

[MITNC-1.0](LICENSE) covers only original code and documentation that xsoc1 can license independently. It does not cover contributions with unverified rights, third-party material, or components carrying their own licenses. [Earlier MIT grants](LICENSE-LEGACY-MIT), third-party licenses, and attribution remain unchanged.

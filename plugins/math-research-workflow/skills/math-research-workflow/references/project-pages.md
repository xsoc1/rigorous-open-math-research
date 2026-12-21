# One home for each fact

Follow existing layout, language and IDs. Preserve human notes and frozen
evidence. Replace initial “not checked” text and diagram after even a partial
survey. Update only pages whose answers change.

- **state/overview.md**: [mathematical goal and background](mathematical-writing.md).
  Use `## Research goal` and `## Background` or `## 研究目标` and `## 数学背景`.
  Keep the quantifiers and assumptions, explain the gap and cite its source.
- **README.md** is the repository entrance, not the survey. Aim for one screen:
  one sentence on the question and scope; one paragraph on the strongest
  supported result, its author, verification level and remaining limit;
  direct links to proof and evidence, map, survey and contribution route.
  If nothing is established, say what is open. Give one tested reproduction
  command when useful. Update when those answers change. Keep proof details,
  literature comparisons, notation, timelines and Agent tasks off this page.
- **research_map.md**: stable IDs for questions, results and gaps. Solid arrow
  = input → consumer; dashed = proposed route. Give status in words, not just
  color. Split large branches into linked submaps. The interactive map reads
  [routes and counterexamples](topic-pr.md#可核验的拆题) from their claims.
  Preserve historical maps pinned to old reviews.
- **literature/survey.md**: source comparisons and search gaps.
- **docs/living-survey.md**: the [reader's survey](living-research.md). First actual reading
  starts it. Maintain affected sections, not a diary. **state/research.json** links
  the frontier, topic proofs, sources and notation; it grants no proof status.
  In Git, link README to [the generated edition](living-research.md#github),
  `docs/survey-github.md`. Keep private copies out of public links and indexes.
- **state/claims.json**: for MathDesk handoffs use the [result record](result-record.md).
  Maintain one statement and link its proof, not a second prose checklist.
- **state/materials.json**: [link useful sources, computations and failures](result-record.md#reading-links)
  as they arise. Record their use and limits, not duplicate files.
- **state/RESUME.md**: live jobs, uncertainty and the next action with pointers.
- **AGENTS.md**: local constraints, dated decisions and useful commands.
- **research_hints.md**: optional [guide](research-hints.md) linked from new
  project instructions. Not a survey record or an extra handoff to maintain.

Grow on demand: `docs/` arguments, `tools/` reusable results, `research/library/`
managed sources, `research/artifacts/` evidence, `research/work/` scratch,
`lean-proof/` actual formalization. Back up local `.research-state/` with jobs.
Honor `blueprint-project.json` where present.

## Example: a graph family, not an imported result

> **图变大时, 谱隙还能远离零吗?** 单张连通图的正性没有给出全族共用的
> 下界. 已读的变分刻画把问题化为能量估计. 下一步检查瓶颈割.

```mermaid
flowchart LR
    S1["S1 · 文献: 变分刻画"] --> L1["L1 · 条件: 一致能量界"]
    L1 -. 仍缺统一常数 .-> Q1["Q1 · 谱隙下界待判定"]
    E1["E1 · 候选: 瓶颈割"] -. 尝试反驳 .-> Q1
```

Under the graph give the same dependencies in text: S1 gives a Rayleigh
minimum; L1 needs one positive lower bound for all mean-zero unit vectors
across the family. E1 tests that condition. For real nodes include quantifiers,
evidence or missing premise, and any obstruction with its retry condition.
Mark disputed dependents. A diagram conveys no approval.

Follow links. Use portable source IDs and locators for external material
rather than links that break outside this machine.

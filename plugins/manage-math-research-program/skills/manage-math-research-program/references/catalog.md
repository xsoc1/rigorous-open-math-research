# Find a reusable lemma across projects

Keep one local JSON file outside the projects. Choose aliases that make the
source obvious, e.g. `{"old-h2":"archive/h2","fractions":"b/project"}`.
Paths are relative to the JSON file or absolute. Only list trusted project
roots you are allowed to read. Leave isolated trials out until they close.

From this skill directory, using Python with SQLite FTS5 trigram support:

```sh
python scripts/research_catalog.py --catalog /work/projects.json find "Jacobian" --limit 2
python scripts/research_catalog.py --catalog /work/projects.json find "因子" --project fractions
```

Search uses literal, case-insensitive substrings in the indexed title, summary,
conditions, scope, IDs, tags and experience. Separate required terms by spaces.
A short term under three characters scans cached text. For body text, original
papers, annotations or a broader search use [the project library](task-context.md).
With no catalog the existing commands work unchanged.

Choose by project alias and location, not tool ID alone. Reopen the exact card
in that project with `research_library.py read`. Follow evidence pointers, check
what the original hypotheses mean for the new problem, and verify any Lean link
at the source. A returned evidence label describes that source, not a new
approval. When applying it elsewhere, cite the alias, location, version and
bridge in the consuming proof. Do not copy reviews or change an archived result.

## Refresh without walking the repositories

- Maintain each project's `index/tools.json` with its usual library index command.
  After a change to a card, refresh that project's index. Newly written or
  unindexed material is not discoverable automatically.
- Each find checks the registered index file identities, sizes and timestamps.
  Changed indexes are read in full; only differing pointers are replaced.
  Remove a project from JSON to drop it at next lookup. Use `sync --force`
  after restoring timestamps or to refresh without searching.
- Up to four candidates per requested result are checked against the original
  card, identity, correction gate and source/evidence bindings. This can read
  the selected project's index and correction registry. Consecutive hits from
  one project share a validated registry only while holding its library lock.
  Each new lookup rechecks it. Check `withheld`,
  `sync.unavailable` and `more_candidates` before interpreting an empty result.
  Repair metadata at its source. No cached text authorizes reuse.
- The adjacent `.fts.sqlite3` is a disposable private cache of search fields
  and local paths. Keep it out of version control. To reset after corruption,
  close lookups, move that file aside and run `sync`. No service or global
  project discovery is required.

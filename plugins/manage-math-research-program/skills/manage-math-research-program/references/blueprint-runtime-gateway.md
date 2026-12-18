# Canonical accepted knowledge

Use this interface when the project actually maintains a Blueprint. Ordinary
literature notes, experience and hypotheses need no canonical transaction.

In a Codex plugin install, the gateway is `../../runtime/blueprintctl.py` relative
to this skill's directory. In an adapted package resolve the active package's
runtime rather than copying a project-local tool. The project marker
`blueprint-project.json` owns its physical layout.

```text
python <manage-plugin>/runtime/blueprintctl.py ensure --project <project>
python <manage-plugin>/runtime/blueprintctl.py query --project <project> snapshot
python <manage-plugin>/runtime/blueprintctl.py query --project <project> --expected-blueprint-sha256 <snapshot.blueprint_sha256> --expected-inventory-sha256 <snapshot.inventory_sha256> math-closure --context <context>
python <manage-plugin>/runtime/blueprintctl.py query --project <project> math-frontier --goal <goal> --context <context>
python <manage-plugin>/runtime/blueprintctl.py validate --project <project>
```

For a consistent series, reuse both hashes from one snapshot on every query.
Exit 5 (`SNAPSHOT_MISMATCH`) means stop and reconcile before reading a new series.
Do not retry without the hashes to obtain a success.

Run `ensure` once for the active project/runtime. It records runtime and layout
identity. On an actual accepted-knowledge change, follow the existing
[proposal and reviewed integration contract](accepted-knowledge-pipeline.md).
The receiver enforces immutable evidence, snapshot freshness and protected
claims. Its data requirements apply to canonical integration, not to every
research attempt. A merged partial result still leaves its parent theorem open.

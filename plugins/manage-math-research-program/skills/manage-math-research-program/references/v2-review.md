# Fresh-context review packets

`scripts/research_review.py` makes evidence snapshots and checks review receipts.
The coordinator performs the actual subagent calls. The helper neither starts
an agent nor turns a report into a Lean proof.

## Prepare and dispatch

For long paths, a host can use `mathdesk reviewer --project W inputs --packet PACKET`
to get the packet ID, file-by-file `refs` and line totals for text inputs.
For a fresh external session, send `external_prompt` and every verified
snapshot labelled with its short ID and original path. A host supporting
structured output can supply the returned `output_schema`. It only constrains
the shape; it does not verify the report. Keep the original response intact.
Use the native prompt unchanged for native dispatch. For long attachments, put
the external request after the complete, clearly delimited frozen inputs.

<a id="scope-checks"></a>
### Scope checks

Only marked blind packets require `scope_roles` in the relevant
`claim_results` entries. Use the Q labels in each declaration’s
`scope_outline` and verify each one against the complete type. For example,
if Q1 marks the whole existential antecedent of an implication, and Q2 marks
a universal conjunct, the check is:

~~~json
{"scope_roles":{"exists":["Q1"],"premises":["Q1"]}}
~~~

`exists` lists blocks starting with ∃. `premises` lists whole antecedents:
a quantified block containing an arrow is not necessarily an antecedent.
Use bare labels once per list, and empty lists when appropriate. A block
may occur in both lists. A correct map cannot establish that the translation
uses the right object, so always supply the full natural-language readback.
The second reviewer checks it against the verified type and the manuscript.
A mismatch requires a new reading; never replace a reviewer’s words.

### Receipt and dispatch

The reviewer may return
`checked_refs` instead of `checked_paths`, never both. List only examined files;
there is no “all” value. The receiver preserves the raw completion, expands the
references and rechecks every binding. Packet identity, independent sessions
and the substantive verdict are still required. Optional `editorial` is a list
of text-only style suggestions. Keep mistakes in `findings` and unresolved
checks in `limitations`. Describe deliberate scope boundaries in the
per-claim reason, not as missing work. Never approve a missing required check.
The `receiver` field on inputs and dispatch identifies the receiving tool:
`reviewer receive` for blind readings, `submission receive` for a coverage
comparison with its matching plan. Use the same bundle and the actual final
response. An invalid response is not a rejection of the proof.

Supply only the files needed to check the named obligations. List all author
session identities. Each claim declares its actual checking method; `formal`
means the reviewer must inspect the supplied exact-target machine evidence,
not that this packet tool itself runs Lean.

```json
{
  "author_ids": ["author-session-id"],
  "kind": "mathematics",
  "inputs": [
    {"path": "proof/lemma.md", "role": "proof"},
    {"path": "tools/lemma.md", "role": "tool-card"},
    {"path": "research/library/corrections/issue.json", "role": "correction"}
  ],
  "claims": [
    {"id": "lemma", "statement": "Check the stated lemma and its scope in the card.", "verification": "analytic"}
  ]
}
```

```text
python REVIEW --project PROJECT prepare --input spec.json
```

The result contains a frozen packet and the exact reviewer prompt. Invoke
`multi_agent_v1__spawn_agent` with `fork_context:false` and this prompt as
`message`. Save the actual invocation and response in a JSON object with keys
`tool`, `arguments`, `result`; `tool` is `multi_agent_v1__spawn_agent`.

The current `collaboration.spawn_agent` adapter is also accepted. Save its
actual `task_name`, `fork_turns:"none"`, exact `message`, and returned canonical
`result.task_name`. The canonical task path remains the reviewer identity;
the storage directory uses a path-safe digest. Preserve the native fields
instead of inventing an old UUID or converting them to the legacy adapter.

```text
python REVIEW --project PROJECT dispatch --packet PACKET --spawn-transcript spawn.json
```

The returned `bundle` is the run identity. Retrying the same dispatch is
idempotent; it does not launch or reuse any agent. Do not fabricate an agent ID
or a successful tool response to make a packet complete.

## Receive and recheck

The reviewer returns one JSON object as specified in the emitted prompt. Save
the actual `wait_agent` result, including `status[agent_id].completed`, then:

For the current collaboration adapter, save the actual delivered message as
`message_type:"FINAL_ANSWER"`, `task_name` (recipient parent), `sender` (the
dispatched canonical task), and `payload` (complete original JSON report text).
`wait_agent` availability notifications and ordinary messages contain no final
review and cannot complete a bundle. Missing completion remains pending.

```text
python REVIEW --project PROJECT receive --bundle BUNDLE --completion-transcript completion.json
python REVIEW --project PROJECT verify --bundle BUNDLE
```

The receiver checks reviewer identity, exact prompt and explicit fresh context,
all claim results, checked paths, and hashes of current inputs and frozen bytes.
Changed proofs, issue records, snapshots or transcripts invalidate reuse. An
incomplete or negative review remains available but never becomes `APPROVED`.
Missing completion, an author's identity and a bare `pass:true` are rejected.
Every read repeats the packet schema checks: authors and unique obligations must
be present, modes and blind-readback roles must be supported, and the directory
must match the packet's content hash. One reviewer identity is bound immutably
to one packet and spawn transcript. A changed packet requires a fresh reviewer.
Ambiguous JSON with duplicate keys is rejected at every object depth, including
per-claim verdicts. Existing historical bundles without an identity record are
not retroactively promoted; retain them as history and dispatch a fresh review.

For blind formal readback use `kind:"formal-readback"`, input roles only
`formal-statement`, `definitions`, `environment`, and claims containing only
`id` and `declaration`. Strip informal intent from the supplied source extracts;
role labels cannot remove bias hidden in comments. A readback is not mathematical
approval and cannot release a correction. A separate fresh reviewer compares
the actual readback, formal evidence and intended theorem.

## Trust and recovery

The native trust boundary is `COORDINATOR_ATTESTED_TOOL_TRANSCRIPT`. Native
responses must be saved by the trusted coordinator outside the reviewer's write
scope. The helper detects inconsistent or stale records, not a malicious
coordinator fabricating a complete transcript. It provides no OS sandbox or
service-side cryptographic attestation. Context isolation and read-only file
scope must also be respected by the actual orchestration.

Packet inputs and receipts are immutable. Partial publication can be retried
with identical bytes; a different review needs a new dispatch identity. A
timeout, missing reviewer or unavailable Lean check leaves the relevant
obligation open. Preserve the packet and actual agent/job identity for resuming
collection; do not restart unknown external work automatically. Re-reviewing a
changed proof uses a new packet and a fresh stateless reviewer.


## External session adapter

A coordinator may delegate an existing packet to another host. For file,
text or isolated MCP transport use workflow's `agent_review.py export-frozen`.
It preserves the original packet ID. Keep the native dispatch and final
output outside the reviewer's write scope. Supply this separate dispatch to
`dispatch --spawn-transcript`:

```json
{"tool":"mathdesk.external/v1","host":"HOST","coordinator":"OPERATOR",
 "dispatch_reference":"NATIVE_RUN_RECORD","session_id":"STABLE_NATIVE_ID",
 "packet_sha256":"ORIGINAL_PACKET_ID","fresh_context":true,"read_only":true,"attested":true}
```

After independently verifying completion, supply to `receive --completion-transcript`:

```json
{"schema":"mathdesk.external-completion/v1","session_id":"STABLE_NATIVE_ID",
 "completion_reference":"NATIVE_COMPLETION_RECORD","attested":true,"output":"RAW_JSON_TEXT"}
```

Replace the placeholders with real records, preserving the untouched output
as a JSON string. Do not ask the reviewer to fill out either envelope.
Use separate identities for blind readback and comparison. External approvals
must have no outstanding limitations. Recheck with `verify`. The trust label
is `COORDINATOR_ATTESTED_EXTERNAL_SESSION`, not a native transcript. A host
unable to witness isolation returns an advisory opinion only. Receivers
requiring native provenance (including correction release) retain that policy.

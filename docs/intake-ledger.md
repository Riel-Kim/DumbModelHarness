# Offline owner-request intake ledger (pilot)

The unit of analysis is a natural request from an owner to change **their existing project**, not a model action or an eligible contract. Register consecutive requests in a declared time window *before* filtering or giving a model the task. Keep the request, approved scope, original source, tests, transcripts and any private evidence in a separate, access-controlled owner record; this ledger contains only opaque IDs and categories. Do not commit real owner data or publish individual records. The tool does not authenticate owners, prove prospectivity or verify code; its output is **self-reported workflow accounting**, never a behavioral receipt.

On the first line of a local JSONL file record `{"schema":1,"type":"window","id":"pilot-01"}`. Subsequent lines are events, in order. Each request must start with `{"type":"request","id":"R1"}`. Record every request, even one that cannot be represented by the current contract, needs clarification, is withdrawn or is not assigned to a model. An ID must not be reused. No free-text source, path, model output, oracle or patch is accepted in the ledger.

For each request, append at most one event per stage, in order:

| Stage | Event example | Permitted outcomes | Next stage |
| --- | --- | --- | --- |
| Eligibility | `{"type":"status","id":"R1","stage":"eligibility","outcome":"eligible"}` | `eligible`, `unsupported`, `scope_insufficient`, `needs_decision`, `withdrawn`, `unknown` | Dispatch only when eligible |
| Dispatch | `{"type":"status","id":"R1","stage":"dispatch","outcome":"dispatched"}` | `dispatched`, `not_dispatched`, `execution_held`, `unknown` | Proposal only when dispatched |
| Proposal | `{"type":"status","id":"R1","stage":"proposal","outcome":"admitted"}` | `admitted`, `rejected`, `declined`, `malformed`, `no_action`, `unknown` | Evaluation only when admitted |
| Evaluation | `{"type":"status","id":"R1","stage":"evaluation","outcome":"solved"}` | `solved`, `failed`, `unknown`, `execution_held` | Delivery only when solved |
| Delivery | `{"type":"status","id":"R1","stage":"delivery","outcome":"delivered"}` | `delivered`, `withheld` | Final |

`solved` is an **operator report** of independently observed requested change **and** mandatory preservation on a pinned candidate, not a claim made by the tool. `delivered` additionally means the owner-facing release gate released the exact pinned patch after a qualified runtime check; a static replay, injected observation or external evaluator is not sufficient. While the native runtime is held, use `execution_held`, `unknown`, or leave later stages absent as appropriate; **do not mark `solved` or `delivered` for static results**. A missing stage means pending/not recorded, not a pass or an observed failure. A failed or unknown result must never be relabelled as success. If scope or requirements change, create a new attempt in the private record and disclose the revision separately; this pilot ledger cannot represent multiple attempts or prove matched-arm comparability.

Record human effort as `{"type":"work","id":"R1","role":"owner","minutes":12}` (roles: `owner`, `operator`, `reviewer`, `evaluator`; nonnegative integer active minutes). Multiple work events per request and role add up. Do not count waiting time as active work; track it privately if needed. Record human hints, branch decisions, arm-specific help and waiting time privately so later matched comparisons can be audited. The input is never sent to a model.

Summarize a local file without ever writing it into the repository:

```sh
PYTHONPATH=src python3 -B -m harness intake < private-intake.jsonl
```

Output counts each stage and outcome, request totals, pending records and aggregate active minutes by role. Do not treat it as a success-rate benchmark: registration completeness, legitimate owner authority, independent behavior measurements, runtime qualification and model identity all require independent evidence. This pilot is useful only if its categories expose the real request-to-delivery bottleneck; the next step is a qualified adapter and a prospectively registered same-model comparison, **not** another edit syntax.

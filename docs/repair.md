# Bounded local repair

The local repair commands run a small explicit attempt loop over already approved and frozen choices. They do not call a model, install or launch an alternative renderer, run arbitrary supplied HTML, apply a candidate to an original project, or authorize new resources. The operator supplies each bounded actor response separately.

The example is an ordinary public reading-guide brief and its common requirements. It uses a **static-only** development mode, so it does not establish rendered quality or verified delivery.

```sh
python -m dmh freeze examples/reading-guide.brief.json --eligible p1 p3 --frame-out frame.json > packet.json
python -m dmh repair-start examples/reading-guide.brief.json frame.json examples/reading-guide.requirements.json --run-dir repair-output --mode static_only --max-attempts 2
```

The caller must pre-bind eligible choices that satisfy the actual shared requirements; for this exact sample, p1 and p3 pass. Start refuses the entire offered set if any base fails its independent static/common gate, rather than silently deleting a choice or changing the user's requirements after the reveal. Use fresh output paths and retain the exact original frame. If a local asset or opted-in font pack is involved, supply the appropriate explicit roots to start; these are bound to the private input identity.

The start response includes `controller_run_id`, `next_attempt` and `attempt_token`. Give the actor the approved brief and original packet, not the private run state. Save its exact response as a new file, then use the returned controller values:

```sh
python -m dmh repair-step repair-output response-1.json --run-id CONTROLLER_RUN_ID --attempt 1 --attempt-token ATTEMPT_TOKEN
```

For example, an admitted actor response for the sample is `{"choice_id":"p1","overrides":{}}`. The local controller resolves against the **original** frozen options, builds a fresh candidate, evaluates the common task semantics, and performs the bounded canonical check. A refusal may yield `RETRY_READY` with short controller feedback and an exact new token for attempt 2. A replacement is a full response against the original packet, not an incremental edit to prior overrides.

A second response uses the latest token and `--attempt 2`, only if the first result permits it. The local controller preserves the original inputs, exact raw response files, results, and separate candidate directories. Stale or contradictory inputs, receipts, tokens and attempts refuse instead of rewriting the run or expanding the owner's authority. Incomplete runs are not silently resumed. A completed run does not accept another response.

`STATIC_ONLY` means both static gates passed and a separate candidate exists. It does not mean rendered quality or human approval; `verified_delivery` remains false. The supported-render request mode in this local release remains held/unobserved. It cannot trigger an unqualified native launch or pretend a static check supplied actual geometry. A real rendered diagnostic may require a separate qualified runtime and exact observation binding; subjective taste is not an automatic repair instruction.

This is deliberately a small local controller, not a remotely authenticated approval or anti-tamper system. Its hashes bind exact observed local inputs and receipts. They are not signatures or permission to overwrite any original files. Review an actual rendered result before accepting a design.

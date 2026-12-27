# DumbModelHarness roadmap

Our goal is to make a smaller coding model's changes trustworthy within explicit, measurable limits, not to replace that model with a stronger one or claim that every possible task is solvable.

## Immediate priorities (in order)

1. **Measure owner-request coverage.** Prospectively log consecutive natural maintenance requests and human preparation effort using the [offline intake ledger](docs/intake-ledger.md). Publish only sanitized aggregate counts. A synthetic fixture tests the protocol, not usability; actual task mix and human effort must be collected from consenting real owners.
2. **Measure small-model attempts without claiming delivery.** Qualify one concrete adapter, then connect it to the existing static diagnostic path under frozen scope and bounded calls. Account for every refusal, malformed action, and unverified patch; do not dispatch the actor ahead of the measured baseline preflight. Compare the **same** small model in matched ordinary and harness arms on private maintenance requests.
3. **Restore independent behavior evidence separately.** Requalify the held runtime in a security-reviewed change before measuring change and preservation on candidate code. Only an exact pinned patch passing the existing independent final gate may be delivered. No host or alternate execution fallback.
4. **Make a product claim only from end-to-end evidence.** Report original intake denominator, independently solved requests, eligible/dispatched conditional outcomes, delivered requests, owner effort and failure categories. Pre-register task mix and success/coverage thresholds. Narrow the claim or change the model if results fail; do not hide failures behind a more selective contract.

**Defer** additional edit grammars, static portability refinements, and protocol complexity unless a registered real-task comparison shows they are the main blocker. Keep existing scope, stale-input, original-preservation and fail-closed checks intact.

## Maintenance-first research track

Prioritize bounded changes to existing code over greenfield work. The [architecture reset proposal](docs/architecture-reset.md) identifies the missing pre-enrollment intake denominator and the held delivery path, and separates static model attempts from measured verification without bypassing the execution hold. Use the [maintenance-first evaluation protocol](docs/maintenance-evaluation.md) for all prospectively enrolled tasks, and also count incoming requests before eligibility and the human effort to make them admissible. Do not add another edit protocol before establishing where task attempts actually fail. This is a testable direction, not a claim of frontier-model equivalence.

## Evidence-driven development

- Select harder real-world tasks prospectively, with distinct issue families and reproducible references.
- Compare an identical small model under matched inputs, access, budgets and conditions with and without harness changes. Report equal, worse, uncertain and better outcomes, without using stronger models to hide failures.
- Evaluate exact requested behavior, preservation of existing cases and owner-authorized resource bounds. Track solver outcomes separately from tool/safety outcomes, observed checks and cost.
- Keep independent held-out inputs outside the editable source and model context. Use publicly shareable synthetic fixtures for reproducibility, not as a stand-in for sealed evaluation.
- When the intended task cannot be completed under the approved constraints, return a clear failure or unknown and leave the original unchanged.

These are research goals, not promises of complete coverage, reliability, model improvement, performance, or release dates.

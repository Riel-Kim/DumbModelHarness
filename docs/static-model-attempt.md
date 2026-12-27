# First real model attempt: static only

The intended product is a small model that can fix a bounded maintenance request **in the owner's project** with independent change and preservation evidence, or report that the work cannot be trusted. This command advances only the **model-attempt** portion: it actually asks the explicitly configured local model for actions against an owner-approved snapshot. It cannot certify the fix or release a verified patch. The original checkout is never written by the command.

On a supported Linux checkout with a trusted owner-authored contract and a locally operated, **single-model** llama.cpp-compatible `/v1` server:

```sh
PYTHONPATH=src python3 -B -m harness attempt \
  --repo /path/to/project --contract /path/to/approved-contract.json \
  --endpoint http://127.0.0.1:8080/v1 --model PINNED_MODEL_ID
```

The server must provide `GET /v1/models`, `POST /v1/chat/completions/input_tokens` for the **exact chat body** and `POST /v1/chat/completions` with matching model ID and token usage. A generic compatible chat endpoint alone is insufficient. No server, model, key or dependency is downloaded or selected automatically. The loopback endpoint is explicitly chosen by the operator; a local proxy may forward private source elsewhere. Treat the server and its logging/retention as part of the owner's privacy boundary. The model name in a server response does **not** attest the actual weights, reasoning setting, chat template or build. Pin and independently qualify these before a performance claim.

The path uses the existing Linux read-only capture, current anchored diagnostic frame, at most **two** authorized extra read actions (one may be a bounded literal `find` over already approved files), and existing exact in-memory proposal/replay checks. It allows at most **three** model calls, 30 seconds, 8,192 input tokens and 1,000 output tokens per call, with a 16,000-token combined cap based on server-reported usage and exact tokenizer preflight. A `find` result shows at most 4,096 UTF-8 bytes of matching context on the next frame only, with a matching span ID where that line belongs to an issued span; it does not grant edit permission or reveal paths outside the contract. To edit a newly located span, the model must explicitly `read` its issued ID, consuming the remaining read action, before `propose`. A repeated or unauthorized search stops without a patch. It stops on malformed replies, refused/unsupported action, stale or unauthorized edits, unknown usage, or exhausted budget. It never starts the target, the guest or the held WASI runner. A material decision or declared `change_obligations` needing a measured frame stops before a model call; there is no silent removal of the obligation.

The JSON result is always `unverified`, except an unresolved owner choice (`needs_decision`). It includes call/read counts and sanitized action/usage categories, not the raw model response. A successful *static* admission can include `diagnostic_patch`, bound to the captured base/contract and candidate. It is **not** a `patch` deliverable and there are zero observed behavior checks. The command re-reads the full declared scope and contract after the attempt and suppresses the diagnostic patch if either changed. Exit 0 only means a diagnostic proposal applied in memory; exit 3 means no current applicable proposal, not a behavioral verdict. No `--out` or automatic checkout application is supported.

This is a narrow experiment seam, not proof that Luna Low works: no actual Luna Low result is shipped, and neither this adapter nor a public fixture supplies private independent evaluation. The next evidence milestone is to qualify a specific low-reasoning model/server and register real owner maintenance requests, then compare the same model and scope/budget with and without the harness. Count every refusal, wrong patch, intake effort and unsupported request; do not count static proposals as solved tasks. [Native runtime qualification](python-wasi.md) and independent change/preservation tests remain separate prerequisites for any verified delivery. Do not use host or alternate target execution to bypass the security hold.

## Open-source comparison and next evidence gate

This is a scoped review of relevant open-source coding-agent and evaluation systems, not a claim to have audited every project or replicated their results:

| Project | Observed mechanism | Decision for this harness |
| --- | --- | --- |
| [Aider](https://aider.chat/docs/repomap.html) | Budgeted repository map helps identify symbols; [lint/test feedback](https://aider.chat/docs/usage/lint-test.html) checks edits. | Try bounded lookup inside owner-approved files now; do not import whole-repo indexing or claim lint equals behavioral proof. |
| [SWE-agent](https://swe-agent.com/latest/background/aci/) | Small search output and navigable file viewer; linter rejects bad edits. | Reuse the already bounded literal search and exact span reads, not another editing grammar. |
| [mini-SWE-agent](https://mini-swe-agent.com/latest/) | Simple model/environment loop; [local mode](https://mini-swe-agent.com/latest/usage/environments/) runs shell directly. | Retain narrow JSON actions; no shell or container fallback while native execution is held. |
| [Agentless](https://github.com/OpenAutoCoder/Agentless/) | Separates localization, repair, patch validation. | Measure whether scoped localization reduces refusal before adding another repair mechanism. |
| [Continue](https://docs.continue.dev/ide-extensions/agent/how-it-works) | Read-only exploration separated from editing tools and permissions. | Search is evidence from approved bytes, never authorization to broaden scope. |
| [OpenHands benchmark runner](https://github.com/OpenHands/benchmarks) and [SWE-bench](https://github.com/SWE-bench/SWE-bench/blob/main/docs/reference/harness.md) | Run issue patches against repository-specific test environments. | Independent change and preservation observations remain the delivery gate; do not treat their Docker setup as a qualified replacement for the held runner. |

The immediate comparison is the **same qualified local model**, same owner-approved maintenance request and scope, with/without bounded `find`; count every scoped search, refusal, unsupported request, applicable diagnostic, human setup effort and model cost. Do not claim solver uplift from scripted tests, publicly solved issues, or patch applicability. [SWE-bench Verified limitations](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) further motivate fresh, independent task evidence. Actual trusted delivery still requires a separately qualified runtime and independent change **and** preservation checks.

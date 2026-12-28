# Explicit owner intake

Use the optional local intake command when supplied intent is incomplete. It is a structured JSON boundary, not a free-form prompt interpreter. It does not invent factual copy or derive permissions from a subject, call a model, inspect an asset directory, make a network request, or apply changes to an existing source.

For example, save only the genuinely known owner information to `partial.json`:

```json
{"locale":"ko","subject":"독립 우편함"}
```

```sh
python -m dmh intake partial.json --origin owner
```

The JSON result groups the missing decisions into purpose, content and media, with exact field paths. It distinguishes missing lists from explicitly empty actions/evidence and distinguishes missing media rights from controller-supplied metadata. Incomplete input reports missing decisions first; complete supplied data is validated before ready. Supply the actual owner decisions rather than fabricating copy to fill the gaps. Only English and Korean, the existing brief schema and its documented local anchors and content scope are supported.

For an optional visible subject or brand label, add `hero_subject_label` to the existing `copy` object only when its literal is approved. Use meaningful plain text (at most 80 characters, no line breaks or tabs), distinct from every other complete locked display field. Omission does not create a question or infer display text from the top-level `subject`. With common requirements, include the same exact field in `fixed_copy`, not `optional_ui_labels`. The intake binding covers the supplied label; it is optional permission to display that literal, not new copy authority.

A complete explicitly owner-supplied brief does not require another approval step:

```sh
python -m dmh intake examples/reading-guide.brief.json --origin owner --requirements examples/reading-guide.requirements.json --brief-out locked-brief.json
```

The destination is optional. Without it, intake is stdout-only. With it, the command creates a new canonical UTF-8 brief file **only** for a ready result. It refuses an existing destination rather than replacing it; the file's SHA-256 matches the binding's `brief_sha256`. The original supplied JSON files are rechecked and not rewritten. The operator may use the new brief in the normal local controller workflow. Retain the separate requirements and other controller evidence. Compare the ready binding with the locked brief, canonical requirements, asset identities and any context before proceeding with the [requirement-aware workflow](workflow.md). Downstream commands do not automatically authenticate an intake receipt.

## Optional controller evidence

- `--requirements FILE`: the explicitly supplied common task requirements, not inferred from the owner's prose.
- `--asset-identities FILE`: a JSON array of controller-supplied logical metadata, one exact record for every declared asset when there is media. Each record has `id`, `path`, `sha256`, `bytes`, `width`, `height`, and explicit boolean `authorized`. Its identity must match the declared asset. The controller supplies measured metadata and permission evidence separately; this command neither opens those asset files nor authenticates their usage rights.
- `--context-sha256 SHA`: optionally binds an explicitly supplied controller context digest (64 lowercase hexadecimal characters). This is not a measured or inferred context; the caller owns the context's identity. For example, a separately approved whole hero image ID may be recorded in this context. Intake binds the supplied digest, not its meaning: the controller forwards the same explicit requirement inputs and any `--whole-hero-asset-id` to planning, freezing, resolving and repair.
- `--approval FILE`: the exact binding object whose contents the caller has independently approved.

For a draft of proposed copy or content rather than an explicit owner-supplied brief, set `--origin proposal`. A complete draft has status `proposal`, not `ready`. The result's `binding` contains the five fields `brief_sha256`, `requirements_sha256`, `asset_identities_sha256`, `context_sha256` and `identity_sha256`. A separately reviewed and approved binding can be supplied in its own JSON file:

```sh
python -m dmh intake proposed.json --origin proposal --requirements requirements.json --context-sha256 CONTEXT_DIGEST
# Only after independently obtaining owner approval for this exact binding:
python -m dmh intake proposed.json --origin proposal --requirements requirements.json --context-sha256 CONTEXT_DIGEST --approval approved-binding.json --brief-out locked-brief.json
```

Replace the context placeholder with the actual supplied digest. Approval of changed copy, requirements, asset identities or context does not transfer automatically. A prior binding that differs from the current one yields `stale_approval`; a new confirmation must be external to intake. Do not treat receiving a proposal or its hash as approval, or change the declared origin to avoid obtaining approval.

The controller chooses the origin and authenticates evidence outside the module. A matching binding is an identity consistency check, not a signature, authentication, or proof of authorization. The binding covers canonical normalized logical data. The CLI separately records raw SHA-256 values of its explicitly supplied input files. It does not access undeclared source or media files or attest existing state.

## Result and API

- Exit 0: `ready`, with a brief and binding; optional fresh output created.
- Exit 3: `needs_owner_input`, `needs_controller_input`, `proposal` or `stale_approval`; no brief file created.
- Exit 1: `refused`, the supplied structured content is invalid or outside the supported scope.
- Exit 2: malformed JSON, invalid input record, local I/O or existing output refusal. The CLI requires explicit `--origin`.

The result includes any blocking questions, controller-pending paths, errors, and normalized brief/binding when available. A non-ready normalized brief is not accepted as locked. All statuses remain separate from actual renderer operation, measured asset contents, or approval authentication. `verified_delivery` is false; `rendered`, `asset_files`, and `approval_authenticated` are `UNOBSERVED` for intake results.

The pure Python API is `dmh.intake.inspect_intake(partial, origin="owner", requirements=None, asset_identities=None, context_sha256=None, approval=None)`. It accepts ordinary JSON-compatible data and, optionally, an `IntakeBinding` supplied by the controller. It returns an `IntakeResult` with grouped questions and a binding when possible. It performs no file I/O itself. An existing complete owner-approved brief may continue directly through the existing commands without using intake at all.

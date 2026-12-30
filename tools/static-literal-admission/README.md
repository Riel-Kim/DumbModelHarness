# Optional static literal dependency diagnostic

This small Python utility checks an already-authorized, local-only static HTML/CSS/SVG draft against a caller-supplied exact file manifest. It can identify ordinary literal references to prohibited external URLs, missing or unlisted files, and unsupported syntax before an operator considers staging a draft.

It is a bounded **source diagnostic**, not a browser sandbox, security scanner, authorization mechanism, complete HTML/CSS parser, source transformer, design requirement or renderer. It does not execute pages, fetch resources, repair output, decide rights, or establish that a page is safe to open. It is optional and independent of the authoring skill and method registry. Native authoring and applicable dynamic workflows remain valid without this utility.

## Use

Python 3.11+; standard library only. The operator independently confirms which exact files are permitted, freezes the draft bytes and supplies a manifest outside the author output directory. Do not let an author's self-declared manifest broaden the authorized file scope. A digest establishes byte identity, not rights, content type or authorship.

Manifest shape (replace each placeholder with the actual lowercase 64-character SHA-256 digest):

```json
{"entry":"index.html","files":{"index.html":"<sha256>","assets/picture.png":"<sha256>"}}
```

From this utility's directory, set `SOURCE_DIR` and `MANIFEST` to the authorized local draft directory and the caller-verified manifest file, respectively:

```sh
python -B admission.py --root "$SOURCE_DIR" --manifest "$MANIFEST"
python -B -m unittest -v test_admission
```

The tests create temporary synthetic local fixtures and do not fetch or execute webpages.

The receipt contains observed literal dependency edges, relative file identities, scanned text members and any known issues.

| Status | Exit | Meaning in this bounded scope |
|---|---:|---|
| `ADMITTED_STATIC_LITERAL_SCOPE` | 0 | Listed bytes matched and no rejection or unsupported construct was observed in the supported static literal checks. This is not permission to execute, an exhaustive dependency inventory or a quality result. |
| `REJECT` | 1 | An observed forbidden nonlocal reference or invalid/missing/unlisted/outside-root/hash-mismatched manifest dependency. |
| `HOLD` | 2 | Unsupported, ambiguous, dynamic or unparseable content prevents qualification of this particular static check. HOLD is not a demonstrated violation. |

A known rejection dominates HOLD. If the task really permits external links, script behavior, or another unsupported feature, this local-only diagnostic may be inappropriate; use a separately authorized workflow. Do not remove useful behavior solely to make it pass. For a matched comparison, use the same scope and checker for all arms, retain the first frozen bytes, and record HOLD separately from observed defects. This utility does not automatically stage, repair, publish or run anything.

## Explicit scope and limitations

- Matches a bounded subset of ordinary literal HTML/SVG references, style attributes/elements, CSS `url()` and literal imports. Follows encountered listed HTML/CSS/SVG text references and treats selected image/font extensions as opaque bytes. Exact listed files are checked by SHA-256; same-document fragment references and known namespace declarations are not considered fetches.
- Uses relative path resolution and a caller-controlled root/manifest; does not infer the authority to read arbitrary paths or to include unlisted files. Unsupported syntax, handlers, scripts and dynamic constructs are held, not executed or assumed safe.
- HTMLParser and lexical CSS scanning are intentionally not a browser parser. They are not exhaustive for all markup, CSS grammar, resource constructs, computed behavior, MIME, implicit browser requests or URL semantics. Opaque bytes are not decoded or attested. The check assumes stable, caller-controlled input while it reads, not protection against concurrent changes.
- Does not verify fragment targets, render, font loading, visibility, viewport fit, accessibility, interaction, feature preservation, rights, originality or quality. Even a passing receipt does not establish permission to preview untrusted input. Actual authorized preview, behavior and visual evidence remain separate.

The local synthetic test suite covers the ordinary external stylesheet case; local asset/relative CSS and font references; namespace and fragment handling; malformed or unsupported syntax; missing, unlisted, outside-root and changed files; nested references; unknown scripts and inline event handlers. No production deployment, exhaustive assurance or model improvement is claimed.

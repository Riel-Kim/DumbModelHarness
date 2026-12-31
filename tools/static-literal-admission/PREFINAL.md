# Optional single-entry prefinal diagnostic

This local utility checks a fixed `draft/index.html` and an explicit operator-approved asset manifest before an author finishes a standalone draft. It complements the optional static-literal dependency diagnostic, which remains independently usable. No package installation, browser, registry, or model integration is required.

Tested on Python 3.12 and 3.13, standard library only for the ordinary diagnostic. Optional syntax observation uses an already installed, trusted Node executable; no installation or dependency fetching. Python 3.11 has not been verified for this optional utility.

The operator supplies stable authorized input; only the actual fixed entry digest is added to the supplied exact asset roster in memory. Example manifest (replace the digest with actual SHA-256):

```json
{"entry":"draft/index.html","expected_lang":"en","assets":{"draft/media/picture.png":"<sha256>"}}
```

Run the files from the utility directory against an authorized local `draft` directory and caller-confirmed manifest outside the output directory:

```sh
python -B prefinal.py --root "$DRAFT" --supply-manifest "$SUPPLY"
# Optional syntax-only observation:
python -B prefinal.py --root "$DRAFT" --supply-manifest "$SUPPLY" --inline-script-syntax
python -B -m unittest discover -p 'test_*.py'
```

Keep the helper directory immutable: use the documented CLI with `python -B` (or set `PYTHONDONTWRITEBYTECODE=1` for that invocation). Plain Python execution or imports may create `__pycache__` beside the helper modules. Do not import or compile them in the immutable author scope. This prevents ordinary automatic bytecode cache writes only; it is not a general filesystem enforcement mechanism.

The receipt independently records entry digest/byte count, existing literal scope diagnostic, and explicit HTML primary language declaration (en or ko). Unicode writing-system counts and excerpts are lexical advisories only, not inferred/rendered language. No mandatory ratio; legitimate mixed copy is allowed. For optional syntax observation, one supported closed inline classic script is checked once via trusted Node `--check --input-type=commonjs -` using stdin, bounded 256 KB and 3 seconds, empty environment and no shell. It parses only; never executes JavaScript, imports, URLs or a module graph. Script contexts/types/attributes outside the narrow supported subset, multiple scripts, unavailable Node, timeouts and unclassified diagnostics remain LIMITED. Node grammar/version is not browser validity; a positive parse cannot establish runtime correctness or upgrade legacy script HOLD.

| Overall | Exit | Meaning |
|---|---:|---|
| CHECKED_IN_SCOPE | 0 | No observed issue in the bounded checks. |
| NEEDS_FIX | 1 | Observed literal REJECT, entry/declared-language defect, or opt-in attributable Node syntax error. |
| LIMITED | 2 | Observation incomplete; no known defect. |
| INPUT_HOLD | 2 | Invalid/missing operator input or unstable entry. |

Do not remove legitimate authored assets or behavior solely to satisfy a diagnostic. An unlisted dependency is a scope diagnostic, not inherent task failure or a reason to broaden the manifest; required legitimate authored dependencies need separate operator review. A known rejection dominates HOLD. This utility grants no read/execute authority or rights, does no network or rewrite, is not a security boundary against unstable/tampered inputs, and does not establish browser safety, complete dependencies, accessibility, behavior, visual quality, or model improvement.

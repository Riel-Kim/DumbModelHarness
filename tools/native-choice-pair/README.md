# Native choice pair

Use this optional build-time helper when **one choice from each of two groups** determines a text result. The output uses native radio buttons and CSS `:has()`; it needs no client JavaScript, network requests or third-party packages. It does not choose a layout for the surrounding page.

## Try it

From this directory, with Python 3.10 or newer:

```sh
python example.py > example.html
python -m unittest -v test_choice_pair
```

Open `example.html` in a browser that supports `:has()`. Choose **Silver** and **Far gate**: “Bin B, lower shelf.” should be the only visible bin. With fewer than two choices, the notice and result label remain visible but no result row is shown.

## Build

```python
from choice_pair import ChoiceDocument

doc = ChoiceDocument(facts_bytes)  # exact UTF-8 JSON bytes supplied by the author
part = doc.choice_pair("bench", "sorter", instance_label="Practice sorter")
```

Use **one** `ChoiceDocument` per output page. Put `part.html` outside a form and include `part.css` in the same document. Keep each instance ID and meaningful context label distinct; reusing the visible section heading as the context label works well. Reserve `cp-` IDs, radio names and classes; host styles must not hide controls or override result visibility. Nothing is submitted or saved by the helper. All row text ships in the page source, including rows not currently displayed.

## Input contract

[`example.json`](example.json) is a complete 2 × 2 table. The document is at most 256 KiB and has exactly one key, `tables`, with 1–16 tables. Rejects include unknown keys, duplicate JSON keys and numeric values.

| Object | Exact fields and constraints |
| --- | --- |
| Table | `id`, `groups` (exactly two), `resultLabel`, `notice`, `results`. Table IDs must be unique. |
| Group | `id`, `legend`, `options` (2–8). Group IDs must be unique in their table. |
| Option | `id`, `label`. IDs and exact label strings must be unique within the group. |
| Result | `id`, `when`, `text`. Row IDs must be unique in the table. `when` maps **both group IDs** to an option ID from that group. Supply exactly one row for every pair (4–64 rows). |

IDs, including the host's instance ID, match `[a-z][a-z0-9-]{0,47}`. Text fields and the required `instance_label` are nonblank single-line strings up to 2,048 characters; the helper escapes them for HTML. Invalid contracts raise `ContractError`. It rejects same-role group/status name collisions across its own instances after ignoring format characters, folding whitespace and case, and normalizing to NFC. This comparison does **not** guarantee intelligible or visibly distinct names: choose concrete labels yourself.

## Boundaries

The included tests inspect generated markup and CSS bindings; they do not run a browser or grade visual design. A separate two-instance Chrome fixture preserved the expected result for all 36 completed pair combinations at desktop width and in a 390 px nested viewport. Label clicks and keyboard selection were observed, and its eight group/status names were distinct in the browser accessibility tree. That observation does not establish behavior in other hosts or browsers.

Verify focus, text wrapping, and keyboard and assistive-technology behavior in the final host page. Status markup alone does not establish what a screen reader will speak. The helper does not authenticate data, audit the host or provide a general sandbox.

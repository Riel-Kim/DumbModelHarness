# Optional subject-aware palette choices

The catalog retains its deterministic default when the caller does not explicitly opt into approved palette choices. A palette is composed of seven complete semantic roles: canvas, surface, ink, muted, accent, accent_ink, and border. All candidates must satisfy the existing nominal text/solid contrast checks. This does not certify actual composite contrast or beauty.

For an approved original local raster, explicitly provide the brief's declared asset ID, asset root and known expected SHA-256. The optional sampler uses Pillow if already available, reads bounded decoder RGB samples from the authorized exact art, and offers supported light/dark (and, where distinct, additional) whole-role alternatives. The report distinguishes observed colors from derived contrast-adjusted role assignments. It neither contacts a generator nor automatically approves, applies or ranks the suggestions.

```sh
python -m dmh palette input.brief.json --assets /absolute/path/to/pack --asset-id hero --expected-sha256 EXACT_ASSET_SHA256 > palette-report.json
```

A controller may instead supply a complete, explicit owner palette as JSON using `--theme-roles roles.json`. That mode does not read image files or silently replace the approved colors. Invalid/unavailable reports remain explicit; they cannot be turned into an approved palette by the actor.

After reviewing the actual report, the controller explicitly approves a nonempty subset of its returned IDs and a default ID. For example, where the report actually contains both `art_light` and `art_dark`:

```python
import json
from pathlib import Path
from dmh.palette_selection import build_palette_selection

brief = json.loads(Path("input.brief.json").read_text(encoding="utf-8"))
report = json.loads(Path("palette-report.json").read_text(encoding="utf-8"))
selection = build_palette_selection(
    brief, report, ["art_light", "art_dark"], default_id="art_light"
)
with Path("palette-approved.json").open("x", encoding="utf-8") as out:
    json.dump({
        "schema": "dmh.palette_approval_input.v1",
        "selection": selection,
        "report": report,
    }, out, ensure_ascii=False, indent=2)
```

Use the actual chosen IDs; the explicit-owner mode has only `owner_supplied`. This file belongs to the trusted controller and must not be provided to the actor. Freeze it alongside the brief:

```sh
python -m dmh freeze input.brief.json --palette-selection palette-approved.json --frame-out frame.json > actor-packet.json
```

The optional font root, if selected by the owner, is still required independently. The actor receives only the approved compact packet and exact brief. It chooses an offered geometry ID and optionally switches an entire palette by its offered ID, e.g.:

```json
{"choice_id":"p1","overrides":{"theme":{"palette_id":"art_dark"}}}
```

Omitting the palette override uses the approved default. For the explicit paired intro/gallery rail card, the chosen palette is locked; an alternate approved palette may remain available for ordinary sibling cards. In a choice card, `theme.palette_id` is a reference into the displayed palette table. Only an explicit approved-palette domain in `theme_domains.palette_id` permits that key inside `overrides.theme`; ordinary unapproved packets allow the listed role-map palette override, not the card's display reference. Raw role-level color overrides are refused in this opt-in branch; the complete palette is selected atomically. The geometry roster is not multiplied by color variants. Exact report, normalized brief, approval membership and frozen frame are bound and rechecked locally. This is not independent proof that the report was approved by a human, that the final page has adequate composite contrast, or that a model produces better designs.

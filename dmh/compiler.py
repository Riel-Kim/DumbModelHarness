"""Scoped static HTML/CSS compiler for the v1 validated brief and recipe.

No I/O, remote resources, model-supplied markup, or runtime scripts. Geometry
parameters are design priors, not fixed heights: real content may grow in flow.
"""
from __future__ import annotations

from html import escape
from math import cos, hypot, radians, sin
from typing import Any

from .contract import ContractError, validate_brief, validate_recipe
from .font_css import font_role_weights, font_stacks, font_style_block
from .font_pack import get_font_pack_manifest


def _e(value: str) -> str:
    return escape(value, quote=True)


def _number(value: int | float) -> str:
    # The contract has already rejected non-finite and out-of-range values.
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


def _percent(value: int | float) -> str:
    return _number(value * 100) + "%"


def _treatment_classes(recipe: dict[str, Any], target: str) -> str:
    return "".join(
        " dmh-t-" + item["id"].replace("_", "-")
        for item in recipe["treatments"] if item["target"] == target
    )


def _font_values(locale: str, font_pair: str) -> tuple[str, str]:
    # The opt-in role aliases are exact local manifest faces; their actual
    # file identity and runtime selection are separately qualified.
    if get_font_pack_manifest(font_pair) is not None:
        return font_stacks(font_pair)
    # This is a fallback stack, not a claim that any named face is installed.
    if locale == "ko":
        body = ('"Apple SD Gothic Neo","Malgun Gothic","Noto Sans CJK KR",'
                'system-ui,-apple-system,"Segoe UI",sans-serif')
        editorial = '"AppleMyungjo","Batang","Noto Serif CJK KR",serif'
    else:
        body = 'system-ui,-apple-system,"Segoe UI",Arial,sans-serif'
        editorial = 'Georgia,"Times New Roman",serif'
    return body, editorial if font_pair == "system_editorial" else body


def _variables(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """Generate numeric/enum CSS tokens from validated data only."""
    theme = recipe["theme"]
    hero, adjacent = recipe["hero"], recipe["adjacent"]
    hk, ak = hero["knobs"], adjacent["knobs"]
    body_font, display_font = _font_values(brief["locale"], theme["font_pair"])
    properties = [
        ("--dmh-" + name.replace("_", "-"), theme["palette"][name])
        for name in ("canvas", "surface", "ink", "muted", "accent",
                     "accent_ink", "border")
    ]
    properties += [("--dmh-body-font", body_font), ("--dmh-display-font", display_font)]
    if hero["layout"] == "axis_stack":
        properties += [
            ("--dmh-axis-width", _percent(hk["text_width"])),
            ("--dmh-stage-height", _number(hk["stage_height"] * 100) + "vh"),
        ]
    elif hero["layout"] == "intro_panorama":
        properties += [
            ("--dmh-panorama-wrap", _percent(hk["wrap_width"])),
            ("--dmh-panorama-gap", _number(hk["intro_gap_px"]) + "px"),
        ]
    elif hero["layout"] == "intro_gallery_rail":
        # Both regions read this single validated fraction and its complement.
        rail = hk["rail_ratio"]
        properties += [
            ("--dmh-rail-lead-fr", _number(rail * 100) + "fr"),
            ("--dmh-rail-main-fr", _number((1 - rail) * 100) + "fr"),
        ]
    else:
        lead = hk["lead_weight"]
        properties += [
            ("--dmh-hero-lead-fr", _number(lead) + "fr"),
            ("--dmh-hero-other-fr", _number(1 - lead) + "fr"),
            ("--dmh-hero-gap", _percent(hk["gap_w"])),
            ("--dmh-media-ratio", _number(hk["media_aspect"])),
        ]
    if hero["variant"] == "ornament" and hero["layout"] == "split":
        scene_width = min(1.0, (60 / 46) / hk["media_aspect"])
        properties.append(("--dmh-ornament-scene-width", _percent(scene_width)))
    if adjacent["layout"] == "ruled_ledger":
        properties += [
            ("--dmh-ledger-label-fr", _number(ak["label_weight"]) + "fr"),
            ("--dmh-ledger-value-fr", _number(1 - ak["label_weight"]) + "fr"),
            ("--dmh-row-pad", _number(ak["row_pad_px"]) + "px"),
        ]
    elif adjacent["layout"] in {"intro_gallery_rail", "ordered_stream"}:
        # Both fixed profiles have no independently editable adjacent geometry.
        pass
    elif adjacent["layout"] == "evidence_grid" and adjacent["variant"] == "mixed":
        # Per-row track count and any singleton image ratio are derived from
        # the exact ordered role roster below, not additional actor knobs.
        properties.append(("--dmh-mixed-gap", _number(ak["gap_px"]) + "px"))
    elif adjacent["layout"] == "evidence_grid":
        columns = ak["columns"]
        feature = ak["feature_weight"]
        # Avoid reserving empty columns for a brief with fewer entries.
        actual_columns = min(columns, len(adjacent["evidence_ids"]))
        properties += [
            ("--dmh-grid-columns", str(max(1, actual_columns))),
            ("--dmh-grid-gap", _number(ak["gap_px"]) + "px"),
            ("--dmh-feature-fr", _number(feature) + "fr"),
            ("--dmh-siblings-fr", _number(max(1, actual_columns - 1)) + "fr"),
            ("--dmh-sibling-columns", str(max(1, actual_columns - 1))),
        ]
    else:
        lead = ak["lead_weight"]
        properties += [
            ("--dmh-adjacent-lead-fr", _number(lead) + "fr"),
            ("--dmh-adjacent-other-fr", _number(1 - lead) + "fr"),
            ("--dmh-adjacent-gap", _percent(ak["gap_w"])),
        ]
    return ";".join(name + ":" + value for name, value in properties) + ";"


# Every rule targets the generated region. The ordinary standalone page shell
# needs only a margin reset on its body; no global styling is in the fragment.
_CSS = """
[data-dmh-root] {
  --dmh-inline:clamp(20px,5.3vw,86px);
  --dmh-hero-pad:clamp(64px,8.2vw,132px);
  --dmh-section-pad:clamp(54px,6.6vw,106px);
  --dmh-copy-gap:22px;
  --dmh-title:clamp(2.65rem,6.3vw,6.4rem);
  --dmh-subtitle:clamp(1.95rem,4vw,4rem);
  --dmh-body:clamp(1rem,1.4vw,1.2rem);
  display:block;
  width:100%;
  min-width:0;
  margin:0;
  color:var(--dmh-ink);
  background:var(--dmh-canvas);
  font-family:var(--dmh-body-font);
  font-size:16px;
  line-height:1.6;
  overflow-wrap:anywhere;
  text-align:start;
}
[data-dmh-root], [data-dmh-root] * { box-sizing:border-box; }
[data-dmh-root] [hidden] { display:none !important; }
[data-dmh-root] .dmh-inner {
  width:min(100%,1280px);
  min-width:0;
  margin-inline:auto;
}
[data-dmh-root] section {
  min-width:0;
  scroll-margin-top:clamp(12px,4vh,40px);
}
[data-dmh-root] h1,
[data-dmh-root] h2,
[data-dmh-root] h3,
[data-dmh-root] p,
[data-dmh-root] figure { margin:0; }
[data-dmh-root] h1, [data-dmh-root] h2 {
  font-family:var(--dmh-display-font);
  font-weight:650;
  letter-spacing:-.035em;
  line-height:1.08;
  overflow-wrap:anywhere;
  text-wrap:balance;
}
[data-dmh-root] h1 { font-size:var(--dmh-title); }
[data-dmh-root] h2 { font-size:var(--dmh-subtitle); }
[data-dmh-root] h3 {
  font-weight:670;
  font-size:clamp(1.1rem,2.1vw,1.5rem);
  letter-spacing:-.015em;
  line-height:1.25;
}
[data-dmh-root][lang="ko"] {
  /* Prefer Korean eojeol boundaries. The existing anywhere fallback lets
     unusually long unbroken input grow/reflow rather than clip. */
  word-break:keep-all;
  overflow-wrap:anywhere;
}
[data-dmh-root][lang="ko"] h1,
[data-dmh-root][lang="ko"] h2 { letter-spacing:-.025em; line-height:1.17; }
[data-dmh-root][lang="ko"] .dmh-lead,
[data-dmh-root][lang="ko"] .dmh-adjacent-lead,
[data-dmh-root][lang="ko"] .dmh-evidence-body,
[data-dmh-root][lang="ko"] .dmh-fact-body {
  text-wrap:pretty;
}
[data-dmh-root] p {
  white-space:pre-line;
  overflow-wrap:anywhere;
}
[data-dmh-root] a { color:inherit; }
[data-dmh-root] a:focus-visible {
  outline:3px solid var(--dmh-ink);
  outline-offset:4px;
}
[data-dmh-root].dmh-density-calm {
  --dmh-hero-pad:clamp(78px,10vw,154px);
  --dmh-section-pad:clamp(64px,8vw,124px);
  --dmh-copy-gap:28px;
}
[data-dmh-root].dmh-density-compact {
  --dmh-hero-pad:clamp(42px,5.7vw,90px);
  --dmh-section-pad:clamp(42px,5.3vw,82px);
  --dmh-copy-gap:16px;
}
[data-dmh-root].dmh-font-system-editorial h1,
[data-dmh-root].dmh-font-system-editorial h2 {
  font-weight:400;
  letter-spacing:-.04em;
  line-height:1.06;
}
[data-dmh-root][lang="ko"].dmh-font-system-editorial h1,
[data-dmh-root][lang="ko"].dmh-font-system-editorial h2 {
  line-height:1.16;
  letter-spacing:-.02em;
}
[data-dmh-root] .dmh-hero {
  background:var(--dmh-canvas);
  color:var(--dmh-ink);
  padding:var(--dmh-hero-pad) var(--dmh-inline);
}
[data-dmh-root] .dmh-hero-axis-stack {
  display:grid;
  align-content:center;
  min-height:var(--dmh-stage-height,78vh);
}
[data-dmh-root] .dmh-axis-content {
  width:var(--dmh-axis-width,60%);
  min-width:0;
  max-width:100%;
}
[data-dmh-root] .dmh-align-center .dmh-axis-content {
  margin-inline:auto;
  text-align:center;
}
[data-dmh-root] .dmh-align-start .dmh-axis-content { margin-inline:0 auto; }
[data-dmh-root] .dmh-hero-split .dmh-inner {
  display:grid;
  grid-template-columns:minmax(0,var(--dmh-hero-lead-fr, .5fr))
                        minmax(0,var(--dmh-hero-other-fr, .5fr));
  gap:var(--dmh-hero-gap,5%);
  align-items:center;
}
[data-dmh-root] .dmh-hero-split.dmh-align-start .dmh-inner { align-items:start; }
[data-dmh-root] .dmh-hero-split h1 { font-size:clamp(2.6rem,5.4vw,5.45rem); }
[data-dmh-root] .dmh-claim, [data-dmh-root] .dmh-secondary-slot {
  min-width:0;
}
[data-dmh-root] .dmh-claim {
  display:flex;
  flex-direction:column;
  align-items:flex-start;
  gap:var(--dmh-copy-gap);
}
[data-dmh-root] .dmh-align-center .dmh-axis-content .dmh-claim {
  align-items:center;
}
[data-dmh-root] .dmh-lead {
  max-width:62ch;
  font-size:var(--dmh-body);
  color:var(--dmh-muted);
  line-height:1.67;
}
[data-dmh-root] .dmh-hero-split.dmh-variant-text .dmh-secondary-slot {
  display:grid;
  gap:20px;
  border-block-start:1px solid var(--dmh-border);
  padding-block-start:clamp(18px,3vw,40px);
  align-self:center;
}
[data-dmh-root] .dmh-hero-split.dmh-variant-text .dmh-secondary-slot .dmh-lead {
  color:var(--dmh-ink);
  font-size:clamp(1.2rem,2.3vw,2rem);
  line-height:1.47;
  max-width:36ch;
}
[data-dmh-root] .dmh-actions {
  display:flex;
  flex-wrap:wrap;
  align-items:center;
  gap:12px;
  min-width:0;
  max-width:100%;
  margin-block-start:8px;
}
[data-dmh-root] .dmh-align-center .dmh-axis-content .dmh-actions {
  justify-content:center;
}
[data-dmh-root] .dmh-action {
  display:inline-flex;
  align-items:center;
  justify-content:center;
  max-width:100%;
  min-width:0;
  min-height:48px;
  padding:11px clamp(18px,2.2vw,30px);
  font-weight:650;
  font-size:.98rem;
  line-height:1.4;
  text-align:center;
  text-decoration:none;
  white-space:normal;
  overflow-wrap:anywhere;
  border:1px solid var(--dmh-ink);
  border-radius:4px;
}
[data-dmh-root] .dmh-action-primary {
  color:var(--dmh-accent-ink);
  background:var(--dmh-accent);
  border-color:var(--dmh-accent);
}
[data-dmh-root] .dmh-action-secondary {
  color:var(--dmh-ink);
  background:var(--dmh-canvas);
}
[data-dmh-root] .dmh-action:hover { text-decoration:underline; text-underline-offset:.2em; }
[data-dmh-root] .dmh-axis-extra {
  margin-block-start:clamp(38px,5.8vw,84px);
  width:100%;
  min-width:0;
}
[data-dmh-root] .dmh-hero-media {
  display:grid;
  place-items:center;
  width:100%;
  min-width:0;
  background:var(--dmh-surface);
  isolation:isolate;
}
[data-dmh-root] .dmh-hero-split .dmh-hero-media {
  aspect-ratio:var(--dmh-media-ratio,1.4);
}
[data-dmh-root] .dmh-hero-media img {
  display:block;
  width:100%;
  max-width:100%;
  height:auto;
  object-fit:contain;
}
[data-dmh-root] .dmh-hero-split .dmh-hero-media img {
  height:100%;
  min-height:0;
  min-width:0;
  aspect-ratio:auto;
  object-fit:contain;
}
[data-dmh-root] .dmh-axis-extra .dmh-hero-media {
  max-width:min(100%,1000px);
  margin-inline:auto;
}
[data-dmh-root] .dmh-fact-excerpt {
  display:flex;
  flex-direction:column;
  gap:14px;
  background:var(--dmh-surface);
  color:var(--dmh-ink);
  border-block-start:3px solid var(--dmh-accent);
  padding:clamp(24px,4vw,52px);
  min-width:0;
}
[data-dmh-root] .dmh-fact-excerpt .dmh-fact-title {
  font-family:var(--dmh-body-font);
  color:var(--dmh-ink);
  font-size:clamp(1.4rem,2.5vw,2.05rem);
  font-weight:650;
  line-height:1.25;
  letter-spacing:-.015em;
}
[data-dmh-root] .dmh-fact-excerpt p { color:var(--dmh-muted); font-size:var(--dmh-body); }
[data-dmh-root] .dmh-fact-excerpt .dmh-excerpt-context { font-size:.88rem; font-weight:620; }
[data-dmh-root] .dmh-fact-excerpt .dmh-label { color:var(--dmh-ink); font-weight:650; }
[data-dmh-root] .dmh-axis-extra .dmh-fact-excerpt {
  max-width:720px;
  margin-inline:auto;
}
[data-dmh-root] .dmh-adjacent {
  background:var(--dmh-surface);
  color:var(--dmh-ink);
  padding:var(--dmh-section-pad) var(--dmh-inline);
}
[data-dmh-root] .dmh-adjacent-intro {
  min-width:0;
  margin-block-end:clamp(30px,4.3vw,64px);
  display:grid;
  gap:15px;
}
[data-dmh-root] .dmh-adjacent-intro h2 { max-width:23ch; }
[data-dmh-root] .dmh-adjacent-lead {
  max-width:60ch;
  color:var(--dmh-muted);
  font-size:var(--dmh-body);
}
[data-dmh-root] .dmh-evidence {
  min-width:0;
  color:var(--dmh-ink);
}
[data-dmh-root] .dmh-evidence-copy {
  display:grid;
  gap:9px;
  min-width:0;
}
[data-dmh-root] .dmh-evidence-body {
  font-size:1rem;
  color:var(--dmh-muted);
  line-height:1.65;
}
[data-dmh-root] .dmh-label {
  color:var(--dmh-ink);
  font-size:.94rem;
  font-weight:620;
  line-height:1.5;
}
[data-dmh-root] .dmh-evidence-media {
  display:block;
  min-width:0;
  width:100%;
  background:var(--dmh-canvas);
}
[data-dmh-root] .dmh-evidence-media img {
  display:block;
  width:100%;
  height:auto;
  max-width:100%;
  object-fit:contain;
}
[data-dmh-root] .dmh-ledger {
  border-block-start:1px solid var(--dmh-border);
  width:100%;
}
[data-dmh-root] .dmh-ledger .dmh-evidence {
  display:grid;
  grid-template-columns:minmax(0,var(--dmh-ledger-label-fr,.33fr))
                        minmax(0,var(--dmh-ledger-value-fr,.67fr));
  gap:clamp(14px,4vw,54px);
  align-items:baseline;
  border-block-end:1px solid var(--dmh-border);
  padding-block:var(--dmh-row-pad,24px);
}
[data-dmh-root] .dmh-ledger h3 {
  font-size:clamp(1.05rem,1.7vw,1.35rem);
}
[data-dmh-root] .dmh-ledger .dmh-evidence-copy { gap:6px; }
[data-dmh-root] .dmh-ledger .dmh-label {
  font-size:1rem;
  font-weight:700;
  font-variant-numeric:tabular-nums;
}
[data-dmh-root] .dmh-evidence-grid {
  display:grid;
  grid-template-columns:repeat(var(--dmh-grid-columns,2),minmax(0,1fr));
  align-items:start;
  gap:var(--dmh-grid-gap,20px);
}
[data-dmh-root] .dmh-evidence-grid.dmh-grid-featured {
  grid-template-columns:minmax(0,var(--dmh-feature-fr,1fr))
                        minmax(0,var(--dmh-siblings-fr,1fr));
  align-items:start;
}
[data-dmh-root] .dmh-grid-siblings {
  display:grid;
  grid-template-columns:repeat(var(--dmh-sibling-columns,1),minmax(0,1fr));
  align-items:start;
  gap:var(--dmh-grid-gap,20px);
  min-width:0;
}
[data-dmh-root] .dmh-evidence-grid .dmh-evidence {
  display:flex;
  flex-direction:column;
  gap:18px;
  border-block-start:1px solid var(--dmh-border);
  padding-block-start:14px;
}
[data-dmh-root] .dmh-evidence-grid .dmh-evidence-image {
  border-block-start:0;
  padding-block-start:0;
}
[data-dmh-root] .dmh-evidence-grid .dmh-evidence-image .dmh-evidence-copy {
  padding:0 2px 12px;
}
[data-dmh-root] .dmh-evidence-grid .dmh-evidence-featured h3 {
  font-size:clamp(1.35rem,2.6vw,2rem);
}
[data-dmh-root] .dmh-adjacent-split .dmh-inner {
  display:grid;
  grid-template-columns:minmax(0,var(--dmh-adjacent-lead-fr,.5fr))
                        minmax(0,var(--dmh-adjacent-other-fr,.5fr));
  gap:var(--dmh-adjacent-gap,4%);
  align-items:start;
}
[data-dmh-root] .dmh-adjacent-split .dmh-adjacent-intro {
  margin-block-end:0;
}
[data-dmh-root] .dmh-evidence-stream {
  display:grid;
  gap:clamp(18px,3vw,38px);
  min-width:0;
}
[data-dmh-root] .dmh-evidence-stream .dmh-evidence {
  display:grid;
  gap:16px;
  padding-block:18px 2px;
  border-block-start:1px solid var(--dmh-border);
}
[data-dmh-root] .dmh-evidence-stream .dmh-evidence-image {
  border-block-start:0;
  padding-block:0;
}
[data-dmh-root] .dmh-t-subject-slot .dmh-hero-media,
[data-dmh-root] .dmh-t-subject-slot .dmh-evidence-media {
  outline:1px solid var(--dmh-border);
  outline-offset:-1px;
}
[data-dmh-root] .dmh-t-editorial-type h1,
[data-dmh-root] .dmh-t-editorial-type h2 {
  letter-spacing:-.055em;
  line-height:1.02;
}
[data-dmh-root][lang="ko"] .dmh-t-editorial-type h1,
[data-dmh-root][lang="ko"] .dmh-t-editorial-type h2 {
  letter-spacing:-.03em;
  line-height:1.14;
}
[data-dmh-root] .dmh-adjacent.dmh-t-quiet-seam {
  border-block-start:1px solid var(--dmh-border);
  padding-block-start:calc(var(--dmh-section-pad) + 18px);
}
[data-dmh-root] .dmh-hero-split.dmh-t-ink-outline .dmh-secondary-slot {
  outline:1.5px solid var(--dmh-ink);
  outline-offset:-1.5px;
}
[data-dmh-root] .dmh-hero-split.dmh-t-ink-outline.dmh-variant-text .dmh-secondary-slot {
  padding:clamp(20px,3.5vw,44px);
  border:0;
}
[data-dmh-root] .dmh-t-ink-outline .dmh-ledger {
  border:1.5px solid var(--dmh-ink);
  padding-inline:clamp(14px,3vw,32px);
}
[data-dmh-root] .dmh-t-ink-outline .dmh-ledger .dmh-evidence:last-child {
  border-block-end:0;
}
[data-dmh-root] .dmh-t-ink-outline .dmh-evidence-grid .dmh-evidence,
[data-dmh-root] .dmh-t-ink-outline .dmh-evidence-stream .dmh-evidence {
  border:1.5px solid var(--dmh-ink);
  padding:clamp(14px,2.2vw,25px);
}
@media (max-width:900px) {
  [data-dmh-root] .dmh-evidence-grid {
    grid-template-columns:repeat(2,minmax(0,1fr));
  }
  [data-dmh-root] .dmh-evidence-grid.dmh-grid-featured {
    grid-template-columns:minmax(0,var(--dmh-feature-fr,1fr)) minmax(0,1fr);
  }
  [data-dmh-root] .dmh-grid-siblings { grid-template-columns:minmax(0,1fr); }
  [data-dmh-root] .dmh-evidence-grid.dmh-grid-single { grid-template-columns:minmax(0,1fr); }
}
@media (max-width:740px) {
  [data-dmh-root] {
    --dmh-inline:clamp(16px,5.2vw,34px);
    --dmh-title:clamp(2.3rem,9.2vw,3.75rem);
    --dmh-subtitle:clamp(1.85rem,7vw,2.9rem);
  }
  [data-dmh-root] .dmh-hero-axis-stack { min-height:0; }
  [data-dmh-root] .dmh-axis-content { width:100%; }
  [data-dmh-root] .dmh-hero-split .dmh-inner,
  [data-dmh-root] .dmh-adjacent-split .dmh-inner {
    grid-template-columns:minmax(0,1fr);
    gap:clamp(26px,5vw,44px);
  }
  [data-dmh-root] .dmh-hero-split h1 { font-size:var(--dmh-title); }
  [data-dmh-root] .dmh-hero-split .dmh-hero-media {
    aspect-ratio:auto;
  }
  [data-dmh-root] .dmh-hero-split .dmh-hero-media img { height:auto; }
  [data-dmh-root] .dmh-adjacent-split .dmh-adjacent-intro { margin:0; }
  [data-dmh-root] .dmh-ledger .dmh-evidence {
    grid-template-columns:minmax(0,1fr);
    gap:8px;
  }
  [data-dmh-root] .dmh-evidence-grid,
  [data-dmh-root] .dmh-evidence-grid.dmh-grid-featured,
  [data-dmh-root] .dmh-grid-siblings { grid-template-columns:minmax(0,1fr); }
}
@media (max-width:380px) {
  [data-dmh-root] .dmh-actions { align-items:stretch; width:100%; }
  [data-dmh-root] .dmh-action { flex:1 1 100%; }
}
@media (prefers-reduced-motion:reduce) {
  [data-dmh-root], [data-dmh-root] * {
    scroll-behavior:auto !important;
    animation:none !important;
    transition:none !important;
  }
}
"""


# Only an intro_panorama recipe receives this additional CSS. Old
# recipes therefore retain byte-for-byte the original M1 generated CSS.
_PANORAMA_CSS = """
[data-dmh-root] .dmh-hero-intro-panorama {
  --dmh-panorama-pad:clamp(38px,5.2vw,84px);
  padding:var(--dmh-panorama-pad) 0;
}
[data-dmh-root].dmh-density-calm .dmh-hero-intro-panorama {
  --dmh-panorama-pad:clamp(48px,6.3vw,100px);
}
[data-dmh-root].dmh-density-compact .dmh-hero-intro-panorama {
  --dmh-panorama-pad:clamp(30px,4.2vw,66px);
}
[data-dmh-root] .dmh-hero-intro-panorama .dmh-inner {
  width:min(var(--dmh-panorama-wrap,90%),1440px);
  min-width:0;
  margin-inline:auto;
}
[data-dmh-root] .dmh-panorama-intro {
  min-width:0;
  margin-block-end:var(--dmh-panorama-gap,36px);
}
[data-dmh-root] .dmh-panorama-intro h1 {
  font-size:clamp(2.4rem,4.8vw,4.75rem);
}
[data-dmh-root] .dmh-panorama-center .dmh-panorama-intro {
  max-width:min(100%,820px);
  margin-inline:auto;
  text-align:center;
}
[data-dmh-root] .dmh-panorama-center .dmh-claim {
  align-items:center;
}
[data-dmh-root] .dmh-panorama-center .dmh-actions {
  justify-content:center;
}
[data-dmh-root] .dmh-panorama-center .dmh-panorama-intro h1 {
  font-size:clamp(2.5rem,5vw,4.9rem);
}
[data-dmh-root] .dmh-panorama-split-decision .dmh-panorama-intro {
  display:grid;
  grid-template-columns:minmax(0,.56fr) minmax(0,.44fr);
  gap:clamp(18px,4.5%,64px);
  align-items:end;
}
[data-dmh-root] .dmh-panorama-decision {
  min-width:0;
  display:flex;
  flex-direction:column;
  align-items:flex-start;
  gap:16px;
}
[data-dmh-root] .dmh-hero-intro-panorama .dmh-hero-media {
  display:block;
  width:100%;
  max-width:100%;
  min-width:0;
}
[data-dmh-root] .dmh-hero-intro-panorama .dmh-hero-media img {
  display:block;
  width:100%;
  height:auto;
  max-width:100%;
  object-fit:contain;
}
@media (max-width:740px) {
  [data-dmh-root] .dmh-hero-intro-panorama .dmh-inner {
    width:calc(100% - var(--dmh-inline) - var(--dmh-inline));
  }
  [data-dmh-root] .dmh-panorama-intro {
    margin-block-end:clamp(24px,var(--dmh-panorama-gap,36px),40px);
  }
  [data-dmh-root] .dmh-panorama-split-decision .dmh-panorama-intro {
    grid-template-columns:minmax(0,1fr);
    align-items:start;
    gap:20px;
  }
  [data-dmh-root] .dmh-panorama-intro h1,
  [data-dmh-root] .dmh-panorama-center .dmh-panorama-intro h1 {
    font-size:var(--dmh-title);
  }
}
"""


# Only the explicit ordered instructions profile gets consistent copy-first
# rows. Its evidence grid class retains the normal copy/figure presentation.
_ORDERED_STREAM_CSS = """
[data-dmh-root] .dmh-adjacent-ordered-stream.dmh-variant-image .dmh-evidence-grid {
  grid-template-columns:minmax(0,1fr);
  gap:clamp(24px,4vw,56px);
}
[data-dmh-root] .dmh-adjacent-ordered-stream.dmh-variant-image .dmh-evidence-grid > .dmh-evidence-image {
  display:grid;
  grid-template-columns:minmax(0,1fr);
  align-items:center;
  gap:clamp(20px,4vw,54px);
  border-block-start:1px solid var(--dmh-border);
  padding-block-start:clamp(16px,3vw,36px);
}
@media (min-width:741px) {
  [data-dmh-root] .dmh-adjacent-ordered-stream.dmh-variant-image .dmh-evidence-grid > .dmh-evidence-image {
    grid-template-columns:minmax(0,1fr) minmax(0,1fr);
  }
}
"""


# Align the split intro's headline at the start of its existing decision band.
# Centered panoramas and all unrelated layouts retain their exact CSS bytes.
_PANORAMA_SPLIT_TITLE_CSS = """
[data-dmh-root] .dmh-panorama-split-decision .dmh-panorama-intro > .dmh-claim { align-self:start; }
"""


# Mixed evidence respects the actual source modality and the owner order.
# Contiguous same-modality runs are broken into exact-size rows; singleton
# media is a whole-image editorial split, singleton text a compact reading
# rail. No absent image slot, placeholder, reordering or invented content.
_INTRO_GALLERY_RAIL_CSS = """
/* Shared text-only introduction and full-source three-record gallery. */
[data-dmh-root].dmh-intro-gallery-rail {
  --dmh-rail-inset:clamp(24px,4.2vw,64px);
  --dmh-rail-pad:clamp(20px,2.5vw,38px);
  --dmh-rail-top:clamp(52px,6vw,86px);
  --dmh-rail-bottom:clamp(40px,4.2vw,58px);
  --dmh-rail-proof-top:clamp(30px,3.5vw,48px);
  --dmh-rail-proof-bottom:clamp(44px,5.2vw,76px);
  display:flex;
  flex-direction:column;
  min-height:100vh;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail,
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail {
  padding:0 var(--dmh-rail-inset);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail {
  background:var(--dmh-canvas);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail {
  background:var(--dmh-surface);
  border-block-start:1px solid var(--dmh-border);
  flex:1 0 auto;
  display:flex;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail .dmh-inner,
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-inner {
  display:grid;
  grid-template-columns:minmax(0,var(--dmh-rail-lead-fr)) minmax(0,var(--dmh-rail-main-fr));
  align-items:stretch;
  gap:0;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-rail-copy {
  min-width:0;
  border-inline-end:1px solid var(--dmh-border);
  padding-inline-end:var(--dmh-rail-pad);
  margin:0;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail .dmh-rail-copy {
  padding-block:var(--dmh-rail-top) var(--dmh-rail-bottom);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail h1 {
  font-size:clamp(3rem,4.55vw,4.1rem);
  text-wrap:balance;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-rail-decision {
  min-width:0;
  padding:var(--dmh-rail-top) 0 var(--dmh-rail-bottom) var(--dmh-rail-pad);
  display:flex;
  flex-direction:column;
  align-items:flex-start;
  justify-content:center;
  gap:16px;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-rail-decision .dmh-lead {
  font-size:clamp(1.075rem,1.85vw,1.55rem);
  line-height:1.5;
  max-width:36ch;
  color:var(--dmh-ink);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-rail-decision .dmh-actions {
  margin-block-start:0;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-rail-copy {
  display:flex;
  flex-direction:column;
  align-items:flex-start;
  justify-content:flex-start;
  gap:16px;
  padding-block:var(--dmh-rail-proof-top) var(--dmh-rail-proof-bottom);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail h2 {
  font-size:clamp(1.95rem,3.2vw,2.75rem);
  text-wrap:pretty;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-adjacent-lead {
  max-width:32ch;
  line-height:1.65;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-grid {
  min-width:0;
  padding:var(--dmh-rail-proof-top) 0 var(--dmh-rail-proof-bottom) var(--dmh-rail-pad);
  grid-template-columns:repeat(3,minmax(0,1fr));
  gap:clamp(16px,1.8vw,24px);
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence {
  gap:15px;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media {
  display:grid;
  align-items:center;
  aspect-ratio:.9;
  background:var(--dmh-surface);
  outline:0;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media img {
  display:block;
  width:100%;
  height:auto;
  max-width:100%;
  object-fit:contain;
  outline:1px solid var(--dmh-border);
  outline-offset:-1px;
}
[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-copy {
  padding:0 0 12px;
  gap:6px;
}
@media (min-width:1061px) {
  [data-dmh-root].dmh-intro-gallery-rail[lang="en"].dmh-font-en-fraunces-dm .dmh-hero-intro-gallery-rail h1 {
    font-size:clamp(2.65rem,4.1vw,3.5rem);
  }
}
@media (max-width:1060px) {
  [data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail .dmh-inner,
  [data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-inner {
    grid-template-columns:minmax(0,1fr);
    gap:0;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-rail-copy {
    border-inline-end:0;
    padding-inline-end:0;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail .dmh-rail-copy {
    padding-block:clamp(48px,6vw,68px) 0;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail h1 {
    max-width:15ch;
    font-size:clamp(2.55rem,6.5vw,4.35rem);
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-rail-decision {
    padding:24px 0 clamp(32px,4.8vw,48px);
    gap:14px;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-rail-copy {
    padding-block:clamp(32px,4.8vw,44px) 24px;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-grid {
    padding-inline-start:0;
    padding-block-start:0;
  }
}
@media (max-width:740px) {
  [data-dmh-root].dmh-intro-gallery-rail {
    --dmh-rail-inset:clamp(18px,5.4vw,28px);
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-hero-intro-gallery-rail h1 {
    max-width:100%;
    font-size:clamp(2.3rem,9.2vw,3.7rem);
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-grid {
    grid-template-columns:minmax(0,1fr);
    gap:26px;
  }
  [data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media {
    aspect-ratio:auto;
  }
}
"""


_MIXED_GRID_CSS = """
[data-dmh-root] .dmh-mixed-grid {
  display:grid;
  min-width:0;
  gap:clamp(24px,3.4vw,46px);
  --dmh-mixed-single-height:clamp(240px,33vw,420px);
}
[data-dmh-root] .dmh-mixed-row {
  display:grid;
  min-width:0;
  grid-template-columns:repeat(var(--dmh-mixed-row-cols),minmax(0,1fr));
  align-items:start;
  gap:var(--dmh-mixed-gap);
}
[data-dmh-root] .dmh-mixed-row .dmh-evidence {
  display:grid;
  min-width:0;
  align-content:start;
  gap:clamp(12px,1.4vw,18px);
}
[data-dmh-root] .dmh-mixed-row-text .dmh-evidence {
  border-block-start:1px solid var(--dmh-border);
  padding-block-start:clamp(12px,1.4vw,18px);
}
[data-dmh-root] .dmh-mixed-row-media .dmh-evidence-media {
  display:grid;
  place-items:center;
  min-width:0;
}
[data-dmh-root] .dmh-mixed-row-media .dmh-evidence-media img {
  width:auto;
  height:auto;
  min-width:0;
  min-height:0;
  max-width:100%;
  max-height:clamp(220px,31vw,400px);
  object-fit:contain;
}
[data-dmh-root] .dmh-mixed-row-media .dmh-evidence-copy {
  border-block-start:1px solid var(--dmh-border);
  padding-block:clamp(10px,1.2vw,14px) 12px;
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence {
  display:grid;
  grid-template-columns:
    minmax(0,min(62%,calc(var(--dmh-mixed-single-height) * var(--dmh-mixed-single-ratio))))
    minmax(0,1fr);
  gap:clamp(22px,4vw,56px);
  align-items:center;
  align-content:normal;
  border-block-end:1px solid var(--dmh-border);
  padding-block-end:clamp(18px,2.4vw,34px);
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-media {
  place-items:start;
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-media img {
  width:100%;
  height:auto;
  max-height:var(--dmh-mixed-single-height);
  object-fit:contain;
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-copy {
  border-block-start:2px solid var(--dmh-accent);
  padding-block:clamp(14px,2vw,24px) 0;
  gap:clamp(10px,1.2vw,16px);
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media h3 {
  font-size:clamp(1.35rem,2.4vw,2rem);
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-body {
  max-width:42ch;
  font-size:clamp(1rem,1.25vw,1.125rem);
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-evidence-copy {
  display:grid;
  grid-template-columns:minmax(0,.38fr) minmax(0,.62fr);
  gap:8px clamp(20px,4vw,50px);
  align-items:start;
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text h3,
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-label {
  grid-column:1;
}
[data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-evidence-body {
  grid-column:2;
  grid-row:1/span 2;
  max-width:56ch;
}
[data-dmh-root] .dmh-t-ink-outline .dmh-mixed-grid .dmh-evidence {
  border:1.5px solid var(--dmh-ink);
  padding:clamp(14px,2.2vw,25px);
}
@media (max-width:740px) {
  [data-dmh-root] .dmh-mixed-row,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-evidence-copy {
    grid-template-columns:minmax(0,1fr);
    gap:clamp(12px,3vw,24px);
    align-items:start;
  }
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text h3,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-label,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-text .dmh-evidence-body {
    grid-column:auto;
    grid-row:auto;
  }
  [data-dmh-root] .dmh-mixed-row-media .dmh-evidence-media,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-media {
    place-items:center;
  }
  [data-dmh-root] .dmh-mixed-row-media .dmh-evidence-media img,
  [data-dmh-root] .dmh-mixed-row-single.dmh-mixed-row-media .dmh-evidence-media img {
    width:auto;
    height:auto;
    max-width:100%;
    max-height:min(82vh,760px);
  }
}
"""


# Native artwork is generated by the compiler only. All shapes are inert
# empty HTML elements; no SVG, remote assets, text, user CSS or script.
_ORNAMENT_CSS = """
[data-dmh-root] .dmh-ornament {
  display:grid;
  place-items:center;
  width:100%;
  min-width:0;
  pointer-events:none;
  user-select:none;
  isolation:isolate;
}
[data-dmh-root] .dmh-ornament-scene {
  position:relative;
  width:100%;
  min-width:0;
  aspect-ratio:60 / 46;
  overflow:hidden;
  isolation:isolate;
}
[data-dmh-root] .dmh-ornament-unit,
[data-dmh-root] .dmh-art-polygon {
  position:absolute;
  inset:0;
  display:block;
  pointer-events:none;
}
[data-dmh-root] .dmh-art-ink { background:var(--dmh-ink); }
[data-dmh-root] .dmh-art-canvas { background:var(--dmh-canvas); }
[data-dmh-root] .dmh-art-surface { background:var(--dmh-surface); }
[data-dmh-root] .dmh-art-border { background:var(--dmh-border); }
[data-dmh-root] .dmh-art-accent { background:var(--dmh-accent); }
[data-dmh-root] .dmh-art-muted { background:var(--dmh-muted); }
[data-dmh-root] .dmh-art-accent-ink { background:var(--dmh-accent-ink); }
[data-dmh-root] .dmh-ornament-focal {
  aspect-ratio:var(--dmh-media-ratio,1.4);
}
[data-dmh-root] .dmh-ornament-focal .dmh-ornament-scene {
  width:var(--dmh-ornament-scene-width,100%);
  max-width:100%;
}
[data-dmh-root] .dmh-hero-axis-stack.dmh-variant-ornament .dmh-inner {
  container-name:dmh-sanctuary;
  container-type:inline-size;
}
[data-dmh-root] .dmh-ornament-axis-grid {
  display:grid;
  grid-template-columns:minmax(0,1fr) minmax(0,var(--dmh-axis-width,60%)) minmax(0,1fr);
  gap:clamp(20px,2.6vw,36px);
  align-items:center;
}
[data-dmh-root] .dmh-ornament-axis-grid .dmh-axis-content {
  width:100%;
  grid-column:2;
  grid-row:1;
}
[data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left {
  grid-column:1;
  grid-row:1;
  align-self:center;
  margin-block-start:clamp(0px,2vh,24px);
}
[data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-right {
  grid-column:3;
  grid-row:1;
  align-self:center;
  margin-block-end:clamp(0px,4vh,44px);
}
[data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-scene {
  aspect-ratio:4 / 5;
}
@media (max-width:740px) {
  [data-dmh-root] .dmh-ornament-axis-grid {
    display:block;
  }
  [data-dmh-root] .dmh-ornament-axis-grid .dmh-axis-content {
    width:100%;
  }
  [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-right {
    display:none;
  }
  [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left {
    display:grid;
    width:min(100%,192px);
    margin:22px auto 0;
  }
  [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left .dmh-ornament-scene {
    aspect-ratio:60 / 46;
  }
  [data-dmh-root] .dmh-ornament-focal {
    max-width:440px;
    margin-inline:auto;
    aspect-ratio:auto;
  }
  [data-dmh-root] .dmh-ornament-focal .dmh-ornament-scene {
    width:100%;
  }
}
@media (max-width:320px) {
  [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left {
    display:none;
  }
}
"""


def _ornament_fit_css(text_width: float) -> str:
    # Collapse the flanks if the real local container cannot reserve two
    # useful art lanes and both gaps. A narrow container in a wider viewport
    # may still have room for one small post-claim drawing, never an overlap.
    threshold = (2 * 118 + 2 * 36) / (1 - text_width)
    return """
@media (min-width:741px) {
  @container dmh-sanctuary (max-width:%spx) {
    [data-dmh-root] .dmh-ornament-axis-grid {display:block;}
    [data-dmh-root] .dmh-ornament-axis-grid .dmh-axis-content {
      width:var(--dmh-axis-width,60%%);
    }
    [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left {
      width:min(100%%,260px);
      margin:clamp(20px,3vw,36px) auto 0;
    }
    [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-left .dmh-ornament-scene {
      aspect-ratio:60 / 46;
    }
    [data-dmh-root] .dmh-ornament-axis-grid .dmh-ornament-right {display:none;}
  }
}
""" % _number(threshold)


# A fixed internal 600 x 460 coordinate plane maps only to CSS polygon
# percentages. The model supplies no points, coordinates, styles or paths.
_Point = tuple[float, float]
_PAL_ART = frozenset(("ink", "canvas", "surface", "border", "accent", "muted", "accent-ink"))


def _xy(center: _Point, direction: _Point, normal: _Point,
        along: float, across: float) -> _Point:
    return (center[0] + along * direction[0] + across * normal[0],
            center[1] + along * direction[1] + across * normal[1])


def _scene_points(points: list[_Point], placement: str) -> list[_Point]:
    if placement == "focal":
        return points
    # Same material grammar, two distinct quiet companion silhouettes.
    scale, angle = (.90, -12) if placement == "left" else (.80, 65)
    c, s = cos(radians(angle)), sin(radians(angle))
    return [
        (300 + scale * ((x - 300) * c - (y - 230) * s),
         230 + scale * ((x - 300) * s + (y - 230) * c))
        for x, y in points
    ]


def _paint(points: list[_Point], color: str, placement: str) -> str:
    # Invariants on compiler-owned geometry. Never silently clip a generated
    # drawing or accept an external shape/URL. All polygons stay inside
    # the conceptual sheet before converting to viewport-independent CSS.
    assert color in _PAL_ART and 3 <= len(points) <= 48
    fitted = _scene_points(points, placement)
    assert all(8 <= x <= 592 and 8 <= y <= 452 for x, y in fitted)
    vertices = ",".join(f"{_number(x / 6)}% {_number(y / 4.6)}%" for x, y in fitted)
    return (
        f'<span class="dmh-art-polygon dmh-art-{color}" '
        f'style="clip-path:polygon({vertices});"></span>'
    )


def _between(a: _Point, b: _Point, t: float) -> _Point:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _line(start: _Point, end: _Point, half: float, color: str,
          placement: str) -> str:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    normal = (-dy / length * half, dx / length * half)
    return _paint([
        (start[0] + normal[0], start[1] + normal[1]),
        (end[0] + normal[0], end[1] + normal[1]),
        (end[0] - normal[0], end[1] - normal[1]),
        (start[0] - normal[0], start[1] - normal[1]),
    ], color, placement)


def _unit(index: int, marks: str, underpasses: int | None = None) -> str:
    extra = "" if underpasses is None else f' data-ornament-underpasses="{underpasses}"'
    return f'<span class="dmh-ornament-unit" data-ornament-unit="{index}"{extra}>{marks}</span>'



def _fold_art(repeats: int, relief: str, placement: str) -> str:
    """Connected paper planes, expanded and compact companion geometries."""
    top: list[_Point] = []
    bottom: list[_Point] = []
    compact = placement == "right"
    # The companion forms are genuinely expanded versus compressed.
    span = 278 if compact else 434
    start = 300 - span / 2
    for i in range(repeats + 1):
        phase = i / repeats
        x = start + span * phase
        if compact:
            y = 107 + (88 if i % 2 else 0) - 32 * phase
            top.append((x - (8 if i % 2 else 0), y))
            bottom.append((x + 24 + 15 * phase, y + 160 + 36 * phase))
        else:
            y = 142 + (42 if i % 2 else 0) - 66 * phase
            top.append((x, y))
            bottom.append((x + 11 + 20 * phase, y + 168 + 10 * phase))
    # One dark backing carries all shared creases.
    marks = [_paint(top + list(reversed(bottom)), "ink", placement)]
    accent_panel = 0 if compact else repeats - 2
    for i in range(repeats):
        face = [top[i], top[i + 1], bottom[i + 1], bottom[i]]
        midpoint = (sum(p[0] for p in face) / 4, sum(p[1] for p in face) / 4)
        interior = [_between(midpoint, p, .94) for p in face]
        color = "accent" if i == accent_panel else (
            "surface" if relief == "layered" and i % 2 == 0 else
            "border" if relief == "layered" else "canvas"
        )
        art = _paint(interior, color, placement)
        # Shaded facet follows the physical seam.
        hinge = .18 if compact else .14
        if i != accent_panel:
            edge_top = _between(interior[0], interior[1], hinge)
            edge_bottom = _between(interior[3], interior[2], hinge * .45)
            art += _paint([interior[0], edge_top, edge_bottom, interior[3]],
                          "border", placement)
        # Crease echo as a single actual line following a shared fold.
        if i % 2 == 0 or i == accent_panel:
            start_line = _between(_between(face[0], face[1], .23),
                                  _between(face[3], face[2], .23), .11)
            end_line = _between(_between(face[0], face[1], .23),
                                _between(face[3], face[2], .23), .89)
            art += _line(start_line, end_line, 1.5,
                         "accent-ink" if color == "accent" else "muted", placement)
        marks.append(_unit(i + 1, art))
    return "".join(marks)


def _clip_half(points: list[_Point], center: _Point, normal: _Point,
               boundary: float, lower: bool) -> list[_Point]:
    # Bounded half-plane clipping in an internal fixed plane. The ribbons
    # are monotonic through their straight intersection zones.
    if not points:
        return []
    def distance(p: _Point) -> float:
        return (p[0] - center[0]) * normal[0] + (p[1] - center[1]) * normal[1] - boundary

    result: list[_Point] = []
    prev = points[-1]
    dv = distance(prev)
    for cur in points:
        dc = distance(cur)
        pin, cin = (dv <= 0, dc <= 0) if lower else (dv >= 0, dc >= 0)
        if pin != cin:
            result.append(_between(prev, cur, dv / (dv - dc)))
        if cin:
            result.append(cur)
        prev, dv = cur, dc
    return result


# Each actual underpass cuts the occluded ribbon along both physical edges
# of the overlying ribbon. Unlike repainting a rectangle across an intact
# strip, this leaves the overpass surface continuous with no transverse
# seams. The small underlap is an internal antialiasing allowance.
_Cut = tuple[_Point, _Point, float]


def _visible_paint(points: list[_Point], color: str, placement: str,
                   cuts: list[_Cut]) -> str:
    pieces = [points]
    for center, normal, half_gap in cuts:
        next_pieces: list[list[_Point]] = []
        for piece in pieces:
            a = _clip_half(piece, center, normal, -half_gap, True)
            b = _clip_half(piece, center, normal, half_gap, False)
            next_pieces.extend(p for p in (a, b) if len(p) >= 3)
        pieces = next_pieces
    return "".join(_paint(piece, color, placement) for piece in pieces)


def _band_point(center: _Point, direction: _Point, normal: _Point,
                t: float, side: float, half_len: float, half_width: float,
                bend: float) -> _Point:
    # Soft ends curve; the middle remains exactly registered.
    end_ratio = max(0.0, (abs(t) - 112) / (half_len - 112))
    margin = half_len - abs(t)
    roundness = .28 + .72 * sin(radians(90 * min(1.0, margin / 22)))
    curve = bend * end_ratio * end_ratio * (1 if t > 0 else -.68)
    return _xy(center, direction, normal, t, curve + side * half_width * roundness)


def _band_outline(center: _Point, direction: _Point, normal: _Point,
                  half_len: float, half_width: float, bend: float,
                  inset: float = 0) -> list[_Point]:
    length = half_len - inset
    width = half_width - inset
    positions = sorted(set((-length, -length + 4, -length + 10, -length + 17,
                            -length + 25, -length + 39, -112, -60, 0, 60, 112,
                            length - 39, length - 25, length - 17,
                            length - 10, length - 4, length)))
    return ([_band_point(center, direction, normal, t, -1, length, width, bend)
             for t in positions]
            + [_band_point(center, direction, normal, t, 1, length, width, bend)
               for t in reversed(positions)])


def _weave_art(repeats: int, relief: str, placement: str) -> str:
    """Flowing interwoven textile strips, with true cuts under each crossing."""
    first_count = (repeats + 1) // 2
    second_count = repeats - first_count
    w = 32.0 if repeats <= 4 else 29.0
    # Unequal ribbon ends bend with alternate orientation.
    bands: list[list[tuple[_Point, _Point, _Point, float, float, str]]] = [[], []]
    for group, count, degrees, half_len, spacing in (
        (0, first_count, -22, 213, 82),
        (1, second_count, 64, 169, 86),
    ):
        u = (cos(radians(degrees)), sin(radians(degrees)))
        v = (-u[1], u[0])
        for k in range(count):
            offset = (k - (count - 1) / 2) * spacing
            shift = (k - (count - 1) / 2) * (14 if group == 0 else -15)
            center = _xy((300, 230), u, v, shift, offset)
            length = half_len - 10 * ((k + group) % 2)
            bend = (21 + 4 * k) * (-1 if (k + group) % 2 else 1)
            if group == 0 and k == first_count - 1:
                color = "accent"
            elif relief == "layered":
                color = "border" if group == 1 else "surface"
            else:
                color = "canvas"
            bands[group].append((center, u, v, length, bend, color))
    # Solve actual intersections in the straight middle. At each one,
    # exactly one strip passes underneath, alternating by parity.
    cuts: list[list[list[_Cut]]] = [[[] for _ in group] for group in bands]
    for i, (a, u, v, length, _, _) in enumerate(bands[0]):
        for j, (b, other, normal_b, other_len, _, _) in enumerate(bands[1]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            det = u[0] * other[1] - u[1] * other[0]
            t = (dx * other[1] - dy * other[0]) / det
            q = (dx * u[1] - dy * u[0]) / det
            # Actual crossings lie on the constant-width central section,
            # not the rounded ends. Curvature remains outside intersections.
            assert abs(t) + w < min(length - 15, 112 + 15)
            assert abs(q) + w < min(other_len - 15, 112 + 15)
            if (i + j) % 2:
                cuts[0][i].append((b, normal_b, w - .65))
            else:
                cuts[1][j].append((a, v, w - .65))
    index = 0
    marks: list[str] = []
    for group, records in enumerate(bands):
        for k, (center, u, v, length, bend, color) in enumerate(records):
            index += 1
            hidden = cuts[group][k]
            art = _visible_paint(_band_outline(center, u, v, length, w, bend),
                                 "ink", placement, hidden)
            art += _visible_paint(_band_outline(center, u, v, length, w, bend, 3.3),
                                  color, placement, hidden)
            # Topstitches follow the edge and share the underpass cuts.
            seam_color = "accent-ink" if color == "accent" else "muted"
            for t in range(int(-length + 35), int(length - 38), 38):
                start_line = _band_point(center, u, v, t, -.61, length, w, bend)
                end_line = _band_point(center, u, v, t + 16, -.61, length, w, bend)
                dx, dy = end_line[0]-start_line[0], end_line[1]-start_line[1]
                distance = hypot(dx, dy)
                nx, ny = -dy / distance * 1.25, dx / distance * 1.25
                stitch = [
                    (start_line[0]+nx, start_line[1]+ny),
                    (end_line[0]+nx, end_line[1]+ny),
                    (end_line[0]-nx, end_line[1]-ny),
                    (start_line[0]-nx, start_line[1]-ny),
                ]
                art += _visible_paint(stitch, seam_color, placement, hidden)
            marks.append(_unit(index, art, len(hidden)))
    return "".join(marks)


def _ornament(recipe: dict[str, Any], placement: str) -> str:
    treatment = next(t for t in recipe["treatments"]
                     if t["target"] == "hero" and t["id"] == "semantic_ornament")
    form, relief, repeats = (treatment["knobs"][key]
                             for key in ("form", "relief", "repeats"))
    art = (_fold_art(repeats, relief, placement) if form == "fold"
           else _weave_art(repeats, relief, placement))
    return (
        f'<div class="dmh-ornament dmh-ornament-{placement} '
        f'dmh-art-{form}-form dmh-art-{relief}-relief" '
        f'data-role="ornament" data-ornament-form="{form}" '
        f'data-ornament-relief="{relief}" data-ornament-repeats="{repeats}" '
        'aria-hidden="true"><div class="dmh-ornament-scene">'
        + art + "</div></div>"
    )



# Only opt-in standalone packs receive these exact role weights. Both
# manifest profiles currently use the same locked 400/700 assignment.
# The global alias declarations are separately pinned in the HTML head.
_FONT_ROLE_CSS_TEMPLATE = """
[data-dmh-root].__DMH_FONT_CLASS__ {
  font-family:var(--dmh-body-font);
  font-weight:400;
  font-style:normal;
  font-synthesis:none;
}
[data-dmh-root].__DMH_FONT_CLASS__ h1,
[data-dmh-root].__DMH_FONT_CLASS__ h2 {
  font-family:var(--dmh-display-font);
  font-weight:700;
  font-style:normal;
}
[data-dmh-root].__DMH_FONT_CLASS__ h3,
[data-dmh-root].__DMH_FONT_CLASS__ .dmh-action,
[data-dmh-root].__DMH_FONT_CLASS__ .dmh-label,
[data-dmh-root].__DMH_FONT_CLASS__ .dmh-fact-title,
[data-dmh-root].__DMH_FONT_CLASS__ .dmh-excerpt-context {
  font-family:var(--dmh-body-font);
  font-weight:700;
  font-style:normal;
}
"""


def _font_role_css(pack_id: str) -> str:
    # The profile lookup validates the exact known ID. Do not silently map a
    # future weight profile to a stale CSS assignment.
    weights = dict(font_role_weights(pack_id))
    if weights != {
        "display": 700, "body": 400, "emphasis": 700,
        "action": 700, "label": 700,
    }:
        raise ContractError("font pack role weights do not match the compiler")
    return _FONT_ROLE_CSS_TEMPLATE.replace(
        "__DMH_FONT_CLASS__", "dmh-font-" + pack_id.replace("_", "-")
    )


def _paragraph(text: str, klass: str, role: str) -> str:
    if not text.strip():
        return ""
    return f'<p class="{klass}" data-role="{role}">{_e(text)}</p>'


def _image(asset: dict[str, Any], role: str) -> str:
    # Aspect/intrinsic dimensions are explicit. Focal point sets optical
    # alignment within a contained image; it never authorizes cropping.
    # Exact asset URI comes from the validated inventory, not the recipe.
    focal = (
        "object-position:"
        + _percent(asset["focal_x"]) + " " + _percent(asset["focal_y"]) + ";"
    )
    return (
        f'<figure class="dmh-{role}" data-role="{role}">'
        f'<img data-role="image" data-asset-id="{_e(asset["id"])}" '
        f'src="{_e(asset["path"])}" alt="{_e(asset["alt"])}" '
        f'width="{asset["width"]}" height="{asset["height"]}" '
        f'style="{focal}" decoding="async">'
        "</figure>"
    )


def _actions(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    actions = {action["id"]: action for action in brief["actions"]}
    parts = []
    for index, action_id in enumerate(recipe["hero"]["action_ids"]):
        action = actions[action_id]
        kind = "primary" if index == 0 else "secondary"
        parts.append(
            f'<a class="dmh-action dmh-action-{kind}" data-role="action" '
            f'data-action-id="{_e(action["id"])}" href="{_e(action["href"])}">'
            f'{_e(action["label"])}</a>'
        )
    if not parts:
        return ""
    return '<div class="dmh-actions" data-role="actions">' + "".join(parts) + "</div>"


_SUBJECT_LABEL_CSS = """
[data-dmh-root] .dmh-claim .dmh-subject-label {
  max-width:100%;
  font-size:clamp(.96rem,1.1vw,1.08rem);
  line-height:1.4;
  letter-spacing:normal;
  text-transform:none;
  overflow-wrap:anywhere;
}
"""


def _headline(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """The one headline path; owner approval is a separate exact text role."""
    copy = brief["copy"]
    label = ""
    if recipe["hero"]["knobs"].get("subject_label") == "show":
        # Reuse the ordinary label role (including the pinned font weight),
        # not an all-caps decorative eyebrow or the metadata-only subject.
        label = _paragraph(copy["hero_subject_label"], "dmh-label dmh-subject-label", "subject-label")
    return label + f'<h1 id="dmh-title" data-role="headline">{_e(copy["headline"])}</h1>'


def _claim(brief: dict[str, Any], recipe: dict[str, Any], include_lead: bool) -> str:
    copy = brief["copy"]
    return (
        '<div class="dmh-claim">' + _headline(brief, recipe)
        + (_paragraph(copy["lead"], "dmh-lead", "lead") if include_lead else "")
        + _actions(brief, recipe)
        + "</div>"
    )


def _fact_excerpt(brief: dict[str, Any]) -> str:
    # The same supplied evidence remains in the adjacent roster. This is an
    # explicitly labelled, noninteractive preview, not an invented statistic.
    item = brief["evidence"][0]
    context = "From the details below" if brief["locale"] == "en" else "아래 상세 정보에서"
    return (
        f'<aside class="dmh-fact-excerpt" data-role="fact-excerpt" aria-label="{_e(context)}">'
        f'<p class="dmh-excerpt-context">{_e(context)}</p>'
        f'<p class="dmh-fact-title" data-role="fact-title">{_e(item["title"])}</p>'
        + _paragraph(item.get("label", ""), "dmh-label", "fact-label")
        + _paragraph(item["body"], "dmh-fact-body", "fact-body")
        + "</aside>"
    )


def _panorama(brief: dict[str, Any], recipe: dict[str, Any],
              assets: dict[str, dict[str, Any]]) -> str:
    """Ordinary-flow intro or decision band, followed by an uncropped image."""
    hero = recipe["hero"]
    mode = hero["knobs"]["intro_mode"]
    class_name = (
        "dmh-hero dmh-hero-intro-panorama dmh-variant-image "
        "dmh-panorama-" + mode.replace("_", "-")
        + _treatment_classes(recipe, "hero")
    )
    if mode == "center":
        introduction = _claim(brief, recipe, True)
    else:
        introduction = (
            '<div class="dmh-claim">' + _headline(brief, recipe)
            + '</div><div class="dmh-panorama-decision">'
            + _paragraph(brief["copy"]["lead"], "dmh-lead", "lead")
            + _actions(brief, recipe) + "</div>"
        )
    return (
        f'<section id="dmh-hero" class="{class_name}" data-role="hero" '
        'aria-labelledby="dmh-title"><div class="dmh-inner">'
        '<div class="dmh-panorama-intro" data-role="intro-band">'
        + introduction + "</div>"
        + _image(assets[hero["media_id"]], "hero-media")
        + "</div></section>"
    )


def _hero(brief: dict[str, Any], recipe: dict[str, Any],
          assets: dict[str, dict[str, Any]]) -> str:
    role = recipe["hero"]
    layout, variant = role["layout"], role["variant"]
    if layout == "intro_panorama":
        return _panorama(brief, recipe, assets)
    if layout == "intro_gallery_rail":
        class_name = (
            "dmh-hero dmh-hero-intro-gallery-rail dmh-variant-text"
            + _treatment_classes(recipe, "hero")
        )
        return (
            f'<section id="dmh-hero" class="{class_name}" data-role="hero" '
            'aria-labelledby="dmh-title"><div class="dmh-inner">'
            '<header class="dmh-rail-copy">' + _headline(brief, recipe)
            + '</header><div class="dmh-rail-decision">'
            + _paragraph(brief["copy"]["lead"], "dmh-lead", "lead")
            + _actions(brief, recipe) + "</div></div></section>"
        )
    align = role["knobs"]["content_align"]
    class_name = (
        'dmh-hero dmh-hero-' + layout.replace("_", "-")
        + ' dmh-variant-' + variant + ' dmh-align-' + align
        + _treatment_classes(recipe, "hero")
    )
    opening = (
        f'<section id="dmh-hero" class="{class_name}" data-role="hero" '
        'aria-labelledby="dmh-title"><div class="dmh-inner">'
    )
    if layout == "axis_stack":
        main = '<div class="dmh-axis-content">' + _claim(brief, recipe, True) + "</div>"
        if variant == "ornament":
            # Claim and actions stay first in the semantic order. The two
            # decorative flank slots have dedicated space outside the copy.
            main = ('<div class="dmh-ornament-axis-grid">' + main
                    + _ornament(recipe, "left") + _ornament(recipe, "right") + "</div>")
            return opening + main + "</div></section>"
        if variant == "image":
            extra = _image(assets[role["media_id"]], "hero-media")
        elif variant == "facts":
            extra = _fact_excerpt(brief)
        else:
            extra = ""
        if extra:
            main += '<div class="dmh-axis-extra">' + extra + "</div>"
    else:
        if variant == "image":
            secondary = _image(assets[role["media_id"]], "hero-media")
        elif variant == "facts":
            secondary = _fact_excerpt(brief)
        elif variant == "ornament":
            secondary = _ornament(recipe, "focal")
        else:
            # Heading first, then explanatory copy and actual actions in
            # the decision column. The same reading order survives reflow.
            main = (
                '<div class="dmh-claim">' + _headline(brief, recipe)
                + '</div><div class="dmh-secondary-slot">'
                + _paragraph(brief["copy"]["lead"], "dmh-lead", "lead")
                + _actions(brief, recipe) + "</div>"
            )
            return opening + main + "</div></section>"
        main = (
            _claim(brief, recipe, True)
            + '<div class="dmh-secondary-slot">' + secondary + "</div>"
        )
    return opening + main + "</div></section>"


def _evidence(item: dict[str, Any], variant: str, layout: str,
              assets: dict[str, dict[str, Any]], featured: bool = False) -> str:
    title = f'<h3 data-role="evidence-title">{_e(item["title"])}</h3>'
    label = _paragraph(item.get("label", ""), "dmh-label", "evidence-label")
    body = _paragraph(item["body"], "dmh-evidence-body", "evidence-body")
    media = _image(assets[item["asset_id"]], "evidence-media") if variant == "image" else ""
    classes = "dmh-evidence"
    if media:
        classes += " dmh-evidence-image"
    if featured:
        classes += " dmh-evidence-featured"
    detail = '<div class="dmh-evidence-copy">' + label + body + "</div>"
    if layout == "ruled_ledger":
        content = title + detail
    elif layout == "ordered_stream":
        content = '<div class="dmh-evidence-copy">' + title + label + body + "</div>" + media
    else:
        content = media + '<div class="dmh-evidence-copy">' + title + label + body + "</div>"
    return (
        f'<article class="{classes}" data-role="evidence" '
        f'data-evidence-id="{_e(item["id"])}">{content}</article>'
    )


def _mixed_grid(items: list[dict[str, Any]], role: dict[str, Any],
                assets: dict[str, dict[str, Any]]) -> str:
    """Homogeneous ordered rows of actual, explicitly selected modalities."""
    image_ids = set(role["image_evidence_ids"])
    columns = role["knobs"]["columns"]
    rows = []
    start = 0
    while start < len(items):
        image = items[start]["id"] in image_ids
        end = start + 1
        while (end < len(items) and end - start < columns
               and (items[end]["id"] in image_ids) == image):
            end += 1
        row = items[start:end]
        kind = "media" if image else "text"
        classes = "dmh-mixed-row dmh-mixed-row-" + kind
        style = "--dmh-mixed-row-cols:" + str(len(row)) + ";"
        if len(row) == 1:
            classes += " dmh-mixed-row-single"
            if image:
                source = assets[row[0]["asset_id"]]
                style += "--dmh-mixed-single-ratio:" + _number(source["width"] / source["height"]) + ";"
        rows.append(
            f'<div class="{classes}" style="{style}">'
            + "".join(_evidence(item, "image" if image else "text", "evidence_grid", assets)
                      for item in row)
            + "</div>"
        )
        start = end
    return '<div class="dmh-mixed-grid">' + "".join(rows) + "</div>"


def _adjacent(brief: dict[str, Any], recipe: dict[str, Any],
              assets: dict[str, dict[str, Any]]) -> str:
    role = recipe["adjacent"]
    layout, variant = role["layout"], role["variant"]
    evidence = {item["id"]: item for item in brief["evidence"]}
    items = [evidence[item_id] for item_id in role["evidence_ids"]]
    copy = brief["copy"]
    intro_class = "dmh-adjacent-intro"
    if layout == "intro_gallery_rail":
        intro_class += " dmh-rail-copy"
    intro = (
        f'<header class="{intro_class}">'
        f'<h2 id="dmh-adjacent-title" data-role="adjacent-heading">{_e(copy["adjacent_heading"])}</h2>'
        + _paragraph(copy["adjacent_lead"], "dmh-adjacent-lead", "adjacent-lead")
        + "</header>"
    )
    classes = (
        'dmh-adjacent dmh-adjacent-' + layout.replace("_", "-")
        + ' dmh-variant-' + variant
        + _treatment_classes(recipe, "adjacent")
    )
    if layout in {"intro_gallery_rail", "ordered_stream"}:
        group = '<div class="dmh-evidence-grid">' + "".join(
            _evidence(item, variant, layout, assets) for item in items
        ) + "</div>"
    elif layout == "evidence_grid" and variant == "mixed":
        group = _mixed_grid(items, role, assets)
    elif layout == "evidence_grid":
        if role["knobs"]["feature_weight"] > 1 and len(items) > 1:
            # The featured first item is visibly wider than each sibling,
            # and its semantic order remains the brief's original order.
            first = _evidence(items[0], variant, layout, assets, featured=True)
            siblings = "".join(_evidence(item, variant, layout, assets) for item in items[1:])
            group = (
                '<div class="dmh-evidence-grid dmh-grid-featured">'
                + first + '<div class="dmh-grid-siblings">' + siblings + "</div></div>"
            )
        else:
            grid_class = "dmh-evidence-grid" + (" dmh-grid-single" if len(items) == 1 else "")
            group = f'<div class="{grid_class}">' + "".join(
                _evidence(item, variant, layout, assets) for item in items
            ) + "</div>"
    elif layout == "split" and variant == "text" and not items:
        # A meaningful text-only adjacent split is permitted without an
        # evidence roster. Do not fabricate a blank or placeholder panel.
        intro = (
            '<header class="dmh-adjacent-intro">'
            f'<h2 id="dmh-adjacent-title" data-role="adjacent-heading">{_e(copy["adjacent_heading"])}</h2>'
            "</header>"
        )
        group = _paragraph(copy["adjacent_lead"], "dmh-adjacent-lead", "adjacent-lead")
    else:
        group_class = "dmh-ledger" if layout == "ruled_ledger" else "dmh-evidence-stream"
        group = f'<div class="{group_class}">' + "".join(
            _evidence(item, variant, layout, assets) for item in items
        ) + "</div>"
    return (
        f'<section id="dmh-adjacent" class="{classes}" data-role="adjacent" '
        'aria-labelledby="dmh-adjacent-title"><div class="dmh-inner">'
        + intro + group + "</div></section>"
    )


# The ordinary static host may have element defaults that override inherited
# ink or add block-end margins. Restore just these owned, canonical values on
# the marker fragment; the standalone stylesheet remains byte-identical.
_MARKER_DEFAULTS_CSS = """
[data-dmh-root] h1, [data-dmh-root] h2 { color:var(--dmh-ink); }
[data-dmh-root] .dmh-hero-media img,
[data-dmh-root] .dmh-evidence-media img,
[data-dmh-root] article.dmh-evidence { margin-block-end:0; }
"""


def _fragment(brief: dict[str, Any], recipe: dict[str, Any], *,
              marker_scope: bool = False) -> str:
    variables = _variables(brief, recipe)
    theme = recipe["theme"]
    class_name = f'dmh-density-{theme["density"]} dmh-font-{theme["font_pair"].replace("_", "-")}'
    if recipe["hero"]["layout"] == "intro_gallery_rail":
        class_name += " dmh-intro-gallery-rail"
    assets = {asset["id"]: asset for asset in brief["assets"]}
    # Root tokens contain only validated colors, numeric values, and compiler
    # selected font stacks. HTML escape attributes even though values are
    # already validated. There is no arbitrary CSS or URL in a recipe.
    root = (
        f'<main data-dmh-root lang="{_e(brief["locale"])}" class="{class_name}" '
        f'style="{_e(variables)}">'
        + _hero(brief, recipe, assets) + _adjacent(brief, recipe, assets) + "</main>"
    )
    stylesheet = _CSS
    if recipe["hero"]["knobs"].get("subject_label") == "show":
        stylesheet += _SUBJECT_LABEL_CSS
    if recipe["hero"]["layout"] == "intro_panorama":
        stylesheet += _PANORAMA_CSS
    if recipe["adjacent"]["layout"] == "ordered_stream":
        stylesheet += _ORDERED_STREAM_CSS
    if (recipe["adjacent"]["layout"] == "evidence_grid"
            and recipe["adjacent"]["variant"] == "mixed"):
        stylesheet += _MIXED_GRID_CSS
    if recipe["hero"]["variant"] == "ornament":
        stylesheet += _ORNAMENT_CSS
        if recipe["hero"]["layout"] == "axis_stack":
            stylesheet += _ornament_fit_css(recipe["hero"]["knobs"]["text_width"])
    selected_pack = brief["constraints"].get("font_pack")
    if selected_pack is not None:
        stylesheet += _font_role_css(selected_pack)
    if recipe["hero"]["layout"] == "intro_gallery_rail":
        # The tallest full-width selected image determines a shared band.
        # Round the aspect downward to hundredths with integer arithmetic,
        # so the band never becomes shorter than any selected natural image.
        # The validated gallery profile already bounds every ratio .90–1.78.
        band = min(100 * assets[item["asset_id"]]["width"]
                   // assets[item["asset_id"]]["height"] for item in brief["evidence"])
        stylesheet += (_INTRO_GALLERY_RAIL_CSS if band == 90 else
                       _INTRO_GALLERY_RAIL_CSS.replace(
                           "aspect-ratio:.9;", "aspect-ratio:" + _number(band / 100) + ";", 1))
    if marker_scope:
        stylesheet += _MARKER_DEFAULTS_CSS
    stylesheet += "\n"
    if (recipe["hero"]["layout"] == "intro_panorama"
            and recipe["hero"]["knobs"]["intro_mode"] == "split_decision"):
        stylesheet += _PANORAMA_SPLIT_TITLE_CSS
    return "<style>\n" + stylesheet + "</style>\n" + root


def compile_fragment(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """Compile only a scoped region; caller owns any authorized patching."""
    brief = validate_brief(brief)
    recipe = validate_recipe(recipe, brief)
    if recipe["hero"]["layout"] == "intro_gallery_rail":
        raise ContractError("intro gallery rail requires a standalone compiled page")
    if recipe["adjacent"]["layout"] == "ordered_stream":
        raise ContractError("ordered_stream requires a standalone compiled page")
    if (recipe["adjacent"]["layout"] == "evidence_grid"
            and recipe["adjacent"]["variant"] == "mixed"):
        raise ContractError("mixed evidence grid requires a standalone compiled page")
    if brief["constraints"].get("font_pack") is not None:
        raise ContractError("embedded font pack requires a standalone compiled page")
    return _fragment(brief, recipe, marker_scope=True)


def compile_page(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """Compile a fresh, self-contained static page with local asset references."""
    brief = validate_brief(brief)
    recipe = validate_recipe(recipe, brief)
    # Standalone opt-in prelude is canonical, in the head, and contains
    # exactly the manifest paths. Font bytes are staged/verified separately.
    selected_pack = brief["constraints"].get("font_pack")
    prelude = font_style_block(selected_pack) if selected_pack is not None else ""
    # A short standalone document continues the final section surface on
    # its canvas. Scoped fragments must not paint the host document.
    surface = _e(recipe["theme"]["palette"]["surface"])
    return (
        '<!doctype html>\n'
        f'<html lang="{_e(brief["locale"])}" style="background-color:{surface}">'
        '<head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(brief["subject"])}</title>' + prelude + '</head><body style="margin:0">\n'
        + _fragment(brief, recipe) + "\n</body></html>\n"
    )

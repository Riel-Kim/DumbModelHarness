"""Scoped static HTML/CSS compiler for the v1 validated brief and recipe.

No I/O, remote resources, model-supplied markup, or runtime scripts. Geometry
parameters are design priors, not fixed heights: real content may grow in flow.
"""
from __future__ import annotations

from html import escape
from typing import Any

from .contract import validate_brief, validate_recipe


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
    else:
        lead = hk["lead_weight"]
        properties += [
            ("--dmh-hero-lead-fr", _number(lead) + "fr"),
            ("--dmh-hero-other-fr", _number(1 - lead) + "fr"),
            ("--dmh-hero-gap", _percent(hk["gap_w"])),
            ("--dmh-media-ratio", _number(hk["media_aspect"])),
        ]
    if adjacent["layout"] == "ruled_ledger":
        properties += [
            ("--dmh-ledger-label-fr", _number(ak["label_weight"]) + "fr"),
            ("--dmh-ledger-value-fr", _number(1 - ak["label_weight"]) + "fr"),
            ("--dmh-row-pad", _number(ak["row_pad_px"]) + "px"),
        ]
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


def _claim(brief: dict[str, Any], recipe: dict[str, Any], include_lead: bool) -> str:
    copy = brief["copy"]
    return (
        '<div class="dmh-claim">'
        f'<h1 id="dmh-title" data-role="headline">{_e(copy["headline"])}</h1>'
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
            '<div class="dmh-claim">'
            f'<h1 id="dmh-title" data-role="headline">{_e(brief["copy"]["headline"])}</h1>'
            '</div><div class="dmh-panorama-decision">'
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
        else:
            # Heading first, then explanatory copy and actual actions in
            # the decision column. The same reading order survives reflow.
            main = (
                '<div class="dmh-claim">'
                f'<h1 id="dmh-title" data-role="headline">{_e(brief["copy"]["headline"])}</h1>'
                '</div><div class="dmh-secondary-slot">'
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
    else:
        content = media + '<div class="dmh-evidence-copy">' + title + label + body + "</div>"
    return (
        f'<article class="{classes}" data-role="evidence" '
        f'data-evidence-id="{_e(item["id"])}">{content}</article>'
    )


def _adjacent(brief: dict[str, Any], recipe: dict[str, Any],
              assets: dict[str, dict[str, Any]]) -> str:
    role = recipe["adjacent"]
    layout, variant = role["layout"], role["variant"]
    evidence = {item["id"]: item for item in brief["evidence"]}
    items = [evidence[item_id] for item_id in role["evidence_ids"]]
    copy = brief["copy"]
    intro = (
        '<header class="dmh-adjacent-intro">'
        f'<h2 id="dmh-adjacent-title" data-role="adjacent-heading">{_e(copy["adjacent_heading"])}</h2>'
        + _paragraph(copy["adjacent_lead"], "dmh-adjacent-lead", "adjacent-lead")
        + "</header>"
    )
    classes = (
        'dmh-adjacent dmh-adjacent-' + layout.replace("_", "-")
        + ' dmh-variant-' + variant
        + _treatment_classes(recipe, "adjacent")
    )
    if layout == "evidence_grid":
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


def _fragment(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    variables = _variables(brief, recipe)
    theme = recipe["theme"]
    class_name = f'dmh-density-{theme["density"]} dmh-font-{theme["font_pair"].replace("_", "-")}'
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
    if recipe["hero"]["layout"] == "intro_panorama":
        stylesheet += _PANORAMA_CSS
    return "<style>\n" + stylesheet + "\n</style>\n" + root


def compile_fragment(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """Compile only a scoped region; caller owns any authorized patching."""
    brief = validate_brief(brief)
    recipe = validate_recipe(recipe, brief)
    return _fragment(brief, recipe)


def compile_page(brief: dict[str, Any], recipe: dict[str, Any]) -> str:
    """Compile a fresh, self-contained static page with local asset references."""
    brief = validate_brief(brief)
    recipe = validate_recipe(recipe, brief)
    # A fresh standalone document shell only; no global style in fragment.
    # Local root CSS has explicit typography/background, so the body simply
    # removes the browser's default margin for this generated page.
    return (
        '<!doctype html>\n'
        f'<html lang="{_e(brief["locale"])}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(brief["subject"])}</title></head><body style="margin:0">\n'
        + _fragment(brief, recipe) + "\n</body></html>\n"
    )

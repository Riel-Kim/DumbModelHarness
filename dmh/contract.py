"""Strict, nonmutating brief/recipe contracts for the first static design slice.

Validation is lexical/semantic and nominal-solid-colour only. It does not
prove linked asset bytes, filesystem containment, actual browser rendering,
license entitlement, accessibility, or visual quality. The caller must check
the explicit raster asset pack before building and measure actual output.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

from . import font_pack


class ContractError(ValueError):
    """A supplied brief or recipe cannot be admitted to the first slice."""


MAX_JSON_BYTES = 131_072
MAX_ASSETS = 12
MAX_ACTIONS = 4
MAX_EVIDENCE = 6
MAX_DIMENSION = 16_384
MAX_PIXELS = 64 * 1024 * 1024
SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{6}\Z")
RASTER_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
ORDERED_PURPOSE = "ordered_instructions"
ORDERED_HERO_KNOBS = {"text_width": .60, "stage_height": .78, "content_align": "center"}
LOCAL_ANCHORS = frozenset({"#dmh-hero", "#dmh-adjacent"})
PALETTE_ROLES = (
    "canvas", "surface", "ink", "muted", "accent", "accent_ink", "border",
)
TREATMENT_IDS = frozenset({
    "subject_slot", "editorial_type", "quiet_seam", "ink_outline", "semantic_ornament",
})
RESERVED_COMPONENTS = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)


def _error(where: str, message: str) -> None:
    raise ContractError(f"{where}: {message}")


def _object(value: Any, where: str, required: set[str] | frozenset[str],
            optional: set[str] | frozenset[str] = frozenset()) -> dict[str, Any]:
    if type(value) is not dict:
        _error(where, "expected an object")
    if any(type(k) is not str for k in value):
        _error(where, "object keys must be strings")
    missing = required - value.keys()
    if missing:
        _error(where, "missing field(s): " + ", ".join(sorted(missing)))
    if value.keys() - required - optional:
        # Do not include arbitrary untrusted property names in diagnostics.
        _error(where, "unexpected field(s)")
    return value


def _array(value: Any, where: str, maximum: int) -> list[Any]:
    if type(value) is not list:
        _error(where, "expected an array")
    if len(value) > maximum:
        _error(where, f"at most {maximum} items are supported")
    return value


def _text(value: Any, where: str, maximum: int, *,
          allow_empty: bool = False) -> str:
    if type(value) is not str:
        _error(where, "expected plain text")
    if len(value) > maximum:
        _error(where, f"at most {maximum} Unicode code points are supported")
    if not allow_empty and not value.strip():
        _error(where, "nonempty text is required")
    # Preserve supplied code points and whitespace, without trimming or NFKC.
    # LF and TAB are ordinary plain-text separators. Disallow transport
    # controls and invalid surrogate characters. HTML escaping is a renderer
    # responsibility; '<', '&' and non-Latin text are legitimate text.
    for ch in value:
        cp = ord(ch)
        if (cp < 32 and ch not in "\n\t") or 127 <= cp <= 159 or 0xD800 <= cp <= 0xDFFF:
            _error(where, "unsupported control or surrogate character")
    return value


def _slug(value: Any, where: str) -> str:
    if type(value) is not str or len(value) > 64 or SLUG_PATTERN.fullmatch(value) is None:
        _error(where, "expected a lowercase ASCII slug, 1–64 characters")
    return value


def _enum(value: Any, choices: set[str] | frozenset[str], where: str) -> str:
    if type(value) is not str or value not in choices:
        _error(where, "expected one of: " + ", ".join(sorted(choices)))
    return value


def _boolean(value: Any, where: str) -> bool:
    if type(value) is not bool:
        _error(where, "expected a JSON boolean")
    return value


def _integer(value: Any, where: str, lower: int, upper: int) -> int:
    if type(value) is not int or not lower <= value <= upper:
        _error(where, f"expected an integer from {lower} to {upper}")
    return value


def _number(value: Any, where: str, lower: float, upper: float) -> float:
    if type(value) not in (int, float):
        _error(where, "expected a finite JSON number")
    if type(value) is float and not math.isfinite(value):
        _error(where, "expected a finite JSON number")
    if not lower <= value <= upper:
        _error(where, f"expected a number from {lower} to {upper}")
    # Bounds are small; conversion cannot overflow. Normalize -0.0, if valid,
    # without changing text/asset strings.
    result = float(value)
    return 0.0 if result == 0.0 else result


def _hex(value: Any, where: str) -> str:
    if type(value) is not str or HEX_PATTERN.fullmatch(value) is None:
        _error(where, "expected a six-digit RGB hex colour (#rrggbb)")
    return value.lower()


def contrast_ratio(foreground: str, background: str) -> float:
    """Return nominal WCAG relative-luminance contrast of two opaque RGB hexes."""
    def luminance(value: str, where: str) -> float:
        h = _hex(value, where)
        rgb = [int(h[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in rgb]
        return sum(weight * channel for weight, channel in zip(
            (0.2126, 0.7152, 0.0722), linear))

    a, b = luminance(foreground, "foreground"), luminance(background, "background")
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _asset_path(value: Any, where: str) -> str:
    raw = _text(value, where, 240)
    parts = raw.split("/")
    if len(parts) < 2 or parts[0] != "assets":
        _error(where, "expected a clean relative path under assets/")
    for component in parts:
        if not component or component in {".", ".."} or component.startswith(".") or component.endswith("."):
            _error(where, "empty, hidden or traversal path component")
        if len(component) > 120:
            _error(where, "path component too long")
        if not all(
            c.isalnum() or unicodedata.category(c).startswith("M") or c in "._-"
            for c in component
        ):
            _error(where, "path contains an unsupported character")
        if component.split(".", 1)[0].casefold() in RESERVED_COMPONENTS:
            _error(where, "reserved path component")
    filename = parts[-1]
    suffix = "." + filename.rsplit(".", 1)[1].lower() if "." in filename else ""
    if suffix not in RASTER_EXTENSIONS:
        _error(where, "only local PNG, JPEG and WebP raster images are admitted")
    # Do not inspect the filesystem here or imply that a lexically valid path
    # proves containment, file bytes, actual image dimensions, or ownership.
    return raw


def _unique(value: str, seen: set[str], where: str) -> None:
    if value in seen:
        _error(where, "duplicate identifier or path")
    seen.add(value)


def _check_font_text(pack_id: str, value: str, where: str) -> None:
    state = font_pack.font_pack_coverage(pack_id, value)
    if state != "measured_codepoints":
        # Do not rewrite, transliterate or silently fall back for locked copy.
        reason = "known missing codepoint" if state == "known_missing" else "unmeasured codepoint"
        _error(where, f"native font pack coverage refused: {reason}")


def validate_brief(value: dict[str, Any]) -> dict[str, Any]:
    """Admit one brief and return a fresh normalized dictionary."""
    b = _object(value, "brief", {
        "schema", "id", "locale", "goal", "subject", "audience", "copy",
        "actions", "assets", "evidence", "constraints",
    })
    schema = _enum(b["schema"], {"dmh.brief.v1"}, "brief.schema")
    brief_id = _slug(b["id"], "brief.id")
    locale = _enum(b["locale"], {"en", "ko"}, "brief.locale")
    goal = _text(b["goal"], "brief.goal", 500)
    subject = _text(b["subject"], "brief.subject", 500)
    audience = _text(b["audience"], "brief.audience", 500, allow_empty=True)

    c = _object(b["copy"], "brief.copy",
                {"headline", "lead", "adjacent_heading", "adjacent_lead"},
                {"hero_subject_label"})
    copy = {
        "headline": _text(c["headline"], "brief.copy.headline", 240),
        "lead": _text(c["lead"], "brief.copy.lead", 1200, allow_empty=True),
        "adjacent_heading": _text(c["adjacent_heading"], "brief.copy.adjacent_heading", 240),
        "adjacent_lead": _text(c["adjacent_lead"], "brief.copy.adjacent_lead", 1200, allow_empty=True),
    }
    # Explicit permission for one optional noninteractive hero label. The
    # subject remains metadata: never derive display copy from it.
    if "hero_subject_label" in c:
        label = _text(c["hero_subject_label"], "brief.copy.hero_subject_label", 80)
        if any(ch in "\n\t\u2028\u2029" for ch in label) or not any(ch.isalnum() for ch in label):
            _error("brief.copy.hero_subject_label", "expected one meaningful plain-text label")
        copy["hero_subject_label"] = label
    con = _object(b["constraints"], "brief.constraints",
                  {"allow_media", "tone", "preserve_marker_scope"}, {"allow_ornament", "font_pack", "evidence_purpose"})
    constraints = {
        "allow_media": _boolean(con["allow_media"], "brief.constraints.allow_media"),
        "tone": _text(con["tone"], "brief.constraints.tone", 200, allow_empty=True),
        "preserve_marker_scope": _boolean(con["preserve_marker_scope"],
                                          "brief.constraints.preserve_marker_scope"),
    }
    # Do not insert a default field into previously valid normalized briefs.
    # Native decoration and raster media are separate explicit permissions.
    if "allow_ornament" in con:
        constraints["allow_ornament"] = _boolean(
            con["allow_ornament"], "brief.constraints.allow_ornament")
    if "font_pack" in con:
        selected = _enum(con["font_pack"], font_pack.PACK_IDS,
                         "brief.constraints.font_pack")
        manifest = font_pack.get_font_pack_manifest(selected)
        if manifest is None:
            _error("brief.constraints.font_pack", "unknown native font pack")
        if locale != manifest.locale:
            language = "an English" if manifest.locale == "en" else "a Korean"
            _error("brief.constraints.font_pack", f"the native font pack requires {language} brief")
        constraints["font_pack"] = selected
    if "evidence_purpose" in con:
        constraints["evidence_purpose"] = _enum(con["evidence_purpose"], {ORDERED_PURPOSE},
                                                "brief.constraints.evidence_purpose")
    if not constraints["preserve_marker_scope"]:
        _error("brief.constraints.preserve_marker_scope", "must be true in the first slice")

    actions: list[dict[str, Any]] = []
    action_ids: set[str] = set()
    for i, raw in enumerate(_array(b["actions"], "brief.actions", MAX_ACTIONS)):
        where = f"brief.actions[{i}]"
        item = _object(raw, where, {"id", "label", "href"})
        aid = _slug(item["id"], where + ".id")
        _unique(aid, action_ids, where + ".id")
        actions.append({
            "id": aid,
            "label": _text(item["label"], where + ".label", 100),
            "href": _enum(item["href"], LOCAL_ANCHORS, where + ".href"),
        })

    assets: list[dict[str, Any]] = []
    asset_ids: set[str] = set()
    asset_paths: set[str] = set()
    for i, raw in enumerate(_array(b["assets"], "brief.assets", MAX_ASSETS)):
        where = f"brief.assets[{i}]"
        item = _object(raw, where, {
            "id", "path", "alt", "license", "width", "height", "focal_x", "focal_y",
        })
        aid = _slug(item["id"], where + ".id")
        _unique(aid, asset_ids, where + ".id")
        path = _asset_path(item["path"], where + ".path")
        # Re-use an existing asset ID instead of introducing a second alias
        # path; also reject case/normalization collisions on other platforms.
        _unique(unicodedata.normalize("NFC", path).casefold(), asset_paths, where + ".path")
        width = _integer(item["width"], where + ".width", 1, MAX_DIMENSION)
        height = _integer(item["height"], where + ".height", 1, MAX_DIMENSION)
        if width * height > MAX_PIXELS:
            _error(where, f"declared dimensions exceed {MAX_PIXELS} pixels")
        assets.append({
            "id": aid, "path": path,
            "alt": _text(item["alt"], where + ".alt", 300, allow_empty=True),
            "license": _text(item["license"], where + ".license", 240),
            "width": width, "height": height,
            "focal_x": _number(item["focal_x"], where + ".focal_x", 0, 1),
            "focal_y": _number(item["focal_y"], where + ".focal_y", 0, 1),
        })

    evidence: list[dict[str, Any]] = []
    evidence_ids: set[str] = set()
    for i, raw in enumerate(_array(b["evidence"], "brief.evidence", MAX_EVIDENCE)):
        where = f"brief.evidence[{i}]"
        item = _object(raw, where, {"id", "title", "body", "asset_id"}, {"label"})
        eid = _slug(item["id"], where + ".id")
        _unique(eid, evidence_ids, where + ".id")
        asset_id = item["asset_id"]
        if asset_id is not None:
            asset_id = _slug(asset_id, where + ".asset_id")
            if asset_id not in asset_ids:
                _error(where + ".asset_id", "unknown supplied asset")
        evidence.append({
            "id": eid,
            "title": _text(item["title"], where + ".title", 240),
            "body": _text(item["body"], where + ".body", 1500),
            "asset_id": asset_id,
            "label": _text(item.get("label", ""), where + ".label", 100, allow_empty=True),
        })

    if constraints.get("evidence_purpose") == ORDERED_PURPOSE:
        selected = [e["asset_id"] for e in evidence]
        if (not constraints["allow_media"] or constraints.get("allow_ornament", False)
                or "font_pack" in constraints or "hero_subject_label" in copy
                or not copy["lead"].strip() or not copy["adjacent_lead"].strip()
                or len(actions) != 1 or actions[0]["href"] != "#dmh-adjacent"
                or len(evidence) != 3 or len(assets) != 3 or set(selected) != asset_ids
                or any(not e["label"].strip() for e in evidence)
                or any(not a["alt"].strip() or 2 * a["width"] != 3 * a["height"] for a in assets)):
            _error("brief.constraints.evidence_purpose",
                   "ordered instructions require one text hero action, three labeled stages and their distinct 3:2 images only")

    if "hero_subject_label" in copy:
        # A label that exactly duplicates another entire locked display slot
        # is ambiguous/redundant in this first optional role. Subject words
        # within otherwise distinct required sentences remain valid.
        label = " ".join(copy["hero_subject_label"].split())
        existing = [v for k, v in copy.items() if k != "hero_subject_label"]
        existing += [item["label"] for item in actions]
        existing += [item[k] for item in evidence for k in ("title", "body", "label")]
        if label in {" ".join(v.split()) for v in existing}:
            _error("brief.copy.hero_subject_label", "must be distinct from complete locked display fields")

    if "font_pack" in constraints:
        # The whole locked renderable roster is screened before any layout
        # selection. This is a conservative measured cmap intersection, not
        # browser selection, shaping, licensing or actual font-file evidence.
        selected = constraints["font_pack"]
        _check_font_text(selected, subject, "brief.subject")
        for key, text in copy.items():
            _check_font_text(selected, text, "brief.copy." + key)
        for i, item in enumerate(actions):
            _check_font_text(selected, item["label"], f"brief.actions[{i}].label")
        for i, item in enumerate(evidence):
            for key in ("title", "body", "label"):
                _check_font_text(selected, item[key], f"brief.evidence[{i}].{key}")
        for i, item in enumerate(assets):
            _check_font_text(selected, item["alt"], f"brief.assets[{i}].alt")

    return {
        "schema": schema, "id": brief_id, "locale": locale,
        "goal": goal, "subject": subject, "audience": audience,
        "copy": copy, "actions": actions, "assets": assets,
        "evidence": evidence, "constraints": constraints,
    }


# Tuple format: (kind, lower/choices, upper/None, default). These are the
# explicit first-slice numeric domains, not generalized aesthetic conclusions.
_HERO_KNOBS = {
    "axis_stack": {
        "text_width": ("number", 0.34, 0.78, 0.60),
        "stage_height": ("number", 0.58, 1.0, 0.78),
        "content_align": ("enum", {"center", "start"}, None, "center"),
    },
    "split": {
        "lead_weight": ("number", 0.36, 0.63, 0.50),
        "gap_w": ("number", 0.025, 0.085, 0.05),
        "media_aspect": ("number", 1.0, 2.4, 1.4),
        "content_align": ("enum", {"start", "center"}, None, "start"),
    },
    "intro_panorama": {
        "intro_mode": ("enum", {"center", "split_decision"}, None, "split_decision"),
        "wrap_width": ("number", 0.84, 0.94, 0.90),
        "intro_gap_px": ("integer", 24, 64, 36),
    },
    "intro_gallery_rail": {"rail_ratio": ("number", 0.34, 0.34, 0.34)},
}
_ADJACENT_KNOBS = {
    "ruled_ledger": {
        "label_weight": ("number", 0.28, 0.45, 0.33),
        "row_pad_px": ("integer", 16, 36, 24),
    },
    "evidence_grid": {
        "columns": ("integer", 2, 3, 2),
        "gap_px": ("integer", 12, 28, 20),
        "feature_weight": ("number", 1.0, 2.0, 1.0),
    },
    "split": {
        "lead_weight": ("number", 0.40, 0.60, 0.50),
        "gap_w": ("number", 0.025, 0.085, 0.04),
    },
    "intro_gallery_rail": {},
    "ordered_stream": {},
}


_ORNAMENT_KNOBS = {
    "form": ("enum", {"fold", "weave"}, None, None),  # explicit, no silent form default
    "relief": ("enum", {"contour", "layered"}, None, "contour"),
    "repeats": ("integer", 3, 5, 3),
}


def _knobs(raw: Any, where: str, specs: dict[str, tuple]) -> dict[str, Any]:
    supplied = _object(raw, where, set(), set(specs))
    result: dict[str, Any] = {}
    for key, (kind, low, high, default) in specs.items():
        v = supplied.get(key, default)
        field = f"{where}.{key}"
        if kind == "number":
            result[key] = _number(v, field, low, high)
        elif kind == "integer":
            result[key] = _integer(v, field, low, high)
        else:
            result[key] = _enum(v, low, field)
    return result


def _exact_ids(raw: Any, where: str, expected: list[str]) -> list[str]:
    supplied = [
        _slug(item, f"{where}[{i}]")
        for i, item in enumerate(_array(raw, where, len(expected)))
    ]
    if len(set(supplied)) != len(supplied):
        _error(where, "duplicate ID")
    if supplied != expected:
        _error(where, "must preserve all supplied IDs once, in original order")
    return supplied


def gallery_rail_brief_eligible(brief: dict[str, Any]) -> bool:
    """Structural profile gate on a validated brief, not actual source visibility."""
    constraints = brief["constraints"]
    copy = brief["copy"]
    actions = brief["actions"]
    evidence = brief["evidence"]
    if (constraints["allow_media"] is not True or constraints.get("allow_ornament") is not False
            or constraints.get("font_pack") != {"en": "en_fraunces_dm", "ko": "ko_wanted_variable"}[brief["locale"]]
            or "hero_subject_label" in copy
            or any(not copy[k].strip() for k in ("headline", "lead", "adjacent_heading", "adjacent_lead"))
            or len(actions) != 1 or actions[0]["href"] != "#dmh-adjacent"
            or len(evidence) != 3):
        return False
    assets = {a["id"]: a for a in brief["assets"]}
    selected = [e["asset_id"] for e in evidence]
    if len(set(selected)) != 3 or any(aid not in assets for aid in selected):
        return False
    return all(a["alt"].strip() and 10 * a["width"] >= 9 * a["height"]
               and 50 * a["width"] <= 89 * a["height"] for a in (assets[aid] for aid in selected))


def validate_recipe(value: dict[str, Any], brief: dict[str, Any]) -> dict[str, Any]:
    """Admit a recipe against the complete supplied brief without mutating either."""
    b = validate_brief(brief)
    r = _object(value, "recipe", {
        "schema", "brief_id", "hero", "adjacent", "theme", "treatments",
    })
    schema = _enum(r["schema"], {"dmh.recipe.v1"}, "recipe.schema")
    brief_id = _slug(r["brief_id"], "recipe.brief_id")
    if brief_id != b["id"]:
        _error("recipe.brief_id", "does not match the supplied brief")

    assets = {asset["id"]: asset for asset in b["assets"]}
    roster = b["evidence"]
    allow_media = b["constraints"]["allow_media"]
    h = _object(r["hero"], "recipe.hero", {
        "layout", "variant", "media_id", "action_ids", "knobs",
    })
    hero_layout = _enum(h["layout"], set(_HERO_KNOBS), "recipe.hero.layout")
    hero_variant = _enum(h["variant"], {"text", "image", "facts", "ornament"}, "recipe.hero.variant")
    if hero_layout == "intro_panorama" and hero_variant != "image":
        _error("recipe.hero.variant", "intro_panorama requires an actual wide image")
    if hero_layout == "intro_gallery_rail" and (
            hero_variant != "text" or not gallery_rail_brief_eligible(b)):
        _error("recipe.hero.layout", "gallery rail requires the exact text-hero, three-image structural profile")
    if hero_variant == "ornament" and not b["constraints"].get("allow_ornament", False):
        _error("recipe.hero.variant", "native ornament requires explicit brief permission")
    hero_media = h["media_id"]
    if hero_variant == "image":
        if not allow_media:
            _error("recipe.hero.variant", "media is not permitted by the brief")
        hero_media = _slug(hero_media, "recipe.hero.media_id")
        if hero_media not in assets:
            _error("recipe.hero.media_id", "unknown supplied image asset")
        if not assets[hero_media]["alt"].strip():
            _error("recipe.hero.media_id", "meaningful proof image requires supplied alternative text")
        if hero_layout == "intro_panorama":
            # Exact inclusive declared aspect 33/20..14/5. This is a narrow
            # compatibility envelope, not measured media quality. The CLI
            # still checks actual local raster headers and asset custody.
            width, height = assets[hero_media]["width"], assets[hero_media]["height"]
            if 20 * width < 33 * height or 5 * width > 14 * height:
                _error("recipe.hero.media_id", "intro_panorama requires a declared width/height ratio from 1.65 to 2.80")
    elif hero_media is not None:
        _error("recipe.hero.media_id", "must be null when the hero variant is not image")
    if hero_variant == "facts" and not roster:
        _error("recipe.hero.variant", "facts requires actual supplied evidence")
    if hero_layout == "split" and hero_variant == "text" and not b["copy"]["lead"].strip():
        _error("recipe.hero.variant", "text split needs a supplied supporting lead")

    hero_specs = _HERO_KNOBS[hero_layout]
    if "hero_subject_label" in b["copy"]:
        # This conditional enum is a semantic display choice, not a new
        # layout, mutable text field or catalog-specific geometric knob.
        hero_specs = {**hero_specs, "subject_label": ("enum", {"show", "omit"}, None, "omit")}
    hero = {
        "layout": hero_layout,
        "variant": hero_variant,
        "media_id": hero_media,
        "action_ids": _exact_ids(h["action_ids"], "recipe.hero.action_ids",
                                 [a["id"] for a in b["actions"]]),
        "knobs": _knobs(h["knobs"], "recipe.hero.knobs", hero_specs),
    }
    if (hero_variant == "ornament" and hero_layout == "axis_stack"
            and hero["knobs"]["content_align"] != "center"):
        _error("recipe.hero.knobs.content_align", "axis ornament requires centered content")
    if (hero_layout == "intro_panorama"
            and hero["knobs"]["intro_mode"] == "split_decision"
            and not b["copy"]["lead"].strip()):
        _error("recipe.hero.knobs.intro_mode", "split_decision requires a supplied supporting lead")

    adj = _object(r["adjacent"], "recipe.adjacent",
                  {"layout", "variant", "evidence_ids", "knobs"}, {"image_evidence_ids"})
    adjacent_layout = _enum(adj["layout"], set(_ADJACENT_KNOBS), "recipe.adjacent.layout")
    variants = {"text", "facts"} if adjacent_layout == "ruled_ledger" else {"text", "image", "facts"}
    if adjacent_layout == "evidence_grid":
        variants |= {"mixed"}
    if adjacent_layout in {"intro_gallery_rail", "ordered_stream"}:
        variants = {"image"}
    adjacent_variant = _enum(adj["variant"], variants, "recipe.adjacent.variant")
    ordered = adjacent_layout == "ordered_stream"
    if ordered != (b["constraints"].get("evidence_purpose") == ORDERED_PURPOSE):
        _error("recipe.adjacent.layout", "ordered_stream requires explicit ordered instruction purpose and vice versa")
    if ordered and (hero_layout != "axis_stack" or hero_variant != "text"
                    or hero["knobs"] != ORDERED_HERO_KNOBS):
        _error("recipe.hero", "ordered_stream requires the fixed text introduction")
    if (hero_layout == "intro_gallery_rail") != (adjacent_layout == "intro_gallery_rail"):
        _error("recipe.adjacent.layout", "intro gallery rail requires the matched two-region pair")
    if not roster:
        if adjacent_layout != "split" or adjacent_variant != "text":
            _error("recipe.adjacent", "this layout/variant requires supplied evidence")
        if not b["copy"]["adjacent_lead"].strip():
            _error("recipe.adjacent", "text split without evidence needs a supplied adjacent lead")
    if adjacent_variant != "mixed" and "image_evidence_ids" in adj:
        _error("recipe.adjacent.image_evidence_ids", "only the explicit mixed variant accepts this field")
    if adjacent_variant == "image":
        if not allow_media:
            _error("recipe.adjacent.variant", "media is not permitted by the brief")
        for item in roster:
            aid = item["asset_id"]
            if aid is None:
                _error("recipe.adjacent.variant", "image variant requires an actual asset for every supplied evidence item")
            if not assets[aid]["alt"].strip():
                _error("recipe.adjacent.variant", "meaningful evidence images require supplied alternative text")
    adjacent = {
        "layout": adjacent_layout, "variant": adjacent_variant,
        "evidence_ids": _exact_ids(adj["evidence_ids"], "recipe.adjacent.evidence_ids",
                                   [e["id"] for e in roster]),
        "knobs": _knobs(adj["knobs"], "recipe.adjacent.knobs", _ADJACENT_KNOBS[adjacent_layout]),
    }

    if adjacent_variant == "mixed":
        where = "recipe.adjacent.image_evidence_ids"
        if not allow_media or len(roster) < 2 or "image_evidence_ids" not in adj:
            _error(where, "mixed requires permitted media and an explicit ordered proper subset")
        ids = [_slug(item, f"{where}[{i}]")
               for i, item in enumerate(_array(adj["image_evidence_ids"], where, len(roster)))]
        chosen = set(ids)
        if (not 0 < len(ids) < len(roster) or len(chosen) != len(ids)
                or ids != [e["id"] for e in roster if e["id"] in chosen]):
            _error(where, "must be a nonempty proper subset in original record order")
        selected = [e["asset_id"] for e in roster if e["id"] in chosen]
        if (None in selected or len(set(selected)) != len(selected)
                or any(not assets[aid]["alt"].strip() for aid in selected)):
            _error(where, "each selected record requires a distinct supplied meaningful-alt image")
        if adjacent["knobs"]["feature_weight"] != 1:
            _error("recipe.adjacent.knobs.feature_weight", "mixed grid has no featured priority")
        if adjacent["knobs"]["columns"] > len(roster):
            _error("recipe.adjacent.knobs.columns", "mixed grid cannot reserve unused columns")
        adjacent["image_evidence_ids"] = ids

    th = _object(r["theme"], "recipe.theme", {"palette", "font_pair", "density"})
    pal = _object(th["palette"], "recipe.theme.palette", set(PALETTE_ROLES))
    palette = {role: _hex(pal[role], "recipe.theme.palette." + role) for role in PALETTE_ROLES}
    for fg, bg in (
        ("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
        ("muted", "surface"), ("accent_ink", "accent"),
    ):
        ratio = contrast_ratio(palette[fg], palette[bg])
        if ratio < 4.5:
            _error("recipe.theme.palette",
                   f"{fg} on {bg} has nominal contrast {ratio:.2f}:1; needs at least 4.5:1")
    selected_pack = b["constraints"].get("font_pack")
    font_pairs = {selected_pack} if selected_pack is not None else {"system_sans", "system_editorial"}
    theme = {
        "palette": palette,
        "font_pair": _enum(th["font_pair"], font_pairs, "recipe.theme.font_pair"),
        "density": _enum(th["density"], {"calm", "regular", "compact"}, "recipe.theme.density"),
    }

    if hero_layout == "intro_gallery_rail" and theme["density"] != "calm":
        _error("recipe.theme.density", "the first gallery rail profile has fixed calm density")
    if ordered and (theme["density"], theme["font_pair"]) != ("calm", "system_editorial"):
        _error("recipe.theme", "ordered_stream requires calm system editorial typography")
    treatments: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for i, raw in enumerate(_array(r["treatments"], "recipe.treatments", 8)):
        where = f"recipe.treatments[{i}]"
        tr = _object(raw, where, {"id", "target", "knobs"})
        tid = _enum(tr["id"], TREATMENT_IDS, where + ".id")
        target = _enum(tr["target"], {"hero", "adjacent"}, where + ".target")
        pair = (tid, target)
        if pair in seen:
            _error(where, "duplicate treatment/target pair")
        seen.add(pair)
        region = hero if target == "hero" else adjacent
        if tid == "subject_slot" and not (
                region["variant"] == "image" or target == "adjacent" and region["variant"] == "mixed"):
            _error(where, "subject_slot requires an actual image variant")
        if tid == "quiet_seam" and target != "adjacent":
            _error(where, "quiet_seam is adjacent-only")
        if tid == "ink_outline" and region["layout"] not in {"split", "ruled_ledger", "evidence_grid"}:
            _error(where, "ink_outline requires a split, grid, or ledger layout")
        if tid == "ink_outline" and target == "hero" and hero_variant == "ornament":
            _error(where, "hero ornament excludes another hero outline treatment")
        if tid == "semantic_ornament":
            if target != "hero" or hero_variant != "ornament":
                _error(where, "semantic_ornament requires the hero ornament variant")
            _object(tr["knobs"], where + ".knobs", {"form"}, {"relief", "repeats"})
            knobs = _knobs(tr["knobs"], where + ".knobs", _ORNAMENT_KNOBS)
        else:
            _object(tr["knobs"], where + ".knobs", set())
            knobs = {}
        treatments.append({"id": tid, "target": target, "knobs": knobs})
    if hero_variant == "ornament" and ("semantic_ornament", "hero") not in seen:
        _error("recipe.treatments", "hero ornament requires exactly one semantic_ornament treatment")
    if hero_layout == "intro_gallery_rail" and treatments != [
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "subject_slot", "target": "adjacent", "knobs": {}}]:
        _error("recipe.treatments", "gallery rail requires its exact ordered two treatments")
    if ordered and treatments != [
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "subject_slot", "target": "adjacent", "knobs": {}}]:
        _error("recipe.treatments", "ordered_stream requires its exact two treatments")

    return {
        "schema": schema, "brief_id": brief_id,
        "hero": hero, "adjacent": adjacent, "theme": theme, "treatments": treatments,
    }


def _no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _error("JSON", "duplicate object key")
        result[key] = value
    return result


def _no_constant(_: str) -> None:
    _error("JSON", "nonfinite numeric constant")


def _read_json(path: str | Path) -> Any:
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
    except (OSError, TypeError, ValueError) as exc:
        raise ContractError("JSON: could not read supplied document") from exc
    if len(raw) > MAX_JSON_BYTES:
        _error("JSON", f"document exceeds {MAX_JSON_BYTES} bytes")
    try:
        text = raw.decode("utf-8")
        return json.loads(text, object_pairs_hook=_no_duplicate_pairs,
                          parse_constant=_no_constant)
    except ContractError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise ContractError("JSON: invalid UTF-8 JSON document") from exc


def load_brief(path: str | Path) -> dict[str, Any]:
    return validate_brief(_read_json(path))


def load_recipe(path: str | Path, brief: dict[str, Any]) -> dict[str, Any]:
    return validate_recipe(_read_json(path), brief)

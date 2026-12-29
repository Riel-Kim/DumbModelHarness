"""Small deterministic candidate planner for the first static development slice."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .contract import (ContractError, validate_brief, validate_recipe, gallery_rail_brief_eligible,
                       ORDERED_PURPOSE, ORDERED_HERO_KNOBS)
from .palette_selection import validate_palette_selection


DEFAULT_CATALOG = Path(__file__).resolve().parent.parent / "catalog" / "formulas.json"
MIXED_CATALOG = DEFAULT_CATALOG.with_name("mixed-media-extension.json")
GALLERY_CATALOG = DEFAULT_CATALOG.with_name("gallery-intro-rail-extension.json")
GALLERY_PROFILE = "intro-gallery-rail"
ORDERED_CATALOG = DEFAULT_CATALOG.with_name("ordered-stream-extension.json")
ORDERED_PROFILE = "ordered-stream"
_GALLERY_BASE_SHA256 = "2b52881bdd44344873bff05c11c1abdad85a2e659bb8a3baeff09cf30ed809d6"
MAX_CATALOG_BYTES = 64 * 1024
MAX_REQUIREMENT_TRIALS = 64
WHOLE_HERO_LAYOUTS = frozenset({"split", "axis_stack", "intro_panorama"})
# Actual first-slice implementation allowlist, not the full research inventory.
_VARIANTS = {
    "hero": {
        "axis_stack": {"text", "image", "ornament"},
        "split": {"text", "image", "facts", "ornament"},
        "intro_panorama": {"image"},
        "intro_gallery_rail": {"text"},
    },
    "adjacent": {
        "ruled_ledger": {"text", "facts"},
        "evidence_grid": {"text", "image", "facts", "mixed"},
        "intro_gallery_rail": {"image"},
        "ordered_stream": {"image"},
        "split": {"text", "image", "facts"},
    },
}
_PARAM_KEYS = {
    ("hero", "axis_stack"): {"text_width", "stage_height", "content_align"},
    ("hero", "split"): {"lead_weight", "gap_w", "media_aspect", "content_align"},
    ("hero", "intro_panorama"): {"intro_mode", "wrap_width", "intro_gap_px"},
    ("hero", "intro_gallery_rail"): {"rail_ratio"},
    ("adjacent", "intro_gallery_rail"): set(),
    ("adjacent", "ordered_stream"): set(),
    ("adjacent", "ruled_ledger"): {"label_weight", "row_pad_px"},
    ("adjacent", "evidence_grid"): {"columns", "gap_px", "feature_weight"},
    ("adjacent", "split"): {"lead_weight", "gap_w"},
}
_TREATMENTS = {
    "subject_slot": {"hero", "adjacent"},
    "editorial_type": {"hero", "adjacent"},
    "quiet_seam": {"adjacent"},
    "ink_outline": {"hero", "adjacent"},
    "semantic_ornament": {"hero"},
}


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("catalog duplicate key: " + key)
        result[key] = value
    return result


def _finite(value: Any) -> bool:
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _plain_list(value: Any) -> bool:
    return (
        isinstance(value, list) and bool(value)
        and all(isinstance(x, str) and 0 < len(x) <= 512 for x in value)
        and len(set(value)) == len(value)
    )


def _keys(value: Any, names: set[str], context: str) -> None:
    if not isinstance(value, dict) or set(value) != names:
        raise ContractError("catalog invalid fields: " + context)


def _params(params: Any, expected: set[str], where: str) -> None:
    _keys(params, expected, where)
    for key, spec in params.items():
        if isinstance(spec, dict) and "values" in spec:
            _keys(spec, {"values", "default"}, where + "." + key)
            if not _plain_list(spec["values"]) or spec["default"] not in spec["values"]:
                raise ContractError("catalog invalid enum: " + where + "." + key)
        else:
            _keys(spec, {"unit", "min", "max", "default"}, where + "." + key)
            if (
                spec["unit"] not in ("ratio", "viewport-height-ratio", "css-px", "count")
                or not all(_finite(spec[x]) for x in ("min", "max", "default"))
                or not spec["min"] <= spec["default"] <= spec["max"]
                or (spec["unit"] in ("count", "css-px")
                    and any(type(spec[x]) is not int for x in ("min", "max", "default")))
            ):
                raise ContractError("catalog invalid numeric prior: " + where + "." + key)


def _read_document(source: Path):
    try:
        if not source.is_file():
            raise ContractError("catalog is not a regular file")
        with source.open("rb") as handle:
            raw = handle.read(MAX_CATALOG_BYTES + 1)
        if len(raw) > MAX_CATALOG_BYTES:
            raise ContractError("catalog exceeds byte limit")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except ContractError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ContractError("catalog could not be read as UTF-8 JSON") from exc
    return raw, data


def load_catalog(path: str | Path | None = None) -> dict:
    """Read bounded data; the additive mixed extension binds the exact base."""
    source = DEFAULT_CATALOG if path is None else Path(path)
    _, data = _read_document(source)
    gallery_extension = type(data) is dict and data.get("schema") == "dmh.catalog.intro_gallery_rail_extension.v1"
    ordered_extension = type(data) is dict and data.get("schema") == "dmh.catalog.ordered_stream_extension.v1"
    if ordered_extension:
        extension = data
        _keys(extension, {"schema", "base_sha256", "region"}, "ordered stream extension")
        if source != ORDERED_CATALOG:
            raise ContractError("ordered stream requires the installed profile")
        base_raw, data = _read_document(DEFAULT_CATALOG)
        if extension["base_sha256"] != _GALLERY_BASE_SHA256 or hashlib.sha256(base_raw).hexdigest() != _GALLERY_BASE_SHA256:
            raise ContractError("ordered stream extension base digest differs")
        _keys(data, {"schema", "version", "qualification", "regions", "treatments", "deferred"}, "base")
        _keys(data["regions"], {"hero", "adjacent"}, "base regions")
        record = extension["region"]
        _keys(record, {"layout", "variants", "evidence_ids", "observed", "params"}, "ordered stream region")
        if (record["layout"] != "ordered_stream" or record["variants"] != ["image"]
                or record["params"] != {} or type(data["regions"]["adjacent"]) is not list):
            raise ContractError("ordered stream fixed region differs")
        data["regions"]["adjacent"].append(record)
    if gallery_extension:
        extension = data
        _keys(extension, {"schema", "base_sha256", "regions"}, "gallery rail extension")
        base_raw, data = _read_document(DEFAULT_CATALOG)
        if extension["base_sha256"] != _GALLERY_BASE_SHA256 or hashlib.sha256(base_raw).hexdigest() != _GALLERY_BASE_SHA256:
            raise ContractError("catalog gallery rail extension base digest differs")
        _keys(extension["regions"], {"hero", "adjacent"}, "gallery rail extension regions")
        _keys(data, {"schema", "version", "qualification", "regions", "treatments", "deferred"}, "base")
        _keys(data["regions"], {"hero", "adjacent"}, "base regions")
        for region, variant, params in (
                ("hero", "text", {"rail_ratio": {"unit": "ratio", "min": .34, "max": .34, "default": .34}}),
                ("adjacent", "image", {})):
            records = extension["regions"][region]
            if type(records) is not list or len(records) != 1 or type(records[0]) is not dict:
                raise ContractError("catalog gallery rail extension requires one matched record per region")
            record = records[0]
            if (record.get("layout") != "intro_gallery_rail" or record.get("variants") != [variant]
                    or record.get("params") != params or type(data["regions"][region]) is not list):
                raise ContractError("catalog gallery rail extension pair or fixed priors differ")
            data["regions"][region] += records
    if type(data) is dict and data.get("schema") == "dmh.catalog.mixed_extension.v1":
        extension = data
        _keys(extension, {"schema", "base_sha256", "layout", "variant"}, "mixed extension")
        base_raw, data = _read_document(DEFAULT_CATALOG)
        if extension["base_sha256"] != hashlib.sha256(base_raw).hexdigest():
            raise ContractError("catalog mixed extension base digest differs")
        if extension["layout"] != "evidence_grid" or extension["variant"] != "mixed":
            raise ContractError("catalog mixed extension permits only evidence_grid/mixed")
        _keys(data, {"schema", "version", "qualification", "regions", "treatments", "deferred"}, "base")
        _keys(data["regions"], {"hero", "adjacent"}, "base regions")
        records = data["regions"]["adjacent"]
        if type(records) is not list:
            raise ContractError("catalog mixed extension base adjacent records invalid")
        grids = [r for r in records if type(r) is dict and r.get("layout") == "evidence_grid"]
        if (len(grids) != 1 or not _plain_list(grids[0].get("variants"))
                or "mixed" in grids[0]["variants"]):
            raise ContractError("catalog mixed extension needs one ordinary base grid")
        grids[0]["variants"].append("mixed")
    _keys(data, {"schema", "version", "qualification", "regions", "treatments", "deferred"}, "root")
    if (
        data["schema"] != "dmh.catalog.v1" or data["version"] != "0.1.0"
        or data["qualification"] != "development_slice_unverified"
    ):
        raise ContractError("catalog unsupported schema/version/qualification")
    _keys(data["regions"], {"hero", "adjacent"}, "regions")
    for region, records in data["regions"].items():
        if not isinstance(records, list) or len(records) > len(_VARIANTS[region]):
            raise ContractError("catalog invalid region array: " + region)
        seen = set()
        for record in records:
            _keys(record, {"layout", "variants", "evidence_ids", "observed", "params"}, region)
            layout = record["layout"]
            if layout == "intro_gallery_rail" and not gallery_extension:
                raise ContractError("catalog gallery rail needs the exact base-pinned opt-in extension")
            if layout == "ordered_stream" and not ordered_extension:
                raise ContractError("catalog ordered stream needs the exact installed opt-in extension")
            if (
                not isinstance(layout, str) or layout in seen
                or layout not in _VARIANTS[region]
                or not _plain_list(record["variants"])
                or not set(record["variants"]) <= _VARIANTS[region][layout]
                or not _plain_list(record["evidence_ids"])
                or not _plain_list(record["observed"])
            ):
                raise ContractError("catalog unsupported or duplicate layout/variant: " + region)
            seen.add(layout)
            _params(record["params"], _PARAM_KEYS[(region, layout)], region + "." + layout)
    if not isinstance(data["treatments"], list) or len(data["treatments"]) > len(_TREATMENTS):
        raise ContractError("catalog invalid treatment array")
    seen = set()
    for record in data["treatments"]:
        _keys(record, {"id", "targets", "evidence_ids", "observed", "params"}, "treatment")
        key = record["id"]
        if (
            not isinstance(key, str) or key in seen or key not in _TREATMENTS
            or not _plain_list(record["targets"]) or not set(record["targets"]) <= _TREATMENTS[key]
            or not _plain_list(record["evidence_ids"]) or not _plain_list(record["observed"])
        ):
            raise ContractError("catalog invalid treatment")
        if key == "semantic_ornament":
            _params(record["params"], {"form", "relief", "repeats"}, "semantic_ornament")
            p = record["params"]
            if (
                "values" not in p["form"] or not set(p["form"]["values"]) <= {"fold", "weave"}
                or "values" not in p["relief"] or not set(p["relief"]["values"]) <= {"contour", "layered"}
                or p["repeats"].get("unit") != "count"
                or not 3 <= p["repeats"]["min"] <= p["repeats"]["max"] <= 5
            ):
                raise ContractError("catalog ornament params exceed implemented domains")
        elif record["params"] != {}:
            raise ContractError("catalog invalid treatment")
        seen.add(key)
    if not isinstance(data["deferred"], list) or len(data["deferred"]) > 32:
        raise ContractError("catalog invalid deferred array")
    seen = set()
    for record in data["deferred"]:
        _keys(record, {"family", "evidence_ids", "reason"}, "deferred")
        family = record["family"]
        if (
            not isinstance(family, str) or not 0 < len(family) <= 64 or family in seen
            or not _plain_list(record["evidence_ids"])
            or not isinstance(record["reason"], str) or not 0 < len(record["reason"]) <= 512
        ):
            raise ContractError("catalog invalid deferred record")
        seen.add(family)
    return data


def _pick_theme(brief: dict, hero_variant: str) -> dict:
    # Semantic role colors, not a score or website/theme clone. Tone tokens only when explicit.
    tone = brief["constraints"]["tone"].strip().casefold()
    dark = tone in {"dark", "dark editorial", "moody", "dark material", "어두운", "어두운 톤"}
    if dark:
        palette = {
            "canvas": "#182220", "surface": "#23302d", "ink": "#f5f0e6",
            "muted": "#d2d7cf", "accent": "#d9e2a8", "accent_ink": "#182220",
            "border": "#8a9b95",
        }
    else:
        palette = {
            "canvas": "#f4f0e7", "surface": "#fffdf8", "ink": "#202a25",
            "muted": "#48544d", "accent": "#26583f", "accent_ink": "#ffffff",
            "border": "#a7aea3",
        }
    return {
        "palette": palette,
        "font_pair": brief["constraints"].get(
            "font_pack", "system_sans" if hero_variant == "image" else "system_editorial"),
        "density": "calm",
    }


def requirement_context(brief: dict, requirements: dict | None, whole_hero_asset_id: str | None = None):
    """Validate explicit common requirements and bind canonical controller input.

    An explicit whole hero binds an already-required shared owner image.
    It admits only the known base contain layouts; rendered geometry and
    source retention still require independent actual observation.
    """
    if requirements is None:
        if whole_hero_asset_id is not None:
            raise ContractError("planning: whole hero requires common requirements")
        return None, {}
    from .evaluation import _requirements
    requirements = _requirements(brief, requirements)
    try:
        raw = json.dumps(requirements, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
        req = json.loads(raw.decode("utf-8"))
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError("planning: requirements are not canonical JSON") from exc
    header = {"requirements_sha256": hashlib.sha256(raw).hexdigest()}
    if whole_hero_asset_id is not None:
        role = req["media"]["hero"]
        if (type(whole_hero_asset_id) is not str or role["required"] != [whole_hero_asset_id]
                or not any(a["id"] == whole_hero_asset_id and a["alt"].strip() for a in brief["assets"])):
            raise ContractError("planning: whole hero must be the exact required shared owner image")
        header["whole_hero_asset_id"] = whole_hero_asset_id
    return req, header


def mixed_image_evidence_ids(brief: dict, requirements: dict | None) -> tuple[str, ...]:
    """Derive one exact mandatory-media mask; never infer authority from assets.

    Only an explicitly approved mixed task qualifies: at least one mandatory
    image role and at least one record for which no image ID is allowed.
    Optional image roles remain text-only in this narrow mixed formula.
    """
    if requirements is None or not brief["constraints"]["allow_media"]:
        return ()
    roles = requirements["media"]["evidence"]
    evidence = brief["evidence"]
    if not any(not role["required"] and not role["optional"] for role in roles):
        return ()
    assets = {a["id"]: a for a in brief["assets"] if a["alt"].strip()}
    items = [item for item, role in zip(evidence, roles) if role["required"]]
    selected = [item["asset_id"] for item in items]
    if (not 0 < len(items) < len(evidence)
            or None in selected or len(set(selected)) != len(selected)
            or any(aid not in assets for aid in selected)):
        return ()
    return tuple(item["id"] for item in items)


def catalog_source(brief: dict, requirements: dict | None = None,
                   catalog_path: str | Path | None = None) -> Path:
    """Use the extra immutable profile only for an explicit qualifying mixed task."""
    if catalog_path is not None:
        return Path(catalog_path)
    if requirements is not None:
        req, _ = requirement_context(brief, requirements)
        if mixed_image_evidence_ids(brief, req):
            return MIXED_CATALOG
    return DEFAULT_CATALOG


def gallery_rail_requirements_eligible(brief: dict, requirements: dict | None,
                                        whole_hero_asset_id: str | None = None) -> bool:
    """Exact common role gate, not inference from media or subject."""
    if (requirements is None or whole_hero_asset_id is not None
            or not gallery_rail_brief_eligible(brief)):
        return False
    if (requirements["copy"]["hero_fact_excerpt_ids"] or requirements["copy"]["optional_ui_labels"]
            or requirements["media"]["hero"] != {"required": [], "optional": [], "max": 0}):
        return False
    return requirements["media"]["evidence"] == [
        {"id": e["id"], "required": [e["asset_id"]], "optional": [], "max": 1}
        for e in brief["evidence"]
    ]


def ordered_stream_requirements_eligible(brief: dict, requirements: dict | None,
                                         whole_hero_asset_id: str | None = None) -> bool:
    """Use the same exact owner-role predicate as common evaluation."""
    from .evaluation import ordered_stream_requirements_eligible as eligible
    return eligible(brief, requirements, whole_hero_asset_id)


def prequalify_recipe(brief: dict, recipe: dict, requirements: dict,
                      *, whole_hero_asset_id: str | None = None) -> str:
    """Check actual canonical compiled static markup, never rendered geometry."""
    from .compiler import compile_page
    from .checks import static_check
    from .evaluation import semantic_check

    if recipe["adjacent"]["layout"] == "ordered_stream" and not ordered_stream_requirements_eligible(
            brief, requirements, whole_hero_asset_id):
        return "common_rejected"
    if recipe["hero"]["layout"] == "intro_gallery_rail" and not gallery_rail_requirements_eligible(
            brief, requirements, whole_hero_asset_id):
        return "common_rejected"
    if recipe["adjacent"]["variant"] == "mixed":
        expected_mask = mixed_image_evidence_ids(brief, requirements)
        if not expected_mask or tuple(recipe["adjacent"]["image_evidence_ids"]) != expected_mask:
            return "common_rejected"
    if whole_hero_asset_id is not None:
        hero = recipe["hero"]
        if (hero["layout"] not in WHOLE_HERO_LAYOUTS or hero["variant"] != "image"
                or hero["media_id"] != whole_hero_asset_id):
            return "framing_rejected"
    try:
        html = compile_page(brief, recipe)
    except ContractError:
        return "contract_rejected"
    if static_check(brief, recipe, html)["static_status"] != "pass":
        return "production_rejected"
    common = semantic_check(brief, html, requirements)
    if common["static_status"] != "pass":
        return "common_unknown" if common["static_status"] == "UNKNOWN" else "common_rejected"
    return "pass"


def plan(brief: dict, catalog_path: str | Path | None = None, *,
         palette_selection: dict | None = None,
         requirements: dict | None = None,
         whole_hero_asset_id: str | None = None) -> dict:
    """Filter and select at most five distinct ordinary-flow dev candidates.

    All supplied action/evidence IDs are retained in their original order.
    No model, network, asset generation or actual browser validation occurs here.
    A caller's optional preapproved palette selection is data-only; no sampling
    or approval inference here. Explicit requirements prequalify before the
    choice cap. Without either opt-in, the legacy plan is unchanged.
    """
    brief = validate_brief(brief)
    req, requirement_header = requirement_context(brief, requirements, whole_hero_asset_id)
    if palette_selection is not None:
        palette_selection = validate_palette_selection(brief, palette_selection)
    source = catalog_source(brief, req, catalog_path)
    ordered = brief["constraints"].get("evidence_purpose") == ORDERED_PURPOSE
    if ordered != (source == ORDERED_CATALOG):
        raise ContractError("ordered instructions require explicit installed ordered-stream profile and vice versa")
    catalog = load_catalog(source)
    mixed_ids = mixed_image_evidence_ids(brief, req)
    output = {
        "schema": "dmh.plan.v1",
        "catalog_version": catalog["version"],
        "brief_id": brief["id"],
        "qualification": catalog["qualification"],
        "status": "ready",
        "choices": [],
        "reasons": [],
    }
    if palette_selection is not None:
        output["palette_selection"] = palette_selection
    trials = 0
    rejected: dict[str, int] = {}
    if req is not None:
        output.update(requirement_header)
        output["prequalification"] = {
            "basis": "compiled_production_and_common_static_only",
            "trials": 0, "rejected": {}, "trial_limit_reached": False,
            "rendered": "UNOBSERVED", "asset_files": "UNOBSERVED",
            "actual_framing": "UNOBSERVED", "human_quality": "UNOBSERVED",
        }
    if ordered:
        if (not any(r["layout"] == "ordered_stream" for r in catalog["regions"]["adjacent"])
                or not ordered_stream_requirements_eligible(brief, req, whole_hero_asset_id)):
            raise ContractError("ordered instructions require the installed profile and exact mandatory stage image requirements")
        output["catalog_profile"] = ORDERED_PROFILE
        theme = _pick_theme(brief, "text")
        if palette_selection is not None:
            theme["palette"] = dict(palette_selection["palettes"][palette_selection["default_id"]])
        recipe = validate_recipe({
            "schema": "dmh.recipe.v1", "brief_id": brief["id"],
            "hero": {"layout": "axis_stack", "variant": "text", "media_id": None,
                     "action_ids": [a["id"] for a in brief["actions"]], "knobs": dict(ORDERED_HERO_KNOBS)},
            "adjacent": {"layout": "ordered_stream", "variant": "image",
                         "evidence_ids": [e["id"] for e in brief["evidence"]], "knobs": {}},
            "theme": theme, "treatments": [
                {"id": "editorial_type", "target": "hero", "knobs": {}},
                {"id": "subject_slot", "target": "adjacent", "knobs": {}},
            ],
        }, brief)
        outcome = prequalify_recipe(brief, recipe, req)
        output["prequalification"]["trials"] = 1
        if outcome == "pass":
            output["choices"].append({"id": "p1", "recipe": recipe,
                "reason": "Explicit ordered instructions. Three consistent copy-first stages with the supplied whole-source images."})
        else:
            output["prequalification"]["rejected"] = {outcome: 1}
            output["status"] = "unsupported"
            output["reasons"].append({"tag": "ORDERED_STREAM_STATIC_REJECTED",
                "detail": "The fixed ordered instruction composition did not pass both static gates."})
        return output

    regions = {
        region: {x["layout"]: x for x in records}
        for region, records in catalog["regions"].items()
    }
    treatments = {x["id"]: set(x["targets"]) for x in catalog["treatments"]}
    gallery_profile = all("intro_gallery_rail" in regions[region] for region in ("hero", "adjacent"))
    if gallery_profile:
        if req is None:
            raise ContractError("planning: gallery rail profile requires explicit common requirements")
        # Bind the explicit controller-selected source even when no rail card
        # survives qualification or a later eligibility projection.
        output["catalog_profile"] = GALLERY_PROFILE
    gallery_eligible = (gallery_profile and gallery_rail_requirements_eligible(brief, req, whole_hero_asset_id)
                        and "hero" in treatments.get("editorial_type", ())
                        and "adjacent" in treatments.get("subject_slot", ()))
    ornament_params = next(
        (x["params"] for x in catalog["treatments"] if x["id"] == "semantic_ornament" and "hero" in x["targets"]),
        {},
    )
    ornament_forms = ornament_params.get("form", {}).get("values", ())
    evidence = brief["evidence"]
    permitted_assets = brief["assets"] if brief["constraints"]["allow_media"] else []
    assets = [x for x in permitted_assets if x["alt"].strip()]
    asset_by_id = {x["id"]: x for x in assets}
    usable_refs = [x for x in evidence if x["asset_id"] in asset_by_id]
    asset_refs = {x["asset_id"] for x in usable_refs}
    # A separate hero asset is preferred; reusing one declared evidence item
    # is a truthful introductory specimen, not a new distinct proof record.
    hero_asset = next((x for x in assets if x["id"] not in asset_refs), assets[0] if assets else None)
    # A distinct panoramic role needs a genuinely wide declared asset; do
    # not stretch the ordinary first hero asset or invent another one.
    wide_assets = [
        x for x in assets
        if 165 * x["height"] <= 100 * x["width"] <= 280 * x["height"]
    ]
    panorama_asset = next(
        (x for x in wide_assets if x["id"] not in asset_refs),
        wide_assets[0] if wide_assets else None,
    )
    if req is not None:
        role = req["media"]["hero"]
        allowed_ids = role["required"] or role["optional"]
        allowed_hero = [a for a in assets if a["id"] in allowed_ids]
        # Distinct ordinary/panoramic options may use different optional
        # supplied assets, never substitute for a required hero.
        def pick(permitted):
            return next((x for x in permitted if x["id"] not in asset_refs),
                        permitted[0] if permitted else None)
        hero_asset = pick(allowed_hero)
        panorama_asset = pick([x for x in allowed_hero if x in wide_assets])
    panorama_record = regions["hero"].get("intro_panorama", {})
    panorama_modes = panorama_record.get("params", {}).get("intro_mode", {}).get("values", ())
    panorama_mode = (
        "split_decision" if brief["copy"]["lead"].strip() and "split_decision" in panorama_modes
        else "center" if "center" in panorama_modes else None
    )
    all_images = bool(evidence) and len(usable_refs) == len(evidence) and len(asset_refs) == len(evidence)
    labelled = bool(evidence) and all(x["label"].strip() for x in evidence)

    def supports(region: str, layout: str, variant: str) -> bool:
        return variant in regions[region].get(layout, {}).get("variants", ())

    def add_reason(tag: str, detail: str) -> None:
        output["reasons"].append({"tag": tag, "detail": detail})

    if gallery_profile and not gallery_eligible:
        add_reason("GALLERY_RAIL_INCOMPATIBLE", "Explicit gallery rail profile does not fit the exact common/structural role requirements.")

    # Empty evidence can support a meaningful text-only split when adjacent lead exists;
    # otherwise do not invent a gallery, count or comparison to populate the slot.
    if not evidence and not brief["copy"]["adjacent_lead"].strip():
        output["status"] = "needs_input"
        add_reason("MISSING_ADJACENT_CONTENT", "Supply evidence or actual adjacent explanation.")
        return output

    if len(assets) < len(permitted_assets):
        add_reason("MISSING_MEDIA_ALT", "Assets without meaningful supplied alternative text are not selected.")
    if not assets:
        add_reason("TEXT_LED", "No permitted media is selected; use supplied copy and evidence only.")
    elif 0 < len(usable_refs) < len(evidence):
        add_reason("PARTIAL_EVIDENCE_MEDIA", "Some evidence has no permitted media; no image-only grid is invented.")
    elif usable_refs and len(asset_refs) < len(usable_refs):
        add_reason("REPEATED_MEDIA", "Repeated asset IDs are not treated as distinct image records.")
    if not evidence:
        add_reason("TEXT_ONLY_ADJACENT", "Use the supplied adjacent explanation without fabricating evidence.")

    # Ordering is a transparent admission policy, not estimated visual quality.
    heroes: list[tuple[str, str]] = []
    adjacent: list[tuple[str, str]] = []

    def add(where: str, target: list, layout: str, variant: str, condition: bool = True) -> None:
        if condition and supports(where, layout, variant) and (layout, variant) not in target:
            target.append((layout, variant))

    if hero_asset is not None:
        add("hero", heroes, "split", "image")
        add("hero", heroes, "intro_panorama", "image", panorama_asset is not None and panorama_mode is not None)
        add("hero", heroes, "axis_stack", "image")
    add("hero", heroes, "axis_stack", "text")
    add("hero", heroes, "split", "facts", bool(evidence and evidence[0]["label"].strip()))
    add("hero", heroes, "split", "text", bool(brief["copy"]["lead"].strip()))
    if mixed_ids:
        add("adjacent", adjacent, "evidence_grid", "mixed")
    if all_images:
        add("adjacent", adjacent, "evidence_grid", "image", len(evidence) >= 2)
        add("adjacent", adjacent, "split", "image", len(evidence) == 1)
    if evidence:
        add("adjacent", adjacent, "ruled_ledger", "facts" if labelled else "text")
        # A custodian may intentionally remove the facts variant in a data-only catalog.
        if not adjacent or not any(a[0] == "ruled_ledger" for a in adjacent):
            add("adjacent", adjacent, "ruled_ledger", "text")
        add("adjacent", adjacent, "evidence_grid", "text", len(evidence) >= 2)
        add("adjacent", adjacent, "split", "facts" if labelled else "text", len(evidence) == 1)
        if len(evidence) == 1 and not any(a[0] == "split" for a in adjacent):
            add("adjacent", adjacent, "split", "text")
    else:
        add("adjacent", adjacent, "split", "text")

    # Two intentionally distinct compositions, not color-only variations.
    # File media permission remains independent of decorative permission.
    # The brief does not declare required imagery; controllers prequalify
    # owner obligations before exposing a packet. Keep genuine image options.
    ornament_heroes = []
    if brief["constraints"].get("allow_ornament", False):
        for layout, form in (("split", "weave"), ("axis_stack", "fold")):
            if supports("hero", layout, "ornament") and form in ornament_forms:
                if layout == "axis_stack":
                    values = regions["hero"][layout]["params"]["content_align"].get("values")
                    if type(values) is not list or not set(values) <= {"center", "start"}:
                        raise ContractError("catalog ornament axis_stack content_align requires the implemented enum")
                    if "center" not in values:
                        continue
                ornament_heroes.append((layout, "ornament"))

    if req is not None:
        if req["media"]["hero"]["required"]:
            heroes = [h for h in heroes if h[1] == "image"]
            ornament_heroes = []
        if whole_hero_asset_id is not None:
            heroes = [h for h in heroes if h[0] in WHOLE_HERO_LAYOUTS and h[1] == "image"]
        if not req["copy"]["hero_fact_excerpt_ids"]:
            heroes = [h for h in heroes if h[1] != "facts"]
        # Entire-image and text variants remain exact. Mixed is a separate
        # locked mandatory-role mask, never an invented partial-image fallback.
        evidence_roles = req["media"]["evidence"]
        needs_images = any(role["required"] for role in evidence_roles)
        allows_all_images = all(
            item["asset_id"] in role["required"] + role["optional"] and role["max"] == 1
            for item, role in zip(evidence, evidence_roles)
        )
        adjacent = [a for a in adjacent if (
            allows_all_images if a[1] == "image" else bool(mixed_ids) if a[1] == "mixed" else not needs_images
        )]
        if any(a[1] == "mixed" for a in adjacent):
            add_reason("EXPLICIT_MIXED_MEDIA", "Use exactly the mandatory supplied image records and keep all remaining records text-only.")
        elif needs_images and not allows_all_images:
            add_reason("REQUIRED_MEDIA_MIX_UNSUPPORTED",
                       "No current adjacent layout can display just the permitted required/optional record images.")
        if not (heroes or ornament_heroes):
            add_reason("REQUIRED_HERO_UNAVAILABLE", "No implemented hero fits the explicit shared role.")
    if not (heroes or ornament_heroes) or not adjacent:
        output["status"] = "unsupported"
        add_reason(
            "NO_COMPATIBLE_LAYOUT",
            "The selected development catalog has no compatible "
            + ("hero" if not (heroes or ornament_heroes) else "adjacent") + " variant.",
        )
        return output

    if ornament_heroes:
        for reason in output["reasons"]:
            if reason["tag"] == "TEXT_LED":
                reason["detail"] = "No permitted file media is selected; copy and evidence remain the only meaningful content."
        add_reason("ORNAMENT_OPT_IN", "Optional native decorative folds or weave, not factual imagery or evidence.")

    def region_knobs(region: str, layout: str) -> dict:
        return {k: value["default"] for k, value in regions[region][layout]["params"].items()}

    def valid_treatments(hero: tuple, adj: tuple) -> list[dict]:
        chosen: list[dict] = []

        def include(key: str, target: str) -> None:
            if target in treatments.get(key, set()):
                chosen.append({"id": key, "target": target, "knobs": {}})

        if hero[1] == "image":
            include("subject_slot", "hero")
        else:
            include("editorial_type", "hero")
        if hero[1] == "ornament":
            chosen.append({
                "id": "semantic_ornament", "target": "hero",
                "knobs": {
                    "form": "weave" if hero[0] == "split" else "fold",
                    "relief": ornament_params["relief"]["default"],
                    "repeats": ornament_params["repeats"]["default"],
                },
            })
        if adj[1] in {"image", "mixed"}:
            include("subject_slot", "adjacent")
        else:
            include("quiet_seam", "adjacent")
        return chosen

    # Small ordinary product (at most 6 × 5) plus at most two native-art
    # heroes. Greedy diversity favors a different
    # hero topology, then adjacent topology, then distinct evidence/media channel.
    # No color-only or knob-only alternatives count as variety.
    if req is not None:
        # Consider real ornament/adjacent combinations before capping the
        # eligible roster, not just a single possibly rejected pairing.
        heroes.extend(ornament_heroes)
    pool = [(h, a) for h in heroes for a in adjacent]
    seen_hero, seen_adj, seen_shapes, seen_channels = set(), set(), set(), set()
    pending = list(ornament_heroes) if req is None else []
    # A paired formula is one explicit atomic trial, not a free regional
    # cross-product. Ordinary diversity is handled by the unchanged pool.
    reserved = [(("intro_gallery_rail", "text"), ("intro_gallery_rail", "image"))] if gallery_eligible else []
    prefer_image = bool(pending and pool and heroes[0][1] == "image")

    def precedence(pair: tuple) -> tuple:
        h, a = pair
        return (heroes.index(h) + adjacent.index(a), heroes.index(h), adjacent.index(a), h, a)

    def diversity(pair: tuple) -> tuple:
        h, a = pair
        return (
            h[0] in seen_hero,
            a[0] in seen_adj,
            (h[0], a[0]) in seen_shapes,
            (h[1], a[1]) in seen_channels,
            *precedence(pair),
        )

    hero_reason = {
        ("axis_stack", "text"): "Centered original headline with ordinary text reflow.",
        ("axis_stack", "image"): "Centered headline with a separately bound original specimen.",
        ("split", "image"): "Separate claim/action and declared supplied media zones.",
        ("split", "text"): "Separate claim/action and supplied supporting text zones.",
        ("split", "facts"): "Claim/action plus a labeled supplied fact excerpt.",
        ("split", "ornament"): "Independent native woven or folded material silhouette beside the real claim/action.",
        ("axis_stack", "ornament"): "Protected centered claim/action with native material decoration in two flanks.",
        ("intro_panorama", "image"): "Independent intro/decision band before one declared wide original media plane.",
        ("intro_gallery_rail", "text"): "One matched headline/decision rail continued into the adjacent gallery.",
    }
    adjacent_reason = {
        "ruled_ledger": "Ruled readable evidence roster.",
        "evidence_grid": "Equal independent evidence records, normal-flow reflow.",
        "split": "Paired reading zones for the supplied adjacent content.",
        "intro_gallery_rail": "Same fixed reading rail with three ordered independent whole-source gallery images.",
    }
    while (pool or pending or reserved) and len(output["choices"]) < 5:
        if req is not None and trials >= MAX_REQUIREMENT_TRIALS:
            break
        if reserved:
            h, a = reserved.pop(0)
            prefer_image = False
        elif pending and not prefer_image:
            h = pending.pop(0)
            # Choose a compatible adjoining real evidence topology. Do not
            # invent a distinct disclosure merely to use another art form.
            a = min(adjacent, key=lambda a: (a[0] in seen_adj, adjacent.index(a)))
        else:
            pair = min(pool, key=diversity)
            h, a = pair
            pool.remove(pair)
            prefer_image = False
        if req is None and h[0] == "intro_panorama" and h[0] in seen_hero:
            continue  # One distinct panorama, not variants of the same wide asset.
        # Alternate variants that change only text/facts labeling within an
        # already seen physical/channel combination are not distinct plans.
        channel = ("image" if h[1] == "image" else "fact" if h[1] == "facts" else "ornament" if h[1] == "ornament" else "text",
                   a[1] if a[1] in {"image", "mixed"} else "text")
        if any(
            item["recipe"]["hero"]["layout"] == h[0]
            and item["recipe"]["adjacent"]["layout"] == a[0]
            and ("image" if item["recipe"]["hero"]["variant"] == "image"
                 else "fact" if item["recipe"]["hero"]["variant"] == "facts"
                 else "ornament" if item["recipe"]["hero"]["variant"] == "ornament" else "text",
                 item["recipe"]["adjacent"]["variant"] if item["recipe"]["adjacent"]["variant"] in {"image", "mixed"} else "text") == channel
            for item in output["choices"]
        ):
            continue
        hk = region_knobs("hero", h[0])
        ak = region_knobs("adjacent", a[0])
        if "hero_subject_label" in brief["copy"]:
            hk["subject_label"] = "show"  # the exact owner-approved, optional display role
        if h[0] == "intro_panorama":
            hk["intro_mode"] = panorama_mode
        if h == ("axis_stack", "ornament"):
            hk["content_align"] = "center"
        if h[0] == "split" and h[1] == "image":
            # Prefer an intrinsic aspect in the supported interval; this is
            # not a guarantee of focal safety, which actual render must check.
            spec = regions["hero"][h[0]]["params"]["media_aspect"]
            hk["media_aspect"] = max(spec["min"], min(spec["max"], hero_asset["width"] / hero_asset["height"]))
        if a[0] == "evidence_grid":
            # No featured priority is supplied in v1's brief, so preserve equal weight.
            ak["feature_weight"] = 1
            if len(evidence) >= 3:
                spec = regions["adjacent"][a[0]]["params"]["columns"]
                ak["columns"] = min(spec["max"], max(spec["min"], 3))
        theme = _pick_theme(brief, h[1])
        if palette_selection is not None:
            theme["palette"] = dict(palette_selection["palettes"][palette_selection["default_id"]])
        recipe_input = {
            "schema": "dmh.recipe.v1",
            "brief_id": brief["id"],
            "hero": {
                "layout": h[0], "variant": h[1],
                "media_id": (panorama_asset if h[0] == "intro_panorama" else hero_asset)["id"] if h[1] == "image" else None,
                "action_ids": [x["id"] for x in brief["actions"]],
                "knobs": hk,
            },
            "adjacent": {
                "layout": a[0], "variant": a[1],
                "evidence_ids": [x["id"] for x in evidence], "knobs": ak,
            },
            "theme": theme,
            "treatments": valid_treatments(h, a),
        }
        if a[1] == "mixed":
            recipe_input["adjacent"]["image_evidence_ids"] = list(mixed_ids)
        if req is None:
            recipe = validate_recipe(recipe_input, brief)
        else:
            trials += 1
            try:
                recipe = validate_recipe(recipe_input, brief)
            except ContractError:
                outcome = "contract_rejected"
            else:
                outcome = prequalify_recipe(brief, recipe, req, whole_hero_asset_id=whole_hero_asset_id)
            if outcome != "pass":
                rejected[outcome] = rejected.get(outcome, 0) + 1
                if h[0] == "intro_gallery_rail":
                    add_reason("GALLERY_RAIL_STATIC_REJECTED", "Matched gallery rail did not pass both compiled static gates; ordinary choices remain separate.")
                continue
        reason = hero_reason[h] + " " + adjacent_reason[a[0]]
        if a[1] == "image":
            reason += " Each item retains its distinct supplied media."
        elif a[1] == "mixed":
            reason += " Only the exact mandatory records retain their distinct supplied media; other records stay text-only."
        elif usable_refs:
            reason += " Adjacent text-only variation omits optional media."
        output["choices"].append({
            "id": "p" + str(len(output["choices"]) + 1),
            "reason": reason,
            "recipe": recipe,
        })
        seen_hero.add(h[0])
        seen_adj.add(a[0])
        seen_shapes.add((h[0], a[0]))
        seen_channels.add((h[1], a[1]))
    if req is not None:
        output["prequalification"].update({
            "trials": trials, "rejected": rejected,
            "trial_limit_reached": bool(pool or pending or reserved) and trials >= MAX_REQUIREMENT_TRIALS,
        })
        if not output["choices"]:
            output["status"] = "unsupported"
            add_reason("NO_STATIC_COMPATIBLE_CHOICE",
                       "No candidate passed both production and common static checks within the implemented search.")
    if len(output["choices"]) < 3:
        add_reason("LIMITED_DISTINCT_CHOICES", "Only materially different compatible choices are returned.")
    return output

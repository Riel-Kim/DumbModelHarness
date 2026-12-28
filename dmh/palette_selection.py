"""Pure controller palette selection records for optional frozen choices.

A caller supplies the exact successful suggestion report and explicitly
approved IDs/default. Validation is data-only; it does not sample an asset,
infer approval, attest pixels or open any file. The report digest is a custody
binding to independently verified caller evidence, not a signature.
"""
from __future__ import annotations

import hashlib
import json
import re

from .contract import ContractError, PALETTE_ROLES, contrast_ratio, validate_brief

_SCHEMA = "dmh.palette_selection.v1"
_ART_IDS = ("art_light", "art_dark", "art_light_secondary")
_OWNER_IDS = ("owner_supplied",)
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
_PAIRS = (("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
          ("muted", "surface"), ("accent_ink", "accent"))
_RECORD = {"schema", "brief_id", "brief_sha256", "default_id", "ids", "source", "palettes"}
_SOURCE = {"kind", "report_sha256", "asset_id", "asset_sha256", "asset_bytes",
           "decoded_width", "decoded_height", "expected_asset_sha256_matched"}
_MAX_REPORT = 64 * 1024
_MAX_ART_BYTES = 8 * 1024 * 1024
_MAX_ART_PIXELS = 8 * 1024 * 1024


def _error(detail):
    raise ContractError("palette selection: " + detail)


def _fields(value, keys, where):
    if type(value) is not dict or set(value) != set(keys):
        _error("invalid fields in " + where)
    return value


def _canonical(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError("palette selection: noncanonical report/record") from exc


def _digest(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _role_map(value):
    _fields(value, PALETTE_ROLES, "role palette")
    if any(type(v) is not str or _HEX.fullmatch(v) is None for v in value.values()):
        _error("all palette roles require exact six-digit RGB hex")
    result = {r: value[r].lower() for r in PALETTE_ROLES}
    if any(contrast_ratio(result[f], result[g]) < 4.5 for f, g in _PAIRS):
        _error("nominal text role contrast below 4.5:1")
    return result


def _ids(value, available):
    if (type(value) not in (list, tuple) or not 0 < len(value) <= len(available)
            or any(type(k) is not str for k in value)
            or len(set(value)) != len(value) or not set(value) <= set(available)):
        _error("approved IDs must be nonempty unique offered palette IDs")
    return [k for k in available if k in value]


def _asset(b, aid):
    if type(aid) is not str or not b["constraints"]["allow_media"]:
        _error("art palette requires a declared permitted asset")
    assets = [a for a in b["assets"] if a["id"] == aid]
    if len(assets) != 1:
        _error("art palette asset ID is not declared")
    return assets[0]


def validate_palette_selection(brief: dict, selection: dict) -> dict:
    """Normalize the closed record; controller confirms its external evidence."""
    b = validate_brief(brief)
    d = _fields(selection, _RECORD, "selection")
    if (d["schema"] != _SCHEMA or d["brief_id"] != b["id"]
            or d["brief_sha256"] != hashlib.sha256(_canonical(b)).hexdigest()):
        _error("wrong schema or stale brief identity")
    source = _fields(d["source"], _SOURCE, "source")
    if not _digest(source["report_sha256"]):
        _error("missing exact suggestion report identity")
    if source["kind"] == "sampled_art":
        a = _asset(b, source["asset_id"])
        if (not _digest(source["asset_sha256"])
                or type(source["asset_bytes"]) is not int
                or not 0 < source["asset_bytes"] <= _MAX_ART_BYTES
                or type(source["decoded_width"]) is not int
                or type(source["decoded_height"]) is not int
                or (source["decoded_width"], source["decoded_height"]) != (a["width"], a["height"])
                or a["width"] * a["height"] > _MAX_ART_PIXELS
                or source["expected_asset_sha256_matched"] is not True):
            _error("art palette source must bind the explicit pinned raster identity")
        available = _ART_IDS
    elif source["kind"] == "owner_supplied":
        if any(source[k] is not None for k in _SOURCE - {"kind", "report_sha256"}):
            _error("owner palette has no sampled asset claim")
        available = _OWNER_IDS
    else:
        _error("unsupported palette provenance kind")
    ids = _ids(d["ids"], available)
    if (type(d["ids"]) is not list or d["ids"] != ids
            or type(d["default_id"]) is not str or d["default_id"] not in ids):
        _error("selection requires stable ID order and explicit approved default")
    palettes = _fields(d["palettes"], ids, "approved palettes")
    normalized = {k: _role_map(palettes[k]) for k in ids}
    if len({_canonical(p) for p in normalized.values()}) != len(ids):
        _error("approved palettes must be distinct complete role maps")
    return {"schema": _SCHEMA, "brief_id": b["id"], "brief_sha256": d["brief_sha256"], "ids": ids,
            "default_id": d["default_id"], "source": dict(source), "palettes": normalized}


def build_palette_selection(brief: dict, report: dict, approved_palette_ids,
                            *, default_id: str) -> dict:
    """Build only from exact report data and an externally confirmed ID subset.

    The trusted controller authenticates the report and approval outside this
    pure helper. Available sampled reports must state the explicit caller
    expected-SHA comparison matched. Unavailable or unpinned reports do not
    become fallback/default approvals.
    """
    b = validate_brief(brief)
    r = _fields(report, {"schema", "brief_id", "status", "reason", "asset", "sample",
                         "suggestions", "theme_applied", "actual_render_contrast",
                         "human_quality"}, "suggestion report")
    if (r["schema"] != "dmh.palette-suggestions.v1" or r["brief_id"] != b["id"]
            or r["theme_applied"] is not False or r["actual_render_contrast"] != "UNOBSERVED"
            or r["human_quality"] != "UNOBSERVED"):
        _error("wrong suggestion report identity or unsupported claims")
    raw = _canonical(r)
    if len(raw) > _MAX_REPORT:
        _error("suggestion report exceeds byte cap")
    source = {k: None for k in _SOURCE}
    source["report_sha256"] = hashlib.sha256(raw).hexdigest()
    if r["status"] == "available" and r["reason"] == "sampled_art_suggestions_only":
        a = _fields(r["asset"], {"id", "path", "sha256", "bytes", "declared_width",
                                 "declared_height", "expected_sha256_matched"}, "reported asset")
        meta = _asset(b, a["id"])
        sample = _fields(r["sample"], {"method", "columns", "rows", "positions",
                                      "near_opaque_pixels", "excluded_alpha_positions", "minimum_alpha",
                                      "decoded_width", "decoded_height", "decoder", "embedded_icc_present",
                                      "icc_transform_applied", "exif_orientation_applied",
                                      "colour_basis", "swatches"}, "reported sample")
        w, h = meta["width"], meta["height"]
        nx, ny = min(48, w), min(48, h)
        if (a["path"] != meta["path"] or (a["declared_width"], a["declared_height"]) != (w, h)
                or type(a["declared_width"]) is not int or type(a["declared_height"]) is not int
                or a["expected_sha256_matched"] is not True
                or sample["method"] != "uniform_pixel_grid_centres_v1"
                or sample["colour_basis"] != "decoder RGB code values, not perceptual measurement"
                or any(type(sample[k]) is not int for k in
                       ("columns", "rows", "positions", "near_opaque_pixels",
                        "excluded_alpha_positions", "minimum_alpha", "decoded_width", "decoded_height"))
                or (sample["columns"], sample["rows"], sample["positions"]) != (nx, ny, nx * ny)
                or (sample["decoded_width"], sample["decoded_height"]) != (w, h)
                or not 0 < sample["near_opaque_pixels"] <= nx * ny
                or sample["excluded_alpha_positions"] != nx * ny - sample["near_opaque_pixels"]
                or sample["minimum_alpha"] != 250
                or type(sample["decoder"]) is not str or not sample["decoder"].startswith("Pillow ")
                or type(sample["embedded_icc_present"]) is not bool
                or sample["icc_transform_applied"] is not False or sample["exif_orientation_applied"] is not False
                or type(sample["swatches"]) is not dict
                or "dominant" not in sample["swatches"]):
            _error("sampled report does not bind a supported pinned asset/sample")
        swatches = sample["swatches"]
        for key, item in swatches.items():
            if key not in {"dominant", "light_neutral", "dark_neutral", "primary_hue", "secondary_hue"}:
                _error("unsupported reported sample swatch")
            hue = key in {"primary_hue", "secondary_hue"}
            fields = {"hex", "member_count", "sample_fraction", "selection", "actual_observed_member"}
            if hue:
                fields.add("hue_bin")
            v = _fields(item, fields, "sample swatch")
            if (v["actual_observed_member"] is not True
                    or type(v["hex"]) is not str or _HEX.fullmatch(v["hex"]) is None
                    or type(v["member_count"]) is not int
                    or not 0 < v["member_count"] <= sample["near_opaque_pixels"]
                    or type(v["sample_fraction"]) not in (int, float)
                    or v["sample_fraction"] != round(v["member_count"] / sample["near_opaque_pixels"], 6)
                    or type(v["selection"]) is not str or not v["selection"]
                    or (hue and (type(v["hue_bin"]) is not int or not 0 <= v["hue_bin"] < 12))):
                _error("unsupported reported sample swatch")
        source.update({"kind": "sampled_art", "asset_id": a["id"], "asset_sha256": a["sha256"],
                       "asset_bytes": a["bytes"], "decoded_width": w, "decoded_height": h,
                       "expected_asset_sha256_matched": True})
        kinds = _ART_IDS
    elif r["status"] == "explicit_theme" and r["reason"] == "owner_roles_unchanged":
        if r["asset"] is not None or r["sample"] is not None:
            _error("explicit owner theme cannot claim art sampling")
        source["kind"] = "owner_supplied"
        swatches = {}
        kinds = _OWNER_IDS
    else:
        _error("unavailable or unsupported report cannot authorize a palette choice")

    choices = r["suggestions"]
    if type(choices) is not list or len(choices) not in ((2, 3) if kinds == _ART_IDS else (1,)):
        _error("unsupported suggestion roster")
    offered = {}
    for i, item in enumerate(choices):
        d = _fields(item, {"id", "palette", "role_provenance", "nominal_contrast"}, "suggestion")
        if d["id"] != kinds[i]:
            _error("unsupported or ambiguous suggestion order")
        p = _role_map(d["palette"])
        if d["nominal_contrast"] != {f"{f}_on_{g}": round(contrast_ratio(p[f], p[g]), 6)
                                     for f, g in _PAIRS}:
            _error("reported nominal contrast does not match role colours")
        roles = _fields(d["role_provenance"], PALETTE_ROLES, "role provenance")
        for role, detail in roles.items():
            q = _fields(detail, {"sample_swatches", "derivation", "observed_pixel_claim"}, role)
            refs = q["sample_swatches"]
            if (type(refs) is not list or any(type(x) is not str or x not in swatches for x in refs)
                    or len(set(refs)) != len(refs) or bool(refs) != bool(swatches)
                    or q["observed_pixel_claim"] is not False
                    or type(q["derivation"]) is not str or not q["derivation"]):
                _error("unsupported reported role provenance")
        offered[d["id"]] = p
    if len({_canonical(p) for p in offered.values()}) != len(offered):
        _error("reported suggestions are not distinct role maps")
    ids = _ids(approved_palette_ids, tuple(offered))
    return validate_palette_selection(b, {
        "schema": _SCHEMA, "brief_id": b["id"],
        "brief_sha256": hashlib.sha256(_canonical(b)).hexdigest(), "default_id": default_id,
        "source": source, "ids": ids, "palettes": {k: offered[k] for k in ids},
    })

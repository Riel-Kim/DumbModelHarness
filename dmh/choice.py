"""Frozen candidate choice protocol. Pure local data; no actor dispatch or build."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path

from . import catalog
from .palette_selection import validate_palette_selection
from .contract import (
    ContractError, PALETTE_ROLES, _ADJACENT_KNOBS, _HERO_KNOBS, ORDERED_PURPOSE,
    validate_brief, validate_recipe,
)

MAX_SUBMISSION_BYTES = 16 * 1024
_MAX_FRAME_BYTES = 256 * 1024
_FONT_PAIRS = ("system_sans", "system_editorial")
_DENSITIES = ("calm", "regular", "compact")


class ChoicePrequalificationError(ContractError):
    """A typed static gate outcome, not malformed actor transport."""

    def __init__(self, outcome: str):
        if outcome not in ("contract_rejected", "production_rejected", "common_unknown",
                           "common_rejected", "framing_rejected"):
            raise ValueError("unknown static prequalification outcome")
        self.outcome = outcome
        super().__init__("choice: resolved candidate failed frozen static prequalification: " + outcome)


def canonical_bytes(value) -> bytes:
    """Canonical JSON representation for local receipts, without trailing LF."""
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError("choice: value is not canonical JSON") from exc


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ContractError("choice: duplicate JSON key")
        out[key] = value
    return out


def _constant(_value):
    raise ContractError("choice: nonfinite JSON value")


def _parse(raw: bytes | str, limit: int):
    try:
        if type(raw) is str:
            raw = raw.encode("utf-8")
        if type(raw) is not bytes or len(raw) > limit or not raw:
            raise ContractError("choice: expected bounded nonempty UTF-8 JSON")
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except ContractError:
        raise
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ContractError("choice: invalid UTF-8 JSON") from exc


def _fields(obj, required, optional=()):
    if type(obj) is not dict or not set(required) <= obj.keys() or obj.keys() - set(required) - set(optional):
        raise ContractError("choice: missing or unknown object field")
    return obj


def _read_catalog_bytes(source: Path) -> bytes:
    try:
        if not source.is_file():
            raise ContractError("choice: catalog must be a regular local file")
        with source.open("rb") as handle:
            raw = handle.read(catalog.MAX_CATALOG_BYTES + 1)
        if not raw or len(raw) > catalog.MAX_CATALOG_BYTES:
            raise ContractError("choice: catalog exceeds bounds")
        return raw
    except OSError as exc:
        raise ContractError("choice: catalog is unavailable") from exc


@dataclass(frozen=True, slots=True)
class FrozenPlan:
    """Controller-owned immutable local binding; not a signed or trusted remote receipt.

    brief_bytes is the *normalized* brief's canonical JSON. Capture the input
    file's raw bytes/hash separately when the caller needs that distinction.
    packet_bytes is the model-facing compact choice packet; send the exact
    brief_bytes as shared input, not just the packet.
    """
    brief_bytes: bytes
    plan_bytes: bytes
    packet_bytes: bytes
    catalog_sha256: str
    brief_sha256: str
    plan_sha256: str
    packet_sha256: str
    identity_sha256: str
    source_plan_bytes: bytes
    source_plan_sha256: str
    eligible_choice_ids: tuple[str, ...]
    eligibility_mode: str
    eligibility_sha256: str

    @property
    def packet(self) -> dict:
        return _parse(self.packet_bytes, _MAX_FRAME_BYTES)

    @property
    def plan(self) -> dict:
        """The exact eligible roster, as exposed to the actor."""
        return _parse(self.plan_bytes, _MAX_FRAME_BYTES)

    @property
    def source_plan(self) -> dict:
        """Full prefilter source plan for controller custody only."""
        return _parse(self.source_plan_bytes, _MAX_FRAME_BYTES)


def _identity(brief_digest, plan_digest, packet_digest, catalog_digest):
    return _sha(canonical_bytes({
        "schema": "dmh.frozen_choice.v1", "brief_sha256": brief_digest,
        "plan_sha256": plan_digest, "packet_sha256": packet_digest,
        "catalog_sha256": catalog_digest,
    }))


def _eligible_projection(source_plan: dict, requested):
    """Filter the controller's explicit IDs before packet construction.

    Source order and IDs are canonical; caller order is not a new ranking.
    None means the old full-roster behavior. Explicit empty is not an
    authorization to invent, infer or silently substitute a candidate.
    """
    choices = source_plan.get("choices")
    if type(choices) is not list or len(choices) > 5:
        raise ContractError("choice: malformed source roster")
    ids = tuple(c.get("id") if type(c) is dict else None for c in choices)
    if (
        any(type(key) is not str or not key for key in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ContractError("choice: ambiguous source choice IDs")
    if requested is None:
        return source_plan, ids, "all"
    if (
        type(requested) not in (list, tuple) or not 0 < len(requested) <= len(ids)
        or any(type(key) is not str or not key for key in requested)
        or len(set(requested)) != len(requested) or not set(requested) <= set(ids)
    ):
        raise ContractError("choice: eligible IDs must be nonempty, unique, exact source IDs")
    allowed = set(requested)
    eligible = tuple(key for key in ids if key in allowed)
    filtered = {**source_plan, "choices": [c for c in choices if c["id"] in allowed]}
    if len(eligible) < len(ids):
        filtered["reasons"] = [
            *source_plan["reasons"],
            {"tag": "ELIGIBILITY_SUBSET", "detail": "Only prequalified choices are offered."},
        ]
    return filtered, eligible, "explicit"


def _eligibility_identity(source_digest, eligible_digest, ids, mode):
    return _sha(canonical_bytes({
        "schema": "dmh.choice_eligibility.v1", "source_plan_sha256": source_digest,
        "eligible_plan_sha256": eligible_digest, "eligible_choice_ids": list(ids), "mode": mode,
    }))


def _bound_identity(brief_digest, plan_digest, packet_digest, catalog_digest,
                    source_digest, eligibility_digest, mode):
    # Preserve the previous default identity exactly. In full-roster mode
    # source plan == eligible plan; its roster is already in that plan digest.
    if mode == "all":
        return _identity(brief_digest, plan_digest, packet_digest, catalog_digest)
    return _sha(canonical_bytes({
        "schema": "dmh.frozen_choice_subset.v1",
        "brief_sha256": brief_digest, "plan_sha256": plan_digest,
        "packet_sha256": packet_digest, "catalog_sha256": catalog_digest,
        "source_plan_sha256": source_digest, "eligibility_sha256": eligibility_digest,
    }))


def _domains(brief: dict, plan: dict, source_catalog: dict) -> dict:
    """Expose only meaningful override domains, once per active layout."""
    domains = {"hero": {}, "adjacent": {}}
    if plan.get("catalog_profile") == catalog.ORDERED_PROFILE:
        # The controller's single fixed card has no actor geometry controls.
        return {"hero": {"axis_stack": {}}, "adjacent": {"ordered_stream": {}}}
    for region, specs in (("hero", _HERO_KNOBS), ("adjacent", _ADJACENT_KNOBS)):
        for record in source_catalog["regions"][region]:
            layout = record["layout"]
            selected = [c["recipe"][region] for c in plan["choices"] if c["recipe"][region]["layout"] == layout]
            if not selected:
                continue
            knobs = {}
            for key, (kind, lo, hi, _default) in specs[layout].items():
                # Brief v1 has no owner-declared featured-evidence priority.
                if key == "feature_weight":
                    continue
                media_only = region == "hero" and key == "media_aspect"
                if media_only and all(r["variant"] not in {"image", "ornament"} for r in selected):
                    continue
                prior = record["params"][key]
                if kind == "enum":
                    if "values" not in prior:
                        raise ContractError("choice: catalog enum domain differs from contract")
                    values = sorted(set(lo) & set(prior["values"]))
                    if region == "hero" and layout == "intro_panorama" and key == "intro_mode" and not brief["copy"]["lead"].strip():
                        values = [value for value in values if value == "center"]
                    if region == "hero" and layout == "axis_stack" and key == "content_align":
                        plain = sorted({r["variant"] for r in selected if r["variant"] != "ornament"})
                        if any(r["variant"] == "ornament" for r in selected):
                            if len(values) > 1 and plain:
                                knobs[key] = {"values": values, "only": plain}
                            continue  # Native flanks require fixed center alignment.
                    if len(values) > 1:
                        knobs[key] = {"values": values}
                    continue
                if "min" not in prior or "max" not in prior:
                    raise ContractError("choice: catalog numeric domain differs from contract")
                lower, upper = max(lo, prior["min"]), min(hi, prior["max"])
                if key == "columns":
                    upper = min(upper, len(brief["evidence"]))
                if kind == "integer":
                    lower, upper = math.ceil(lower), math.floor(upper)
                if lower >= upper:
                    continue  # Fixed/no-effect values don't need an override.
                spec = {kind: [lower, upper], "unit": prior["unit"]}
                if media_only:
                    variants = sorted({r["variant"] for r in selected} & {"image", "ornament"})
                    spec["only"] = variants[0] if len(variants) == 1 else variants
                knobs[key] = spec
            if region == "hero" and "hero_subject_label" in brief["copy"]:
                if any(r["knobs"].get("subject_label") not in ("show", "omit") for r in selected):
                    raise ContractError("choice: invalid frozen owner subject-label mode")
                knobs["subject_label"] = {"values": ["omit", "show"]}
            domains[region][layout] = knobs
    return domains


def _treatment_domains(plan, source_catalog):
    """Expose only the one offered native-art treatment; no treatment edits elsewhere."""
    ids = [
        c["id"] for c in plan["choices"]
        if any(t["id"] == "semantic_ornament" and t["target"] == "hero"
               for t in c["recipe"]["treatments"])
    ]
    if not ids:
        return {}
    params = next((x["params"] for x in source_catalog["treatments"]
                   if x["id"] == "semantic_ornament" and "hero" in x["targets"]), None)
    if not params:
        raise ContractError("choice: missing ornament treatment domain")
    knobs = {}
    for name in ("form", "relief"):
        values = sorted(params[name]["values"])
        if len(values) > 1:
            knobs[name] = {"values": values}
    if params["repeats"]["min"] < params["repeats"]["max"]:
        knobs["repeats"] = {"integer": [params["repeats"]["min"], params["repeats"]["max"]], "unit": "count"}
    return {"semantic_ornament": {"choice_ids": ids, "knobs": knobs}}


def _packet(brief, plan, source_catalog):
    """Lossless projection of the existing plan; no new candidate decisions."""
    header = {k: v for k, v in plan.items() if k != "choices"}
    palette_selection = None
    if "palette_selection" in header:
        palette_selection = validate_palette_selection(brief, header["palette_selection"])
        if canonical_bytes(palette_selection) != canonical_bytes(header["palette_selection"]):
            raise ContractError("choice: palette selection is not normalized")
        # The existing palettes table carries role maps once. Reconstruct the
        # exact source-plan field in expand_packet_plan; do not duplicate it.
        header["palette_selection"] = {k: v for k, v in palette_selection.items() if k != "palettes"}
    shared = {
        "recipe_schema": "dmh.recipe.v1",
        "action_ids": [a["id"] for a in brief["actions"]],
        "evidence_ids": [e["id"] for e in brief["evidence"]],
    }
    selected_pack = brief["constraints"].get("font_pack")
    densities = {c["recipe"]["theme"]["density"] for c in plan["choices"]}
    if len(densities) == 1:
        shared["density"] = next(iter(densities))
    palettes = {} if palette_selection is None else palette_selection["palettes"]
    palette_ids = {}
    cards = []
    for item in plan["choices"]:
        recipe = validate_recipe(item["recipe"], brief)
        if canonical_bytes(recipe) != canonical_bytes(item["recipe"]):
            raise ContractError("choice: plan recipe is not normalized")
        theme = recipe["theme"]
        if palette_selection is None:
            key = canonical_bytes(theme["palette"])
            if key not in palette_ids:
                pid = "palette" + str(len(palettes) + 1)
                palette_ids[key] = pid
                palettes[pid] = theme["palette"]
            pid = palette_ids[key]
        else:
            pid = palette_selection["default_id"]
            if theme["palette"] != palettes[pid]:
                raise ContractError("choice: default palette differs from frozen selection")
        compact_theme = {"palette_id": pid, "font_pair": theme["font_pair"]}
        if "density" not in shared:
            compact_theme["density"] = theme["density"]
        cards.append({
            "id": item["id"], "reason": item["reason"],
            "hero": {k: v for k, v in recipe["hero"].items() if k != "action_ids"},
            "adjacent": {k: v for k, v in recipe["adjacent"].items() if k != "evidence_ids"},
            "theme": compact_theme,
            "treatments": [t if t["knobs"] else {k: v for k, v in t.items() if k != "knobs"}
                           for t in recipe["treatments"]],
        })
    packet = {
        "schema": "dmh.choice_packet.v1",
        "plan": header, "shared": shared, "palettes": palettes, "choices": cards,
        "knob_domains": _domains(brief, plan, source_catalog),
        "theme_domains": {
            "font_pair": [selected_pack] if selected_pack is not None else list(_FONT_PAIRS),
            "density": list(_DENSITIES),
            "palette": "Partial existing role keys, #rrggbb; ink and muted on canvas and surface, "
                       "accent_ink on accent: each contrast at least 4.5:1.",
        },
        "response": (
            'JSON {"choice_id":' + canonical_bytes(cards[0]["id"]).decode("utf-8")
            + ',"overrides":{"hero":{"knobs":{}},'
            '"adjacent":{"knobs":{}},"theme":{}}}. Optional listed knobs/theme only. '
            "All other fields locked. Each response replaces overrides from original choice."
            if cards else "No eligible choices; no response is admitted."
        ),
    }
    if selected_pack is not None and cards:
        packet["response"] += " The font pairing is fixed by the brief."
    if any(card["hero"]["layout"] == "intro_gallery_rail" for card in cards):
        packet["response"] += (" For an intro_gallery_rail card both regions, ratio .34, calm density, "
                               "chosen palette and font are locked; do not change its theme or geometry.")
    if any(card["adjacent"]["variant"] == "mixed" for card in cards):
        packet["response"] += (" Mixed image_evidence_ids are locked mandatory record IDs. "
                               "All other records remain text-only; do not change the mask or variant.")
    if "hero_subject_label" in brief["copy"] and cards:
        packet["response"] += (" subject_label only shows or omits the exact approved "
                               "brief.copy.hero_subject_label; never supply new text or location.")
    if palette_selection is not None:
        del packet["theme_domains"]["palette"]
        packet["theme_domains"]["palette_id"] = list(palette_selection["ids"])
        if cards:
            packet["response"] += (" Optional overrides.theme.palette_id selects one complete approved palette; "
                                   "omit to retain the explicit default. Raw palette maps are not admitted.")
    if "requirements_sha256" in plan and cards:
        packet["response"] += (" choices[].theme.palette_id is a read-only table reference. "
                               "Never set overrides.theme.palette_id unless theme_domains lists palette_id. "
                               "Use only listed nested override fields.")
    treatment_domains = _treatment_domains(plan, source_catalog)
    if treatment_domains:
        packet["treatment_domains"] = treatment_domains
        packet["response"] += (" Only for IDs listed in treatment_domains.semantic_ornament.choice_ids, "
                               "optional overrides.treatments.semantic_ornament is an object "
                               "using its listed knobs. Never add or remove treatments.")
    if plan.get("catalog_profile") == catalog.ORDERED_PROFILE:
        packet["theme_domains"] = {}
        if cards:
            packet["response"] = ('JSON {"choice_id":' + canonical_bytes(cards[0]["id"]).decode("utf-8")
                                  + '}. The single ordered composition and palette are locked; no overrides.')
    return packet


def expand_packet_plan(packet: dict) -> dict:
    """Reconstitute the exact full plan; intended for controller checks, not actor input."""
    try:
        if packet["schema"] != "dmh.choice_packet.v1":
            raise ContractError("choice: unsupported packet schema")
        shared = packet["shared"]
        plan = dict(packet["plan"])
        palette_selection = None
        if "palette_selection" in plan:
            selection_header = _fields(plan["palette_selection"], {
                "schema", "brief_id", "brief_sha256", "default_id", "ids", "source",
            })
            ids = selection_header["ids"]
            palettes = packet["palettes"]
            domains = packet["theme_domains"]
            if (
                type(ids) is not list or not 0 < len(ids) <= 3
                or any(type(k) is not str for k in ids) or len(set(ids)) != len(ids)
                or type(palettes) is not dict or set(palettes) != set(ids)
                or selection_header["schema"] != "dmh.palette_selection.v1"
                or selection_header["brief_id"] != plan["brief_id"]
                or selection_header["default_id"] not in ids
                or type(domains) is not dict
                or (domains != {} if plan.get("catalog_profile") == catalog.ORDERED_PROFILE
                    else domains.get("palette_id") != ids or "palette" in domains)
            ):
                raise ContractError("choice: malformed approved palette table")
            palette_selection = {**selection_header, "palettes": palettes}
            plan["palette_selection"] = palette_selection
        plan["choices"] = []
        for card in packet["choices"]:
            theme = card["theme"]
            if palette_selection is not None and theme["palette_id"] != palette_selection["default_id"]:
                raise ContractError("choice: compact card does not use the approved default palette")
            density = shared["density"] if "density" in shared else theme["density"]
            recipe = {
                "schema": shared["recipe_schema"], "brief_id": plan["brief_id"],
                "hero": {**card["hero"], "action_ids": shared["action_ids"]},
                "adjacent": {**card["adjacent"], "evidence_ids": shared["evidence_ids"]},
                "theme": {
                    "palette": packet["palettes"][theme["palette_id"]],
                    "font_pair": theme["font_pair"], "density": density,
                },
                "treatments": [{**t, "knobs": t.get("knobs", {})} for t in card["treatments"]],
            }
            plan["choices"].append({"id": card["id"], "reason": card["reason"], "recipe": recipe})
        # Return independent values rather than borrowing the supplied packet's objects.
        return _parse(canonical_bytes(plan), _MAX_FRAME_BYTES)
    except (KeyError, TypeError, IndexError) as exc:
        raise ContractError("choice: malformed compact packet") from exc


def freeze_plan(
    brief: dict, catalog_path: str | Path | None = None, *,
    eligible_choice_ids: list[str] | tuple[str, ...] | None = None,
    palette_selection: dict | None = None,
    requirements: dict | None = None,
    whole_hero_asset_id: str | None = None,
) -> FrozenPlan:
    """Bind plan and packet before reveal; optional IDs are controller prequalification.

    The external owner-requirement evaluator, not this function or the actor,
    decides which IDs are eligible. Call only with the frozen applicable
    roster. Source plan stays private; actor sees only the filtered packet.
    Optional palette selection must already bind externally approved IDs and
    the brief/report identity; no extra cards and no implicit approval.
    Explicit common requirements are bound before the planner cap and reveal;
    the same normalized requirements and optional whole ID are required at resolve.
    """
    normalized = validate_brief(brief)
    path = catalog.catalog_source(normalized, requirements, catalog_path)
    before = _read_catalog_bytes(path)
    source = catalog.load_catalog(path)
    if requirements is None and whole_hero_asset_id is None:
        if palette_selection is None:
            full = catalog.plan(normalized, catalog_path=path)
        else:
            full = catalog.plan(normalized, catalog_path=path, palette_selection=palette_selection)
    else:
        full = catalog.plan(normalized, catalog_path=path, palette_selection=palette_selection,
                            requirements=requirements, whole_hero_asset_id=whole_hero_asset_id)
    # This detects changed observed input bytes during planning, not a signature
    # or an atomic snapshot against a concurrent replace-and-restore attacker.
    raw_catalog = _parse(before, catalog.MAX_CATALOG_BYTES)
    current = (catalog.load_catalog(path) if raw_catalog.get("schema") in {
        "dmh.catalog.mixed_extension.v1", "dmh.catalog.intro_gallery_rail_extension.v1",
        "dmh.catalog.ordered_stream_extension.v1",
    } else raw_catalog)
    if _read_catalog_bytes(path) != before or current != source:
        raise ContractError("choice: catalog changed during freeze")
    eligible, ids, mode = _eligible_projection(full, eligible_choice_ids)
    public = _packet(normalized, eligible, source)
    if canonical_bytes(expand_packet_plan(public)) != canonical_bytes(eligible):
        raise ContractError("choice: compact packet does not exactly restore eligible plan")
    b, p, q, original = map(canonical_bytes, (normalized, eligible, public, full))
    bd, pd, qd, cd, sd = map(_sha, (b, p, q, before, original))
    ed = _eligibility_identity(sd, pd, ids, mode)
    identity = _bound_identity(bd, pd, qd, cd, sd, ed, mode)
    return FrozenPlan(b, p, q, cd, bd, pd, qd, identity, original, sd, ids, mode, ed)


def _checked_frame(brief, frozen: FrozenPlan, *, requirements=None, whole_hero_asset_id=None):
    if type(frozen) is not FrozenPlan:
        raise ContractError("choice: expected controller-owned FrozenPlan")
    normalized = validate_brief(brief)
    b = canonical_bytes(normalized)
    if (
        b != frozen.brief_bytes
        or _sha(frozen.brief_bytes) != frozen.brief_sha256
        or _sha(frozen.plan_bytes) != frozen.plan_sha256
        or _sha(frozen.packet_bytes) != frozen.packet_sha256
        or _sha(frozen.source_plan_bytes) != frozen.source_plan_sha256
        or frozen.eligibility_mode not in ("all", "explicit")
        or type(frozen.eligible_choice_ids) is not tuple
        or _eligibility_identity(
            frozen.source_plan_sha256, frozen.plan_sha256,
            frozen.eligible_choice_ids, frozen.eligibility_mode,
        ) != frozen.eligibility_sha256
        or _bound_identity(
            frozen.brief_sha256, frozen.plan_sha256, frozen.packet_sha256,
            frozen.catalog_sha256, frozen.source_plan_sha256,
            frozen.eligibility_sha256, frozen.eligibility_mode,
        ) != frozen.identity_sha256
    ):
        raise ContractError("choice: stale or inconsistent frozen input")
    source_plan, plan, packet = frozen.source_plan, frozen.plan, frozen.packet
    req, context = catalog.requirement_context(normalized, requirements, whole_hero_asset_id)
    frozen_context = {k: source_plan[k] for k in ("requirements_sha256", "whole_hero_asset_id")
                      if k in source_plan}
    if frozen_context != context:
        raise ContractError("choice: missing or stale frozen common requirements/framing")
    expected_mask = catalog.mixed_image_evidence_ids(normalized, req)
    gallery_eligible = catalog.gallery_rail_requirements_eligible(normalized, req, whole_hero_asset_id)
    profile = source_plan.get("catalog_profile")
    ordered = normalized["constraints"].get("evidence_purpose") == ORDERED_PURPOSE
    if "catalog_profile" in source_plan and (profile not in (catalog.GALLERY_PROFILE, catalog.ORDERED_PROFILE) or req is None):
        raise ContractError("choice: unsupported or unbound frozen catalog profile")
    if ordered != (profile == catalog.ORDERED_PROFILE):
        raise ContractError("choice: frozen ordered instruction purpose/profile differ")
    if ordered:
        if (not catalog.ordered_stream_requirements_eligible(normalized, req, whole_hero_asset_id)
                or frozen.catalog_sha256 != _sha(_read_catalog_bytes(catalog.ORDERED_CATALOG))
                or packet.get("knob_domains") != {"hero": {"axis_stack": {}}, "adjacent": {"ordered_stream": {}}}
                or packet.get("theme_domains") != {}):
            raise ContractError("choice: ordered stream requires its exact installed profile and fixed mandatory roles")
        catalog.load_catalog(catalog.ORDERED_CATALOG)
    try:
        if profile is None and any(r["tag"] in {"GALLERY_RAIL_INCOMPATIBLE", "GALLERY_RAIL_STATIC_REJECTED"}
                                   for r in source_plan["reasons"]):
            raise ContractError("choice: gallery profile frame must be regenerated")
        if ordered and len(source_plan["choices"]) != 1:
            raise ContractError("choice: ordered stream requires its one fixed offered card")
        for card in source_plan["choices"]:
            adjacent = card["recipe"]["adjacent"]
            hero = card["recipe"]["hero"]
            if (adjacent["layout"] == "ordered_stream") != ordered:
                raise ContractError("choice: frozen ordered stream composition differs from explicit intent")
            rail = hero["layout"] == "intro_gallery_rail"
            if rail != (adjacent["layout"] == "intro_gallery_rail") or rail and (
                    not gallery_eligible or profile != catalog.GALLERY_PROFILE):
                raise ContractError("choice: frozen gallery rail lacks its exact paired common profile")
            if adjacent["variant"] == "mixed" and (not expected_mask
                    or adjacent["image_evidence_ids"] != list(expected_mask)):
                raise ContractError("choice: frozen mixed roster differs from explicit mandatory common roles")
    except (KeyError, TypeError, IndexError) as exc:
        raise ContractError("choice: malformed frozen mixed roster") from exc
    expected, ids, mode = _eligible_projection(
        source_plan, None if frozen.eligibility_mode == "all" else frozen.eligible_choice_ids,
    )
    selected_pack = normalized["constraints"].get("font_pack")
    if selected_pack is not None:
        try:
            fixed_pair = (
                packet["theme_domains"]["font_pair"] == [selected_pack]
                and all(c["recipe"]["theme"]["font_pair"] == selected_pack
                        for c in source_plan["choices"])
            )
        except (KeyError, TypeError, IndexError) as exc:
            raise ContractError("choice: malformed frozen font pairing") from exc
        if not fixed_pair:
            raise ContractError("choice: frozen font pairing differs from the brief")
    if "palette_selection" in source_plan:
        selection = validate_palette_selection(normalized, source_plan["palette_selection"])
        try:
            defaults_match = all(c["recipe"]["theme"]["palette"] == selection["palettes"][selection["default_id"]]
                                 for c in source_plan["choices"])
        except (KeyError, TypeError, IndexError) as exc:
            raise ContractError("choice: malformed frozen palette recipes") from exc
        if canonical_bytes(selection) != canonical_bytes(source_plan["palette_selection"]) or not defaults_match:
            raise ContractError("choice: frozen palette selection/default mismatch")
    if (
        ids != frozen.eligible_choice_ids or mode != frozen.eligibility_mode
        or canonical_bytes(expected) != frozen.plan_bytes
        or canonical_bytes(expand_packet_plan(packet)) != frozen.plan_bytes
    ):
        raise ContractError("choice: frozen source/eligible roster/packet mismatch")
    if plan["brief_id"] != normalized["id"] or plan["status"] != "ready" or not plan["choices"]:
        raise ContractError("choice: no available choices in frozen plan")
    return normalized, plan, packet


def _within(value, domain):
    if "values" in domain:
        return type(value) is str and value in domain["values"]
    if "integer" in domain:
        low, high = domain["integer"]
        return type(value) is int and low <= value <= high
    low, high = domain["number"]
    return (
        type(value) in (int, float)
        and (type(value) is int or math.isfinite(value))
        and low <= value <= high
    )


def resolve_choice(brief: dict, frozen_plan: FrozenPlan, submission: bytes | str, *,
                   requirements: dict | None = None,
                   whole_hero_asset_id: str | None = None) -> dict:
    """Resolve one exact raw response against its original frozen base recipe.

    No stateful retry/repair counter here: the controller owns attempts and raw
    receipts. A subsequent allowed repair is a full replacement, not a patch
    against an already-resolved recipe. No automatic best-choice or fallback.
    A requirements-bound frame needs the same explicit inputs and exact
    compiled static + common pass after overrides.
    """
    brief, plan, packet = _checked_frame(
        brief, frozen_plan, requirements=requirements, whole_hero_asset_id=whole_hero_asset_id,
    )
    action = _fields(_parse(submission, MAX_SUBMISSION_BYTES), {"choice_id"}, {"overrides"})
    key = action["choice_id"]
    if type(key) is not str:
        raise ContractError("choice: expected exact choice ID")
    matches = [x for x in plan["choices"] if x["id"] == key]
    if len(matches) != 1:
        raise ContractError("choice: unknown or ambiguous choice ID")
    # Parsed plan is a new dictionary from immutable bytes.
    selected = matches[0]["recipe"]
    base = validate_recipe(selected, brief)
    if canonical_bytes(base) != canonical_bytes(selected):
        raise ContractError("choice: frozen recipe is not normalized")
    ornament_domain = packet.get("treatment_domains", {}).get("semantic_ornament", {})
    ornament_offered = key in ornament_domain.get("choice_ids", ())
    allowed = {"hero", "adjacent", "theme"}
    if ornament_offered:
        allowed.add("treatments")
    overrides = _fields(action.get("overrides", {}), set(), allowed)
    if base["adjacent"]["layout"] == "ordered_stream" and overrides:
        raise ContractError("choice: ordered stream composition and approved palette are locked")
    for region in ("hero", "adjacent"):
        data = _fields(overrides.get(region, {}), set(), {"knobs"})
        knobs = data.get("knobs", {})
        entry = base[region]
        domains = packet["knob_domains"][region][entry["layout"]]
        _fields(knobs, set(), set(domains))
        for name, value in knobs.items():
            rule = domains[name]
            if (
                name not in entry["knobs"] or name == "feature_weight"
                or (name == "media_aspect" and entry["variant"] not in {"image", "ornament"})
                or (name == "columns" and (type(value) is not int or value > len(brief["evidence"])))
                or ("only" in rule and entry["variant"] not in
                    (rule["only"] if type(rule["only"]) is list else [rule["only"]]))
                or not _within(value, rule)
            ):
                raise ContractError("choice: irrelevant or out-of-domain layout knob")
            entry["knobs"][name] = value
    if "treatments" in overrides:
        treatment_edits = _fields(overrides["treatments"], set(), {"semantic_ornament"})
        if "semantic_ornament" in treatment_edits:
            matches = [t for t in base["treatments"]
                       if t["id"] == "semantic_ornament" and t["target"] == "hero"]
            if len(matches) != 1:
                raise ContractError("choice: no unique offered ornament")
            domain = ornament_domain["knobs"]
            knobs = _fields(treatment_edits["semantic_ornament"], set(), set(domain))
            for name, value in knobs.items():
                if name not in matches[0]["knobs"] or not _within(value, domain[name]):
                    raise ContractError("choice: out-of-domain ornament knob")
                matches[0]["knobs"][name] = value
    if "palette_selection" in plan:
        selection = plan["palette_selection"]
        theme = _fields(overrides.get("theme", {}), set(), {"font_pair", "density", "palette_id"})
        for key in ("font_pair", "density"):
            if key in theme:
                base["theme"][key] = theme[key]
        pid = theme.get("palette_id", selection["default_id"])
        if base["hero"]["layout"] == "intro_gallery_rail" and pid != selection["default_id"]:
            raise ContractError("choice: gallery rail chosen palette ID is locked")
        if type(pid) is not str or pid not in selection["ids"]:
            raise ContractError("choice: unknown or unapproved palette ID")
        base["theme"]["palette"] = dict(selection["palettes"][pid])
    else:
        theme = _fields(overrides.get("theme", {}), set(), {"font_pair", "density", "palette"})
        for key in ("font_pair", "density"):
            if key in theme:
                base["theme"][key] = theme[key]
        partial = _fields(theme.get("palette", {}), set(), set(PALETTE_ROLES))
        base["theme"]["palette"].update(partial)
    # Full shared contract validates all types, exact roles/order, bounds and
    # palette contrast. No actor-supplied URLs, CSS, media swaps or new claims.
    result = validate_recipe(base, brief)
    if result["hero"]["layout"] == "intro_gallery_rail" and result["theme"] != selected["theme"]:
        raise ContractError("choice: gallery rail chosen theme is locked")
    if not overrides and canonical_bytes(result) != canonical_bytes(selected):
        raise ContractError("choice: exact no-override recipe did not survive")
    if requirements is not None:
        req, context = catalog.requirement_context(brief, requirements, whole_hero_asset_id)
        if {k: plan[k] for k in ("requirements_sha256", "whole_hero_asset_id") if k in plan} != context:
            raise ContractError("choice: common requirements changed during resolve")
        outcome = catalog.prequalify_recipe(brief, result, req, whole_hero_asset_id=whole_hero_asset_id)
        if outcome != "pass":
            raise ChoicePrequalificationError(outcome)
    return result

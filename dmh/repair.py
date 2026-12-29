"""Bounded local repair decisions for frozen static formula pages.

Pure functions only. A trusted local caller must own the latest state, use
fresh output paths, recheck actual input/asset bytes, and supply its direct
build/check observations. Hashes bind local evidence; they are not signatures.
No model dispatch, arbitrary markup, runtime invocation or filesystem writes.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
import json
import math

from . import catalog
from .browser import _PROFILES, _assess_profile
from .checks import static_check
from .choice import (ChoicePrequalificationError, FrozenPlan, MAX_SUBMISSION_BYTES, _checked_frame,
                     canonical_bytes, resolve_choice)
from .compiler import compile_page
from .contract import ContractError
from .evaluation import _requirements, semantic_check

MAX_FEEDBACK_BYTES = 2048
_MAX_REPORT = 1024 * 1024
_MODES = ("static_only", "supported_render")
_BLOCKERS = frozenset(("build_unavailable", "check_unavailable", "source_custody",
                       "candidate_custody", "operation_refused"))
_GEOMETRY = frozenset(("horizontal_document_overflow", "role_clipping_or_overflow",
                       "essential_role_overlap"))


def _hash(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _digest(value) -> str:
    return _hash(canonical_bytes(value))


def _hex(value) -> bool:
    return (type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def _json(value) -> bytes:
    raw = canonical_bytes(value)
    if len(raw) > _MAX_REPORT:
        raise ContractError("repair: report exceeds bound")
    return raw


def _decode(raw: bytes):
    return json.loads(raw.decode("utf-8"))


@dataclass(frozen=True, slots=True)
class InputSeal:
    """Raw original identities measured by the authorized local caller."""
    brief_sha256: str
    requirements_sha256: str
    dependencies_sha256: str
    original_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class Run:
    frame: FrozenPlan
    requirements_bytes: bytes
    seal: InputSeal
    mode: str
    max_attempts: int
    id: str


@dataclass(frozen=True, slots=True)
class Attempt:
    run_id: str
    ordinal: int
    id: str
    prior_feedback_sha256: str | None
    response_sha256: str | None
    response_bytes: int
    choice_id: str | None
    recipe_bytes: bytes | None
    expected_page_sha256: str | None
    expected_page_bytes: int | None
    own_static_bytes: bytes | None
    common_bytes: bytes | None
    state: str


@dataclass(frozen=True, slots=True)
class Observation:
    """Direct local operation results, never fields taken from actor output.

    receipt_bytes are the actual build receipt file. check is the direct
    result of the existing check operation on the exact fresh candidate.
    A caller that cannot perform/check the operation uses a known blocker.
    """
    attempt_id: str
    page_sha256: str | None = None
    receipt_bytes: bytes | None = None
    check: dict | None = None
    common: dict | None = None
    blocker: str | None = None


@dataclass(frozen=True, slots=True)
class ArtifactProof:
    attempt_id: str
    recipe_sha256: str
    page_sha256: str
    build_receipt_sha256: str
    own_static_sha256: str
    common_sha256: str
    check_sha256: str | None
    render_status: str


@dataclass(frozen=True, slots=True)
class Record:
    attempt: Attempt
    reason: str
    proof: ArtifactProof | None
    check_sha256: str | None
    render_status: str
    rendered: str
    feedback: bytes | None


@dataclass(frozen=True, slots=True)
class RepairState:
    run: Run
    status: str = "READY"
    attempts: tuple[Record, ...] = ()
    pending: Attempt | None = None
    retained_static: ArtifactProof | None = None
    accepted: ArtifactProof | None = None

    @property
    def feedback(self) -> bytes | None:
        return self.attempts[-1].feedback if self.status == "RETRY_READY" else None

    def summary(self) -> dict:
        last = self.attempts[-1] if self.attempts else None
        return {
            "schema": "dmh.repair.summary.v1", "run_id": self.run.id,
            "status": self.status, "attempts": len(self.attempts),
            "max_attempts": self.run.max_attempts, "mode": self.run.mode,
            "reason": last.reason if last else None,
            "render_status": last.render_status if last else "UNOBSERVED",
            "rendered": last.rendered if last else "UNOBSERVED",
            "accepted_page_sha256": self.accepted.page_sha256 if self.accepted else None,
            "retained_static_page_sha256": (self.retained_static.page_sha256
                                            if self.retained_static else None),
            "human_quality": "UNOBSERVED", "verified_delivery": False,
            "applied_original": False,
        }


def _run_id(frame, req, seal, mode, cap):
    return _digest({
        "schema": "dmh.repair.run.v1", "frame": frame.identity_sha256,
        "eligibility": frame.eligibility_sha256, "requirements": _hash(req),
        "brief_raw": seal.brief_sha256, "requirements_raw": seal.requirements_sha256,
        "dependencies": seal.dependencies_sha256, "original": seal.original_sha256,
        "mode": mode, "max_attempts": cap,
    })


def _seal(seal):
    if (type(seal) is not InputSeal
            or not all(_hex(x) for x in (seal.brief_sha256, seal.requirements_sha256,
                                      seal.dependencies_sha256))
            or seal.original_sha256 is not None and not _hex(seal.original_sha256)):
        raise ContractError("repair: invalid original identity seal")


def _frame_options(frame, requirements, whole_hero_asset_id):
    """Legacy run requirements are post-plan qualification; new ones are prebound.

    The same explicit whole-hero option must accompany every operation on
    the whole-bound frame. Never infer it or substitute it from actor output.
    """
    if type(frame) is not FrozenPlan:
        raise ContractError("repair: expected controller-owned frozen frame")
    source_plan = frame.source_plan
    if type(source_plan) is not dict:
        raise ContractError("repair: malformed frozen source plan")
    if source_plan.get("catalog_profile") == catalog.ORDERED_PROFILE:
        raise ContractError("repair: ordered stream profile repair is held; use direct freeze/resolve/build/check/evaluate")
    if "requirements_sha256" in source_plan:
        if type(requirements) is not dict:
            raise ContractError("repair: explicit frame-bound requirements required")
        return {"requirements": requirements, "whole_hero_asset_id": whole_hero_asset_id}
    if whole_hero_asset_id is not None:
        raise ContractError("repair: whole hero requires a requirements-bound frame")
    return {}


def start_run(brief: dict, frame: FrozenPlan, requirements: dict, seal: InputSeal,
              *, mode: str = "static_only", max_attempts: int = 2,
              whole_hero_asset_id: str | None = None) -> RepairState:
    """Bind exact requirements and offered choices, without selecting or writing."""
    if mode not in _MODES or type(max_attempts) is not int or max_attempts not in (1, 2):
        raise ContractError("repair: invalid mode or attempt limit")
    _seal(seal)
    normalized, _, _ = _checked_frame(brief, frame, **_frame_options(frame, requirements, whole_hero_asset_id))
    raw = _json(_requirements(normalized, requirements))
    return RepairState(Run(frame, raw, seal, mode, max_attempts,
                           _run_id(frame, raw, seal, mode, max_attempts)))


def _bound(state, brief, frame, requirements, seal, *, whole_hero_asset_id=None):
    if (type(state) is not RepairState or type(state.run) is not Run
            or frame != state.run.frame or seal != state.run.seal):
        raise ContractError("repair: stale run input identity")
    normalized, _, packet = _checked_frame(brief, frame, **_frame_options(frame, requirements, whole_hero_asset_id))
    raw = _json(_requirements(normalized, requirements))
    r = state.run
    if (raw != r.requirements_bytes
            or _run_id(frame, raw, seal, r.mode, r.max_attempts) != r.id
            or len(state.attempts) > r.max_attempts):
        raise ContractError("repair: stale requirements or run binding")
    return normalized, packet


def _attempt_id(run_id, ordinal, parent, response, count, choice, recipe, page,
                page_size, own, common, status):
    return _digest({"run_id": run_id, "ordinal": ordinal, "prior": parent,
                    "response": response, "response_bytes": count, "choice": choice,
                    "recipe": _hash(recipe) if recipe else None, "page": page,
                    "page_bytes": page_size, "own": _hash(own) if own else None,
                    "common": _hash(common) if common else None, "status": status})


def prepare_attempt(state: RepairState, brief: dict, frame: FrozenPlan,
                    requirements: dict, seal: InputSeal, raw_response: bytes | None,
                    *, prior_feedback_sha256: str | None = None,
                    whole_hero_asset_id: str | None = None) -> RepairState:
    """Resolve full replacement against original frame and independently check
    the exact canonical HTML in memory; no artifact is built here.
    """
    normalized, _ = _bound(state, brief, frame, requirements, seal, whole_hero_asset_id=whole_hero_asset_id)
    expected = _hash(state.feedback) if state.feedback else None
    if (state.status not in ("READY", "RETRY_READY") or state.pending is not None
            or len(state.attempts) >= state.run.max_attempts
            or prior_feedback_sha256 != expected):
        raise ContractError("repair: attempt not current or budget exhausted")
    if raw_response is not None and type(raw_response) is not bytes:
        raise ContractError("repair: raw response must be bytes or unavailable")
    ordinal = len(state.attempts) + 1
    response_hash = _hash(raw_response) if raw_response is not None else None
    count = len(raw_response) if raw_response is not None else 0
    choice_id = None
    recipe = page_hash = page_size = own = common = None
    status = "transport_unobserved" if raw_response is None else "response_refused"
    if raw_response is not None and 0 < count <= MAX_SUBMISSION_BYTES:
        try:
            selected = resolve_choice(normalized, frame, raw_response,
                                      **_frame_options(frame, requirements, whole_hero_asset_id))
            choice_id = _decode(raw_response)["choice_id"]
            recipe = canonical_bytes(selected)
        except ChoicePrequalificationError as exc:
            # A syntactically valid selected recipe failed a trusted static
            # gate. Hold without response-format feedback or a second slot.
            status = {
                "contract_rejected": "compiler_refused",
                "production_rejected": "compiler_static_failed",
                "common_unknown": "common_review_required",
                "common_rejected": "common_failed",
                "framing_rejected": "compiler_static_failed",
            }[exc.outcome]
        except (ContractError, ValueError, TypeError, UnicodeError, KeyError):
            pass
        else:
            if any(r.attempt.recipe_bytes == recipe for r in state.attempts):
                status = "repeat_recipe"
            else:
                try:
                    html = compile_page(normalized, selected)
                    page = html.encode("utf-8")
                    page_hash, page_size = _hash(page), len(page)
                    own = _json(static_check(normalized, selected, html))
                    common = _json(semantic_check(normalized, html, requirements))
                    if _decode(own).get("static_status") != "pass":
                        status = "compiler_static_failed"
                    elif _decode(common).get("static_status") == "UNKNOWN":
                        status = "common_review_required"
                    elif _decode(common).get("static_status") != "pass":
                        status = "common_failed"
                    else:
                        status = "ready"
                except (ContractError, ValueError, TypeError, UnicodeError, KeyError):
                    status = "compiler_refused"
    aid = _attempt_id(state.run.id, ordinal, expected, response_hash, count,
                      choice_id, recipe, page_hash, page_size, own, common, status)
    pending = Attempt(state.run.id, ordinal, aid, expected, response_hash, count,
                      choice_id, recipe, page_hash, page_size, own, common, status)
    return replace(state, status="PENDING", pending=pending)


def _pending(state):
    a = state.pending
    if (state.status != "PENDING" or type(a) is not Attempt
            or a.ordinal != len(state.attempts) + 1 or a.run_id != state.run.id
            or a.ordinal > state.run.max_attempts or
            a.prior_feedback_sha256 != (
                _hash(state.attempts[-1].feedback) if state.attempts
                and state.attempts[-1].feedback else None) or
            _attempt_id(a.run_id, a.ordinal, a.prior_feedback_sha256, a.response_sha256,
                        a.response_bytes, a.choice_id, a.recipe_bytes, a.expected_page_sha256,
                        a.expected_page_bytes, a.own_static_bytes, a.common_bytes, a.state) != a.id):
        raise ContractError("repair: stale pending attempt")
    return a


def _feedback(state, a, rows):
    # No raw exception, file path, screenshot, unoffered choice or solution.
    value = {
        "schema": "dmh.repair.feedback.v1", "run_id": state.run.id,
        "frame": state.run.frame.identity_sha256, "attempt": a.ordinal,
        "attempt_id": a.id, "response_sha256": a.response_sha256,
        "recipe_sha256": _hash(a.recipe_bytes) if a.recipe_bytes else None,
        "page_sha256": a.expected_page_sha256,
        "choice_id": a.choice_id, "issues": rows[:3],
        "instruction": "One full replacement against the original frozen packet. "
                       "Include any previous overrides you want to keep. "
                       "Only the original offered choices and knobs are allowed.",
    }
    raw = canonical_bytes(value)
    if len(raw) > MAX_FEEDBACK_BYTES:
        raise ContractError("repair: feedback exceeds bound")
    return raw


def _finish(state, a, status, reason, *, proof=None, check_hash=None,
            render_status="UNOBSERVED", rendered="UNOBSERVED", rows=None):
    feedback = None
    if rows and a.ordinal < state.run.max_attempts:
        feedback = _feedback(state, a, rows)
        status = "RETRY_READY"
    retained = state.retained_static or proof
    accepted = state.accepted
    if status in ("STATIC_ONLY", "RENDER_PASS"):
        accepted = proof
    record = Record(a, reason, proof, check_hash, render_status, rendered, feedback)
    return replace(state, status=status, pending=None,
                   attempts=state.attempts + (record,),
                   retained_static=retained, accepted=accepted)


def _receipt_ok(a, r, observation, check):
    if (not isinstance(observation.receipt_bytes, bytes)
            or len(observation.receipt_bytes) > _MAX_REPORT
            or observation.page_sha256 != a.expected_page_sha256):
        return False
    try:
        # Strict duplicate rejection on the actual local receipt.
        from .choice import _parse
        rec = _parse(observation.receipt_bytes, _MAX_REPORT)
        return (rec.get("schema") == "dmh.build.receipt.v1"
                and rec.get("brief_id") == _decode(r.frame.brief_bytes)["id"]
                and rec.get("brief_sha256") == r.seal.brief_sha256
                and rec.get("recipe_sha256") == _hash(a.recipe_bytes)
                and rec.get("page") == {"path": "index.html",
                    "bytes": a.expected_page_bytes, "sha256": a.expected_page_sha256}
                and rec.get("static_status") == "pass"
                and rec.get("rendered") == "UNOBSERVED"
                and rec.get("verified_delivery") is False
                and rec.get("source_writes_performed") is False
                and type(rec.get("assets")) is list
                and ("fonts" in rec) == ("fonts" in check)
                and rec.get("fonts") == check.get("fonts")
                and check.get("canonical_page_match") is True
                and check.get("verified_delivery") is False
                and check.get("receipt", {}).get("status") == "PASS"
                and check["receipt"].get("sha256") == _hash(observation.receipt_bytes)
                and _json(check.get("static")) == a.own_static_bytes
                and _json(observation.common) == a.common_bytes)
    except (ContractError, ValueError, TypeError, AttributeError, KeyError):
        return False


def _plain_unobserved(browser, a, *, static_only=False):
    """Accept the local no-view receipt, not contradictory observation claims."""
    if (type(browser) is not dict or browser.get("status") != "UNOBSERVED"
            or browser.get("rendered", "UNOBSERVED") != "UNOBSERVED"
            or browser.get("errors") != []
            or browser.get("page_sha256") not in (None, a.expected_page_sha256)
            or browser.get("verified_delivery", False) is not False
            or browser.get("visual_quality", "UNOBSERVED") != "UNOBSERVED"):
        return False
    views = browser.get("observations", [])
    if type(views) not in (list, dict) or views:
        return False
    capability = browser.get("capability", "UNOBSERVED")
    if type(capability) is dict:
        if capability.get("observed", False) is not False:
            return False
        if static_only and any(capability.get(k, False) is not False
                               for k in ("imported", "launched")):
            return False
    elif capability != "UNOBSERVED":
        return False
    return True


def _browser_report(browser, a, brief, recipe):
    """Re-assess required profiles with existing pure observation assessor.
    A genuine incomplete view is retained as incomplete, never a pass;
    an unqualified or contradictory observation claim is held.
    """
    if _plain_unobserved(browser, a):
        return "UNOBSERVED", "UNOBSERVED", []
    if (type(browser) is not dict or browser.get("rendered") != "OBSERVED"
            or browser.get("status") not in ("UNOBSERVED", "PASS", "FAIL")):
        return "HOLD", "UNOBSERVED", []
    capability = browser.get("capability")
    views = browser.get("observations")
    incomplete = browser["status"] == "UNOBSERVED"
    if (browser.get("page_sha256") != a.expected_page_sha256
            or browser.get("verified_delivery") is not False
            or browser.get("visual_quality") != "UNOBSERVED"
            or type(capability) is not dict or capability.get("backend") != "auto"
            or type(capability.get("browser_version")) is not str
            or not capability["browser_version"]
            or not all(capability.get(k) is True for k in ("imported", "launched", "observed"))
            or type(views) is not list or not 1 <= len(views) <= len(_PROFILES)
            or (not incomplete and len(views) != len(_PROFILES))
            or type(browser.get("errors")) is not list
            or type(browser.get("unknowns")) is not list):
        return "HOLD", "UNOBSERVED", []
    measured_errors = []
    measured_unknowns = []
    try:
        for view, (name, w, h, motion) in zip(views, _PROFILES[:len(views)], strict=True):
            if (view.get("profile") != name or view.get("viewport_requested") != {"width": w, "height": h}
                    or view.get("motion_requested") != motion
                    or any(type(view.get(state)) is not dict
                           or not _hex(view[state].get("screenshot_sha256"))
                           for state in ("initial", "adjacent"))):
                return "HOLD", "UNOBSERVED", []
            err, _, unknown = _assess_profile(view, brief, recipe)
            measured_errors.extend(err)
            measured_unknowns.extend(unknown)
    except (TypeError, KeyError, ValueError, AttributeError, IndexError):
        return "HOLD", "UNOBSERVED", []
    if browser["errors"] != measured_errors:
        return "HOLD", "UNOBSERVED", []  # includes extra resource/custody errors
    if incomplete:
        # Partial actual evidence must still bind the page and observed
        # prefix. A declared UNOBSERVED state cannot conceal a measured
        # failure or assert observations with no qualified view.
        if (measured_errors or not browser["unknowns"]
                or any(item not in browser["unknowns"] for item in measured_unknowns)
                or (len(views) < len(_PROFILES)
                    and not any(type(item) is dict and item.get("code") == "browser_profiles_incomplete"
                                for item in browser["unknowns"]))):
            return "HOLD", "UNOBSERVED", []
        return "UNOBSERVED", "OBSERVED", []
    if measured_unknowns or browser["unknowns"]:
        # An actually observed failure is recorded, not repaired on partial
        # evidence or relabeled as a successful/fully observed measurement.
        return ("PARTIAL_FAIL", "OBSERVED", []) if measured_errors else ("UNOBSERVED", "OBSERVED", [])
    if measured_errors:
        return ("FAIL", "OBSERVED", measured_errors) if browser["status"] == "FAIL" else ("HOLD", "UNOBSERVED", [])
    return ("PASS", "OBSERVED", []) if browser["status"] == "PASS" else ("HOLD", "UNOBSERVED", [])


def _direction(packet, recipe, region, knob, direction):
    layout = recipe[region]["layout"]
    domain = packet["knob_domains"][region][layout].get(knob, {})
    bounds = domain.get("number", domain.get("integer"))
    if not bounds or "only" in domain:
        return None
    current = recipe[region]["knobs"].get(knob)
    if type(current) not in (int, float) or not math.isfinite(current):
        return None
    lo, hi = bounds
    if direction == "increase" and current < hi:
        return {"region": region, "knob": knob, "direction": direction,
                "current": current, "bound": hi}
    if direction == "decrease" and lo < current:
        return {"region": region, "knob": knob, "direction": direction,
                "current": current, "bound": lo}
    return None


def _diagnoses(browser, errors, packet, recipe):
    """Only known, complete desktop geometry with a meaningful typed knob.
    Wider/narrower columns are suggestions, never proven fixes or taste scores.
    """
    if not errors or any(e.get("code") not in _GEOMETRY for e in errors):
        return []
    rows = []
    # Fail closed for geometry in a profile for which these desktop knobs
    # may have no effect. Never infer object-fit crop from image dimensions.
    if any(not e.get("detail", "").startswith("desktop/") for e in errors):
        return []
    view = browser["observations"][0]
    if view["profile"] != "desktop":
        return []
    for name in ("initial", "adjacent"):
        obs = view[name]
        affected = [r for r in obs["roles"]
                    if r["clipped"] or r["horizontal_outside"]]
        for r in affected:
            key = r["key"]
            hints = None
            h = recipe["hero"]
            adjacent = recipe["adjacent"]
            if key.startswith(("headline:", "lead:", "action:")):
                if h["layout"] == "axis_stack" and h["variant"] == "text":
                    hints = _direction(packet, recipe, "hero", "text_width", "increase")
                elif h["layout"] == "split":
                    direction = ("decrease" if h["variant"] == "text"
                                 and not key.startswith("headline:") else "increase")
                    hints = _direction(packet, recipe, "hero", "lead_weight", direction)
            elif (key.startswith(("evidence-title:", "evidence-label:", "evidence-body:"))
                  and adjacent["layout"] == "evidence_grid"
                  and adjacent["knobs"]["feature_weight"] == 1):
                hints = _direction(packet, recipe, "adjacent", "columns", "decrease")
            if hints is None:
                return []
            rows.append({"code": "role_clipping_or_overflow", "profile": "desktop",
                         "role": key, "clipped": r["clipped"],
                         "horizontal_outside": r["horizontal_outside"],
                         "allowed_direction": hints})
        for pair in obs["overlap"]:
            # Restricted to separate adjacent evidence records in a normal
            # multi-column grid; no invented way to fix unrelated overlays.
            if (not all(k.startswith("evidence-") for k in pair)
                    or len({k.split(":", 1)[1] for k in pair}) != 2
                    or recipe["adjacent"]["layout"] != "evidence_grid"
                    or recipe["adjacent"]["knobs"]["feature_weight"] != 1):
                return []
            hint = _direction(packet, recipe, "adjacent", "columns", "decrease")
            if hint is None:
                return []
            rows.append({"code": "essential_role_overlap", "profile": "desktop",
                         "roles": pair, "allowed_direction": hint})
        if obs["scroll_width"] > obs["client_width"] + 1:
            # A page-wide extent alone does not identify a knob.
            if not affected:
                return []
            rows.append({"code": "horizontal_document_overflow", "profile": "desktop",
                         "observed_width": obs["scroll_width"], "allowed_width": obs["client_width"]})
    unique = {canonical_bytes(x): x for x in rows}
    directions = {(r["allowed_direction"]["region"], r["allowed_direction"]["knob"],
                   r["allowed_direction"]["direction"])
                  for r in unique.values() if "allowed_direction" in r}
    if not directions or len({(r, k) for r, k, _ in directions}) != len(directions):
        return []
    # Preserve actionable rows before the context-only overflow extent.
    return sorted(unique.values(), key=lambda row: ("allowed_direction" not in row,
                                                     row["code"], canonical_bytes(row)))[:3]


def finish_attempt(state: RepairState, brief: dict, frame: FrozenPlan,
                   requirements: dict, seal: InputSeal,
                   observation: Observation | None = None, *,
                   whole_hero_asset_id: str | None = None) -> RepairState:
    """Classify direct, identity-bound local receipts. No operation is invoked."""
    normalized, packet = _bound(state, brief, frame, requirements, seal, whole_hero_asset_id=whole_hero_asset_id)
    a = _pending(state)
    if a.state != "ready":
        if observation is not None:
            raise ContractError("repair: observation for non-admitted response")
        rows = ([{"code": "choice_response_refused"}]
                if a.state == "response_refused" else None)
        status = ("NO_CHANGE" if a.state == "repeat_recipe" else
                  "TRANSPORT_UNOBSERVED" if a.state == "transport_unobserved" else
                  "NO_CANDIDATE" if a.state == "response_refused" else "HOLD")
        return _finish(state, a, status, a.state, rows=rows)
    if type(observation) is not Observation or observation.attempt_id != a.id:
        return _finish(state, a, "HOLD", "missing_or_stale_observation")
    if observation.blocker is not None:
        if (observation.blocker not in _BLOCKERS or observation.page_sha256 is not None
                or observation.receipt_bytes is not None or observation.check is not None
                or observation.common is not None):
            raise ContractError("repair: invalid operation blocker evidence")
        return _finish(state, a, "HOLD", observation.blocker)
    check = observation.check
    if type(check) is not dict or not _receipt_ok(a, state.run, observation, check):
        return _finish(state, a, "HOLD", "artifact_receipt_mismatch")
    try:
        check_hash = _hash(_json(check))
    except ContractError:
        return _finish(state, a, "HOLD", "check_report_invalid")
    recipe = _decode(a.recipe_bytes)
    reported = check.get("render_status")
    if state.run.mode == "static_only":
        browser = check.get("browser")
        if (reported != "UNOBSERVED" or check.get("rendered") != "UNOBSERVED"
                or not _plain_unobserved(browser, a, static_only=True)):
            return _finish(state, a, "HOLD", "render_mode_mismatch", check_hash=check_hash)
        status, rendered, errors = "UNOBSERVED", "UNOBSERVED", []
    else:
        # Current qualified native adapter is raster-only. Embedded font
        # auto is explicitly held in the existing check command.
        if normalized["constraints"].get("font_pack") is not None and reported != "UNOBSERVED":
            return _finish(state, a, "HOLD", "font_native_profile_held", check_hash=check_hash)
        status, rendered, errors = _browser_report(check.get("browser"), a, normalized, recipe)
        expected_reported = "FAIL" if status == "PARTIAL_FAIL" else status
        if status != "HOLD" and (reported != expected_reported or check.get("rendered") != rendered):
            status = "HOLD"
    expected_check_state = ("static_pass_render_pass" if status == "PASS" else
                            "fail" if status in ("FAIL", "PARTIAL_FAIL") else
                            "static_pass_render_unobserved")
    if status != "HOLD" and check.get("status") != expected_check_state:
        status = "HOLD"
    if status == "HOLD":
        return _finish(state, a, "HOLD", "browser_receipt_not_qualified", check_hash=check_hash)
    proof = ArtifactProof(a.id, _hash(a.recipe_bytes), a.expected_page_sha256,
                          _hash(observation.receipt_bytes), _hash(a.own_static_bytes),
                          _hash(a.common_bytes), check_hash,
                          "FAIL" if status == "PARTIAL_FAIL" else status)
    if state.run.mode == "static_only":
        return _finish(state, a, "STATIC_ONLY", "static_and_common_pass",
                       proof=proof, check_hash=check_hash)
    if status == "UNOBSERVED":
        return _finish(state, a, "STATIC_RENDER_UNOBSERVED", "render_not_qualified",
                       proof=proof, check_hash=check_hash, rendered=rendered)
    if status == "PASS":
        return _finish(state, a, "RENDER_PASS", "observed_layout_pass",
                       proof=proof, check_hash=check_hash, render_status=status, rendered=rendered)
    if status == "PARTIAL_FAIL":
        return _finish(state, a, "FAILED", "observed_failure_profiles_incomplete",
                       proof=proof, check_hash=check_hash, render_status="FAIL", rendered=rendered)
    try:
        rows = _diagnoses(check["browser"], errors, packet, recipe)
    except (TypeError, KeyError, ValueError, AttributeError, IndexError):
        rows = []
    return _finish(state, a, "FAILED", "measured_layout_failure",
                   proof=proof, check_hash=check_hash, render_status=status,
                   rendered=rendered, rows=rows)

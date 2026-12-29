"""Pure repair controller tests. Static compiler/common checks are real;
all receipt and browser measurements here are synthetic, no I/O or runtime.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import unittest

from dmh.browser import _PROFILES, _assess_profile
from dmh.choice import canonical_bytes, freeze_plan
from dmh.contract import ContractError
from dmh.repair import (InputSeal, Observation, MAX_FEEDBACK_BYTES,
                        start_run, prepare_attempt, finish_attempt)


def digest(raw):
    return sha256(raw).hexdigest()


def fixture():
    b = {
        "schema": "dmh.brief.v1", "id": "repair-dev", "locale": "en",
        "goal": "Describe a fictional reading group",
        "subject": "Reading session", "audience": "Readers",
        "copy": {"headline": "Read together", "lead": "Bring one page.",
                 "adjacent_heading": "Two ways to start", "adjacent_lead": "Choose one."},
        "actions": [{"id": "details", "label": "See details", "href": "#dmh-adjacent"}],
        "assets": [], "constraints": {"allow_media": False, "tone": "calm",
                                      "preserve_marker_scope": True},
        "evidence": [
            {"id": "one", "title": "Session", "body": "Read a passage.",
             "label": "First", "asset_id": None},
            {"id": "two", "title": "Reflection", "body": "Write one comment.",
             "label": "Second", "asset_id": None},
        ],
    }
    req = {
        "schema": "dmh.task-requirements.v1", "brief_id": b["id"],
        "scope": {"artifact": "single_static_html_with_local_rasters",
                  "entry": "index.html", "hero_anchor": "dmh-hero",
                  "adjacent_anchor": "dmh-adjacent",
                  "shared_static_profile": "static-local-raster-r1",
                  "protected_original": "brief_and_asset_pack"},
        "fixed_copy": deepcopy(b["copy"]),
        "copy": {"policy": "exact_normalized_supplied_text",
                 "headings": "one_required_h1_hero_and_h2_adjacent",
                 "actions": "all_once_hero_in_supplied_order",
                 "evidence": "complete_once_adjacent_in_supplied_order",
                 "hero_fact_excerpt_ids": [], "optional_ui_labels": [],
                 "other_copy": "no_extra_factual_claims"},
        "media": {"hero": {"required": [], "optional": [], "max": 0},
                  "evidence": [{"id": item["id"], "required": [], "optional": [], "max": 0}
                               for item in b["evidence"]]},
    }
    seal = InputSeal(digest(canonical_bytes(b)), digest(canonical_bytes(req)),
                     digest(b"synthetic empty dependency inventory"))
    complete = freeze_plan(b)
    selected = [c["id"] for c in complete.plan["choices"]
                if c["recipe"]["hero"]["layout"] == "axis_stack"
                and c["recipe"]["hero"]["variant"] == "text"]
    frame = freeze_plan(b, eligible_choice_ids=selected)
    return b, req, seal, frame


def response(frame, overrides=None, choice=None):
    a = {"choice_id": choice or frame.eligible_choice_ids[0]}
    if overrides is not None:
        a["overrides"] = overrides
    return canonical_bytes(a)


def simulated_browser(b, a, *, defect=False, wrong_profile=False, partial=False,
                      wrong_page=False, custody_error=False):
    """Only synthetic observations, never used as real browser evidence."""
    recipe = json.loads(a.recipe_bytes.decode())
    keys = ["headline:", "lead:", "adjacent-heading:", "adjacent-lead:"]
    for item in b["evidence"]:
        keys += [role + ":" + item["id"] for role in
                 ("evidence-title", "evidence-label", "evidence-body")]
    keys += ["action:" + action["id"] for action in b["actions"]]
    profiles, errors, unknowns = [], [], []
    for name, w, h, motion in _PROFILES:
        rect = {"x": 20, "y": 40, "w": 200, "h": 28}
        roles = [{"key": key, "visible": True, "shapes": [rect], "line_boxes": [rect],
                  "clipped": False, "horizontal_outside": False, "asset_id": None,
                  "contrast": {"ratio": 5.8, "threshold": 4.5}} for key in keys]
        obs = {"root_present": True, "root_count": 1, "h1_count": 1,
               "adjacent_heading_count": 1,
               "action_ids": [x["id"] for x in b["actions"]],
               "evidence_ids": [x["id"] for x in b["evidence"]],
               "inner_width": w, "inner_height": h, "client_width": w - 15,
               "scroll_width": w - 15, "reduced_motion": motion == "reduce",
               "font_status": "loaded", "roles": roles, "overlap": [],
               "screenshot_sha256": digest(("synthetic-" + name).encode())}
        if defect and name == "desktop":
            obs["roles"][0]["clipped"] = True
            obs["scroll_width"] = w + 18
        view = {"profile": name, "viewport_requested": {"width": w, "height": h},
                "motion_requested": motion, "initial": deepcopy(obs),
                "adjacent": deepcopy(obs),
                "actions": [{"id": x["id"], "href": x["href"], "count": 1,
                             "hit": {"reachable": True}, "observed": True,
                             "target": {"hash": x["href"], "visible": True,
                                        "unoccluded": True}} for x in b["actions"]],
                "focus": [{"id": x["id"], "focus_visible": True, "indicator_style": True,
                           "unoccluded": True} for x in b["actions"]]}
        # Tiny, deliberately synthetic observation at exact current profile.
        e, _, u = _assess_profile(view, b, recipe)
        errors.extend(e); unknowns.extend(u); profiles.append(view)
    if wrong_profile:
        profiles[0]["viewport_requested"]["width"] = 999
    if partial:
        profiles.pop()
        unknowns.append({"code": "browser_profiles_incomplete", "role": "page", "detail": "simulated"})
    if custody_error:
        errors.append({"code": "candidate_changed", "role": "page", "detail": "simulated"})
    return {"status": "FAIL" if errors else "UNOBSERVED" if unknowns else "PASS",
            "rendered": "OBSERVED", "visual_quality": "UNOBSERVED", "verified_delivery": False,
            "capability": {"backend": "auto", "imported": True, "launched": True, "observed": True,
                           "browser_version": "simulated-test-only"},
            "page_sha256": digest(b"wrong") if wrong_page else a.expected_page_sha256,
            "errors": errors, "unknowns": unknowns, "observations": profiles}


def observation(b, state, *, browser=None):
    """Simulated build/check receipt using actual compiler/semantic results."""
    a = state.pending
    rec = {"schema": "dmh.build.receipt.v1", "brief_id": b["id"],
           "brief_sha256": state.run.seal.brief_sha256, "recipe_sha256": digest(a.recipe_bytes),
           "page": {"path": "index.html", "bytes": a.expected_page_bytes,
                    "sha256": a.expected_page_sha256},
           "assets": [], "static_status": "pass", "rendered": "UNOBSERVED",
           "verified_delivery": False, "source_writes_performed": False}
    raw = canonical_bytes(rec)
    browser = ({"status": "UNOBSERVED", "errors": [], "unknowns": []}
               if browser is None else browser)
    status = browser["status"]
    check = {"status": "static_pass_render_pass" if status == "PASS" else
             "fail" if status == "FAIL" else "static_pass_render_unobserved",
             "canonical_page_match": True, "static": json.loads(a.own_static_bytes),
             "receipt": {"status": "PASS", "sha256": digest(raw)},
             "render_status": status, "rendered": browser.get("rendered", "UNOBSERVED"),
             "browser": browser, "human_quality": "UNOBSERVED", "verified_delivery": False}
    common = json.loads(a.common_bytes)
    return Observation(a.id, a.expected_page_sha256, raw, check, common)


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.b, self.req, self.seal, self.frame = fixture()

    def start(self, mode="static_only", cap=2):
        return start_run(self.b, self.frame, self.req, self.seal, mode=mode, max_attempts=cap)

    def prepare(self, state, raw=None, *, prior=None):
        return prepare_attempt(state, self.b, self.frame, self.req, self.seal,
                               response(self.frame) if raw is None else raw, prior_feedback_sha256=prior)

    def finish(self, state, proof=None):
        return finish_attempt(state, self.b, self.frame, self.req, self.seal, proof)

    def test_actual_static_and_common_pass_then_static_only_no_second(self):
        s = self.prepare(self.start())
        self.assertEqual(s.pending.state, "ready")
        self.assertEqual(json.loads(s.pending.own_static_bytes)["static_status"], "pass")
        self.assertEqual(json.loads(s.pending.common_bytes)["static_status"], "pass")
        end = self.finish(s, observation(self.b, s))
        self.assertEqual(end.status, "STATIC_ONLY")
        self.assertEqual(end.summary()["rendered"], "UNOBSERVED")
        self.assertFalse(end.summary()["verified_delivery"])
        self.assertIsNotNone(end.accepted)
        self.assertEqual(end.retained_static, end.accepted)
        self.assertIsNone(end.feedback)
        with self.assertRaises(ContractError):
            self.prepare(end)

    def test_unsupported_or_incomplete_native_stays_unobserved(self):
        for partial in (False, True):
            s = self.prepare(self.start("supported_render"))
            report = simulated_browser(self.b, s.pending, partial=True) if partial else None
            end = self.finish(s, observation(self.b, s, browser=report))
            self.assertEqual(end.status, "STATIC_RENDER_UNOBSERVED")
            self.assertEqual(end.summary()["render_status"], "UNOBSERVED")
            self.assertIsNotNone(end.retained_static)
            self.assertIsNone(end.accepted)
            self.assertIsNone(end.feedback)

    def test_no_view_receipt_matches_local_none_and_rejects_contradictions(self):
        from dmh.cli import _unobserved
        from dmh.browser import _empty
        p = self.prepare(self.start())
        real_shape = _unobserved("browser disabled by --browser none")
        self.assertEqual(self.finish(p, observation(self.b, p, browser=real_shape)).status,
                         "STATIC_ONLY")
        for change in (
            {"errors": [{"code": "measurement_failed"}]},
            {"observations": [{"profile": "desktop"}]},
            {"observations": {"desktop": {}}},
            {"observations": None},
            {"page_sha256": digest(b"different page")},
            {"capability": {"backend": "auto", "observed": True}},
            {"capability": {"backend": "auto", "imported": True, "launched": True,
                            "observed": False}},
        ):
            with self.subTest(change=change):
                report = {**real_shape, **change}
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.retained_static)
                self.assertIsNone(end.feedback)
                self.assertEqual(end.summary()["rendered"], "UNOBSERVED")
        # An authorized native attempt can be unobserved without a view,
        # even if the adapter imported. It is not a static-only runtime run.
        native = self.prepare(self.start("supported_render"))
        no_view = _empty("auto")
        no_view["page_sha256"] = native.pending.expected_page_sha256
        no_view["capability"]["imported"] = True
        no_view["unknowns"].append({"code": "browser_profiles_incomplete",
                                    "role": "page", "detail": "0/3 observed"})
        end = self.finish(native, observation(self.b, native, browser=no_view))
        self.assertEqual(end.status, "STATIC_RENDER_UNOBSERVED")
        self.assertEqual(end.summary()["rendered"], "UNOBSERVED")
        self.assertIsNone(end.accepted)

    def test_partial_observed_report_requires_bound_qualified_nonempty_prefix(self):
        p = self.prepare(self.start("supported_render"))
        partial = simulated_browser(self.b, p.pending, partial=True)
        end = self.finish(p, observation(self.b, p, browser=partial))
        self.assertEqual(end.status, "STATIC_RENDER_UNOBSERVED")
        self.assertEqual(end.summary()["rendered"], "OBSERVED")
        self.assertIsNone(end.accepted)
        self.assertIsNone(end.feedback)
        # The following reports are intentionally contradictory synthetic
        # copies, not observed runtime data.
        reports = []
        for key in ("page_sha256", "capability", "observations"):
            bad = deepcopy(partial)
            del bad[key]
            reports.append(bad)
        for change in ({"page_sha256": digest(b"wrong")},
                       {"observations": []}, {"observations": {}},
                       {"unknowns": []}, {"rendered": "UNOBSERVED"}):
            reports.append({**deepcopy(partial), **change})
        for field in ("imported", "launched", "observed"):
            bad = deepcopy(partial)
            bad["capability"][field] = False
            reports.append(bad)
        bad = deepcopy(partial)
        bad["observations"].reverse()
        reports.append(bad)
        bad = deepcopy(partial)
        del bad["observations"][0]["initial"]["screenshot_sha256"]
        reports.append(bad)
        bad = deepcopy(partial)
        bad["observations"][0]["initial"]["roles"][0]["clipped"] = True
        reports.append(bad)
        bad = deepcopy(partial)
        bad["unknowns"][0]["code"] = "unrelated"
        reports.append(bad)
        for index, report in enumerate(reports):
            with self.subTest(index=index):
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.retained_static)
                self.assertIsNone(end.feedback)
                self.assertEqual(end.summary()["rendered"], "UNOBSERVED")

    def test_malformed_existing_root_or_heading_identity_is_not_render_pass(self):
        p = self.prepare(self.start("supported_render"))
        for key, value in (("root_present", "false"), ("root_count", True),
                           ("h1_count", True), ("adjacent_heading_count", True)):
            with self.subTest(key=key):
                report = simulated_browser(self.b, p.pending)
                report["observations"][0]["initial"][key] = value
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.feedback)

    def test_incomplete_geometry_or_focus_cannot_be_accepted_as_render_pass(self):
        p = self.prepare(self.start("supported_render"))
        for kind in ("zero_width", "client_larger", "huge_width", "bad_boxes", "mixed_boxes",
                     "visible", "clipped", "outside", "outside_box", "focus", "motion"):
            with self.subTest(kind=kind):
                report = simulated_browser(self.b, p.pending)
                view = report["observations"][0]
                obs = view["initial"]
                role = obs["roles"][0]
                if kind == "zero_width":
                    obs.update(client_width=0, scroll_width=0)
                elif kind == "client_larger":
                    obs.update(client_width=9999, scroll_width=9999)
                elif kind == "huge_width":
                    obs["scroll_width"] = 10**400
                elif kind == "bad_boxes":
                    role.update(shapes=[{}], line_boxes=[{}])
                elif kind == "mixed_boxes":
                    role["line_boxes"].append({"x": 1400, "y": 40, "w": 0, "h": 28})
                elif kind == "outside_box":
                    role["shapes"] = [{"x": 1400, "y": 40, "w": 200, "h": 28}]
                elif kind == "focus":
                    view["focus"][0].update(focus_visible="false", indicator_style="false",
                                            unoccluded="false")
                elif kind == "motion":
                    obs["reduced_motion"] = 0
                else:
                    key = {"visible": "visible", "clipped": "clipped",
                           "outside": "horizontal_outside"}[kind]
                    role[key] = "false" if kind == "visible" else None
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.feedback)

    def test_measured_horizontal_disagreement_is_partial_failure_not_retry(self):
        p = self.prepare(self.start("supported_render"))
        recipe = json.loads(p.pending.recipe_bytes)
        report = simulated_browser(self.b, p.pending)
        report["observations"][0]["initial"]["roles"][0]["line_boxes"] = [
            {"x": 1400, "y": 40, "w": 200, "h": 28}]
        errors, unknowns = [], []
        for item in report["observations"]:
            e, _, u = _assess_profile(item, self.b, recipe)
            errors.extend(e)
            unknowns.extend(u)
        self.assertIn("role_clipping_or_overflow", [e["code"] for e in errors])
        self.assertIn("role_horizontal_measurement_conflict", [u["code"] for u in unknowns])
        report.update(status="FAIL", errors=errors, unknowns=unknowns)
        end = self.finish(p, observation(self.b, p, browser=report))
        self.assertEqual(end.status, "FAILED")
        self.assertIsNotNone(end.retained_static)
        self.assertIsNone(end.accepted)
        self.assertIsNone(end.feedback)

    def test_missing_measurement_cannot_be_accepted_as_render_pass_or_retry(self):
        # These are mutated synthetic receipts, not actual browser evidence.
        p = self.prepare(self.start("supported_render"))
        recipe = json.loads(p.pending.recipe_bytes)
        for field in ("contrast", "overlap", "count", "hit"):
            with self.subTest(field=field):
                report = simulated_browser(self.b, p.pending)
                view = report["observations"][0]
                if field == "contrast":
                    del view["initial"]["roles"][0]["contrast"]
                elif field == "overlap":
                    del view["initial"]["overlap"]
                else:
                    del view["actions"][0][field]
                # A falsely complete classification must not be accepted.
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.feedback)
                # An honest partial report may retain the static artifact.
                errors, unknowns = [], []
                for item in report["observations"]:
                    e, _, u = _assess_profile(item, self.b, recipe)
                    errors.extend(e)
                    unknowns.extend(u)
                self.assertEqual(errors, [])
                self.assertTrue(unknowns)
                report.update(status="UNOBSERVED", errors=errors, unknowns=unknowns)
                end = self.finish(p, observation(self.b, p, browser=report))
                self.assertEqual(end.status, "STATIC_RENDER_UNOBSERVED")
                self.assertEqual(end.summary()["rendered"], "OBSERVED")
                self.assertIsNotNone(end.retained_static)
                self.assertIsNone(end.accepted)
                self.assertIsNone(end.feedback)

    def test_malformed_action_row_preserves_measured_failure_without_retry(self):
        # Synthetic partial observation: retain the known negative, while
        # incomplete coverage prevents repair advice or render acceptance.
        p = self.prepare(self.start("supported_render"))
        recipe = json.loads(p.pending.recipe_bytes)
        report = simulated_browser(self.b, p.pending)
        view = report["observations"][0]
        view["actions"][0]["hit"]["reachable"] = False
        view["actions"].insert(0, {"id": None})
        errors, unknowns = [], []
        for item in report["observations"]:
            e, _, u = _assess_profile(item, self.b, recipe)
            errors.extend(e)
            unknowns.extend(u)
        self.assertIn("action_not_reachable", [e["code"] for e in errors])
        self.assertIn("action_observation_roster", [u["code"] for u in unknowns])
        report.update(status="FAIL", errors=errors, unknowns=unknowns)
        end = self.finish(p, observation(self.b, p, browser=report))
        self.assertEqual(end.status, "FAILED")
        self.assertEqual(end.summary()["render_status"], "FAIL")
        self.assertIsNotNone(end.retained_static)
        self.assertIsNone(end.accepted)
        self.assertIsNone(end.feedback)

    def test_malformed_response_has_one_format_replacement_and_no_candidate(self):
        s = self.prepare(self.start(), b'{"choice_id":"nosuch"}')
        self.assertEqual(s.pending.state, "response_refused")
        s = self.finish(s)
        self.assertEqual(s.status, "RETRY_READY")
        self.assertLessEqual(len(s.feedback), MAX_FEEDBACK_BYTES)
        self.assertIsNone(s.retained_static)
        with self.assertRaises(ContractError):
            self.prepare(s, prior=digest(b"stale"))
        s2 = self.prepare(s, prior=digest(s.feedback))
        self.assertEqual(s2.pending.ordinal, 2)
        end = self.finish(s2, observation(self.b, s2))
        self.assertEqual(end.status, "STATIC_ONLY")
        self.assertEqual(len(end.attempts), 2)
        self.assertFalse(end.summary()["verified_delivery"])

    def test_no_attributable_response_separate_from_model_refusal(self):
        s = prepare_attempt(self.start(), self.b, self.frame, self.req, self.seal, None)
        end = self.finish(s)
        self.assertEqual(end.status, "TRANSPORT_UNOBSERVED")
        self.assertIsNone(end.feedback)
        self.assertIsNone(end.accepted)

    def test_stale_inputs_frame_pending_and_wrong_artifact_hold(self):
        s = self.start()
        with self.assertRaises(ContractError):
            prepare_attempt(s, self.b, self.frame, self.req,
                            replace(self.seal, dependencies_sha256=digest(b"changed")),
                            response(self.frame))
        req = deepcopy(self.req); req["copy"]["optional_ui_labels"].append("New")
        with self.assertRaises(ContractError):
            prepare_attempt(s, self.b, self.frame, req, self.seal, response(self.frame))
        other = freeze_plan(self.b)
        with self.assertRaises(ContractError):
            prepare_attempt(s, self.b, other, self.req, self.seal, response(other))
        p = self.prepare(s)
        with self.assertRaises(ContractError):
            self.finish(replace(p, pending=replace(p.pending, expected_page_bytes=42)))
        proof = observation(self.b, p)
        for bad in (replace(proof, attempt_id=digest(b"wrong attempt")),
                    replace(proof, page_sha256=digest(b"wrong page")),
                    replace(proof, receipt_bytes=b'{}'),
                    replace(proof, common={"static_status":"pass"})):
            result = self.finish(p, bad)
            self.assertEqual(result.status, "HOLD")
            self.assertIsNone(result.accepted)
            self.assertIsNone(result.feedback)

    def test_common_extra_copy_hold_is_not_a_geometry_retry(self):
        # Ignore proper base prequalification on purpose: own canonical
        # fact excerpt isn't permitted by these independent requirements.
        full = freeze_plan(self.b)
        choice = next(c["id"] for c in full.plan["choices"]
                      if c["recipe"]["hero"]["variant"] == "facts")
        f = freeze_plan(self.b, eligible_choice_ids=[choice])
        s = start_run(self.b, f, self.req, self.seal)
        s = prepare_attempt(s, self.b, f, self.req, self.seal, response(f))
        self.assertIn(s.pending.state, ("common_review_required", "common_failed"))
        result = finish_attempt(s, self.b, f, self.req, self.seal)
        self.assertEqual(result.status, "HOLD")
        self.assertIsNone(result.feedback)
        self.assertIsNone(result.retained_static)

    def test_simulated_full_measurement_feedback_one_replacement(self):
        s = self.prepare(self.start("supported_render"))
        report = simulated_browser(self.b, s.pending, defect=True)
        s1 = self.finish(s, observation(self.b, s, browser=report))
        self.assertEqual(s1.status, "RETRY_READY")
        self.assertEqual(s1.summary()["render_status"], "FAIL")
        self.assertIsNone(s1.accepted)
        first = s1.retained_static
        self.assertIsNotNone(first)
        feedback = json.loads(s1.feedback)
        self.assertLessEqual(len(s1.feedback), MAX_FEEDBACK_BYTES)
        self.assertTrue(any(row.get("allowed_direction", {}).get("knob") == "text_width"
                            for row in feedback["issues"]))
        raw = response(self.frame, {"hero": {"knobs": {"text_width": .68}}})
        p2 = self.prepare(s1, raw, prior=digest(s1.feedback))
        self.assertNotEqual(p2.pending.expected_page_sha256, first.page_sha256)
        self.assertEqual(p2.pending.state, "ready")
        result = self.finish(p2, observation(self.b, p2, browser=simulated_browser(self.b, p2.pending)))
        # SIMULATED browser arrays only; this asserts state transition,
        # not a real browser pass or visual outcome.
        self.assertEqual(result.status, "RENDER_PASS")
        self.assertNotEqual(result.accepted.page_sha256, first.page_sha256)
        self.assertEqual(result.retained_static, first)
        self.assertFalse(result.summary()["verified_delivery"])
        with self.assertRaises(ContractError):
            self.prepare(result)

    def test_repeat_and_failed_replacement_retain_first_static_proof(self):
        p = self.prepare(self.start("supported_render"))
        s = self.finish(p, observation(self.b, p, browser=simulated_browser(self.b, p.pending, defect=True)))
        first = s.retained_static
        repeat = self.prepare(s, prior=digest(s.feedback))
        self.assertEqual(repeat.pending.state, "repeat_recipe")
        end = self.finish(repeat)
        self.assertEqual(end.status, "NO_CHANGE")
        self.assertEqual(end.retained_static, first)
        self.assertIsNone(end.accepted)
        p2 = self.prepare(s, response(self.frame, {"hero": {"knobs": {"text_width": .69}}}),
                          prior=digest(s.feedback))
        end2 = self.finish(p2, observation(self.b, p2, browser=simulated_browser(self.b, p2.pending, defect=True)))
        self.assertEqual(end2.status, "FAILED")
        self.assertEqual(end2.retained_static, first)
        self.assertIsNone(end2.accepted)
        self.assertIsNone(end2.feedback)

    def test_wrong_browser_page_profile_or_custody_not_admitted(self):
        for option in ("wrong_page", "wrong_profile", "custody_error"):
            with self.subTest(option=option):
                s = self.prepare(self.start("supported_render"))
                report = simulated_browser(self.b, s.pending, **{option: True})
                end = self.finish(s, observation(self.b, s, browser=report))
                self.assertEqual(end.status, "HOLD")
                self.assertIsNone(end.feedback)
                self.assertIsNone(end.accepted)

    def test_partial_measured_fail_no_retry_and_one_attempt_cap(self):
        p = self.prepare(self.start("supported_render"))
        report = simulated_browser(self.b, p.pending, defect=True, partial=True)
        end = self.finish(p, observation(self.b, p, browser=report))
        self.assertEqual(end.status, "HOLD")
        self.assertIsNone(end.feedback)
        s = self.prepare(self.start("supported_render", 1))
        end2 = self.finish(s, observation(self.b, s, browser=simulated_browser(self.b, s.pending, defect=True)))
        self.assertEqual(end2.status, "FAILED")
        self.assertIsNone(end2.feedback)
        self.assertIsNone(end2.accepted)

    def test_malformed_browser_or_operation_blocker_no_unrelated_retry(self):
        p = self.prepare(self.start("supported_render"))
        report = simulated_browser(self.b, p.pending)
        del report["observations"][0]["initial"]["screenshot_sha256"]
        end = self.finish(p, observation(self.b, p, browser=report))
        self.assertEqual(end.status, "HOLD")
        self.assertIsNone(end.accepted)
        self.assertIsNone(end.feedback)
        end2 = self.finish(p, Observation(p.pending.id, blocker="operation_refused"))
        self.assertEqual(end2.status, "HOLD")
        self.assertIsNone(end2.feedback)
        with self.assertRaises(ContractError):
            self.finish(p, Observation(p.pending.id, p.pending.expected_page_sha256,
                                       blocker="operation_refused"))

    def test_nonactionable_measured_focus_or_narrow_failure_not_repaired_by_guess(self):
        for narrow in (False, True):
            p = self.prepare(self.start("supported_render"))
            report = simulated_browser(self.b, p.pending)
            view = report["observations"][1 if narrow else 0]
            if narrow:
                view["initial"]["roles"][0]["clipped"] = True
            else:
                view["focus"][0]["focus_visible"] = False
            errors, unknowns = [], []
            recipe = json.loads(p.pending.recipe_bytes)
            for item in report["observations"]:
                e, _, u = _assess_profile(item, self.b, recipe)
                errors.extend(e)
                unknowns.extend(u)
            report.update(status="FAIL", errors=errors, unknowns=unknowns)
            end = self.finish(p, observation(self.b, p, browser=report))
            self.assertEqual(end.status, "FAILED")
            self.assertIsNone(end.feedback)
            self.assertIsNone(end.accepted)
            self.assertIsNotNone(end.retained_static)


if __name__ == "__main__":
    unittest.main()

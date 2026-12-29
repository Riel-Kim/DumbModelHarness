"""Browser adapter source/simulated receipt tests. No real browser is launched."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, patch

from dmh.browser import browser_check, _assess_profile, _expected_images


def _sim_inputs():
    # Deliberately minimal internal observation fixture; not a real contract input.
    brief = {
        "copy": {"headline": "Local reading", "lead": "", "adjacent_heading": "Details",
                 "adjacent_lead": ""},
        "actions": [{"id": "details", "label": "Details", "href": "#dmh-adjacent"}],
        "evidence": [{"id": "first", "title": "Sample", "body": "Example record",
                      "label": "", "asset_id": None}],
        "assets": [],
    }
    recipe = {
        "hero": {"variant": "text", "media_id": None, "action_ids": ["details"]},
        "adjacent": {"variant": "text", "evidence_ids": ["first"]},
    }
    return brief, recipe


def _sim_role(key, asset_id=None):
    rect = {"x": 20, "y": 40, "w": 200, "h": 28}
    return {"key": key, "visible": True, "shapes": [rect], "line_boxes": [rect],
            "clipped": False, "horizontal_outside": False, "asset_id": asset_id,
            "loaded": True if asset_id else None, "natural_width": 320 if asset_id else None,
            "natural_height": 240 if asset_id else None,
            "contrast": None if asset_id else {"ratio": 5.5, "threshold": 4.5}}


def _sim_profile():
    obs = {
        "root_present": True, "root_count": 1, "h1_count": 1, "h2_count": 1,
        "adjacent_heading_count": 1,
        "action_ids": ["details"], "evidence_ids": ["first"],
        "inner_width": 390, "inner_height": 844, "client_width": 375,
        "scroll_width": 375, "reduced_motion": True, "font_status": "loaded",
        "roles": [_sim_role(k) for k in ("headline:", "action:details", "adjacent-heading:",
                  "evidence-title:first", "evidence-body:first")], "overlap": [],
    }
    return {
        "profile": "simulated-narrow", "viewport_requested": {"width": 390, "height": 844},
        "motion_requested": "reduce", "initial": deepcopy(obs), "adjacent": deepcopy(obs),
        "actions": [{"id": "details", "count": 1, "href": "#dmh-adjacent",
                     "hit": {"reachable": True}, "observed": True,
                     "target": {"hash": "#dmh-adjacent", "visible": True,
                                "unoccluded": True}}],
        "focus": [{"id": "details", "focus_visible": True,
                   "indicator_style": True, "unoccluded": True}],
    }


class BrowserNoRuntimeTests(unittest.TestCase):
    def test_none_neither_reads_nor_imports_nor_claims_render(self):
        with patch("dmh.browser._prepare") as prepare, patch("dmh.browser._load_playwright") as load:
            result = browser_check("not-a-file", backend="none")
        prepare.assert_not_called()
        load.assert_not_called()
        self.assertEqual(result["status"], "UNOBSERVED")
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertEqual(result["observations"], [])
        self.assertFalse(result["verified_delivery"])

    def test_auto_requires_canonical_inputs(self):
        with patch("dmh.browser._prepare") as prepare, patch("dmh.browser._load_playwright") as load:
            result = browser_check("not-a-file", backend="auto")
        prepare.assert_not_called()
        load.assert_not_called()
        self.assertEqual(result["status"], "UNOBSERVED")
        self.assertIn("canonical_input_required", [d["code"] for d in result["unknowns"]])

    def test_noncanonical_bytes_refused_before_browser_import(self):
        # Mock only contract/compiler/static-check internals. Check actual file
        # equality in _prepare, without opening a browser or real project.
        brief, recipe = _sim_inputs()
        with TemporaryDirectory() as directory:
            page = Path(directory) / "index.html"
            page.write_bytes(b"independent inert noncanonical document")
            with patch("dmh.contract.validate_brief", return_value=brief), \
                 patch("dmh.contract.validate_recipe", return_value=recipe), \
                 patch("dmh.compiler.compile_page", return_value="canonical inert document"), \
                 patch("dmh.browser._load_playwright") as load:
                result = browser_check(page, backend="auto", brief=brief, recipe=recipe)
            load.assert_not_called()
            self.assertEqual(page.read_bytes(), b"independent inert noncanonical document")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertIn("canonical_artifact_refused", [d["code"] for d in result["errors"]])
        self.assertFalse(result["verified_delivery"])

    def test_unreferenced_media_not_required_when_dependency_unavailable(self):
        brief, recipe = _sim_inputs()
        brief["assets"] = [{"id": "unused", "path": "assets/not-copied.webp",
                            "width": 320, "height": 240}]
        exact = b"canonical inert document"
        with TemporaryDirectory() as directory:
            page = Path(directory) / "index.html"
            page.write_bytes(exact)
            with patch("dmh.contract.validate_brief", return_value=brief), \
                 patch("dmh.contract.validate_recipe", return_value=recipe), \
                 patch("dmh.compiler.compile_page", return_value=exact.decode()), \
                 patch("dmh.checks.static_check", return_value={"static_status": "pass"}), \
                 patch("dmh.browser._load_playwright", side_effect=ImportError("simulated")) as load:
                result = browser_check(page, backend="auto", brief=brief, recipe=recipe)
            load.assert_called_once_with()
            self.assertEqual(page.read_bytes(), exact)
        self.assertEqual(result["status"], "UNOBSERVED")
        self.assertEqual(result["page_sha256"], sha256(exact).hexdigest())
        self.assertEqual(result["expected_image_ids"], [])
        self.assertFalse(result["capability"]["imported"])
        self.assertFalse(result["capability"]["launched"])
        self.assertFalse(result["capability"]["observed"])
        self.assertEqual(result["observations"], [])

    def test_simulated_ordinary_browser_launch_failure_is_unobserved_no_fallback(self):
        brief, recipe = _sim_inputs()
        exact = b"canonical inert document"
        page = MagicMock()
        page.read_bytes.return_value = exact
        manager = MagicMock()
        manager.__enter__.return_value.chromium.launch.side_effect = RuntimeError("simulated")
        normal_loader = Mock(return_value=manager)
        with patch("dmh.browser._prepare", return_value=(page, brief, recipe, set(),
                                                          sha256(exact).hexdigest())), \
             patch("dmh.browser._load_playwright", return_value=normal_loader):
            result = browser_check("unused", backend="auto", brief=brief, recipe=recipe)
        normal_loader.assert_called_once_with()
        manager.__enter__.return_value.chromium.launch.assert_called_once_with(
            headless=True, chromium_sandbox=True)
        self.assertEqual(result["status"], "UNOBSERVED")
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertTrue(result["capability"]["imported"])
        self.assertFalse(result["capability"]["launched"])
        self.assertFalse(result["capability"]["observed"])
        self.assertEqual(result["observations"], [])
        self.assertIn("supported_browser_observation_incomplete",
                      [d["code"] for d in result["unknowns"]])

    def test_static_refusal_blocks_browser_dependency(self):
        brief, recipe = _sim_inputs()
        exact = b"canonical inert document"
        with TemporaryDirectory() as directory:
            page = Path(directory) / "index.html"
            page.write_bytes(exact)
            with patch("dmh.contract.validate_brief", return_value=brief), \
                 patch("dmh.contract.validate_recipe", return_value=recipe), \
                 patch("dmh.compiler.compile_page", return_value=exact.decode()), \
                 patch("dmh.checks.static_check", return_value={"static_status": "fail"}), \
                 patch("dmh.browser._load_playwright") as load:
                result = browser_check(page, backend="auto", brief=brief, recipe=recipe)
            load.assert_not_called()
            self.assertEqual(page.read_bytes(), exact)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["rendered"], "UNOBSERVED")


class BrowserSimulatedReceiptClassificationTests(unittest.TestCase):
    """These test classifiers only; all inputs are artificial measurements."""
    def setUp(self):
        self.brief, self.recipe = _sim_inputs()
        self.view = _sim_profile()

    def _assess(self):
        return _assess_profile(self.view, self.brief, self.recipe)

    def test_consistent_simulation_no_hard_error_and_no_visual_claim(self):
        errors, warnings, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertEqual(unknowns, [])
        self.assertIn("scope_limit", [d["code"] for d in warnings])

    def test_required_role_missing_clipped_and_horizontal_overflow(self):
        obs = self.view["initial"]
        obs["scroll_width"] = 411
        obs["roles"] = [r for r in obs["roles"] if r["key"] != "evidence-body:first"]
        obs["roles"][0]["clipped"] = True
        obs["overlap"] = [["headline:", "action:details"]]
        errors, _, _ = self._assess()
        self.assertTrue({"horizontal_document_overflow", "required_role_count",
                         "role_clipping_or_overflow", "essential_role_overlap"} <=
                        {d["code"] for d in errors})

    def test_runtime_contrast_unknown_distinct_from_observed_failure(self):
        self.view["initial"]["roles"][0]["contrast"] = {
            "ratio": None, "threshold": 4.5, "reason": "image-or-gradient-backing"}
        self.view["adjacent"]["roles"][0]["contrast"] = {"ratio": 3.7, "threshold": 4.5}
        errors, _, unknowns = self._assess()
        self.assertIn("runtime_solid_contrast", [d["code"] for d in errors])
        self.assertIn("runtime_solid_contrast_unobserved", [d["code"] for d in unknowns])

    def test_root_and_primary_heading_counts_require_typed_measurements(self):
        for change in ({"root_present": "false"}, {"root_present": None},
                       {"root_count": True}, {"root_count": -1}, {"root_count": None},
                       {"h1_count": True}, {"adjacent_heading_count": True},
                       {"adjacent_heading_count": "1"}):
            with self.subTest(change=change):
                self.view = _sim_profile()
                self.view["initial"].update(change)
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("primary_heading_count_unobserved"
                              if "h1_count" in change or "adjacent_heading_count" in change
                              else "root_count_unobserved", [u["code"] for u in unknowns])
        self.view = _sim_profile()
        self.view["initial"] = {"root_present": False}
        errors, _, unknowns = self._assess()
        self.assertIn("root_count", [e["code"] for e in errors])
        self.assertEqual(unknowns, [])
        self.view["initial"] = {"root_present": None, "root_count": 2}
        errors, _, unknowns = self._assess()
        self.assertIn("root_count", [e["code"] for e in errors])
        self.assertIn("root_count_unobserved", [u["code"] for u in unknowns])
        self.view = _sim_profile()
        self.view["initial"].update(h1_count=None, adjacent_heading_count=0)
        errors, _, unknowns = self._assess()
        self.assertIn("primary_heading_count", [e["code"] for e in errors])
        self.assertIn("primary_heading_count_unobserved", [u["code"] for u in unknowns])

    def test_subject_label_scope_requires_a_boolean_observation(self):
        self.brief["copy"]["hero_subject_label"] = "Label"
        self.recipe["hero"]["knobs"] = {"subject_label": "show"}
        box = {"x": 20, "y": 8, "w": 100, "h": 18}
        role = _sim_role("subject-label:")
        role.update(role="subject-label", text="Label", tag="p", in_hero_claim=True,
                    shapes=[box], line_boxes=[box])
        for state in ("initial", "adjacent"):
            self.view[state]["roles"].insert(0, deepcopy(role))
        self.assertEqual((self._assess()[0], self._assess()[2]), ([], []))
        measured = self.view["initial"]["roles"][0]
        for value in ("false", 1, None):
            measured["in_hero_claim"] = value
            errors, _, unknowns = self._assess()
            self.assertEqual(errors, [])
            self.assertIn("subject_label_binding_unobserved", [u["code"] for u in unknowns])
        del measured["in_hero_claim"]
        self.assertIn("subject_label_binding_unobserved", [u["code"] for u in self._assess()[2]])
        for key, value in (("text", True), ("text", 42), ("tag", []), ("tag", 1)):
            with self.subTest(key=key, value=value):
                measured.update(text="Label", tag="p", in_hero_claim=True)
                measured[key] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("subject_label_binding_unobserved", [u["code"] for u in unknowns])
        for change in ({"in_hero_claim": False, "tag": None},
                       {"text": "Wrong", "tag": 1}, {"text": None, "tag": "a"}):
            with self.subTest(change=change):
                measured.update(text="Label", tag="p", in_hero_claim=True)
                measured.update(change)
                errors, _, unknowns = self._assess()
                self.assertIn("subject_label_binding_mismatch", [e["code"] for e in errors])
                self.assertIn("subject_label_binding_unobserved", [u["code"] for u in unknowns])

    def test_invalid_document_widths_are_unknown_not_no_overflow(self):
        for change in ({"client_width": 0, "scroll_width": 0},
                       {"client_width": 9999, "scroll_width": 9999},
                       {"scroll_width": 300}, {"client_width": True},
                       {"scroll_width": 375.5}, {"scroll_width": None},
                       {"scroll_width": 10**400},
                       {"client_width": 10**400, "scroll_width": 10**400 + 2}):
            with self.subTest(change=change):
                self.view = _sim_profile()
                self.view["initial"].update(change)
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("document_width_unobserved", [u["code"] for u in unknowns])
        del self.view["initial"]["scroll_width"]
        self.assertIn("document_width_unobserved", [u["code"] for u in self._assess()[2]])

    def test_viewport_and_motion_observations_must_be_typed(self):
        for key, value in (("inner_width", 390.0), ("inner_height", None),
                           ("reduced_motion", 1)):
            self.view = _sim_profile()
            self.view["initial"][key] = value
            errors, _, unknowns = self._assess()
            self.assertEqual(errors, [])
            self.assertIn("motion_preference_unconfirmed" if key == "reduced_motion"
                          else "viewport_mismatch", [u["code"] for u in unknowns])

    def test_malformed_role_rectangles_are_unknown(self):
        variants = (None, {}, [{}], [{"x": "20", "y": 40, "w": 200, "h": 28}],
                    [{"x": 20, "y": 40, "w": -1, "h": 28}],
                    [{"x": 20, "y": True, "w": 200, "h": 28}],
                    [{"x": float("nan"), "y": 40, "w": 200, "h": 28}],
                    [{"x": 20, "y": 40, "w": 200, "h": float("inf")}])
        for key in ("shapes", "line_boxes"):
            for value in variants:
                with self.subTest(key=key, value=value):
                    self.view = _sim_profile()
                    self.view["initial"]["roles"][0][key] = value
                    errors, _, unknowns = self._assess()
                    self.assertEqual(errors, [])
                    self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])
            del self.view["initial"]["roles"][0][key]
            self.assertIn("role_geometry_unobserved", [u["code"] for u in self._assess()[2]])

    def test_mixed_positive_and_zero_area_is_incomplete_not_a_healthy_role(self):
        for key in ("shapes", "line_boxes"):
            self.view = _sim_profile()
            positive = {"x": 20, "y": 40, "w": 200, "h": 28}
            phantom = {"x": 400, "y": 1500, "w": 0, "h": 28}
            self.view["initial"]["roles"][0][key] = [positive, phantom]
            errors, _, unknowns = self._assess()
            self.assertEqual(errors, [])
            self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])
            # A real positive-area outside box remains a measured negative.
            positive["x"] = 400
            errors, _, unknowns = self._assess()
            self.assertIn("role_clipping_or_overflow", [e["code"] for e in errors])
            self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])

    def test_zero_area_phantom_does_not_control_subject_label_order(self):
        self.brief["copy"]["hero_subject_label"] = "Label"
        self.recipe["hero"]["knobs"] = {"subject_label": "show"}
        actual = {"x": 20, "y": 8, "w": 100, "h": 18}
        label = _sim_role("subject-label:")
        label.update(role="subject-label", text="Label", tag="p", in_hero_claim=True,
                     shapes=[actual], line_boxes=[actual])
        for state in ("initial", "adjacent"):
            self.view[state]["roles"].insert(0, deepcopy(label))
        row = self.view["initial"]["roles"][0]
        row["line_boxes"].append({"x": 20, "y": 1000, "w": 0, "h": 0})
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])
        row["line_boxes"][0]["y"] = 80
        errors, _, unknowns = self._assess()
        self.assertIn("subject_label_order", [e["code"] for e in errors])
        self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])

    def test_empty_or_zero_area_measured_role_remains_not_visible(self):
        for key in ("shapes", "line_boxes"):
            for value in ([], [{"x": 20, "y": 40, "w": 0, "h": 28}]):
                self.view = _sim_profile()
                self.view["initial"]["roles"][0][key] = value
                errors, _, unknowns = self._assess()
                self.assertIn("required_role_not_visible", [e["code"] for e in errors])
                self.assertEqual(unknowns, [])

    def test_role_geometry_flags_are_typed_and_preserve_real_negative(self):
        for key, value in (("visible", "false"), ("clipped", None),
                           ("horizontal_outside", None), ("clipped", 0)):
            self.view = _sim_profile()
            self.view["initial"]["roles"][0][key] = value
            errors, _, unknowns = self._assess()
            self.assertEqual(errors, [])
            self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])
        self.view["initial"]["roles"][0]["visible"] = False
        errors, _, unknowns = self._assess()
        self.assertIn("required_role_not_visible", [e["code"] for e in errors])
        self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])
        self.view["initial"]["roles"][0]["clipped"] = True
        errors, _, _ = self._assess()
        self.assertIn("role_clipping_or_overflow", [e["code"] for e in errors])

    def test_measured_horizontal_disagreement_detected_without_vertical_fold_rule(self):
        self.view["initial"]["roles"][0].update(
            shapes=[{"x": 400, "y": 40, "w": 200, "h": 28}],
            line_boxes=[{"x": 400, "y": 40, "w": 200, "h": 28}])
        errors, _, unknowns = self._assess()
        self.assertIn("role_clipping_or_overflow", [e["code"] for e in errors])
        self.assertIn("role_horizontal_measurement_conflict", [u["code"] for u in unknowns])
        self.view = _sim_profile()
        # Within the same two-pixel horizontal tolerance; merely far
        # below the current viewport does not imply clipping.
        box = {"x": -2, "y": 1500, "w": 379, "h": 28}
        self.view["initial"]["roles"][0].update(shapes=[box], line_boxes=[box])
        errors, _, unknowns = self._assess()
        self.assertEqual((errors, unknowns), ([], []))

    def test_valid_outside_box_survives_malformed_other_box(self):
        self.view["initial"]["roles"][0]["shapes"] = [
            {}, {"x": 400, "y": 40, "w": 200, "h": 28}]
        errors, _, unknowns = self._assess()
        self.assertIn("role_clipping_or_overflow", [e["code"] for e in errors])
        self.assertIn("role_geometry_unobserved", [u["code"] for u in unknowns])

    def test_keyboard_focus_flags_are_typed(self):
        fields = ("focus_visible", "indicator_style", "unoccluded")
        for key in fields:
            for value in ("false", 1, None):
                self.view = _sim_profile()
                self.view["focus"][0][key] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("keyboard_focus_unobserved", [u["code"] for u in unknowns])
            del self.view["focus"][0][key]
            self.assertIn("keyboard_focus_unobserved", [u["code"] for u in self._assess()[2]])
        self.view = _sim_profile()
        self.view["focus"][0]["id"] = None
        errors, _, _ = self._assess()
        self.assertIn("keyboard_focus_path", [e["code"] for e in errors])

    def test_malformed_focus_row_does_not_erase_later_measured_negative(self):
        self.brief["actions"].append({"id": "other", "label": "Again", "href": "#dmh-hero"})
        self.recipe["hero"]["action_ids"].append("other")
        for state in ("initial", "adjacent"):
            self.view[state]["action_ids"].append("other")
            self.view[state]["roles"].append(_sim_role("action:other"))
        second = deepcopy(self.view["actions"][0])
        second.update(id="other", href="#dmh-hero")
        second["target"]["hash"] = "#dmh-hero"
        self.view["actions"].append(second)
        self.view["focus"] = [None, {"id": "other", "focus_visible": False,
                                    "indicator_style": True, "unoccluded": True}]
        errors, _, unknowns = self._assess()
        self.assertIn("keyboard_focus_path", [e["code"] for e in errors])
        self.assertIn("keyboard_focus_unobserved", [u["code"] for u in unknowns])

    def test_missing_or_invalid_text_contrast_is_unknown(self):
        variants = (None, {}, [], {"ratio": 5.5}, {"threshold": 4.5},
                    {"ratio": True, "threshold": 4.5},
                    {"ratio": "5.5", "threshold": 4.5},
                    {"ratio": float("nan"), "threshold": 4.5},
                    {"ratio": float("inf"), "threshold": 4.5},
                    {"ratio": .9, "threshold": 4.5},
                    {"ratio": 22, "threshold": 4.5},
                    {"ratio": 5.5, "threshold": 2})
        for value in variants:
            with self.subTest(value=value):
                self.view = _sim_profile()
                self.view["initial"]["roles"][0]["contrast"] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("runtime_solid_contrast_unobserved",
                              [u["code"] for u in unknowns])
        del self.view["initial"]["roles"][0]["contrast"]
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertIn("runtime_solid_contrast_unobserved", [u["code"] for u in unknowns])

    def test_missing_or_invalid_overlap_is_unknown_but_measured_hit_is_failure(self):
        for value in (None, {}, "none", [None], [["headline:"]],
                      [["headline:", "unknown:"]], [["headline:", 2]]):
            with self.subTest(value=value):
                self.view = _sim_profile()
                self.view["initial"]["overlap"] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("role_overlap_unobserved", [u["code"] for u in unknowns])
        del self.view["initial"]["overlap"]
        self.assertIn("role_overlap_unobserved", [u["code"] for u in self._assess()[2]])
        self.view["initial"]["overlap"] = [None, ["headline:", "action:details"]]
        errors, _, unknowns = self._assess()
        self.assertIn("essential_role_overlap", [e["code"] for e in errors])
        self.assertIn("role_overlap_unobserved", [u["code"] for u in unknowns])

    def test_reachability_measurements_must_be_present_and_typed(self):
        for field, values in (
                ("count", (None, -1, True, "1", 1.0)),
                ("hit", (None, {}, [], {"reachable": "true"}, {"reachable": 1})),
                ("href", (None, 1)),
                ("href_mismatch", (None, 1, "false"))):
            for value in values:
                with self.subTest(field=field, value=value):
                    self.view = _sim_profile()
                    self.view["actions"][0][field] = value
                    errors, _, unknowns = self._assess()
                    self.assertEqual(errors, [])
                    self.assertIn("action_reachability_unobserved",
                                  [u["code"] for u in unknowns])
        for field in ("count", "hit"):
            self.view = _sim_profile()
            del self.view["actions"][0][field]
            self.assertIn("action_reachability_unobserved",
                          [u["code"] for u in self._assess()[2]])
        for change in ({"count": 0}, {"count": 2}, {"hit": {"reachable": False}},
                       {"href_mismatch": True}, {"href": "#dmh-hero"}):
            with self.subTest(change=change):
                self.view = _sim_profile()
                self.view["actions"][0].update(change)
                errors, _, _ = self._assess()
                self.assertIn("action_not_reachable", [e["code"] for e in errors])

    def test_malformed_action_roster_preserves_other_measured_failure(self):
        for value in (None, {}, [], {"id": 1}, {"id": None}):
            with self.subTest(value=value):
                self.view = _sim_profile()
                self.view["actions"][0]["hit"]["reachable"] = False
                self.view["actions"].insert(0, value)
                errors, _, unknowns = self._assess()
                self.assertIn("action_not_reachable", [e["code"] for e in errors])
                self.assertIn("action_observation_roster", [u["code"] for u in unknowns])
        self.view = _sim_profile()
        self.view["actions"] = None
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertIn("action_observation_roster", [u["code"] for u in unknowns])

    def test_action_target_unknown_or_false_never_passes(self):
        for value in (None, {}, [], {"hash": "#dmh-adjacent", "visible": True},
                      {"hash": "#dmh-adjacent", "visible": 1, "unoccluded": True}):
            with self.subTest(value=value):
                self.view = _sim_profile()
                self.view["actions"][0]["target"] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("action_target_unobserved", [u["code"] for u in unknowns])
        for key, value in (("visible", False), ("unoccluded", False), ("hash", "#dmh-hero")):
            self.view = _sim_profile()
            self.view["actions"][0]["target"][key] = value
            self.assertIn("action_target_not_visible", [e["code"] for e in self._assess()[0]])

    def test_actual_action_and_focus_failures_not_hidden_as_warning(self):
        self.view["actions"][0]["target"]["unoccluded"] = False
        self.view["focus"][0]["focus_visible"] = False
        errors, _, _ = self._assess()
        self.assertTrue({"action_target_not_visible", "keyboard_focus_path"} <=
                        {d["code"] for d in errors})

    def test_activation_not_observed_does_not_get_incorrect_pass(self):
        self.view["actions"][0]["observed"] = False
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertIn("action_activation_unobserved", [d["code"] for d in unknowns])

    def test_viewport_and_reduced_motion_mismatch_unobserved(self):
        self.view["initial"]["inner_width"] = 400
        self.view["adjacent"]["reduced_motion"] = False
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertTrue({"viewport_mismatch", "motion_preference_unconfirmed"} <=
                        {d["code"] for d in unknowns})

    def test_same_approved_image_can_appear_in_two_declared_roles(self):
        self.brief["assets"] = [{"id": "item", "width": 320, "height": 240}]
        self.brief["evidence"][0]["asset_id"] = "item"
        self.recipe["hero"].update(variant="image", media_id="item")
        self.recipe["adjacent"]["variant"] = "image"
        self.assertEqual(_expected_images(self.brief, self.recipe), ["item", "item"])
        for state in ("initial", "adjacent"):
            roles = self.view[state]["roles"]
            roles.insert(2, _sim_role("image:item", "item"))
            roles.append(_sim_role("image:first", "item"))
        errors, _, unknowns = self._assess()
        self.assertEqual(errors, [])
        self.assertEqual(unknowns, [])
        # Same authorized asset IDs, but wrong semantic owner (including
        # a duplicate hero key) must never satisfy the ordinary image role.
        evidence_media = self.view["initial"]["roles"][-1]
        for key in ("image:unowned", "image:item"):
            evidence_media["key"] = key
            errors, _, unknowns = self._assess()
            self.assertEqual(unknowns, [])
            self.assertIn("rendered_image_role_mismatch", [d["code"] for d in errors])
            self.assertNotIn("rendered_image_roster_mismatch", [d["code"] for d in errors])
        evidence_media["key"] = "image:first"
        self.view["adjacent"]["roles"].pop()
        errors, _, _ = self._assess()
        self.assertIn("rendered_image_roster_mismatch", [d["code"] for d in errors])

    def test_image_load_and_natural_dimensions_require_typed_measurements(self):
        self.brief["assets"] = [{"id": "item", "width": 320, "height": 240}]
        self.recipe["hero"].update(variant="image", media_id="item")
        for state in ("initial", "adjacent"):
            self.view[state]["roles"].insert(2, _sim_role("image:item", "item"))
        self.assertEqual((self._assess()[0], self._assess()[2]), ([], []))
        role = self.view["initial"]["roles"][2]
        original = deepcopy(role)
        for field, value in (("loaded", "false"), ("loaded", 1), ("loaded", None),
                             ("natural_width", True), ("natural_width", 320.0),
                             ("natural_height", -1), ("natural_height", None)):
            with self.subTest(field=field, value=value):
                role.update(original)
                role[field] = value
                errors, _, unknowns = self._assess()
                self.assertEqual(errors, [])
                self.assertIn("actual_image_measurement_unobserved", [u["code"] for u in unknowns])
        role.update(original)
        del role["loaded"]
        self.assertIn("actual_image_measurement_unobserved", [u["code"] for u in self._assess()[2]])
        role.update(loaded=False, natural_width=None)
        errors, _, unknowns = self._assess()
        self.assertIn("actual_image_load_or_dimensions", [e["code"] for e in errors])
        self.assertIn("actual_image_measurement_unobserved", [u["code"] for u in unknowns])

    def test_observed_image_declared_dimension_mismatch_fails(self):
        self.brief["assets"] = [{"id": "item", "width": 320, "height": 240}]
        self.recipe["hero"].update(variant="image", media_id="item")
        for state in ("initial", "adjacent"):
            self.view[state]["roles"].insert(2, _sim_role("image:item", "item"))
        self.view["initial"]["roles"][2]["natural_width"] = 160
        errors, _, _ = self._assess()
        self.assertIn("actual_image_load_or_dimensions", [d["code"] for d in errors])


if __name__ == "__main__":
    unittest.main()

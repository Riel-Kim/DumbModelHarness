"""Optional brand-label browser receipt classification. Simulated inputs only.

The browser observer adds metadata only to the explicitly selected label role;
these checks do not launch a browser, establish font loading or inspect pixels.
"""
from copy import deepcopy
import unittest

from dmh.browser import _assess_profile, _OBSERVE
from dmh.font_css import BODY_ALIAS, KO_ALIAS
from dmh.font_pack import PACK_ID, KO_PACK_ID
from test_browser import _sim_inputs, _sim_profile, _sim_role


class SubjectLabelBrowserTests(unittest.TestCase):
    def setUp(self):
        self.brief, self.recipe = _sim_inputs()
        self.view = _sim_profile()
        self.brief["copy"]["hero_subject_label"] = "  Quarry & Type  "
        self.recipe["hero"]["knobs"] = {"subject_label": "show"}
        for state in ("initial", "adjacent"):
            role = _sim_role("subject-label:")
            box = {"x": 20, "y": 8, "w": 100, "h": 18}
            role.update(role="subject-label", text="  Quarry & Type  ",
                        tag="p", in_hero_claim=True, shapes=[box], line_boxes=[box],
                        font_family='system-ui, sans-serif', font_weight="620",
                        font_style="normal")
            self.view[state]["roles"].insert(0, role)

    def _assess(self):
        e, _, u = _assess_profile(self.view, self.brief, self.recipe)
        return {d["code"] for d in e}, {d["code"] for d in u}

    def _row(self, state="initial"):
        return self.view[state]["roles"][0]

    def _set_pack(self, pack_id, label, family):
        self.brief["constraints"] = {"font_pack": pack_id}
        self.brief["copy"]["hero_subject_label"] = label
        for state in ("initial", "adjacent"):
            self._row(state).update(text=label, font_family=family,
                                    font_weight="700", font_style="normal")

    def test_explicit_show_correctly_bound(self):
        # Raw exact owner whitespace and ampersand survive HTML escaping.
        self.assertEqual(self._assess(), (set(), set()))
        self.assertIn('[data-role="subject-label"]', _OBSERVE)

    def test_legacy_and_opted_omit_without_label_keep_prior_acceptance(self):
        self.recipe["hero"]["knobs"]["subject_label"] = "omit"
        for state in ("initial", "adjacent"):
            self.view[state]["roles"].pop(0)
        self.assertEqual(self._assess(), (set(), set()))
        self.brief["copy"].pop("hero_subject_label")
        self.recipe["hero"].pop("knobs")
        self.assertEqual(self._assess(), (set(), set()))

    def test_no_permission_or_omit_reject_actual_extra_label(self):
        self.recipe["hero"]["knobs"]["subject_label"] = "omit"
        self.assertIn("unexpected_subject_label", self._assess()[0])
        self.recipe["hero"].pop("knobs")
        self.brief["copy"].pop("hero_subject_label")
        self.assertIn("unexpected_subject_label", self._assess()[0])

    def test_missing_in_either_state_and_duplicate_fail(self):
        adjacent = self.view["adjacent"]["roles"]
        role = adjacent.pop(0)
        self.assertIn("required_role_count", self._assess()[0])
        adjacent.insert(0, role)
        adjacent.insert(1, deepcopy(role))
        self.assertIn("required_role_count", self._assess()[0])

    def test_adjacent_nested_key_cannot_satisfy_hero_role(self):
        self._row()["key"] = "subject-label:first"
        self.assertIn("required_role_count", self._assess()[0])

    def test_exact_copy_scope_and_noninteractive_tag_required(self):
        original = deepcopy(self._row())
        for field, value in (("text", "Quarry & Type"), ("text", "New fake claim"),
                             ("in_hero_claim", False), ("tag", "a"), ("tag", "h2")):
            with self.subTest(field=field, value=value):
                self.view["initial"]["roles"][0] = deepcopy(original)
                self._row()[field] = value
                self.assertIn("subject_label_binding_mismatch", self._assess()[0])

    def test_missing_role_metadata_is_unknown_not_confirmed(self):
        self._row().pop("text")
        e, u = self._assess()
        self.assertEqual(e, set())
        self.assertIn("subject_label_binding_unobserved", u)

    def test_dom_and_visual_order_checked_independently(self):
        roles = self.view["initial"]["roles"]
        roles[0], roles[1] = roles[1], roles[0]
        self.assertIn("subject_label_order", self._assess()[0])
        roles[0], roles[1] = roles[1], roles[0]
        # DOM order stays correct but actual line position was moved down.
        self._row()["line_boxes"][0]["y"] = 60
        self.assertIn("subject_label_order", self._assess()[0])

    def test_actual_visibility_clipping_overlap_and_contrast_reused(self):
        self._row().update(visible=False, clipped=True, horizontal_outside=True)
        self.view["initial"]["overlap"] = [["subject-label:", "headline:"]]
        self._row()["contrast"] = {"ratio": 2.5, "threshold": 4.5}
        e, _ = self._assess()
        self.assertTrue({"required_role_not_visible", "role_clipping_or_overflow",
                         "runtime_solid_contrast", "essential_role_overlap"} <= e)

    def test_missing_label_contrast_is_unobserved(self):
        self._row()["contrast"] = None
        e, u = self._assess()
        self.assertEqual(e, set())
        self.assertIn("runtime_solid_contrast_unobserved", u)

    def test_english_opted_body_alias_and_weight_700(self):
        self._set_pack(PACK_ID, "Quarry", '"'+BODY_ALIAS+'", sans-serif')
        self.assertEqual(self._assess(), (set(), set()))
        self._row()["font_weight"] = "400"
        self.assertIn("subject_label_computed_font_mismatch", self._assess()[0])

    def test_korean_opted_body_alias_and_weight_700(self):
        self._set_pack(KO_PACK_ID, "작은 연구실", '"'+KO_ALIAS+'", system-ui, sans-serif')
        self.assertEqual(self._assess(), (set(), set()))
        self._row()["font_family"] = '"Missing", "'+KO_ALIAS+'", sans-serif'
        self.assertIn("subject_label_computed_font_mismatch", self._assess()[0])

    def test_observation_only_font_mismatch_or_unknown(self):
        self._set_pack(PACK_ID, "Quarry", BODY_ALIAS + ', sans-serif')
        self._row()["font_style"] = "italic"
        self.assertIn("subject_label_computed_font_mismatch", self._assess()[0])
        self._row()["font_style"] = "normal"
        self._row().pop("font_weight")
        e, u = self._assess()
        self.assertEqual(e, set())
        self.assertIn("subject_label_font_unobserved", u)


if __name__ == "__main__":
    unittest.main()

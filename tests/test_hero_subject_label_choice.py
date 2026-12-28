"""Owner-approved visible label planner/choice controls.

No model, external assets, or render claim. The actual static compiler and
separate common evaluator must both pass the conditional display role.
"""
from copy import deepcopy
from hashlib import sha256
from html import escape
import unittest

from dmh import catalog, choice
from dmh.contract import ContractError, validate_recipe
from dmh.compiler import compile_page
from dmh.checks import static_check
from dmh.evaluation import semantic_check
from test_brand_label import fixture, recipe
from test_choice import brief
from test_evaluation import fixture as media_fixture


def response(card, overrides=None):
    value = {"choice_id": card["id"]}
    if overrides is not None:
        value["overrides"] = overrides
    return choice.canonical_bytes(value)


class HeroSubjectLabelChoiceTests(unittest.TestCase):
    def test_legacy_no_label_packet_and_no_metadata_inference(self):
        f = choice.freeze_plan(brief())
        self.assertEqual((f.plan_sha256, f.packet_sha256, f.identity_sha256), (
            "eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
            "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038",
            "5110796a83a2b674e3cd345c06f0b4775061862d471a4641e7bb0b3696e4cca8"))
        b, q = fixture(label=False)
        # A real subject metadata string is not a permission for visible copy.
        legacy = choice.freeze_plan(b, requirements=q)
        self.assertNotIn("subject_label", legacy.packet["response"])
        for c in legacy.plan["choices"]:
            self.assertNotIn("subject_label", c["recipe"]["hero"]["knobs"])
            layout = c["recipe"]["hero"]["layout"]
            self.assertNotIn("subject_label", legacy.packet["knob_domains"]["hero"][layout])
            with self.assertRaises(ContractError):
                choice.resolve_choice(b, legacy, response(c, {"hero": {"knobs": {
                    "subject_label": "show"}}}), requirements=q)

    def test_opt_in_default_show_no_extra_choices_or_changed_other_recipe_fields(self):
        for locale in ("en", "ko"):
            for ornament in (False, True):
                b, _ = fixture(locale)
                base, _ = fixture(locale, label=False)
                b["constraints"]["allow_ornament"] = ornament
                base["constraints"]["allow_ornament"] = ornament
                saved = deepcopy(b)
                f = choice.freeze_plan(b)
                ordinary = choice.freeze_plan(base)
                projected = deepcopy(f.plan)
                self.assertTrue(f.eligible_choice_ids)
                self.assertEqual(f.eligible_choice_ids, ordinary.eligible_choice_ids)
                for card in projected["choices"]:
                    self.assertEqual(card["recipe"]["hero"]["knobs"].pop("subject_label"), "show")
                self.assertEqual(projected, ordinary.plan)
                self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(f.packet)), f.plan_bytes)
                self.assertEqual(f.catalog_sha256, ordinary.catalog_sha256)
                self.assertIn("brief.copy.hero_subject_label", f.packet["response"])
                for c in f.plan["choices"]:
                    layout = c["recipe"]["hero"]["layout"]
                    self.assertEqual(f.packet["knob_domains"]["hero"][layout]["subject_label"],
                                     {"values": ["omit", "show"]})
                    self.assertEqual(choice.resolve_choice(b, f, response(c)), c["recipe"])
                    expected = deepcopy(c["recipe"])
                    expected["hero"]["knobs"]["subject_label"] = "omit"
                    value = choice.resolve_choice(b, f, response(c, {"hero": {"knobs": {
                        "subject_label": "omit"}}}))
                    self.assertEqual(value, expected)
                self.assertEqual(b, saved)
                self.assertEqual(validate_recipe(recipe(b), b)["hero"]["knobs"]["subject_label"], "omit")

    def test_only_enum_no_actor_literal_location_or_unapproved_fields(self):
        b, _ = fixture()
        f = choice.freeze_plan(b)
        card = f.plan["choices"][0]
        for edits in ({"knobs": {"subject_label": True}},
                      {"knobs": {"subject_label": "invented"}},
                      {"knobs": {"subject_label": {"text": "Another label"}}},
                      {"knobs": {"subject_label": "show", "subject_label_text": "another"}},
                      {"subject_label": "show"},
                      {"knobs": {"subject_label_location": "footer"}}):
            with self.subTest(edits=edits), self.assertRaises(ContractError):
                choice.resolve_choice(b, f, response(card, {"hero": edits}))
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, response(card, {"adjacent": {"knobs": {"subject_label": "show"}}}))
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, response(card, {"theme": {"subject_label": "show"}}))

    def test_requirement_bound_exact_label_and_stale_common_request_refused(self):
        b, q = fixture()
        f = choice.freeze_plan(b, requirements=q)
        self.assertTrue(f.eligible_choice_ids)
        valid = response(f.plan["choices"][0])
        r = choice.resolve_choice(b, f, valid, requirements=q)
        self.assertEqual(r["hero"]["knobs"]["subject_label"], "show")
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, valid)
        bad = deepcopy(q)
        bad["fixed_copy"].pop("hero_subject_label")
        with self.assertRaises(ContractError):
            catalog.plan(b, requirements=bad)
        changed = deepcopy(q)
        changed["fixed_copy"]["hero_subject_label"] = "Unapproved text"
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, valid, requirements=changed)
        altered = deepcopy(b)
        altered["copy"]["hero_subject_label"] = "Different approved text"
        with self.assertRaises(ContractError):
            choice.resolve_choice(altered, f, valid, requirements=q)

    def test_actual_show_and_omit_across_base_layouts_and_korean_pack(self):
        en, _, eq = media_fixture()
        en["copy"]["hero_subject_label"] = "Paper sample archive"
        en["assets"][0].update(width=1200, height=600)
        eq["fixed_copy"] = deepcopy(en["copy"])
        for b, req in ((en, eq), fixture("ko")):
            f = choice.freeze_plan(b, requirements=req)
            self.assertTrue(f.eligible_choice_ids)
            if b["locale"] == "en":
                self.assertEqual({c["recipe"]["hero"]["layout"] for c in f.plan["choices"]},
                                 {"axis_stack", "split", "intro_panorama"})
            for card in f.plan["choices"]:
                for mode in ("show", "omit"):
                    r = choice.resolve_choice(b, f, response(card, {"hero": {"knobs": {
                        "subject_label": mode}}}), requirements=req)
                    html = compile_page(b, r)
                    self.assertEqual(static_check(b, r, html)["static_status"], "pass")
                    common = semantic_check(b, html, req)
                    self.assertEqual(common["static_status"], "pass", common)
                    self.assertFalse(common["verified_delivery"])
                    # The selected optional literal is unique in these
                    # fixtures' rendered copy; subject metadata may contain
                    # it elsewhere (document title), so inspect hero only.
                    hero = html[html.index('<section id="dmh-hero"'):html.index('<section id="dmh-adjacent"')]
                    label = escape(b["copy"]["hero_subject_label"])
                    if mode == "show":
                        self.assertEqual(hero.count(label), 1)
                        self.assertLess(hero.index(label), hero.index("<h1"))
                    else:
                        self.assertNotIn(label, hero)


if __name__ == "__main__":
    unittest.main()

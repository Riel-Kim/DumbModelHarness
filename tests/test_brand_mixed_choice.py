"""Combined brand label, mixed mask and approved-palette lock controls.

Independent fictional fixture metadata. Canonical HTML/static checks only,
not actual rasters, rendering, font glyphs, model or aesthetic claims.
"""
from copy import deepcopy
from hashlib import sha256
import unittest

from dmh import catalog, choice
from dmh.contract import ContractError
from dmh.compiler import compile_page
from dmh.checks import static_check
from dmh.evaluation import semantic_check
from test_brand_label import fixture as brand_fixture
from test_choice import brief
from test_mixed_media_choice import mixed_fixture
from test_palette_choice import selection


def combined(locale):
    if locale == "en":
        b, _, q = mixed_fixture(True)
        b["copy"]["hero_subject_label"] = "Paper Materials Collective"
        q["fixed_copy"] = deepcopy(b["copy"])
        return b, q, ["fold", "loop"]
    b, q = brand_fixture("ko")
    b["constraints"]["allow_media"] = True
    b["assets"] = [
        {"id": name, "path": f"assets/{name}.webp", "alt": alt,
         "license": "Synthetic independent metadata", "width": 640, "height": 640,
         "focal_x": .5, "focal_y": .5}
        for name, alt in (("paper-front", "종이 앞면"), ("paper-back", "종이 뒷면"),
                          ("unused-page", "사용하지 않는 종이"))
    ]
    b["evidence"][0]["asset_id"] = "unused-page"
    b["evidence"].insert(0, {"id": "front", "title": "앞면의 모습",
                            "body": "가상의 종이 앞면입니다.", "label": "예시 02",
                            "asset_id": "paper-front"})
    b["evidence"].append({"id": "back", "title": "뒷면의 모습",
                          "body": "가상의 종이 뒷면입니다.", "label": "예시 03",
                          "asset_id": "paper-back"})
    q["media"]["evidence"] = [
        {"id": "front", "required": ["paper-front"], "optional": [], "max": 1},
        {"id": "one", "required": [], "optional": [], "max": 0},
        {"id": "back", "required": ["paper-back"], "optional": [], "max": 1},
    ]
    return b, q, ["front", "back"]


def raw(card, overrides=None):
    out = {"choice_id": card["id"]}
    if overrides is not None:
        out["overrides"] = overrides
    return choice.canonical_bytes(out)


class CombinedBrandMixedChoiceTests(unittest.TestCase):
    def test_legacy_no_label_and_preexisting_mixed_requirement_frame_exact(self):
        f = choice.freeze_plan(brief())
        self.assertEqual((f.plan_sha256, f.packet_sha256, f.identity_sha256), (
            "eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
            "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038",
            "5110796a83a2b674e3cd345c06f0b4775061862d471a4641e7bb0b3696e4cca8"))
        b, _, q = mixed_fixture(True)
        pre = choice.freeze_plan(b, requirements=q, palette_selection=selection(b))
        # Independently captured from the exact merged mixed+clarity branch
        # before adding the conditional brand packet/domain lines.
        self.assertEqual((pre.plan_sha256, pre.packet_sha256, pre.identity_sha256, pre.eligibility_sha256), (
            "5ead1d2bc6c0dfe19cde1585e43ace0a6c9c3109f442a57d95b6aa21d096357a",
            "dbf655896e26f11326b5362f9eaa47070ca39d4288e779682e96a995e2c69fb0",
            "ae3f53ffb912baf31afccba9d0819b07b978621cc4065bfa7504e3bcfaa2ead2",
            "3b6f428745cfa9fb47aa54bba4aa754b71b5d5605f7038fc373450f78cde29a6"))
        self.assertNotIn("subject_label", pre.packet["response"])

    def test_combined_label_mask_palette_roundtrip_and_exact_static_checks(self):
        for locale in ("en", "ko"):
            b, q, mask = combined(locale)
            sel = selection(b)
            before = deepcopy((b, q, sel))
            f = choice.freeze_plan(b, requirements=q, palette_selection=sel)
            self.assertTrue(f.eligible_choice_ids, f.plan)
            self.assertEqual(f.catalog_sha256, sha256(catalog.MIXED_CATALOG.read_bytes()).hexdigest())
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(f.packet)), f.plan_bytes)
            self.assertEqual(f.packet["theme_domains"]["palette_id"], sel["ids"])
            for phrase in ("Mixed image_evidence_ids are locked", "brief.copy.hero_subject_label",
                           "choices[].theme.palette_id is a read-only table reference"):
                self.assertIn(phrase, f.packet["response"])
            self.assertNotIn("image_evidence_ids", f.packet["knob_domains"]["adjacent"]["evidence_grid"])
            self.assertNotIn("feature_weight", f.packet["knob_domains"]["adjacent"]["evidence_grid"])
            for card in f.plan["choices"]:
                base = card["recipe"]
                self.assertEqual(base["hero"]["knobs"]["subject_label"], "show")
                self.assertEqual(base["adjacent"]["image_evidence_ids"], mask)
                self.assertEqual(base["adjacent"]["evidence_ids"], [e["id"] for e in b["evidence"]])
                layout = base["hero"]["layout"]
                self.assertEqual(f.packet["knob_domains"]["hero"][layout]["subject_label"],
                                 {"values": ["omit", "show"]})
                for mode in ("show", "omit"):
                    answer = raw(card, {"hero": {"knobs": {"subject_label": mode}},
                        "theme": {"palette_id": "art_dark"}})
                    r = choice.resolve_choice(b, f, answer, requirements=q)
                    expected = deepcopy(base)
                    expected["hero"]["knobs"]["subject_label"] = mode
                    expected["theme"]["palette"] = deepcopy(sel["palettes"]["art_dark"])
                    self.assertEqual(r, expected)
                    html = compile_page(b, r)
                    self.assertEqual(html.count('data-role="subject-label"'), int(mode == "show"))
                    self.assertEqual(static_check(b, r, html)["static_status"], "pass")
                    common = semantic_check(b, html, q)
                    self.assertEqual(common["static_status"], "pass", common)
                    self.assertFalse(common["verified_delivery"])
                    self.assertNotIn("assets/unused-card.webp", html)
                    self.assertNotIn("assets/unused-page.webp", html)
                    if locale == "ko":
                        self.assertEqual(r["theme"]["font_pair"], "ko_wanted_variable")
            self.assertEqual((b, q, sel), before)

    def test_combined_unapproved_changes_still_refused_independently(self):
        b, q, _ = combined("en")
        sel = selection(b)
        f = choice.freeze_plan(b, requirements=q, palette_selection=sel)
        c = f.plan["choices"][0]
        bad = (
            {"hero": {"knobs": {"subject_label": "Different text"}}},
            {"hero": {"knobs": {"subject_label": "show", "subject_label_text": "New claim"}}},
            {"adjacent": {"image_evidence_ids": ["notes"]}},
            {"adjacent": {"knobs": {"image_evidence_ids": ["notes"]}}},
            {"theme": {"palette_id": "unapproved"}},
            {"theme": {"palette": {"accent": "#26583f"}}},
        )
        for edits in bad:
            with self.subTest(edits=edits), self.assertRaises(ContractError):
                choice.resolve_choice(b, f, raw(c, edits), requirements=q)
        stale = deepcopy(q)
        stale["fixed_copy"]["hero_subject_label"] = "Different literal"
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, raw(c), requirements=stale)
        stale = deepcopy(q)
        stale["media"]["evidence"][1] = {"id": "notes", "required": ["unused-card"],
                                      "optional": [], "max": 1}
        with self.assertRaises(ContractError):
            choice.resolve_choice(b, f, raw(c), requirements=stale)


if __name__ == "__main__":
    unittest.main()

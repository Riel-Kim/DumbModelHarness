"""Atomic, explicitly base-pinned intro gallery rail profile.

Synthetic metadata only; static compilation is not actual render/craft or
source-custody proof. The paired formula must not broaden ordinary choices.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from dmh import catalog, choice
from dmh.contract import ContractError, gallery_rail_brief_eligible, validate_brief, validate_recipe
from dmh.compiler import compile_page
from dmh.checks import static_check
from dmh.evaluation import semantic_check
from test_brand_label import fixture as label_fixture, recipe as base_recipe
from test_choice import brief
from test_mixed_media_choice import mixed_fixture
from test_palette_choice import selection


LAYOUT = "intro_gallery_rail"


def rail_fixture(locale="en"):
    b, q = label_fixture(locale, label=False)
    b["constraints"].update(allow_media=True, allow_ornament=False,
                            font_pack="en_fraunces_dm" if locale == "en" else "ko_wanted_variable")
    ids = ["front", "wide", "square"]
    sizes = [(90, 100), (178, 100), (100, 100)]
    titles = ["Front surface", "Broad view", "Square sample"] if locale == "en" else ["앞면 모습", "넓은 모습", "정사각 예시"]
    bodies = ["First original study.", "Second original study.", "Third original study."] if locale == "en" else ["첫 가상 예시입니다.", "둘째 가상 예시입니다.", "셋째 가상 예시입니다."]
    b["assets"] = [
        {"id": aid, "path": f"assets/{aid}.webp", "alt": title,
         "license": "Synthetic independent development metadata", "width": w, "height": h,
         "focal_x": .5, "focal_y": .5}
        for aid, title, (w, h) in zip(ids, titles, sizes)
    ]
    b["evidence"] = [{"id": aid, "title": title, "body": body, "label": "", "asset_id": aid}
                     for aid, title, body in zip(ids, titles, bodies)]
    q["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                      shared_static_profile="static-local-raster-font-r1",
                      font_pack=b["constraints"]["font_pack"])
    q["media"]["evidence"] = [{"id": aid, "required": [aid], "optional": [], "max": 1} for aid in ids]
    r = base_recipe(b)
    r["hero"].update(layout=LAYOUT, variant="text", media_id=None, knobs={"rail_ratio": .34})
    r["adjacent"].update(layout=LAYOUT, variant="image", evidence_ids=ids, knobs={})
    r["theme"].update(density="calm", font_pair=b["constraints"]["font_pack"])
    r["treatments"] = [{"id": "editorial_type", "target": "hero", "knobs": {}},
                       {"id": "subject_slot", "target": "adjacent", "knobs": {}}]
    return b, r, q


def rail_cards(plan):
    return [c for c in plan["choices"] if c["recipe"]["hero"]["layout"] == LAYOUT]


def raw(card, edits=None):
    value = {"choice_id": card["id"]}
    if edits is not None:
        value["overrides"] = edits
    return choice.canonical_bytes(value)


class GalleryRailContractTests(unittest.TestCase):
    def test_exact_paired_fixed_shape_and_boundary_aspects(self):
        for locale in ("en", "ko"):
            b, r, q = rail_fixture(locale)
            saved = deepcopy((b, r, q))
            self.assertTrue(gallery_rail_brief_eligible(validate_brief(b)))
            self.assertTrue(catalog.gallery_rail_requirements_eligible(validate_brief(b), q))
            norm = validate_recipe(r, b)
            self.assertEqual(norm["hero"]["knobs"], {"rail_ratio": .34})
            self.assertEqual(norm["adjacent"]["knobs"], {})
            self.assertEqual(norm, validate_recipe(norm, b))
            self.assertEqual((b, r, q), saved)

    def test_half_pair_variant_nonfixed_knobs_theme_and_treatments_refused(self):
        b, r, _ = rail_fixture()
        bad = []
        for region, layout, variant, knobs in (
            ("hero", "axis_stack", "text", {}),
            ("adjacent", "evidence_grid", "image", {}),
            ("hero", LAYOUT, "facts", {"rail_ratio": .34}),
            ("adjacent", LAYOUT, "text", {}),
        ):
            other = deepcopy(r);other[region].update(layout=layout, variant=variant, knobs=knobs);bad.append(other)
        for value in (.33, .340001, True, float("nan"), float("inf"), "0.34"):
            other = deepcopy(r);other["hero"]["knobs"]["rail_ratio"] = value;bad.append(other)
        for key,value in (("content_align","center"), ("subject_label","show")):
            other = deepcopy(r);other["hero"]["knobs"][key] = value;bad.append(other)
        other = deepcopy(r);other["adjacent"]["knobs"]["columns"] = 3;bad.append(other)
        other = deepcopy(r);other["adjacent"]["image_evidence_ids"] = ["front"];bad.append(other)
        other = deepcopy(r);other["theme"]["density"] = "compact";bad.append(other)
        other = deepcopy(r);other["theme"]["font_pair"] = "system_sans";bad.append(other)
        other = deepcopy(r);other["treatments"].reverse();bad.append(other)
        other = deepcopy(r);other["treatments"].pop();bad.append(other)
        other = deepcopy(r);other["treatments"].append({"id":"quiet_seam","target":"adjacent","knobs":{}});bad.append(other)
        other = deepcopy(r);other["adjacent"]["evidence_ids"].reverse();bad.append(other)
        for other in bad:
            with self.subTest(other=other), self.assertRaises(ContractError):
                validate_recipe(other, b)

    def test_missing_or_unapproved_owner_profile_fields_refuse(self):
        b, r, _ = rail_fixture()
        bad = []
        for name, change in (
            ("low aspect", lambda x: x["assets"][0].update(width=89)),
            ("high aspect", lambda x: x["assets"][1].update(width=179)),
            ("duplicate asset", lambda x: x["evidence"][1].update(asset_id="front")),
            ("missing asset", lambda x: x["evidence"][1].update(asset_id=None)),
            ("blank alt", lambda x: x["assets"][0].update(alt="")),
            ("ornament true", lambda x: x["constraints"].update(allow_ornament=True)),
            ("ornament absent", lambda x: x["constraints"].pop("allow_ornament")),
            ("no font", lambda x: x["constraints"].pop("font_pack")),
            ("label", lambda x: x["copy"].update(hero_subject_label="Paper forms")),
            ("no lead", lambda x: x["copy"].update(lead="")),
            ("no adjacent lead", lambda x: x["copy"].update(adjacent_lead="")),
            ("wrong CTA", lambda x: x["actions"][0].update(href="#dmh-hero")),
            ("two records", lambda x: x["evidence"].pop()),
        ):
            other=deepcopy(b);change(other)
            with self.subTest(name=name), self.assertRaises(ContractError):
                validate_recipe(r, other)

    def test_common_exact_role_gate_and_no_automatic_gallery_profile(self):
        b, _, q = rail_fixture()
        self.assertEqual(catalog.catalog_source(b, q), catalog.DEFAULT_CATALOG)
        self.assertEqual(catalog.catalog_source(b, q, catalog.GALLERY_CATALOG), catalog.GALLERY_CATALOG)
        normal = catalog.plan(b, requirements=q)
        self.assertFalse(rail_cards(normal))
        for change in (
            lambda x: x["media"]["hero"].update(optional=["front"], max=1),
            lambda x: x["media"]["evidence"][1].update(required=[], optional=["wide"]),
            lambda x: x["copy"]["optional_ui_labels"].append("Optional note"),
            lambda x: x["copy"]["hero_fact_excerpt_ids"].append("front"),
        ):
            altered=deepcopy(q);change(altered)
            self.assertFalse(catalog.gallery_rail_requirements_eligible(b, altered))
        self.assertFalse(catalog.gallery_rail_requirements_eligible(b, q, "front"))
        self.assertFalse(catalog.gallery_rail_requirements_eligible(b, None))


class GalleryRailChoiceTests(unittest.TestCase):
    def test_exact_extension_and_legacy_no_opt_profile_pins(self):
        base = catalog.load_catalog()
        ext = catalog.load_catalog(catalog.GALLERY_CATALOG)
        for region in ("hero", "adjacent"):
            self.assertEqual(ext["regions"][region][:-1], base["regions"][region])
            self.assertEqual(ext["regions"][region][-1]["layout"], LAYOUT)
        self.assertEqual(ext["regions"]["hero"][-1]["params"]["rail_ratio"],
                         {"unit": "ratio", "min": .34, "max": .34, "default": .34})
        self.assertEqual(ext["regions"]["adjacent"][-1]["params"], {})
        f = choice.freeze_plan(brief())
        self.assertEqual(f.packet_sha256, "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038")
        b, _, q = mixed_fixture(True)
        mixed = choice.freeze_plan(b, requirements=q, palette_selection=selection(b))
        self.assertEqual(mixed.identity_sha256, "ae3f53ffb912baf31afccba9d0819b07b978621cc4065bfa7504e3bcfaa2ead2")
        b, _, q = rail_fixture()
        with self.assertRaisesRegex(ContractError, "requires explicit common requirements"):
            choice.freeze_plan(b, catalog_path=catalog.GALLERY_CATALOG)
        original = catalog._read_document
        def tamper(path):
            raw, data = original(path)
            if path == catalog.GALLERY_CATALOG:
                data["base_sha256"] = "0" * 64
            return raw, data
        with patch.object(catalog, "_read_document", side_effect=tamper), self.assertRaisesRegex(ContractError, "base digest"):
            catalog.load_catalog(catalog.GALLERY_CATALOG)

    def test_one_reserved_pair_failure_does_not_create_half_or_unqualified_choice(self):
        b, _, q = rail_fixture()
        # Explicit simulated rejection of new topology; actual ordinary
        # static compilation/checks continue unchanged. No rail pass claim.
        original = catalog.prequalify_recipe
        seen = []
        def rejected(brief, recipe, requirements, **kwargs):
            if recipe["hero"]["layout"] == LAYOUT:
                seen.append(recipe)
                return "production_rejected"
            return original(brief, recipe, requirements, **kwargs)
        with patch.object(catalog, "prequalify_recipe", side_effect=rejected):
            p = catalog.plan(b, requirements=q, catalog_path=catalog.GALLERY_CATALOG)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["adjacent"]["layout"], LAYOUT)
        self.assertFalse(rail_cards(p))
        self.assertTrue(p["choices"])
        self.assertIn("GALLERY_RAIL_STATIC_REJECTED", {r["tag"] for r in p["reasons"]})
        self.assertEqual(p["prequalification"]["rejected"]["production_rejected"], 1)
        optional = deepcopy(q)
        optional["media"]["evidence"][1].update(required=[], optional=["wide"])
        ordinary = catalog.plan(b, requirements=optional, catalog_path=catalog.GALLERY_CATALOG)
        self.assertFalse(rail_cards(ordinary))
        self.assertIn("GALLERY_RAIL_INCOMPATIBLE", {r["tag"] for r in ordinary["reasons"]})

    def test_actual_eligible_pair_plus_ordinary_roundtrip_fixed_domains_and_theme_lock(self):
        for locale in ("en", "ko"):
            b, _, q = rail_fixture(locale)
            sel = selection(b)
            f = choice.freeze_plan(b, requirements=q, catalog_path=catalog.GALLERY_CATALOG,
                                   palette_selection=sel)
            self.assertEqual(f.catalog_sha256, sha256(catalog.GALLERY_CATALOG.read_bytes()).hexdigest())
            self.assertGreaterEqual(len(f.eligible_choice_ids), 2)
            self.assertLessEqual(len(f.eligible_choice_ids), 5)
            cards = rail_cards(f.plan)
            self.assertEqual(len(cards), 1)
            c = cards[0]
            self.assertEqual(c["id"], "p1")
            self.assertEqual(c["recipe"]["adjacent"]["layout"], LAYOUT)
            self.assertEqual(f.packet["knob_domains"]["hero"][LAYOUT], {})
            self.assertEqual(f.packet["knob_domains"]["adjacent"][LAYOUT], {})
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(f.packet)), f.plan_bytes)
            admitted = choice.resolve_choice(b, f, raw(c), requirements=q)
            self.assertEqual(admitted, c["recipe"])
            html = compile_page(b, admitted)
            self.assertEqual(static_check(b, admitted, html)["static_status"], "pass")
            common = semantic_check(b, html, q)
            self.assertEqual(common["static_status"], "pass", common)
            self.assertFalse(common["verified_delivery"])
            for edits in ({"hero": {"knobs": {"rail_ratio": .34}}},
                          {"adjacent": {"knobs": {"columns": 3}}},
                          {"theme": {"palette_id": "art_dark"}},
                          {"theme": {"density": "regular"}},
                          {"theme": {"font_pair": "system_sans"}}):
                with self.assertRaises(ContractError):
                    choice.resolve_choice(b, f, raw(c, edits), requirements=q)
            with self.assertRaises(ContractError):
                choice.resolve_choice(b, f, raw(c))
            ordinary = next(card for card in f.plan["choices"] if card["id"] != c["id"])
            changed = choice.resolve_choice(b, f, raw(ordinary, {"theme": {"palette_id": "art_dark"}}),
                                            requirements=q)
            self.assertEqual(changed["theme"]["palette"], sel["palettes"]["art_dark"])


if __name__ == "__main__":
    unittest.main()

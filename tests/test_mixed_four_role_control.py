"""Four distinct owner media roles in one independent development task."""
from copy import deepcopy
import unittest

from dmh import catalog, choice, repair_local
from dmh.checks import static_check
from dmh.compiler import compile_page
from dmh.contract import validate_recipe
from dmh.evaluation import semantic_check
from test_evaluation import fixture, ordinary, img


class MixedFourRoleControlTests(unittest.TestCase):
    def test_required_null_forbidden_optional_are_distinct_in_one_roster(self):
        b, _, q = fixture()
        b["id"] = q["brief_id"] = "foldwork-four-role-dev"
        b["evidence"].insert(1, {"id": "material", "title": "Material note",
            "label": "Studio note", "body": "These examples use paper only.",
            "asset_id": None})
        b["evidence"].append({"id": "option", "title": "Reading note",
            "label": "Optional view", "body": "A note accompanies the illustrations.",
            "asset_id": "option-art"})
        a = deepcopy(b["assets"][0])
        a.update(id="option-art", path="assets/option-art.webp",
                 alt="Optional original paper detail")
        b["assets"].append(a)
        q["media"]["evidence"] = [
            {"id": "fold", "required": ["fan"], "optional": [], "max": 1},
            {"id": "material", "required": [], "optional": [], "max": 0},
            {"id": "loop", "required": [], "optional": [], "max": 0},
            {"id": "option", "required": [], "optional": ["option-art"], "max": 1},
        ]
        before = deepcopy((b, q))
        frozen = choice.freeze_plan(b, requirements=q, whole_hero_asset_id="hero")
        self.assertEqual(catalog.catalog_source(b, q), catalog.MIXED_CATALOG)
        self.assertEqual(frozen.catalog_sha256, repair_local._catalog_hash(b, q))
        self.assertEqual(catalog.mixed_image_evidence_ids(b, q), ("fold",))
        self.assertTrue(frozen.plan["choices"])
        for card in frozen.plan["choices"]:
            with self.subTest(choice=card["id"]):
                resolved = choice.resolve_choice(
                    b, frozen, choice.canonical_bytes({"choice_id": card["id"]}),
                    requirements=q, whole_hero_asset_id="hero")
                self.assertEqual(resolved, card["recipe"])
                self.assertEqual(resolved["adjacent"]["image_evidence_ids"], ["fold"])
                self.assertEqual(resolved["adjacent"]["evidence_ids"],
                                 ["fold", "material", "loop", "option"])
                html = compile_page(b, resolved)
                self.assertNotIn("assets/loop.webp", html)
                self.assertNotIn("assets/option-art.webp", html)
                self.assertEqual(static_check(b, resolved, html)["static_status"], "pass")
                self.assertEqual(semantic_check(b, html, q)["static_status"], "pass")

        direct = ordinary(b, order=(0, 1, 2, 3)).replace(img(b, "loop"), "").replace(
            img(b, "option-art"), "")
        self.assertEqual(semantic_check(b, direct, q)["static_status"], "pass")
        for role, label in (("fold", "Sample one"), ("material", "Studio note"),
                            ("loop", "Sample two"), ("option", "Optional view")):
            with self.subTest(missing_label=role):
                result = semantic_check(b, direct.replace(label, "", 1), q)
                self.assertEqual(result["static_status"], "fail")
                self.assertTrue(any(x["role"] == role and x["code"] == "evidence_text"
                                    for x in result["hard_errors"]))

        recipe = frozen.plan["choices"][0]["recipe"]
        # Optional art truly is permitted owner semantics; the narrower
        # automatically offered mixed formula deliberately omits it.
        optional = deepcopy(recipe)
        optional["adjacent"]["image_evidence_ids"] = ["fold", "option"]
        optional = validate_recipe(optional, b)
        self.assertEqual(semantic_check(b, compile_page(b, optional), q)["static_status"], "pass")
        self.assertEqual(catalog.prequalify_recipe(
            b, optional, q, whole_hero_asset_id="hero"), "common_rejected")
        for mask in (["fold", "loop"], ["loop"]):
            with self.subTest(forbidden_mask=mask):
                bad = deepcopy(recipe)
                bad["adjacent"]["image_evidence_ids"] = mask
                bad = validate_recipe(bad, b)
                self.assertEqual(semantic_check(b, compile_page(b, bad), q)["static_status"], "fail")
                self.assertEqual(catalog.prequalify_recipe(
                    b, bad, q, whole_hero_asset_id="hero"), "common_rejected")
        # With no mandatory adjacent image, the existing base profile remains
        # appropriate; optional art does not trigger an extension.
        no_required = deepcopy(q)
        no_required["media"]["evidence"][0] = {
            "id": "fold", "required": [], "optional": ["fan"], "max": 1}
        self.assertEqual(catalog.catalog_source(b, no_required), catalog.DEFAULT_CATALOG)
        base = catalog.plan(b, requirements=no_required)
        self.assertTrue(base["choices"])
        self.assertTrue(all(c["recipe"]["adjacent"]["variant"] != "mixed"
                            for c in base["choices"]))
        self.assertEqual((b, q), before)


if __name__ == "__main__":
    unittest.main()

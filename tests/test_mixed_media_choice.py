"""Explicit mixed evidence mask, selected catalog and frozen choice controls.

Synthetic independent development metadata only. Actual compiler/static
checks run on inert canonical HTML; no model, file pixels, or render claims.
"""
from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from dmh import catalog
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.compiler import compile_page
from dmh.contract import ContractError, validate_recipe
from dmh.checks import static_check
from dmh.evaluation import semantic_check
from test_evaluation import fixture
from test_choice import brief


def mixed_fixture(attached_text=False):
    b, r, q = fixture()
    text = {"id": "notes", "title": "Material notes", "body": "Read the prepared material description.",
            "label": "Reading record", "asset_id": None}
    if attached_text:
        unused = deepcopy(b["assets"][0])
        unused.update(id="unused-card", path="assets/unused-card.webp", alt="Unused reference card")
        b["assets"].append(unused)
        text["asset_id"] = "unused-card"
    b["evidence"].insert(1, text)
    q["media"]["evidence"].insert(1, {"id": "notes", "required": [], "optional": [], "max": 0})
    r["adjacent"].update(variant="mixed", evidence_ids=["fold", "notes", "loop"],
                         image_evidence_ids=["fold", "loop"])
    r["adjacent"]["knobs"] = {"columns": 3, "gap_px": 20, "feature_weight": 1}
    return b, r, q


class MixedContractTests(unittest.TestCase):
    def test_mask_is_explicit_ordered_proper_and_normalization_is_idempotent(self):
        for attached in (False, True):
            b, r, _ = mixed_fixture(attached)
            saved = deepcopy((b, r))
            normalized = validate_recipe(r, b)
            self.assertEqual(normalized["adjacent"]["image_evidence_ids"], ["fold", "loop"])
            self.assertEqual(normalized["adjacent"]["evidence_ids"], ["fold", "notes", "loop"])
            self.assertEqual(normalized, validate_recipe(normalized, b))
            self.assertEqual((b, r), saved)
            bad_masks = ([], ["fold", "notes", "loop"], ["loop", "fold"], ["fold", "fold"],
                         ["absent"], ["fold", True], "fold")
            if not attached:
                bad_masks += (["notes"],)
            for mask in bad_masks:
                bad = deepcopy(r)
                bad["adjacent"]["image_evidence_ids"] = mask
                with self.subTest(mask=mask), self.assertRaises(ContractError):
                    validate_recipe(bad, b)
            bad = deepcopy(r)
            bad["adjacent"].pop("image_evidence_ids")
            with self.assertRaises(ContractError):
                validate_recipe(bad, b)

    def test_mixed_only_equal_grid_distinct_declared_meaningful_assets_and_permission(self):
        b, r, _ = mixed_fixture()
        for layout in ("ruled_ledger", "split"):
            bad = deepcopy(r)
            bad["adjacent"]["layout"] = layout
            bad["adjacent"]["knobs"] = {}
            with self.assertRaises(ContractError):
                validate_recipe(bad, b)
        for variant in ("image", "text", "facts"):
            bad = deepcopy(r)
            bad["adjacent"]["variant"] = variant
            with self.assertRaises(ContractError):
                validate_recipe(bad, b)
        bad = deepcopy(r)
        bad["adjacent"]["knobs"]["feature_weight"] = 1.5
        with self.assertRaises(ContractError):
            validate_recipe(bad, b)
        for invalid in ("alt", "duplicate", "allow"):
            bb = deepcopy(b)
            if invalid == "alt":
                next(a for a in bb["assets"] if a["id"] == "fan")["alt"] = ""
            elif invalid == "duplicate":
                bb["evidence"][-1]["asset_id"] = "fan"
            else:
                bb["constraints"]["allow_media"] = False
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                validate_recipe(r, bb)
        subject = deepcopy(r)
        subject["treatments"] = [{"id": "subject_slot", "target": "adjacent", "knobs": {}}]
        self.assertEqual(validate_recipe(subject, b)["treatments"], subject["treatments"])


class MixedPlannerChoiceTests(unittest.TestCase):
    def assertExactCommon(self, b, q, p):
        self.assertEqual(p["status"], "ready", p)
        self.assertTrue(p["choices"])
        for c in p["choices"]:
            recipe = c["recipe"]
            self.assertEqual(recipe["adjacent"]["variant"], "mixed")
            self.assertEqual(recipe["adjacent"]["image_evidence_ids"], ["fold", "loop"])
            html = compile_page(b, recipe)
            self.assertEqual(static_check(b, recipe, html)["static_status"], "pass")
            check = semantic_check(b, html, q)
            self.assertEqual(check["static_status"], "pass", check)
            self.assertFalse(check["verified_delivery"])
            self.assertNotIn("assets/unused-card.webp", html)

    def test_selected_extension_and_no_opt_profile_identity(self):
        b, _, q = mixed_fixture(True)
        self.assertEqual(catalog.catalog_source(b), catalog.DEFAULT_CATALOG)
        self.assertEqual(catalog.catalog_source(b, q), catalog.MIXED_CATALOG)
        self.assertEqual(catalog.catalog_source(b, q, catalog.DEFAULT_CATALOG), catalog.DEFAULT_CATALOG)
        self.assertEqual(sha256(catalog.DEFAULT_CATALOG.read_bytes()).hexdigest(),
                         "2b52881bdd44344873bff05c11c1abdad85a2e659bb8a3baeff09cf30ed809d6")
        base, added = catalog.load_catalog(), catalog.load_catalog(catalog.MIXED_CATALOG)
        expected = deepcopy(base)
        next(r for r in expected["regions"]["adjacent"] if r["layout"] == "evidence_grid")["variants"].append("mixed")
        self.assertEqual(added, expected)
        self.assertEqual(freeze_plan(brief()).packet_sha256,
                         "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038")
        legacy = freeze_plan(b)
        self.assertEqual(legacy.catalog_sha256, sha256(catalog.DEFAULT_CATALOG.read_bytes()).hexdigest())
        self.assertTrue(all(c["recipe"]["adjacent"]["variant"] != "mixed" for c in legacy.plan["choices"]))
        original = catalog._read_document
        def tamper(path):
            raw, data = original(path)
            if path == catalog.MIXED_CATALOG:
                data["base_sha256"] = "0" * 64
            return raw, data
        with patch.object(catalog, "_read_document", side_effect=tamper), self.assertRaisesRegex(ContractError, "base digest"):
            catalog.load_catalog(catalog.MIXED_CATALOG)

    def test_exact_required_image_subset_for_actual_common_gate_and_forbidden_attached_source(self):
        for attached in (False, True):
            b, _, q = mixed_fixture(attached)
            saved = deepcopy((b, q))
            preview = catalog.plan(b, requirements=q)
            self.assertExactCommon(b, q, preview)
            self.assertGreaterEqual(len(preview["choices"]), 2)
            self.assertEqual(preview["prequalification"]["rejected"], {})
            self.assertEqual((b, q), saved)

    def test_compact_packet_locked_mask_resolve_requires_exact_context(self):
        b, _, q = mixed_fixture(True)
        frozen = freeze_plan(b, requirements=q)
        self.assertExactCommon(b, q, frozen.plan)
        self.assertEqual(frozen.catalog_sha256, sha256(catalog.MIXED_CATALOG.read_bytes()).hexdigest())
        self.assertEqual(canonical_bytes(expand_packet_plan(frozen.packet)), frozen.plan_bytes)
        self.assertIn("Mixed image_evidence_ids are locked", frozen.packet["response"])
        self.assertNotIn("image_evidence_ids", frozen.packet["knob_domains"]["adjacent"]["evidence_grid"])
        self.assertNotIn("feature_weight", frozen.packet["knob_domains"]["adjacent"]["evidence_grid"])
        card = frozen.plan["choices"][0]
        valid = canonical_bytes({"choice_id": card["id"], "overrides": {"adjacent": {"knobs": {"columns": 2}}}})
        resolved = resolve_choice(b, frozen, valid, requirements=q)
        self.assertEqual(resolved["adjacent"]["image_evidence_ids"], ["fold", "loop"])
        self.assertEqual(resolved["adjacent"]["knobs"]["columns"], 2)
        for edits in ({"image_evidence_ids": ["notes"]}, {"variant": "image"},
                      {"knobs": {"image_evidence_ids": ["notes"]}},
                      {"knobs": {"feature_weight": 1.7}}):
            raw = canonical_bytes({"choice_id": card["id"], "overrides": {"adjacent": edits}})
            with self.assertRaises(ContractError):
                resolve_choice(b, frozen, raw, requirements=q)
        with self.assertRaises(ContractError):
            resolve_choice(b, frozen, valid)
        changed = deepcopy(q)
        changed["media"]["evidence"][1] = {"id": "notes", "required": ["unused-card"], "optional": [], "max": 1}
        with self.assertRaises(ContractError):
            resolve_choice(b, frozen, valid, requirements=changed)
        manual = deepcopy(card["recipe"])
        manual["adjacent"]["image_evidence_ids"] = ["fold", "notes"]
        self.assertEqual(catalog.prequalify_recipe(b, validate_recipe(manual, b), q), "common_rejected")

    def test_no_optional_only_mask_or_silent_missing_required_media_fallback(self):
        b, _, q = mixed_fixture(True)
        optional = deepcopy(q)
        for role in optional["media"]["evidence"]:
            role["required"], role["optional"] = [], role["required"]
        self.assertEqual(catalog.catalog_source(b, optional), catalog.DEFAULT_CATALOG)
        p = catalog.plan(b, requirements=optional)
        self.assertTrue(p["choices"])
        self.assertTrue(all(c["recipe"]["adjacent"]["variant"] != "mixed" for c in p["choices"]))
        # Missing mandatory alt cannot be turned into a text substitute.
        missing = deepcopy(b)
        next(a for a in missing["assets"] if a["id"] == "fan")["alt"] = ""
        self.assertEqual(catalog.catalog_source(missing, q), catalog.DEFAULT_CATALOG)
        p = catalog.plan(missing, requirements=q)
        self.assertEqual((p["status"], p["choices"]), ("unsupported", []))


if __name__ == "__main__":
    unittest.main()

from copy import deepcopy
import hashlib
import json
import unittest
from unittest.mock import patch

from dmh import catalog
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.compiler import compile_page
from dmh.checks import static_check
from dmh.contract import ContractError
from dmh.evaluation import semantic_check
from test_evaluation import fixture
from test_palette_choice import selection
from test_font_ko_contract_choice import _korean


def required_all(brief):
    from dmh.evaluation import _SCOPE, _FONT_SCOPE, _COPY_POLICY
    pack = brief["constraints"].get("font_pack")
    scope = dict(_SCOPE if pack is None else {**_FONT_SCOPE, "font_pack": pack})
    first = next((a["id"] for a in brief["assets"] if a["id"] not in
                  {x["asset_id"] for x in brief["evidence"]}), None)
    return {
        "schema": "dmh.task-requirements.v1", "brief_id": brief["id"],
        "scope": scope, "fixed_copy": deepcopy(brief["copy"]),
        "copy": {**_COPY_POLICY, "hero_fact_excerpt_ids": [], "optional_ui_labels": []},
        "media": {
            "hero": {"required": [first] if first else [], "optional": [],
                     "max": int(first is not None)},
            "evidence": [{"id": e["id"], "required": [e["asset_id"]] if e["asset_id"] else [],
                          "optional": [], "max": int(e["asset_id"] is not None)}
                         for e in brief["evidence"]],
        },
    }


class RequirementsAwarePlanningTests(unittest.TestCase):
    def assertAllStatic(self, brief, req, choices):
        self.assertTrue(choices)
        for choice in choices:
            recipe = choice["recipe"]
            html = compile_page(brief, recipe)
            self.assertEqual(static_check(brief, recipe, html)["static_status"], "pass")
            result = semantic_check(brief, html, req)
            self.assertEqual(result["static_status"], "pass", result)
            self.assertFalse(result["verified_delivery"])

    def test_real_prequalification_before_cap_increases_media_eligible_choices(self):
        b, _, req = fixture()
        b["assets"][0]["width"] = 1200
        b["assets"][0]["height"] = 600
        before_b, before_req = deepcopy(b), deepcopy(req)
        legacy = catalog.plan(b)
        pre = catalog.plan(b, requirements=req)
        self.assertEqual(pre["status"], "ready")
        self.assertGreaterEqual(len(pre["choices"]), 3)
        self.assertEqual({x["recipe"]["hero"]["layout"] for x in pre["choices"]},
                         {"split", "axis_stack", "intro_panorama"})
        self.assertTrue(all(x["recipe"]["adjacent"]["variant"] == "image" for x in pre["choices"]))
        self.assertEqual(pre["prequalification"]["basis"],
                         "compiled_production_and_common_static_only")
        self.assertEqual(pre["prequalification"]["actual_framing"], "UNOBSERVED")
        self.assertEqual(pre["prequalification"]["rendered"], "UNOBSERVED")
        self.assertFalse("requirements_sha256" in legacy)
        self.assertEqual(legacy, catalog.plan(b, requirements=None, whole_hero_asset_id=None))
        self.assertEqual(pre["requirements_sha256"], hashlib.sha256(canonical_bytes(req)).hexdigest())
        self.assertEqual((b, req), (before_b, before_req))
        self.assertAllStatic(b, req, pre["choices"])

    def test_exact_nonfirst_required_asset_and_no_wide_substitution(self):
        b, _, req = fixture()
        b["assets"][0].update(width=1200, height=600)
        manual = {"id": "second-hero", "path": "assets/second-hero.webp", "alt": "Approved other image",
                  "license": "Synthetic metadata", "width": 640, "height": 640,
                  "focal_x": .5, "focal_y": .5}
        b["assets"].append(manual)
        req["media"]["hero"] = {"required": ["second-hero"], "optional": ["hero"], "max": 1}
        p = catalog.plan(b, requirements=req)
        self.assertAllStatic(b, req, p["choices"])
        self.assertTrue(all(c["recipe"]["hero"]["media_id"] == "second-hero" for c in p["choices"]))
        self.assertNotIn("intro_panorama", [c["recipe"]["hero"]["layout"] for c in p["choices"]])

    def test_optional_media_roles_and_forbidden_media_exact_mixed(self):
        b, _, req = fixture()
        req["media"]["hero"] = {"required": [], "optional": [], "max": 0}
        req["media"]["evidence"][1] = {"id": "loop", "required": [], "optional": [], "max": 0}
        p = catalog.plan(b, requirements=req)
        self.assertAllStatic(b, req, p["choices"])
        self.assertTrue(all(c["recipe"]["hero"]["media_id"] is None
                            and c["recipe"]["adjacent"]["variant"] == "mixed"
                            and c["recipe"]["adjacent"]["image_evidence_ids"] == ["fold"]
                            for c in p["choices"]))
        self.assertIn("EXPLICIT_MIXED_MEDIA", {r["tag"] for r in p["reasons"]})
        # Optional-only image permission isn't authority to automatically
        # switch the ordinary planner to a mixed composition.
        req["media"]["evidence"][0] = {"id": "fold", "required": [], "optional": ["fan"], "max": 1}
        p = catalog.plan(b, requirements=req)
        self.assertAllStatic(b, req, p["choices"])
        self.assertTrue(all(c["recipe"]["hero"]["media_id"] is None
                            and c["recipe"]["adjacent"]["variant"] not in {"image", "mixed"}
                            for c in p["choices"]))
        self.assertTrue(all(c["recipe"]["hero"]["variant"] != "facts" for c in p["choices"]))

    def test_static_rejections_and_unknown_do_not_consume_roster_slots(self):
        b, _, req = fixture()
        req["media"]["hero"] = {"required": [], "optional": ["hero"], "max": 1}
        for role in req["media"]["evidence"]:
            role["optional"], role["required"] = role["required"], []
        available = catalog.plan(b, requirements=req)["choices"]
        self.assertEqual(len(available), 5)
        from dmh.evaluation import semantic_check as original
        seen = []
        def controlled(*args, **kwargs):
            seen.append(1)
            if len(seen) <= 2:
                return {"static_status": "UNKNOWN"}
            return original(*args, **kwargs)
        with patch("dmh.evaluation.semantic_check", side_effect=controlled):
            p = catalog.plan(b, requirements=req)
        self.assertEqual(len(p["choices"]), 5)
        self.assertGreaterEqual(p["prequalification"]["trials"], 7)
        self.assertEqual(p["prequalification"]["rejected"]["common_unknown"], 2)
        self.assertAllStatic(b, req, p["choices"])

    def test_bounds_fail_closed_without_unqualified_fallback(self):
        b, _, req = fixture()
        with patch.object(catalog, "MAX_REQUIREMENT_TRIALS", 1), patch(
                "dmh.checks.static_check", return_value={"static_status": "fail"}):
            p = catalog.plan(b, requirements=req)
        self.assertEqual(p["status"], "unsupported")
        self.assertEqual(p["choices"], [])
        self.assertEqual(p["prequalification"]["trials"], 1)
        self.assertEqual(p["prequalification"]["rejected"], {"production_rejected": 1})
        self.assertTrue(p["prequalification"]["trial_limit_reached"])
        self.assertEqual(catalog.MAX_REQUIREMENT_TRIALS, 64)

    def test_frozen_exact_requirements_binding_and_legacy_no_context(self):
        b, _, req = fixture()
        f = freeze_plan(b, requirements=req)
        self.assertEqual(f.plan_bytes, canonical_bytes(expand_packet_plan(f.packet)))
        self.assertEqual(f, freeze_plan(b, requirements=json.loads(json.dumps(req, sort_keys=True))))
        choice = f.plan["choices"][0]
        raw = canonical_bytes({"choice_id": choice["id"]})
        self.assertEqual(resolve_choice(b, f, raw, requirements=req), choice["recipe"])
        with self.assertRaisesRegex(ContractError, "stale frozen common"):
            resolve_choice(b, f, raw)
        modified = deepcopy(req)
        modified["copy"]["optional_ui_labels"].append("New permitted copy")
        with self.assertRaisesRegex(ContractError, "stale frozen common"):
            resolve_choice(b, f, raw, requirements=modified)
        legacy = freeze_plan(b)
        self.assertEqual(legacy, freeze_plan(b, requirements=None))
        self.assertNotEqual(f.identity_sha256, legacy.identity_sha256)
        with self.assertRaisesRegex(ContractError, "stale frozen common"):
            resolve_choice(b, legacy, canonical_bytes({"choice_id": legacy.eligible_choice_ids[0]}),
                           requirements=req)
        with self.assertRaises(ContractError):
            catalog.plan(b, requirements={**req, "unapproved": True})

    def test_resolved_override_gets_actual_separate_gate(self):
        b, _, req = fixture()
        f = freeze_plan(b, requirements=req)
        id_ = f.eligible_choice_ids[0]
        raw = canonical_bytes({"choice_id": id_, "overrides": {"theme": {"density": "compact"}}})
        result = resolve_choice(b, f, raw, requirements=req)
        self.assertEqual(result["theme"]["density"], "compact")
        with patch("dmh.evaluation.semantic_check", return_value={"static_status": "UNKNOWN"}) as eval_:
            with self.assertRaisesRegex(ContractError, "common_unknown"):
                resolve_choice(b, f, raw, requirements=req)
        self.assertEqual(eval_.call_count, 1)
        self.assertEqual(f.plan["choices"][0]["recipe"]["theme"]["density"], "calm")

    def test_whole_context_only_exact_required_image_and_base_contain_layouts(self):
        b, _, req = fixture()
        b["assets"][0].update(width=1200, height=600)
        unrestricted = freeze_plan(b, requirements=req)
        frozen = freeze_plan(b, requirements=req, whole_hero_asset_id="hero")
        self.assertAllStatic(b, req, frozen.plan["choices"])
        self.assertEqual(frozen.plan["whole_hero_asset_id"], "hero")
        self.assertNotEqual(unrestricted.identity_sha256, frozen.identity_sha256)
        self.assertEqual({c["recipe"]["hero"]["layout"] for c in frozen.plan["choices"]},
                         {"axis_stack", "split", "intro_panorama"})
        self.assertTrue(all(c["recipe"]["hero"]["variant"] == "image"
                            and c["recipe"]["hero"]["media_id"] == "hero"
                            for c in frozen.plan["choices"]))
        # These compiler-owned base layouts declare contain, not an observed
        # rendered/pixel retention or subject-fit guarantee.
        for card in frozen.plan["choices"]:
            r = card["recipe"]
            self.assertIn("object-fit:contain", compile_page(b, r))
            raw = canonical_bytes({"choice_id": card["id"]})
            with self.assertRaises(ContractError):
                resolve_choice(b, frozen, raw, requirements=req)
            self.assertEqual(resolve_choice(b, frozen, raw, requirements=req,
                                            whole_hero_asset_id="hero"), r)
        self.assertEqual(frozen.plan["prequalification"]["actual_framing"], "UNOBSERVED")
        for wrong in ("fan", "missing", True, 1):
            with self.assertRaises(ContractError):
                catalog.plan(b, requirements=req, whole_hero_asset_id=wrong)
        with self.assertRaises(ContractError):
            catalog.plan(b, whole_hero_asset_id="hero")
        optional_only = deepcopy(req)
        optional_only["media"]["hero"] = {"required": [], "optional": ["hero"], "max": 1}
        with self.assertRaisesRegex(ContractError, "exact required shared"):
            catalog.plan(b, requirements=optional_only, whole_hero_asset_id="hero")

    def test_palette_and_font_remain_owner_locked(self):
        b = _korean(True)
        req = required_all(b)
        selected = selection(b)
        frozen = freeze_plan(b, requirements=req, palette_selection=selected)
        self.assertAllStatic(b, req, frozen.plan["choices"])
        self.assertEqual(frozen.plan["palette_selection"], selected)
        self.assertEqual(frozen.packet["theme_domains"]["font_pair"],
                         [b["constraints"]["font_pack"]])
        card = frozen.plan["choices"][0]
        raw = canonical_bytes({"choice_id": card["id"], "overrides": {
            "theme": {"palette_id": "art_dark"}}})
        result = resolve_choice(b, frozen, raw, requirements=req)
        self.assertEqual(result["theme"]["palette"], selected["palettes"]["art_dark"])
        self.assertEqual(result["theme"]["font_pair"], b["constraints"]["font_pack"])
        with self.assertRaises(ContractError):
            resolve_choice(b, frozen, canonical_bytes({"choice_id": card["id"], "overrides": {
                "theme": {"font_pair": "system_sans"}}}), requirements=req)

    def test_optional_ornament_retained_only_when_role_compatible(self):
        b, _, req = fixture()
        b["constraints"]["allow_ornament"] = True
        p = catalog.plan(b, requirements=req)
        self.assertAllStatic(b, req, p["choices"])
        self.assertTrue(all(c["recipe"]["hero"]["variant"] == "image" for c in p["choices"]))
        req["media"]["hero"] = {"required": [], "optional": [], "max": 0}
        p = catalog.plan(b, requirements=req)
        self.assertAllStatic(b, req, p["choices"])
        self.assertTrue(any(c["recipe"]["hero"]["variant"] == "ornament" for c in p["choices"]))
        self.assertTrue(all(c["recipe"]["hero"]["media_id"] is None for c in p["choices"]))


if __name__ == "__main__":
    unittest.main()

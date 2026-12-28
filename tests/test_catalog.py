"""Development preflight checks; these do not measure visual quality."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from dmh.catalog import load_catalog, plan
from dmh.contract import ContractError, validate_recipe


def text_brief():
    return {
        "schema": "dmh.brief.v1", "id": "repair-cafe", "locale": "en",
        "goal": "Introduce a community repair cafe",
        "subject": "Repair cafe", "audience": "Local residents",
        "copy": {
            "headline": "Repair instead of replace.",
            "lead": "Bring one small household item. Tools are supplied.",
            "adjacent_heading": "Session details",
            "adjacent_lead": "Plan your visit.",
        },
        "actions": [{"id": "details", "label": "See details", "href": "#dmh-adjacent"}],
        "assets": [],
        "evidence": [
            {"id": "time", "title": "Saturday", "body": "10:00–13:00",
             "label": "Opening hours", "asset_id": None},
            {"id": "cost", "title": "First visit", "body": "Free",
             "label": "Cost", "asset_id": None},
        ],
        "constraints": {"allow_media": False, "tone": "calm", "preserve_marker_scope": True},
    }


def media_brief():
    b = text_brief()
    b["constraints"]["allow_media"] = True
    b["subject"] = "Ceramic lamp study"
    b["copy"] = {
        "headline": "Light from clay.",
        "lead": "Two supplied photographs show the body and shade.",
        "adjacent_heading": "The materials",
        "adjacent_lead": "Look closer at each part.",
    }
    b["assets"] = [
        {"id": "whole", "path": "assets/whole.webp", "alt": "The complete lamp",
         "license": "Original user-provided", "width": 1536, "height": 1024,
         "focal_x": 0.5, "focal_y": 0.5},
        {"id": "body", "path": "assets/body.webp", "alt": "Detail of the clay body",
         "license": "Original user-provided", "width": 900, "height": 900,
         "focal_x": 0.5, "focal_y": 0.5},
        {"id": "shade", "path": "assets/shade.webp", "alt": "Detail of the shade",
         "license": "Original user-provided", "width": 900, "height": 900,
         "focal_x": 0.5, "focal_y": 0.5},
    ]
    b["evidence"] = [
        {"id": "clay", "title": "Body", "body": "Unglazed clay",
         "label": "Material", "asset_id": "body"},
        {"id": "paper", "title": "Shade", "body": "Folded paper",
         "label": "Material", "asset_id": "shade"},
    ]
    return b


class CatalogTests(unittest.TestCase):
    def assert_preserved(self, brief, result):
        self.assertEqual(result["brief_id"], brief["id"])
        self.assertEqual(result["qualification"], "development_slice_unverified")
        ids = []
        signatures = set()
        for choice in result["choices"]:
            ids.append(choice["id"])
            recipe = choice["recipe"]
            self.assertEqual(validate_recipe(recipe, brief), recipe)
            self.assertEqual(recipe["hero"]["action_ids"], [a["id"] for a in brief["actions"]])
            self.assertEqual(recipe["adjacent"]["evidence_ids"], [e["id"] for e in brief["evidence"]])
            h, a = recipe["hero"], recipe["adjacent"]
            sig = (h["layout"], h["variant"], a["layout"], a["variant"] == "image")
            self.assertNotIn(sig, signatures)
            signatures.add(sig)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(len(ids), 5)

    def test_text_led_deterministic_distinct_plans(self):
        b = text_brief()
        original = deepcopy(b)
        r = plan(b)
        self.assertEqual(r, plan(json.loads(json.dumps(b, sort_keys=True))))
        self.assertEqual(b, original)
        self.assertEqual(r["status"], "ready")
        self.assertGreaterEqual(len(r["choices"]), 3)
        self.assert_preserved(b, r)
        first = r["choices"][0]["recipe"]
        self.assertEqual(first["hero"]["layout"], "axis_stack")
        self.assertEqual(first["adjacent"]["layout"], "ruled_ledger")
        self.assertTrue(all(x["recipe"]["hero"]["media_id"] is None for x in r["choices"]))
        self.assertTrue(all(x["recipe"]["adjacent"]["variant"] != "image" for x in r["choices"]))
        self.assertGreaterEqual(len({x["recipe"]["hero"]["layout"] for x in r["choices"]}), 2)

    def test_image_led_prefers_distinct_supplied_media(self):
        b = media_brief()
        r = plan(b)
        self.assert_preserved(b, r)
        first = r["choices"][0]["recipe"]
        self.assertEqual(first["hero"]["layout"], "split")
        self.assertEqual(first["hero"]["variant"], "image")
        self.assertEqual(first["hero"]["media_id"], "whole")
        self.assertEqual(first["adjacent"]["layout"], "evidence_grid")
        self.assertEqual(first["adjacent"]["variant"], "image")
        self.assertEqual(first["adjacent"]["knobs"]["feature_weight"], 1)
        self.assertEqual(first["hero"]["knobs"]["media_aspect"], 1.5)

    def test_incomplete_or_repeated_image_evidence_is_not_fake_grid(self):
        for asset_id in (None, "body"):
            with self.subTest(asset_id=asset_id):
                b = media_brief()
                b["evidence"][1]["asset_id"] = asset_id
                r = plan(b)
                self.assert_preserved(b, r)
                self.assertTrue(all(c["recipe"]["adjacent"]["variant"] != "image" for c in r["choices"]))

    def test_no_permitted_media_or_alt_falls_back_without_claiming_it_loaded(self):
        b = media_brief()
        b["constraints"]["allow_media"] = False
        for missing_alt in (False, True):
            with self.subTest(missing_alt=missing_alt):
                if missing_alt:
                    b["constraints"]["allow_media"] = True
                    for item in b["assets"]:
                        item["alt"] = " "
                r = plan(b)
                self.assert_preserved(b, r)
                self.assertTrue(all(c["recipe"]["hero"]["variant"] != "image" for c in r["choices"]))
                self.assertTrue(all(c["recipe"]["adjacent"]["variant"] != "image" for c in r["choices"]))
                if missing_alt:
                    self.assertIn("MISSING_MEDIA_ALT", [d["tag"] for d in r["reasons"]])

    def test_empty_evidence_keeps_real_adjacent_lead_or_requests_input(self):
        b = text_brief()
        b["evidence"] = []
        r = plan(b)
        self.assert_preserved(b, r)
        self.assertEqual(r["status"], "ready")
        self.assertTrue(all(c["recipe"]["adjacent"]["layout"] == "split" for c in r["choices"]))
        b["copy"]["adjacent_lead"] = " \t"
        r = plan(b)
        self.assertEqual(r["status"], "needs_input")
        self.assertEqual(r["choices"], [])
        self.assertIn("MISSING_ADJACENT_CONTENT", [d["tag"] for d in r["reasons"]])

    def test_long_korean_copy_and_no_actions_are_not_rewritten(self):
        b = text_brief()
        b["locale"] = "ko"
        b["copy"]["headline"] = "수리할 수 있는 물건을 버리지 않고 함께 오래 쓰는 동네 생활 수리 작업실입니다"
        b["copy"]["lead"] = " "
        b["actions"] = []
        b["evidence"][0]["label"] = " "
        original = deepcopy(b)
        r = plan(b)
        self.assertEqual(b, original)
        self.assert_preserved(b, r)
        self.assertTrue(all(c["recipe"]["hero"]["layout"] != "split" for c in r["choices"]))

    def test_invalid_scope_or_asset_reference_fails_contract(self):
        b = text_brief()
        b["constraints"]["preserve_marker_scope"] = False
        with self.assertRaises(ContractError):
            plan(b)
        b = media_brief()
        b["evidence"][0]["asset_id"] = "unknown"
        with self.assertRaises(ContractError):
            plan(b)

    def test_panorama_distinct_wide_asset_and_single_candidate(self):
        b = media_brief()
        # Ordinary split remains anchored on the first separate, nonwide hero.
        # The panorama must use its own eligible wide asset, preferring a
        # separate asset over another wide detail already in the evidence.
        b["assets"].extend([
            {"id": "wide-detail", "path": "assets/wide-detail.webp", "alt": "Wide material study",
             "license": "Original supplied", "width": 1700, "height": 1000,
             "focal_x": 0.5, "focal_y": 0.5},
            {"id": "wide-hero", "path": "assets/wide-hero.webp", "alt": "Panoramic material study",
             "license": "Original supplied", "width": 2100, "height": 1000,
             "focal_x": 0.5, "focal_y": 0.5},
        ])
        b["evidence"][0]["asset_id"] = "wide-detail"
        original = deepcopy(b)
        result = plan(b)
        self.assert_preserved(b, result)
        self.assertEqual(b, original)
        self.assertEqual(result["choices"][0]["recipe"]["hero"]["layout"], "split")
        self.assertEqual(result["choices"][0]["recipe"]["hero"]["media_id"], "whole")
        panorama = [c["recipe"] for c in result["choices"] if c["recipe"]["hero"]["layout"] == "intro_panorama"]
        self.assertEqual(len(panorama), 1)
        self.assertEqual(panorama[0]["hero"]["media_id"], "wide-hero")
        self.assertEqual(panorama[0]["hero"]["variant"], "image")
        self.assertEqual(panorama[0]["hero"]["knobs"],
                         {"intro_mode": "split_decision", "wrap_width": 0.9, "intro_gap_px": 36})

    def test_panorama_aspect_boundaries_no_distortion_or_unauthorized_media(self):
        for width, enabled, alt, media_allowed in (
            (165, True, "Original panorama", True),
            (280, True, "Original panorama", True),
            (164, False, "Original panorama", True),
            (281, False, "Original panorama", True),
            (200, False, " ", True),
            (200, False, "Original panorama", False),
        ):
            with self.subTest(width=width, alt=alt, allowed=media_allowed):
                b = media_brief()
                b["assets"][0]["width"], b["assets"][0]["height"] = width, 100
                b["assets"][0]["alt"] = alt
                b["constraints"]["allow_media"] = media_allowed
                r = plan(b)
                self.assert_preserved(b, r)
                panoramas = [c for c in r["choices"] if c["recipe"]["hero"]["layout"] == "intro_panorama"]
                self.assertEqual(len(panoramas), int(enabled))
        # The original paperfold-like 1.5:1 image and square details aren't panoramas.
        self.assertFalse(any(c["recipe"]["hero"]["layout"] == "intro_panorama" for c in plan(media_brief())["choices"]))

    def test_panorama_empty_lead_uses_center_and_no_extra_copy(self):
        b = media_brief()
        b["assets"][0]["width"], b["assets"][0]["height"] = 2000, 1000
        b["copy"]["lead"] = " "
        result = plan(b)
        self.assert_preserved(b, result)
        panorama = [c["recipe"] for c in result["choices"] if c["recipe"]["hero"]["layout"] == "intro_panorama"]
        self.assertEqual(len(panorama), 1)
        self.assertEqual(panorama[0]["hero"]["knobs"]["intro_mode"], "center")

    def test_custom_catalog_can_disable_variants_without_padding(self):
        c = load_catalog()
        c["regions"]["hero"] = [c["regions"]["hero"][0]]
        c["regions"]["hero"][0]["variants"] = ["text"]
        c["regions"]["adjacent"] = [c["regions"]["adjacent"][0]]
        c["regions"]["adjacent"][0]["variants"] = ["facts"]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "catalog.json"
            p.write_text(json.dumps(c), encoding="utf-8")
            r = plan(text_brief(), catalog_path=p)
            self.assertEqual(len(r["choices"]), 1)
            self.assertIn("LIMITED_DISTINCT_CHOICES", [d["tag"] for d in r["reasons"]])
            c["regions"]["adjacent"] = []
            p.write_text(json.dumps(c), encoding="utf-8")
            r = plan(text_brief(), catalog_path=p)
            self.assertEqual(r["status"], "unsupported")
            self.assertEqual(r["choices"], [])

    def test_custom_catalog_cannot_activate_deferred_or_duplicate_keys(self):
        c = load_catalog()
        c["regions"]["hero"][0]["variants"].append("pinned-scene")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "catalog.json"
            p.write_text(json.dumps(c), encoding="utf-8")
            with self.assertRaises(ContractError):
                load_catalog(p)
            p.write_text('{"schema":"dmh.catalog.v1","schema":"other"}', encoding="utf-8")
            with self.assertRaises(ContractError):
                load_catalog(p)


if __name__ == "__main__":
    unittest.main()

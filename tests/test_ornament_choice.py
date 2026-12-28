"""Native ornament planner and exact frozen-choice admission regressions."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from dmh.catalog import load_catalog, plan
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.contract import ContractError, validate_recipe

from test_choice import action, brief, choose


class OrnamentChoiceTests(unittest.TestCase):
    def _ornament_choices(self, base):
        return [c for c in base["choices"] if c["recipe"]["hero"]["variant"] == "ornament"]

    def _treatment(self, item):
        return next(t for t in item["recipe"]["treatments"] if t["id"] == "semantic_ornament")

    def test_legacy_packet_plan_and_brief_hashes_exact(self):
        # Pinned directly from the previous public-draft2, not the new code.
        expected = {
            "text": ("a1fcd839df15739f517b84ef3bfce074b8a93e3dd875ce9d23038eb62e9d4eba",
                     "eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
                     "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038"),
            "media": ("ba8c6d48b27416baee35861ecc5cee2b108b93c4417477a487b84845aa3a1449",
                      "9a0e80d7eb2c9321477280c697e09fbe46abf51f7cbb40c34a0180007e6a80ba",
                      "68d97fea554d5e527f40b1cb9ce64abaf4ab5d152f266d4ec1b0285abcfed32f"),
            "panorama": ("baac433f4a40944142142b4ce18c3fa692f1cb574389beb8c25a6fe5c63802ff",
                         "e300c2c7035e6ea0bf0ada3c53c6950af89cae7433eb5de6a04ee9d5ffa75d02",
                         "5fabd01b18f411a22235eaecc51ad51f1dd5773af784a8ec5c2ae9fd831fc819"),
            "empty": ("d2ecd61974b64e92ed3110d69a6c4d0fff9dbf4ecd2d7fcd83247105229eb03a",
                      "3327b6c1b3c67021e17282cd914edb847f06518ce5568d8ec515ad9c89a336a4",
                      "1cfca74613b8b831e098590bbc7e4f2b186b9c546707750294bd633d4a0114fe"),
        }
        for case, digests in expected.items():
            with self.subTest(case=case):
                b = brief(case in ("media", "panorama"))
                if case == "panorama":
                    b["assets"][0]["width"], b["assets"][0]["height"] = 2000, 1000
                if case == "empty":
                    b["evidence"], b["copy"]["adjacent_lead"] = [], " "
                f = freeze_plan(b)
                self.assertEqual((f.brief_sha256, f.plan_sha256, f.packet_sha256), digests)
                self.assertNotIn("treatment_domains", f.packet)
                b["constraints"]["allow_ornament"] = False
                g = freeze_plan(b)
                self.assertEqual((g.plan_bytes, g.packet_bytes), (f.plan_bytes, f.packet_bytes))
                self.assertEqual(self._ornament_choices(g.plan), [])

    def test_opt_in_distinct_material_roles_and_preserved_evidence(self):
        for media in (False, True):
            with self.subTest(media=media):
                b = brief(media)
                b["constraints"]["allow_ornament"] = True
                original = deepcopy(b)
                f = freeze_plan(b)
                self.assertEqual(f, freeze_plan(deepcopy(b)))
                self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
                self.assertEqual(b, original)
                arts = self._ornament_choices(f.plan)
                self.assertEqual(len(arts), 2)
                self.assertLessEqual(len(f.plan["choices"]), 5)
                self.assertTrue(any(c not in arts for c in f.plan["choices"]))
                self.assertEqual({(c["recipe"]["hero"]["layout"], self._treatment(c)["knobs"]["form"]) for c in arts},
                                 {("axis_stack", "fold"), ("split", "weave")})
                if media:
                    self.assertEqual(f.plan["choices"][0]["recipe"]["hero"]["variant"], "image")
                for choice in arts:
                    recipe = choice["recipe"]
                    self.assertIsNone(recipe["hero"]["media_id"])
                    self.assertEqual(recipe["hero"]["action_ids"], [a["id"] for a in b["actions"]])
                    self.assertEqual(recipe["adjacent"]["evidence_ids"], [e["id"] for e in b["evidence"]])
                    self.assertEqual(self._treatment(choice)["target"], "hero")
                    self.assertEqual(resolve_choice(b, f, action(choice["id"])), validate_recipe(recipe, b))

    def test_domains_and_sparse_overrides(self):
        b = brief()
        b["constraints"]["allow_ornament"] = True
        f = freeze_plan(b)
        split = choose(f, ("split", "ornament"))
        axis = choose(f, ("axis_stack", "ornament"))
        domain = f.packet["treatment_domains"]["semantic_ornament"]
        self.assertEqual(domain["choice_ids"], [c["id"] for c in self._ornament_choices(f.plan)])
        self.assertEqual(domain["knobs"]["form"]["values"], ["fold", "weave"])
        self.assertEqual(domain["knobs"]["relief"]["values"], ["contour", "layered"])
        self.assertEqual(domain["knobs"]["repeats"]["integer"], [3, 5])
        for choice in (split, axis):
            base = choice["recipe"]
            override = {"form": "fold", "relief": "layered", "repeats": 5}
            changed = resolve_choice(b, f, action(choice["id"], {
                "treatments": {"semantic_ornament": override},
            }))
            expected = deepcopy(base)
            next(t for t in expected["treatments"] if t["id"] == "semantic_ornament")["knobs"] = override
            self.assertEqual(changed, expected)
            self.assertEqual(resolve_choice(b, f, action(choice["id"])), base)
        aspect = f.packet["knob_domains"]["hero"]["split"]["media_aspect"]
        self.assertEqual(aspect["only"], "ornament")
        result = resolve_choice(b, f, action(split["id"], {"hero": {"knobs": {"media_aspect": 1.25}}}))
        self.assertEqual(result["hero"]["knobs"]["media_aspect"], 1.25)
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(axis["id"], {"hero": {"knobs": {"content_align": "start"}}}))

    def test_rejects_nonoffered_treatment_add_remove_reordering_and_bad_values(self):
        b = brief()
        b["constraints"]["allow_ornament"] = True
        f = freeze_plan(b)
        normal = next(c for c in f.plan["choices"] if c not in self._ornament_choices(f.plan))
        art = self._ornament_choices(f.plan)[0]
        for candidate, edits in [
            (normal, {"semantic_ornament": {"form": "fold"}}),
            (normal, {}),
            (art, []),
            (art, {"id": "editorial_type"}),
            (art, {"semantic_ornament": []}),
            (art, {"editorial_type": {}}),
            (art, {"semantic_ornament": {"target": "adjacent"}}),
            (art, {"semantic_ornament": {"form": "grow"}}),
            (art, {"semantic_ornament": {"relief": True}}),
            (art, {"semantic_ornament": {"repeats": True}}),
            (art, {"semantic_ornament": {"repeats": 3.0}}),
            (art, {"semantic_ornament": {"repeats": 6}}),
            (art, {"semantic_ornament": {"path": "unoffered"}}),
        ]:
            with self.subTest(edits=edits):
                with self.assertRaises(ContractError):
                    resolve_choice(b, f, action(candidate["id"], {"treatments": edits}))

    def test_eligible_subset_controls_domains(self):
        b = brief(True)
        b["constraints"]["allow_ornament"] = True
        f = freeze_plan(b)
        art = choose(f, ("split", "ornament"))
        image = choose(f, ("split", "image"))
        both = freeze_plan(b, eligible_choice_ids=[art["id"], image["id"]])
        self.assertEqual(both.packet["knob_domains"]["hero"]["split"]["media_aspect"]["only"], ["image", "ornament"])
        only_image = freeze_plan(b, eligible_choice_ids=[image["id"]])
        self.assertNotIn("treatment_domains", only_image.packet)
        self.assertEqual(only_image.packet["knob_domains"]["hero"]["split"]["media_aspect"]["only"], "image")
        with self.assertRaises(ContractError):
            resolve_choice(b, only_image, action(art["id"]))
        axis = choose(f, ("axis_stack", "ornament"))
        only_axis = freeze_plan(b, eligible_choice_ids=[axis["id"]])
        self.assertNotIn("content_align", only_axis.packet["knob_domains"]["hero"]["axis_stack"])
        self.assertEqual(only_axis.packet["treatment_domains"]["semantic_ornament"]["choice_ids"], [axis["id"]])

    def test_no_adjacent_content_never_padded_by_art(self):
        b = brief()
        b["constraints"]["allow_ornament"] = True
        b["evidence"], b["copy"]["adjacent_lead"] = [], " "
        f = freeze_plan(b)
        self.assertEqual(f.plan["status"], "needs_input")
        self.assertEqual(f.plan["choices"], [])
        self.assertNotIn("treatment_domains", f.packet)

    def test_custom_catalog_narrows_or_disables_art(self):
        b = brief()
        b["constraints"]["allow_ornament"] = True
        c = load_catalog()
        t = next(x for x in c["treatments"] if x["id"] == "semantic_ornament")
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "catalog.json"
            t["params"]["form"]["values"] = ["fold"]
            t["params"]["relief"]["values"] = ["contour"]
            t["params"]["repeats"].update({"min": 3, "max": 4})
            p.write_bytes(canonical_bytes(c))
            f = freeze_plan(b, catalog_path=p)
            arts = self._ornament_choices(f.plan)
            self.assertEqual(len(arts), 1)
            self.assertEqual(arts[0]["recipe"]["hero"]["layout"], "axis_stack")
            domains = f.packet["treatment_domains"]["semantic_ornament"]["knobs"]
            self.assertEqual(domains, {"repeats": {"integer": [3, 4], "unit": "count"}})
            with self.assertRaises(ContractError):
                resolve_choice(b, f, action(arts[0]["id"], {"treatments": {"semantic_ornament": {"form": "weave"}}}))
            with self.assertRaises(ContractError):
                resolve_choice(b, f, action(arts[0]["id"], {"treatments": {"semantic_ornament": {"repeats": 5}}}))
            t["params"]["repeats"]["max"] = 6
            p.write_bytes(canonical_bytes(c))
            with self.assertRaises(ContractError):
                load_catalog(p)
            t["params"]["repeats"]["max"] = 4
            t["params"]["form"]["values"].append("grow")
            p.write_bytes(canonical_bytes(c))
            with self.assertRaises(ContractError):
                load_catalog(p)
            c["treatments"].remove(t)
            p.write_bytes(canonical_bytes(c))
            f = freeze_plan(b, catalog_path=p)
            self.assertEqual(self._ornament_choices(f.plan), [])
            self.assertNotIn("treatment_domains", f.packet)

    def test_ornament_axis_content_align_malformed_numeric_catalog_refused(self):
        b = brief()
        b["constraints"]["allow_ornament"] = True
        source = load_catalog()
        axis = next(x for x in source["regions"]["hero"] if x["layout"] == "axis_stack")
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "catalog.json"
            # The generic prior parser admits this numeric shape. The actual
            # ornament-specific axis domain is an enum, not a numeric knob.
            axis["params"]["content_align"] = {"unit": "ratio", "min": 0, "max": 1, "default": 0.5}
            p.write_bytes(canonical_bytes(source))
            self.assertEqual(load_catalog(p), source)
            with self.assertRaisesRegex(ContractError, "ornament axis_stack content_align"):
                plan(b, catalog_path=p)
            with self.assertRaisesRegex(ContractError, "ornament axis_stack content_align"):
                freeze_plan(b, catalog_path=p)
            # Narrow genuine enum is still ordinary compatible planning,
            # just not the unavailable center-axis ornament.
            axis["params"]["content_align"] = {"values": ["start"], "default": "start"}
            p.write_bytes(canonical_bytes(source))
            f = freeze_plan(b, catalog_path=p)
            self.assertFalse(any(c["recipe"]["hero"]["layout"] == "axis_stack"
                                 for c in self._ornament_choices(f.plan)))
            self.assertTrue(self._ornament_choices(f.plan))
            self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)

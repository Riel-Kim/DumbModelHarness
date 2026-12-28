"""Choice protocol development controls; no model, browser, or asset load."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from dmh.catalog import DEFAULT_CATALOG, load_catalog, plan
from dmh.choice import (
    MAX_SUBMISSION_BYTES, canonical_bytes, expand_packet_plan,
    freeze_plan, resolve_choice,
)
from dmh.contract import ContractError, validate_brief, validate_recipe


def brief(media=False):
    b = {
        "schema": "dmh.brief.v1", "id": "choice-dev", "locale": "en",
        "goal": "Show repair information", "subject": "Repair session",
        "audience": "Local residents",
        "copy": {
            "headline": "Repair instead of replace",
            "lead": "Bring one small item.",
            "adjacent_heading": "Session details",
            "adjacent_lead": "Plan a visit.",
        },
        "actions": [{"id": "details", "label": "See details", "href": "#dmh-adjacent"}],
        "assets": [],
        "evidence": [
            {"id": "one", "title": "Session", "body": "Saturday",
             "label": "Day", "asset_id": None},
            {"id": "two", "title": "First visit", "body": "Free",
             "label": "Cost", "asset_id": None},
        ],
        "constraints": {"allow_media": media, "tone": "calm", "preserve_marker_scope": True},
    }
    if media:
        for i, name in enumerate(("hero", "part-one", "part-two")):
            b["assets"].append({
                "id": name, "path": "assets/" + name + ".webp",
                "alt": "Supplied specimen " + str(i),
                "license": "Synthetic metadata only", "width": 1200, "height": 800,
                "focal_x": 0.5, "focal_y": 0.5,
            })
        b["evidence"][0]["asset_id"] = "part-one"
        b["evidence"][1]["asset_id"] = "part-two"
    return b


def choose(frozen, hero=None, adjacent=None):
    return next(
        c for c in frozen.plan["choices"]
        if (hero is None or (c["recipe"]["hero"]["layout"], c["recipe"]["hero"]["variant"]) == hero)
        and (adjacent is None or (c["recipe"]["adjacent"]["layout"], c["recipe"]["adjacent"]["variant"]) == adjacent)
    )


def action(choice_id, overrides=None):
    out = {"choice_id": choice_id}
    if overrides is not None:
        out["overrides"] = overrides
    return canonical_bytes(out)


class ChoiceTests(unittest.TestCase):
    def test_frozen_projection_lossless_and_deterministic(self):
        for media in (False, True):
            with self.subTest(media=media):
                b = brief(media)
                original = deepcopy(b)
                f = freeze_plan(b)
                self.assertEqual(f, freeze_plan(json.loads(json.dumps(b, sort_keys=True))))
                self.assertEqual(f.plan, plan(b))
                self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
                self.assertEqual(f.brief_bytes, canonical_bytes(validate_brief(b)))
                self.assertEqual(f.catalog_sha256, hashlib.sha256(DEFAULT_CATALOG.read_bytes()).hexdigest())
                for field in ("brief", "plan", "packet"):
                    self.assertEqual(
                        getattr(f, field + "_sha256"),
                        hashlib.sha256(getattr(f, field + "_bytes")).hexdigest(),
                    )
                self.assertEqual(b, original)
                # Dict readbacks are independent, frozen byte records are immutable.
                p = f.packet
                p["choices"].clear()
                self.assertGreater(len(f.packet["choices"]), 0)
                with self.assertRaises(FrozenInstanceError):
                    f.packet_bytes = b"{}"

    def test_choice_only_all_offered_exact_recipes(self):
        for media in (False, True):
            b = brief(media)
            f = freeze_plan(b)
            for c in f.plan["choices"]:
                result = resolve_choice(b, f, action(c["id"]))
                self.assertEqual(canonical_bytes(result), canonical_bytes(c["recipe"]))
                self.assertEqual(result, validate_recipe(result, b))
                result["hero"]["action_ids"].clear()
                self.assertEqual(resolve_choice(b, f, action(c["id"], {})), c["recipe"])

    def test_sparse_valid_overrides_preserve_locked_roles_and_other_palette(self):
        b = brief(True)
        f = freeze_plan(b)
        c = choose(f, ("split", "image"), ("evidence_grid", "image"))
        base = c["recipe"]
        r = resolve_choice(b, f, action(c["id"], {
            "hero": {"knobs": {"lead_weight": 0.56, "media_aspect": 1.6}},
            "adjacent": {"knobs": {"gap_px": 24}},
            "theme": {"density": "regular", "palette": {"accent": "#184f36"}},
        }))
        expected = deepcopy(base)
        expected["hero"]["knobs"].update({"lead_weight": 0.56, "media_aspect": 1.6})
        expected["adjacent"]["knobs"]["gap_px"] = 24
        expected["theme"]["density"] = "regular"
        expected["theme"]["palette"]["accent"] = "#184f36"
        self.assertEqual(r, validate_recipe(expected, b))
        self.assertEqual(f.plan["choices"][0]["recipe"], base)
        self.assertEqual(r["hero"]["media_id"], base["hero"]["media_id"])
        self.assertEqual(r["hero"]["action_ids"], base["hero"]["action_ids"])
        self.assertEqual(r["adjacent"]["evidence_ids"], base["adjacent"]["evidence_ids"])
        self.assertEqual(r["treatments"], base["treatments"])

    def test_repair_is_full_replacement_against_frozen_original(self):
        b = brief()
        f = freeze_plan(b)
        c = choose(f, ("axis_stack", "text"))
        first = resolve_choice(b, f, action(c["id"], {"hero": {"knobs": {"text_width": 0.68}}}))
        second = resolve_choice(b, f, action(c["id"], {"theme": {"density": "compact"}}))
        self.assertEqual(first["hero"]["knobs"]["text_width"], 0.68)
        self.assertEqual(second["hero"]["knobs"], c["recipe"]["hero"]["knobs"])
        self.assertEqual(second["theme"]["density"], "compact")
        other = f.plan["choices"][-1]
        self.assertEqual(resolve_choice(b, f, action(other["id"])), other["recipe"])

    def test_invalid_raw_submission_and_unknown_choice(self):
        b = brief()
        f = freeze_plan(b)
        invalid = (
            b"", b"\xff", b"\x60\x60\x60json\n{\"choice_id\":\"p1\"}\n\x60\x60\x60", b"{}",
            b'{"choice_id":"p1","choice_id":"p2"}',
            b'{"choice_id":"p1","overrides":{"hero":{"knobs":{"text_width":0.5,"text_width":0.6}}}}',
            b'{"choice_id":"p1","overrides":{"hero":{"knobs":{"text_width":NaN}}}}',
            b'{"choice_id":"p1","overrides":{"hero":{"knobs":{"text_width":Infinity}}}}',
            b'{"choice_id":"p1","overrides":{"hero":{"knobs":{"text_width":1e309}}}}',
            b'{"choice_id":"p1"}{"choice_id":"p2"}',
            b'{"choice_id":1}', b'{"choice_id":"unknown"}',
            b'{"choice_id":"p1","frame_id":"unrequested"}',
            {"choice_id": "p1"},
            b'{"choice_id":"p1"}' + b" " * MAX_SUBMISSION_BYTES,
        )
        for raw in invalid:
            with self.subTest(raw=str(raw)[:100]):
                with self.assertRaises(ContractError):
                    resolve_choice(b, f, raw)

    def test_locked_fields_and_bad_overrides_rejected(self):
        b = brief(True)
        f = freeze_plan(b)
        c = choose(f, ("split", "image"), ("evidence_grid", "image"))
        bad = (
            {"hero": {"layout": "axis_stack"}},
            {"hero": {"media_id": "part-one"}},
            {"hero": {"action_ids": []}},
            {"adjacent": {"variant": "text"}},
            {"adjacent": {"evidence_ids": []}},
            {"treatments": []},
            {"brief_id": "different"},
            {"hero": {"knobs": {"text_width": 0.5}}},
            {"hero": {"knobs": {"lead_weight": True}}},
            {"hero": {"knobs": {"lead_weight": 0.99}}},
            {"adjacent": {"knobs": {"feature_weight": 1.5}}},
            {"adjacent": {"knobs": {"columns": 3}}},
            {"theme": {"font_pair": "remote-font"}},
            {"theme": {"palette": {"new_role": "#ffffff"}}},
            {"theme": {"palette": {"ink": "#f4f0e7"}}},
        )
        for overrides in bad:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ContractError):
                    resolve_choice(b, f, action(c["id"], overrides))

    def test_nonimage_media_aspect_and_fixed_feature_not_offered(self):
        b = brief()
        f = freeze_plan(b)
        c = choose(f, ("split", "facts"))
        self.assertNotIn("media_aspect", f.packet["knob_domains"]["hero"]["split"])
        for raw in (
            action(c["id"], {"hero": {"knobs": {"media_aspect": 1.3}}}),
            action(c["id"], {"hero": {"knobs": {"lead_weight": "0.5"}}}),
        ):
            with self.assertRaises(ContractError):
                resolve_choice(b, f, raw)
        for rules in f.packet["knob_domains"]["adjacent"].values():
            self.assertNotIn("feature_weight", rules)

    def test_stale_brief_and_modified_frozen_bytes_rejected(self):
        b = brief()
        f = freeze_plan(b)
        changed = deepcopy(b)
        changed["copy"]["headline"] = "Changed after freeze"
        with self.assertRaises(ContractError):
            resolve_choice(changed, f, action("p1"))
        for bad in (
            replace(f, plan_bytes=f.plan_bytes + b" "),
            replace(f, packet_bytes=f.packet_bytes + b" "),
            replace(f, catalog_sha256="0" * 64),
            replace(f, identity_sha256="0" * 64),
        ):
            with self.assertRaises(ContractError):
                resolve_choice(b, bad, action("p1"))

    def test_unavailable_plan_never_invents_choice(self):
        b = brief()
        b["evidence"] = []
        b["copy"]["adjacent_lead"] = " "
        f = freeze_plan(b)
        self.assertEqual(f.plan["status"], "needs_input")
        self.assertEqual(f.packet["choices"], [])
        self.assertNotIn('"choice_id":', f.packet["response"])
        self.assertEqual(expand_packet_plan(f.packet), f.plan)
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action("p1"))

    def test_eligibility_subset_is_pre_reveal_and_retains_original_choice_ids(self):
        b = brief(True)
        old = freeze_plan(b)
        roster = [x["id"] for x in old.plan["choices"]]
        self.assertGreater(len(roster), 2)
        self.assertEqual(old.source_plan_bytes, old.plan_bytes)
        self.assertEqual(old.source_plan_sha256, old.plan_sha256)
        self.assertEqual(old.eligible_choice_ids, tuple(roster))
        # Old full-roster identity is retained exactly.
        old_identity = hashlib.sha256(canonical_bytes({
            "schema": "dmh.frozen_choice.v1", "brief_sha256": old.brief_sha256,
            "plan_sha256": old.plan_sha256, "packet_sha256": old.packet_sha256,
            "catalog_sha256": old.catalog_sha256,
        })).hexdigest()
        self.assertEqual(old.identity_sha256, old_identity)
        requested = [roster[2], roster[0]]
        f = freeze_plan(b, eligible_choice_ids=requested)
        self.assertEqual(f.eligible_choice_ids, (roster[0], roster[2]))
        self.assertEqual(f.eligibility_mode, "explicit")
        self.assertEqual(f.source_plan_bytes, old.plan_bytes)
        self.assertEqual(f.source_plan_sha256, old.plan_sha256)
        self.assertNotEqual(f.plan_sha256, f.source_plan_sha256)
        self.assertNotEqual(f.identity_sha256, old.identity_sha256)
        self.assertEqual(f, freeze_plan(b, eligible_choice_ids=list(reversed(requested))))
        expected = [old.plan["choices"][0], old.plan["choices"][2]]
        self.assertEqual(f.plan["choices"], expected)
        self.assertEqual([c["id"] for c in f.packet["choices"]], list(f.eligible_choice_ids))
        self.assertEqual(expand_packet_plan(f.packet), f.plan)
        for entry in expected:
            self.assertEqual(resolve_choice(b, f, action(entry["id"])), entry["recipe"])
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(roster[1]))
        with self.assertRaises(ContractError):
            resolve_choice(b, f, canonical_bytes({"choice_id": roster[0], "eligible_choice_ids": roster}))
        self.assertEqual(freeze_plan(b), old)
        # When the original p1 is ineligible, the actor example must not
        # instruct choosing p1. The first actually offered ID is used.
        without_first = freeze_plan(b, eligible_choice_ids=[roster[-1], roster[1]])
        self.assertEqual(without_first.eligible_choice_ids, (roster[1], roster[-1]))
        self.assertIn('"choice_id":"' + roster[1] + '"', without_first.packet["response"])
        self.assertNotIn('"choice_id":"' + roster[0] + '"', without_first.packet["response"])
        with self.assertRaises(ContractError):
            resolve_choice(b, without_first, action(roster[0]))

    def test_explicit_one_and_all_roster_bindings_are_not_padded(self):
        b = brief(True)
        old = freeze_plan(b)
        ids = old.eligible_choice_ids
        one = freeze_plan(b, eligible_choice_ids=(ids[0],))
        self.assertEqual(len(one.plan["choices"]), 1)
        self.assertEqual(len(one.packet["choices"]), 1)
        self.assertIn("ELIGIBILITY_SUBSET", [r["tag"] for r in one.plan["reasons"]])
        self.assertEqual(resolve_choice(b, one, action(ids[0])), old.plan["choices"][0]["recipe"])
        explicit_all = freeze_plan(b, eligible_choice_ids=ids)
        self.assertEqual(explicit_all.plan_bytes, old.plan_bytes)
        self.assertEqual(explicit_all.packet_bytes, old.packet_bytes)
        self.assertNotEqual(explicit_all.eligibility_sha256, old.eligibility_sha256)
        self.assertNotEqual(explicit_all.identity_sha256, old.identity_sha256)

    def test_invalid_or_ambiguous_eligibility_rejected_before_packet(self):
        from unittest.mock import patch
        b = brief(True)
        full = plan(b)
        for ids in ([], (), ["unknown"], ["p1", "p1"], ["p1", True], "p1", {"p1"}, {"p1": True}):
            with self.subTest(ids=ids):
                with self.assertRaises(ContractError):
                    freeze_plan(b, eligible_choice_ids=ids)
        invalid_source = deepcopy(full)
        invalid_source["choices"][1]["id"] = invalid_source["choices"][0]["id"]
        with patch("dmh.choice.catalog.plan", return_value=invalid_source):
            for ids in (None, ["p1"]):
                with self.assertRaises(ContractError):
                    freeze_plan(b, eligible_choice_ids=ids)
        b["evidence"] = []
        b["copy"]["adjacent_lead"] = " "
        with self.assertRaises(ContractError):
            freeze_plan(b, eligible_choice_ids=["p1"])

    def test_subset_source_roster_or_identity_tampering_refused(self):
        b = brief(True)
        f = freeze_plan(b, eligible_choice_ids=["p1"])
        for changed in (
            replace(f, source_plan_bytes=f.source_plan_bytes + b" "),
            replace(f, source_plan_sha256="0" * 64),
            replace(f, eligible_choice_ids=("p1", "p2")),
            replace(f, eligibility_mode="all"),
            replace(f, eligibility_sha256="0" * 64),
            replace(f, packet_bytes=f.packet_bytes + b" "),
        ):
            with self.assertRaises(ContractError):
                resolve_choice(b, changed, action("p1"))

    def test_panorama_mode_domain_requires_meaningful_decision_lead(self):
        b = brief(True)
        b["assets"][0]["width"], b["assets"][0]["height"] = 2000, 1000
        b["copy"]["lead"] = " "
        f = freeze_plan(b)
        item = choose(f, ("intro_panorama", "image"))
        self.assertEqual(item["recipe"]["hero"]["knobs"]["intro_mode"], "center")
        self.assertNotIn("intro_mode", f.packet["knob_domains"]["hero"]["intro_panorama"])
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(item["id"], {"hero": {"knobs": {"intro_mode": "split_decision"}}}))
        self.assertEqual(resolve_choice(b, f, action(item["id"])), item["recipe"])
        b["copy"]["lead"] = "A real supporting explanation."
        f = freeze_plan(b)
        item = choose(f, ("intro_panorama", "image"))
        self.assertEqual(f.packet["knob_domains"]["hero"]["intro_panorama"]["intro_mode"]["values"],
                         ["center", "split_decision"])
        changed = resolve_choice(b, f, action(item["id"], {"hero": {"knobs": {"intro_mode": "center"}}}))
        self.assertEqual(changed["hero"]["knobs"]["intro_mode"], "center")
        self.assertEqual(changed["hero"]["media_id"], item["recipe"]["hero"]["media_id"])

    def test_custom_catalog_domain_binding_is_narrow_and_frozen(self):
        b = brief(True)
        c = load_catalog()
        split = next(x for x in c["regions"]["hero"] if x["layout"] == "split")
        split["params"]["lead_weight"].update({"min": 0.45, "max": 0.55})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "catalog.json"
            path.write_bytes(canonical_bytes(c))
            f = freeze_plan(b, catalog_path=path)
            item = choose(f, ("split", "image"))
            self.assertEqual(f.catalog_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(f.packet["knob_domains"]["hero"]["split"]["lead_weight"]["number"][1], 0.55)
            with self.assertRaises(ContractError):
                resolve_choice(b, f, action(item["id"], {"hero": {"knobs": {"lead_weight": 0.56}}}))
            # Later catalog changes cannot silently change already frozen choices.
            path.write_text("{}", encoding="utf-8")
            self.assertEqual(
                resolve_choice(b, f, action(item["id"], {"hero": {"knobs": {"lead_weight": 0.54}}}))
                ["hero"]["knobs"]["lead_weight"], 0.54,
            )


if __name__ == "__main__":
    unittest.main()

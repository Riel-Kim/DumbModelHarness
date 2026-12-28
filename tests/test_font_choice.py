"""Independent fixed font pairing over existing palette and ornament choice mechanisms.

Report data and asset metadata are synthetic fixtures. No actual font or asset
reads, external approvals, model runs, browser loads or visual claims here.
"""
from __future__ import annotations

from copy import deepcopy
import unittest

from dmh.catalog import plan
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.contract import ContractError
from dmh.font_pack import PACK_ID
from dmh.palette_selection import build_palette_selection

from test_choice import action, brief
from test_palette_choice import modeled_report, selection


def _fonted(base):
    result = deepcopy(base)
    result["constraints"]["font_pack"] = PACK_ID
    return result


class FontChoiceTests(unittest.TestCase):
    def test_fixed_pair_changes_only_font_token_in_all_unapproved_palette_candidates(self):
        for media in (False, True):
            for ornament in (False, True):
                with self.subTest(media=media, ornament=ornament):
                    b = brief(media)
                    b["constraints"]["allow_ornament"] = ornament
                    requested = _fonted(b)
                    before = deepcopy(requested)
                    original = plan(b)
                    expected = deepcopy(original)
                    self.assertTrue(expected["choices"])
                    for card in expected["choices"]:
                        card["recipe"]["theme"]["font_pair"] = PACK_ID
                    self.assertEqual(plan(requested), expected)
                    self.assertEqual(requested, before)
                    f = freeze_plan(requested)
                    self.assertEqual(f.plan, expected)
                    self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
                    self.assertEqual(f.packet["theme_domains"]["font_pair"], [PACK_ID])
                    self.assertEqual(f, freeze_plan(deepcopy(requested)))
                    self.assertLessEqual(len(f.packet["choices"]), 5)
                    for card in f.packet["choices"]:
                        self.assertEqual(card["theme"]["font_pair"], PACK_ID)
                        self.assertEqual(resolve_choice(requested, f, action(card["id"]))["theme"]["font_pair"],
                                         PACK_ID)
                        self.assertEqual(resolve_choice(requested, f,
                                                        action(card["id"], {"theme": {"font_pair": PACK_ID}})),
                                         resolve_choice(requested, f, action(card["id"])))

    def test_font_pair_locked_for_both_legacy_and_opted_in_frames(self):
        b = brief()
        f = freeze_plan(_fonted(b))
        key = f.eligible_choice_ids[0]
        for other in ("system_sans", "system_editorial", "another", False, 1, None, [PACK_ID]):
            with self.subTest(other=other), self.assertRaises(ContractError):
                resolve_choice(_fonted(b), f, action(key, {"theme": {"font_pair": other}}))
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(key))
        legacy = freeze_plan(b)
        self.assertEqual(legacy.packet["theme_domains"]["font_pair"],
                         ["system_sans", "system_editorial"])
        with self.assertRaises(ContractError):
            resolve_choice(b, legacy, action(legacy.eligible_choice_ids[0], {"theme": {"font_pair": PACK_ID}}))
        with self.assertRaises(ContractError):
            resolve_choice(_fonted(b), legacy, action(legacy.eligible_choice_ids[0]))

    def test_pack_with_owner_supplied_palette_binds_new_brief_not_old_selection(self):
        old = brief()
        b = _fonted(old)
        old_sel = build_palette_selection(old, modeled_report(old, owner=True),
                                          ["owner_supplied"], default_id="owner_supplied")
        new_sel = build_palette_selection(b, modeled_report(b, owner=True),
                                          ["owner_supplied"], default_id="owner_supplied")
        self.assertNotEqual(old_sel["brief_sha256"], new_sel["brief_sha256"])
        self.assertEqual(old_sel["palettes"], new_sel["palettes"])
        with self.assertRaisesRegex(ContractError, "stale brief identity"):
            freeze_plan(b, palette_selection=old_sel)
        f = freeze_plan(b, palette_selection=new_sel)
        self.assertEqual(f.packet["theme_domains"]["font_pair"], [PACK_ID])
        self.assertEqual(f.packet["theme_domains"]["palette_id"], ["owner_supplied"])
        self.assertNotIn("palette", f.packet["theme_domains"])
        self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
        first = f.eligible_choice_ids[0]
        chosen = resolve_choice(b, f, action(first, {"theme": {
            "font_pair": PACK_ID, "palette_id": "owner_supplied"}}))
        self.assertEqual(chosen["theme"]["palette"], new_sel["palettes"]["owner_supplied"])
        self.assertEqual(chosen["theme"]["font_pair"], PACK_ID)

    def test_font_pack_palette_subset_and_ornament_overrides_independent(self):
        b = _fonted(brief(True))
        b["constraints"]["allow_ornament"] = True
        selected = selection(b)
        whole = freeze_plan(b, palette_selection=selected)
        art = [c["id"] for c in whole.plan["choices"] if c["recipe"]["hero"]["variant"] == "ornament"]
        self.assertEqual(len(art), 2)
        f = freeze_plan(b, palette_selection=selected, eligible_choice_ids=[art[-1]])
        self.assertEqual(f.eligible_choice_ids, (art[-1],))
        self.assertEqual([x["id"] for x in f.packet["choices"]], [art[-1]])
        self.assertEqual(f.packet["theme_domains"]["font_pair"], [PACK_ID])
        self.assertEqual(f.packet["theme_domains"]["palette_id"], selected["ids"])
        self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
        unmodified = resolve_choice(b, f, action(art[-1]))
        changed = resolve_choice(b, f, action(art[-1], {
            "theme": {"palette_id": "art_dark", "font_pair": PACK_ID},
            "treatments": {"semantic_ornament": {"form": "fold", "repeats": 5, "relief": "layered"}},
        }))
        self.assertEqual(changed["theme"]["font_pair"], PACK_ID)
        self.assertEqual(changed["theme"]["palette"], selected["palettes"]["art_dark"])
        self.assertEqual(next(t for t in changed["treatments"] if t["id"] == "semantic_ornament")["knobs"],
                         {"form": "fold", "repeats": 5, "relief": "layered"})
        self.assertEqual(resolve_choice(b, f, action(art[-1])), unmodified)
        for invalid in (
            {"theme": {"palette_id": "not-approved"}},
            {"theme": {"palette": {"canvas": "#ffffff"}}},
            {"theme": {"palette_id": "art_dark", "font_pair": "system_editorial"}},
            {"treatments": {"semantic_ornament": {"repeats": 7}}},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ContractError):
                resolve_choice(b, f, action(art[-1], invalid))
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(art[0]))

    def test_prior_palette_selected_and_subset_exact_hashes_without_font_opt_in(self):
        # These four identities per case were independently captured from
        # exact palette-stage catalog ec8f6d88.../choice 27394e28..., before
        # this change. Existing tests pin older no-selection identities.
        base = brief()
        sel = build_palette_selection(base, modeled_report(base, owner=True),
                                      ["owner_supplied"], default_id="owner_supplied")
        owner = freeze_plan(base, palette_selection=sel)
        self.assertEqual((owner.plan_sha256, owner.packet_sha256, owner.identity_sha256,
                          owner.eligibility_sha256), (
            "907de134f7fa782e856a2d9a49cc4fb95baefa42257eaf8859d513873229d537",
            "5b3bc65fbdb7d2b40aa4708c57f5467828cc2d926c25385847bd7a9c87af033c",
            "f29078c9959e75aa57512f2a8b8c7affcafc23ccc4fedaa89d2010f6fe9440df",
            "32e8f074090866f06a5be44607dd1548d614ef7c3daa5b150664f88da15d0db3"))
        b = brief(True)
        b["constraints"]["allow_ornament"] = True
        sampled = freeze_plan(b, palette_selection=selection(b), eligible_choice_ids=["p1", "p3"])
        self.assertEqual((sampled.plan_sha256, sampled.packet_sha256, sampled.identity_sha256,
                          sampled.eligibility_sha256), (
            "2f52377c40230dd4e2fac33de5e90ff1d7cfcc3376dfe8c1f022b57eb8538d01",
            "835137e82c03ba4e751676aaa172eb20d65070b6390e80e702b3d1a808c8691c",
            "826cf9ca66de0970dbcdc7cd15b4fd94aef9500ff332b042337144971baa7a00",
            "c6d9997d268fa11b1598b3dd6fd4732da10e0390a18aa80e98fd6e7130681075"))


if __name__ == "__main__":
    unittest.main()

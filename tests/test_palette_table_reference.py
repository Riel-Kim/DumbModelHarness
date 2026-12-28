"""Requirement-bound response clarity; no expanded actor authority."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import unittest

from dmh import choice
from dmh.contract import ContractError
from test_choice import brief
from test_evaluation import fixture
from test_palette_choice import selection
from test_mixed_media_choice import mixed_fixture


CLARIFICATION = (" choices[].theme.palette_id is a read-only table reference. "
                 "Never set overrides.theme.palette_id unless theme_domains lists palette_id. "
                 "Use only listed nested override fields.")


def old_frame(new):
    """Recover only the previously observed historic packet text in memory.

    The old SHA/identity below were independently measured on the exact
    pre-clarification implementation; this does not rewrite persisted frames.
    """
    packet = new.packet
    if packet["response"].count(CLARIFICATION) != 1:
        raise AssertionError("expected one exact additive instruction")
    packet["response"] = packet["response"].replace(CLARIFICATION, "", 1)
    old_packet = choice.canonical_bytes(packet)
    digest = sha256(old_packet).hexdigest()
    identity = choice._bound_identity(new.brief_sha256, new.plan_sha256, digest,
                                      new.catalog_sha256, new.source_plan_sha256,
                                      new.eligibility_sha256, new.eligibility_mode)
    return replace(new, packet_bytes=old_packet, packet_sha256=digest, identity_sha256=identity)


class PaletteTableReferenceTests(unittest.TestCase):
    def test_legacy_no_requirements_packet_and_identity_exact(self):
        for b, kw, p, q, i in (
            (brief(), {},
             "eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
             "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038",
             "5110796a83a2b674e3cd345c06f0b4775061862d471a4641e7bb0b3696e4cca8"),
            (brief(True), {"palette_selection": selection(brief(True))},
             "144fad740b284d2d814577af7fa3d91e509542a5f6c0b01244fc27d9d86b4ef7",
             "10eb473e970c7075d63e744445d905ddbf033fdeeb1353b6d37ab88063c58b5c",
             "33ab4f700b492bdf82a572686fe188a05165d5d9b88ab81cf160f44c12e81957"),
        ):
            f = choice.freeze_plan(b, **kw)
            self.assertEqual((f.plan_sha256, f.packet_sha256, f.identity_sha256), (p, q, i))
            self.assertNotIn(CLARIFICATION, f.packet["response"])

    def test_bound_text_only_identity_changes_and_exact_historical_frame_still_checks(self):
        b, _, req = fixture()
        cases = (
            ({}, "6f68d06252964f17419dfc2daab8cf9e66c3dfa0d73bd8d95c22fb2a6e9d7aee",
             "d8a3b864898d76dc76bf4b4421d7de65ad5d15043e45a9eea376cb375e1ea85a",
             "f072a11afe0a2c0bdb4eb70ea11753a1f142d3e404bbbeeb819f070620e90415"),
            ({"eligible_choice_ids": ["p2"]}, "37045bb673c899e9c52b742e2820fb52c272784d9090b1b0ecad60f89d6d4720",
             "25b900f65c9d99f20df863e2819ed1d1f41f3694aa889fa76331bf978217add8",
             "b7cdfa10482ae2af02210191239f1e78f112d167363eed463305926e5ef6bcec"),
        )
        for kw, prior_plan, prior_packet, prior_identity in cases:
            f = choice.freeze_plan(b, requirements=req, **kw)
            old = old_frame(f)
            self.assertEqual((old.plan_sha256, old.packet_sha256, old.identity_sha256),
                             (prior_plan, prior_packet, prior_identity))
            self.assertNotEqual(f.packet_sha256, prior_packet)
            self.assertNotEqual(f.identity_sha256, prior_identity)
            self.assertEqual(f.plan_bytes, old.plan_bytes)
            self.assertEqual(f.eligibility_sha256, old.eligibility_sha256)
            a, z = f.packet, old.packet
            self.assertEqual(a.pop("response"), z.pop("response") + CLARIFICATION)
            self.assertEqual(a, z)
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(f.packet)), f.plan_bytes)
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(old.packet)), old.plan_bytes)
            self.assertNotIn("palette_id", old.packet["theme_domains"])
            self.assertNotIn("palette_id", f.packet["theme_domains"])
            card = f.plan["choices"][0]
            legal = choice.canonical_bytes({"choice_id": card["id"]})
            illegal = choice.canonical_bytes({"choice_id": card["id"], "overrides": {
                "theme": {"palette_id": f.packet["choices"][0]["theme"]["palette_id"]}}})
            for frame in (old, f):
                self.assertEqual(choice.resolve_choice(b, frame, legal, requirements=req), card["recipe"])
                with self.assertRaises(ContractError):
                    choice.resolve_choice(b, frame, illegal, requirements=req)
                stale = deepcopy(req)
                stale["copy"]["optional_ui_labels"].append("Not frozen")
                with self.assertRaises(ContractError):
                    choice.resolve_choice(b, frame, legal, requirements=stale)
            # Altering response text while retaining the original hashes is
            # not acceptance of an old frame's historically bound bytes.
            with self.assertRaises(ContractError):
                choice.resolve_choice(b, replace(f, packet_bytes=old.packet_bytes),
                                      legal, requirements=req)

    def test_approved_selection_domain_still_exact_authority_old_and_new(self):
        b, _, req = fixture()
        sel = selection(b)
        f = choice.freeze_plan(b, requirements=req, palette_selection=sel)
        old = old_frame(f)
        self.assertEqual(old.plan_sha256, "596b058d3b3955b25750ae3046bac92b54e3501e1c459633845cc3eee287c188")
        self.assertEqual(old.packet_sha256, "fc9f81e3739283fb9909ea038405e5b2c3c8b5d1a2388863f8f9faa18e3894c7")
        self.assertEqual(old.identity_sha256, "a2a45bb3461d07078332bbe819f64dc5f4987c33686c02cc8f4da833cc29c8ca")
        card = f.plan["choices"][0]
        for frame in (old, f):
            self.assertEqual(frame.packet["theme_domains"]["palette_id"], sel["ids"])
            legal = choice.canonical_bytes({"choice_id": card["id"], "overrides": {"theme": {"palette_id": "art_dark"}}})
            result = choice.resolve_choice(b, frame, legal, requirements=req)
            self.assertEqual(result["theme"]["palette"], sel["palettes"]["art_dark"])
            for theme in ({"palette_id": "unapproved"}, {"palette": {"accent": "#26583f"}}):
                rejected = choice.canonical_bytes({"choice_id": card["id"], "overrides": {"theme": theme}})
                with self.assertRaises(ContractError):
                    choice.resolve_choice(b, frame, rejected, requirements=req)

    def test_new_mixed_packet_has_same_clarity_and_locked_mask(self):
        b, _, req = mixed_fixture(True)
        f = choice.freeze_plan(b, requirements=req)
        self.assertTrue(f.eligible_choice_ids)
        self.assertIn(CLARIFICATION, f.packet["response"])
        self.assertIn("Mixed image_evidence_ids are locked", f.packet["response"])
        self.assertNotIn("palette_id", f.packet["theme_domains"])
        c = f.plan["choices"][0]
        value = choice.resolve_choice(b, f, choice.canonical_bytes({"choice_id": c["id"]}), requirements=req)
        self.assertEqual(value["adjacent"]["image_evidence_ids"], ["fold", "loop"])


if __name__ == "__main__":
    unittest.main()

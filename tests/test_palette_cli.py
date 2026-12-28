"""CLI palette report and controller approval transport; inert local fixtures."""
from __future__ import annotations

import contextlib
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dmh import cli, palette
from dmh.choice import canonical_bytes, freeze_plan, resolve_choice
from dmh.palette_selection import build_palette_selection
import test_cli as existing
from test_palette_choice import modeled_report


class PaletteCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.brief = self.root / "brief.json"
        self.pack = self.root / "pack"
        self.report = self.root / "report.json"
        self.approval = self.root / "approval.json"
        self.frame = self.root / "frame.json"
        self.response = self.root / "response.json"
        self.recipe = self.root / "recipe.json"
        self.roles = self.root / "roles.json"

    def run_raw(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([str(a) for a in argv])
        return rc, out.getvalue().encode("utf-8"), err.getvalue().encode("utf-8")

    def make_brief(self, image=False, *, font=False):
        b = existing._brief(image)
        if font:
            b["constraints"]["font_pack"] = "en_fraunces_dm"
        self.brief.write_bytes(canonical_bytes(b))
        return b

    def make_art(self):
        asset = self.pack / "assets/sample.png"
        asset.parent.mkdir(parents=True)
        raw = existing._png()
        asset.write_bytes(raw)
        # A second asset is declared in the brief, but intentionally not
        # present; the command must read only the explicitly selected one.
        return asset, raw, hashlib.sha256(raw).hexdigest()

    def make_receipt(self, b, report, ids=("art_light", "art_dark"), default="art_light"):
        selection = build_palette_selection(b, report, ids, default_id=default)
        data = {"schema": "dmh.palette_approval_input.v1",
                "selection": selection, "report": report}
        self.approval.write_bytes(canonical_bytes(data))
        return selection, data

    def freeze_raw(self, *extra):
        return self.run_raw("freeze", self.brief, "--frame-out", self.frame, *extra)

    def assert_refused_freeze(self, *extra):
        rc, out, err = self.freeze_raw(*extra)
        self.assertEqual(rc, 2)
        self.assertEqual(out, b"")
        self.assertEqual(json.loads(err)["status"], "fail")
        self.assertFalse(self.frame.exists())

    def test_actual_art_report_and_freeze_atomic_approved_roles(self):
        if not palette._safe_local_read_supported():
            self.skipTest("optional anchored raster read unavailable")
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("optional Pillow unavailable")
        b = self.make_brief(True)
        asset, raw, expected_hash = self.make_art()
        paths = set(p.relative_to(self.root) for p in self.root.rglob("*"))
        args = ("palette", self.brief, "--assets", self.pack,
                "--asset-id", "sample", "--expected-sha256", expected_hash)
        rc, out, err = self.run_raw(*args)
        self.assertEqual((rc, err), (0, b""), out)
        report = json.loads(out)
        self.assertEqual(out, canonical_bytes(report))
        self.assertEqual(report["status"], "available")
        self.assertEqual(report["asset"]["sha256"], expected_hash)
        self.assertTrue(report["asset"]["expected_sha256_matched"])
        self.assertEqual(report["sample"]["near_opaque_pixels"], 256)
        self.assertEqual(report["sample"]["swatches"]["primary_hue"]["hex"], "#466e8c")
        self.assertEqual(asset.read_bytes(), raw)
        self.assertEqual(set(p.relative_to(self.root) for p in self.root.rglob("*")), paths)
        self.assertEqual(self.run_raw(*args), (0, out, b""))
        self.report.write_bytes(out)
        chosen, _ = self.make_receipt(b, report)
        eligible = freeze_plan(b).eligible_choice_ids[0]
        expected = freeze_plan(b, eligible_choice_ids=[eligible], palette_selection=chosen)
        approval_raw = self.approval.read_bytes()
        with patch.object(palette, "_read_declared", side_effect=AssertionError("unexpected sample")):
            code, packet, err = self.freeze_raw("--eligible", eligible, "--palette-selection", self.approval)
            self.assertEqual((code, err), (0, b""))
            self.assertEqual(packet, expected.packet_bytes)
            self.assertEqual(self.frame.read_bytes(), cli._encode_frame(expected))
            self.assertEqual(cli._decode_frame(self.frame.read_bytes()), expected)
            actor = json.loads(packet)
            self.assertNotIn("report", actor["plan"]["palette_selection"])
            self.assertNotIn("palettes", actor["plan"]["palette_selection"])
            self.assertEqual(actor["palettes"], chosen["palettes"])
            self.assertEqual(actor["theme_domains"]["palette_id"], chosen["ids"])
            self.assertNotIn(str(self.root), packet.decode("utf-8"))
            self.response.write_bytes(canonical_bytes({"choice_id": eligible,
                                                       "overrides": {"theme": {"palette_id": "art_dark"}}}))
            code, outcome, err = self.run_raw("resolve", self.brief, self.frame, self.response,
                                               "--recipe-out", self.recipe)
            self.assertEqual((code, err), (0, b""))
            self.assertFalse(json.loads(outcome)["verified_delivery"])
            self.assertEqual(json.loads(self.recipe.read_bytes()),
                             resolve_choice(b, expected, self.response.read_bytes()))
            self.assertEqual(json.loads(self.recipe.read_bytes())["theme"]["palette"],
                             chosen["palettes"]["art_dark"])
            bad = self.root / "bad-recipe"
            self.response.write_bytes(canonical_bytes({"choice_id": eligible,
                                                       "overrides": {"theme": {"palette": {"accent": "#123456"}}}}))
            code, outcome, _ = self.run_raw("resolve", self.brief, self.frame, self.response,
                                             "--recipe-out", bad)
            self.assertEqual(code, 2)
            self.assertFalse(bad.exists())
            self.response.write_bytes(canonical_bytes({"choice_id": eligible}))
            repair = self.root / "repair"
            code, _, err = self.run_raw("resolve", self.brief, self.frame, self.response,
                                         "--recipe-out", repair)
            self.assertEqual((code, err), (0, b""))
            self.assertEqual(json.loads(repair.read_bytes())["theme"]["palette"],
                             chosen["palettes"]["art_light"])
        self.assertEqual(self.approval.read_bytes(), approval_raw)
        self.assertEqual(self.report.read_bytes(), out)
        self.assertEqual(asset.read_bytes(), raw)
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))
        wrong = self.run_raw("palette", self.brief, "--assets", self.pack,
                             "--asset-id", "sample", "--expected-sha256", "0" * 64)
        self.assertEqual(wrong[0], 3)
        self.assertEqual(wrong[2], b"")
        failed = json.loads(wrong[1])
        self.assertEqual(failed["reason"], "expected_asset_sha256_mismatch")
        self.assertIsNone(failed["sample"])
        self.assertEqual(failed["suggestions"], [])

    def test_no_automatic_sampling_or_optional_decoder_fallback_and_explicit_flags(self):
        self.make_brief(True)
        with patch.object(palette, "_read_declared", side_effect=AssertionError("unexpected sample")):
            rc, out, err = self.run_raw("palette", self.brief)
            self.assertEqual((rc, err), (3, b""))
            self.assertEqual(json.loads(out)["reason"], "explicit_asset_id_and_pack_root_required")
            with patch.dict(sys.modules, {"PIL": None}):
                rc, out, err = self.run_raw("palette", self.brief, "--assets", self.pack,
                                            "--asset-id", "sample", "--expected-sha256", "a" * 64)
            self.assertEqual((rc, err), (3, b""))
            self.assertEqual(json.loads(out)["reason"], "pillow_unavailable")
            self.assertIsNone(json.loads(out)["sample"])
            rc, out, err = self.run_raw("palette", self.brief, "--assets", self.pack,
                                        "--asset-id", "not-declared", "--expected-sha256", "a" * 64)
            self.assertEqual((rc, err), (3, b""))
            self.assertEqual(json.loads(out)["reason"], "asset_id_not_declared")
            code, out, err = self.run_raw("palette", self.brief, "--assets", self.pack)
            self.assertEqual((code, err), (2, b""))
            self.assertEqual(json.loads(out)["status"], "fail")
            code, out, err = self.run_raw("palette", self.brief, "--theme-roles", self.roles,
                                          "--asset-id", "sample")
            self.assertEqual((code, err), (2, b""))
            self.assertEqual(json.loads(out)["status"], "fail")
            self.make_brief(False)
            rc, out, err = self.run_raw("palette", self.brief)
            self.assertEqual((rc, err), (3, b""))
            self.assertEqual(json.loads(out)["reason"], "no_permitted_media")
        self.assertFalse(self.frame.exists())

    def test_explicit_owner_palette_file_unchanged_and_invalid_not_replaced(self):
        b = self.make_brief(False)
        roles = {k: v.upper() for k, v in existing._recipe()["theme"]["palette"].items()}
        self.roles.write_bytes(canonical_bytes(roles))
        with patch.object(palette, "_read_declared", side_effect=AssertionError("unexpected sample")):
            rc, out, err = self.run_raw("palette", self.brief, "--theme-roles", self.roles)
            self.assertEqual((rc, err), (0, b""))
            r = json.loads(out)
            self.assertEqual(out, canonical_bytes(r))
            self.assertEqual(r["status"], "explicit_theme")
            self.assertEqual(r["suggestions"][0]["palette"], roles)
            self.assertIsNone(r["asset"])
            self.assertIsNone(r["sample"])
            self.assertFalse(r["theme_applied"])
            self.assertEqual(self.roles.read_bytes(), canonical_bytes(roles))
            self.roles.write_bytes(b'{"ink":"#111111"}')
            code, out, err = self.run_raw("palette", self.brief, "--theme-roles", self.roles)
            self.assertEqual((code, err), (3, b""))
            self.assertEqual(json.loads(out)["suggestions"], [])
            self.roles.write_bytes(b"null")
            code, out, err = self.run_raw("palette", self.brief, "--theme-roles", self.roles)
            self.assertEqual((code, err), (2, b""))
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))

    def test_legacy_freeze_without_option_keeps_exact_packet_and_frame_no_sampling(self):
        b = self.make_brief(True)
        expected = freeze_plan(b)
        with patch.object(palette, "_read_declared", side_effect=AssertionError("unexpected sample")), \
                patch("dmh.palette_selection.build_palette_selection", side_effect=AssertionError("no opt-in")):
            code, packet, err = self.freeze_raw()
            self.assertEqual((code, err), (0, b""))
            self.assertEqual(packet, expected.packet_bytes)
            self.assertEqual(self.frame.read_bytes(), cli._encode_frame(expected))
            self.assertNotIn("palette_selection", json.loads(packet)["plan"])
            self.assertIn("palette", json.loads(packet)["theme_domains"])
            self.assertEqual(cli._decode_frame(self.frame.read_bytes()), expected)
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))

    def test_malformed_stale_or_inconsistent_controller_receipt_refuses_before_packet(self):
        b = self.make_brief(True)
        _, receipt = self.make_receipt(b, modeled_report(b))
        original = canonical_bytes(receipt)
        for kind in ("schema", "extra", "report_changed", "unpinned", "wrong_default",
                     "palette_changed", "report_digest", "brief_digest", "unapproved_extra",
                     "duplicate", "nonfinite"):
            r = deepcopy(receipt)
            if kind == "schema":
                r["schema"] = "unknown"
            elif kind == "extra":
                r["unapproved"] = True
            elif kind == "report_changed":
                r["report"]["asset"]["sha256"] = "b" * 64
            elif kind == "unpinned":
                r["report"]["asset"]["expected_sha256_matched"] = None
            elif kind == "wrong_default":
                r["selection"]["default_id"] = "unknown"
            elif kind == "palette_changed":
                r["selection"]["palettes"]["art_light"]["accent"] = "#000000"
            elif kind == "report_digest":
                r["selection"]["source"]["report_sha256"] = "b" * 64
            elif kind == "brief_digest":
                r["selection"]["brief_sha256"] = "b" * 64
            elif kind == "unapproved_extra":
                r["selection"]["palettes"]["unexpected"] = r["selection"]["palettes"]["art_light"]
            if kind == "duplicate":
                data = b'{"schema":"dmh.palette_approval_input.v1","schema":"other","report":{},"selection":{}}'
            elif kind == "nonfinite":
                data = b'{"schema":"dmh.palette_approval_input.v1","report":NaN,"selection":{}}'
            else:
                data = canonical_bytes(r)
            with self.subTest(kind=kind):
                self.approval.write_bytes(data)
                self.assert_refused_freeze("--palette-selection", self.approval)
                self.assertEqual(self.approval.read_bytes(), data)
        self.approval.write_bytes(original)
        stale = deepcopy(b)
        stale["copy"]["headline"] += " changed"
        self.brief.write_bytes(canonical_bytes(stale))
        self.assert_refused_freeze("--palette-selection", self.approval)
        self.assertEqual(self.approval.read_bytes(), original)
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(stale))

    def test_receipt_readback_drift_and_existing_destination_no_actor_packet(self):
        b = self.make_brief(True)
        self.make_receipt(b, modeled_report(b))
        approval = self.approval.read_bytes()
        old_read = cli._read_regular
        reads = 0

        def changed_read(path, limit):
            nonlocal reads
            raw = old_read(path, limit)
            if path == self.approval:
                reads += 1
                if reads > 1:
                    return raw + b" "
            return raw
        with patch.object(cli, "_read_regular", side_effect=changed_read):
            self.assert_refused_freeze("--palette-selection", self.approval)
        self.assertGreaterEqual(reads, 2)
        self.assertEqual(self.approval.read_bytes(), approval)
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))
        self.assertEqual(list(self.root.glob(".dmh-publish-*")), [])
        sentinel = b"controller owned existing frame"
        self.frame.write_bytes(sentinel)
        rc, out, err = self.freeze_raw("--palette-selection", self.approval)
        self.assertEqual((rc, out), (2, b""))
        self.assertEqual(json.loads(err)["status"], "fail")
        self.assertEqual(self.frame.read_bytes(), sentinel)

    def test_font_opt_in_gate_unchanged_with_approved_owner_palette(self):
        from dmh import font_pack as fp
        b = self.make_brief(False, font=True)
        self.roles.write_bytes(canonical_bytes(existing._recipe()["theme"]["palette"]))
        # Reporting only colours does not attest font presence/bytes and never
        # needs a font pack read. The existing freeze gate still requires it.
        with patch.object(fp, "verify_font_pack") as verifier:
            rc, out, err = self.run_raw("palette", self.brief, "--theme-roles", self.roles)
            self.assertEqual((rc, err), (0, b""))
            verifier.assert_not_called()
        report = json.loads(out)
        chosen, _ = self.make_receipt(b, report, ("owner_supplied",), "owner_supplied")
        self.assert_refused_freeze("--palette-selection", self.approval)
        font_root, files = existing.FontCustodyCLITests.fixture_pack(self)
        expected = freeze_plan(b, palette_selection=chosen)
        rc, out, err = self.freeze_raw("--palette-selection", self.approval, "--font-pack-root", font_root)
        self.assertEqual((rc, err), (0, b""))
        self.assertEqual(out, expected.packet_bytes)
        packet = json.loads(out)
        self.assertEqual(packet["theme_domains"]["font_pair"], [fp.PACK_ID])
        self.assertEqual(packet["theme_domains"]["palette_id"], ["owner_supplied"])
        self.assertNotIn(str(font_root), out.decode("utf-8"))
        self.assertEqual(cli._decode_frame(self.frame.read_bytes()), expected)
        self.assertEqual({p: (font_root / p).read_bytes() for p in files}, files)
        # The same explicit root remains refused on an ordinary non-opted-in
        # brief, even if a legitimate separate palette receipt is supplied.
        self.frame.unlink()
        b = self.make_brief(False)
        r = modeled_report(b, owner=True)
        self.make_receipt(b, r, ("owner_supplied",), "owner_supplied")
        with patch.object(fp, "verify_font_pack") as verifier:
            self.assert_refused_freeze("--palette-selection", self.approval, "--font-pack-root", font_root)
            verifier.assert_not_called()

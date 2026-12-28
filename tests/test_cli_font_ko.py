"""Generic CLI custody for fixed English and Korean font packs.

Temporary authored byte stand-ins test custody only; the optional real KO
integration uses the operator-supplied original pack. No font execution,
installation, download, browser launch or actual glyph/visual quality claim.
"""
from __future__ import annotations

from copy import deepcopy
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dmh import cli, font_pack as fp
from dmh.choice import canonical_bytes, freeze_plan, resolve_choice
from dmh.contract import ContractError
from dmh.palette_selection import build_palette_selection
from test_cli import _fonted_brief
from test_font_ko_contract_choice import _korean
from test_palette_choice import modeled_report


class SelectedManifestPayloadTests(unittest.TestCase):
    def test_exact_selected_manifest_en_legacy_and_ko_without_fixed_count(self):
        for pack, brief, required_name in ((fp.PACK_ID, _fonted_brief(), "_REQUIRED"),
                                           (fp.KO_PACK_ID, _korean(), "_KO_REQUIRED")):
            with self.subTest(pack=pack):
                manifest = fp.get_font_pack_manifest(pack)
                standins = []
                for i, original in enumerate(manifest.files):
                    data = f"local custody fixture {pack} {i}".encode()
                    asset = fp.Asset(original.path, len(data), hashlib.sha256(data).hexdigest())
                    standins.append(fp.AssetBytes(asset, data))
                assets = tuple(i.asset for i in standins)
                result = fp.PackCheck("verified_pack_bytes", "synthetic custody control", tuple(standins))
                with patch.object(fp, required_name, assets), \
                        patch.object(fp, "verify_font_pack", return_value=result) as verify:
                    files, record = cli._font_payload(brief, "/operator/pack")
                    expected = {"pack_id": pack, "license_id": manifest.license_id,
                                "files": [{"path": "fonts/" + f.asset.path, "bytes": f.asset.size,
                                           "sha256": f.asset.sha256} for f in standins],
                                "verified_pack_bytes": True, "coverage": "measured_codepoints",
                                "browser_loaded": "UNOBSERVED", "browser_glyphs": "UNOBSERVED"}
                    self.assertEqual(record, expected)
                    self.assertEqual(files, {"fonts/" + f.asset.path: f.data for f in standins})
                    verify.assert_called_once_with(pack, "/operator/pack", locale=brief["locale"])
                    self.assertEqual(len(files), 5 if pack == fp.PACK_ID else 2)
                    for bad in (tuple(standins[:1]), tuple(reversed(standins)),
                                (fp.AssetBytes(standins[0].asset, b"wrong"), *standins[1:])):
                        verify.return_value = fp.PackCheck("verified_pack_bytes", "bad control", bad)
                        with self.assertRaisesRegex(ContractError, "exact complete manifest"):
                            cli._font_payload(brief, "/operator/pack")
                # A verifier returning the other pack is never a fallback.
                wrong = fp.get_font_pack_manifest(fp.KO_PACK_ID if pack == fp.PACK_ID else fp.PACK_ID)
                bogus = fp.PackCheck("verified_pack_bytes", "wrong pack",
                                     tuple(fp.AssetBytes(a, b"x") for a in wrong.files))
                with patch.object(fp, "verify_font_pack", return_value=bogus):
                    with self.assertRaisesRegex(ContractError, "exact complete manifest"):
                        cli._font_payload(brief, "/operator/pack")
        mismatch = _korean()
        mismatch["constraints"]["font_pack"] = fp.PACK_ID
        with patch.object(fp, "verify_font_pack") as verify:
            with self.assertRaisesRegex(ContractError, "unknown_pack_or_wrong_locale"):
                cli._font_payload(mismatch, "/operator/pack")
            verify.assert_not_called()


class KoreanFontCLITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.brief = self.root / "brief.json"
        self.recipe = self.root / "recipe.json"
        self.frame = self.root / "frame"
        self.response = self.root / "response.json"
        self.approval = self.root / "approval.json"
        self.out = self.root / "candidate"

    def run_raw(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([str(x) for x in argv])
        return rc, out.getvalue().encode("utf-8"), err.getvalue().encode("utf-8")

    def write_brief(self):
        b = _korean()
        self.brief.write_bytes(canonical_bytes(b))
        return b

    def write_recipe(self, b):
        f = freeze_plan(b)
        r = f.plan["choices"][0]["recipe"]
        self.recipe.write_bytes(canonical_bytes(r))
        return r

    def fixture_pack(self):
        if not fp._supports_anchored_open():
            self.skipTest("anchored local reads unavailable")
        root = self.root / "local-ko-pack"
        manifest = fp.get_font_pack_manifest(fp.KO_PACK_ID)
        standins, paths = [], {}
        for i, entry in enumerate(manifest.files):
            data = f"owned synthetic Korean custody stand-in {i}, not the actual font or notice".encode()
            p = root / entry.path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            paths[entry.path] = data
            standins.append(fp.Asset(entry.path, len(data), hashlib.sha256(data).hexdigest()))
        (root / "unrelated.txt").write_bytes(b"not listed by either font manifest")
        patcher = patch.object(fp, "_KO_REQUIRED", tuple(standins))
        patcher.start()
        self.addCleanup(patcher.stop)
        return root, paths

    def build(self, root):
        rc, out, err = self.run_raw("build", self.brief, self.recipe, "--out", self.out,
                                    "--font-pack-root", root)
        self.assertEqual(err, b"")
        return rc, json.loads(out)

    def check_auto(self):
        with patch("dmh.browser.browser_check", side_effect=AssertionError("fonted browser must remain held")):
            rc, out, err = self.run_raw("check", self.brief, self.recipe, "--page",
                                        self.out / "index.html", "--browser", "auto")
        self.assertEqual(err, b"")
        return rc, json.loads(out)

    def assert_pack_output(self, source_files, result):
        self.assertEqual(result["fonts"]["pack_id"], fp.KO_PACK_ID)
        self.assertEqual(result["fonts"]["license_id"], "OFL-1.1")
        self.assertEqual(result["fonts"]["files"],
                         [{"path": "fonts/" + p, "bytes": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()} for p, data in source_files.items()])
        self.assertEqual(result["fonts"]["browser_loaded"], "UNOBSERVED")
        self.assertEqual(result["fonts"]["browser_glyphs"], "UNOBSERVED")
        self.assertFalse(result["verified_delivery"])
        self.assertEqual({str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file()},
                         {"index.html", "receipt.json", *("fonts/" + p for p in source_files)})
        for p, raw in source_files.items():
            self.assertEqual((self.out / "fonts" / p).read_bytes(), raw)

    def test_ko_palette_freeze_resolve_build_check_exact_two_file_scope(self):
        b = self.write_brief()
        source_root, paths = self.fixture_pack()
        report = modeled_report(b, owner=True)
        selection = build_palette_selection(b, report, ["owner_supplied"], default_id="owner_supplied")
        approval = {"schema": "dmh.palette_approval_input.v1", "selection": selection, "report": report}
        self.approval.write_bytes(canonical_bytes(approval))
        expected = freeze_plan(b, palette_selection=selection)
        # No root means no actor packet, even with a valid palette approval.
        code, out, err = self.run_raw("freeze", self.brief, "--frame-out", self.frame,
                                      "--palette-selection", self.approval)
        self.assertEqual((code, out), (2, b""))
        self.assertIn(b"font pack unavailable", err)
        self.assertFalse(self.frame.exists())
        code, out, err = self.run_raw("plan", self.brief, "--font-pack-root", source_root)
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(json.loads(out), freeze_plan(b).plan)
        code, out, err = self.run_raw("freeze", self.brief, "--frame-out", self.frame,
                                      "--font-pack-root", source_root, "--palette-selection", self.approval)
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(out, expected.packet_bytes)
        self.assertEqual(self.frame.read_bytes(), cli._encode_frame(expected))
        packet = json.loads(out)
        self.assertEqual(packet["theme_domains"]["font_pair"], [fp.KO_PACK_ID])
        self.assertEqual(packet["theme_domains"]["palette_id"], ["owner_supplied"])
        self.assertNotIn(str(source_root), out.decode("utf-8"))
        self.response.write_bytes(canonical_bytes({"choice_id": expected.eligible_choice_ids[0],
                                                   "overrides": {"theme": {"palette_id": "owner_supplied"}}}))
        with patch.object(fp, "verify_font_pack", side_effect=AssertionError("resolve must not read fonts")):
            code, out, err = self.run_raw("resolve", self.brief, self.frame, self.response,
                                          "--recipe-out", self.recipe)
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(json.loads(self.recipe.read_bytes()), resolve_choice(b, expected, self.response.read_bytes()))
        self.assertEqual(json.loads(self.recipe.read_bytes())["theme"]["font_pair"], fp.KO_PACK_ID)
        self.assertEqual(json.loads(self.recipe.read_bytes())["theme"]["palette"], selection["palettes"]["owner_supplied"])
        recipe_before = self.recipe.read_bytes()
        code, result = self.build(source_root)
        self.assertEqual(code, 0, result)
        self.assert_pack_output(paths, result)
        receipt = json.loads((self.out / "receipt.json").read_bytes())
        self.assertEqual(receipt["fonts"], result["fonts"])
        self.assertEqual(receipt["source_comparison"],
                         "brief_recipe_referenced_assets_and_fonts_equal_before_receipt_publication")
        code, check = self.check_auto()
        self.assertEqual(code, 3, check)
        self.assertEqual(check["rendered"], "UNOBSERVED")
        self.assertEqual(check["receipt"]["status"], "PASS")
        self.assertEqual(check["fonts"], result["fonts"])
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))
        self.assertEqual(self.recipe.read_bytes(), recipe_before)
        self.assertEqual(self.approval.read_bytes(), canonical_bytes(approval))
        self.assertEqual({p: (source_root / p).read_bytes() for p in paths}, paths)

    def test_ko_source_drift_and_output_recheck_fail_before_receipt_publication(self):
        b = self.write_brief()
        self.write_recipe(b)
        source_root, paths = self.fixture_pack()
        notice = source_root / "wanted/OFL.txt"
        original_compile = cli.compile_page

        def compile_and_mutate(*args):
            result = original_compile(*args)
            notice.write_bytes(b"owned fixture changed before publication")
            return result
        with patch.object(cli, "compile_page", side_effect=compile_and_mutate):
            rc, _ = self.build(source_root)
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())
        # Restore only this intentionally modified temporary test fixture.
        notice.write_bytes(paths["wanted/OFL.txt"])
        verify = fp.verify_font_pack

        def refuse_output(pack_id, root, *, locale):
            self.assertEqual((pack_id, locale), (fp.KO_PACK_ID, "ko"))
            if root is not None and Path(root) == self.out / "fonts":
                return fp.PackCheck("unavailable", "synthetic output readback refusal")
            return verify(pack_id, root, locale=locale)
        with patch.object(fp, "verify_font_pack", side_effect=refuse_output):
            rc, _ = self.build(source_root)
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())
        self.assertFalse(any(p.name.startswith(".dmh-stage-") for p in self.root.iterdir()))
        self.assertEqual({p: (source_root / p).read_bytes() for p in paths}, paths)
        self.assertEqual(self.brief.read_bytes(), canonical_bytes(b))

    def test_ko_tampered_output_or_receipt_refused_and_marker_stage_held(self):
        b = self.write_brief()
        self.write_recipe(b)
        source_root, paths = self.fixture_pack()
        rc, result = self.build(source_root)
        self.assertEqual(rc, 0, result)
        for rel, original in paths.items():
            with self.subTest(rel=rel):
                p = self.out / "fonts" / rel
                p.write_bytes(b"!" * len(original))
                code, _ = self.check_auto()
                self.assertEqual(code, 2)
                p.write_bytes(original)
        receipt_path = self.out / "receipt.json"
        raw_receipt = receipt_path.read_bytes()
        rec = json.loads(raw_receipt)
        rec["fonts"]["pack_id"] = fp.PACK_ID
        receipt_path.write_bytes(canonical_bytes(rec))
        code, _ = self.check_auto()
        self.assertEqual(code, 2)
        receipt_path.write_bytes(raw_receipt)
        code, checked = self.check_auto()
        self.assertEqual(code, 3, checked)
        self.assertEqual(checked["receipt"]["status"], "PASS")
        # Generic marker refusal remains independent of the selected pack.
        from dmh.project import START_MARKER, END_MARKER
        source = self.root / "original.html"
        original = b"<!doctype html><html><body>" + START_MARKER + b"old" + END_MARKER + b"</body></html>"
        source.write_bytes(original)
        candidate = self.root / "region.html"
        with patch.object(cli, "stage_project", side_effect=AssertionError("fonted marker staging must refuse")):
            code, out, err = self.run_raw("stage-region", self.brief, self.recipe, "--source", source,
                                           "--expected-source-sha256", hashlib.sha256(original).hexdigest(),
                                           "--candidate-out", candidate)
        self.assertEqual((code, err), (2, b""))
        self.assertIn("marker staging", json.loads(out)["error"])
        self.assertFalse(candidate.exists())
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual({p: (source_root / p).read_bytes() for p in paths}, paths)

    @unittest.skipUnless(os.environ.get("DMH_TEST_KO_FONT_PACK_ROOT"), "optional operator-supplied original KO pack")
    def test_real_exact_ko_pack_cli_source_and_output_bytes(self):
        root = os.environ["DMH_TEST_KO_FONT_PACK_ROOT"]
        b = self.write_brief()
        before = fp.verify_font_pack(fp.KO_PACK_ID, root, locale="ko")
        self.assertEqual(before.status, "verified_pack_bytes", before.reason)
        manifest = fp.get_font_pack_manifest(fp.KO_PACK_ID)
        self.assertEqual(tuple(x.asset for x in before.files), manifest.files)
        self.assertEqual(len(before.files), 2)
        self.assertEqual(sum(len(x.data) for x in before.files), 1293686)
        source_files = {x.asset.path: x.data for x in before.files}
        f = freeze_plan(b)
        self.recipe.write_bytes(canonical_bytes(f.plan["choices"][0]["recipe"]))
        rc, packet, err = self.run_raw("freeze", self.brief, "--frame-out", self.frame, "--font-pack-root", root)
        self.assertEqual((rc, err), (0, b""))
        self.assertEqual(packet, f.packet_bytes)
        self.assertEqual(self.frame.read_bytes(), cli._encode_frame(f))
        self.assertNotIn(str(root), packet.decode())
        rc, result = self.build(root)
        self.assertEqual(rc, 0, result)
        self.assert_pack_output(source_files, result)
        self.assertEqual(result["fonts"]["files"][0]["bytes"], 1289292)
        self.assertEqual(result["fonts"]["files"][0]["sha256"],
                         "4259e7e9a172e634c2cb419d793b84148990316341e910443e5d10965b2c8f16")
        self.assertEqual(result["fonts"]["files"][1]["bytes"], 4394)
        self.assertEqual(result["fonts"]["files"][1]["sha256"],
                         "db345ad0216d0b73ba5dd3a540507281da6695f234e0a4e70cf2e1a8f30d4331")
        code, checked = self.check_auto()
        self.assertEqual(code, 3, checked)
        self.assertEqual(checked["receipt"]["status"], "PASS")
        self.assertEqual(checked["fonts"], result["fonts"])
        self.assertEqual(checked["render_status"], "UNOBSERVED")
        self.assertEqual(fp.verify_font_pack(fp.KO_PACK_ID, root, locale="ko"), before)

"""New explicit EN display profiles; no implicit font selection or render claim."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import contextlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dmh import catalog, cli, font_css as css, font_pack as fp
from dmh.checks import static_check
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.compiler import compile_page
from dmh.contract import ContractError, gallery_rail_brief_eligible, validate_brief, validate_recipe
from dmh.evaluation import semantic_check
from test_choice import action, brief
from test_compiler import _without_standalone_canvas_style
from test_font_ko_contract_choice import _korean
from test_gallery_rail_choice import rail_fixture
from test_intake import _req

_NEW = (fp.SPACE_PACK_ID, fp.BODONI_PACK_ID)
_DATA = {
    fp.SPACE_PACK_ID: (
        "space_grotesk_bold", "Space Grotesk", "DMH Space Grotesk", "sans-serif",
        "space-grotesk/SpaceGrotesk_700Bold.ttf", 86516,
        "8fb63865c6afd083723dc1775548306b7751f20397bebcb79646032c598c81b9",
        "space-grotesk/OFL.txt", 4495,
        "564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72",
        402, 61, "95af81f2a280ce3292bc39cb3c8b97714f3806dc466c80108907b0af244f81a8",
    ),
    fp.BODONI_PACK_ID: (
        "bodoni_moda_bold", "Bodoni Moda", "DMH Bodoni Moda", "serif",
        "bodoni-moda/BodoniModa_700Bold.ttf", 58808,
        "f26374b280320932c130f6f2f53c36f63db926b847f061dc8b5829a60ec7b0a9",
        "bodoni-moda/OFL.txt", 4400,
        "931dfe2e0cd3c9443295f5c1d754b8a8403bf060df50c1d5900267ade83d0046",
        377, 49, "4b852fb5a00e0531830259c270d341b5a91fabd7f2c1e7eeb55b77c392d98614",
    ),
}


def _fonted(pack, media=False):
    b = brief(media)
    b["constraints"]["font_pack"] = pack
    return b


def _requirements(b):
    q = _req(b)
    q["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                      shared_static_profile="static-local-raster-font-r1",
                      font_pack=b["constraints"]["font_pack"])
    return q


class NewDisplayPackTests(unittest.TestCase):
    def test_manifest_exact_faces_notices_roles_and_source_limits(self):
        self.assertEqual(fp.PACK_IDS, frozenset((fp.PACK_ID, fp.KO_PACK_ID, *_NEW)))
        for pack, row in _DATA.items():
            with self.subTest(pack=pack):
                ident, family, _, _, path, size, digest, notice, nsize, ndigest, *_ = row
                m = fp.get_font_pack_manifest(pack)
                self.assertEqual((m.pack_id, m.locale, m.license_id, m.format),
                                 (pack, "en", "OFL-1.1", "truetype"))
                self.assertIsNone(m.source_commit)
                self.assertEqual(m.source_files, ())
                f = m.faces[0]
                self.assertEqual((f.id, f.family.name, f.weight, f.roles, f.style),
                                 (ident, family, 700, ("display",), "normal"))
                self.assertEqual(f.file, fp.Asset(path, size, digest))
                self.assertEqual(f.family.notice, fp.Asset(notice, nsize, ndigest))
                self.assertEqual(m.faces[1:], fp.FACES[1:])
                self.assertEqual(m.files, (f.file, fp.FACES[1].file, fp.FACES[2].file,
                                           f.family.notice, fp.FACES[1].family.notice))
                self.assertEqual(m.role_weights, (("display", 700), ("body", 400),
                                                 ("emphasis", 700), ("action", 700), ("label", 700)))
                self.assertEqual(len({a.path for a in m.files}), 5)

    def test_independently_measured_common_scalar_identity(self):
        for pack, row in _DATA.items():
            with self.subTest(pack=pack):
                count, nr, digest = row[-3:]
                ranges = fp.get_font_pack_manifest(pack).coverage_ranges
                self.assertEqual(len(ranges), nr)
                self.assertTrue(all(0 <= a <= b <= 0x10FFFF for a, b in ranges))
                self.assertTrue(all(x[1] + 1 < y[0] for x, y in zip(ranges, ranges[1:])))
                points = sorted({c for a, b in ranges for c in range(a, b + 1)})
                self.assertEqual(len(points), count)
                self.assertEqual(sha256(",".join(map(str, points)).encode("ascii")).hexdigest(), digest)
                self.assertEqual(fp.font_pack_coverage(pack, "".join(map(chr, points))),
                                 "measured_codepoints")
                self.assertEqual(fp.font_pack_coverage(pack, "\t\r\n"), "measured_codepoints")
                self.assertEqual(fp.font_pack_coverage(pack, "Café — €12 “sample”"), "measured_codepoints")
                for char in ("가", "힣"):
                    self.assertEqual(fp.font_pack_coverage(pack, char), "known_missing")
                for char in ("☕", "\u1100", "\u00AD"):
                    self.assertEqual(fp.font_pack_coverage(pack, char), "unmeasured")
        self.assertEqual(fp.font_pack_coverage(fp.SPACE_PACK_ID, "→"), "measured_codepoints")
        self.assertEqual(fp.font_pack_coverage(fp.BODONI_PACK_ID, "→"), "unmeasured")
        self.assertEqual(fp.font_pack_coverage(fp.PACK_ID, "→"), "unmeasured")

    def test_canonical_local_css_exact_three_face_declarations(self):
        for pack, row in _DATA.items():
            with self.subTest(pack=pack):
                ident, _, alias, fallback, path, *_ = row
                expected = (
                    '\n@font-face {font-family:"' + alias + '";src:url("fonts/' + path +
                    '") format("truetype");font-style:normal;font-weight:700;font-display:swap;}\n'
                    '@font-face {font-family:"DMH DM Sans";src:url("fonts/dm-sans/DMSans_400Regular.ttf")'
                    ' format("truetype");font-style:normal;font-weight:400;font-display:swap;}\n'
                    '@font-face {font-family:"DMH DM Sans";src:url("fonts/dm-sans/DMSans_700Bold.ttf")'
                    ' format("truetype");font-style:normal;font-weight:700;font-display:swap;}\n'
                )
                self.assertEqual(css.font_style_text(pack), expected)
                self.assertEqual(css.font_style_block(pack),
                                 '<style data-dmh-font-pack="' + pack + '">' + expected + "</style>\n")
                self.assertEqual(css.font_aliases(pack), ("DMH DM Sans", alias))
                self.assertEqual(css.font_stacks(pack), ('"DMH DM Sans",sans-serif', '"' + alias + '",' + fallback))
                self.assertEqual(css.font_face_paths(pack),
                                 tuple("fonts/" + f.file.path for f in fp.get_font_pack_manifest(pack).faces))
                self.assertEqual(css.font_role_weights(pack), fp.get_font_pack_manifest(pack).role_weights)
        for value in (None, [fp.SPACE_PACK_ID], "https://example.invalid/font.ttf", "en_space"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                css.font_style_text(value)

    def test_owner_locale_and_literal_coverage_gate_without_model_fallback(self):
        for pack in _NEW:
            b = _fonted(pack)
            self.assertEqual(validate_brief(b)["constraints"]["font_pack"], pack)
            bad = deepcopy(b)
            bad["locale"] = "ko"
            with self.assertRaisesRegex(ContractError, "requires an English brief"):
                validate_brief(bad)
            for literal, reason in (("가", "known missing"), ("☕", "unmeasured")):
                bad = deepcopy(b)
                bad["copy"]["headline"] = literal
                before = deepcopy(bad)
                with self.assertRaisesRegex(ContractError, "native font pack coverage refused: " + reason):
                    validate_brief(bad)
                self.assertEqual(bad, before)
            for value in ("en_space", None, True, [pack], "fonts/other.ttf"):
                bad = deepcopy(b)
                bad["constraints"]["font_pack"] = value
                with self.subTest(pack=pack, value=value), self.assertRaises(ContractError):
                    validate_brief(bad)
        space = _fonted(fp.SPACE_PACK_ID)
        space["copy"]["headline"] = "Next →"
        self.assertEqual(validate_brief(space)["copy"]["headline"], "Next →")
        space["constraints"]["font_pack"] = fp.BODONI_PACK_ID
        with self.assertRaisesRegex(ContractError, "coverage refused: unmeasured"):
            validate_brief(space)

    def test_generic_choices_keep_shape_and_lock_only_owner_pack(self):
        for pack in _NEW:
            other = fp.BODONI_PACK_ID if pack == fp.SPACE_PACK_ID else fp.SPACE_PACK_ID
            for media in (False, True):
                b = _fonted(pack, media)
                before = deepcopy(b)
                expected = catalog.plan(brief(media))
                for card in expected["choices"]:
                    card["recipe"]["theme"]["font_pair"] = pack
                f = freeze_plan(b)
                self.assertEqual(f.plan, expected)
                self.assertEqual(f.packet["theme_domains"]["font_pair"], [pack])
                self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
                self.assertLessEqual(len(f.packet["choices"]), 5)
                for key in f.eligible_choice_ids:
                    chosen = resolve_choice(b, f, action(key))
                    self.assertEqual(chosen["theme"]["font_pair"], pack)
                    for denied in (other, fp.PACK_ID, fp.KO_PACK_ID, "system_sans"):
                        with self.subTest(pack=pack, denied=denied), self.assertRaises(ContractError):
                            resolve_choice(b, f, action(key, {"theme": {"font_pair": denied}}))
                self.assertEqual(b, before)
                with self.assertRaises(ContractError):
                    resolve_choice(brief(media), f, action(f.eligible_choice_ids[0]))

    def test_generic_compiler_and_two_static_checkers_bind_exact_pack(self):
        for pack in _NEW:
            b = _fonted(pack)
            q = _requirements(b)
            f = freeze_plan(b, requirements=q)
            self.assertTrue(f.eligible_choice_ids)
            other = fp.BODONI_PACK_ID if pack == fp.SPACE_PACK_ID else fp.SPACE_PACK_ID
            for key in f.eligible_choice_ids:
                r = resolve_choice(b, f, action(key), requirements=q)
                html = compile_page(b, r)
                self.assertIn(css.font_style_block(pack), html)
                self.assertIn("dmh-font-" + pack.replace("_", "-"), html)
                self.assertIn(_DATA[pack][2], html)
                for got in (static_check(b, r, html), semantic_check(b, html, q)):
                    self.assertEqual(got["static_status"], "pass", got)
                    self.assertEqual(got["rendered"], "UNOBSERVED")
                    self.assertEqual(got["font_observation"]["pack_id"], pack)
                    self.assertEqual(got["font_observation"]["browser_loaded"], "UNOBSERVED")
                    self.assertEqual(got["font_observation"]["browser_glyphs"], "UNOBSERVED")
                swapped = html.replace(css.font_style_block(pack), css.font_style_block(other), 1)
                self.assertEqual(static_check(b, r, swapped)["static_status"], "fail")
                self.assertEqual(semantic_check(b, swapped, q)["static_status"], "fail")
                malformed = html.replace("font-weight:700;font-display:swap;", "font-weight:400;font-display:swap;", 1)
                self.assertEqual(static_check(b, r, malformed)["static_status"], "fail")
                self.assertEqual(semantic_check(b, malformed, q)["static_status"], "fail")

    def test_existing_qualified_gallery_rail_not_extended_to_new_fonts(self):
        for pack in _NEW:
            b, r, q = rail_fixture()
            b["constraints"]["font_pack"] = pack
            q["scope"]["font_pack"] = pack
            r["theme"]["font_pair"] = pack
            validated = validate_brief(b)
            self.assertFalse(gallery_rail_brief_eligible(validated))
            self.assertFalse(catalog.gallery_rail_requirements_eligible(validated, q))
            with self.assertRaises(ContractError):
                validate_recipe(r, b)
            f = freeze_plan(b, requirements=q)
            self.assertTrue(all(c["recipe"]["hero"]["layout"] != "intro_gallery_rail"
                                for c in f.plan["choices"]))

    def test_frozen_legacy_and_original_font_html_and_packet_bytes(self):
        en = _fonted(fp.PACK_ID)
        expected = [
            (brief(), "563a1510116d83b0538b9fb6027cb34dccaf020928d56861a4747fd4bb7554a2",
             "eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
             "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038",
             "5110796a83a2b674e3cd345c06f0b4775061862d471a4641e7bb0b3696e4cca8"),
            (en, "18be1e2d8d349450ee48d29ff4c524574fbbc6d522b8699c2cf6890ae4227f9b",
             "4447addab7d8a086498c808fe25a6b63ee5105a3c5cc43880ae332afbb5b2a11",
             "0e046a5d12a7b956326648504c71ddf689c6deb481a51cf4c13180c6e7205112",
             "af4fbcfe01665ed2311c882b08446837659dea0bdd9f667b180d2ce4ab38c39a"),
            (_korean(), "f900f5e4c1c006edf0390f54a23536c427ab8afd4784a1fefacb320c112e9ccd",
             "4296b581f08b580e9317e2ddb4bc2170bb8336ae9708d94d07d3694973025695",
             "70b5177f52280405521a79663d14e38add91c5967b9b99df97d2df73736cd592",
             "eb5e814413dd8a7b92be4eaddc3a93928bdf55e0b21034c49fd8200396c5f323"),
        ]
        for b, *digests in expected:
            f = freeze_plan(b)
            recipe = f.plan["choices"][0]["recipe"]
            html = compile_page(b, recipe)
            legacy = _without_standalone_canvas_style(html, b, recipe)
            self.assertEqual([sha256(legacy.encode()).hexdigest(), f.plan_sha256,
                              f.packet_sha256, f.identity_sha256], digests)
        self.assertEqual(css.font_style_block(), css.font_style_block(fp.PACK_ID))
        self.assertEqual(sha256(css.font_style_block().encode()).hexdigest(),
                         "7c2a158f1f0b8178fbbef0af66383d597c7fa42a238209a9e6acc844e7df0d4e")
        self.assertEqual(sha256(css.font_style_block(fp.KO_PACK_ID).encode()).hexdigest(),
                         "d6a4208bd1c05be56384c11518daf1e30e8f6de755335a5d93056bbcd9a96e8c")

    def test_unavailable_before_local_reads_and_no_partial_custody(self):
        with patch.object(fp, "_directory", side_effect=AssertionError("unexpected open")):
            for pack in _NEW:
                for locale, root in (("ko", "/operator/pack"), ("en", None)):
                    result = fp.verify_font_pack(pack, root, locale=locale)
                    self.assertEqual((result.status, result.files), ("unavailable", ()))
            self.assertEqual(fp.verify_font_pack("https://example.invalid", "/operator/pack", locale="en").status,
                             "unavailable")
        for pack in _NEW:
            m = fp.get_font_pack_manifest(pack)
            with patch.object(fp, "_supports_anchored_open", return_value=True), \
                    patch.object(fp, "_directory", return_value=99), \
                    patch.object(fp, "_read_at", side_effect=[b"fixture"] * 4 + [FileNotFoundError()]):
                result = fp.verify_font_pack(pack, "/operator/pack", locale="en")
                self.assertEqual((result.status, result.files), ("unavailable", ()))
                self.assertEqual(result.reason, "missing:" + m.files[-1].path)


class ActualOriginalPackTests(unittest.TestCase):
    def _verify(self, pack, variable):
        root = os.environ.get(variable)
        if not root:
            self.skipTest("optional operator-supplied unchanged original pack")
        m = fp.get_font_pack_manifest(pack)
        captured = fp.verify_font_pack(pack, root, locale="en")
        self.assertEqual((captured.status, captured.reason, len(captured.files)),
                         ("verified_pack_bytes", "three_faces_and_two_notices", 5), captured.reason)
        self.assertEqual(tuple(x.asset for x in captured.files), m.files)
        for x in captured.files:
            self.assertEqual(sha256(x.data).hexdigest(), x.asset.sha256)
            self.assertEqual(len(x.data), x.asset.size)
            if x.asset.path.endswith("OFL.txt"):
                self.assertIn(b"SIL OPEN FONT LICENSE Version 1.1", x.data)
            else:
                self.assertEqual(x.data[:4], b"\x00\x01\x00\x00")
        b = _fonted(pack)
        files, receipt = cli._font_payload(b, root)
        self.assertEqual(set(files), {"fonts/" + a.path for a in m.files})
        self.assertEqual(receipt["pack_id"], pack)
        self.assertEqual(receipt["browser_loaded"], "UNOBSERVED")
        self.assertEqual(receipt["browser_glyphs"], "UNOBSERVED")
        self.assertEqual(files, {"fonts/" + x.asset.path: x.data for x in captured.files})

    def test_actual_space_originals_when_supplied(self):
        self._verify(fp.SPACE_PACK_ID, "DMH_TEST_FONT_SPACE_ROOT")

    def test_actual_bodoni_originals_when_supplied(self):
        self._verify(fp.BODONI_PACK_ID, "DMH_TEST_FONT_BODONI_ROOT")


class ActualOriginalCLIOutputTests(unittest.TestCase):
    def _output(self, pack, variable):
        root = os.environ.get(variable)
        if not root:
            self.skipTest("optional operator-supplied unchanged original pack")
        m = fp.get_font_pack_manifest(pack)
        b = _fonted(pack)
        f = freeze_plan(b)
        r = f.plan["choices"][0]["recipe"]
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            bp, rp, out = base / "brief.json", base / "recipe.json", base / "candidate"
            bp.write_bytes(canonical_bytes(b))
            rp.write_bytes(canonical_bytes(r))
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                rc = cli.main(["build", str(bp), str(rp), "--out", str(out), "--font-pack-root", root])
            self.assertEqual(rc, 0, stderr.getvalue())
            result = json.loads(stdout.getvalue())
            self.assertFalse(result["verified_delivery"])
            self.assertEqual(result["fonts"]["pack_id"], pack)
            self.assertEqual(result["fonts"]["browser_loaded"], "UNOBSERVED")
            self.assertEqual({str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()},
                             {"index.html", "receipt.json", *("fonts/" + a.path for a in m.files)})
            for a in m.files:
                self.assertEqual(sha256((out / "fonts" / a.path).read_bytes()).hexdigest(), a.sha256)
            self.assertEqual((out / "index.html").read_text(), compile_page(b, r))
            self.assertEqual(bp.read_bytes(), canonical_bytes(b))
            self.assertEqual(rp.read_bytes(), canonical_bytes(r))

    def test_actual_space_cli_output_when_supplied(self):
        self._output(fp.SPACE_PACK_ID, "DMH_TEST_FONT_SPACE_ROOT")

    def test_actual_bodoni_cli_output_when_supplied(self):
        self._output(fp.BODONI_PACK_ID, "DMH_TEST_FONT_BODONI_ROOT")


if __name__ == "__main__":
    unittest.main()

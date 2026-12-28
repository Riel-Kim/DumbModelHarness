"""Independent Korean manifest foundation checks; no browser/render claims."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dmh import font_pack as fp


class KoreanManifestTests(unittest.TestCase):
    def test_fixed_manifest_and_legacy_english_api(self):
        # EN aliases and helper remain the same public surface.
        en = fp.get_font_pack_manifest(fp.PACK_ID)
        self.assertEqual((en.pack_id, en.locale, en.license_id, en.format),
                         (fp.PACK_ID, fp.PACK_LOCALE, fp.LICENSE_ID, "truetype"))
        self.assertEqual(en.faces, fp.FACES)
        self.assertEqual(en.files, fp._REQUIRED)
        self.assertIsNone(en.source_commit)
        self.assertEqual(en.source_files, ())
        self.assertEqual(fp.font_pack_coverage(fp.PACK_ID, "Café ·"), fp.common_cmap_coverage("Café ·"))

        ko = fp.get_font_pack_manifest(fp.KO_PACK_ID)
        self.assertEqual((ko.pack_id, ko.locale, ko.license_id, ko.format),
                         ("ko_wanted_variable", "ko", "OFL-1.1", "woff2"))
        self.assertEqual(ko.source_commit, "02c9b822349c188ada95f9e2d90c2ed18f853235")
        self.assertEqual(ko.source_files, (
            ("packages/wanted-sans/fonts/webfonts/variable/complete/woff2/WantedSansVariable.woff2",
             "edca6ec90a39ee96ba1a8927fe5e624438ce22a6"),
            ("OFL.txt", "de64d7050da4906548292a504c8da5ac04957a79")))
        self.assertEqual(len(ko.faces), 1)
        face = ko.faces[0]
        self.assertEqual((face.id, face.family.name, face.family.version, face.weight, face.style),
                         ("wanted_sans_variable", "Wanted Sans Variable", "1.003;Glyphs 3.2 (3227)", (400, 1000), "normal"))
        self.assertEqual(dict(ko.role_weights), {"display": 700, "body": 400, "emphasis": 700, "action": 700, "label": 700})
        self.assertEqual(set(face.roles), set(dict(ko.role_weights)))
        self.assertEqual(ko.files, (face.file, face.family.notice))
        self.assertEqual(tuple(a.path for a in ko.files), ("wanted/WantedSansVariable.woff2", "wanted/OFL.txt"))
        self.assertEqual(tuple(a.size for a in ko.files), (1289292, 4394))
        self.assertEqual(tuple(a.sha256 for a in ko.files), (
            "4259e7e9a172e634c2cb419d793b84148990316341e910443e5d10965b2c8f16",
            "db345ad0216d0b73ba5dd3a540507281da6695f234e0a4e70cf2e1a8f30d4331"))
        with self.assertRaises(FrozenInstanceError):
            ko.locale = "en"
        self.assertIsNone(fp.get_font_pack_manifest("unknown"))

    def test_exact_measured_compressed_table(self):
        ko = fp.get_font_pack_manifest(fp.KO_PACK_ID)
        ranges = ko.coverage_ranges
        self.assertEqual(len(ranges), 155)
        self.assertTrue(all(0 <= a <= b <= 0x10FFFF for a, b in ranges))
        self.assertTrue(all(left[1] + 1 < right[0] for left, right in zip(ranges, ranges[1:])))
        scalars = sorted({u for a, b in ranges for u in range(a, b + 1)})
        self.assertEqual(len(scalars), 12032)
        digest = sha256(",".join(map(str, scalars)).encode("ascii")).hexdigest()
        self.assertEqual(digest, "3d2c2977cd1a4078ff0e31946bba9192bc5615fd937766b73743237e99082edd")
        self.assertEqual(fp.font_pack_coverage(fp.KO_PACK_ID, "".join(map(chr, scalars))), "measured_codepoints")
        for a, b in ranges:
            for u in (a - 1, b + 1):
                if u not in scalars:
                    self.assertIn(fp.font_pack_coverage(fp.KO_PACK_ID, chr(u)),
                                  ("known_missing", "unmeasured"), hex(u))

    def test_korean_repertoire_and_unsupported_jamo_preserve_owner_text(self):
        check = lambda text: fp.font_pack_coverage(fp.KO_PACK_ID, text)
        self.assertEqual(check("".join(map(chr, range(0xAC00, 0xD7A4)))), "measured_codepoints")
        self.assertEqual(check("".join(map(chr, range(0x20, 0x7F)))), "measured_codepoints")
        self.assertEqual(check("한 장의 종이로 이야기를 만듭니다.\n접는 과정 보기 · Café ₩15,000"), "measured_codepoints")
        self.assertEqual(check("아래 상세 정보에서"), "measured_codepoints")
        self.assertEqual(check("ㄱㄴㄷ ㅏㅓ"), "measured_codepoints")
        self.assertEqual(check("\u1100\u1161"), "known_missing")  # NFD 가; do not normalize
        self.assertEqual(check("\u11FF"), "known_missing")
        self.assertEqual(check("\u3165\u318E"), "known_missing")
        self.assertEqual(check("😀"), "unmeasured")
        self.assertEqual(check("\t\r\n"), "measured_codepoints")
        self.assertEqual(fp.font_pack_coverage(fp.PACK_ID, "가"), "known_missing")
        self.assertEqual(fp.font_pack_coverage("unknown", "가"), "unmeasured")

    def test_unknown_or_mixed_locale_cannot_open_or_fallback(self):
        with patch.object(fp, "_directory", side_effect=AssertionError("unexpected open")):
            for pack, locale, root in [
                (fp.KO_PACK_ID, "en", "/some"),
                (fp.PACK_ID, "ko", "/some"),
                ("ko_unknown", "ko", "/some"),
                (fp.KO_PACK_ID, "ko", None),
            ]:
                result = fp.verify_font_pack(pack, root, locale=locale)
                self.assertEqual((result.status, result.files), ("unavailable", ()))
                self.assertEqual((result.browser_loaded, result.browser_glyphs), ("UNOBSERVED", "UNOBSERVED"))

    @unittest.skipUnless(os.environ.get("DMH_TEST_KO_FONT_PACK_ROOT"), "optional supplied original Korean pack")
    def test_actual_original_ko_pack_when_supplied(self):
        result = fp.verify_font_pack(fp.KO_PACK_ID, os.environ["DMH_TEST_KO_FONT_PACK_ROOT"], locale="ko")
        self.assertEqual((result.status, result.reason, len(result.files)),
                         ("verified_pack_bytes", "one_variable_face_and_one_notice", 2))
        self.assertEqual(sum(len(f.data) for f in result.files), 1293686)
        for f in result.files:
            self.assertEqual(sha256(f.data).hexdigest(), f.asset.sha256)
            if f.asset.path.endswith("OFL.txt"):
                self.assertIn(b"SIL OPEN FONT LICENSE Version 1.1", f.data)
            else:
                self.assertEqual(f.data[:4], b"wOF2")
                self.assertEqual(int.from_bytes(f.data[8:12], "big"), f.asset.size)
        self.assertEqual((result.browser_loaded, result.browser_glyphs), ("UNOBSERVED", "UNOBSERVED"))


@unittest.skipUnless(fp._supports_anchored_open(), "anchored local read unavailable")
class KoreanAtomicCustodyTests(unittest.TestCase):
    # Tiny authored stand-ins exercise verifier closure, not font validation.
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "wanted").mkdir()
        self.payloads = (("wanted/face.woff2", b"fixture"), ("wanted/OFL.txt", b"test notice"))
        assets = tuple(fp.Asset(p, len(data), sha256(data).hexdigest()) for p, data in self.payloads)
        for p, data in self.payloads:
            (self.root / p).write_bytes(data)
        # Extra directory contents aren't captured, used, or published.
        (self.root / "wanted/extra.txt").write_text("not a selected file", encoding="utf-8")
        self.enterContext(patch.object(fp, "_KO_REQUIRED", assets))

    def check(self):
        return fp.verify_font_pack(fp.KO_PACK_ID, self.root, locale="ko")

    def assert_unavailable(self):
        result = self.check()
        self.assertEqual((result.status, result.files), ("unavailable", ()), result.reason)

    def test_exact_two_file_closure_and_no_partial_after_notice_failure(self):
        result = self.check()
        self.assertEqual(result.status, "verified_pack_bytes")
        self.assertEqual(tuple(x.data for x in result.files), tuple(d for _, d in self.payloads))
        notice = self.root / "wanted/OFL.txt"
        notice.unlink()
        self.assert_unavailable()
        self.assertEqual(len(result.files), 2)  # captured data independent of mutations
        notice.write_bytes(b"x" * len(self.payloads[1][1]))
        self.assert_unavailable()

    def test_symlink_notice_and_face_rejected(self):
        for relative, _ in self.payloads:
            p = self.root / relative
            source = self.root / ("copy-" + p.name)
            p.rename(source)
            p.symlink_to(source)
            self.assert_unavailable()
            p.unlink()
            source.rename(p)

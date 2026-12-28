"""Static pack integrity tests; integration probe is explicitly opt-in."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dmh import font_pack as fp


class ManifestTests(unittest.TestCase):
    def test_role_and_notice_closure(self):
        self.assertEqual([(f.id, f.family.name, f.weight, f.style) for f in fp.FACES], [
            ("fraunces_bold", "Fraunces", 700, "normal"), ("dm_sans_regular", "DM Sans", 400, "normal"),
            ("dm_sans_bold", "DM Sans", 700, "normal")])
        self.assertEqual(tuple(f.roles for f in fp.FACES), (("display",), ("body",), ("emphasis", "action", "label")))
        self.assertEqual(fp.LICENSE_ID, "OFL-1.1")
        files = tuple(f.file for f in fp.FACES)
        notices = {f.family.notice for f in fp.FACES}
        self.assertEqual(sum(f.size for f in files), 185104)
        self.assertEqual(sum(f.size for f in notices), 8873)
        self.assertEqual(len(notices), 2)
        self.assertEqual(set(fp._REQUIRED), set(files) | notices)
        for a in files + tuple(notices):
            self.assertRegex(a.sha256, r"^[0-9a-f]{64}$")
            self.assertEqual(len(Path(a.path).parts), 2)

    def test_measured_common_cmap_table_identity(self):
        # Independently measured offline from all three exact pinned faces.
        ranges = fp._COMMON_CMAP_RANGES
        self.assertEqual(len(ranges), 48)
        self.assertTrue(all(0 <= a <= b <= 0x10FFFF for a, b in ranges))
        self.assertTrue(all(left[1] + 1 < right[0] for left, right in zip(ranges, ranges[1:])))
        scalars = sorted({u for a, b in ranges for u in range(a, b + 1)})
        self.assertEqual(len(scalars), 378)
        digest = sha256(",".join(map(str, scalars)).encode("ascii")).hexdigest()
        self.assertEqual(digest, "a2cc11d6a19ad54af2f74cb86c7ec73e817ac0697b1d26b330e9663ce3f65951")
        self.assertEqual(fp._COMMON_CODEPOINTS, frozenset(scalars))
        self.assertEqual(fp.common_cmap_coverage("".join(map(chr, scalars))), "measured_codepoints")
        for a, b in ranges:
            for u in (a - 1, b + 1):
                if u not in fp._COMMON_CODEPOINTS:
                    self.assertEqual(fp.common_cmap_coverage(chr(u)), "unmeasured", hex(u))

    def test_cmap_coverage_is_not_a_render_or_unknown_unicode_claim(self):
        self.assertEqual(fp.common_cmap_coverage("Café · São · Å · Œ · œ · ß"), "measured_codepoints")
        self.assertEqual(fp.common_cmap_coverage("First edition.\n£12 — “Morning” − 3"), "measured_codepoints")
        self.assertEqual(fp.common_cmap_coverage("Cafe\u0301"), "measured_codepoints")  # scalar only
        self.assertEqual(fp.common_cmap_coverage("\t\r\n"), "measured_codepoints")
        self.assertEqual(fp.common_cmap_coverage("커피 shop"), "known_missing")
        self.assertEqual(fp.common_cmap_coverage("\uAC00"), "known_missing")
        self.assertEqual(fp.common_cmap_coverage("\uD7A3"), "known_missing")
        self.assertEqual(fp.common_cmap_coverage("☕"), "unmeasured")
        self.assertEqual(fp.common_cmap_coverage("→"), "unmeasured")  # DM Sans only
        self.assertEqual(fp.common_cmap_coverage("\u00AD"), "unmeasured")
        self.assertEqual(fp.common_cmap_coverage("\u1100"), "unmeasured")  # not the absent syllable range

    def test_opt_in_required_and_wrong_locale_never_opens_paths(self):
        with patch.object(fp, "_directory", side_effect=AssertionError("unexpected open")):
            for pack, locale, root in [(fp.PACK_ID, "ko", "/tmp"), ("https://x.invalid/font.ttf", "en", "/tmp"),
                                       ("../oswald", "en", "/tmp"), (fp.PACK_ID, "en", None)]:
                result = fp.verify_font_pack(pack, root, locale=locale)
                self.assertEqual((result.status, result.files), ("unavailable", ()))
                self.assertEqual((result.browser_loaded, result.browser_glyphs), ("UNOBSERVED", "UNOBSERVED"))

    def test_unsupported_host_fails_closed(self):
        with patch.object(fp, "_supports_anchored_open", return_value=False):
            result = fp.verify_font_pack(fp.PACK_ID, "/known", locale="en")
        self.assertEqual((result.status, result.reason, result.files),
                         ("unavailable", "anchored_local_read_unsupported", ()))

    def test_rejects_nonlocal_or_ambiguous_pack_roots(self):
        if not fp._supports_anchored_open():
            self.skipTest("anchored POSIX reads unavailable")
        with patch.object(fp, "_directory", side_effect=AssertionError("unexpected open")):
            for root in ["somewhere", "https://example.invalid/pack", "/", "/one/../two", "/bad\0root"]:
                self.assertEqual(fp.verify_font_pack(fp.PACK_ID, root, locale="en").reason, "invalid_root")

    @unittest.skipUnless(os.environ.get("DMH_TEST_FONT_PACK_ROOT"), "optional operator-supplied original pack")
    def test_actual_originals_when_supplied(self):
        result = fp.verify_font_pack(fp.PACK_ID, os.environ["DMH_TEST_FONT_PACK_ROOT"], locale="en")
        self.assertEqual((result.status, len(result.files)), ("verified_pack_bytes", 5), result.reason)
        self.assertEqual(sum(len(f.data) for f in result.files), 193977)
        for f in result.files:
            self.assertEqual(sha256(f.data).hexdigest(), f.asset.sha256)
            if f.asset.path.endswith("OFL.txt"):
                self.assertIn(b"SIL OPEN FONT LICENSE Version 1.1", f.data)
            else:
                self.assertEqual(f.data[:4], b"\x00\x01\x00\x00")
        self.assertEqual((result.browser_loaded, result.browser_glyphs), ("UNOBSERVED", "UNOBSERVED"))


@unittest.skipUnless(fp._supports_anchored_open(), "anchored POSIX reads unavailable")
class LocalReadTests(unittest.TestCase):
    # Small stand-ins exercise I/O and pin failures regardless of local fonts.
    # The normal manifest and its actual byte verification are tested above.
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "pack"
        (self.root / "example").mkdir(parents=True)
        self.data = (("example/test.ttf", b"opaque-test"), ("example/OFL.txt", b"fixture-not-license"))
        self.assets = []
        for filename, content in self.data:
            self.assets.append(fp.Asset(filename, len(content), sha256(content).hexdigest()))
            (self.root / filename).write_bytes(content)
        self.enterContext(patch.object(fp, "_REQUIRED", tuple(self.assets)))

    def check(self, root=None):
        return fp.verify_font_pack(fp.PACK_ID, self.root if root is None else root, locale="en")

    def assert_unavailable(self, root=None):
        result = self.check(root)
        self.assertEqual((result.status, result.files), ("unavailable", ()), result.reason)
        return result

    def test_complete_immutable_bytes_do_not_reread(self):
        result = self.check()
        self.assertEqual(result.status, "verified_pack_bytes")
        (self.root / self.data[0][0]).unlink()
        self.assertEqual(tuple(x.data for x in result.files), tuple(x[1] for x in self.data))
        self.assertEqual((result.browser_loaded, result.browser_glyphs), ("UNOBSERVED", "UNOBSERVED"))

    def test_missing_notice_rejects_already_read_face(self):
        (self.root / "example/OFL.txt").unlink()
        self.assertEqual(self.assert_unavailable().reason, "missing:example/OFL.txt")

    def test_wrong_digest_same_size_or_truncated_font_or_notice(self):
        for name, original in self.data:
            for invalid in [b"x" * len(original), original[:-1], original + b"x"]:
                with self.subTest(name=name, size=len(invalid)):
                    file = self.root / name
                    file.write_bytes(invalid)
                    self.assert_unavailable()
                    file.write_bytes(original)

    def test_symlinks_in_ancestors_root_family_and_leaf_refused(self):
        def link_at(link, destination):
            link.symlink_to(destination, target_is_directory=destination.is_dir())

        link_at(self.base / "linked-root", self.root)
        self.assert_unavailable(self.base / "linked-root")
        link_at(self.base / "ancestor", self.base)
        self.assert_unavailable(self.base / "ancestor" / "pack")
        family = self.root / "example"
        family.rename(self.base / "real")
        link_at(family, self.base / "real")
        self.assert_unavailable()
        family.unlink()
        (self.base / "real").rename(family)
        for name, _ in self.data:
            leaf = self.root / name
            out = self.base / leaf.name
            leaf.rename(out)
            link_at(leaf, out)
            self.assert_unavailable()
            leaf.unlink()
            out.rename(leaf)

    def test_nonregular_leaf_rejected(self):
        p = self.root / "example/test.ttf"
        p.unlink()
        os.mkfifo(p)
        self.assert_unavailable()

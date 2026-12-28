"""Optional palette suggestions: deterministic synthetic owned rasters only."""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dmh.contract import PALETTE_ROLES, contrast_ratio
from dmh import palette as module

try:
    from PIL import Image
except ImportError:
    Image = None


def brief(width=96, height=64):
    return {"schema": "dmh.brief.v1", "id": "art-fixture", "locale": "en",
            "goal": "Compare fictional colour study",
            "subject": "Palette fixture", "audience": "Development reviewers",
            "copy": {"headline": "Paper shapes", "lead": "An original colour study.",
                     "adjacent_heading": "Details", "adjacent_lead": ""},
            "actions": [{"id": "details", "label": "See details", "href": "#dmh-adjacent"}],
            "assets": [{"id": "art", "path": "assets/art.png", "alt": "Synthetic colours",
                        "license": "Own test-generated plain colours",
                        "width": width, "height": height, "focal_x": .5, "focal_y": .5}],
            "evidence": [], "constraints": {"allow_media": True, "tone": "Paper",
                                              "preserve_marker_scope": True}}


def valid_owner_theme():
    return {"canvas": "#FFFFFF", "surface": "#F4F0E7", "ink": "#222222",
            "muted": "#555555", "accent": "#654321", "accent_ink": "#FFFFFF",
            "border": "#CCCCCC"}


class PaletteInputs(unittest.TestCase):
    def test_owner_theme_exact_and_no_asset_read(self):
        b = brief()
        theme = valid_owner_theme()
        original = copy.deepcopy((b, theme))
        with patch.object(module, "_read_declared", side_effect=AssertionError("unexpected read")):
            result = module.suggest_palettes(b, theme_roles=theme)
            self.assertEqual(result["status"], "explicit_theme")
            self.assertEqual(result["suggestions"][0]["palette"], theme)
            self.assertIsNone(result["sample"])
            self.assertIsNone(result["asset"])
            self.assertFalse(result["theme_applied"])
            self.assertEqual(result["human_quality"], "UNOBSERVED")
            bad = dict(theme, ink="#FFFFFF")
            self.assertEqual(module.suggest_palettes(b, theme_roles=bad)["status"], "unavailable")
            self.assertEqual(module.suggest_palettes(b, theme_roles={"ink": "#222222"})["suggestions"], [])
        self.assertEqual((b, theme), original)

    def test_no_allowed_asset_invalid_id_and_pixel_cap_do_not_read(self):
        b = brief()
        no_art = copy.deepcopy(b)
        no_art["assets"] = []
        no_art["constraints"]["allow_media"] = False
        with patch.object(module, "_read_declared", side_effect=AssertionError("unexpected read")):
            self.assertEqual(module.suggest_palettes(no_art)["reason"], "no_permitted_media")
            self.assertEqual(module.suggest_palettes(b)["reason"],
                             "explicit_asset_id_and_pack_root_required")
            self.assertEqual(module.suggest_palettes(b, asset_id="other", asset_root=Path("/unused"))["reason"],
                             "asset_id_not_declared")
            self.assertEqual(module.suggest_palettes(brief(4096, 4096), asset_id="art",
                                                     asset_root=Path("/unused"))["reason"],
                             "declared_art_pixel_cap")
            invalid = copy.deepcopy(b)
            invalid["assets"][0]["path"] = "assets/../other.png"
            result = module.suggest_palettes(invalid, asset_id="art", asset_root=Path("/unused"))
            self.assertEqual(result["reason"], "invalid_brief")

    def test_optional_pillow_unavailable_and_safe_read_unavailable(self):
        with patch.dict(sys.modules, {"PIL": None}):
            with patch.object(module, "_read_declared", side_effect=AssertionError("unexpected read")):
                r = module.suggest_palettes(brief(), asset_id="art", asset_root=Path("/unused"))
            self.assertEqual(r["reason"], "pillow_unavailable")
            self.assertIsNone(r["sample"])
            self.assertEqual(r["suggestions"], [])
        if Image is not None:
            with patch.object(module, "_safe_local_read_supported", return_value=False):
                r = module.suggest_palettes(brief(), asset_id="art", asset_root=Path("/unused"))
            self.assertEqual(r["reason"], "safe_local_read_unavailable")
            self.assertIsNone(r["sample"])


@unittest.skipUnless(Image is not None and module._safe_local_read_supported(),
                     "optional Pillow or anchored local read unavailable")
class PaletteRaster(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).absolute() / "pack"
        self.root.mkdir()
        (self.root / "assets").mkdir()
        self.path = self.root / "assets/art.png"

    def coloured(self, first, second, third=None):
        # Pixels are exact synthetic blocks; no external art.
        with Image.new("RGB", (96, 64), first) as im:
            im.paste(second, (48, 0, 96, 64) if third is None else (48, 0, 78, 64))
            if third is not None:
                im.paste(third, (78, 0, 96, 64))
            im.save(self.path, format="PNG")

    def check_result(self, r):
        self.assertEqual(r["status"], "available", r)
        self.assertIn(len(r["suggestions"]), (2, 3))
        self.assertFalse(r["theme_applied"])
        self.assertEqual(r["actual_render_contrast"], "UNOBSERVED")
        self.assertEqual(r["human_quality"], "UNOBSERVED")
        self.assertEqual(r["sample"]["decoded_width"], 96)
        self.assertEqual(r["sample"]["decoded_height"], 64)
        self.assertEqual(r["sample"]["near_opaque_pixels"], 48 * 48)
        self.assertEqual(r["asset"]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(r["asset"]["bytes"], self.path.stat().st_size)
        ids = {x["id"] for x in r["suggestions"]}
        self.assertEqual(len(ids), len(r["suggestions"]))
        self.assertNotEqual(r["suggestions"][0]["palette"], r["suggestions"][1]["palette"])
        for item in r["suggestions"]:
            pal = item["palette"]
            self.assertEqual(set(pal), set(PALETTE_ROLES))
            self.assertEqual(set(item["role_provenance"]), set(PALETTE_ROLES))
            for role in PALETTE_ROLES:
                self.assertFalse(item["role_provenance"][role]["observed_pixel_claim"])
                self.assertTrue(all(s in r["sample"]["swatches"]
                                    for s in item["role_provenance"][role]["sample_swatches"]))
            for fg, bg in (("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
                           ("muted", "surface"), ("accent_ink", "accent")):
                ratio = contrast_ratio(pal[fg], pal[bg])
                self.assertGreaterEqual(ratio, 4.5)
                self.assertAlmostEqual(item["nominal_contrast"][f"{fg}_on_{bg}"], ratio, places=5)

    def run_palette(self, b=None, **kw):
        return module.suggest_palettes(brief() if b is None else b,
                                       asset_root=self.root, asset_id="art", **kw)

    def test_warm_and_cool_art_actual_samples_and_exact_repeat(self):
        b = brief()
        original = copy.deepcopy(b)
        cream, rust, indigo = (231, 220, 195), (174, 72, 42), (33, 48, 120)
        self.coloured(cream, rust)
        raw, mode = self.path.read_bytes(), self.path.stat().st_mode
        warm = self.run_palette(b, expected_sha256=hashlib.sha256(raw).hexdigest())
        self.check_result(warm)
        self.assertEqual(warm["sample"]["swatches"]["light_neutral"]["hex"], "#e7dcc3")
        self.assertEqual(warm["sample"]["swatches"]["primary_hue"]["hex"], "#ae482a")
        self.assertTrue(warm["asset"]["expected_sha256_matched"])
        self.assertEqual(warm, self.run_palette(b, expected_sha256=hashlib.sha256(raw).hexdigest()))
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mode, b), (raw, mode, original))
        self.coloured(cream, indigo)
        cool = self.run_palette()
        self.check_result(cool)
        self.assertIsNone(cool["asset"]["expected_sha256_matched"])
        self.assertEqual(cool["sample"]["swatches"]["primary_hue"]["hex"], "#213078")
        self.assertNotEqual(warm["suggestions"][0]["palette"]["accent"],
                            cool["suggestions"][0]["palette"]["accent"])

    def test_distinct_secondary_supported_and_monochrome_no_fake_hue(self):
        self.coloured((231, 220, 195), (174, 72, 42), (33, 48, 120))
        both = self.run_palette()
        self.check_result(both)
        self.assertEqual(len(both["suggestions"]), 3)
        self.assertEqual(both["sample"]["swatches"]["secondary_hue"]["hex"], "#213078")
        self.assertNotEqual(both["suggestions"][0]["palette"]["accent"],
                            both["suggestions"][2]["palette"]["accent"])
        self.coloured((185, 185, 185), (30, 30, 30))
        gray = self.run_palette()
        self.check_result(gray)
        self.assertEqual(len(gray["suggestions"]), 2)
        self.assertNotIn("primary_hue", gray["sample"]["swatches"])
        self.assertNotIn("secondary_hue", gray["sample"]["swatches"])
        self.assertEqual(gray["suggestions"][0]["role_provenance"]["accent"]["sample_swatches"][0],
                         "dominant")

    def test_transparency_and_invalid_header_dimensions_pins(self):
        with Image.new("RGBA", (96, 64), (255, 0, 0, 0)) as im:
            im.save(self.path, format="PNG")
        transparent = self.run_palette()
        self.assertEqual(transparent["reason"], "no_sampled_near_opaque_pixels")
        self.assertIsNone(transparent["sample"])
        self.assertEqual(transparent["suggestions"], [])
        with Image.new("RGBA", (96, 64), (255, 0, 0, 0)) as im:
            im.paste((33, 48, 120, 255), (48, 0, 96, 64))
            im.save(self.path, format="PNG")
        half = self.run_palette()
        self.assertEqual(half["status"], "available")
        self.assertEqual(half["sample"]["near_opaque_pixels"], 48 * 24)
        self.assertEqual(half["sample"]["excluded_alpha_positions"], 48 * 24)
        self.assertTrue(all(v["hex"] == "#213078" for v in half["sample"]["swatches"].values()))
        self.coloured((231, 220, 195), (174, 72, 42))
        bad_hash = self.run_palette(expected_sha256="0" * 64)
        self.assertEqual(bad_hash["reason"], "expected_asset_sha256_mismatch")
        self.assertIsNone(bad_hash["sample"])
        wrong_dims = self.run_palette(brief(95, 64))
        self.assertEqual(wrong_dims["reason"], "asset_header_dimensions_mismatch_or_cap")
        self.assertIsNone(wrong_dims["sample"])
        self.path.write_bytes(b"not an image")
        bad_file = self.run_palette()
        self.assertEqual(bad_file["status"], "unavailable")
        self.assertIsNone(bad_file["sample"])

    def test_no_symlink_or_nonregular_file_and_no_default_pack_discovery(self):
        outside = Path(self.tmp.name) / "outside.png"
        with Image.new("RGB", (96, 64), "red") as im:
            im.save(outside, format="PNG")
        raw = outside.read_bytes()
        self.path.symlink_to(outside)
        r = self.run_palette()
        self.assertEqual(r["status"], "unavailable")
        self.assertIsNone(r["sample"])
        self.assertEqual(outside.read_bytes(), raw)
        self.path.unlink()
        self.path.mkdir()
        self.assertEqual(self.run_palette()["status"], "unavailable")
        self.path.rmdir()
        (self.root / "assets").rmdir()
        (self.root / "assets").symlink_to(outside.parent, target_is_directory=True)
        self.assertEqual(self.run_palette()["status"], "unavailable")
        root_alias = Path(self.tmp.name) / "root-alias"
        root_alias.symlink_to(self.root, target_is_directory=True)
        r = module.suggest_palettes(brief(), asset_root=root_alias, asset_id="art")
        self.assertEqual(r["status"], "unavailable")
        self.assertIsNone(r["sample"])
        self.assertEqual(outside.read_bytes(), raw)
        r = module.suggest_palettes(brief(), asset_root=Path("pack"), asset_id="art")
        self.assertEqual(r["reason"], "explicit_absolute_pack_root_required")

    def test_actual_byte_cap_refused_before_decode(self):
        with self.path.open("wb") as out:
            out.truncate(module.MAX_ART_BYTES + 1)
        with patch.object(module, "_decode_sample", side_effect=AssertionError("unexpected decode")):
            result = self.run_palette()
        self.assertEqual(result["reason"], "asset_not_bounded_regular_single_link")
        self.assertIsNone(result["sample"])
        self.assertEqual(self.path.stat().st_size, module.MAX_ART_BYTES + 1)

    def test_hard_link_alias_refused(self):
        outside = Path(self.tmp.name) / "outside.png"
        with Image.new("RGB", (96, 64), "red") as im:
            im.save(outside, format="PNG")
        os.link(outside, self.path)
        raw = outside.read_bytes()
        result = self.run_palette()
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["sample"])
        self.assertEqual(outside.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()

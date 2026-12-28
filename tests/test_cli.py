"""CLI contract/custody controls using temporary, self-authored inert fixtures."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from dmh import cli


def _png(width=16, height=16, colour=(70, 110, 140, 255)):
    # Tiny original fixture; no external image and no image library.
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    row = b"\0" + bytes(colour) * width
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height))
            + chunk(b"IEND", b""))


def _brief(image=False):
    assets = []
    if image:
        for k in ("sample", "unused"):
            assets.append({"id": k, "path": f"assets/{k}.png",
                           "alt": f"Original {k} colour square", "license": "self-authored test data",
                           "width": 16, "height": 16, "focal_x": 0.5, "focal_y": 0.5})
    return {"schema": "dmh.brief.v1", "id": "print-study", "locale": "en",
            "goal": "Explain the supplied paper sample.", "subject": "One original print study",
            "audience": "Curious readers", "copy": {
                "headline": "Paper & pigment", "lead": "Explore one supplied example.",
                "adjacent_heading": "Sample notes", "adjacent_lead": "An illustrative sample."},
            "actions": [{"id": "explore", "label": "Read the notes", "href": "#dmh-adjacent"}],
            "assets": assets,
            "evidence": [{"id": "sample-note", "title": "Blue paper", "body": "An original colour study.",
                          "asset_id": None, "label": "Example"}],
            "constraints": {"allow_media": image, "tone": "Quiet editorial", "preserve_marker_scope": True}}


def _recipe(image=False):
    return {"schema": "dmh.recipe.v1", "brief_id": "print-study",
            "hero": {"layout": "split" if image else "axis_stack",
                     "variant": "image" if image else "text",
                     "media_id": "sample" if image else None,
                     "action_ids": ["explore"], "knobs": {}},
            "adjacent": {"layout": "ruled_ledger", "variant": "facts",
                         "evidence_ids": ["sample-note"], "knobs": {}},
            "theme": {"palette": {"canvas": "#ffffff", "surface": "#f4f4f4",
                                  "ink": "#181818", "muted": "#444444", "accent": "#17334a",
                                  "accent_ink": "#ffffff", "border": "#777777"},
                      "font_pair": "system_sans", "density": "regular"},
            "treatments": ([{"id": "subject_slot", "target": "hero", "knobs": {}}] if image else [])}


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.brief = self.root / "brief.json"
        self.recipe = self.root / "recipe.json"
        self.out = self.root / "candidate"
        self.pack = self.root / "pack"

    def write_inputs(self, image=False):
        self.brief.write_text(json.dumps(_brief(image), ensure_ascii=False), encoding="utf-8")
        self.recipe.write_text(json.dumps(_recipe(image), ensure_ascii=False), encoding="utf-8")
        if image:
            (self.pack / "assets").mkdir(parents=True, exist_ok=True)
            (self.pack / "assets/sample.png").write_bytes(_png())
            (self.pack / "assets/unused.png").write_bytes(_png(colour=(180, 120, 45, 255)))
        return self.brief.read_bytes(), self.recipe.read_bytes()

    def run_cli(self, *argv):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            rc = cli.main([str(arg) for arg in argv])
        return rc, json.loads(stream.getvalue())

    def build(self, image=False):
        argv = ["build", self.brief, self.recipe, "--out", self.out]
        if image:
            argv.extend(("--assets", self.pack))
        return self.run_cli(*argv)

    def test_plan_does_not_write_output(self):
        before = self.write_inputs()
        rc, result = self.run_cli("plan", self.brief)
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["schema"], "dmh.plan.v1")
        self.assertEqual(result["brief_id"], "print-study")
        self.assertTrue(result["choices"])
        self.assertFalse(self.out.exists())
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))

    def test_build_static_receipt_then_browser_none_unobserved(self):
        before = self.write_inputs()
        rc, result = self.build()
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["status"], "static_pass_render_unobserved")
        self.assertFalse(result["verified_delivery"])
        page = self.out / "index.html"
        raw = page.read_bytes()
        receipt = json.loads((self.out / "receipt.json").read_bytes())
        self.assertEqual(receipt["page"]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(receipt["brief_sha256"], hashlib.sha256(before[0]).hexdigest())
        self.assertEqual(receipt["recipe_sha256"], hashlib.sha256(before[1]).hexdigest())
        self.assertEqual(receipt["assets"], [])
        self.assertEqual({p.name for p in self.out.iterdir()}, {"index.html", "receipt.json"})
        rc, result = self.run_cli("check", self.brief, self.recipe, "--page", page, "--browser", "none")
        self.assertEqual(rc, 3, result)
        self.assertEqual(result["status"], "static_pass_render_unobserved")
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertEqual(result["receipt"]["status"], "PASS")
        self.assertFalse(result["verified_delivery"])
        self.assertEqual(raw, page.read_bytes())
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))

    def test_existing_output_refused_without_mutation(self):
        before = self.write_inputs()
        self.out.mkdir()
        sentinel = self.out / "unchanged.txt"
        sentinel.write_bytes(b"existing file")
        rc, result = self.build()
        self.assertNotEqual(rc, 0)
        self.assertEqual(result["status"], "fail")
        self.assertEqual(sentinel.read_bytes(), b"existing file")
        self.assertEqual([p.name for p in self.out.iterdir()], ["unchanged.txt"])
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))

    def test_invalid_recipe_leaves_no_candidate(self):
        self.write_inputs()
        wrong = _recipe()
        wrong["brief_id"] = "different-brief"
        self.recipe.write_text(json.dumps(wrong), encoding="utf-8")
        rc, result = self.build()
        self.assertNotEqual(rc, 0)
        self.assertEqual(result["status"], "fail")
        self.assertFalse(self.out.exists())

    def test_copy_only_referenced_raster_and_bind_exact_receipt(self):
        before = self.write_inputs(image=True)
        source = self.pack / "assets/sample.png"
        raw = source.read_bytes()
        rc, result = self.build(image=True)
        self.assertEqual(rc, 0, result)
        self.assertEqual((self.out / "assets/sample.png").read_bytes(), raw)
        self.assertFalse((self.out / "assets/unused.png").exists())
        receipt = json.loads((self.out / "receipt.json").read_bytes())
        self.assertEqual(receipt["assets"], [{"path": "assets/sample.png", "id": "sample",
                                             "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                                             "width": 16, "height": 16}])
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))
        self.assertEqual(source.read_bytes(), raw)
        self.assertEqual((self.out / "index.html").read_bytes().count(b"assets/sample.png"), 1)
        rc, result = self.run_cli("check", self.brief, self.recipe,
                                  "--page", self.out / "index.html", "--browser", "none")
        self.assertEqual(rc, 3, result)

    def test_wrong_dimensions_and_missing_asset_no_output(self):
        self.write_inputs(image=True)
        source = self.pack / "assets/sample.png"
        source.write_bytes(_png(width=17))
        rc, result = self.build(image=True)
        self.assertNotEqual(rc, 0)
        self.assertIn("dimensions", result["error"])
        self.assertFalse(self.out.exists())
        source.unlink()
        rc, result = self.build(image=True)
        self.assertNotEqual(rc, 0)
        self.assertFalse(self.out.exists())

    def test_wrong_format_not_treated_as_raster(self):
        self.write_inputs(image=True)
        (self.pack / "assets/sample.png").write_bytes(b"<svg>not a permitted raster</svg>")
        rc, result = self.build(image=True)
        self.assertNotEqual(rc, 0)
        self.assertIn("raster", result["error"])
        self.assertFalse(self.out.exists())

    def test_tampered_page_refused_before_optional_browser(self):
        self.write_inputs()
        rc, result = self.build()
        self.assertEqual(rc, 0, result)
        page = self.out / "index.html"
        page.write_bytes(page.read_bytes() + b"<!-- unrelated edit -->")
        with patch("dmh.browser.browser_check") as backend:
            rc, result = self.run_cli("check", self.brief, self.recipe, "--page", page, "--browser", "auto")
            backend.assert_not_called()
        self.assertNotEqual(rc, 0)
        self.assertFalse(result["canonical_page_match"])
        self.assertEqual(result["rendered"], "UNOBSERVED")

    def test_altered_referenced_raster_refused_before_browser(self):
        self.write_inputs(image=True)
        rc, result = self.build(image=True)
        self.assertEqual(rc, 0, result)
        (self.out / "assets/sample.png").write_bytes(_png(colour=(10, 40, 20, 255)))
        with patch("dmh.browser.browser_check") as backend:
            rc, result = self.run_cli("check", self.brief, self.recipe,
                                      "--page", self.out / "index.html", "--browser", "auto")
            backend.assert_not_called()
        self.assertNotEqual(rc, 0)
        self.assertIn("receipt", result["error"])

    def test_failed_receipt_publication_rolls_back_own_output(self):
        before = self.write_inputs()
        write = cli._write_new

        def fail_once(path, data):
            if path == self.out / "receipt.json":
                raise OSError("simulated final receipt write failure")
            return write(path, data)

        with patch("dmh.cli._write_new", side_effect=fail_once):
            rc, result = self.build()
        self.assertNotEqual(rc, 0)
        self.assertFalse(self.out.exists())
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))
        self.assertFalse(any(p.name.startswith(".dmh-stage-") for p in self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()

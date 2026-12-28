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


    def test_freeze_restricts_packet_and_resolve_roundtrips_exact_choice(self):
        import base64
        import os
        from dmh.choice import freeze_plan
        original = self.write_inputs()
        full = freeze_plan(_brief())
        ids = list(full.eligible_choice_ids)
        self.assertGreaterEqual(len(ids), 2)
        selected = ids[-1]
        expected = freeze_plan(_brief(), eligible_choice_ids=[selected])
        frame = self.root / "controller.json"
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = cli.main(["freeze", str(self.brief), "--frame-out", str(frame), "--eligible", selected])
        self.assertEqual(code, 0)
        self.assertEqual(stream.getvalue().encode("utf-8"), expected.packet_bytes)
        public = json.loads(stream.getvalue())
        self.assertEqual([x["id"] for x in public["choices"]], [selected])
        self.assertNotIn("source_plan_bytes", public)
        private = json.loads(frame.read_bytes())
        self.assertEqual(base64.b64decode(private["source_plan_bytes"], validate=True), full.source_plan_bytes)
        if os.name == "posix":
            self.assertEqual(frame.stat().st_mode & 0o077, 0)
        response = self.root / "response.txt"
        response.write_bytes(json.dumps({"choice_id": selected}).encode() + b"\n")
        resolved = self.root / "resolved.json"
        saved = (frame.read_bytes(), response.read_bytes())
        code, data = self.run_cli("resolve", self.brief, frame, response, "--recipe-out", resolved)
        self.assertEqual(code, 0, data)
        self.assertEqual(json.loads(resolved.read_bytes()), expected.plan["choices"][0]["recipe"])
        self.assertEqual(data["response_sha256"], hashlib.sha256(saved[1]).hexdigest())
        self.assertEqual(data["recipe_sha256"], hashlib.sha256(resolved.read_bytes()).hexdigest())
        self.assertEqual(saved, (frame.read_bytes(), response.read_bytes()))
        self.assertEqual(original, (self.brief.read_bytes(), self.recipe.read_bytes()))
        code, _ = self.run_cli("resolve", self.brief, frame, response, "--recipe-out", frame)
        self.assertEqual(code, 2)
        self.assertEqual(frame.read_bytes(), saved[0])

    def test_resolve_disallowed_choice_or_malformed_actor_never_writes_a_recipe(self):
        from dmh.choice import freeze_plan
        self.write_inputs()
        ids = freeze_plan(_brief()).eligible_choice_ids
        frame, actor = self.root / "f", self.root / "r"
        code, _ = self.run_cli("freeze", self.brief, "--frame-out", frame, "--eligible", ids[0])
        self.assertEqual(code, 0)
        for value in (json.dumps({"choice_id": ids[1]}).encode(), b"not JSON",
                      b'{"choice_id":"a","choice_id":"b"}', b"\xff"):
            actor.write_bytes(value)
            code, _ = self.run_cli("resolve", self.brief, frame, actor, "--recipe-out", self.out)
            self.assertEqual(code, 2)
            self.assertFalse(self.out.exists())
            self.assertEqual(actor.read_bytes(), value)
        b = _brief()
        b["goal"] = "Different task"
        self.brief.write_text(json.dumps(b), encoding="utf-8")
        actor.write_text(json.dumps({"choice_id": ids[0]}), encoding="utf-8")
        code, _ = self.run_cli("resolve", self.brief, frame, actor, "--recipe-out", self.out)
        self.assertEqual(code, 2)
        self.assertFalse(self.out.exists())

    def test_freeze_refuses_existing_destinations_or_racing_creator_without_actor_output(self):
        from dmh.choice import freeze_plan
        self.write_inputs()
        selected = freeze_plan(_brief()).eligible_choice_ids[0]
        args = ("freeze", self.brief, "--frame-out", self.out, "--eligible", selected)
        before = set(self.root.iterdir())
        def refused():
            actor, controller = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(actor), contextlib.redirect_stderr(controller):
                rc = cli.main([str(x) for x in args])
            self.assertEqual(rc, 2)
            self.assertEqual(actor.getvalue(), "")
            self.assertEqual(json.loads(controller.getvalue())["status"], "fail")
        def race(_src, out):
            Path(out).write_bytes(b"someone else's file")
            raise FileExistsError("test competing creator")
        with patch("dmh.cli.os.link", side_effect=race):
            refused()
        self.assertEqual(set(self.root.iterdir()), before | {self.out})
        self.assertEqual(self.out.read_bytes(), b"someone else's file")
        refused()
        self.assertEqual(self.out.read_bytes(), b"someone else's file")

    def test_evaluate_no_recipe_no_render_shared_yes_no_unknown(self):
        from dmh.compiler import compile_page
        b, r = _brief(), _recipe()
        self.write_inputs()
        req = {"schema": "dmh.task-requirements.v1", "brief_id": b["id"], "fixed_copy": b["copy"],
               "scope": {"artifact": "single_static_html_with_local_rasters", "entry": "index.html",
                         "hero_anchor": "dmh-hero", "adjacent_anchor": "dmh-adjacent",
                         "shared_static_profile": "static-local-raster-r1",
                         "protected_original": "brief_and_asset_pack"},
               "copy": {"policy": "exact_normalized_supplied_text",
                        "headings": "one_required_h1_hero_and_h2_adjacent",
                        "actions": "all_once_hero_in_supplied_order",
                        "evidence": "complete_once_adjacent_in_supplied_order",
                        "hero_fact_excerpt_ids": [], "optional_ui_labels": ["Notes"],
                        "other_copy": "no_extra_factual_claims"},
               "media": {"hero": {"required": [], "optional": [], "max": 0},
                         "evidence": [{"id": b["evidence"][0]["id"], "required": [], "optional": [], "max": 0}]}}
        requirements, page = self.root / "requirements.json", self.root / "index.html"
        requirements.write_text(json.dumps(req), encoding="utf-8")
        raw = compile_page(b, r)
        for text, want, state in ((raw, 0, "pass"),
                                  (raw.replace("</body>", "<p>We won seven awards.</p></body>"), 3, "UNKNOWN"),
                                  (raw.replace("</body>", "<form></form></body>"), 1, "fail")):
            page.write_text(text, encoding="utf-8")
            before = page.read_bytes()
            with patch("dmh.browser.browser_check") as browser:
                code, result = self.run_cli("evaluate", self.brief, requirements, page)
            self.assertEqual((code, result["static_status"]), (want, state), result)
            self.assertEqual(result["rendered"], "UNOBSERVED")
            self.assertFalse(result["verified_delivery"])
            self.assertEqual(page.read_bytes(), before)
            browser.assert_not_called()

    def test_stage_separate_candidate_no_apply_exact_scope(self):
        from dmh.project import START_MARKER, END_MARKER
        self.write_inputs()
        source = self.root / "source.html"
        prefix = b"<!doctype html><html><head><title>A</title></head><body>\r\n<div>" + START_MARKER
        suffix = END_MARKER + b"</div><footer>Keep this.</footer>\r\n</body></html>"
        before = prefix + b"Old region." + suffix
        source.write_bytes(before)
        digest = hashlib.sha256(before).hexdigest()
        def run(d, target):
            return self.run_cli("stage-region", self.brief, self.recipe, "--source", source,
                                "--expected-source-sha256", d, "--candidate-out", target)
        code, _ = run("0"*64, self.out)
        self.assertEqual(code, 2)
        self.assertFalse(self.out.exists())
        code, result = run(digest, self.out)
        self.assertEqual(code, 0, result)
        got = self.out.read_bytes()
        self.assertTrue(got.startswith(prefix) and got.endswith(suffix))
        self.assertNotEqual(got, before)
        self.assertEqual(result["scope"]["after_sha256"], hashlib.sha256(got).hexdigest())
        self.assertTrue(result["scope"]["outside_scope_bytes_equal"])
        self.assertEqual(result["scope"]["integrated_semantics"], "UNOBSERVED")
        self.assertFalse(result["scope"]["source_writes_performed"])
        code, _ = run(digest, source)
        self.assertEqual(code, 2)
        self.assertEqual(source.read_bytes(), before)


class ChoiceFrameTransportTests(unittest.TestCase):
    def test_typed_codec_rejects_malformed_frame_fields_and_bad_json(self):
        import base64
        from dmh.choice import freeze_plan
        from dmh.contract import ContractError
        f = freeze_plan(_brief())
        raw = cli._encode_frame(f)
        self.assertEqual(cli._decode_frame(raw), f)
        for change in ({"schema": "other"}, {"extra": True}, {"brief_bytes": "!!!"},
                       {"brief_bytes": base64.b64encode(b"\xff").decode()},
                       {"eligible_choice_ids": [1]}, {"eligible_choice_ids": ["x", "x"]},
                       {"eligibility_mode": False}, {"source_plan_sha256": False}):
            with self.subTest(change=change), self.assertRaises((ContractError, ValueError)):
                cli._decode_frame(json.dumps({**json.loads(raw), **change}).encode())
        for wrong in (b'{"schema":"a","schema":"b"}', b"\xff", b"["*1700 + b"]"*1700):
            with self.assertRaises((ContractError, ValueError)):
                cli._decode_frame(wrong)

    def test_valid_typed_but_changed_identity_cannot_resolve(self):
        from dmh.choice import freeze_plan, resolve_choice
        from dmh.contract import ContractError
        b = _brief()
        f = freeze_plan(b, eligible_choice_ids=[freeze_plan(b).eligible_choice_ids[-1]])
        raw = json.loads(cli._encode_frame(f))
        raw["identity_sha256"] = "0"*64
        typed = cli._decode_frame(json.dumps(raw).encode())
        self.assertIs(type(typed.eligible_choice_ids), tuple)
        with self.assertRaises(ContractError):
            resolve_choice(b, typed, json.dumps({"choice_id": f.eligible_choice_ids[0]}))


if __name__ == "__main__":
    unittest.main()

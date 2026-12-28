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


def _fonted_brief():
    b = _brief()
    b["constraints"]["font_pack"] = "en_fraunces_dm"
    return b


def _fonted_recipe():
    r = _recipe()
    r["theme"]["font_pair"] = "en_fraunces_dm"
    return r


class FontCustodyPureTests(unittest.TestCase):
    def test_unselected_pack_never_reads_root_or_invents_receipt(self):
        with patch("dmh.font_pack.verify_font_pack") as verify:
            self.assertEqual(cli._font_payload(_brief(), None), ({}, None))
            with self.assertRaisesRegex(ValueError, "requires an opted-in brief"):
                cli._font_payload(_brief(), "/some/root")
            verify.assert_not_called()

    def test_payload_uses_only_returned_bytes_and_records_unobserved(self):
        from dmh import font_pack as fp
        raw = b"test stand-in, not a font"
        items = tuple(fp.AssetBytes(fp.Asset("family/stand-in" + str(i) + ".ttf",
                       len(raw), hashlib.sha256(raw).hexdigest()), raw) for i in range(5))
        result = fp.PackCheck("verified_pack_bytes", "test double", items)
        with patch.object(fp, "_REQUIRED", tuple(item.asset for item in items)), \
                patch("dmh.font_pack.verify_font_pack", return_value=result) as verify:
            files, record = cli._font_payload(_fonted_brief(), "/owner/pack")
            self.assertEqual(files, {"fonts/" + item.asset.path: item.data for item in items})
            self.assertEqual(record["pack_id"], fp.PACK_ID)
            self.assertEqual(record["files"][0]["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(record["browser_loaded"], "UNOBSERVED")
            self.assertEqual(record["browser_glyphs"], "UNOBSERVED")
            verify.assert_called_once_with(fp.PACK_ID, "/owner/pack", locale="en")
        with patch("dmh.font_pack.verify_font_pack", return_value=fp.PackCheck("verified_pack_bytes", "partial", items[:1])):
            with self.assertRaisesRegex(ValueError, "exact complete manifest"):
                cli._font_payload(_fonted_brief(), "/owner/pack")
        with patch("dmh.font_pack.verify_font_pack", return_value=fp.PackCheck("unavailable", "test unavailable")):
            with self.assertRaisesRegex(ValueError, "local font pack unavailable"):
                cli._font_payload(_fonted_brief(), "/owner/pack")

    def test_unsupported_anchored_host_refuses(self):
        with patch("dmh.font_pack._supports_anchored_open", return_value=False):
            with self.assertRaisesRegex(ValueError, "anchored_local_read_unsupported"):
                cli._font_payload(_fonted_brief(), "/owner/pack")


class FontCustodyCLITests(unittest.TestCase):
    setUp = CLITests.setUp
    run_cli = CLITests.run_cli

    def write_font_inputs(self):
        self.brief.write_text(json.dumps(_fonted_brief()), encoding="utf-8")
        self.recipe.write_text(json.dumps(_fonted_recipe()), encoding="utf-8")
        return (self.brief.read_bytes(), self.recipe.read_bytes())

    def fixture_pack(self):
        from dmh import font_pack as fp
        if not fp._supports_anchored_open():
            self.skipTest("anchored POSIX reads unavailable")
        pack = self.root / "local-font-pack"
        paths, pins = {}, []
        for i, original in enumerate(fp._REQUIRED):
            raw = (str(i) + " small first-party custody stand-in, not actual font/license").encode()
            p = pack / original.path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
            paths[original.path] = raw
            pins.append(fp.Asset(original.path, len(raw), hashlib.sha256(raw).hexdigest()))
        (pack / "unrelated.txt").write_text("must not be copied", encoding="utf-8")
        patcher = patch.object(fp, "_REQUIRED", tuple(pins))
        patcher.start()
        self.addCleanup(patcher.stop)
        return pack, paths

    def build(self, root=None):
        args = ["build", self.brief, self.recipe, "--out", self.out]
        if root is not None:
            args.extend(("--font-pack-root", root))
        return self.run_cli(*args)

    def check(self, mode="none"):
        return self.run_cli("check", self.brief, self.recipe, "--page", self.out / "index.html", "--browser", mode)

    def test_owner_root_required_before_plan_freeze_and_build(self):
        self.write_font_inputs()
        frame = self.root / "frame"
        with patch("dmh.cli.plan") as planning, patch("dmh.cli.freeze_plan") as freezing:
            rc, _ = self.run_cli("plan", self.brief)
            self.assertEqual(rc, 2)
            actor, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(actor), contextlib.redirect_stderr(err):
                rc = cli.main(["freeze", str(self.brief), "--frame-out", str(frame)])
            self.assertEqual(rc, 2)
            self.assertEqual(actor.getvalue(), "")
            self.assertIn("font pack unavailable", err.getvalue())
            self.assertFalse(frame.exists())
            planning.assert_not_called()
            freezing.assert_not_called()
        with patch("dmh.cli.compile_page") as compiler:
            rc, _ = self.build()
            self.assertEqual(rc, 2)
            compiler.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_extra_root_without_opt_in_refused(self):
        self.brief.write_text(json.dumps(_brief()), encoding="utf-8")
        self.recipe.write_text(json.dumps(_recipe()), encoding="utf-8")
        with patch("dmh.font_pack.verify_font_pack") as verifier:
            rc, _ = self.run_cli("plan", self.brief, "--font-pack-root", self.root)
            self.assertEqual(rc, 2)
            rc, _ = self.build(self.root)
            self.assertEqual(rc, 2)
            verifier.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_opted_in_plan_freeze_resolve_no_root_disclosure_and_real_font_choice(self):
        from dmh import font_pack as fp
        before = self.write_font_inputs()
        root, files = self.fixture_pack()
        rc, plan_result = self.run_cli("plan", self.brief, "--font-pack-root", root)
        self.assertEqual(rc, 0, plan_result)
        choices = plan_result["choices"]
        self.assertTrue(choices)
        self.assertTrue(all(x["recipe"]["theme"]["font_pair"] == fp.PACK_ID for x in choices))
        self.assertNotIn(str(root), json.dumps(plan_result))
        frame = self.root / "frame"
        rc, packet = self.run_cli("freeze", self.brief, "--frame-out", frame, "--font-pack-root", root)
        self.assertEqual(rc, 0, packet)
        self.assertNotIn(str(root), json.dumps(packet))
        self.assertEqual(packet["theme_domains"]["font_pair"], [fp.PACK_ID])
        self.assertTrue(packet["choices"])
        # Resolution is about the frozen recipe, not actual pack availability.
        # Remove an operator file after a successful frame; no I/O to the pack
        # is needed to resolve and no presence claim can appear in the result.
        first_path = next(iter(files))
        (root / first_path).unlink()
        response = self.root / "reply"
        response.write_text(json.dumps({"choice_id": packet["choices"][0]["id"]}), encoding="utf-8")
        candidate = self.root / "resolved"
        with patch("dmh.font_pack.verify_font_pack") as verifier:
            rc, result = self.run_cli("resolve", self.brief, frame, response, "--recipe-out", candidate)
            verifier.assert_not_called()
        self.assertEqual(rc, 0, result)
        self.assertNotIn("fonts", result)
        self.assertEqual(json.loads(candidate.read_bytes())["theme"]["font_pair"], fp.PACK_ID)
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))
        rc, _ = self.build(root)
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())

    def test_build_check_copies_only_pins_notices_and_preserves_originals(self):
        from dmh import font_pack as fp
        source_before = self.write_font_inputs()
        root, files = self.fixture_pack()
        rc, result = self.build(root)
        self.assertEqual(rc, 0, result)
        record = json.loads((self.out / "receipt.json").read_bytes())
        self.assertEqual(record["fonts"], result["fonts"])
        self.assertEqual(record["fonts"]["pack_id"], fp.PACK_ID)
        self.assertFalse(result["verified_delivery"])
        self.assertEqual(record["fonts"]["browser_loaded"], "UNOBSERVED")
        self.assertEqual(record["fonts"]["browser_glyphs"], "UNOBSERVED")
        self.assertEqual(record["assets"], [])
        self.assertEqual({str(p.relative_to(self.out)).replace("\\", "/")
                          for p in self.out.rglob("*") if p.is_file()},
                         {"index.html", "receipt.json"} | {"fonts/" + rel for rel in files})
        for rel, raw in files.items():
            self.assertEqual((self.out / "fonts" / rel).read_bytes(), raw)
            self.assertEqual((root / rel).read_bytes(), raw)
        self.assertEqual(source_before, (self.brief.read_bytes(), self.recipe.read_bytes()))
        rc, checked = self.check()
        self.assertEqual(rc, 3, checked)
        self.assertEqual(checked["fonts"], record["fonts"])
        self.assertEqual(checked["receipt"]["status"], "PASS")

    def test_mutation_or_missing_notice_prevents_publication(self):
        self.write_font_inputs()
        root, files = self.fixture_pack()
        notice = next(p for p in files if p.endswith("OFL.txt"))
        (root / notice).unlink()
        rc, _ = self.build(root)
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())
        (root / notice).write_bytes(files[notice])
        compile_page = cli.compile_page

        def changed(*args):
            html = compile_page(*args)
            (root / notice).write_bytes(b"changed source notice")
            return html

        with patch("dmh.cli.compile_page", side_effect=changed):
            rc, _ = self.build(root)
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())

    def test_failed_output_pack_recheck_cleans_owned_candidate_before_receipt(self):
        from dmh import font_pack as fp
        before = self.write_font_inputs()
        root, files = self.fixture_pack()
        verify = fp.verify_font_pack

        def fail_output(pack_id, pack_root, *, locale):
            if Path(pack_root) == self.out / "fonts":
                return fp.PackCheck("unavailable", "simulated output readback refusal")
            return verify(pack_id, pack_root, locale=locale)

        with patch.object(fp, "verify_font_pack", side_effect=fail_output):
            code, _ = self.build(root)
        self.assertEqual(code, 2)
        self.assertFalse(self.out.exists())
        self.assertFalse(any(p.name.startswith(".dmh-stage-") for p in self.root.iterdir()))
        self.assertEqual(before, (self.brief.read_bytes(), self.recipe.read_bytes()))

    def test_check_tampered_font_or_notice_or_receipt_refused_before_browser(self):
        self.write_font_inputs()
        root, files = self.fixture_pack()
        code, result = self.build(root)
        self.assertEqual(code, 0, result)
        for rel, original in files.items():
            p = self.out / "fonts" / rel
            p.write_bytes(b"!" * len(original))
            with self.subTest(rel=rel), patch("dmh.browser.browser_check") as browser:
                code, _ = self.check("auto")
                self.assertEqual(code, 2)
                browser.assert_not_called()
            p.write_bytes(original)
        receipt = self.out / "receipt.json"
        data = json.loads(receipt.read_bytes())
        data["fonts"]["verified_pack_bytes"] = 1  # integer is not literal boolean evidence
        receipt.write_text(json.dumps(data), encoding="utf-8")
        rc, _ = self.check()
        self.assertEqual(rc, 2)

    def test_marker_stage_refuses_opt_in_without_changing_source(self):
        from dmh.project import START_MARKER, END_MARKER
        self.write_font_inputs()
        source = self.root / "source.html"
        raw = b"<!doctype html><html><body><div>" + START_MARKER + b"old" + END_MARKER + b"</div></body></html>"
        source.write_bytes(raw)
        with patch("dmh.cli.stage_project") as stage:
            rc, result = self.run_cli("stage-region", self.brief, self.recipe, "--source", source,
                                      "--expected-source-sha256", hashlib.sha256(raw).hexdigest(),
                                      "--candidate-out", self.out)
            stage.assert_not_called()
        self.assertEqual(rc, 2)
        self.assertIn("marker staging", result["error"])
        self.assertFalse(self.out.exists())
        self.assertEqual(source.read_bytes(), raw)

    def test_actual_original_pack_integration_when_operator_supplies_it(self):
        import os
        from dmh import font_pack as fp
        root = os.environ.get("DMH_TEST_FONT_PACK_ROOT")
        if not root:
            self.skipTest("optional operator-supplied exact original font pack")
        self.write_font_inputs()
        verified = fp.verify_font_pack(fp.PACK_ID, root, locale="en")
        self.assertEqual(verified.status, "verified_pack_bytes", verified.reason)
        code, result = self.build(root)
        self.assertEqual(code, 0, result)
        self.assertEqual(len(result["fonts"]["files"]), 5)
        self.assertEqual(sum(row["bytes"] for row in result["fonts"]["files"]), 193977)
        for item in verified.files:
            self.assertEqual((self.out / "fonts" / item.asset.path).read_bytes(), item.data)
        rc, report = self.check()
        self.assertEqual(rc, 3, report)
        self.assertEqual(report["fonts"]["browser_loaded"], "UNOBSERVED")
        self.assertEqual(report["fonts"]["browser_glyphs"], "UNOBSERVED")


if __name__ == "__main__":
    unittest.main()

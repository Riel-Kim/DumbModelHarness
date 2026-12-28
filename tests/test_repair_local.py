"""Actual bounded local repair CLI over first-party static fixtures.

No provider, model dispatch, browser launch, arbitrary HTML or source apply.
The only intentional differences are local protocol responses and custody
controls. Real optional KO test uses its operator-supplied original pack.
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

from dmh import cli, font_pack
from dmh.choice import canonical_bytes, freeze_plan, resolve_choice
from dmh.evaluation import semantic_check
from test_repair import fixture, response
from test_cli import _png
from test_font_ko_contract_choice import _korean


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class RepairLocalCLITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.brief = self.root / "brief.json"
        self.req = self.root / "requirements.json"
        self.frame = self.root / "frame.json"
        self.run = self.root / "private-run"
        self.pack = self.root / "pack"

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([str(x) for x in args])
        return rc, out.getvalue().encode("utf-8"), err.getvalue().encode("utf-8")

    def write_inputs(self, b=None, q=None, frame=None, *, font_root=None):
        base, req, _, original = fixture()
        b = base if b is None else b
        q = req if q is None else q
        frame = original if frame is None else frame
        self.brief.write_bytes(canonical_bytes(b))
        self.req.write_bytes(canonical_bytes(q))
        args = ["freeze", self.brief, "--frame-out", self.frame,
                "--eligible", *frame.eligible_choice_ids]
        if font_root is not None:
            args += ["--font-pack-root", font_root]
        code, packet, err = self.call(*args)
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(packet, frame.packet_bytes)
        self.assertEqual(cli._decode_frame(self.frame.read_bytes()), frame)
        return b, q, frame

    def pins(self):
        return tuple(p.read_bytes() for p in (self.brief, self.req, self.frame))

    def start(self, *, run=None, mode="static_only", max_attempts=2, extra=()):
        run = self.run if run is None else run
        code, out, err = self.call("repair-start", self.brief, self.frame, self.req,
                                   "--run-dir", run, "--mode", mode,
                                   "--max-attempts", str(max_attempts), *extra)
        self.assertEqual((code, err), (0, b""), out)
        r = json.loads(out)
        self.assertEqual(r["status"], "READY")
        self.assertEqual(r["next_attempt"], 1)
        self.assertEqual({p.name for p in run.iterdir()}, {"run.json"})
        self.assertFalse(r["verified_delivery"])
        return r

    def step(self, status, ordinal, raw_path, *, run=None, token=None):
        run = self.run if run is None else run
        return self.call("repair-step", run, raw_path, "--run-id", status["controller_run_id"],
                         "--attempt", str(ordinal), "--attempt-token",
                         status["attempt_token"] if token is None else token)

    def assert_refused(self, result):
        rc, out, err = result
        self.assertEqual((rc, out), (2, b""))
        self.assertEqual(json.loads(err)["status"], "fail")

    def test_actual_protocol_refusal_then_single_corrected_static_candidate(self):
        _, _, frame = self.write_inputs()
        originals = self.pins()
        start = self.start()
        a = self.root / "response-1"
        a.write_bytes(b'{"choice_id":"unknown"}')
        b = self.root / "response-2"
        b.write_bytes(response(frame))
        with patch.object(cli, "_build", wraps=cli._build) as build, \
                patch.object(cli, "_evaluate", wraps=cli._evaluate) as evaluate, \
                patch.object(cli, "_check", wraps=cli._check) as check, \
                patch("dmh.browser.browser_check", side_effect=AssertionError("native held")):
            rc, out, err = self.step(start, 1, a)
            self.assertEqual((rc, err), (3, b""))
            first = json.loads(out)
            self.assertEqual(first["status"], "RETRY_READY")
            self.assertEqual(first["next_attempt"], 2)
            slot1 = self.run / "attempt-01"
            self.assertEqual({p.name for p in slot1.iterdir()}, {"response.bin", "feedback.json", "result.json"})
            self.assertEqual((slot1 / "response.bin").read_bytes(), a.read_bytes())
            self.assertEqual(sha((slot1 / "feedback.json").read_bytes()), first["feedback_sha256"])
            self.assertEqual(first["feedback"], json.loads((slot1 / "feedback.json").read_bytes()))
            immutable = {p.name: p.read_bytes() for p in slot1.iterdir()}
            build.assert_not_called()
            evaluate.assert_not_called()
            check.assert_not_called()
            rc, out, err = self.step(first, 2, b)
            self.assertEqual((rc, err), (0, b""))
            second = json.loads(out)
            self.assertEqual(second["status"], "STATIC_ONLY")
            self.assertEqual(second["attempts"], 2)
            self.assertFalse(second["verified_delivery"])
            self.assertEqual(second["human_quality"], "UNOBSERVED")
            self.assertNotIn("attempt_token", second)
            build.assert_called_once()
            evaluate.assert_called_once()
            check.assert_called_once()
            self.assertEqual(check.call_args.args[0].browser, "none")
        artifact = Path(second["accepted_candidate"])
        slot2 = self.run / "attempt-02"
        self.assertEqual(artifact, slot2 / "candidate")
        self.assertEqual({p.name for p in slot2.iterdir()},
                         {"response.bin", "recipe.json", "candidate", "checks.json", "result.json"})
        expected_recipe = frame.plan["choices"][0]["recipe"]
        self.assertEqual((slot2 / "recipe.json").read_bytes(), canonical_bytes(expected_recipe))
        result = json.loads((slot2 / "result.json").read_bytes())
        receipt = (artifact / "receipt.json").read_bytes()
        self.assertEqual(result["artifact_proof"]["build_receipt_sha256"], sha(receipt))
        self.assertEqual(result["artifact_proof"]["page_sha256"], sha((artifact / "index.html").read_bytes()))
        self.assertEqual(json.loads(receipt)["recipe_sha256"], sha((slot2 / "recipe.json").read_bytes()))
        checks = json.loads((slot2 / "checks.json").read_bytes())
        self.assertEqual(checks["common"]["result"]["static_status"], "pass")
        self.assertEqual(checks["check"]["result"]["receipt"]["status"], "PASS")
        self.assertEqual(result["checks_sha256"], sha((slot2 / "checks.json").read_bytes()))
        self.assertEqual({p.name: p.read_bytes() for p in slot1.iterdir()}, immutable)
        self.assertEqual(self.pins(), originals)
        self.assert_refused(self.step(first, 2, b))  # consumed slot cannot replay
        self.assert_refused(self.step(start, 1, a))
        self.assertEqual({p.name for p in self.run.iterdir()},
                         {"run.json", "attempt-01", "attempt-02"})

    def test_static_first_pass_stops_and_desired_render_remains_unobserved(self):
        _, _, frame = self.write_inputs()
        raw = self.root / "reply"
        raw.write_bytes(response(frame))
        prior_inputs = self.pins()
        for mode, expected, code in (("static_only", "STATIC_ONLY", 0),
                                     ("supported_render", "STATIC_RENDER_UNOBSERVED", 3)):
            with self.subTest(mode=mode):
                run = self.root / ("run-" + mode)
                start = self.start(run=run, mode=mode)
                with patch.object(cli, "_check", wraps=cli._check) as observed, \
                        patch("dmh.browser.browser_check", side_effect=AssertionError("native held")):
                    rc, out, err = self.step(start, 1, raw, run=run)
                self.assertEqual((rc, err), (code, b""))
                observed.assert_called_once()
                self.assertEqual(observed.call_args.args[0].browser, "none")
                end = json.loads(out)
                self.assertEqual(end["status"], expected)
                self.assertEqual(end["render_status"], "UNOBSERVED")
                self.assertFalse(end["verified_delivery"])
                self.assertNotIn("attempt_token", end)
                self.assertIsNotNone(end["retained_static_candidate"])
                if mode == "supported_render":
                    self.assertIsNone(end["accepted_candidate"])
                proof_page = Path(end["retained_static_candidate"]) / "index.html"
                page_before = proof_page.read_bytes()
                self.assert_refused(self.step(start, 2, raw, run=run, token="0" * 64))
                self.assertFalse((run / "attempt-02").exists())
                self.assertEqual(proof_page.read_bytes(), page_before)
        self.assertEqual(self.pins(), prior_inputs)

    def test_stale_raw_input_token_and_prior_feedback_refused_before_new_attempt(self):
        _, _, frame = self.write_inputs()
        start = self.start()
        raw = self.root / "reply"
        raw.write_bytes(b"not JSON")
        brief_bytes = self.brief.read_bytes()
        self.brief.write_bytes(brief_bytes + b"\n")  # same JSON, different raw identity
        self.assert_refused(self.step(start, 1, raw))
        self.assertFalse((self.run / "attempt-01").exists())
        self.brief.write_bytes(brief_bytes)  # own test fixture restoration
        self.assert_refused(self.step(start, 1, raw, token="f" * 64))
        self.assertFalse((self.run / "attempt-01").exists())
        rc, out, err = self.step(start, 1, raw)
        self.assertEqual((rc, err), (3, b""))
        first = json.loads(out)
        self.assertEqual(first["status"], "RETRY_READY")
        raw.write_bytes(response(frame))
        feedback = self.run / "attempt-01" / "feedback.json"
        actual = feedback.read_bytes()
        feedback.write_bytes(actual + b" ")
        self.assert_refused(self.step(first, 2, raw))
        self.assertFalse((self.run / "attempt-02").exists())
        self.assertEqual(feedback.read_bytes(), actual + b" ")

    def test_explicit_media_root_frozen_source_bytes_and_selected_output_copy(self):
        b, q, _, _ = fixture()
        b["constraints"]["allow_media"] = True
        b["assets"] = [{"id": "sample", "path": "assets/image.png", "alt": "Original colour square",
                        "license": "Authored fixture", "width": 16, "height": 16,
                        "focal_x": .5, "focal_y": .5}]
        q["media"]["hero"] = {"required": ["sample"], "optional": [], "max": 1}
        whole = freeze_plan(b)
        offered = next(c["id"] for c in whole.plan["choices"]
                       if c["recipe"]["hero"]["layout"] == "split" and c["recipe"]["hero"]["variant"] == "image")
        b, q, frame = self.write_inputs(b, q, freeze_plan(b, eligible_choice_ids=[offered]))
        asset = self.pack / "assets/image.png"
        asset.parent.mkdir(parents=True)
        original = _png()
        asset.write_bytes(original)
        rc, out, err = self.call("repair-start", self.brief, self.frame, self.req,
                                 "--run-dir", self.run)
        self.assertEqual((rc, out), (2, b""))
        self.assertIn(b"explicit asset", err)
        self.assertFalse(self.run.exists())
        ready = self.start(extra=("--assets", self.pack))
        raw = self.root / "reply"
        raw.write_bytes(response(frame))
        asset.write_bytes(_png(colour=(180, 120, 45, 255)))
        self.assert_refused(self.step(ready, 1, raw))
        self.assertFalse((self.run / "attempt-01").exists())
        asset.write_bytes(original)
        originals = self.pins()
        rc, out, err = self.step(ready, 1, raw)
        self.assertEqual((rc, err), (0, b""))
        result = json.loads(out)
        self.assertEqual(result["status"], "STATIC_ONLY")
        candidate = Path(result["accepted_candidate"])
        self.assertEqual((candidate / "assets/image.png").read_bytes(), original)
        self.assertEqual({str(p.relative_to(candidate)) for p in candidate.rglob("*") if p.is_file()},
                         {"index.html", "receipt.json", "assets/image.png"})
        rec = json.loads((candidate / "receipt.json").read_bytes())
        self.assertEqual(rec["assets"][0]["sha256"], sha(original))
        self.assertEqual(asset.read_bytes(), original)
        self.assertEqual(self.pins(), originals)

    def test_oversize_transport_is_unobserved_and_incomplete_slot_not_reused(self):
        self.write_inputs()
        ready = self.start()
        raw = self.root / "reply"
        raw.write_bytes(b"x" * (16 * 1024 + 1))
        rc, out, err = self.step(ready, 1, raw)
        self.assertEqual((rc, err), (3, b""))
        state = json.loads(out)
        self.assertEqual(state["status"], "TRANSPORT_UNOBSERVED")
        self.assertNotIn("attempt_token", state)
        slot = self.run / "attempt-01"
        self.assertEqual({p.name for p in slot.iterdir()}, {"result.json"})
        result = json.loads((slot / "result.json").read_bytes())
        self.assertIsNone(result["response_sha256"])
        self.assertIsNone(result["response_bytes"])
        self.assertEqual(result["response_capture"], "unavailable_or_over_cap")
        self.assertEqual(raw.stat().st_size, 16 * 1024 + 1)
        other = self.root / "other"
        ready = self.start(run=other)
        binding = (other / "run.json").read_bytes()
        self.assert_refused(self.call("repair-start", self.brief, self.frame, self.req,
                                      "--run-dir", other))
        self.assertEqual((other / "run.json").read_bytes(), binding)
        blocked = other / "attempt-01"
        blocked.mkdir()
        sentinel = blocked / "incomplete"
        sentinel.write_bytes(b"owned unfinished state")
        self.assert_refused(self.step(ready, 1, raw, run=other))
        self.assertEqual(sentinel.read_bytes(), b"owned unfinished state")
        self.assertFalse((blocked / "result.json").exists())

    def test_candidate_recipe_or_receipt_drift_does_not_release_or_retry(self):
        _, _, frame = self.write_inputs()
        raw = self.root / "reply"
        raw.write_bytes(response(frame))
        real_build = cli._build
        for change in ("recipe", "receipt", "extra"):
            run = self.root / ("run-" + change)
            ready = self.start(run=run)

            def tamper(args):
                result, rc = real_build(args)
                if rc == 0:
                    # Deliberate mutation of the test's own newly built
                    # private artifact, never of the original user inputs.
                    if change == "recipe":
                        p = Path(args.recipe)
                        p.write_bytes(p.read_bytes() + b"\n")
                    elif change == "receipt":
                        p = Path(args.out) / "receipt.json"
                        p.write_bytes(p.read_bytes() + b"\n")
                    else:
                        (Path(args.out) / "unoffered.txt").write_bytes(b"test unwanted file")
                return result, rc
            with self.subTest(change=change), patch.object(cli, "_build", side_effect=tamper):
                rc, out, err = self.step(ready, 1, raw, run=run)
            if change == "recipe":
                # The private captured recipe itself changed. Do not publish
                # a completed state marker over altered attempt bytes.
                self.assertEqual((rc, out), (2, b""))
                self.assertEqual(json.loads(err)["status"], "fail")
                self.assertFalse((run / "attempt-01/result.json").exists())
            else:
                self.assertEqual((rc, err), (3, b""))
                result = json.loads(out)
                self.assertEqual(result["status"], "HOLD")
                self.assertIsNone(result["accepted_candidate"])
                self.assertNotIn("attempt_token", result)
            self.assertFalse((run / "attempt-02").exists())

    def test_unqualified_offered_frame_is_refused_before_run_creation(self):
        b, q, _, _ = fixture()
        # Explicitly include one admissible and one unapproved default hero
        # excerpt. Start must refuse the whole offered set, not filter it.
        frame = freeze_plan(b, eligible_choice_ids=["p1", "p2"])
        for choice_id, expected in (("p1", "pass"), ("p2", "UNKNOWN")):
            recipe = resolve_choice(b, frame, response(frame, choice=choice_id))
            html, _, own = cli._canonical(b, recipe)
            common = semantic_check(b, html, q)
            self.assertEqual(own["static_status"], "pass")
            self.assertEqual(common["static_status"], expected)
            if expected == "UNKNOWN":
                self.assertTrue(any(x["code"] == "unmapped_copy"
                                    for x in common["review_required"]))
        self.write_inputs(b, q, frame)
        originals = self.pins()
        rc, out, err = self.call("repair-start", self.brief, self.frame, self.req,
                                 "--run-dir", self.run)
        self.assert_refused((rc, out, err))
        self.assertIn("an offered base choice fails static/common prequalification",
                      json.loads(err)["error"])
        self.assertFalse(self.run.exists())
        self.assertEqual(self.pins(), originals)

    @unittest.skipUnless(os.environ.get("DMH_TEST_KO_FONT_PACK_ROOT"), "optional exact supplied KO pack")
    def test_actual_original_ko_pack_repair_render_desire_is_held(self):
        root = os.environ["DMH_TEST_KO_FONT_PACK_ROOT"]
        original = font_pack.verify_font_pack(font_pack.KO_PACK_ID, root, locale="ko")
        self.assertEqual(original.status, "verified_pack_bytes", original.reason)
        _, q, _, _ = fixture()
        b = _korean()
        q["brief_id"] = b["id"]
        q["fixed_copy"] = deepcopy(b["copy"])
        q["scope"].update(
            artifact="single_static_html_with_local_rasters_and_pinned_fonts",
            shared_static_profile="static-local-raster-font-r1",
            font_pack=font_pack.KO_PACK_ID,
        )
        q["media"]["evidence"] = [{"id": x["id"], "required": [], "optional": [], "max": 0}
                                  for x in b["evidence"]]
        # These two axis/text defaults are the fixture's frozen intended
        # set. The unapproved hero excerpts are not offered to the run.
        frame = freeze_plan(b, eligible_choice_ids=["p1", "p3"])
        self.assertEqual(tuple(frame.eligible_choice_ids), ("p1", "p3"))
        for choice_id in frame.eligible_choice_ids:
            recipe = resolve_choice(b, frame, response(frame, choice=choice_id))
            html, _, own = cli._canonical(b, recipe)
            common = semantic_check(b, html, q)
            self.assertEqual(own["static_status"], "pass")
            self.assertEqual(common["static_status"], "pass")
        self.write_inputs(b, q, frame, font_root=root)
        ready = self.start(mode="supported_render", extra=("--font-pack-root", root))
        raw = self.root / "reply"
        raw.write_bytes(response(frame))
        with patch("dmh.browser.browser_check", side_effect=AssertionError("native held")):
            rc, out, err = self.step(ready, 1, raw)
        self.assertEqual((rc, err), (3, b""))
        end = json.loads(out)
        self.assertEqual(end["status"], "STATIC_RENDER_UNOBSERVED")
        self.assertIsNone(end["accepted_candidate"])
        self.assertNotIn("attempt_token", end)
        page = Path(end["retained_static_candidate"])
        receipt = json.loads((page / "receipt.json").read_bytes())
        self.assertEqual(receipt["fonts"]["pack_id"], font_pack.KO_PACK_ID)
        self.assertEqual(len(receipt["fonts"]["files"]), 2)
        self.assertEqual(receipt["fonts"]["browser_loaded"], "UNOBSERVED")
        self.assertEqual(receipt["fonts"]["browser_glyphs"], "UNOBSERVED")
        for item in original.files:
            self.assertEqual((page / "fonts" / item.asset.path).read_bytes(), item.data)
        self.assertEqual(font_pack.verify_font_pack(font_pack.KO_PACK_ID, root, locale="ko"), original)

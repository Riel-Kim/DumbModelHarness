"""Explicit common-context CLI and local repair binding.

Pure tests use actual compiler/checkers against metadata only. File tests
use only temporary synthetic local rasters, no network/model/browser.
"""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dmh import catalog, choice, cli, repair, repair_local
from dmh.contract import ContractError
from test_evaluation import fixture as media_fixture
from test_repair import fixture as repair_fixture, response
from test_cli import _png


def whole_fixture():
    b, _, q = media_fixture()
    for a in b["assets"]:
        a.update(path="assets/" + a["id"] + ".png", width=16, height=16)
    return b, q


def bound_frame(b, q, whole=None):
    return choice.freeze_plan(b, requirements=q, whole_hero_asset_id=whole)


def seal_for(b, q):
    return repair.InputSeal(cli._sha(choice.canonical_bytes(b)),
                            cli._sha(choice.canonical_bytes(q)), "a" * 64)


class PureRequirementsRepairTests(unittest.TestCase):
    def test_bound_pure_context_start_prepare_finish_and_legacy(self):
        b, q, old_seal, old_frame = repair_fixture()
        old = repair.start_run(b, old_frame, q, old_seal)
        self.assertEqual(old.summary()["status"], "READY")
        f = bound_frame(b, q)
        seal = seal_for(b, q)
        state = repair.start_run(b, f, q, seal)
        bad = deepcopy(q)
        bad["copy"]["optional_ui_labels"].append("changed")
        for invalid in (bad, None):
            with self.assertRaises(ContractError):
                repair.start_run(b, f, invalid, seal)
            with self.assertRaises(ContractError):
                repair.prepare_attempt(state, b, f, invalid, seal, response(f))
        pending = repair.prepare_attempt(state, b, f, q, seal, response(f))
        self.assertEqual(pending.pending.state, "ready")
        with self.assertRaises(ContractError):
            repair.finish_attempt(pending, b, f, bad, seal)
        self.assertEqual(repair.finish_attempt(pending, b, f, q, seal).status, "HOLD")
        with self.assertRaises(ContractError):
            repair.start_run(b, old_frame, q, old_seal, whole_hero_asset_id="hero")

    def test_owner_whole_required_at_all_pure_operations(self):
        b, q = whole_fixture()
        f = bound_frame(b, q, "hero")
        seal = seal_for(b, q)
        for value in (None, "fan", True, 1):
            with self.assertRaises(ContractError):
                repair.start_run(b, f, q, seal, whole_hero_asset_id=value)
        state = repair.start_run(b, f, q, seal, whole_hero_asset_id="hero")
        for value in (None, "fan", True):
            with self.assertRaises(ContractError):
                repair.prepare_attempt(state, b, f, q, seal, response(f), whole_hero_asset_id=value)
        pending = repair.prepare_attempt(state, b, f, q, seal, response(f), whole_hero_asset_id="hero")
        self.assertEqual(pending.pending.state, "ready")
        for value in (None, "fan", True):
            with self.assertRaises(ContractError):
                repair.finish_attempt(pending, b, f, q, seal, whole_hero_asset_id=value)
        self.assertEqual(repair.finish_attempt(pending, b, f, q, seal,
                                               whole_hero_asset_id="hero").status, "HOLD")

    def test_cli_requirement_flags_and_publish_gate_with_io_seams(self):
        b, q, _, _ = repair_fixture()
        exact = bound_frame(b, q)
        raw = {"brief": choice.canonical_bytes(b), "req": choice.canonical_bytes(q),
               "frame": cli._encode_frame(exact), "answer": response(exact)}
        def read(specs):
            return [raw[str(path)] for path, _ in specs], lambda: None
        def call(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = cli.main(list(args))
            return rc, out.getvalue().encode(), err.getvalue().encode()
        with patch.object(cli, "_read_inputs", side_effect=read), patch.object(cli, "_publish_file") as publish:
            rc, out, err = call("plan", "brief", "--requirements", "req")
            self.assertEqual((rc, err, json.loads(out)), (0, b"", exact.plan))
            self.assertEqual(call("freeze", "brief", "--frame-out", "frame",
                                  "--requirements", "req"), (0, exact.packet_bytes, b""))
            self.assertEqual(publish.call_args.args[:2], ("frame", raw["frame"]))
            publish.reset_mock()
            cmd = ("resolve", "brief", "frame", "answer", "--recipe-out", "recipe")
            self.assertEqual(call(*cmd)[0], 2)
            publish.assert_not_called()
            self.assertEqual(call(*cmd, "--requirements", "req")[0], 0)
            self.assertEqual(json.loads(publish.call_args.args[1]), exact.plan["choices"][0]["recipe"])
            publish.reset_mock()
            raw["req"] = b"null"
            self.assertEqual(call("freeze", "brief", "--frame-out", "frame",
                                  "--requirements", "req")[0], 2)
            publish.assert_not_called()
            self.assertEqual(call(*cmd, "--requirements", "req")[0], 2)
            publish.assert_not_called()

    def test_local_bound_input_preflight_uses_exact_selected_catalog(self):
        b, q = whole_fixture()
        f = bound_frame(b, q, "hero")
        captured = [choice.canonical_bytes(b), cli._encode_frame(f), choice.canonical_bytes(q)]
        paths = {"brief": "b", "frame": "f", "requirements": "q"}
        with patch.object(cli, "_read_inputs", return_value=(captured, lambda: None)):
            normalized, actual, req, plan, pins, _ = repair_local._read_bound_inputs(
                paths, whole_hero_asset_id="hero")
            self.assertEqual(actual, f)
            self.assertEqual(pins["requirements"], cli._sha(captured[-1]))
            self.assertEqual(repair_local._catalog_hash(), f.catalog_sha256)
            self.assertEqual(repair_local._catalog_hash(), cli._sha(catalog.DEFAULT_CATALOG.read_bytes()))
            self.assertTrue(repair_local._preflight(normalized, actual, req, plan,
                                                    whole_hero_asset_id="hero"))
            with self.assertRaises(ContractError):
                repair_local._read_bound_inputs(paths)
        with patch.object(cli, "_read_inputs", return_value=([*captured[:2], b"null"], lambda: None)):
            with self.assertRaises(ContractError):
                repair_local._read_bound_inputs(paths, whole_hero_asset_id="hero")


    def test_selected_mixed_catalog_raw_and_base_binding(self):
        b, q = whole_fixture()
        q["media"]["evidence"][1] = {"id": "loop", "required": [], "optional": [], "max": 0}
        # Both explicitly forbidden attached media and absent media metadata
        # describe the same allowed per-record mask, not a permission to use extra art.
        no_asset = deepcopy(b)
        no_asset["evidence"][1]["asset_id"] = None
        for brief in (b, no_asset):
            with self.subTest(text_asset=brief["evidence"][1]["asset_id"]):
                f = bound_frame(brief, q)
                self.assertEqual(catalog.catalog_source(brief, q), catalog.MIXED_CATALOG)
                self.assertEqual(repair_local._catalog_hash(brief, q), f.catalog_sha256)
                self.assertEqual(f.catalog_sha256, cli._sha(catalog.MIXED_CATALOG.read_bytes()))
        old = deepcopy(q)
        old["media"]["evidence"][1] = {"id": "loop", "required": [], "optional": ["loop"], "max": 1}
        self.assertEqual(catalog.catalog_source(b, old), catalog.DEFAULT_CATALOG)
        self.assertEqual(repair_local._catalog_hash(b, old), cli._sha(catalog.DEFAULT_CATALOG.read_bytes()))
        self.assertEqual(repair_local._catalog_hash(), cli._sha(catalog.DEFAULT_CATALOG.read_bytes()))

        real = choice._read_catalog_bytes
        def wrong_base(path):
            raw = real(path)
            return raw + b"\n" if path == catalog.DEFAULT_CATALOG else raw

        with patch.object(choice, "_read_catalog_bytes", side_effect=wrong_base):
            with self.assertRaisesRegex(ContractError, "catalog base differs"):
                repair_local._catalog_hash(b, q)

        for changing in (catalog.DEFAULT_CATALOG, catalog.MIXED_CATALOG):
            with self.subTest(changing=changing.name):
                reads = []
                def changed_after_capture(path):
                    raw = real(path)
                    if path == changing:
                        reads.append(path)
                        if len(reads) > 1:
                            return raw + b"\n"
                    return raw
                with patch.object(choice, "_read_catalog_bytes", side_effect=changed_after_capture):
                    with self.assertRaisesRegex(ContractError, "catalog changed during read"):
                        repair_local._catalog_hash(b, q)

class RequirementsLocalWorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.brief = self.root / "brief.json"
        self.req = self.root / "requirements.json"
        self.frame = self.root / "controller.json"
        self.recipe = self.root / "recipe.json"
        self.answer = self.root / "answer.json"
        self.run = self.root / "run"
        self.pack = self.root / "pack"

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([str(x) for x in args])
        return rc, out.getvalue().encode("utf-8"), err.getvalue().encode("utf-8")

    def inputs(self, b, q):
        self.brief.write_bytes(choice.canonical_bytes(b))
        self.req.write_bytes(choice.canonical_bytes(q))
        for a in b["assets"]:
            p = self.pack / a["path"]
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(_png(a["width"], a["height"]))

    def freeze(self, *args):
        return self.call("freeze", self.brief, "--frame-out", self.frame, *args)

    def test_exact_plan_freeze_resolve_and_reject_null_missing_stale_before_writes(self):
        b, q, _, _ = repair_fixture()
        self.inputs(b, q)
        exact = bound_frame(b, q)
        rc, out, err = self.call("plan", self.brief, "--requirements", self.req)
        self.assertEqual((rc, err, json.loads(out)), (0, b"", exact.plan))
        self.assertEqual(self.freeze("--requirements", self.req), (0, exact.packet_bytes, b""))
        self.assertEqual(cli._decode_frame(self.frame.read_bytes()), exact)
        self.answer.write_bytes(response(exact))
        frozen_bytes = self.frame.read_bytes()
        cmd = ("resolve", self.brief, self.frame, self.answer, "--recipe-out", self.recipe)
        rc, _, _ = self.call(*cmd)
        self.assertEqual(rc, 2)
        self.assertFalse(self.recipe.exists())
        stale = deepcopy(q)
        stale["copy"]["optional_ui_labels"].append("Different allowed copy")
        self.req.write_bytes(choice.canonical_bytes(stale))
        self.assertEqual(self.call(*cmd, "--requirements", self.req)[0], 2)
        self.assertFalse(self.recipe.exists())
        self.req.write_bytes(b"null")
        self.assertEqual(self.call(*cmd, "--requirements", self.req)[0], 2)
        self.assertFalse(self.recipe.exists())
        other = self.root / "other-frame"
        self.assertEqual(self.call("freeze", self.brief, "--frame-out", other,
                                   "--requirements", self.req)[0], 2)
        self.assertFalse(other.exists())
        self.req.write_bytes(choice.canonical_bytes(q))
        self.assertEqual(self.call(*cmd, "--requirements", self.req)[0], 0)
        self.assertEqual(json.loads(self.recipe.read_bytes()), exact.plan["choices"][0]["recipe"])
        self.assertEqual(self.frame.read_bytes(), frozen_bytes)

    def test_no_implicit_whole_and_unsupported_requirements_no_frame(self):
        b, q = whole_fixture()
        self.inputs(b, q)
        opts = ("--whole-hero-asset-id", "hero")
        self.assertEqual(self.freeze(*opts)[0], 2)
        self.assertFalse(self.frame.exists())
        self.assertEqual(self.freeze("--requirements", self.req, "--whole-hero-asset-id", "fan")[0], 2)
        self.assertFalse(self.frame.exists())
        # Mixed is now an explicit, narrowly supported mask. An actual
        # required image with no meaningful supplied alt is still unsupported;
        # do not silently select an all-text fallback or invent the missing alt.
        q["media"]["evidence"][1] = {"id": "loop", "required": [], "optional": [], "max": 0}
        next(a for a in b["assets"] if a["id"] == "fan")["alt"] = ""
        self.brief.write_bytes(choice.canonical_bytes(b))
        self.req.write_bytes(choice.canonical_bytes(q))
        rc, out, _ = self.call("plan", self.brief, "--requirements", self.req)
        self.assertEqual((rc, json.loads(out)["choices"]), (3, []))
        self.assertEqual(self.freeze("--requirements", self.req)[0], 2)
        self.assertFalse(self.frame.exists())

    def test_actual_whole_repair_refusal_retry_requires_same_context_and_original_bytes(self):
        b, q = whole_fixture()
        self.inputs(b, q)
        whole = ("--whole-hero-asset-id", "hero")
        exact = bound_frame(b, q, "hero")
        self.assertEqual(self.freeze("--requirements", self.req, *whole), (0, exact.packet_bytes, b""))
        start = ("repair-start", self.brief, self.frame, self.req, "--run-dir", self.run,
                 "--assets", self.pack)
        self.assertEqual(self.call(*start)[0], 2)
        self.assertFalse(self.run.exists())
        self.assertEqual(self.call(*start, "--whole-hero-asset-id", "fan")[0], 2)
        self.assertFalse(self.run.exists())
        raw_req = self.req.read_bytes()
        altered = deepcopy(q)
        altered["copy"]["optional_ui_labels"].append("Not bound")
        self.req.write_bytes(choice.canonical_bytes(altered))
        self.assertEqual(self.call(*start, *whole)[0], 2)
        self.assertFalse(self.run.exists())
        self.req.write_bytes(raw_req)
        rc, out, err = self.call(*start, *whole)
        self.assertEqual((rc, err), (0, b""))
        state = json.loads(out)
        self.assertEqual(json.loads((self.run / "run.json").read_bytes())["whole_hero_asset_id"], "hero")
        self.answer.write_bytes(b'{"choice_id":"not-offered"}')
        step = ("repair-step", self.run, self.answer, "--run-id", state["controller_run_id"],
                "--attempt", "1", "--attempt-token", state["attempt_token"])
        for opt in ((), ("--whole-hero-asset-id", "fan")):
            self.assertEqual(self.call(*step, *opt)[0], 2)
            self.assertEqual({p.name for p in self.run.iterdir()}, {"run.json"})
        self.req.write_bytes(raw_req + b"\n")
        self.assertEqual(self.call(*step, *whole)[0], 2)
        self.assertEqual({p.name for p in self.run.iterdir()}, {"run.json"})
        self.req.write_bytes(raw_req)
        rc, out, err = self.call(*step, *whole)
        self.assertEqual((rc, err), (3, b""))
        retry = json.loads(out)
        self.assertEqual(retry["status"], "RETRY_READY")
        self.answer.write_bytes(response(exact))
        step2 = ("repair-step", self.run, self.answer, "--run-id", state["controller_run_id"],
                 "--attempt", "2", "--attempt-token", retry["attempt_token"])
        self.assertEqual(self.call(*step2)[0], 2)
        self.assertFalse((self.run / "attempt-02").exists())
        rc, out, err = self.call(*step2, *whole)
        self.assertEqual((rc, err), (0, b""))
        done = json.loads(out)
        self.assertEqual(done["status"], "STATIC_ONLY")
        self.assertFalse(done["verified_delivery"])
        self.assertEqual(self.req.read_bytes(), raw_req)
        self.assertEqual(cli._decode_frame(self.frame.read_bytes()), exact)


    def test_mixed_local_catalog_change_refuses_before_start_or_attempt_slots(self):
        b, q = whole_fixture()
        q["media"]["evidence"][1] = {"id": "loop", "required": [], "optional": [], "max": 0}
        self.inputs(b, q)
        f = bound_frame(b, q)
        self.assertEqual(catalog.catalog_source(b, q), catalog.MIXED_CATALOG)
        self.assertEqual(self.freeze("--requirements", self.req), (0, f.packet_bytes, b""))
        original_frame = self.frame.read_bytes()
        original_req = self.req.read_bytes()
        self.assertEqual(f.catalog_sha256, cli._sha(catalog.MIXED_CATALOG.read_bytes()))
        start = ("repair-start", self.brief, self.frame, self.req, "--run-dir", self.run,
                 "--assets", self.pack)
        real = choice._read_catalog_bytes

        def shifted(target):
            def read(path):
                raw = real(path)
                return raw + b"\n" if path == target else raw
            return read

        for path in (catalog.DEFAULT_CATALOG, catalog.MIXED_CATALOG):
            with self.subTest(start_changed=path.name), patch.object(
                    choice, "_read_catalog_bytes", side_effect=shifted(path)):
                self.assertEqual(self.call(*start)[0], 2)
                self.assertFalse(self.run.exists())
        rc, out, err = self.call(*start)
        self.assertEqual((rc, err), (0, b""))
        ready = json.loads(out)
        header = json.loads((self.run / "run.json").read_bytes())
        self.assertEqual(header["catalog_sha256"], f.catalog_sha256)
        self.assertEqual({a["id"] for a in header["dependencies"]["assets"]}, {"hero", "fan"})
        self.answer.write_bytes(b'{"choice_id":"not-offered"}')
        first = ("repair-step", self.run, self.answer, "--run-id", ready["controller_run_id"],
                 "--attempt", "1", "--attempt-token", ready["attempt_token"])
        for path in (catalog.DEFAULT_CATALOG, catalog.MIXED_CATALOG):
            with self.subTest(first_changed=path.name), patch.object(
                    choice, "_read_catalog_bytes", side_effect=shifted(path)):
                self.assertEqual(self.call(*first)[0], 2)
                self.assertEqual({p.name for p in self.run.iterdir()}, {"run.json"})
        rc, out, err = self.call(*first)
        self.assertEqual((rc, err), (3, b""))
        retry = json.loads(out)
        self.assertEqual(retry["status"], "RETRY_READY")
        self.answer.write_bytes(response(f))
        second = ("repair-step", self.run, self.answer, "--run-id", ready["controller_run_id"],
                  "--attempt", "2", "--attempt-token", retry["attempt_token"])
        for path in (catalog.DEFAULT_CATALOG, catalog.MIXED_CATALOG):
            with self.subTest(second_changed=path.name), patch.object(
                    choice, "_read_catalog_bytes", side_effect=shifted(path)):
                self.assertEqual(self.call(*second)[0], 2)
                self.assertEqual({p.name for p in self.run.iterdir()}, {"run.json", "attempt-01"})
        rc, out, err = self.call(*second)
        self.assertEqual((rc, err), (0, b""))
        done = json.loads(out)
        self.assertEqual(done["status"], "STATIC_ONLY")
        self.assertFalse(done["verified_delivery"])
        self.assertEqual(self.frame.read_bytes(), original_frame)
        self.assertEqual(self.req.read_bytes(), original_req)

if __name__ == "__main__":
    unittest.main()

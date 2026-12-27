"""Scripted/model-protocol attempts; no target execution or small-model performance claim."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from harness import cli, engine, model, static_attempt, verify, workspace
from harness.contract import load_contract

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples/csvjson"


class Script:
    model = "script-fixture"

    def __init__(self, *actions):
        self.actions = iter(actions)
        self.frames = []

    def generate(self, frame, max_output, deadline, request_id, *, max_input):
        self.frames.append((frame, max_output, max_input))
        return model.Generation(next(self.actions), model.Usage(100, 20, 0, 0, 0, "synthetic"), "stop")


class StaticAttemptTests(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract(EX / "contract.json")
        self.base = workspace.capture(EX / "project", self.contract.read_paths, self.contract.edit_paths)
        self.changed = self.base.files["csvjson.py"].data.decode().replace(
            '    parser.parse_args()\n', '    parser.add_argument("--columns")\n    parser.parse_args()\n')

    def propose(self):
        return {"action": "propose", "edits": [{"span": "v0:s1", "old": "parser.parse_args()",
                                                 "new": 'parser.add_argument("--columns")\n    parser.parse_args()'}]}

    def test_proposal_is_diagnostic_and_never_executes_subject(self):
        s = Script(self.propose())
        with patch.object(verify, "baseline", side_effect=AssertionError("baseline execution")), \
             patch.object(verify, "verify", side_effect=AssertionError("candidate execution")):
            result = static_attempt.run(self.base, self.contract, s)
        self.assertEqual((result["status"], result["reason"], result["calls"], result["reads"]),
                         ("unverified", "diagnostic_proposal_only", 1, 0))
        self.assertEqual(result["observed_checks"], 0)
        self.assertFalse(result["project_execution"])
        self.assertFalse(result["original_written"])
        self.assertNotIn("patch", result)
        candidate = workspace.apply_patch(self.base, result["diagnostic_patch"])
        self.assertEqual(candidate.digest, result["candidate"])
        self.assertEqual(candidate.files["csvjson.py"].data.decode(), self.changed)
        self.assertEqual(s.frames[0][1:], (1000, 8192))
        self.assertIn('"action":"read"', s.frames[0][0].messages()[0]["content"])
        self.assertEqual(workspace.capture(EX / "project", self.contract.read_paths, self.contract.edit_paths), self.base)

    def test_refusal_invalid_and_out_of_scope_are_not_patches(self):
        actions = [
            (Script({"action": "decline", "reason": "Need an owner choice"}), "model_declined"),
            (Script({"action": "read", "span": "invented"}), "read_not_authorized"),
            (Script({"action": "read", "span": "v0:s1"}), "read_budget_or_duplicate"),
            (Script({"action": "propose", "edits": [{"span": "v0:s999", "old": "x", "new": "y"}]}),
             "static_proposal_rejected"),
        ]
        for script, reason in actions:
            with self.subTest(reason=reason):
                report = static_attempt.run(self.base, self.contract, script)
                self.assertEqual((report["reason"], report["status"]), (reason, "unverified"))
                self.assertNotIn("diagnostic_patch", report)
                self.assertNotIn("patch", report)
                self.assertEqual(report["calls"], 1)
                self.assertEqual(report["reads"], 0)
                self.assertEqual(len(script.frames), 1)
        class Broken(Script):
            def generate(self, *args, **kwargs):
                raise model.ModelActionError("private contents", usage=model.Usage(100, 12, 0, 0, 0, "provider"))
        report = static_attempt.run(self.base, self.contract, Broken())
        self.assertEqual(report["reason"], "malformed_model_action")
        self.assertNotIn("private contents", json.dumps(report))
        self.assertEqual(report["attempts"][0]["usage"]["output_tokens"], 12)

    def test_authorized_read_reframes_without_granting_edit_permission(self):
        from harness.contract import Contract
        contract = Contract.from_request("Change v to 2", read_paths=["target.py", "guide.txt"],
                                         edit_paths=["target.py"])
        base = workspace.Snapshot({"target.py": workspace.FileEntry(b"v = 1\n", 0o644),
                                   "guide.txt": workspace.FileEntry(b"description\n", 0o644)},
                                  frozenset(["target.py"]))
        script = Script({"action": "read", "span": "v0:s2"},
                        {"action": "propose", "edits": [{"span": "v0:s2", "old": "v = 1", "new": "v = 2"}]})
        report = static_attempt.run(base, contract, script)
        self.assertEqual((report["reason"], report["calls"], report["reads"]),
                         ("diagnostic_proposal_only", 2, 1))
        self.assertIn("read to see", script.frames[0][0].messages()[1]["content"])
        self.assertIn("v = 1", script.frames[1][0].messages()[1]["content"])
        draft = workspace.apply_patch(base, report["diagnostic_patch"])
        self.assertEqual(draft.files["guide.txt"], base.files["guide.txt"])
        self.assertEqual(draft.files["target.py"].data, b"v = 2\n")

    def test_no_dispatch_for_material_obligation_or_owner_choice(self):
        qualified = self.contract.revise(change_obligations=["example"])
        script = Script(self.propose())
        result = static_attempt.run(self.base, qualified, script)
        self.assertEqual(result["reason"], "material_changes_need_a_measured_frame")
        self.assertEqual(result["calls"], 0)
        self.assertEqual(script.frames, [])
        with patch.object(type(self.contract), "next_question", return_value="owner choice"):
            result = static_attempt.run(self.base, self.contract, script)
        self.assertEqual(result["status"], "needs_decision")
        self.assertEqual(result["calls"], 0)

    def test_token_mismatch_stops_without_patch(self):
        class BadUsage(Script):
            def generate(self, *args, **kwargs):
                return model.Generation({"action": "decline", "reason": "x"},
                                        model.Usage(source="unknown"), "stop")
        report = static_attempt.run(self.base, self.contract, BadUsage())
        self.assertEqual(report["reason"], "unverified_token_usage")
        self.assertNotIn("patch", report)

    @unittest.skipUnless(workspace.capture_capability().available, "requires Linux descriptor capture")
    def test_cli_local_adapter_dispatch_and_drift_redaction(self):
        with tempfile.TemporaryDirectory() as home:
            repo = Path(home) / "project"
            shutil.copytree(EX / "project", repo)
            target = repo / "csvjson.py"
            initial = target.read_bytes()
            contract_file = Path(home) / "contract.json"
            shutil.copyfile(EX / "contract.json",contract_file)
            action = self.propose()
            def fake_request(_self, method, path, payload, deadline, request_id=None):
                if path == "/v1/models":
                    return {"data": [{"id": "fixture"}]}
                if path == "/v1/chat/completions/input_tokens":
                    return {"object": "response.input_tokens", "input_tokens": 100}
                self.assertEqual(path, "/v1/chat/completions")
                self.assertEqual(payload["model"], "fixture")
                self.assertEqual(payload["n"], 1)
                return {"model": "fixture", "choices": [{"finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(action)}}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 20}}
            def invoke(request):
                with patch.object(model.LocalAdapter,"_request",request), \
                     patch.object(verify,"baseline",side_effect=AssertionError("must not execute")), \
                     patch.object(verify,"verify",side_effect=AssertionError("must not execute")), \
                     redirect_stdout(io.StringIO()) as out:
                    rc = cli.main(["attempt", "--repo", str(repo), "--contract", str(contract_file),
                                   "--endpoint", "http://127.0.0.1:8090/v1", "--model", "fixture"])
                return rc, json.loads(out.getvalue())
            rc, result = invoke(fake_request)
            self.assertEqual(rc, 0)
            self.assertEqual(result["reason"], "diagnostic_proposal_only")
            self.assertEqual(target.read_bytes(), initial)
            self.assertNotIn("patch", result)
            def changed_request(*args, **kwargs):
                if args[2] == "/v1/chat/completions":
                    target.write_bytes(initial + b"# outside modification\n")
                return fake_request(*args, **kwargs)
            rc, result = invoke(changed_request)
            self.assertEqual(rc, 3)
            self.assertEqual(result["reason"], "source_changed_since_capture")
            self.assertNotIn("diagnostic_patch", result)
            self.assertNotIn("candidate", result)
            target.write_bytes(initial)
            def contract_changed_request(*args, **kwargs):
                if args[2] == "/v1/chat/completions":
                    changed = json.loads(contract_file.read_bytes())
                    changed["intent"] += " (revised)"
                    changed["sources"][0]["text"] = changed["intent"]
                    contract_file.write_text(json.dumps(changed))
                return fake_request(*args, **kwargs)
            rc, result = invoke(contract_changed_request)
            self.assertEqual(rc, 3)
            self.assertEqual(result["reason"], "contract_changed_since_capture")
            self.assertNotIn("diagnostic_patch", result)
            self.assertEqual(target.read_bytes(), initial)


class PortableAttemptTests(unittest.TestCase):
    def test_find_then_read_then_propose_within_owner_scope(self):
        from harness.contract import Contract
        contract = Contract.from_request("Update needle", read_paths=["guide.txt", "target.py"],
                                         edit_paths=["target.py"])
        base = workspace.Snapshot({"guide.txt": workspace.FileEntry(b"other\n", 0o644),
                                   "target.py": workspace.FileEntry(b"needle = 1\n", 0o644)},
                                  frozenset(["target.py"]))
        script = Script({"action": "find", "literal": "needle"},
                        {"action": "read", "span": "v0:s2"},
                        {"action": "propose", "edits": [
                            {"span": "v0:s2", "old": "needle = 1", "new": "needle = 2"}]})
        with patch.object(verify, "baseline", side_effect=AssertionError("no target execution")), \
             patch.object(verify, "verify", side_effect=AssertionError("no target execution")):
            report = static_attempt.run(base, contract, script)
        self.assertEqual((report["reason"], report["calls"], report["reads"]),
                         ("diagnostic_proposal_only", 3, 2))
        self.assertGreater(report["lookup_bytes"], 0)
        self.assertIn('"action":"find"', script.frames[0][0].messages()[0]["content"])
        self.assertIn("needle = 1", script.frames[1][0].messages()[1]["content"])
        self.assertNotIn('"action":"find"', script.frames[1][0].messages()[0]["content"])
        self.assertIn("needle = 1", script.frames[2][0].messages()[1]["content"])
        self.assertEqual(workspace.apply_patch(base, report["diagnostic_patch"]).files["target.py"].data,
                         b"needle = 2\n")
        self.assertEqual(base.files["target.py"].data, b"needle = 1\n")
        self.assertNotIn("patch", report)

    def test_lookup_identifies_unread_multichunk_span_without_granting_it(self):
        from harness.contract import Contract
        contract = Contract.from_request("Change needle", read_paths=["target.py"],
                                         edit_paths=["target.py"])
        base = workspace.Snapshot({"target.py": workspace.FileEntry(
            b"prefix = 0\n" * 350 + b"needle = 1\n", 0o644)}, frozenset(["target.py"]))
        script = Script({"action": "find", "literal": "needle"},
                        {"action": "read", "span": "v0:s3"},
                        {"action": "propose", "edits": [
                            {"span": "v0:s3", "old": "needle = 1", "new": "needle = 2"}]})
        report = static_attempt.run(base, contract, script)
        self.assertEqual(report["reason"], "diagnostic_proposal_only")
        self.assertIn("351 [span v0:s3]: needle = 1", script.frames[1][0].messages()[1]["content"])
        self.assertNotIn("needle = 1", script.frames[0][0].messages()[1]["content"])
        self.assertEqual(workspace.apply_patch(base, report["diagnostic_patch"]).files["target.py"].data,
                         b"prefix = 0\n" * 350 + b"needle = 2\n")

    def test_find_cannot_search_outside_owner_scope_or_reuse_read_budget(self):
        from harness.contract import Contract
        contract = Contract.from_request("Update x", read_paths=["guide.txt", "target.py"],
                                         edit_paths=["target.py"])
        base = workspace.Snapshot({"guide.txt": workspace.FileEntry(b"private data\n", 0o644),
                                   "target.py": workspace.FileEntry(b"x = 1\n", 0o644)},
                                  frozenset(["target.py"]))
        for action in ({"action": "find", "literal": "x", "path": "secret.txt"},
                       {"action": "find", "literal": "x", "radius": 100}):
            with self.subTest(action=action):
                script = Script(action)
                report = static_attempt.run(base, contract, script)
                self.assertEqual(report["reason"], "lookup_not_authorized_or_invalid")
                self.assertEqual(report["reads"], 1)
                self.assertEqual(report["lookup_bytes"], 0)
                self.assertNotIn("private data", json.dumps(report))
                self.assertNotIn("diagnostic_patch", report)
        script = Script({"action": "find", "literal": "x"},
                        {"action": "find", "literal": "private"})
        report = static_attempt.run(base, contract, script)
        self.assertEqual(report["reason"], "lookup_budget")
        self.assertEqual((report["reads"], report["calls"]), (1, 2))
        self.assertNotIn("diagnostic_patch", report)
        script = Script({"action": "find", "literal": "private"},
                        {"action": "propose", "edits": [
                            {"span": "v0:s1", "old": "private data", "new": "changed"}]})
        report = static_attempt.run(base, contract, script)
        self.assertEqual(report["reason"], "static_proposal_rejected")
        self.assertNotIn("diagnostic_patch", report)

    def test_attempt_refuses_output_directory_option(self):
        with redirect_stdout(io.StringIO()), patch("sys.stderr", new=io.StringIO()) as errors:
            with self.assertRaises(SystemExit) as caught:
                cli._args(["attempt", "--repo", "project", "--contract", "contract.json",
                           "--endpoint", "http://127.0.0.1:8090/v1", "--model", "fixture",
                           "--out", "uncreated-directory"])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("unrecognized arguments: --out", errors.getvalue())

    def test_unavailable_capture_refuses_before_source_or_model(self):
        with patch.object(workspace, "capture_capability", return_value=workspace.CaptureCapability(
                    False, "requires Linux for native capture")), \
             patch.object(workspace, "capture", side_effect=AssertionError("no target capture")), \
             patch.object(model.LocalAdapter, "_request", side_effect=AssertionError("no model call")), \
             redirect_stdout(io.StringIO()) as out:
            rc = cli.main(["attempt", "--repo", "unopened", "--contract", "unopened.json",
                           "--endpoint", "http://127.0.0.1:8090/v1", "--model", "fixture"])
        result = json.loads(out.getvalue())
        self.assertEqual(rc, 3)
        self.assertEqual(result["status"], "unverified")
        self.assertFalse(result["original_written"])
        self.assertNotIn("diagnostic_patch", result)

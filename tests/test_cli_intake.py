"""Bounded intake CLI integration over synthetic owner-supplied JSON.

Only explicit test files and fresh output paths; no model, browser, assets
discovery, network or project execution.
"""
from __future__ import annotations

from copy import deepcopy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dmh import cli, intake
from dmh.choice import canonical_bytes
from test_intake import _brief, _media, _req


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class IntakeCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.partial = self.root / "partial.json"
        self.req = self.root / "requirements.json"
        self.ids = self.root / "identities.json"
        self.approval = self.root / "approval.json"
        self.locked = self.root / "locked.json"

    def put(self, path, obj):
        # Actual noncanonical source bytes; the controller must not rewrite them.
        path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    def call(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main([str(x) for x in args])
        self.assertEqual(err.getvalue(), "")
        return rc, json.loads(out.getvalue())

    def run_intake(self, origin, *args):
        return self.call("intake", self.partial, "--origin", origin, *args)

    def assert_pending(self, code, result, status):
        self.assertEqual((code, result["status"]), (3, status))
        self.assertFalse(result["brief_file_created"])
        self.assertIsNone(result["brief_file_sha256"])
        self.assertFalse(result["verified_delivery"])
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertFalse(self.locked.exists())

    def test_grouped_owner_questions_stdout_only(self):
        data = {"locale": "ko", "subject": "독립 우편함"}
        self.put(self.partial, data)
        raw = self.partial.read_bytes()
        code, result = self.run_intake("owner", "--brief-out", self.locked)
        self.assert_pending(code, result, "needs_owner_input")
        self.assertEqual([q["id"] for q in result["questions"]],
                         ["purpose", "content", "media"])
        self.assertIn("brief.copy.headline",
                      result["questions"][1]["paths"])
        self.assertIsNone(result["brief"])
        self.assertIsNone(result["binding"])
        self.assertEqual(result["input_sha256"], {"partial": digest(raw)})
        self.assertEqual(self.partial.read_bytes(), raw)
        self.assertEqual({p.name for p in self.root.iterdir()}, {"partial.json"})

    def test_complete_owner_ready_without_confirmation_exact_fresh_brief(self):
        b = _brief()
        b["copy"]["headline"] = "  한 줄 <보기> & 확인  "
        q = _req(b)
        self.put(self.partial, b)
        self.put(self.req, q)
        originals = (self.partial.read_bytes(), self.req.read_bytes())
        rc, report = self.run_intake("owner", "--requirements", self.req)
        self.assertEqual((rc, report["status"]), (0, "ready"))
        self.assertFalse(report["brief_file_created"])
        self.assertIsNone(report["brief_file_sha256"])
        self.assertFalse(self.locked.exists())
        rc, result = self.run_intake("owner", "--requirements", self.req, "--brief-out", self.locked)
        self.assertEqual((rc, result["status"]), (0, "ready"))
        self.assertEqual(result["questions"], [])
        self.assertEqual(result["brief"]["copy"], b["copy"])
        self.assertEqual(result["binding"], report["binding"])
        expected = canonical_bytes(result["brief"])
        self.assertEqual(self.locked.read_bytes(), expected)
        self.assertTrue(result["brief_file_created"])
        self.assertEqual(result["brief_file_sha256"], digest(expected))
        self.assertEqual(result["binding"]["brief_sha256"], digest(expected))
        self.assertEqual(result["input_sha256"],
                         {"partial": digest(originals[0]), "requirements": digest(originals[1])})
        self.assertEqual(result["approval_authenticated"], "UNOBSERVED")
        self.assertFalse(result["verified_delivery"])
        self.assertEqual((self.partial.read_bytes(), self.req.read_bytes()), originals)
        # Existing freeze accepts the exact locked brief; do not change its API.
        frame = self.root / "frame.json"
        rc, _ = self.call("freeze", self.locked, "--frame-out", frame, "--eligible", "p1")
        self.assertEqual(rc, 0)
        self.assertEqual(cli._decode_frame(frame.read_bytes()).brief_sha256,
                         result["binding"]["brief_sha256"])
        rc, refused = self.run_intake("owner", "--requirements", self.req, "--brief-out", self.locked)
        self.assertEqual((rc, refused["status"]), (2, "fail"))
        self.assertEqual(self.locked.read_bytes(), expected)
        self.assertEqual((self.partial.read_bytes(), self.req.read_bytes()), originals)

    def test_proposal_exact_caller_approval_and_changed_binding(self):
        b, identities = _media()
        q = _req(b, required=True)
        self.put(self.partial, b)
        self.put(self.req, q)
        self.put(self.ids, identities)
        context = "a" * 64

        def args(ctx=context):
            return ("--requirements", self.req, "--asset-identities", self.ids,
                    "--context-sha256", ctx, "--brief-out", self.locked)
        rc, proposal = self.run_intake("proposal", *args())
        self.assert_pending(rc, proposal, "proposal")
        self.assertEqual(proposal["asset_files"], "UNOBSERVED")
        self.assertEqual(proposal["approval_authenticated"], "UNOBSERVED")
        self.assertEqual(proposal["binding"]["context_sha256"], context)
        # The test acts as an independently approving controller. Receiving a
        # proposal does not itself create approval or a locked output file.
        self.put(self.approval, proposal["binding"])
        for change in ("context", "copy", "requirements", "identities"):
            with self.subTest(change=change):
                altered_b, altered_q, altered_ids = deepcopy((b, q, identities))
                ctx = context
                if change == "context":
                    ctx = "b" * 64
                elif change == "copy":
                    altered_b["copy"]["headline"] = "편지를 확인하는 방법"
                    altered_q["fixed_copy"] = deepcopy(altered_b["copy"])
                elif change == "requirements":
                    altered_q["copy"]["optional_ui_labels"] = ["안내"]
                else:
                    altered_ids[0]["sha256"] = "b" * 64
                self.put(self.partial, altered_b)
                self.put(self.req, altered_q)
                self.put(self.ids, altered_ids)
                rc, stale = self.run_intake("proposal", *args(ctx), "--approval", self.approval)
                self.assert_pending(rc, stale, "stale_approval")
                self.assertNotEqual(stale["binding"]["identity_sha256"],
                                    proposal["binding"]["identity_sha256"])
        self.put(self.partial, b)
        self.put(self.req, q)
        self.put(self.ids, identities)
        paths = (self.partial, self.req, self.ids, self.approval)
        originals = tuple(path.read_bytes() for path in paths)
        rc, result = self.run_intake("proposal", *args(), "--approval", self.approval)
        self.assertEqual((rc, result["status"]), (0, "ready"))
        self.assertEqual(result["binding"], proposal["binding"])
        self.assertEqual(result["approval_authenticated"], "UNOBSERVED")
        self.assertEqual(result["asset_files"], "UNOBSERVED")
        self.assertEqual(self.locked.read_bytes(), canonical_bytes(result["brief"]))
        self.assertFalse((self.root / "assets").exists())
        self.assertEqual(tuple(path.read_bytes() for path in paths), originals)

    def test_media_missing_or_unauthorized_records_never_lock(self):
        b, identities = _media()
        self.put(self.partial, b)
        self.put(self.req, _req(b, required=True))
        rc, result = self.run_intake("owner", "--requirements", self.req, "--brief-out", self.locked)
        self.assert_pending(rc, result, "needs_controller_input")
        self.assertEqual(result["controller_pending"], ["asset_identities"])
        identities[0]["authorized"] = False
        self.put(self.ids, identities)
        rc, refused = self.run_intake("owner", "--requirements", self.req,
                                     "--asset-identities", self.ids, "--brief-out", self.locked)
        self.assertEqual((rc, refused["status"]), (1, "refused"))
        self.assertFalse(refused["brief_file_created"])
        self.assertFalse(self.locked.exists())
        self.assertIsNone(refused["binding"])

    def test_invalid_supplied_json_and_unknown_scope_not_treated_as_missing(self):
        self.put(self.partial, _brief())
        for path, option, raw in (
                (self.req, "--requirements", b"null"),
                (self.ids, "--asset-identities", b"null"),
                (self.approval, "--approval", b"{}"),
                (self.approval, "--approval", b'{"identity_sha256":"x","identity_sha256":"y"}')):
            with self.subTest(option=option, raw=raw):
                path.write_bytes(raw)
                rc, result = self.run_intake("proposal", option, path, "--brief-out", self.locked)
                self.assertEqual((rc, result["status"]), (2, "fail"))
                self.assertFalse(self.locked.exists())
        b = _brief()
        b["actions"][0]["href"] = "https://example.invalid"
        self.put(self.partial, b)
        rc, refused = self.run_intake("owner", "--brief-out", self.locked)
        self.assertEqual((rc, refused["status"]), (1, "refused"))
        self.assertFalse(refused["brief_file_created"])
        self.assertFalse(self.locked.exists())

    def test_input_drift_refuses_before_any_ready_output_publication(self):
        self.put(self.partial, _brief())
        before = self.partial.read_bytes()
        real = intake.inspect_intake

        def changed(*args, **kwargs):
            result = real(*args, **kwargs)
            self.assertEqual(result.status, "ready")
            # Only this owned test fixture is deliberately changed.
            self.partial.write_bytes(before + b"\n")
            return result
        for output in ((), ("--brief-out", self.locked)):
            with self.subTest(output=bool(output)):
                self.partial.write_bytes(before)
                with patch("dmh.intake.inspect_intake", side_effect=changed):
                    rc, failed = self.run_intake("owner", *output)
                self.assertEqual((rc, failed["status"]), (2, "fail"))
                self.assertIn("input changed", failed["error"])
                self.assertFalse(self.locked.exists())
                self.assertEqual(self.partial.read_bytes(), before + b"\n")
                self.assertEqual({p.name for p in self.root.iterdir()}, {"partial.json"})


if __name__ == "__main__":
    unittest.main()

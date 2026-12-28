"""Bound static gate failures are not malformed model-response retries."""
import json
import unittest
from unittest.mock import patch

from dmh import choice, repair
from dmh.choice import ChoicePrequalificationError
from dmh.contract import ContractError
from test_repair import fixture, response
import test_requirements_cli_repair as helpers
from test_requirements_cli_repair import seal_for


class TypedStaticFailureTests(unittest.TestCase):
    def test_valid_bound_choice_static_failure_is_typed_and_held(self):
        b, q, _, _ = fixture()
        f = choice.freeze_plan(b, requirements=q)
        seal = seal_for(b, q)
        run = repair.start_run(b, f, q, seal)
        raw = response(f, {"theme": {"density": "compact"}})
        self.assertEqual(choice.resolve_choice(b, f, raw, requirements=q)["theme"]["density"], "compact")
        for target, returned, outcome, expected in (
            ("dmh.evaluation.semantic_check", {"static_status": "UNKNOWN"}, "common_unknown", "common_review_required"),
            ("dmh.evaluation.semantic_check", {"static_status": "fail"}, "common_rejected", "common_failed"),
            ("dmh.checks.static_check", {"static_status": "fail"}, "production_rejected", "compiler_static_failed"),
        ):
            with self.subTest(outcome=outcome), patch(target, return_value=returned):
                with self.assertRaises(ChoicePrequalificationError) as refused:
                    choice.resolve_choice(b, f, raw, requirements=q)
                self.assertEqual(refused.exception.outcome, outcome)
                pending = repair.prepare_attempt(run, b, f, q, seal, raw)
                self.assertEqual(pending.pending.state, expected)
                self.assertIsNone(pending.pending.recipe_bytes)
                done = repair.finish_attempt(pending, b, f, q, seal)
                self.assertEqual(done.status, "HOLD")
                self.assertEqual(done.summary()["reason"], expected)
                self.assertIsNone(done.feedback)
                self.assertIsNone(done.accepted)
                self.assertEqual(len(done.attempts), 1)
                with self.assertRaises(ContractError):
                    repair.prepare_attempt(done, b, f, q, seal, raw)

    def test_malformed_or_unoffered_response_still_one_protocol_retry(self):
        b, q, _, _ = fixture()
        f = choice.freeze_plan(b, requirements=q)
        seal = seal_for(b, q)
        run = repair.start_run(b, f, q, seal)
        for raw in (b'{', b'{"choice_id":"not-in-roster"}'):
            p = repair.prepare_attempt(run, b, f, q, seal, raw)
            self.assertEqual(p.pending.state, "response_refused")
            done = repair.finish_attempt(p, b, f, q, seal)
            self.assertEqual(done.status, "RETRY_READY")
            self.assertEqual(json.loads(done.feedback)["issues"], [{"code": "choice_response_refused"}])

    def test_compile_refusal_after_valid_recipe_is_not_transport_failure(self):
        b, q, _, _ = fixture()
        f = choice.freeze_plan(b, requirements=q)
        seal = seal_for(b, q)
        state = repair.start_run(b, f, q, seal)
        with patch("dmh.compiler.compile_page", side_effect=ContractError("bounded compiler refused")):
            pending = repair.prepare_attempt(state, b, f, q, seal, response(f))
        self.assertEqual(pending.pending.state, "compiler_refused")
        result = repair.finish_attempt(pending, b, f, q, seal)
        self.assertEqual(result.status, "HOLD")
        self.assertIsNone(result.feedback)


class TypedStaticFailureLocalTest(unittest.TestCase):
    setUp = helpers.RequirementsLocalWorkflowTests.setUp
    inputs = helpers.RequirementsLocalWorkflowTests.inputs
    call = helpers.RequirementsLocalWorkflowTests.call
    freeze = helpers.RequirementsLocalWorkflowTests.freeze
    def test_bound_local_static_hold_creates_no_retry_slot_or_candidate(self):
        b, q, _, _ = fixture()
        self.inputs(b, q)
        f = choice.freeze_plan(b, requirements=q)
        self.assertEqual(self.freeze("--requirements", self.req)[0], 0)
        rc, out, err = self.call("repair-start", self.brief, self.frame, self.req,
                                 "--run-dir", self.run)
        self.assertEqual((rc, err), (0, b""))
        start = json.loads(out)
        self.answer.write_bytes(response(f, {"theme": {"density": "compact"}}))
        prefix = ("repair-step", self.run, self.answer, "--run-id", start["controller_run_id"])
        with patch("dmh.evaluation.semantic_check", return_value={"static_status": "UNKNOWN"}), \
                patch("dmh.cli._build") as build:
            rc, out, err = self.call(*prefix, "--attempt", "1", "--attempt-token", start["attempt_token"])
            self.assertEqual((rc, err), (3, b""))
            done = json.loads(out)
            self.assertEqual(done["status"], "HOLD")
            self.assertEqual(done["reason"], "common_review_required")
            self.assertNotIn("attempt_token", done)
            self.assertNotIn("feedback", done)
            self.assertEqual({p.name for p in (self.run / "attempt-01").iterdir()},
                             {"response.bin", "result.json"})
            build.assert_not_called()
        self.assertEqual(self.call(*prefix, "--attempt", "2", "--attempt-token", "0" * 64)[0], 2)
        self.assertFalse((self.run / "attempt-02").exists())


if __name__ == "__main__":
    unittest.main()

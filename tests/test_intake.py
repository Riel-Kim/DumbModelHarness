"""Synthetic accounting events, not observations of owner projects or model work."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from harness import cli, workspace
from harness.intake import MAX_LOG, summarize


def wire(*events):
    return ("\n".join(json.dumps(e) for e in events) + "\n").encode()


WINDOW = {"schema": 1, "type": "window", "id": "pilot-01"}


def request(ident):
    return {"type": "request", "id": ident}


def status(ident, stage, outcome):
    return {"type": "status", "id": ident, "stage": stage, "outcome": outcome}


class IntakeTests(unittest.TestCase):
    def test_all_requests_count_even_when_not_dispatched(self):
        result = summarize(wire(WINDOW, request("not-eligible"),
                                status("not-eligible", "eligibility", "unsupported"),
                                request("held"), status("held", "eligibility", "eligible"),
                                status("held", "dispatch", "execution_held"),
                                request("active"), status("active", "eligibility", "eligible"),
                                status("active", "dispatch", "dispatched"),
                                status("active", "proposal", "admitted"),
                                status("active", "evaluation", "unknown"),
                                {"type": "work", "id": "active", "role": "owner", "minutes": 12},
                                {"type": "work", "id": "held", "role": "owner", "minutes": 3},
                                request("pending")))
        self.assertEqual(result["status"], "self_reported_unverified")
        self.assertEqual(result["requests"], 4)
        self.assertEqual(result["outcomes"]["eligibility"]["eligible"], 2)
        self.assertEqual(result["outcomes"]["evaluation"]["unknown"], 1)
        self.assertEqual(result["outcomes"]["delivery"]["delivered"], 0)
        self.assertEqual(result["awaiting"]["eligibility"], 1)
        self.assertEqual(result["active_minutes"]["owner"], 15)
        self.assertFalse(result["project_execution"])

    def test_reported_delivery_requires_reported_change_and_preservation_stage(self):
        result = summarize(wire(WINDOW, request("a"),
                                status("a", "eligibility", "eligible"),
                                status("a", "dispatch", "dispatched"),
                                status("a", "proposal", "admitted"),
                                status("a", "evaluation", "solved"),
                                status("a", "delivery", "delivered")))
        self.assertEqual(result["outcomes"]["delivery"]["delivered"], 1)
        self.assertEqual(sum(result["awaiting"].values()), 0)
        self.assertEqual(result["status"], "self_reported_unverified")
        self.assertNotIn("observed_checks", result)
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            summarize(wire(WINDOW, request("a"), status("a", "eligibility", "eligible"),
                           status("a", "dispatch", "dispatched"),
                           status("a", "proposal", "admitted"),
                           status("a", "evaluation", "failed"), status("a", "delivery", "delivered")))

    def test_invalid_input_fails_closed(self):
        valid = [WINDOW, request("a")]
        invalid = [
            wire(*valid, request("a")),
            wire(*valid, status("b", "eligibility", "eligible")),
            wire(*valid, status("a", "dispatch", "dispatched")),
            wire(*valid, status("a", "eligibility", "withdrawn"),
                 status("a", "dispatch", "dispatched")),
            wire(*valid, status("a", "eligibility", "eligible"),
                 status("a", "eligibility", "eligible")),
            wire(WINDOW, {**request("a"), "source": "secret"}),
            wire(WINDOW, {"type": "work", "id": "a", "role": "owner", "minutes": 1}),
            wire(*valid, {"type": "work", "id": "a", "role": "owner", "minutes": True}),
            wire(*valid, {"type": "work", "id": "a", "role": "owner", "minutes": -1}),
            wire(*valid, {"type": "work", "id": "a", "role": "owner", "minutes": 10081}),
            wire({**WINDOW, "schema": True}),
            b'{"schema":1,"schema":1,"type":"window","id":"w"}\n',
            b'{"schema":1,"type":"window","id":"w"}\n{"type":"request","id":"x","a":NaN}\n',
            wire(WINDOW, request("a")) + b'\n',
            b'\xff',
            b'x' * (MAX_LOG+1),
        ]
        for raw in invalid:
            with self.subTest(raw=raw[:100]), self.assertRaises(ValueError):
                summarize(raw)

    def test_cli_is_offline_and_never_touches_target(self):
        data = wire(WINDOW, request("a"))
        with patch("sys.stdin", new=io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")), \
             patch.object(workspace, "probe", side_effect=AssertionError("no sandbox")), \
             patch.object(workspace, "capture", side_effect=AssertionError("no checkout")), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(["intake"]), 0)
        self.assertEqual(json.loads(output.getvalue())["requests"], 1)

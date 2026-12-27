"""Offline self-reported owner-request accounting; never executes or attests target code."""
import json
import re
from collections import Counter

MAX_LOG = 1 << 20
MAX_EVENTS = 10000
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
STAGES = ("eligibility", "dispatch", "proposal", "evaluation", "delivery")
OUTCOMES = {
    "eligibility": ("eligible", "unsupported", "scope_insufficient", "needs_decision", "withdrawn", "unknown"),
    "dispatch": ("dispatched", "not_dispatched", "execution_held", "unknown"),
    "proposal": ("admitted", "rejected", "declined", "malformed", "no_action", "unknown"),
    "evaluation": ("solved", "failed", "unknown", "execution_held"),
    "delivery": ("delivered", "withheld"),
}
ADVANCE = ("eligible", "dispatched", "admitted", "solved")
ROLES = ("owner", "operator", "reviewer", "evaluator")


def _unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate ledger field")
        obj[key] = value
    return obj


def _nonfinite(_):
    raise ValueError("non-finite ledger value")


def summarize(raw):
    if type(raw) is not bytes or len(raw) > MAX_LOG:
        raise ValueError("ledger exceeds 1 MiB input limit")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError:
        raise ValueError("ledger must be UTF-8") from None
    if not 1 <= len(lines) <= MAX_EVENTS or any(not line.strip() for line in lines):
        raise ValueError("expected 1..10000 nonblank JSONL events")
    records = {}
    counts = {stage: Counter() for stage in STAGES}
    work = Counter()
    window = None
    for index, line in enumerate(lines):
        try:
            event = json.loads(line, object_pairs_hook=_unique, parse_constant=_nonfinite)
        except (ValueError, RecursionError):
            raise ValueError(f"invalid ledger JSON on line {index + 1}") from None
        if type(event) is not dict or type(event.get("id")) is not str or not _ID.fullmatch(event["id"]):
            raise ValueError(f"invalid ledger event/id on line {index + 1}")
        kind = event.get("type")
        if index == 0:
            if event.keys() != {"schema", "type", "id"} or type(event["schema"]) is not int or event["schema"] != 1 or kind != "window":
                raise ValueError("first line must declare a version-1 window")
            window = event["id"]
            continue
        if kind == "request" and event.keys() == {"type", "id"}:
            if event["id"] in records:
                raise ValueError("duplicate request id")
            records[event["id"]] = 0
        elif kind == "status" and event.keys() == {"type", "id", "stage", "outcome"}:
            stage, outcome = event["stage"], event["outcome"]
            if (event["id"] not in records or type(stage) is not str or stage not in OUTCOMES
                    or type(outcome) is not str or outcome not in OUTCOMES[stage]):
                raise ValueError(f"unknown request, stage or outcome on line {index + 1}")
            position = records[event["id"]]
            if position >= len(STAGES) or stage != STAGES[position]:
                raise ValueError(f"out-of-order or repeated stage on line {index + 1}")
            records[event["id"]] = position + 1 if position < len(ADVANCE) and outcome == ADVANCE[position] else len(STAGES)
            counts[stage][outcome] += 1
        elif kind == "work" and event.keys() == {"type", "id", "role", "minutes"}:
            if (event["id"] not in records or type(event["role"]) is not str or event["role"] not in ROLES
                    or type(event["minutes"]) is not int or not 0 <= event["minutes"] <= 10080):
                raise ValueError(f"invalid work event on line {index + 1}")
            work[event["role"]] += event["minutes"]
        else:
            raise ValueError(f"unexpected fields or event type on line {index + 1}")
    awaiting = Counter(STAGES[stage] for stage in records.values() if stage < len(STAGES))
    return {"schema": 1, "status": "self_reported_unverified", "window": window,
            "requests": len(records), "outcomes": {stage: {outcome: counts[stage][outcome] for outcome in OUTCOMES[stage]}
                                                for stage in STAGES},
            "awaiting": {stage: awaiting[stage] for stage in STAGES},
            "active_minutes": {role: work[role] for role in ROLES},
            "project_execution": False, "original_written": False}

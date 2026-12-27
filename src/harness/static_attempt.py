"""Opt-in, bounded model proposals via the existing static diagnostic path only."""
from dataclasses import asdict
import json
import time

from . import engine, model, workspace
from .source_context import find_context, MAX_BYTES as MAX_FIND_BYTES
from .line_edits import _lines

MAX_CALLS = 3
MAX_READS = 2
MAX_TOKENS = 16000
MAX_INPUT = 8192
MAX_OUTPUT = 1000
MAX_SECONDS = 30


def run(base, contract, adapter):
    """Return a diagnostic, never a verification result or a deliverable patch."""
    report = {"schema": 1, "status": "unverified", "reason": "not_attempted",
              "base": base.digest, "contract": contract.digest, "environment": "not_executed",
              "configured_model": adapter.model, "model_identity": "local_server_claim_only",
              "observed_checks": 0, "project_execution": False, "original_written": False,
              "calls": 0, "reads": 0, "lookup_bytes": 0, "attempts": []}
    if contract.next_question():
        report.update(status="needs_decision", reason="owner_decision_required")
        return report
    if getattr(contract,"change_obligations",()):
        report["reason"] = "material_changes_need_a_measured_frame"
        return report
    deadline = time.monotonic() + MAX_SECONDS
    reads = []
    read_actions = 0
    lookups = 0
    lookup = None
    charged = 0
    for number in range(1,MAX_CALLS+1):
        if time.monotonic() >= deadline:
            report["reason"] = "time_budget"
            break
        frames = []
        span_sets = []
        try:
            frame_result = engine.diagnostic(base,contract,reads,anchored=True,_frame_out=frames,_spans_out=span_sets,
                                             _lookup=lookup,
                                             _allow_find=lookups == 0 and read_actions < MAX_READS)
        except (ValueError,model.ModelError):
            report["reason"] = "diagnostic_frame_unavailable"
            break
        if frame_result.get("reason") != "diagnostic_frame" or len(frames) != 1 or len(span_sets) != 1:
            report["reason"] = "diagnostic_frame_unavailable"
            break
        lookup = None
        remaining = min(MAX_INPUT,MAX_TOKENS-charged-MAX_OUTPUT)
        if remaining < 1:
            report["reason"] = "token_budget"
            break
        report["calls"] = number
        try:
            generation = adapter.generate(frames[0],MAX_OUTPUT,deadline,f"static-{number}",max_input=remaining)
        except model.ModelActionError as exc:
            report["attempts"].append({"call":number,"action":"malformed", "usage":asdict(exc.usage) if exc.usage else None})
            report["reason"] = "malformed_model_action"
            break
        except model.ModelError as exc:
            report["attempts"].append({"call":number,"action":"unavailable", "usage":asdict(exc.usage) if exc.usage else None})
            report["reason"] = "model_response_unavailable"
            break
        if time.monotonic() >= deadline:
            report["attempts"].append({"call":number,"action":"deadline_exceeded","usage":asdict(generation.usage)})
            report["reason"] = "time_budget"
            break
        usage = generation.usage
        if (usage.input_tokens is None or usage.output_tokens is None
                or usage.input_tokens + usage.output_tokens > MAX_TOKENS-charged):
            report["attempts"].append({"call":number,"action":"unverified_usage","usage":asdict(usage)})
            report["reason"] = "unverified_token_usage"
            break
        charged += usage.input_tokens + usage.output_tokens
        action = generation.action
        event = {"call":number,"action":action["action"],"usage":asdict(usage)}
        report["attempts"].append(event)
        if action["action"] == "decline":
            report["reason"] = "model_declined"
            break
        if action["action"] == "find":
            if not frames[0].allow_find or read_actions >= MAX_READS:
                report["reason"] = "lookup_budget"
                break
            read_actions += 1
            report["reads"] = read_actions
            lookups += 1
            try:
                read_view = workspace.Snapshot(
                    {path: base.files[path] for path in contract.read_paths}, frozenset())
                span_ids = {}
                by_path = {}
                for span_id, span in span_sets[0].items():
                    by_path.setdefault(span.path, []).append((span.start, span.stop, span_id))
                for path, ranges in by_path.items():
                    ranges.sort()
                    position = 0
                    for line_index, (start, _, _, _) in enumerate(_lines(base.files[path].data)):
                        while position < len(ranges) and start >= ranges[position][1]:
                            position += 1
                        if position < len(ranges) and ranges[position][0] <= start:
                            span_ids[path, line_index] = ranges[position][2]
                lookup, size = find_context(
                    read_view, action["literal"], path=action.get("path"),
                    radius=action.get("radius", 2), remaining=MAX_FIND_BYTES,
                    span_ids=span_ids)
                if not lookup:
                    raise ValueError("lookup output unavailable")
            except (ValueError, KeyError, TypeError, UnicodeError):
                report["reason"] = "lookup_not_authorized_or_invalid"
                break
            report["lookup_bytes"] += size
            event["lookup_bytes"] = size
            continue
        if action["action"] == "read":
            key = action["span"]
            if key in frame_result["shown"] or key in reads or read_actions >= MAX_READS:
                report["reason"] = "read_budget_or_duplicate"
                break
            try:
                next_frame = engine.diagnostic(base,contract,[*reads,key],anchored=True)
            except ValueError:
                report["reason"] = "read_not_authorized"
                break
            if key not in next_frame.get("shown",()):
                report["reason"] = "read_not_authorized"
                break
            reads.append(key)
            read_actions += 1
            report["reads"] = read_actions
            continue
        if action["action"] != "propose":
            report["reason"] = "unsupported_action"
            break
        try:
            proposed = engine.diagnostic(base,contract,reads,anchored=True,
                                         action=json.dumps(action,ensure_ascii=True),
                                         expected_base=base.digest,expected_contract=contract.digest)
        except (ValueError,model.ModelError):
            report["reason"] = "static_proposal_rejected"
            break
        if proposed.get("reason") != "diagnostic_proposal_only":
            report["reason"] = "static_proposal_rejected"
            break
        report.update(reason="diagnostic_proposal_only",candidate=proposed["candidate"],
                      diagnostic_patch=proposed["diagnostic_patch"],
                      diagnostic_patch_sha256=proposed["diagnostic_patch_sha256"])
        break
    else:
        report["reason"] = "call_budget"
    return report

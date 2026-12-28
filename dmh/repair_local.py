"""Local two-attempt custody for the pure repair controller.

Only trusted DMH local services, fresh standalone output, exact inputs and
explicit caller responses. No provider, model dispatch, arbitrary HTML,
original apply or renderer fallback. Native observation remains held here.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import secrets
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

from . import catalog, choice, cli, repair
from .contract import ContractError, validate_brief
from .evaluation import semantic_check

_RUN = "dmh.repair.local-run.v1"
_RESULT = "dmh.repair.local-attempt.v1"
_REPORT_LIMIT = 4 * 1024 * 1024
# Fixed first-party implementation paths, not a repository/file search.
_TOOL_FILES = ("cli.py", "repair_local.py", "repair.py", "contract.py", "choice.py",
               "catalog.py", "compiler.py", "checks.py", "evaluation.py", "browser.py",
               "font_pack.py", "font_css.py", "palette_selection.py")


def _sha(raw):
    return cli._sha(raw)


def _wire(obj):
    return choice.canonical_bytes(obj)


def _digest(obj):
    return _sha(_wire(obj))


def _fields(obj, keys, name):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ContractError("repair-local: malformed " + name)
    return obj


def _json_file(path, limit):
    raw = cli._read_regular(path, limit)
    data = cli._strict_json(raw)
    if _wire(data) != raw:
        raise ContractError("repair-local: noncanonical local receipt")
    return raw, data


def _tool_identity():
    package = Path(__file__).resolve().parent
    return _digest({name: _sha(cli._read_regular(package / name, 256 * 1024))
                    for name in _TOOL_FILES})


def _catalog_hash(brief=None, requirements=None):
    # Local repair has no custom catalog path. Bind the same selected source
    # as freeze_plan, retaining the existing raw base digest on legacy runs.
    source = (catalog.DEFAULT_CATALOG if brief is None else
              catalog.catalog_source(brief, requirements))
    before = choice._read_catalog_bytes(source)
    if source == catalog.DEFAULT_CATALOG:
        return _sha(before)
    if source != catalog.MIXED_CATALOG:
        raise ContractError("repair-local: unsupported selected catalog")
    # The extension identity includes the exact immutable base digest.
    # Validate the selected raw data and both observed source byte captures,
    # not an independently synthesized merged catalog or actor-supplied path.
    base = choice._read_catalog_bytes(catalog.DEFAULT_CATALOG)
    extension = choice._parse(before, catalog.MAX_CATALOG_BYTES)
    if type(extension) is not dict or extension.get("base_sha256") != _sha(base):
        raise ContractError("repair-local: selected catalog base differs")
    catalog.load_catalog(source)
    if (choice._read_catalog_bytes(source) != before
            or choice._read_catalog_bytes(catalog.DEFAULT_CATALOG) != base):
        raise ContractError("repair-local: selected catalog changed during read")
    return _sha(before)


def _directory(path):
    path = cli._local_path(path)
    if not path.is_dir() or path.resolve(strict=True) != path:
        raise ContractError("repair-local: expected exact real local directory")
    return path


def _paths(brief, frame, requirements, asset_root, font_root):
    paths = {k: str(cli._local_path(v)) for k, v in
             (("brief", brief), ("frame", frame), ("requirements", requirements))}
    # An empty media roster can use the ordinary brief parent. If an offered
    # candidate actually references media, require a separately explicit root.
    paths["asset_root"] = str(cli._pack_root(
        asset_root if asset_root is not None else Path(paths["brief"]).parent))
    paths["font_root"] = None if font_root is None else str(font_root)
    return paths


def _read_bound_inputs(paths, *, whole_hero_asset_id=None):
    (b, f, q), verify = cli._read_inputs(((paths["brief"], cli.MAX_JSON),
        (paths["frame"], cli._FRAME_LIMIT), (paths["requirements"], cli.MAX_JSON)))
    brief = validate_brief(cli._strict_json(b))
    frame = cli._decode_frame(f)
    if frame.source_plan.get("catalog_profile") == catalog.GALLERY_PROFILE:
        raise ContractError("repair-local: gallery profile repair is held; use direct freeze/resolve/build/check/evaluate")
    requirements = cli._requirement_data(q)
    try:
        normalized, plan, _ = choice._checked_frame(
            brief, frame, **repair._frame_options(frame, requirements, whole_hero_asset_id))
    except (KeyError, TypeError, AttributeError, IndexError, RecursionError) as exc:
        raise ContractError("repair-local: malformed frozen frame") from exc
    if _catalog_hash(brief, requirements) != frame.catalog_sha256:
        raise ContractError("repair-local: frozen selected catalog no longer matches")
    return normalized, frame, requirements, plan, {
        "brief": _sha(b), "frame": _sha(f), "requirements": _sha(q),
    }, verify


def _preflight(brief, frame, requirements, plan, *, whole_hero_asset_id=None):
    used = {}
    for card in plan["choices"]:
        recipe = choice.resolve_choice(brief, frame, _wire({"choice_id": card["id"]}),
                                       **repair._frame_options(frame, requirements, whole_hero_asset_id))
        html, _, own = cli._canonical(brief, recipe)
        common = semantic_check(brief, html, requirements)
        if own.get("static_status") != "pass" or common.get("static_status") != "pass":
            raise ContractError("repair-local: an offered base choice fails static/common prequalification")
        for rel, meta in cli._used_images(brief, html).items():
            if rel in used and used[rel] != meta:
                raise ContractError("repair-local: ambiguous offered asset identity")
            used[rel] = meta
    return used


def _dependencies(brief, paths, used):
    _, assets = cli._read_assets(cli._pack_root(paths["asset_root"]), used)
    _, fonts = cli._font_payload(brief, paths["font_root"])
    return {"assets": assets, "fonts": fonts}


def _bound_used(brief, deps):
    deps = _fields(deps, {"assets", "fonts"}, "dependency record")
    rows = deps["assets"]
    if type(rows) is not list or len(rows) > len(brief["assets"]):
        raise ContractError("repair-local: invalid dependency roster")
    available = {a["path"]: a for a in brief["assets"]}
    used = {}
    for row in rows:
        _fields(row, {"path", "id", "bytes", "sha256", "width", "height"}, "asset identity")
        rel = row["path"]
        if type(rel) is not str or rel in used or rel not in available:
            raise ContractError("repair-local: changed dependency scope")
        used[rel] = available[rel]
        if row["id"] != used[rel]["id"]:
            raise ContractError("repair-local: changed dependency asset ID")
    return used


def _seal(raw_pins, deps):
    return repair.InputSeal(raw_pins["brief"], raw_pins["requirements"], _digest(deps))


def _token(run_id, ordinal, prior_result=None, prior_feedback=None):
    return _digest({"run_id": run_id, "attempt": ordinal, "prior_result": prior_result,
                    "prior_feedback": prior_feedback})


def _check_location(run, paths):
    if (run.is_relative_to(Path(paths["asset_root"]) / "assets")
            or paths["font_root"] is not None and run.is_relative_to(Path(paths["font_root"]))):
        raise ContractError("repair-local: run must be separate from original media/font files")


def start_local(brief_file, frame_file, requirements_file, run_dir, *,
                asset_root=None, font_pack_root=None, mode="static_only", max_attempts=2,
                whole_hero_asset_id=None):
    """Prequalify frozen choices, then publish a fresh immutable run header."""
    if mode not in ("static_only", "supported_render") or type(max_attempts) is not int or max_attempts not in (1, 2):
        raise ContractError("repair-local: invalid mode or attempt limit")
    run = cli._output_target(run_dir)
    paths = _paths(brief_file, frame_file, requirements_file, asset_root, font_pack_root)
    _check_location(run, paths)
    brief, frame, requirements, plan, raw_pins, verify = _read_bound_inputs(
        paths, whole_hero_asset_id=whole_hero_asset_id)
    used = _preflight(brief, frame, requirements, plan, whole_hero_asset_id=whole_hero_asset_id)
    if used and asset_root is None:
        raise ContractError("repair-local: offered media requires an explicit asset pack root")
    deps = _dependencies(brief, paths, used)
    seal = _seal(raw_pins, deps)
    state = repair.start_run(brief, frame, requirements, seal, mode=mode, max_attempts=max_attempts,
                             whole_hero_asset_id=whole_hero_asset_id)
    tools = _tool_identity()
    header = {"schema": _RUN, "directory": str(run), "nonce": secrets.token_hex(16),
              "paths": paths, "raw_pins": raw_pins, "dependencies": deps,
              "tool_sha256": tools, "catalog_sha256": frame.catalog_sha256,
              "pure_run_id": state.run.id, "mode": state.run.mode,
              "max_attempts": state.run.max_attempts}
    if whole_hero_asset_id is not None:
        header["whole_hero_asset_id"] = whole_hero_asset_id
    run_id = _digest(header)
    header["id"] = run_id

    def check():
        verify()
        if (_catalog_hash(brief, requirements) != frame.catalog_sha256 or _tool_identity() != tools
                or _dependencies(brief, paths, used) != deps):
            raise ContractError("repair-local: original source or tool changed during preflight")

    check()
    run.mkdir(mode=0o700, exist_ok=False)
    # A publication failure leaves an incomplete owned run, not a reusable
    # counter or a directory which may silently be resumed.
    cli._publish_file(run / "run.json", _wire(header), check)
    return {**state.summary(), "controller_run_id": run_id, "next_attempt": 1,
            "attempt_token": _token(run_id, 1), "frame_identity_sha256": frame.identity_sha256}


def _open_run(run_dir, run_id, *, whole_hero_asset_id=None):
    run = _directory(run_dir)
    header_raw, header = _json_file(run / "run.json", cli.MAX_JSON)
    keys = {"schema", "directory", "nonce", "paths", "raw_pins", "dependencies",
            "tool_sha256", "catalog_sha256", "pure_run_id", "mode", "max_attempts", "id"}
    if whole_hero_asset_id is not None:
        if type(whole_hero_asset_id) is not str:
            raise ContractError("repair-local: expected exact whole-hero asset ID")
        keys.add("whole_hero_asset_id")
    _fields(header, keys, "run header/whole hero context")
    if header.get("whole_hero_asset_id") != whole_hero_asset_id:
        raise ContractError("repair-local: changed explicit whole-hero asset ID")
    if (header["schema"] != _RUN or header["directory"] != str(run)
            or header["id"] != run_id
            or _digest({k: v for k, v in header.items() if k != "id"}) != run_id):
        raise ContractError("repair-local: stale or different run identity")
    paths = _fields(header["paths"], {"brief", "frame", "requirements", "asset_root", "font_root"}, "paths")
    if (any(type(paths[k]) is not str or not Path(paths[k]).is_absolute()
            for k in ("brief", "frame", "requirements", "asset_root"))
            or paths["font_root"] is not None and
            (type(paths["font_root"]) is not str or not Path(paths["font_root"]).is_absolute())):
        raise ContractError("repair-local: invalid bound paths")
    _check_location(run, paths)
    if _tool_identity() != header["tool_sha256"]:
        raise ContractError("repair-local: current tool source differs from start")
    brief, frame, requirements, _, raw_pins, verify = _read_bound_inputs(
        paths, whole_hero_asset_id=whole_hero_asset_id)
    if raw_pins != header["raw_pins"] or frame.catalog_sha256 != header["catalog_sha256"]:
        raise ContractError("repair-local: original inputs changed")
    used = _bound_used(brief, header["dependencies"])
    deps = _dependencies(brief, paths, used)
    if deps != header["dependencies"]:
        raise ContractError("repair-local: original media/font bytes changed")
    seal = _seal(raw_pins, deps)
    state = repair.start_run(brief, frame, requirements, seal, mode=header["mode"],
                             max_attempts=header["max_attempts"], whole_hero_asset_id=whole_hero_asset_id)
    if state.run.id != header["pure_run_id"]:
        raise ContractError("repair-local: stale pure run identity")

    def check():
        verify()
        if (cli._read_regular(run / "run.json", cli.MAX_JSON) != header_raw
                or _catalog_hash(brief, requirements) != frame.catalog_sha256 or _tool_identity() != header["tool_sha256"]
                or _dependencies(brief, paths, used) != deps):
            raise ContractError("repair-local: run, source or tool changed")
    return run, header, brief, frame, requirements, seal, state, check


def _put(path, raw, limit):
    if len(raw) > limit:
        raise ContractError("repair-local: output exceeds bound")
    cli._write_new(path, raw)
    if cli._read_regular(path, limit) != raw:
        raise ContractError("repair-local: output readback differs")


def _record(state, run_id, ordinal, parent_result, parent_feedback, capture, checks_sha):
    record = state.attempts[-1]
    a = record.attempt
    return {"schema": _RESULT, "controller_run_id": run_id, "ordinal": ordinal,
            "prior_result_sha256": parent_result, "prior_feedback_sha256": parent_feedback,
            "response_capture": capture, "response_sha256": a.response_sha256,
            "response_bytes": a.response_bytes if capture == "captured" else None,
            "attempt_id": a.id, "attempt_state": a.state, "choice_id": a.choice_id,
            "recipe_sha256": _sha(a.recipe_bytes) if a.recipe_bytes is not None else None,
            "expected_page_sha256": a.expected_page_sha256,
            "own_static_sha256": _sha(a.own_static_bytes) if a.own_static_bytes is not None else None,
            "common_sha256": _sha(a.common_bytes) if a.common_bytes is not None else None,
            "artifact_proof": asdict(record.proof) if record.proof is not None else None,
            "checks_sha256": checks_sha,
            "feedback_sha256": _sha(state.feedback) if state.feedback is not None else None,
            "summary": state.summary()}


def _prior_retry(run, header, brief, frame, requirements, seal, state):
    """Reconstruct only an actual first protocol refusal from exact raw data.

    The held native route cannot produce geometry-repair feedback here. This
    bounded pure check has no build or browser replay and no state deserializer.
    """
    prior = _directory(run / "attempt-01")
    result_raw, result = _json_file(prior / "result.json", cli.MAX_JSON)
    if (type(result) is not dict or result.get("attempt_state") != "response_refused"
            or type(result.get("summary")) is not dict or result["summary"].get("status") != "RETRY_READY"
            or result.get("response_capture") != "captured"
            or result.get("artifact_proof") is not None):
        raise ContractError("repair-local: first attempt is not an admitted protocol-retry state")
    if {p.name for p in prior.iterdir()} != {"response.bin", "feedback.json", "result.json"}:
        raise ContractError("repair-local: prior attempt directory differs")
    response = cli._read_regular(prior / "response.bin", choice.MAX_SUBMISSION_BYTES)
    feedback = cli._read_regular(prior / "feedback.json", repair.MAX_FEEDBACK_BYTES)
    pending = repair.prepare_attempt(state, brief, frame, requirements, seal, response,
                                     whole_hero_asset_id=header.get("whole_hero_asset_id"))
    if pending.pending.state != "response_refused":
        raise ContractError("repair-local: prior refusal does not reconstruct")
    finished = repair.finish_attempt(pending, brief, frame, requirements, seal,
                                     whole_hero_asset_id=header.get("whole_hero_asset_id"))
    expected = _record(finished, header["id"], 1, None, None, "captured", None)
    if finished.status != "RETRY_READY" or finished.feedback != feedback or _wire(expected) != result_raw:
        raise ContractError("repair-local: changed first attempt receipt or feedback")

    def verify_prior():
        if ({p.name for p in prior.iterdir()} != {"response.bin", "feedback.json", "result.json"}
                or cli._read_regular(prior / "result.json", cli.MAX_JSON) != result_raw
                or cli._read_regular(prior / "response.bin", choice.MAX_SUBMISSION_BYTES) != response
                or cli._read_regular(prior / "feedback.json", repair.MAX_FEEDBACK_BYTES) != feedback):
            raise ContractError("repair-local: prior immutable attempt changed")
    return finished, _sha(result_raw), _sha(feedback), verify_prior


def _candidate_capture(candidate, brief, pending, recipe_path, build, header):
    """Read the exact actual artifact, build receipt, and frozen dependencies."""
    _directory(candidate)
    page = cli._read_regular(candidate / "index.html", cli.MAX_PAGE)
    receipt = cli._read_regular(candidate / "receipt.json", cli.MAX_JSON)
    rec = cli._strict_json(receipt)
    page_record = {"path": "index.html", "bytes": len(page), "sha256": _sha(page)}
    if (cli._read_regular(recipe_path, cli.MAX_JSON) != pending.recipe_bytes
            or _sha(page) != pending.expected_page_sha256 or len(page) != pending.expected_page_bytes
            or build.get("output") != str(candidate)
            or build.get("status") != "static_pass_render_unobserved"
            or build.get("rendered") != "UNOBSERVED" or build.get("verified_delivery") is not False
            or build.get("page") != page_record or build.get("receipt_sha256") != _sha(receipt)
            or type(rec) is not dict or rec.get("schema") != "dmh.build.receipt.v1"
            or rec.get("brief_sha256") != header["raw_pins"]["brief"]
            or rec.get("recipe_sha256") != _sha(pending.recipe_bytes) or rec.get("page") != page_record):
        raise ContractError("repair-local: candidate recipe/page/receipt identity differs")
    used = cli._used_images(brief, page.decode("utf-8"))
    _, identities = cli._read_assets(cli._pack_root(candidate), used)
    _, fonts = cli._font_payload(brief, cli._output_font_root(brief, candidate))
    deps = header["dependencies"]
    source_rows = {r["path"]: r for r in deps["assets"]}
    if (identities != build.get("assets") or identities != rec.get("assets")
            or any(source_rows.get(x["path"]) != x for x in identities)
            or fonts != deps["fonts"] or fonts != build.get("fonts") or fonts != rec.get("fonts")
            or ("fonts" in rec) != (fonts is not None) or ("fonts" in build) != (fonts is not None)):
        raise ContractError("repair-local: candidate media/font source identity differs")
    # Only inspect the finite directory closure produced by our static build:
    # no recursion into unexpected files/directories, and no symlink traversal.
    paths = ["index.html", "receipt.json", *(row["path"] for row in identities)]
    if fonts is not None:
        paths.extend(row["path"] for row in fonts["files"])
    children = {PurePosixPath("."): set()}
    for relative in paths:
        p = PurePosixPath(relative)
        for parent, child in ((p.parent, p.name), *((x.parent, x.name) for x in p.parents if str(x) != ".")):
            children.setdefault(parent, set()).add(child)
        for parent in p.parents:
            children.setdefault(parent, set())
    for parent, names in children.items():
        folder = _directory(candidate.joinpath(*parent.parts))
        if {p.name for p in folder.iterdir()} != names:
            raise ContractError("repair-local: candidate contains unexpected paths")
    return page, receipt, identities, fonts


def _observe(slot, header, brief, pending, recipe_path, checks):
    candidate = slot / "candidate"
    paths = header["paths"]
    phase = "build"
    try:
        build, rc = cli._build(SimpleNamespace(brief=paths["brief"], recipe=str(recipe_path),
            out=str(candidate), assets=paths["asset_root"], font_pack_root=paths["font_root"]))
        checks["build"] = {"rc": rc, "result": build}
        if rc != 0:
            return repair.Observation(pending.id, blocker="build_unavailable"), None
        phase = "candidate"
        captured = _candidate_capture(candidate, brief, pending, recipe_path, build, header)
        phase = "check"
        common, code = cli._evaluate(SimpleNamespace(brief=paths["brief"],
            requirements=paths["requirements"], html=str(candidate / "index.html")))
        checks["common"] = {"rc": code, "result": common}
        # Even mode=supported_render intentionally uses none in this first
        # executable slice: native launch is still held, not a simulated PASS.
        check, code = cli._check(SimpleNamespace(brief=paths["brief"], recipe=str(recipe_path),
            page=str(candidate / "index.html"), browser="none"))
        checks["check"] = {"rc": code, "result": check}
        phase = "candidate"
        if _candidate_capture(candidate, brief, pending, recipe_path, build, header) != captured:
            raise ContractError("repair-local: candidate changed during observation")
        if checks["common"]["rc"] != 0 or checks["check"]["rc"] != 3:
            return repair.Observation(pending.id, blocker="operation_refused"), None

        def verify_candidate():
            if _candidate_capture(candidate, brief, pending, recipe_path, build, header) != captured:
                raise ContractError("repair-local: candidate changed before result publication")
        page, receipt, _, _ = captured
        return repair.Observation(pending.id, page_sha256=_sha(page), receipt_bytes=receipt,
                                  check=check, common=common), verify_candidate
    except (ContractError, OSError, ValueError, UnicodeError) as exc:
        checks["blocker"] = {"phase": phase, "type": type(exc).__name__}
        blocker = {"build": "build_unavailable", "check": "check_unavailable",
                   "candidate": "candidate_custody"}[phase]
        return repair.Observation(pending.id, blocker=blocker), None


def step_local(run_dir, raw_response_file, *, run_id, attempt, attempt_token,
               whole_hero_asset_id=None):
    """Consume one current authorized local response, with an exclusive slot."""
    run, header, brief, frame, requirements, seal, state, verify = _open_run(
        run_dir, run_id, whole_hero_asset_id=whole_hero_asset_id)
    if type(attempt) is not int or not 1 <= attempt <= header["max_attempts"]:
        raise ContractError("repair-local: invalid attempt ordinal")
    raw_path = cli._local_path(raw_response_file)
    if raw_path.is_relative_to(run):
        raise ContractError("repair-local: raw response must be supplied outside the private run")
    expected_names = {"run.json"} | ({"attempt-01"} if attempt == 2 else set())
    if {p.name for p in run.iterdir()} != expected_names:
        raise ContractError("repair-local: attempt already exists, is incomplete, or is out of order")
    prior_result = prior_feedback = None
    verify_prior = lambda: None
    if attempt == 2:
        state, prior_result, prior_feedback, verify_prior = _prior_retry(
            run, header, brief, frame, requirements, seal, state)
    if attempt_token != _token(run_id, attempt, prior_result, prior_feedback):
        raise ContractError("repair-local: stale attempt token")
    verify()
    verify_prior()
    slot = run / f"attempt-{attempt:02}"
    slot.mkdir(mode=0o700, exist_ok=False)
    written = {}

    def put(name, raw, limit):
        _put(slot / name, raw, limit)
        written[name] = (raw, limit)

    try:
        raw = cli._read_regular(raw_path, choice.MAX_SUBMISSION_BYTES)
    except (ContractError, OSError):
        # No attributable bounded capture, no fabricated raw SHA/count or
        # speculative response failure. Claimed slot still prevents replay.
        raw = None
    if raw is not None:
        put("response.bin", raw, choice.MAX_SUBMISSION_BYTES)
    capture = "captured" if raw is not None else "unavailable_or_over_cap"
    pending_state = repair.prepare_attempt(state, brief, frame, requirements, seal, raw,
                                            prior_feedback_sha256=prior_feedback,
                                           whole_hero_asset_id=whole_hero_asset_id)
    pending = pending_state.pending
    observation = verify_candidate = checks_sha = None
    if pending.state == "ready":
        put("recipe.json", pending.recipe_bytes, cli.MAX_JSON)
        verify()
        checks = {}
        observation, verify_candidate = _observe(slot, header, brief, pending, slot / "recipe.json", checks)
        checks_raw = _wire(checks)
        put("checks.json", checks_raw, _REPORT_LIMIT)
        checks_sha = _sha(checks_raw)
    # A source change after claim leaves an explicit incomplete slot; no
    # successful marker or actor retry is emitted from changed custody.
    verify()
    verify_prior()
    final = repair.finish_attempt(pending_state, brief, frame, requirements, seal, observation,
                                  whole_hero_asset_id=whole_hero_asset_id)
    if final.feedback is not None:
        if pending.state != "response_refused":
            raise ContractError("repair-local: held native route cannot produce layout retry feedback")
        put("feedback.json", final.feedback, repair.MAX_FEEDBACK_BYTES)
    result = _record(final, run_id, attempt, prior_result, prior_feedback, capture, checks_sha)
    result_raw = _wire(result)

    def verify_final():
        verify()
        verify_prior()
        if verify_candidate is not None:
            verify_candidate()
        for name, (data, limit) in written.items():
            if cli._read_regular(slot / name, limit) != data:
                raise ContractError("repair-local: immutable attempt bytes changed")
    # Final completed marker published last. No mutable counter or resumed
    # incomplete slot. Only fresh owned temporaries are cleaned by primitives.
    cli._publish_file(slot / "result.json", result_raw, verify_final)
    result_sha = _sha(result_raw)
    summary = {**final.summary(), "controller_run_id": run_id, "attempt": attempt,
               "result_sha256": result_sha,
               "accepted_candidate": str(slot / "candidate") if final.accepted else None,
               "retained_static_candidate": str(slot / "candidate") if final.retained_static else None}
    if final.feedback is not None:
        # Exact feedback file is the actor payload; only the controller
        # handles next token and private local paths.
        feedback_sha = _sha(final.feedback)
        summary.update(next_attempt=attempt + 1, feedback_sha256=feedback_sha,
                       attempt_token=_token(run_id, attempt + 1, result_sha, feedback_sha),
                       feedback=json.loads(final.feedback))
    return summary

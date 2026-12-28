"""Small pure intake boundary for owner data, not free-form intent inference.

The caller supplies the owner/proposal distinction and authenticates approval
outside this module. No fact generation, media access, model, files or network.
Ready means the brief is locked for the explicitly supplied context; it does
not prove file rights, rendering or successful delivery.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

from .contract import (
    ContractError, MAX_JSON_BYTES, MAX_ACTIONS, MAX_EVIDENCE, MAX_ASSETS,
    LOCAL_ANCHORS, validate_brief,
)
from .evaluation import _requirements

_BRIEF = {"schema", "id", "locale", "goal", "subject", "audience", "copy",
          "actions", "assets", "evidence", "constraints"}
_COPY = {"headline", "lead", "adjacent_heading", "adjacent_lead", "hero_subject_label"}
_CONSTRAINTS = {"allow_media", "tone", "preserve_marker_scope", "allow_ornament", "font_pack"}
_ACTION = {"id", "label", "href"}
_EVIDENCE = {"id", "title", "body", "label", "asset_id"}
_ASSET = {"id", "path", "alt", "license", "width", "height", "focal_x", "focal_y"}
_IDENTITY = {"id", "path", "sha256", "bytes", "width", "height", "authorized"}
_SHA = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True, slots=True)
class IntakeQuestion:
    id: str
    paths: tuple[str, ...]
    prompt: str


@dataclass(frozen=True, slots=True)
class IntakeBinding:
    brief_sha256: str
    requirements_sha256: str | None
    asset_identities_sha256: str
    context_sha256: str | None
    identity_sha256: str


@dataclass(frozen=True, slots=True)
class IntakeResult:
    status: str
    questions: tuple[IntakeQuestion, ...] = ()
    controller_pending: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    brief: dict | None = None
    binding: IntakeBinding | None = None


def _plain(value, depth=0):
    if depth > 24:
        raise ContractError("intake: excessive JSON nesting")
    if type(value) is dict:
        if any(type(k) is not str for k in value):
            raise ContractError("intake: non-string object key")
        for v in value.values():
            _plain(v, depth + 1)
    elif type(value) is list:
        for v in value:
            _plain(v, depth + 1)
    elif type(value) not in (str, int, float, bool, type(None)):
        raise ContractError("intake: expected plain JSON data")


def _bytes(value):
    try:
        _plain(value)
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(raw) > MAX_JSON_BYTES:
            raise ContractError("intake: JSON exceeds byte limit")
        return raw
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, ContractError):
            raise
        raise ContractError("intake: invalid bounded UTF-8 JSON data") from exc


def _digest(value):
    return hashlib.sha256(_bytes(value)).hexdigest()


def _object(value, allowed, where):
    if type(value) is not dict or not value.keys() <= allowed:
        raise ContractError(f"{where}: invalid or unknown fields")
    return value


def _array(value, maximum, where):
    if type(value) is not list or len(value) > maximum:
        raise ContractError(f"{where}: expected bounded array")
    return value


def _needed(value):
    return value is None or (type(value) is str and not value.strip())


def _add_missing(obj, keys, prefix, output, *, nullable=()):
    for key in sorted(keys):
        if key not in obj or (key not in nullable and _needed(obj[key])):
            output.append(prefix + key)


def _questions(locale, groups):
    korean = locale == "ko"
    prompts = {
        "purpose": ("어떤 주제와 목적, 언어 또는 이동 동작을 원하나요? 빈 동작 목록도 가능합니다."
                    if korean else "What is the subject, goal, output language or local action? An empty action list is fine."),
        "content": ("실제로 넣을 제목과 인접 섹션의 정보·예시를 알려주세요. 없는 항목은 없다고 정해 주세요."
                    if korean else "Supply the headings and adjacent section details/examples. Explicitly confirm if there are none."),
        "media": ("사용할 파일과 허용 범위·권리를 알려주세요. 이미지 없이 진행해도 됩니다."
                  if korean else "Which approved files and media rights should this use? No-media is also fine."),
    }
    return tuple(IntakeQuestion(k, tuple(dict.fromkeys(v)), prompts[k])
                 for k, v in groups.items() if v)


def _identities(brief, records):
    assets = {a["id"]: a for a in brief["assets"]}
    if records is None:
        return [] if not assets else None
    records = _array(records, MAX_ASSETS, "asset_identities")
    seen = {}
    for row in records:
        r = _object(row, _IDENTITY, "asset identity")
        if set(r) != _IDENTITY or type(r["id"]) is not str or r["id"] not in assets or r["id"] in seen:
            raise ContractError("asset identities: exact unique declared records required")
        if r["authorized"] is not True:
            raise ContractError("asset identities: explicit use authorization required")
        a = assets[r["id"]]
        if (r["path"] != a["path"] or type(r["width"]) is not int or type(r["height"]) is not int
                or (r["width"], r["height"]) != (a["width"], a["height"])
                or type(r["bytes"]) is not int or not 1 <= r["bytes"] <= 8 * 1024 * 1024
                or type(r["sha256"]) is not str or _SHA.fullmatch(r["sha256"]) is None):
            raise ContractError("asset identities: metadata differs or invalid digest/size")
        seen[r["id"]] = dict(r)
    if set(seen) != set(assets):
        return None
    return [seen[a["id"]] for a in brief["assets"]]


def inspect_intake(partial: dict, *, origin: str = "owner", requirements: dict | None = None,
                   asset_identities: list[dict] | None = None, context_sha256: str | None = None,
                   approval: IntakeBinding | None = None) -> IntakeResult:
    """Inspect owner-supplied partial brief or proposed draft, without inventing text.

    Explicit empty actions/evidence differ from missing lists. A complete
    owner brief is ready without an extra question; a proposed draft requires
    the caller's explicit approval of its exact binding. Absent requirements
    are not inferred; context_sha256 can bind caller-approved scope/framing.
    """
    try:
        if type(origin) is not str or origin not in ("owner", "proposal"):
            raise ContractError("intake: invalid origin")
        if approval is not None and type(approval) is not IntakeBinding:
            raise ContractError("intake: invalid approval binding")
        if context_sha256 is not None and (
                type(context_sha256) is not str or _SHA.fullmatch(context_sha256) is None):
            raise ContractError("intake: invalid controller context SHA-256")
        b = _object(json.loads(_bytes(partial)), _BRIEF, "brief")
        groups = {"purpose": [], "content": [], "media": []}
        pending = []
        purpose, content, media = groups.values()
        _add_missing(b, {"locale", "goal", "subject"}, "brief.", purpose)
        b.setdefault("schema", "dmh.brief.v1")
        if "locale" in b and b["locale"] is not None and b["locale"] not in ("en", "ko"):
            raise ContractError("brief.locale: expected en or ko")
        b.setdefault("audience", "")
        if "id" not in b and type(b.get("subject")) is str and b["subject"].strip():
            # Mechanical identifier only; never modify a supplied one.
            b["id"] = "brief-" + _digest(b["subject"])[:16]

        copy = _object(b.get("copy", {}), _COPY, "brief.copy")
        b["copy"] = copy
        _add_missing(copy, {"headline", "adjacent_heading"}, "brief.copy.", content)
        if "hero_subject_label" in copy and _needed(copy["hero_subject_label"]):
            content.append("brief.copy.hero_subject_label")
        copy.setdefault("lead", "")
        adjacent_lead_supplied = "adjacent_lead" in copy
        copy.setdefault("adjacent_lead", "")
        if "actions" not in b or b["actions"] is None:
            purpose.append("brief.actions")
        else:
            for i, item in enumerate(_array(b["actions"], MAX_ACTIONS, "brief.actions")):
                a = _object(item, _ACTION, f"brief.actions[{i}]")
                _add_missing(a, _ACTION, f"brief.actions[{i}].", purpose)
                if "href" in a and not _needed(a["href"]) and (
                        type(a["href"]) is not str or a["href"] not in LOCAL_ANCHORS):
                    raise ContractError("brief.actions: external actions are outside this slice")
        if "evidence" not in b or b["evidence"] is None:
            content.append("brief.evidence")
        else:
            for i, item in enumerate(_array(b["evidence"], MAX_EVIDENCE, "brief.evidence")):
                e = _object(item, _EVIDENCE, f"brief.evidence[{i}]")
                _add_missing(e, _EVIDENCE - {"label"}, f"brief.evidence[{i}].",
                             content, nullable={"asset_id"})
            if not b["evidence"] and not adjacent_lead_supplied:
                content.append("brief.copy.adjacent_lead")

        con = _object(b.get("constraints", {}), _CONSTRAINTS, "brief.constraints")
        b["constraints"] = con
        con.setdefault("tone", "")
        con.setdefault("preserve_marker_scope", True)
        if con["preserve_marker_scope"] is not True:
            raise ContractError("brief.constraints.preserve_marker_scope must be true")
        if "assets" not in b or b["assets"] is None:
            if con.get("allow_media") is False:
                b["assets"] = []
            else:
                media.append("brief.assets")
        else:
            assets = _array(b["assets"], MAX_ASSETS, "brief.assets")
            if not assets and "allow_media" not in con:
                con["allow_media"] = False
            for i, item in enumerate(assets):
                a = _object(item, _ASSET, f"brief.assets[{i}]")
                if "alt" not in a or a["alt"] is None:
                    media.append(f"brief.assets[{i}].alt")
                _add_missing(a, {"license"}, f"brief.assets[{i}].", media)
                _add_missing(a, _ASSET - {"alt", "license"}, f"brief.assets[{i}].", pending)
        if "allow_media" not in con or con["allow_media"] is None:
            media.append("brief.constraints.allow_media")
        elif type(con["allow_media"]) is not bool:
            raise ContractError("brief.constraints.allow_media: expected boolean")
        questions = _questions(b.get("locale"), groups)
        if questions or pending:
            return IntakeResult("needs_owner_input" if questions else "needs_controller_input",
                                questions, tuple(dict.fromkeys(pending)))
        normalized = validate_brief(b)
        req = None if requirements is None else _requirements(normalized, json.loads(_bytes(requirements)))
        if req is not None:
            required = {aid for role in [req["media"]["hero"], *req["media"]["evidence"]]
                        for aid in role["required"]}
            missing_alt = [f"brief.assets[{i}].alt" for i, a in enumerate(normalized["assets"])
                           if a["id"] in required and not a["alt"].strip()]
            if missing_alt:
                groups["media"].extend(missing_alt)
                return IntakeResult("needs_owner_input", _questions(normalized["locale"], groups))
        records = _identities(normalized, None if asset_identities is None
                              else json.loads(_bytes(asset_identities)))
        if records is None:
            return IntakeResult("needs_controller_input", controller_pending=("asset_identities",),
                                brief=normalized)
        hashes = {"brief_sha256": _digest(normalized),
                  "requirements_sha256": None if req is None else _digest(req),
                  "asset_identities_sha256": _digest(records),
                  "context_sha256": context_sha256}
        binding = IntakeBinding(**hashes, identity_sha256=_digest({"schema": "dmh.intake.binding.v1", **hashes}))
        if approval is not None and approval != binding:
            return IntakeResult("stale_approval", brief=normalized, binding=binding)
        return IntakeResult("ready" if origin == "owner" or approval == binding else "proposal",
                            brief=normalized, binding=binding)
    except ContractError as exc:
        return IntakeResult("refused", errors=(str(exc),))

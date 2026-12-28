"""Pure marker-bounded staging of an explicitly supplied static HTML source.

The caller pins and authorizes a complete UTF-8 source byte string. This module
never opens, applies to, or writes a file. Marker witnessing is conservative
lexical HTML parsing, not a full-document conformance, safety, permission or
integration validator. Only first-party compiler output can be staged.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from html.parser import HTMLParser
import re

from .checks import static_check
from .compiler import compile_fragment
from .contract import ContractError

START_MARKER = b"<!-- dmh:region:start -->"
END_MARKER = b"<!-- dmh:region:end -->"
MAX_SOURCE_BYTES = 1024 * 1024
MAX_FRAGMENT_BYTES = 1024 * 1024
MAX_CANDIDATE_BYTES = 2 * 1024 * 1024
_MAX_CONTEXT_DEPTH = 128
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
# The existing page's authorized initial slot may be in body or a simple
# explicitly balanced wrapper. Our first-party fragment introduces <main>,
# so do not nest it in an existing main, nav, header, article, form, raw-text
# element, foreign namespace, or arbitrary custom component.
_CONTEXT = frozenset(("html", "body", "div", "section"))
_PARENT = frozenset(("body", "div", "section"))


class ProjectScopeError(ValueError):
    """Supplied static marker scope or generated candidate was refused."""


def _hash(data: bytes) -> str:
    return sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class ScopeReceipt:
    schema: str
    before_sha256: str
    after_sha256: str
    source_bytes: int
    candidate_bytes: int
    replaced_start: int
    replaced_end: int
    inserted_end: int
    removed_region_sha256: str
    fragment_sha256: str
    prefix_sha256: str
    suffix_sha256: str
    prefix_bytes: int
    suffix_bytes: int
    fragment_bytes: int
    changed: bool
    outside_scope_bytes_equal: bool = True
    markers_preserved: bool = True
    fragment_static_status: str = "pass"
    integrated_semantics: str = "UNOBSERVED"
    rendered: str = "UNOBSERVED"
    source_writes_performed: bool = False
    other_files_written: bool = False
    other_files_verified_unchanged: str = "UNOBSERVED"
    verified_delivery: bool = False

    def to_dict(self) -> dict:
        """A detached JSON-compatible copy; the receipt itself is immutable."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ProjectStage:
    candidate: bytes
    receipt: ScopeReceipt


class _MarkerWitness(HTMLParser):
    """Witness two actual comments at the same explicit enclosing element.

    Element-instance numbers distinguish different siblings with the same tag.
    We deliberately do not use a browser-like repair algorithm for ambiguous
    optional/mismatched closures before or between the markers. Non-marked
    HTML is not normalized or reserialized.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[tuple[str, int]] = []
        self.serial = 0
        self.markers: list[tuple[str, tuple[tuple[str, int], ...]]] = []
        self.ambiguous = False
        self.noncanonical_marker = False

    def handle_starttag(self, tag, attrs) -> None:
        if tag in _VOID:
            return
        self.serial += 1
        self.stack.append((tag, self.serial))
        if len(self.stack) > _MAX_CONTEXT_DEPTH:
            raise ProjectScopeError("source context nesting exceeds supported bound")

    def handle_startendtag(self, tag, attrs) -> None:
        # Non-void self-closing HTML can have a different browser structure.
        # Do not infer a stable marker context from that ambiguity.
        # An explicitly closed foreign SVG/MathML element outside the
        # marker context need not make an otherwise ordinary body slot fail.
        foreign = tag in ("svg", "math") or any(t in ("svg", "math") for t, _ in self.stack)
        if tag not in _VOID and not foreign and len(self.markers) < 2:
            self.ambiguous = True

    def handle_endtag(self, tag) -> None:
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
            return
        # The suffix is not a whole-document conformance test. Before or
        # between the comments, mismatched closure makes scope uncertain.
        if len(self.markers) < 2:
            self.ambiguous = True
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_comment(self, data) -> None:
        if data in (" dmh:region:start ", " dmh:region:end "):
            self.markers.append((data.strip(), tuple(self.stack)))
        elif data.strip() in ("dmh:region:start", "dmh:region:end"):
            self.noncanonical_marker = True


def _source_bounds(source: bytes, expected_source_sha256: str) -> tuple[int, int]:
    if type(source) is not bytes:
        raise ProjectScopeError("source must be an explicitly supplied immutable byte string")
    if not source or len(source) > MAX_SOURCE_BYTES:
        raise ProjectScopeError("empty or oversized source")
    if type(expected_source_sha256) is not str or _SHA.fullmatch(expected_source_sha256) is None:
        raise ProjectScopeError("expected source SHA256 must be exact lowercase hexadecimal")
    if _hash(source) != expected_source_sha256:
        raise ProjectScopeError("expected source digest does not match supplied bytes")
    try:
        text = source.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ProjectScopeError("source is not valid UTF-8") from exc
    if "\x00" in text:
        raise ProjectScopeError("source has an unsupported NUL character")
    if source.count(START_MARKER) != 1 or source.count(END_MARKER) != 1:
        raise ProjectScopeError("exactly one start and one end marker required")
    left = source.index(START_MARKER) + len(START_MARKER)
    right = source.index(END_MARKER)
    if left > right:
        raise ProjectScopeError("start and end markers must be in order")

    witness = _MarkerWitness()
    try:
        witness.feed(text)
        witness.close()
    except ProjectScopeError:
        raise
    except (ValueError, AssertionError, RecursionError) as exc:
        raise ProjectScopeError("could not witness source marker context") from exc
    if witness.noncanonical_marker:
        raise ProjectScopeError("ambiguous noncanonical region marker comment")
    if [m[0] for m in witness.markers] != ["dmh:region:start", "dmh:region:end"]:
        raise ProjectScopeError("marker bytes must be two actual ordered HTML comments")
    start_context, end_context = (m[1] for m in witness.markers)
    tags = [tag for tag, _ in start_context]
    if (witness.ambiguous or start_context != end_context or
            tags.count("body") != 1 or not tags or tags[-1] not in _PARENT or
            any(tag not in _CONTEXT for tag in tags)):
        raise ProjectScopeError("markers must share one explicit supported body/wrapper context")
    return left, right


def _compiler_bytes(brief: dict, recipe: dict) -> bytes:
    # No API accepts caller-provided HTML or CSS fragments. Contract validation
    # happens in the canonical compiler; the isolated semantic gate is not a
    # whole-existing-document check or an HTML/CSS sanitizer.
    try:
        fragment = compile_fragment(brief, recipe)
    except ContractError as exc:
        raise ProjectScopeError(f"brief/recipe refused: {exc}") from exc
    if type(fragment) is not str or not fragment.strip():
        raise ProjectScopeError("compiler did not produce a nonempty text fragment")
    try:
        raw = fragment.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise ProjectScopeError("compiler fragment is not valid UTF-8 text") from exc
    if len(raw) > MAX_FRAGMENT_BYTES:
        raise ProjectScopeError("compiler fragment exceeds supported size")
    if b"\x00" in raw or START_MARKER in raw or END_MARKER in raw:
        raise ProjectScopeError("compiler fragment contains unsupported data or reserved marker")
    # Explicit first-slice compiler envelope, not a generic HTML acceptance API.
    if (not fragment.startswith("<style>\n") or not fragment.endswith("</main>") or
            fragment.count("<style>") != 1 or fragment.count("</style>") != 1 or
            fragment.count("<main data-dmh-root") != 1):
        raise ProjectScopeError("unexpected first-party compiler fragment envelope")
    standalone = ("<!doctype html><html><head><meta charset=\"utf-8\">"
                  "</head><body>" + fragment + "</body></html>")
    if static_check(brief, recipe, standalone).get("static_status") != "pass":
        raise ProjectScopeError("isolated generated fragment did not pass static acceptance")
    return raw


def stage_project(source: bytes, *, expected_source_sha256: str,
                  brief: dict, recipe: dict) -> ProjectStage:
    """Return an immutable staged byte candidate after exactly one scoped splice.

    Offsets are half-open byte ranges in the supplied source. Prefix includes
    the exact start comment and suffix includes the exact end comment. No
    newline normalization, HTML serialization, file opening, or apply. This
    does not attest the rest of a project, actual owner authority, a safe/full
    integrated document, or verified delivery.
    """
    left, right = _source_bounds(source, expected_source_sha256)
    raw = _compiler_bytes(brief, recipe)
    prefix, suffix = source[:left], source[right:]
    candidate = prefix + raw + suffix
    if len(candidate) > MAX_CANDIDATE_BYTES:
        raise ProjectScopeError("staged candidate exceeds supported size")
    inserted_end = left + len(raw)
    if (candidate[:left] != prefix or candidate[inserted_end:] != suffix or
            candidate[left - len(START_MARKER):left] != START_MARKER or
            candidate[inserted_end:inserted_end + len(END_MARKER)] != END_MARKER):
        # The splice above makes this invariant explicit rather than inferred.
        raise ProjectScopeError("staged candidate failed byte-preservation check")
    return ProjectStage(candidate=candidate, receipt=ScopeReceipt(
        schema="dmh.project.stage.v1",
        before_sha256=expected_source_sha256,
        after_sha256=_hash(candidate),
        source_bytes=len(source),
        candidate_bytes=len(candidate),
        replaced_start=left,
        replaced_end=right,
        inserted_end=inserted_end,
        removed_region_sha256=_hash(source[left:right]),
        fragment_sha256=_hash(raw),
        prefix_sha256=_hash(prefix),
        suffix_sha256=_hash(suffix),
        prefix_bytes=len(prefix),
        suffix_bytes=len(suffix),
        fragment_bytes=len(raw),
        changed=(candidate != source),
    ))

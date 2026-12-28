"""First-party pure marker-stage tests. No original files or browser execution."""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from hashlib import sha256
import unittest
from unittest.mock import patch

from dmh.compiler import compile_fragment
from dmh.project import (
    END_MARKER, MAX_FRAGMENT_BYTES, MAX_SOURCE_BYTES, START_MARKER,
    ProjectScopeError, stage_project,
)


def _sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _inputs():
    brief = {
        "schema": "dmh.brief.v1",
        "id": "project-scope-fixture", "locale": "ko",
        "goal": "Illustrative reading choices only",
        "subject": "독립 독서 예시", "audience": "Readers",
        "copy": {
            "headline": '짧은 생각, 새로운 <길> & 읽기',
            "lead": "실제 예약 기능이 없는 예시입니다.",
            "adjacent_heading": "예시 순서",
            "adjacent_lead": "다음은 제공된 두 가지 예시입니다.",
        },
        "actions": [{"id": "details", "label": "예시 보기", "href": "#dmh-adjacent"}],
        "assets": [],
        "evidence": [
            {"id": "quiet", "title": "조용한 읽기", "body": "한 문단을 혼자 읽습니다.",
             "label": "예시 10분", "asset_id": None},
            {"id": "pair", "title": "함께 읽기", "body": "두 사람이 의견을 나눕니다.",
             "label": "예시 20분", "asset_id": None},
        ],
        "constraints": {"allow_media": False, "tone": "Quiet editorial", "preserve_marker_scope": True},
    }
    recipe = {
        "schema": "dmh.recipe.v1", "brief_id": brief["id"],
        "hero": {"layout": "axis_stack", "variant": "text", "media_id": None,
                 "action_ids": ["details"], "knobs": {}},
        "adjacent": {"layout": "ruled_ledger", "variant": "text",
                     "evidence_ids": ["quiet", "pair"], "knobs": {}},
        "theme": {
            "palette": {"canvas": "#f5f1e8", "surface": "#fffdf7", "ink": "#17211d",
                        "muted": "#4a5750", "accent": "#264f40",
                        "accent_ink": "#ffffff", "border": "#aab2a9"},
            "font_pair": "system_editorial", "density": "regular",
        },
        "treatments": [],
    }
    return brief, recipe


def _source(inner: bytes = b"<p>old owned region</p>") -> tuple[bytes, bytes, bytes]:
    prefix = (
        '\ufeff<!doctype html>\r\n<html lang="ko"><head>'
        '<meta charset="utf-8"><title>원본 🧭</title></head>\n'
        '<body>\r\n<header><p>고정 é 헤더</p></header>\n'
        '<div class="owner-slot">\r\n'
    ).encode("utf-8") + START_MARKER
    suffix = END_MARKER + (
        '\n</div>\r\n<footer><p>고정 끝 🍂</p></footer>\n</body></html>\r\n'
    ).encode("utf-8")
    return prefix + inner + suffix, prefix, suffix


class ProjectStageTests(unittest.TestCase):
    def setUp(self):
        self.brief, self.recipe = _inputs()

    def stage(self, source: bytes):
        return stage_project(source, expected_source_sha256=_sha(source),
                             brief=self.brief, recipe=self.recipe)

    def test_real_compiler_exact_mixed_newline_unicode_preservation_and_receipt(self):
        original, prefix, suffix = _source("\r\n<section><p>교체할 이전 값</p></section>\n".encode())
        saved = bytes(original)
        fragment = compile_fragment(self.brief, self.recipe).encode("utf-8")
        staged = self.stage(original)
        self.assertEqual(staged.candidate, prefix + fragment + suffix)
        self.assertEqual(original, saved)
        self.assertIsInstance(staged.candidate, bytes)
        self.assertEqual(staged.candidate.count(START_MARKER), 1)
        self.assertEqual(staged.candidate.count(END_MARKER), 1)
        r = staged.receipt
        self.assertEqual(r.before_sha256, _sha(original))
        self.assertEqual(r.after_sha256, _sha(staged.candidate))
        self.assertEqual(r.source_bytes, len(original))
        self.assertEqual(r.candidate_bytes, len(staged.candidate))
        self.assertEqual(r.replaced_start, len(prefix))
        self.assertEqual(r.replaced_end, len(original) - len(suffix))
        self.assertEqual(r.inserted_end, len(prefix) + len(fragment))
        self.assertEqual(r.removed_region_sha256, _sha(original[r.replaced_start:r.replaced_end]))
        self.assertEqual(r.fragment_sha256, _sha(fragment))
        self.assertEqual(r.prefix_sha256, _sha(prefix))
        self.assertEqual(r.suffix_sha256, _sha(suffix))
        self.assertTrue(r.outside_scope_bytes_equal)
        self.assertTrue(r.markers_preserved)
        self.assertTrue(r.changed)
        self.assertEqual(r.fragment_static_status, "pass")
        self.assertEqual(r.integrated_semantics, "UNOBSERVED")
        self.assertEqual(r.rendered, "UNOBSERVED")
        self.assertFalse(r.source_writes_performed)
        self.assertFalse(r.other_files_written)
        self.assertEqual(r.other_files_verified_unchanged, "UNOBSERVED")
        self.assertFalse(r.verified_delivery)

    def test_receipt_and_candidate_immutable_and_detached_dict(self):
        stage = self.stage(_source()[0])
        with self.assertRaises(FrozenInstanceError):
            stage.candidate = b"changed"
        with self.assertRaises(FrozenInstanceError):
            stage.receipt.rendered = "PASS"
        detached = stage.receipt.to_dict()
        detached["rendered"] = "PASS"
        self.assertEqual(stage.receipt.rendered, "UNOBSERVED")

    def test_empty_owned_region_and_deterministic_noop(self):
        original, prefix, suffix = _source(b"")
        first = self.stage(original)
        again = self.stage(original)
        self.assertEqual(first, again)
        self.assertEqual(first.receipt.replaced_start, first.receipt.replaced_end)
        second = self.stage(first.candidate)
        self.assertEqual(second.candidate, first.candidate)
        self.assertEqual(second.receipt.before_sha256, second.receipt.after_sha256)
        self.assertFalse(second.receipt.changed)
        self.assertEqual(second.candidate[:len(prefix)], prefix)
        self.assertEqual(second.candidate[-len(suffix):], suffix)

    def test_unmanaged_header_footer_and_original_script_text_unchanged_without_execution(self):
        # An inert source string for lexical preservation only. No rendering,
        # and no claim that arbitrary untouched source is safe/conforming.
        prefix = b'<!doctype html><html><head><script>/* owner text */</script></head><body>' + START_MARKER
        suffix = END_MARKER + b'<footer>Untouched</footer></body></html>'
        source = prefix + b"<p>Old</p>" + suffix
        result = self.stage(source)
        self.assertTrue(result.candidate.startswith(prefix))
        self.assertTrue(result.candidate.endswith(suffix))
        self.assertEqual(result.receipt.integrated_semantics, "UNOBSERVED")

    def test_balanced_existing_svg_outside_scope_is_unchanged(self):
        prefix = (b'<!doctype html><html><body><header><svg viewBox="0 0 1 1">'
                  b'<path d="M0 0L1 1"/></svg></header>' + START_MARKER)
        suffix = END_MARKER + b"</body></html>"
        original = prefix + b"<p>old</p>" + suffix
        stage = self.stage(original)
        self.assertTrue(stage.candidate.startswith(prefix))
        self.assertTrue(stage.candidate.endswith(suffix))
        self.assertEqual(stage.receipt.integrated_semantics, "UNOBSERVED")

    def assert_source_refused_before_compile(self, source, expected=None):
        if expected is None:
            expected = _sha(source)
        with patch("dmh.project.compile_fragment") as compiler:
            with self.assertRaises(ProjectScopeError):
                stage_project(source, expected_source_sha256=expected,
                              brief=self.brief, recipe=self.recipe)
            compiler.assert_not_called()

    def test_wrong_or_noncanonical_expected_digest_before_compile(self):
        original = _source()[0]
        self.assert_source_refused_before_compile(original, "0" * 64)
        self.assert_source_refused_before_compile(original, _sha(original).upper())
        self.assert_source_refused_before_compile(original, "too-short")
        changed = original.replace(b"\r\n", b"\n", 1)
        self.assert_source_refused_before_compile(changed, _sha(original))

    def test_mutable_or_invalid_utf8_nul_and_oversize_sources_refused(self):
        self.assert_source_refused_before_compile(bytearray(_source()[0]), "0" * 64)
        self.assert_source_refused_before_compile(_source(b"\xff")[0])
        self.assert_source_refused_before_compile(_source(b"\x00")[0])
        self.assert_source_refused_before_compile(b"")
        self.assert_source_refused_before_compile(b"x" * (MAX_SOURCE_BYTES + 1))

    def test_missing_duplicate_reversed_and_noncanonical_marker_refused(self):
        original = _source()[0]
        for bad in (
            original.replace(START_MARKER, b"", 1),
            original.replace(END_MARKER, b"<!--dmh:region:end-->", 1),
            original.replace(START_MARKER, START_MARKER + START_MARKER, 1),
            original.replace(END_MARKER, END_MARKER + END_MARKER, 1),
            b"<html><body>" + END_MARKER + START_MARKER + b"</body></html>",
            original.replace(b"</body>", b"<!--dmh:region:start--></body>", 1),
        ):
            with self.subTest(case=bad[:60]):
                self.assert_source_refused_before_compile(bad)

    def test_literal_marker_bytes_in_attribute_raw_text_or_nested_comment_refused(self):
        pair = START_MARKER + b"old" + END_MARKER
        for bad in (
            b'<html><body><div title="' + pair + b'"></div></body></html>',
            b"<html><head><script>" + pair + b"</script></head><body></body></html>",
            b"<html><body><textarea>" + pair + b"</textarea></body></html>",
            b"<html><body><!-- enclosing comment " + pair + b" --></body></html>",
        ):
            with self.subTest(case=bad[:60]):
                self.assert_source_refused_before_compile(bad)

    def test_marker_scope_requires_same_actual_parent_not_just_tag_or_lexical_order(self):
        for bad in (
            b"<html><body><div>" + START_MARKER + b"</div><div>" + END_MARKER + b"</div></body></html>",
            b"<html><body><div>" + START_MARKER + b"</div>" + END_MARKER + b"</body></html>",
            b"<html><body><main>" + START_MARKER + END_MARKER + b"</main></body></html>",
            b"<html><head>" + START_MARKER + END_MARKER + b"</head><body></body></html>",
            b"<html><body><template>" + START_MARKER + END_MARKER + b"</template></body></html>",
            b"<html><body><p>" + START_MARKER + END_MARKER + b"</p></body></html>",
            b"<div>" + START_MARKER + END_MARKER + b"</div>",
            b"<html><body>" + START_MARKER + b"<div><p>old</div>" + END_MARKER + b"</body></html>",
        ):
            with self.subTest(case=bad[:60]):
                self.assert_source_refused_before_compile(bad)

    def test_invalid_compiler_result_and_fragment_bound_refused(self):
        source = _source()[0]
        for bad in (None, b"bytes", "", "  ", "\ud800", "\x00",
                    "x" * (MAX_FRAGMENT_BYTES + 1),
                    "<main data-dmh-root></main>",
                    "<style>\n</style>\n<main data-dmh-root>" + START_MARKER.decode() + "</main>"):
            with self.subTest(kind=type(bad).__name__):
                with patch("dmh.project.compile_fragment", return_value=bad):
                    with self.assertRaises(ProjectScopeError):
                        self.stage(source)

    def test_isolated_fragment_static_gate_refuses_unexpected_markup(self):
        source = _source()[0]
        fragment = compile_fragment(self.brief, self.recipe)
        # A deliberately inert forbidden element is never executed; this only
        # verifies the first-party static profile refuses a broken compiler result.
        broken = fragment.replace("</main>", "<script></script></main>", 1)
        with patch("dmh.project.compile_fragment", return_value=broken):
            with self.assertRaisesRegex(ProjectScopeError, "static acceptance"):
                self.stage(source)

    def test_contract_scope_flag_false_refused_by_trusted_compiler(self):
        source = _source()[0]
        self.brief["constraints"]["preserve_marker_scope"] = False
        with self.assertRaisesRegex(ProjectScopeError, "brief/recipe refused"):
            self.stage(source)

    def test_candidate_size_gate_if_limit_changes(self):
        source = _source()[0]
        with patch("dmh.project.MAX_CANDIDATE_BYTES", 32):
            with self.assertRaisesRegex(ProjectScopeError, "staged candidate exceeds"):
                self.stage(source)


if __name__ == "__main__":
    unittest.main()

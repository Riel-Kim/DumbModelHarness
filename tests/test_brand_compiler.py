"""Compiled owner label tests. Actual static output, no renderer or file I/O."""
from copy import deepcopy
from hashlib import sha256
from html import escape
import unittest

from dmh.checks import static_check
from dmh.choice import canonical_bytes
from dmh.compiler import compile_fragment, compile_page
from dmh.contract import validate_recipe
from dmh.evaluation import semantic_check
from test_brand_label import fixture as brief_fixture, recipe as base_recipe
from test_compiler import (_without_marker_defaults, _without_panorama_split_title,
                           _without_standalone_canvas_style)


def landings():
    cases = [(layout, variant, None) for layout in ("axis_stack", "split")
             for variant in ("text", "image", "facts", "ornament")]
    cases += [("intro_panorama", "image", mode) for mode in ("center", "split_decision")]
    for profile in ("en-system", "en-pinned", "ko-pinned"):
        for layout, variant, mode in cases:
            yield profile, layout, variant, mode


def prepared(profile, layout, variant, mode, approved):
    b, q = brief_fixture("ko" if profile == "ko-pinned" else "en", label=approved)
    if profile == "en-pinned":
        b["constraints"]["font_pack"] = "en_fraunces_dm"
        q["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                          shared_static_profile="static-local-raster-font-r1",
                          font_pack=b["constraints"]["font_pack"])
    r = base_recipe(b)
    h = r["hero"]
    h.update(layout=layout, variant=variant, media_id=None, knobs={})
    if variant == "image":
        b["constraints"]["allow_media"] = True
        b["assets"] = [{"id": "paper", "path": "assets/paper.webp",
                        "alt": "종이 예시" if profile == "ko-pinned" else "Original paper example",
                        "license": "Synthetic fixture metadata", "width": 1200, "height": 600,
                        "focal_x": .5, "focal_y": .5}]
        h["media_id"] = "paper"
        q["media"]["hero"] = {"required": ["paper"], "optional": [], "max": 1}
    if mode is not None:
        h["knobs"]["intro_mode"] = mode
    if variant == "facts":
        q["copy"]["hero_fact_excerpt_ids"] = [b["evidence"][0]["id"]]
        q["copy"]["optional_ui_labels"] = ["아래 상세 정보에서" if profile == "ko-pinned"
                                             else "From the details below"]
    if variant == "ornament":
        b["constraints"]["allow_ornament"] = True
        if layout == "axis_stack":
            h["knobs"]["content_align"] = "center"
        r["treatments"] = [{"id": "semantic_ornament", "target": "hero",
                            "knobs": {"form": "fold" if layout == "axis_stack" else "weave",
                                      "relief": "contour", "repeats": 3}}]
    return b, r, q


def digest(raw):
    return sha256(raw).hexdigest()


def legacy_matrix_digest():
    records = []
    for profile, layout, variant, mode in landings():
        b, r, q = prepared(profile, layout, variant, mode, False)
        html = compile_page(b, r)
        legacy = _without_standalone_canvas_style(html, b, r)
        if mode == "split_decision":
            legacy = _without_panorama_split_title(legacy)
        record = [profile, layout, variant, mode, digest(legacy.encode("utf-8"))]
        if profile == "en-system":
            fragment = compile_fragment(b, r)
            if mode == "split_decision":
                fragment = _without_panorama_split_title(fragment)
            record.append(digest(_without_marker_defaults(fragment).encode("utf-8")))
        records.append(record)
    return digest(canonical_bytes(records))


def codes(result):
    return {item["code"] for item in result["hard_errors"]}


def markup(b):
    return ('<p class="dmh-label dmh-subject-label" data-role="subject-label">'
            + escape(b["copy"]["hero_subject_label"], quote=True) + "</p>")


class BrandCompilerTests(unittest.TestCase):
    def test_legacy_no_opt_in_matrix_page_and_fragment_digest(self):
        self.assertEqual(legacy_matrix_digest(), "39620ab3a52735ca7b6fd15fa0ca3843d92224223044f98dd9df9ea363bc818a")

    def test_every_existing_hero_variant_show_omit_and_exact_owner_role(self):
        for profile, layout, variant, mode in landings():
            with self.subTest(profile=profile, layout=layout, variant=variant, mode=mode):
                b, r, q = prepared(profile, layout, variant, mode, True)
                before = deepcopy((b, r, q))
                old_b, old_r, _ = prepared(profile, layout, variant, mode, False)
                omitted = compile_page(b, r)  # conditional manual default omit
                self.assertEqual(omitted, compile_page(old_b, old_r))
                self.assertNotIn('data-role="subject-label"', omitted)
                self.assertNotIn(".dmh-subject-label", omitted)
                for knob in ("show", "omit"):
                    actual_r = deepcopy(r)
                    actual_r["hero"]["knobs"]["subject_label"] = knob
                    page = compile_page(b, actual_r)
                    expected = int(knob == "show")
                    self.assertEqual(page.count('data-role="subject-label"'), expected)
                    self.assertEqual(page.count(markup(b)), expected)
                    if expected:
                        self.assertLess(page.index(markup(b)), page.index('<h1 id="dmh-title"'))
                        self.assertIn(".dmh-subject-label", page)
                    else:
                        self.assertEqual(page, omitted)
                    own = static_check(b, actual_r, page)
                    common = semantic_check(b, page, q)
                    self.assertEqual(own["static_status"], "pass", own)
                    self.assertEqual(common["static_status"], "pass", common)
                    self.assertFalse(common["verified_delivery"])
                    if "font_pack" in b["constraints"]:
                        self.assertEqual(common["font_observation"]["literal_text_scalars"], "measured_codepoints")
                        self.assertEqual(common["font_observation"]["browser_loaded"], "UNOBSERVED")
                self.assertEqual((b, r, q), before)

    def test_owner_escaped_label_before_single_headline_and_fragment_scope(self):
        b, r, q = prepared("en-system", "split", "text", None, True)
        b["copy"]["hero_subject_label"] = ' River & Paper "Edition" '
        q["fixed_copy"] = deepcopy(b["copy"])
        r["hero"]["knobs"]["subject_label"] = "show"
        fragment = compile_fragment(b, r)
        page = compile_page(b, r)
        self.assertEqual(fragment.count(markup(b)), 1)
        self.assertEqual(page.count(markup(b)), 1)
        self.assertIn('River &amp; Paper &quot;Edition&quot;', page)
        self.assertEqual(page.count('<h1 id="dmh-title"'), 1)
        self.assertEqual(static_check(b, r, page)["static_status"], "pass")
        self.assertEqual(semantic_check(b, page, q)["static_status"], "pass")

    def test_show_moved_duplicate_hidden_link_or_wrong_literal_refused(self):
        b, r, q = prepared("en-system", "split", "text", None, True)
        r["hero"]["knobs"]["subject_label"] = "show"
        page = compile_page(b, r)
        label = markup(b)
        without = page.replace(label, "", 1)
        changes = {
            "missing": without,
            "duplicate_marked": page.replace(label, label + label, 1),
            "duplicate_unmarked": page.replace(label, label+"<p>River Paper</p>", 1),
            "duplicate_in_prose": page.replace(label, label+"<p>River Paper edition</p>", 1),
            "after_heading": without.replace("</h1>", "</h1>"+label, 1),
            "wrong_region": without.replace('<h2 id="dmh-adjacent-title"', label+'<h2 id="dmh-adjacent-title"', 1),
            "outside": without.replace("</main>", "</main>"+label, 1),
            "hidden": page.replace(label, label.replace(" data-role", " hidden data-role"), 1),
            "focusable": page.replace(label, label.replace(" data-role", ' tabindex="0" data-role'), 1),
            "editable": page.replace(label, label.replace(" data-role", ' contenteditable="true" data-role'), 1),
            "linked": page.replace(label, '<a href="#dmh-adjacent">'+label+"</a>", 1),
            "wrong_literal": page.replace(label, label.replace("River Paper", "River Pages"), 1),
        }
        for name, changed in changes.items():
            with self.subTest(name=name):
                self.assertNotEqual(changed, page)
                result = static_check(b, r, changed)
                self.assertEqual(result["static_status"], "fail", result)
                self.assertTrue(codes(result) & {"subject_label_count", "subject_label_role", "subject_label_association"})

    def test_noninteractive_producer_label_and_enclosing_containers(self):
        b, r, q = prepared("en-system", "split", "text", None, True)
        r["hero"]["knobs"]["subject_label"] = "show"
        page = compile_page(b, r)
        label = markup(b)
        for attribute in ('tabindex="0"', 'tabindex="-1"', 'contenteditable="true"',
                          'contenteditable="false"', 'role="button"'):
            cases = {
                "label": page.replace(label, label.replace(" data-role", " "+attribute+" data-role"), 1),
                "parent": page.replace(label, "<div "+attribute+">"+label+"</div>", 1),
                "hero": page.replace('id="dmh-hero"', 'id="dmh-hero" '+attribute, 1),
                "outside_hero_parent": page.replace("<main ", "<main "+attribute+" ", 1),
            }
            for position, changed in cases.items():
                with self.subTest(position=position, attribute=attribute):
                    self.assertNotEqual(changed, page)
                    own = static_check(b, r, changed)
                    common = semantic_check(b, changed, q)
                    self.assertIn("subject_label_role", codes(own))
                    self.assertIn("subject_label_role", codes(common))
        for approved in (False, True):
            bb, rr, qq = prepared("en-system", "split", "text", None, approved)
            omitted = compile_page(bb, rr).replace("<main ", '<main tabindex="0" ', 1)
            self.assertEqual(static_check(bb, rr, omitted)["static_status"], "pass")
            self.assertEqual(semantic_check(bb, omitted, qq)["static_status"], "pass")
        # A positive neutral enclosing article outside the hero is not
        # disallowed merely because the compact role is opted in.
        outer_article = page.replace("<main ", "<article><main ", 1).replace("</main>", "</main></article>", 1)
        self.assertEqual(static_check(b, r, outer_article)["static_status"], "pass")
        self.assertEqual(semantic_check(b, outer_article, q)["static_status"], "pass")

    def test_omit_cannot_smuggle_label_even_as_unmarked_text(self):
        b, r, q = prepared("en-system", "axis_stack", "text", None, True)
        r["hero"]["knobs"]["subject_label"] = "omit"
        page = compile_page(b, r)
        self.assertEqual(static_check(b, r, page)["static_status"], "pass")
        for injected in (markup(b), "<p>River Paper</p>", "<p>River Paper edition</p>"):
            changed = page.replace('<h1 id="dmh-title"', injected+'<h1 id="dmh-title"', 1)
            result = static_check(b, r, changed)
            self.assertIn("subject_label_count", codes(result))
        # Subject words in genuine longer locked copy are not an extra label.
        b["copy"]["headline"] = "River Paper makes a small place for a page."
        b["copy"]["lead"] = "Choose a River Paper bookmark and read one page."
        q["fixed_copy"] = deepcopy(b["copy"])
        for mode in ("omit", "show"):
            r["hero"]["knobs"]["subject_label"] = mode
            page = compile_page(b, r)
            self.assertEqual(static_check(b, r, page)["static_status"], "pass")
            self.assertEqual(semantic_check(b, page, q)["static_status"], "pass")


if __name__ == "__main__":
    unittest.main()

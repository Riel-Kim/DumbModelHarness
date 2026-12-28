import html
import unittest
from copy import deepcopy

from dmh.checks import static_check


def inputs():
    brief = {
        "schema": "dmh.brief.v1",
        "id": "tile-study",
        "locale": "ko",
        "goal": "Introduce a fictional material study.",
        "subject": "A local material sample collection",
        "audience": "Visitors",
        "copy": {
            "headline": "재료의 결을 살펴보세요",
            "lead": "빛과 표면이 만들어 내는 차이를 비교합니다.",
            "adjacent_heading": "두 가지 독립적인 샘플",
            "adjacent_lead": "아래는 설명을 위한 가상의 샘플입니다.",
        },
        "actions": [{"id": "explore", "label": "샘플 보기", "href": "#dmh-adjacent"}],
        "assets": [
            {"id": "hero-media", "path": "assets/hero.webp", "alt": "Original study object",
             "license": "owner-generated original", "width": 960, "height": 640,
             "focal_x": 0.5, "focal_y": 0.5},
            {"id": "first-media", "path": "assets/first.webp", "alt": "First original sample",
             "license": "owner-generated original", "width": 640, "height": 640,
             "focal_x": 0.5, "focal_y": 0.5},
            {"id": "second-media", "path": "assets/second.webp", "alt": "Second original sample",
             "license": "owner-generated original", "width": 640, "height": 640,
             "focal_x": 0.5, "focal_y": 0.5},
        ],
        "evidence": [
            {"id": "first", "title": "Warm & matte", "body": "A fictional ceramic swatch.",
             "asset_id": "first-media", "label": "Sample A"},
            {"id": "second", "title": "Cool & smooth", "body": "A fictional glazed swatch.",
             "asset_id": "second-media", "label": "Sample B"},
        ],
        "constraints": {"allow_media": True, "tone": "calm editorial", "preserve_marker_scope": True},
    }
    recipe = {
        "schema": "dmh.recipe.v1",
        "brief_id": brief["id"],
        "hero": {"layout": "split", "variant": "image", "media_id": "hero-media",
                 "action_ids": ["explore"], "knobs": {}},
        "adjacent": {"layout": "evidence_grid", "variant": "image",
                     "evidence_ids": ["first", "second"], "knobs": {}},
        "theme": {
            "palette": {"canvas": "#FAFAFA", "surface": "#EEEEEE", "ink": "#111111",
                        "muted": "#444444", "accent": "#1D4F47", "accent_ink": "#FFFFFF",
                        "border": "#B0B0B0"},
            "font_pair": "system_sans", "density": "regular",
        },
        "treatments": [],
    }
    return brief, recipe


def image(asset):
    return ('<img src="' + html.escape(asset["path"], quote=True) +
            '" alt="' + html.escape(asset["alt"], quote=True) +
            '" width="' + str(asset["width"]) + '" height="' + str(asset["height"]) + '">')


def entry(brief, index, *, media=True):
    item = brief["evidence"][index]
    by_id = {a["id"]: a for a in brief["assets"]}
    asset = by_id.get(item["asset_id"])
    return (
        "<article><h3>" + html.escape(item["title"]) + "</h3>"
        + "<p>" + html.escape(item["body"]) + "</p>"
        + "<p>" + html.escape(item["label"]) + "</p>"
        + (image(asset) if media and asset is not None else "") + "</article>"
    )


def page(brief, *, order=(0, 1), media=True, evidence_media=True):
    copy = brief["copy"]
    action = brief["actions"][0]
    # Ordinary direct semantic HTML deliberately has no compiler data-role
    # or data-dmh-root marker.  Anchors are the actual owner contract.
    return (
        "<!doctype html><html lang='ko'><head><title>Study</title></head><body><main>"
        "<section id='dmh-hero'><h1>" + html.escape(copy["headline"]) + "</h1><p>"
        + html.escape(copy["lead"]) + "</p><a href='" + action["href"] + "'>"
        + html.escape(action["label"]) + "</a>"
        + (image(brief["assets"][0]) if media else "")
        + "</section><section id='dmh-adjacent'><h2>"
        + html.escape(copy["adjacent_heading"]) + "</h2><p>"
        + html.escape(copy["adjacent_lead"]) + "</p>"
        + "".join(entry(brief, i, media=evidence_media) for i in order)
        + "</section></main></body></html>"
    )


def codes(result):
    return {row["code"] for row in result["hard_errors"]}


class StaticCheckTests(unittest.TestCase):
    def test_plain_semantic_markup_static_pass_unchanged_inputs(self):
        brief, recipe = inputs()
        before_brief, before_recipe = deepcopy(brief), deepcopy(recipe)
        result = static_check(brief, recipe, page(brief))
        self.assertEqual(result["status"], "static_pass_render_unobserved", result)
        self.assertEqual(result["static_status"], "pass")
        self.assertEqual(result["hard_errors"], [])
        self.assertTrue(all(row["pass"] for row in result["declared_contrast"]["pairs"]))
        self.assertEqual(len(result["declared_contrast"]["pairs"]), 5)
        for key in ("rendered", "browser", "native", "device", "asset_files",
                    "scope_original", "actual_composed_contrast", "human_quality"):
            self.assertEqual(result[key], "UNOBSERVED")
        self.assertEqual(brief, before_brief)
        self.assertEqual(recipe, before_recipe)

    def test_compiled_page_is_semantically_checked(self):
        from dmh.compiler import compile_page
        brief, recipe = inputs()
        result = static_check(brief, recipe, compile_page(brief, recipe))
        self.assertEqual(result["static_status"], "pass", result)

    def test_actual_text_required_not_hidden_or_head(self):
        brief, recipe = inputs()
        artifact = page(brief)
        h = html.escape(brief["copy"]["headline"])
        artifact = artifact.replace("<h1>" + h + "</h1>",
                                    "<h1 hidden>" + h + "</h1>")
        result = static_check(brief, recipe, artifact)
        self.assertIn("required_heading", codes(result))
        self.assertEqual(result["static_status"], "fail")
        self.assertEqual(result["human_quality"], "UNOBSERVED")

    def test_actual_local_action_and_no_external_link(self):
        brief, recipe = inputs()
        artifact = page(brief).replace("href='#dmh-adjacent'",
                                      "href='https://example.invalid/'")
        result = static_check(brief, recipe, artifact)
        self.assertIn("local_link", codes(result))
        self.assertIn("action_roster", codes(result))
        artifact = page(brief).replace("샘플 보기</a>", "다른 안내</a>")
        self.assertIn("action_roster", codes(static_check(brief, recipe, artifact)))

    def test_hero_and_adjacent_assets_real_markup(self):
        brief, recipe = inputs()
        result = static_check(brief, recipe, page(brief, media=False))
        self.assertIn("hero_media", codes(result))
        artifact = page(brief).replace('alt="First original sample"', 'alt="Different subject"')
        result = static_check(brief, recipe, artifact)
        self.assertIn("asset_reference", codes(result))
        self.assertIn("adjacent_media", codes(result))
        # Same total roster but assets attached to the wrong records.
        first = image(brief["assets"][1])
        second = image(brief["assets"][2])
        artifact = page(brief).replace(first, "TEMP_IMG_TOKEN").replace(second, first)
        artifact = artifact.replace("TEMP_IMG_TOKEN", second)
        self.assertIn("evidence_record", codes(static_check(brief, recipe, artifact)))

    def test_evidence_group_semantics_and_order(self):
        brief, recipe = inputs()
        result = static_check(brief, recipe, page(brief, order=(1, 0)))
        self.assertIn("evidence_record", codes(result))
        artifact = page(brief).replace("A fictional ceramic swatch.", "A different fact.")
        result = static_check(brief, recipe, artifact)
        self.assertIn("evidence_record", codes(result))
        artifact = page(brief).replace("</main>", entry(brief, 0) + "</main>")
        # The extra article is outside the two declared anchor regions; do
        # not pretend this checker attests arbitrary original/outside bytes.
        self.assertEqual(static_check(brief, recipe, artifact)["scope_original"], "UNOBSERVED")

    def test_invalid_palette_contrast_is_not_reported_as_pass(self):
        brief, recipe = inputs()
        recipe["theme"]["palette"]["ink"] = "#FAFAFA"
        result = static_check(brief, recipe, page(brief))
        self.assertEqual(result["static_status"], "fail")
        self.assertIn("declared_contrast", codes(result))
        self.assertTrue(any(not row["pass"] for row in result["declared_contrast"]["pairs"]))

    def test_region_identity_and_nesting(self):
        brief, recipe = inputs()
        artifact = page(brief).replace("<main>", "<main id='dmh-hero'>")
        result = static_check(brief, recipe, artifact)
        self.assertIn("region_scope", codes(result))
        self.assertEqual(result["scope_original"], "UNOBSERVED")

    def test_text_and_facts_deliberately_omit_optional_evidence_media(self):
        for variant in ("text", "facts"):
            with self.subTest(variant=variant):
                brief, recipe = inputs()
                recipe["adjacent"]["variant"] = variant
                artifact = page(brief, evidence_media=False)
                result = static_check(brief, recipe, artifact)
                self.assertEqual(result["static_status"], "pass", result)
                result = static_check(brief, recipe, page(brief))
                self.assertIn("adjacent_media", codes(result))
                hidden = '<div hidden>' + image(brief["assets"][1]) + '</div>'
                with_hidden = artifact.replace("</section></main>", hidden + "</section></main>")
                result = static_check(brief, recipe, with_hidden)
                self.assertIn("adjacent_media", codes(result))

    def test_whitespace_only_optional_copy_and_labels_have_no_visible_requirement(self):
        brief, recipe = inputs()
        blank = " \n\t "
        brief["copy"]["lead"] = blank
        brief["copy"]["adjacent_lead"] = blank
        brief["evidence"][0]["label"] = blank
        before = deepcopy(brief)
        artifact = page(brief).replace("<p>" + blank + "</p>", "")
        result = static_check(brief, recipe, artifact)
        self.assertEqual(result["static_status"], "pass", result)
        from dmh.compiler import compile_page
        result = static_check(brief, recipe, compile_page(brief, recipe))
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(brief, before)
        # A substantive label or lead must still be visible, not silently
        # discarded under the optional-whitespace rule.
        brief["evidence"][0]["label"] = "필수 표시"
        artifact = page(brief).replace("<p>필수 표시</p>", "")
        self.assertIn("evidence_record", codes(static_check(brief, recipe, artifact)))
        brief["copy"]["lead"] = "중요한 안내"
        artifact = page(brief).replace("<p>중요한 안내</p>", "")
        self.assertIn("required_lead", codes(static_check(brief, recipe, artifact)))

    def test_text_only_and_required_record_preservation(self):
        brief, recipe = inputs()
        brief["assets"] = []
        brief["constraints"]["allow_media"] = False
        for item in brief["evidence"]:
            item["asset_id"] = None
        recipe["hero"].update(layout="axis_stack", variant="text", media_id=None)
        recipe["adjacent"].update(layout="ruled_ledger", variant="text")
        result = static_check(brief, recipe, page(brief, media=False))
        self.assertEqual(result["static_status"], "pass", result)
        result = static_check(brief, recipe, page(brief, order=(0,), media=False))
        self.assertIn("evidence_record", codes(result))
        artifact = page(brief, media=False).replace("</section></main>", entry(brief, 0) + "</section></main>")
        result = static_check(brief, recipe, artifact)
        self.assertIn("duplicate_evidence", codes(result))


class FontStaticCheckTests(unittest.TestCase):
    @staticmethod
    def fonted():
        from dmh.font_pack import PACK_ID
        b, recipe = inputs()
        b["locale"] = "en"
        b["copy"] = {
            "headline": "Look at the surface",
            "lead": "Compare the form and color.",
            "adjacent_heading": "Two independent examples",
            "adjacent_lead": "Illustrative samples only.",
        }
        b["actions"][0]["label"] = "See samples"
        b["constraints"]["font_pack"] = PACK_ID
        recipe["theme"]["font_pair"] = PACK_ID
        return b, recipe

    @staticmethod
    def artifact(b):
        from dmh.font_css import font_style_block
        return page(b).replace("lang='ko'", "lang='en'").replace(
            "</head>", font_style_block() + "</head>")

    def test_fonted_canonical_head_style_and_static_only_evidence(self):
        b, r = self.fonted()
        original = deepcopy((b, r))
        result = static_check(b, r, self.artifact(b))
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(result["font_observation"], {
            "pack_id": "en_fraunces_dm",
            "canonical_style": "match",
            "literal_text_scalars": "measured_codepoints",
            "font_files": "UNOBSERVED",
            "browser_loaded": "UNOBSERVED",
            "browser_glyphs": "UNOBSERVED",
        })
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertEqual((b, r), original)

    def test_fonted_block_identity_count_and_actual_head_location(self):
        from dmh.font_css import font_style_block
        b, r = self.fonted()
        art, block = self.artifact(b), font_style_block()
        for wrong in (
            art.replace(block, ""),
            art.replace(block, block + block),
            art.replace(block, "").replace("</body>", block + "</body>"),
            art.replace(block, "<!--" + block + "-->"),
            art.replace(block, block.replace("<style ", "<STYLE ")),
            art.replace(block, "<!--" + block + "-->"
                        + block.replace("<style ", "<STYLE ")),
            art.replace(block, block.replace('<style ', '<style media="print" ')),
            art.replace(block, block.replace('data-dmh-font-pack=', 'data-other-pack=')),
            art.replace(block, block.replace('font-weight:700;', 'font-weight:600;', 1)),
            art.replace(block, block.replace('fonts/', 'assets/', 1)),
            art.replace(block, block.rstrip("\n")),
            art.replace("</head>", "</head><head></head>"),
        ):
            with self.subTest(wrong=wrong[:100]):
                result = static_check(b, r, wrong)
                self.assertEqual(result["static_status"], "fail")
                self.assertIn("font_declaration", codes(result))
                self.assertEqual(result["font_observation"]["canonical_style"], "mismatch")

    def test_fonted_extra_styles_do_not_receive_font_resource_exemption(self):
        from dmh.font_css import font_face_paths
        b, r = self.fonted()
        art = self.artifact(b)
        snippets = (
            ('<style>@FONT-FACE{font-family:"Extra";src:local("Example");}</style>',
             "font_declaration"),
            ('<style>p{color:\\72 ed}</style>', "font_style_syntax"),
            ('<style>p{background:url("' + font_face_paths()[0] + '")}</style>',
             "style_resource"),
            ('<style>@import "extra.css";</style>', "style_resource"),
        )
        for snippet, code in snippets:
            with self.subTest(code=code):
                result = static_check(b, r, art.replace("</head>", snippet + "</head>"))
                self.assertIn(code, codes(result))
                self.assertEqual(result["static_status"], "fail")
        # Only the new canonical font block is exempt. Existing approved
        # production raster CSS resource semantics remain unchanged.
        safe = art.replace("</head>", '<style>p{background:url("assets/hero.webp")}</style></head>')
        self.assertEqual(static_check(b, r, safe)["static_status"], "pass")

    def test_fonted_actual_text_coverage_is_literal_not_normalized(self):
        b, r = self.fonted()
        art = self.artifact(b)
        for value in ("가", "☃", "\u2003"):
            with self.subTest(value=value):
                actual = art.replace("</section><section id='dmh-adjacent'>",
                    '<span aria-hidden="true">' + value + "</span></section><section id='dmh-adjacent'>")
                self.assertIn("font_text_coverage", codes(static_check(b, r, actual)))
        # A known measured character introduced in present body markup is
        # not a missing glyph. Existing semantic warnings remain separate.
        actual = art.replace("</section><section id='dmh-adjacent'>",
            "<span>é</span></section><section id='dmh-adjacent'>")
        self.assertEqual(static_check(b, r, actual)["static_status"], "pass")

    def test_default_profile_never_gets_font_exemption_or_new_result_keys(self):
        b, r = self.fonted()
        del b["constraints"]["font_pack"]
        r["theme"]["font_pair"] = "system_sans"
        result = static_check(b, r, page(b))
        self.assertEqual(result["static_status"], "pass")
        self.assertNotIn("font_observation", result)
        self.assertIn("style_resource", codes(static_check(b, r, self.artifact(b))))
        existing = page(b).replace("</head>", '<style>p{color:\\72 ed}</style></head>')
        self.assertEqual(static_check(b, r, existing), result)


class KoreanFontStaticCheckTests(unittest.TestCase):
    @staticmethod
    def fonted():
        from dmh.font_pack import KO_PACK_ID
        b, recipe = inputs()
        b["constraints"]["font_pack"] = KO_PACK_ID
        recipe["theme"]["font_pair"] = KO_PACK_ID
        return b, recipe

    @staticmethod
    def artifact(b):
        from dmh.font_css import font_style_block
        from dmh.font_pack import KO_PACK_ID
        return page(b).replace("</head>", font_style_block(KO_PACK_ID) + "</head>")

    def test_korean_font_static_exact_selected_manifest_and_unobserved(self):
        from dmh.font_css import font_style_block
        from dmh.font_pack import KO_PACK_ID
        b, r = self.fonted()
        before = deepcopy((b, r))
        actual = self.artifact(b)
        self.assertIn('format("woff2")', font_style_block(KO_PACK_ID))
        self.assertIn("font-weight:400 1000;", font_style_block(KO_PACK_ID))
        self.assertIn("fonts/wanted/WantedSansVariable.woff2", actual)
        result = static_check(b, r, actual)
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(result["font_observation"], {
            "pack_id": KO_PACK_ID,
            "canonical_style": "match",
            "literal_text_scalars": "measured_codepoints",
            "font_files": "UNOBSERVED",
            "browser_loaded": "UNOBSERVED",
            "browser_glyphs": "UNOBSERVED",
        })
        self.assertEqual((b, r), before)
        self.assertEqual(result["rendered"], "UNOBSERVED")

    def test_korean_cross_pack_wrong_locale_and_invalid_marker_refused(self):
        from dmh.font_css import font_style_block
        from dmh.font_pack import PACK_ID, KO_PACK_ID
        b, r = self.fonted()
        art = self.artifact(b)
        ko, en = font_style_block(KO_PACK_ID), font_style_block(PACK_ID)
        for wrong in (art.replace(ko, en),
                      art.replace(ko, ko + en),
                      art.replace(ko, en.replace(PACK_ID, KO_PACK_ID)),
                      art.replace(ko, ko.replace("400 1000", "400 700")),
                      art.replace(ko, ko.replace("woff2", "truetype")),
                      art.replace(ko, "<!--" + ko + "-->" + ko.replace("<style ", "<STYLE "))):
            self.assertIn("font_declaration", codes(static_check(b, r, wrong)))
        for pack, locale in ((KO_PACK_ID, "en"), (PACK_ID, "ko"), ("unknown_pack", "ko")):
            bad = deepcopy(b)
            bad["constraints"]["font_pack"] = pack
            bad["locale"] = locale
            self.assertIn("contract_invalid", codes(static_check(bad, r, art)))

    def test_korean_extra_font_rule_and_literal_jamo_refused(self):
        from dmh.font_css import font_face_paths
        from dmh.font_pack import KO_PACK_ID
        b, r = self.fonted()
        art = self.artifact(b)
        for snippet, code in (
            ('<style>@font-face{font-family:"Other";src:local("Example");}</style>',
             "font_declaration"),
            ('<style>p{background:url("' + font_face_paths(KO_PACK_ID)[0] + '")}</style>',
             "style_resource"),
            ('<style>p{color:\\72 ed}</style>', "font_style_syntax"),
        ):
            result = static_check(b, r, art.replace("</head>", snippet + "</head>"))
            self.assertIn(code, codes(result))
        marker = "</section><section id='dmh-adjacent'>"
        # The selected Korean manifest covers precomposed Hangul; the
        # corresponding decomposed Jamo is deliberately not normalized.
        valid = art.replace(marker, "<span>가</span>" + marker)
        self.assertEqual(static_check(b, r, valid)["static_status"], "pass")
        actual = art.replace(marker, "<span>\u1100\u1161</span>" + marker)
        result = static_check(b, r, actual)
        self.assertEqual(result["static_status"], "fail")
        self.assertIn("font_text_coverage", codes(result))
        self.assertEqual(result["font_observation"]["literal_text_scalars"], "known_missing")


if __name__ == "__main__":
    unittest.main()

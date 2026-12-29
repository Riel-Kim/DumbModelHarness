"""Static compiler unit tests; no browser or external asset execution."""
from __future__ import annotations

import copy
import hashlib
from html.parser import HTMLParser
import unittest

from dmh.compiler import compile_fragment, compile_page
from dmh.contract import ContractError


class _Markup(HTMLParser):
    def __init__(self, text: str):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def role(self, name):
        return [(tag, a) for tag, a in self.tags if a.get("data-role") == name]

    def named(self, tag):
        return [a for t, a in self.tags if t == tag]


def _asset(i: str, width: int = 840, height: int = 600) -> dict:
    return {
        "id": i, "path": f"assets/{i}.webp",
        "alt": f"Original illustrative paper form {i}",
        "license": "Original fictional test fixture",
        "width": width, "height": height, "focal_x": .35, "focal_y": .66,
    }


def _brief(*, media: bool = False, locale: str = "en") -> dict:
    assets = [_asset("cover", 1000, 700)] if media else []
    evidence = []
    for index, (title, label, body) in enumerate((
        ("Quiet study", "20 minutes", "Read a short passage independently."),
        ("Paired exchange", "35 minutes", "Discuss an idea with a partner."),
        ("Guided reflection", "45 minutes", "Write a brief response to the text."),
    )):
        aid = f"piece-{index + 1}"
        if media:
            assets.append(_asset(aid))
        evidence.append({
            "id": f"item-{index + 1}", "title": title, "label": label, "body": body,
            "asset_id": aid if media else None,
        })
    return {
        "schema": "dmh.brief.v1", "id": "compiler-fixture", "locale": locale,
        "goal": "Describe a fictional set of choices honestly.",
        "subject": "Independent design fixture", "audience": "Curious readers",
        "copy": {
            "headline": 'Room for "small" ideas < and > new paths & forms.',
            "lead": "An original illustrative guide, without a real sign-up.",
            "adjacent_heading": "Choose a way to begin",
            "adjacent_lead": "These are supplied example formats.",
        },
        "actions": [
            {"id": "compare", "label": "Compare & read", "href": "#dmh-adjacent"},
            {"id": "return", "label": "Return to the opening", "href": "#dmh-hero"},
        ],
        "assets": assets, "evidence": evidence,
        "constraints": {
            "allow_media": media, "tone": "Quiet editorial",
            "preserve_marker_scope": True,
        },
    }


def _recipe(brief: dict, *, hero_layout: str = "axis_stack",
            hero_variant: str = "text", adjacent_layout: str = "ruled_ledger",
            adjacent_variant: str = "text") -> dict:
    return {
        "schema": "dmh.recipe.v1", "brief_id": brief["id"],
        "hero": {
            "layout": hero_layout, "variant": hero_variant,
            "media_id": "cover" if hero_variant == "image" else None,
            "action_ids": [a["id"] for a in brief["actions"]],
            "knobs": {},
        },
        "adjacent": {
            "layout": adjacent_layout, "variant": adjacent_variant,
            "evidence_ids": [e["id"] for e in brief["evidence"]],
            "knobs": {},
        },
        "theme": {
            "palette": {
                "canvas": "#f5f1e8", "surface": "#fffdf7", "ink": "#17211d",
                "muted": "#4a5750", "accent": "#264f40",
                "accent_ink": "#ffffff", "border": "#aab2a9",
            },
            "font_pair": "system_editorial", "density": "regular",
        },
        "treatments": [],
    }


def _without_standalone_canvas_style(html, brief, recipe):
    # Reverse only the new, exact shell attribute for historical byte pins.
    legacy = f'<html lang="{brief["locale"]}">'
    surface = recipe["theme"]["palette"]["surface"].lower()
    expected = f'<html lang="{brief["locale"]}" style="background-color:{surface}">'
    if html.count(expected) != 1:
        raise AssertionError("expected one exact standalone surface canvas tag")
    return html.replace(expected, legacy, 1)


# Exact marker-only insertion: reverse only this block for historical byte
# pins and comparisons with the intentionally unchanged standalone output.
_MARKER_DEFAULTS_INSERTION = """
[data-dmh-root] h1, [data-dmh-root] h2 { color:var(--dmh-ink); }
[data-dmh-root] .dmh-hero-media img,
[data-dmh-root] .dmh-evidence-media img,
[data-dmh-root] article.dmh-evidence { margin-block-end:0; }
"""


# The exact reviewed split-decision addition, independent of compiler constants.
_PANORAMA_SPLIT_TITLE_INSERTION = """
[data-dmh-root] .dmh-panorama-split-decision .dmh-panorama-intro > .dmh-claim { align-self:start; }
"""


def _without_panorama_split_title(html):
    close = "</style>\n<main data-dmh-root"
    tail = _PANORAMA_SPLIT_TITLE_INSERTION + close
    if html.count(_PANORAMA_SPLIT_TITLE_INSERTION) != 1 or html.count(tail) != 1:
        raise AssertionError("expected one exact split-decision title style suffix")
    return html.replace(tail, close, 1)


def _without_marker_defaults(fragment):
    suffix = "\n</style>\n"
    if _PANORAMA_SPLIT_TITLE_INSERTION in fragment:
        # Preserve the title correction when comparing marker and page output.
        # Validate the exact suffix, not arbitrary intervening CSS.
        _without_panorama_split_title(fragment)
        suffix = "\n" + _PANORAMA_SPLIT_TITLE_INSERTION + "</style>\n"
    tail = _MARKER_DEFAULTS_INSERTION + suffix
    if fragment.count(tail) != 1:
        raise AssertionError("expected exactly one scoped marker-only defaults block")
    return fragment.replace(tail, suffix, 1)


class CompilerTests(unittest.TestCase):
    def test_standalone_canvas_matches_surface_apart_from_marker_defaults(self):
        for dark in (False, True):
            with self.subTest(dark=dark):
                brief = _brief()
                recipe = _recipe(brief)
                if dark:
                    recipe["theme"]["palette"] = {
                        "canvas": "#151a23", "surface": "#1C222D",
                        "ink": "#f4ebdd", "muted": "#c1b9af",
                        "accent": "#e6af79", "accent_ink": "#171b22",
                        "border": "#586173",
                    }
                before = copy.deepcopy((brief, recipe))
                page, fragment = compile_page(brief, recipe), compile_fragment(brief, recipe)
                legacy = (
                    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width, initial-scale=1">'
                    '<title>Independent design fixture</title></head><body style="margin:0">\n'
                    + _without_marker_defaults(fragment) + "\n</body></html>\n"
                )
                self.assertEqual(_without_standalone_canvas_style(page, brief, recipe), legacy)
                self.assertEqual((brief, recipe), before)
                self.assertNotIn("<html", fragment)
                self.assertNotIn("<body", fragment)
                self.assertNotIn(_MARKER_DEFAULTS_INSERTION, page)

    def test_marker_fragment_declares_only_scoped_owned_defaults(self):
        from dmh.checks import static_check
        from dmh.project import END_MARKER, START_MARKER, stage_project

        brief = _brief(media=True)
        for hero in ("split", "intro_panorama"):
            with self.subTest(hero=hero):
                brief["assets"][0]["width"] = 1680
                recipe = _recipe(brief, hero_layout=hero, hero_variant="image",
                                 adjacent_layout="split", adjacent_variant="image")
                page, fragment = compile_page(brief, recipe), compile_fragment(brief, recipe)
                standalone_region = page.split('<body style="margin:0">\n', 1)[1]
                self.assertEqual(standalone_region, _without_marker_defaults(fragment) + "\n</body></html>\n")
                self.assertNotIn(_MARKER_DEFAULTS_INSERTION, page)
                self.assertEqual(fragment.count(_MARKER_DEFAULTS_INSERTION), 1)
                self.assertNotIn("!important", _MARKER_DEFAULTS_INSERTION)
                prefix = b"<!doctype html><html><head><style>h1,h2{color:#302b24}article{margin:0 0 20px}img{margin-block-end:12px}</style></head><body>" + START_MARKER
                suffix = END_MARKER + b"<footer><article>Outside host.</article></footer></body></html>"
                source = prefix + b"<p>Old region</p>" + suffix
                staged = stage_project(source, expected_source_sha256=hashlib.sha256(source).hexdigest(),
                                       brief=brief, recipe=recipe)
                self.assertEqual(staged.candidate, prefix + fragment.encode("utf-8") + suffix)
                self.assertEqual(staged.receipt.fragment_static_status, "pass")
                self.assertEqual(staged.receipt.integrated_semantics, "UNOBSERVED")
                self.assertEqual(staged.receipt.rendered, "UNOBSERVED")
                self.assertEqual(static_check(brief, recipe, page)["static_status"], "pass")

    def test_standalone_canvas_applies_to_existing_mixed_and_font_gallery_profiles(self):
        from test_mixed_checks import inputs
        from test_intro_gallery_rail_compiler import gallery_rail_fixture

        for brief, recipe in (inputs(), gallery_rail_fixture()[:2]):
            with self.subTest(layout=recipe["adjacent"]["layout"], variant=recipe["adjacent"]["variant"]):
                page = compile_page(brief, recipe)
                _without_standalone_canvas_style(page, brief, recipe)
                self.assertEqual(_Markup(page).named("body"), [{"style": "margin:0"}])
                with self.assertRaisesRegex(ContractError, "standalone"):
                    compile_fragment(brief, recipe)

    def test_axis_ledger_deterministic_and_immutable(self):
        brief = _brief()
        recipe = _recipe(brief)
        before = copy.deepcopy((brief, recipe))
        rendered = compile_page(brief, recipe)
        self.assertEqual(rendered, compile_page(brief, recipe))
        self.assertEqual(before, (brief, recipe))
        self.assertTrue(rendered.startswith("<!doctype html>"))
        self.assertTrue(rendered.endswith("</html>\n"))
        self.assertIn("dmh-hero-axis-stack", rendered)
        self.assertIn('class="dmh-ledger"', rendered)
        self.assertIn("--dmh-axis-width:60%;", rendered)
        self.assertIn("--dmh-stage-height:78vh;", rendered)
        self.assertIn("--dmh-row-pad:24px;", rendered)
        self.assertIn("&quot;small&quot; ideas &lt; and &gt; new paths &amp; forms.", rendered)
        self.assertIn("Compare &amp; read", rendered)
        markup = _Markup(rendered)
        self.assertEqual([tag for tag, _ in markup.role("headline")], ["h1"])
        self.assertEqual([a["id"] for _, a in markup.role("hero")], ["dmh-hero"])
        self.assertEqual([a["id"] for _, a in markup.role("adjacent")], ["dmh-adjacent"])
        self.assertEqual(
            [a["data-evidence-id"] for _, a in markup.role("evidence")],
            [e["id"] for e in brief["evidence"]],
        )
        self.assertEqual(
            [(a["data-action-id"], a["href"]) for _, a in markup.role("action")],
            [(a["id"], a["href"]) for a in brief["actions"]],
        )
        self.assertEqual(markup.named("img"), [])
        self.assertEqual(markup.named("script"), [])

    def test_axis_and_ledger_knobs_apply_actual_css_tokens(self):
        brief = _brief()
        recipe = _recipe(brief)
        recipe["hero"]["knobs"] = {
            "text_width": .43, "stage_height": .66, "content_align": "start"
        }
        recipe["adjacent"]["knobs"] = {"label_weight": .41, "row_pad_px": 32}
        recipe["theme"]["density"] = "calm"
        recipe["treatments"] = [
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "quiet_seam", "target": "adjacent", "knobs": {}},
        ]
        html = compile_page(brief, recipe)
        for value in ("--dmh-axis-width:43%;", "--dmh-stage-height:66vh;",
                      "--dmh-ledger-label-fr:0.41fr;", "--dmh-row-pad:32px;",
                      "dmh-align-start dmh-t-editorial-type",
                      "dmh-adjacent-ruled-ledger dmh-variant-text dmh-t-quiet-seam"):
            self.assertIn(value, html)
        root = _Markup(html).named("main")[0]
        self.assertIn("dmh-density-calm", root["class"])
        self.assertIn("dmh-font-system-editorial", root["class"])

    def test_media_split_weighted_grid_real_assets_and_order(self):
        brief = _brief(media=True)
        recipe = _recipe(brief, hero_layout="split", hero_variant="image",
                         adjacent_layout="evidence_grid", adjacent_variant="image")
        recipe["hero"]["knobs"] = {
            "lead_weight": .44, "gap_w": .06, "media_aspect": 1.7,
            "content_align": "center",
        }
        recipe["adjacent"]["knobs"] = {"columns": 2, "gap_px": 24, "feature_weight": 1.6}
        recipe["treatments"] = [
            {"id": "subject_slot", "target": "hero", "knobs": {}},
            {"id": "subject_slot", "target": "adjacent", "knobs": {}},
        ]
        html = compile_page(brief, recipe)
        tags = _Markup(html)
        self.assertIn('class="dmh-evidence-grid dmh-grid-featured"', html)
        self.assertIn('class="dmh-grid-siblings"', html)
        self.assertIn("dmh-evidence-featured", html)
        self.assertIn("--dmh-feature-fr:1.6fr;", html)
        self.assertIn("--dmh-grid-gap:24px;", html)
        self.assertIn("--dmh-hero-lead-fr:0.44fr;", html)
        self.assertIn("--dmh-hero-other-fr:0.56fr;", html)
        self.assertIn("--dmh-media-ratio:1.7;", html)
        self.assertIn("dmh-align-center dmh-t-subject-slot", html)
        self.assertEqual(len(tags.role("hero-media")), 1)
        actual_images = [a for _, a in tags.role("image")]
        self.assertEqual([a["data-asset-id"] for a in actual_images], [
            "cover", "piece-1", "piece-2", "piece-3"
        ])
        for actual, expected in zip(actual_images, brief["assets"], strict=True):
            self.assertEqual(actual["src"], expected["path"])
            self.assertEqual(actual["alt"], expected["alt"])
            self.assertEqual(actual["width"], str(expected["width"]))
            self.assertEqual(actual["height"], str(expected["height"]))
            self.assertEqual(actual["style"], "object-position:35% 66%;")
        self.assertEqual(
            [a["data-evidence-id"] for _, a in tags.role("evidence")],
            ["item-1", "item-2", "item-3"],
        )
        self.assertFalse(tags.named("script"))
        self.assertNotIn("https://", html)
        self.assertNotIn("url(", html)

    def test_every_supported_combo_has_expected_record_and_asset_semantics(self):
        brief = _brief(media=True)
        for hero_layout in ("axis_stack", "split"):
            for hero_variant in ("text", "image", "facts"):
                for adjacent_layout, variants in (
                    ("ruled_ledger", ("text", "facts")),
                    ("evidence_grid", ("text", "image", "facts")),
                    ("split", ("text", "image", "facts")),
                ):
                    for adjacent_variant in variants:
                        with self.subTest(hero_layout=hero_layout, hero_variant=hero_variant,
                                          adjacent_layout=adjacent_layout,
                                          adjacent_variant=adjacent_variant):
                            recipe = _recipe(brief, hero_layout=hero_layout,
                                             hero_variant=hero_variant,
                                             adjacent_layout=adjacent_layout,
                                             adjacent_variant=adjacent_variant)
                            html = compile_page(brief, recipe)
                            markup = _Markup(html)
                            self.assertEqual(len(markup.role("headline")), 1)
                            self.assertEqual(len(markup.role("adjacent-heading")), 1)
                            self.assertEqual(len(markup.role("lead")), 1)
                            self.assertEqual(len(markup.role("adjacent-lead")), 1)
                            self.assertEqual(len(markup.role("evidence")), 3)
                            self.assertEqual(len(markup.role("action")), 2)
                            expected_assets = (
                                (["cover"] if hero_variant == "image" else [])
                                + (["piece-1", "piece-2", "piece-3"]
                                   if adjacent_variant == "image" else [])
                            )
                            self.assertEqual(
                                [a["data-asset-id"] for _, a in markup.role("image")],
                                expected_assets,
                            )
                            self.assertEqual(len(markup.role("fact-excerpt")),
                                             int(hero_variant == "facts"))

    def test_fact_excerpt_is_real_supplied_data_not_duplicate_record_id(self):
        brief = _brief()
        recipe = _recipe(brief, hero_layout="split", hero_variant="facts",
                         adjacent_layout="ruled_ledger", adjacent_variant="facts")
        html = compile_page(brief, recipe)
        tags = _Markup(html)
        self.assertEqual(len(tags.role("fact-excerpt")), 1)
        self.assertEqual(len(tags.role("fact-title")), 1)
        self.assertEqual(len(tags.named("h2")), 1)
        self.assertEqual(html.count("Quiet study"), 2)
        self.assertEqual(html.count("20 minutes"), 2)
        self.assertEqual(html.count("Read a short passage independently."), 2)
        self.assertEqual(html.count('data-evidence-id="item-1"'), 1)
        self.assertEqual(len(tags.role("evidence")), 3)
        self.assertEqual(len(tags.role("action")), 2)
        self.assertEqual(tags.named("button"), [])

    def test_split_text_reads_heading_then_lead_then_actions(self):
        brief = _brief()
        recipe = _recipe(brief, hero_layout="split", hero_variant="text")
        html = compile_page(brief, recipe)
        self.assertLess(html.index('data-role="headline"'), html.index('data-role="lead"'))
        self.assertLess(html.index('data-role="lead"'), html.index('data-role="action"'))
        self.assertEqual(html.count('data-role="lead"'), 1)
        self.assertEqual(len(_Markup(html).role("image")), 0)

    def test_adjacent_text_split_without_evidence_does_not_invent_records(self):
        brief = _brief()
        brief["evidence"] = []
        recipe = _recipe(brief, adjacent_layout="split", adjacent_variant="text")
        html = compile_page(brief, recipe)
        markup = _Markup(html)
        self.assertEqual(len(markup.role("adjacent-heading")), 1)
        self.assertEqual(len(markup.role("adjacent-lead")), 1)
        self.assertEqual(markup.role("evidence"), [])
        self.assertIn(brief["copy"]["adjacent_lead"], html)
        self.assertNotIn('class="dmh-evidence-stream"', html)

    def test_single_grid_item_uses_available_width_without_empty_feature_group(self):
        brief = _brief()
        brief["evidence"] = brief["evidence"][:1]
        recipe = _recipe(brief, adjacent_layout="evidence_grid")
        recipe["adjacent"]["knobs"] = {"columns": 3, "feature_weight": 1.7}
        html = compile_page(brief, recipe)
        self.assertIn("--dmh-grid-columns:1;", html)
        self.assertIn('class="dmh-evidence-grid dmh-grid-single"', html)
        self.assertNotIn('class="dmh-grid-siblings"', html)
        self.assertEqual(len(_Markup(html).role("evidence")), 1)

    def test_localized_long_copy_is_not_truncated_or_replaced(self):
        brief = _brief(locale="ko")
        headline = "작은 기록과 나눔을 오래 이어 가는 사람들을 위한 새로운 모임의 방식"
        lead = "서로의 생각을 천천히 읽고 이야기할 수 있도록 필요한 순서를 안내합니다. " * 3
        brief["subject"] = "기록 모임 안내"
        brief["copy"]["headline"] = headline
        brief["copy"]["lead"] = lead.strip()
        brief["actions"][0]["label"] = "모임 방식 둘러보기"
        recipe = _recipe(brief)
        html = compile_page(brief, recipe)
        self.assertIn('<html lang="ko" style="background-color:#fffdf7">', html)
        self.assertIn('data-dmh-root lang="ko"', html)
        self.assertIn(headline, html)
        self.assertIn(lead.strip(), html)
        self.assertIn("모임 방식 둘러보기", html)
        self.assertIn("overflow-wrap:anywhere", html)
        self.assertIn('word-break:keep-all;', html)
        self.assertIn('text-wrap:balance;', html)
        self.assertIn('text-wrap:pretty;', html)
        self.assertEqual(len(_Markup(html).role("action")), 2)
        # This asserts static retention, not actual browser layout.

    def test_long_unbroken_korean_stays_exact_with_emergency_wrap(self):
        brief = _brief(locale="ko")
        headline = "이어읽는작은기록" * 15
        lead = "서로의생각을읽고나누는시간" * 24
        brief["copy"]["headline"] = headline
        brief["copy"]["lead"] = lead
        recipe = _recipe(brief)
        html = compile_page(brief, recipe)
        self.assertIn(headline, html)
        self.assertIn(lead, html)
        self.assertIn('word-break:keep-all;', html)
        self.assertIn('overflow-wrap:anywhere;', html)
        self.assertEqual(len(_Markup(html).role("headline")), 1)
        # Actual line boxes and overflow are the separate browser gate.

    def test_fragment_is_scoped_region_without_standalone_shell(self):
        brief = _brief()
        recipe = _recipe(brief)
        html = compile_fragment(brief, recipe)
        self.assertTrue(html.startswith("<style>"))
        self.assertNotIn("<body", html)
        self.assertNotIn("<html", html)
        self.assertNotIn("<!doctype", html)
        tags = _Markup(html)
        self.assertEqual(len(tags.named("main")), 1)
        self.assertIn("data-dmh-root", tags.named("main")[0])
        self.assertEqual(len(tags.role("hero")), 1)
        self.assertEqual(len(tags.role("adjacent")), 1)

    def test_invalid_asset_or_scope_is_not_compiled(self):
        brief = _brief()
        recipe = _recipe(brief)
        bad = copy.deepcopy(recipe)
        bad["hero"]["variant"] = "image"
        bad["hero"]["media_id"] = "missing"
        with self.assertRaises(ContractError):
            compile_page(brief, bad)
        bad_brief = copy.deepcopy(brief)
        bad_brief["actions"][0]["href"] = "https://example.invalid/"
        with self.assertRaises(ContractError):
            compile_page(bad_brief, recipe)
        bad_brief = copy.deepcopy(brief)
        bad_brief["constraints"]["preserve_marker_scope"] = False
        with self.assertRaises(ContractError):
            compile_page(bad_brief, recipe)



class PanoramaCompilerTests(unittest.TestCase):
    """Additive G3 static contract and preserved M1 canonical bytes."""

    @staticmethod
    def _panorama_brief(locale="en"):
        brief = _brief(media=True, locale=locale)
        brief["assets"][0]["width"] = 1838
        brief["assets"][0]["height"] = 856
        if locale == "ko":
            brief["subject"] = "바람결 기록"
            brief["copy"]["headline"] = "파도가 남긴 무늬를 따라"
            brief["copy"]["lead"] = "물결과 갈대에서 출발한 독립적인 그림 연구입니다."
            brief["actions"][0]["label"] = "기록 살펴보기"
        return brief

    @staticmethod
    def _panorama_recipe(brief):
        return _recipe(brief, hero_layout="intro_panorama", hero_variant="image",
                       adjacent_layout="split", adjacent_variant="image")

    def test_panorama_split_title_only_exact_preimage_across_modes_and_scopes(self):
        # Full page and marker-region pins from the immediately preceding
        # compiler. Only split-decision output may add the reviewed rule.
        self.assertEqual(len(_PANORAMA_SPLIT_TITLE_INSERTION.encode("utf-8")), 101)
        for locale, mode, page_digest, fragment_digest in (
            ("en", "center", "b40588144fd981b62fe8170ba36678817bf431e2864f7abebfd7d6004b6e1d89",
             "6b062cdc3537766e0e01d593c875af6a9ea3132e48213e3b82eebc4e485c269e"),
            ("en", "split_decision", "e99cb0726ed096c8611fa5e49dd53ab18ec15232667afb7f064a17e79471dc66",
             "1b745d0cb670474ddb6a08b704a50b7dccabd17432901d0ae10ed1bb7d021647"),
            ("ko", "center", "3cc0548daa82adfd2a951929733cc8354f1bd8be81eca1a33d9cc1702cd87d65",
             "520c180ad6609dbc599e2bf1f2a9ebec48f3491e4110d2496b89cee7583dc4fe"),
            ("ko", "split_decision", "997690a9848f204f274f8549fedf9fda47fc41d96ba39f006fb5dfd05606261a",
             "e0487c0f274de424c256f7a72e49bd13cc6a83f400af5f40cb3510b14478eb37"),
        ):
            with self.subTest(locale=locale, mode=mode):
                b = self._panorama_brief(locale)
                r = self._panorama_recipe(b)
                r["hero"]["knobs"] = {"intro_mode": mode}
                before = copy.deepcopy((b, r))
                page, fragment = compile_page(b, r), compile_fragment(b, r)
                region = page.split('<body style="margin:0">\n', 1)[1]
                self.assertEqual(region, _without_marker_defaults(fragment) + "\n</body></html>\n")
                self.assertEqual((b, r), before)
                if mode == "split_decision":
                    page = _without_panorama_split_title(page)
                    fragment = _without_panorama_split_title(fragment)
                else:
                    self.assertNotIn(_PANORAMA_SPLIT_TITLE_INSERTION, page)
                    self.assertNotIn(_PANORAMA_SPLIT_TITLE_INSERTION, fragment)
                self.assertEqual(hashlib.sha256(page.encode("utf-8")).hexdigest(), page_digest)
                self.assertEqual(hashlib.sha256(fragment.encode("utf-8")).hexdigest(), fragment_digest)

    def test_panorama_split_real_intro_before_full_image_and_exact_roles(self):
        brief = self._panorama_brief()
        recipe = self._panorama_recipe(brief)
        before = copy.deepcopy((brief, recipe))
        html = compile_page(brief, recipe)
        self.assertEqual((brief, recipe), before)
        self.assertEqual(html, compile_page(brief, recipe))
        self.assertIn("dmh-hero-intro-panorama dmh-variant-image dmh-panorama-split-decision", html)
        self.assertIn("--dmh-panorama-wrap:90%;", html)
        self.assertIn("--dmh-panorama-gap:36px;", html)
        self.assertLess(html.index('data-role="headline"'), html.index('data-role="lead"'))
        self.assertLess(html.index('data-role="lead"'), html.index('data-role="action"'))
        self.assertLess(html.index('data-role="action"'), html.index('data-role="hero-media"'))
        self.assertLess(html.index('data-role="hero-media"'), html.index('data-role="adjacent"'))
        tags = _Markup(html)
        self.assertEqual(len(tags.role("intro-band")), 1)
        self.assertEqual(len(tags.role("headline")), 1)
        self.assertEqual(len(tags.role("lead")), 1)
        self.assertEqual(len(tags.role("hero-media")), 1)
        self.assertEqual(len(tags.role("action")), 2)
        self.assertEqual([a["data-action-id"] for _, a in tags.role("action")],
                         [a["id"] for a in brief["actions"]])
        self.assertEqual([a["href"] for _, a in tags.role("action")],
                         [a["href"] for a in brief["actions"]])
        self.assertEqual([a["data-evidence-id"] for _, a in tags.role("evidence")],
                         [e["id"] for e in brief["evidence"]])
        imgs = [a for _, a in tags.role("image")]
        self.assertEqual([a["data-asset-id"] for a in imgs],
                         ["cover", "piece-1", "piece-2", "piece-3"])
        cover = imgs[0]
        self.assertEqual(cover["width"], "1838")
        self.assertEqual(cover["height"], "856")
        self.assertEqual(cover["src"], brief["assets"][0]["path"])
        self.assertEqual(cover["alt"], brief["assets"][0]["alt"])
        self.assertIn("object-fit:contain;", html)
        self.assertEqual(len(tags.named("h1")), 1)
        self.assertEqual(len(tags.named("h2")), 1)
        self.assertEqual(tags.named("script"), [])
        self.assertNotIn("https://", html)

    def test_panorama_default_knobs_equal_explicit(self):
        brief = self._panorama_brief()
        recipe = self._panorama_recipe(brief)
        explicit = copy.deepcopy(recipe)
        explicit["hero"]["knobs"] = {
            "intro_mode": "split_decision", "wrap_width": .90, "intro_gap_px": 36,
        }
        self.assertEqual(compile_page(brief, recipe), compile_page(brief, explicit))

    def test_panorama_center_own_knobs_korean_and_no_decision_duplicate(self):
        brief = self._panorama_brief("ko")
        recipe = self._panorama_recipe(brief)
        recipe["hero"]["knobs"] = {
            "intro_mode": "center", "wrap_width": .87, "intro_gap_px": 32,
        }
        recipe["treatments"] = [
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "subject_slot", "target": "hero", "knobs": {}},
        ]
        recipe["adjacent"]["layout"] = "evidence_grid"
        recipe["adjacent"]["knobs"] = {"columns": 2, "gap_px": 20, "feature_weight": 1}
        html = compile_page(brief, recipe)
        self.assertIn('data-dmh-root lang="ko"', html)
        self.assertIn("파도가 남긴 무늬를 따라", html)
        self.assertIn("기록 살펴보기", html)
        self.assertIn("dmh-panorama-center dmh-t-editorial-type dmh-t-subject-slot", html)
        self.assertNotIn('<div class="dmh-panorama-decision">', html)
        self.assertIn("--dmh-panorama-wrap:87%;", html)
        self.assertIn("--dmh-panorama-gap:32px;", html)
        self.assertIn("word-break:keep-all;", html)
        self.assertEqual(html.count('data-role="lead"'), 1)
        self.assertEqual(len(_Markup(html).role("evidence")), 3)
        self.assertEqual(len(_Markup(html).role("image")), 4)
        # Same factual copy and asset roles, distinct intro geometry.
        split = copy.deepcopy(recipe)
        split["hero"]["knobs"]["intro_mode"] = "split_decision"
        split_html = compile_page(brief, split)
        self.assertIn('<div class="dmh-panorama-decision">', split_html)
        self.assertNotEqual(html, split_html)

    def test_center_without_optional_lead_does_not_make_empty_decision(self):
        brief = self._panorama_brief()
        brief["copy"]["lead"] = "   "
        recipe = self._panorama_recipe(brief)
        recipe["hero"]["knobs"] = {"intro_mode": "center"}
        html = compile_page(brief, recipe)
        self.assertEqual(_Markup(html).role("lead"), [])
        self.assertEqual(len(_Markup(html).role("action")), len(brief["actions"]))
        self.assertNotIn('<div class="dmh-panorama-decision">', html)

    def test_panorama_wide_aspect_bounds(self):
        for width, height in ((1650, 1000), (2800, 1000)):
            with self.subTest(width=width):
                brief = self._panorama_brief()
                brief["assets"][0].update(width=width, height=height)
                html = compile_page(brief, self._panorama_recipe(brief))
                img = _Markup(html).role("image")[0][1]
                self.assertEqual(img["width"], str(width))
                self.assertEqual(img["height"], str(height))
        for width, height in ((1649, 1000), (2801, 1000), (1000, 1000)):
            with self.subTest(width=width):
                brief = self._panorama_brief()
                brief["assets"][0].update(width=width, height=height)
                with self.assertRaises(ContractError):
                    compile_page(brief, self._panorama_recipe(brief))

    def test_panorama_refuses_incompatible_variant_asset_and_intro(self):
        for variant in ("text", "facts"):
            with self.subTest(variant=variant):
                brief = self._panorama_brief()
                recipe = self._panorama_recipe(brief)
                recipe["hero"]["variant"] = variant
                recipe["hero"]["media_id"] = None
                with self.assertRaises(ContractError):
                    compile_page(brief, recipe)
        brief = self._panorama_brief()
        recipe = self._panorama_recipe(brief)
        recipe["hero"]["media_id"] = "not-a-declared-asset"
        with self.assertRaises(ContractError):
            compile_page(brief, recipe)
        brief = self._panorama_brief()
        brief["constraints"]["allow_media"] = False
        with self.assertRaises(ContractError):
            compile_page(brief, self._panorama_recipe(brief))
        brief = self._panorama_brief()
        brief["assets"][0]["alt"] = " \t "
        with self.assertRaises(ContractError):
            compile_page(brief, self._panorama_recipe(brief))
        brief = self._panorama_brief()
        brief["copy"]["lead"] = "  \t  "
        with self.assertRaises(ContractError):
            compile_page(brief, self._panorama_recipe(brief))

    def test_panorama_refuses_unsupported_or_out_of_range_knobs(self):
        for knobs in (
            {"intro_mode": "sideways"},
            {"wrap_width": .83}, {"wrap_width": .95},
            {"wrap_width": float("inf")}, {"wrap_width": True},
            {"intro_gap_px": 23}, {"intro_gap_px": 65}, {"intro_gap_px": 36.5},
            {"title_weight": .56}, {"media_aspect": 2.1},
        ):
            with self.subTest(knobs=knobs):
                brief = self._panorama_brief()
                recipe = self._panorama_recipe(brief)
                recipe["hero"]["knobs"] = knobs
                with self.assertRaises(ContractError):
                    compile_page(brief, recipe)
        for treatment in ("ink_outline", "quiet_seam"):
            with self.subTest(treatment=treatment):
                brief = self._panorama_brief()
                recipe = self._panorama_recipe(brief)
                recipe["treatments"] = [{"id": treatment, "target": "hero", "knobs": {}}]
                with self.assertRaises(ContractError):
                    compile_page(brief, recipe)

    def test_m1_canonical_html_bytes_not_changed_by_additive_stylesheet(self):
        # Exact results from prior compiler R2 with these same fixtures.
        # Keep G3-only CSS conditional so existing canonical output custody
        # and existing page check regeneration do not silently change.
        text_brief = _brief()
        text_recipe = _recipe(text_brief)
        media_brief = _brief(media=True)
        media_recipe = _recipe(media_brief, hero_layout="split", hero_variant="image",
                               adjacent_layout="evidence_grid", adjacent_variant="image")
        media_recipe["hero"]["knobs"] = {
            "lead_weight": .44, "gap_w": .06, "media_aspect": 1.7,
            "content_align": "center",
        }
        media_recipe["adjacent"]["knobs"] = {
            "columns": 2, "gap_px": 24, "feature_weight": 1.6,
        }
        for brief, recipe, digest in (
            (text_brief, text_recipe,
             "7eba125aee9e0afd18d4351fe09d55ab367a70322c4cc6053594e90f3530dd7d"),
            (media_brief, media_recipe,
             "b4d8b141c6c65f51b5630f246208bddb660d8fea4b51533915ec9858af5ed93b"),
        ):
            html = compile_page(brief, recipe)
            self.assertNotIn("dmh-panorama-intro", html)
            self.assertNotIn("--dmh-panorama-wrap", html)
            legacy = _without_standalone_canvas_style(html, brief, recipe)
            self.assertEqual(hashlib.sha256(legacy.encode("utf-8")).hexdigest(), digest)


class _ArtOnly(HTMLParser):
    """Observe exact decorative descendants, including any hidden text."""
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.tags = []
        self.copy = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.depth or attrs.get("data-role") == "ornament":
            self.depth += 1
            self.tags.append((tag, attrs))

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and data.strip():
            self.copy.append(data)


class OrnamentCompilerTests(unittest.TestCase):
    """Native CSS art is opt-in and has no new meaningful content/resources."""

    @staticmethod
    def _ornament_fixture(*, layout="split", form="weave", locale="en",
                          relief="layered", repeats=4):
        brief = _brief(locale=locale)
        brief["constraints"]["allow_ornament"] = True
        recipe = _recipe(brief, hero_layout=layout, hero_variant="ornament")
        recipe["treatments"] = [
            {"id": "semantic_ornament", "target": "hero", "knobs": {
                "form": form, "relief": relief, "repeats": repeats,
            }},
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "quiet_seam", "target": "adjacent", "knobs": {}},
        ]
        return brief, recipe

    def _assert_locked(self, brief, recipe, html):
        from dmh.checks import static_check
        tags = _Markup(html)
        self.assertEqual([tag for tag, _ in tags.role("headline")], ["h1"])
        self.assertEqual([tag for tag, _ in tags.role("adjacent-heading")], ["h2"])
        self.assertEqual([a["data-action-id"] for _, a in tags.role("action")],
                         [a["id"] for a in brief["actions"]])
        self.assertEqual([a["href"] for _, a in tags.role("action")],
                         [a["href"] for a in brief["actions"]])
        self.assertEqual([a["data-evidence-id"] for _, a in tags.role("evidence")],
                         [a["id"] for a in brief["evidence"]])
        for name in ("image", "hero-media", "fact-excerpt"):
            self.assertEqual(tags.role(name), [])
        for name in ("svg", "img", "script", "iframe", "button", "input"):
            self.assertEqual(tags.named(name), [])
        self.assertNotIn("url(", html)
        self.assertNotIn("https://", html)
        art = _ArtOnly(html)
        self.assertEqual(art.depth, 0)
        self.assertEqual(art.copy, [])
        self.assertTrue(art.tags)
        self.assertTrue(all(tag in ("div", "span") for tag, _ in art.tags))
        self.assertTrue(all(not any(k in a for k in
                                    ("id", "src", "href", "tabindex", "aria-label"))
                            for _, a in art.tags))
        self.assertTrue(all(a.get("aria-hidden") == "true" for _, a in tags.role("ornament")))
        result = static_check(brief, recipe, html)
        self.assertEqual(result["static_status"], "pass", result["hard_errors"])
        self.assertEqual(result["rendered"], "UNOBSERVED")

    def test_split_weave_real_locked_claim_and_alternating_crossings(self):
        brief, recipe = self._ornament_fixture()
        recipe["hero"]["knobs"] = {
            "lead_weight": .48, "gap_w": .05, "media_aspect": 1.3,
            "content_align": "center",
        }
        before = copy.deepcopy((brief, recipe))
        html = compile_page(brief, recipe)
        self.assertEqual(before, (brief, recipe))
        self.assertEqual(html, compile_page(brief, recipe))
        self.assertIn("dmh-hero-split dmh-variant-ornament dmh-align-center", html)
        self.assertIn("dmh-ornament-focal dmh-art-weave-form dmh-art-layered-relief", html)
        self.assertIn("--dmh-ornament-scene-width:100%;", html)
        self.assertLess(html.index('data-role="headline"'), html.index('data-role="lead"'))
        self.assertLess(html.index('data-role="lead"'), html.index('data-role="action"'))
        self.assertLess(html.index('data-role="action"'), html.index('data-role="ornament"'))
        self.assertLess(html.index('data-role="ornament"'), html.index('data-role="adjacent"'))
        self.assertEqual(html.count('data-ornament-unit='), 4)
        # Each of the four true intersections cuts exactly one underlying
        # band. No separate overpaint rectangles leave transverse seams.
        art = _ArtOnly(html)
        underpasses = [int(a["data-ornament-underpasses"]) for _, a in art.tags
                       if "data-ornament-underpasses" in a]
        self.assertEqual(underpasses, [1, 1, 1, 1])
        self.assertNotIn('class="dmh-ornament-crossing"', html)
        self.assertEqual(len(_Markup(html).role("ornament")), 1)
        self._assert_locked(brief, recipe, html)

    def test_axis_fold_protected_center_and_real_korean_copy(self):
        brief, recipe = self._ornament_fixture(layout="axis_stack", form="fold",
                                                locale="ko", relief="contour", repeats=3)
        brief["copy"]["headline"] = "한 장의 종이로 이야기를 만듭니다."
        brief["copy"]["lead"] = "종이를 접고 펼치며 작은 책의 구조를 익혀 보세요."
        brief["actions"][0]["label"] = "접는 과정 보기"
        recipe["hero"]["knobs"] = {
            "text_width": .52, "stage_height": .68, "content_align": "center",
        }
        html = compile_page(brief, recipe)
        self.assertIn(brief["copy"]["headline"], html)
        self.assertIn(brief["copy"]["lead"], html)
        self.assertIn(brief["actions"][0]["label"], html)
        self.assertIn('class="dmh-ornament-axis-grid"', html)
        self.assertIn("dmh-ornament-left dmh-art-fold-form dmh-art-contour-relief", html)
        self.assertIn("dmh-ornament-right dmh-art-fold-form dmh-art-contour-relief", html)
        self.assertEqual(html.count('data-ornament-unit='), 6)
        self.assertEqual(html.count('class="dmh-ornament-crossing"'), 0)
        self.assertEqual(len(_Markup(html).role("ornament")), 2)
        # Each folded companion has a different underlying material
        # construction, not merely a second rotated identical polygon.
        left, right = html.split('data-role="ornament"')[1:]
        self.assertNotEqual(left.count("clip-path:polygon("),
                            right.split("</section>", 1)[0].count("clip-path:polygon("))
        self.assertIn("width:min(100%,192px);", html)
        self.assertIn("@media (max-width:320px)", html)
        self.assertIn("container-name:dmh-sanctuary;", html)
        self.assertIn("@container dmh-sanctuary (max-width:", html)
        self.assertIn("word-break:keep-all;", html)
        self.assertIn("overflow-wrap:anywhere;", html)
        self.assertLess(html.index('data-role="action"'), html.index('data-role="ornament"'))
        self._assert_locked(brief, recipe, html)

    def test_all_admitted_form_relief_repeat_layout_geometries(self):
        import re
        outputs = set()
        for layout in ("axis_stack", "split"):
            for form in ("fold", "weave"):
                for relief in ("contour", "layered"):
                    for count in (3, 4, 5):
                        with self.subTest(layout=layout, form=form, relief=relief, count=count):
                            brief, recipe = self._ornament_fixture(
                                layout=layout, form=form, relief=relief, repeats=count,
                            )
                            html = compile_page(brief, recipe)
                            outputs.add(html)
                            tags = _Markup(html)
                            art = _ArtOnly(html)
                            scenes = 2 if layout == "axis_stack" else 1
                            self.assertEqual(len(tags.role("ornament")), scenes)
                            units = [a for _, a in art.tags if "data-ornament-unit" in a]
                            self.assertEqual(len(units), scenes * count)
                            # Exact compiler-owned polygon values only, finite
                            # inside the conceptual drawing plane. Browser
                            # geometry/visibility/quality is not asserted here.
                            vertices = [a["style"] for _, a in art.tags if "style" in a]
                            self.assertTrue(vertices)
                            for style in vertices:
                                self.assertRegex(style, r'^clip-path:polygon\([0-9.% ,]+\);$')
                                values = [float(x) for x in re.findall(r'([\d.]+)%', style)]
                                self.assertTrue(values and len(values) % 2 == 0)
                                self.assertTrue(all(0 < value < 100 for value in values))
                            self._assert_locked(brief, recipe, html)
        self.assertEqual(len(outputs), 24)

    def test_ornament_defaults_and_fit_boundaries(self):
        brief, recipe = self._ornament_fixture(form="fold", relief="contour", repeats=3)
        default = copy.deepcopy(recipe)
        default["treatments"][0]["knobs"] = {"form": "fold"}
        self.assertEqual(compile_page(brief, recipe), compile_page(brief, default))
        for aspect, expected in ((1, "100%"), (2.4, "54.347826%")):
            with self.subTest(aspect=aspect):
                recipe["hero"]["knobs"] = {"media_aspect": aspect, "content_align": "start"}
                html = compile_page(brief, recipe)
                self.assertIn("--dmh-ornament-scene-width:" + expected + ";", html)
                self._assert_locked(brief, recipe, html)
        for width in (.34, .78):
            with self.subTest(width=width):
                brief, recipe = self._ornament_fixture(layout="axis_stack")
                recipe["hero"]["knobs"] = {"text_width": width, "content_align": "center"}
                html = compile_page(brief, recipe)
                self.assertIn("@container dmh-sanctuary (max-width:", html)
                self._assert_locked(brief, recipe, html)

    def test_refuses_unpermitted_or_conflicting_native_art(self):
        brief, recipe = self._ornament_fixture()
        for allowed in (None, False):
            b = copy.deepcopy(brief)
            if allowed is None:
                del b["constraints"]["allow_ornament"]
            else:
                b["constraints"]["allow_ornament"] = allowed
            with self.assertRaises(ContractError):
                compile_page(b, recipe)
        for form, relief, count in (("grow", "contour", 3), ("fold", "shadow", 3),
                                    ("weave", "layered", 2), ("weave", "layered", 6),
                                    ("weave", "layered", True), ("fold", "contour", 3.5)):
            b, r = self._ornament_fixture(form=form, relief=relief, repeats=count)
            with self.assertRaises(ContractError):
                compile_page(b, r)
        mutations = (
            lambda b, r: r["treatments"].pop(0),
            lambda b, r: r["treatments"].append(copy.deepcopy(r["treatments"][0])),
            lambda b, r: r["treatments"][0].update(target="adjacent"),
            lambda b, r: r["treatments"][0]["knobs"].update(path="arbitrary"),
            lambda b, r: r["hero"].update(media_id="unknown"),
            lambda b, r: r["hero"].update(variant="facts"),
            lambda b, r: r["hero"].update(layout="intro_panorama"),
            lambda b, r: r["treatments"].append({"id": "subject_slot", "target": "hero", "knobs": {}}),
            lambda b, r: r["treatments"].append({"id": "ink_outline", "target": "hero", "knobs": {}}),
            lambda b, r: r["hero"].update(layout="axis_stack", knobs={"content_align": "start"}),
        )
        for i, mutate in enumerate(mutations):
            with self.subTest(mutation=i):
                b, r = self._ornament_fixture()
                mutate(b, r)
                with self.assertRaises(ContractError):
                    compile_page(b, r)

    def test_ornament_opt_in_does_not_change_non_ornament_html_or_old_g3_hashes(self):
        # These exact G3 byte hashes were computed with immutable
        # public-draft2 before adding the artwork compiler.
        for locale, mode, digest in (
            ("en", "split_decision", "c3845a0f1b4ab789ad226f9f17c7abf0aca135aef55fd7d59bf7b4b0fe42f6f2"),
            ("ko", "center", "5ebf0c52191e5c071ded65a17f419e7b9ebfd21809640d9d200b074932ff6ce1"),
        ):
            b = PanoramaCompilerTests._panorama_brief(locale)
            r = PanoramaCompilerTests._panorama_recipe(b)
            r["hero"]["knobs"] = {"intro_mode": mode}
            before = compile_page(b, r)
            legacy = _without_standalone_canvas_style(before, b, r)
            if mode == "split_decision":
                legacy = _without_panorama_split_title(legacy)
            self.assertEqual(hashlib.sha256(legacy.encode()).hexdigest(), digest)
            for permission in (False, True):
                b["constraints"]["allow_ornament"] = permission
                self.assertEqual(compile_page(b, r), before)
            self.assertNotIn("dmh-ornament", before)
        b = _brief()
        r = _recipe(b)
        before = compile_page(b, r)
        b["constraints"]["allow_ornament"] = True
        self.assertEqual(compile_page(b, r), before)
        self.assertNotIn("dmh-ornament", before)



class FontCompilerTests(unittest.TestCase):
    """Exact standalone font prelude and limited native text roles."""

    @staticmethod
    def _font_fixture(*, ornaments=False):
        from dmh.font_pack import PACK_ID
        if ornaments:
            brief, recipe = OrnamentCompilerTests._ornament_fixture()
        else:
            brief = _brief()
            recipe = _recipe(brief, hero_layout="split", hero_variant="facts")
        brief["constraints"]["font_pack"] = PACK_ID
        recipe["theme"]["font_pair"] = PACK_ID
        return brief, recipe

    def test_native_font_pack_exact_head_prelude_and_role_css(self):
        import re
        from dmh.font_css import BODY_STACK, DISPLAY_STACK, font_face_paths, font_style_block
        from dmh.font_pack import PACK_ID
        for ornaments in (False, True):
            with self.subTest(ornaments=ornaments):
                brief, recipe = self._font_fixture(ornaments=ornaments)
                before = copy.deepcopy((brief, recipe))
                html = compile_page(brief, recipe)
                self.assertEqual(html, compile_page(brief, recipe))
                self.assertEqual(before, (brief, recipe))
                head, body = html.split("</head>", 1)
                self.assertEqual(head.count(font_style_block()), 1)
                self.assertNotIn("data-dmh-font-pack", body)
                self.assertEqual(head.count("@font-face"), 3)
                self.assertNotIn("@font-face", body)
                self.assertEqual(tuple(re.findall(r'url\("([^"]+)"\)', html)), font_face_paths())
                self.assertNotIn("@import", html)
                self.assertNotIn("https://", html)
                tags = _Markup(html)
                root = tags.named("main")[0]
                self.assertIn("dmh-font-" + PACK_ID.replace("_", "-"), root["class"])
                self.assertIn("--dmh-body-font:" + BODY_STACK + ";", root["style"])
                self.assertIn("--dmh-display-font:" + DISPLAY_STACK + ";", root["style"])
                self.assertIn("font-synthesis:none;", body)
                self.assertIn("font-family:var(--dmh-display-font);\n  font-weight:700;", body)
                self.assertIn("font-family:var(--dmh-body-font);\n  font-weight:400;", body)
                self.assertIn("font-family:var(--dmh-body-font);\n  font-weight:700;", body)
                self.assertEqual(len(tags.role("headline")), 1)
                self.assertEqual([a["href"] for _, a in tags.role("action")],
                                 [a["href"] for a in brief["actions"]])
                self.assertEqual([a["data-evidence-id"] for _, a in tags.role("evidence")],
                                 [a["id"] for a in brief["evidence"]])
                self.assertEqual(len(tags.role("ornament")), int(ornaments))
                self.assertEqual(tags.named("img"), [])
                self.assertEqual(tags.named("script"), [])
                # Exact declaration/role text only; this test neither opens
                # any font bytes nor attests actual browser glyph selection.

    def test_native_font_pack_is_not_admitted_to_marker_fragment(self):
        for ornaments in (False, True):
            brief, recipe = self._font_fixture(ornaments=ornaments)
            with self.subTest(ornaments=ornaments):
                with self.assertRaisesRegex(ContractError, "standalone"):
                    compile_fragment(brief, recipe)
        brief, recipe = _brief(), _recipe(_brief())
        fragment = compile_fragment(brief, recipe)
        self.assertNotIn("@font-face", fragment)
        self.assertNotIn("data-dmh-font-pack", fragment)

    def test_font_pack_permission_and_measured_text_coverage_are_not_bypassed(self):
        brief, recipe = self._font_fixture()
        no_pack = copy.deepcopy(brief)
        del no_pack["constraints"]["font_pack"]
        with self.assertRaises(ContractError):
            compile_page(no_pack, recipe)
        korean = copy.deepcopy(brief)
        korean["locale"] = "ko"
        with self.assertRaises(ContractError):
            compile_page(korean, recipe)
        unknown = copy.deepcopy(brief)
        unknown["copy"]["headline"] = "Unsupported snowman \u2603"
        with self.assertRaises(ContractError):
            compile_page(unknown, recipe)

    def test_old_r2_ornament_page_and_fragment_exact_bytes(self):
        # Captured from exact R2 compiler before adding local pack CSS.
        for layout, form, locale, page_digest, fragment_digest in (
            ("split", "weave", "en",
             "0bba2ac7b4bebd8d9925cca1d348ce2f891fb35a4dffc79efb4dc296b64900d6",
             "d08b5e8a6e1a6a91afa6eccea2445caa0a0087c8cfaee7bc6636131ab4fd0e76"),
            ("axis_stack", "fold", "ko",
             "f6cacbce1c70897b1acc247987989f1bf212d0312838218c38ea48e49e849ff6",
             "71cc35603eb05c1dffba2a2c2fa10e5ae7f94c15e8780f32f032e18b96e97d3a"),
        ):
            with self.subTest(layout=layout, form=form, locale=locale):
                brief, recipe = OrnamentCompilerTests._ornament_fixture(
                    layout=layout, form=form, locale=locale)
                page, fragment = compile_page(brief, recipe), compile_fragment(brief, recipe)
                legacy = _without_standalone_canvas_style(page, brief, recipe)
                self.assertEqual(hashlib.sha256(legacy.encode()).hexdigest(), page_digest)
                self.assertEqual(hashlib.sha256(_without_marker_defaults(fragment).encode()).hexdigest(), fragment_digest)
                self.assertNotIn("data-dmh-font-pack", page)
                self.assertNotIn("DMH Fraunces", page)
                self.assertNotIn("@font-face", page)



class KoreanFontCompilerTests(unittest.TestCase):
    """Known KO profile uses a single fixed WOFF2 and the same role weights."""

    @staticmethod
    def _ko_fixture(ornaments=False):
        from dmh.font_pack import KO_PACK_ID
        if ornaments:
            brief, recipe = OrnamentCompilerTests._ornament_fixture(
                layout="axis_stack", form="fold", locale="ko", relief="contour", repeats=3)
        else:
            brief = _brief(locale="ko")
            recipe = _recipe(brief, hero_layout="split", hero_variant="facts")
        brief["subject"] = "작은 기록"
        brief["copy"] = {
            "headline": "오늘의 작은 기록",
            "lead": "하루에 한 줄씩 이야기를 남겨 보세요.",
            "adjacent_heading": "세 가지 기록 방법",
            "adjacent_lead": "나에게 맞는 방법을 골라 보세요.",
        }
        brief["actions"][0]["label"] = "기록 시작하기"
        brief["actions"][1]["label"] = "처음으로"
        for i, item in enumerate(brief["evidence"]):
            item.update(title=f"연습 {i + 1}", body="한 줄의 생각을 적어 보세요.", label="기록")
        brief["constraints"]["font_pack"] = KO_PACK_ID
        recipe["theme"]["font_pair"] = KO_PACK_ID
        return brief, recipe

    def test_ko_standalone_exact_profile_roles_and_copy(self):
        from dmh.font_pack import KO_PACK_ID
        from dmh.font_css import font_face_paths, font_stacks, font_style_block
        import re
        for ornaments in (False, True):
            with self.subTest(ornaments=ornaments):
                b, r = self._ko_fixture(ornaments)
                before = copy.deepcopy((b, r))
                html = compile_page(b, r)
                self.assertEqual(before, (b, r))
                self.assertEqual(html, compile_page(b, r))
                head, body = html.split("</head>", 1)
                self.assertEqual(head.count(font_style_block(KO_PACK_ID)), 1)
                self.assertEqual(head.count("@font-face"), 1)
                self.assertIn('format("woff2");font-style:normal;font-weight:400 1000;', head)
                self.assertEqual(tuple(re.findall(r'url\("([^"]+)"\)', html)),
                                 font_face_paths(KO_PACK_ID))
                self.assertNotIn("DMH Fraunces", html)
                self.assertNotIn("DMH DM Sans", html)
                self.assertNotIn("@font-face", body)
                tags = _Markup(html)
                root = tags.named("main")[0]
                self.assertIn("dmh-font-ko-wanted-variable", root["class"])
                stack_body, stack_display = font_stacks(KO_PACK_ID)
                self.assertIn("--dmh-body-font:" + stack_body + ";", root["style"])
                self.assertIn("--dmh-display-font:" + stack_display + ";", root["style"])
                self.assertIn("font-synthesis:none;", body)
                self.assertIn("font-family:var(--dmh-display-font);\n  font-weight:700;", body)
                self.assertIn("font-family:var(--dmh-body-font);\n  font-weight:400;", body)
                self.assertIn("font-family:var(--dmh-body-font);\n  font-weight:700;", body)
                self.assertIn("word-break:keep-all;", body)
                for value in b["copy"].values():
                    self.assertIn(value, html)
                self.assertEqual(len(tags.role("ornament")), 2 if ornaments else 0)
                self.assertEqual(len(tags.role("action")), len(b["actions"]))
                self.assertEqual(len(tags.role("evidence")), len(b["evidence"]))
                with self.assertRaisesRegex(ContractError, "standalone"):
                    compile_fragment(b, r)

    def test_ko_profile_not_implicitly_selected_or_mixed(self):
        from dmh.font_pack import PACK_ID
        b, r = self._ko_fixture()
        no_pack = copy.deepcopy(b); del no_pack["constraints"]["font_pack"]
        wrong_locale = copy.deepcopy(b); wrong_locale["locale"] = "en"
        bad_text = copy.deepcopy(b); bad_text["copy"]["headline"] = "기록 \U0001f984"
        for candidate in (no_pack, wrong_locale, bad_text):
            with self.assertRaises(ContractError):
                compile_page(candidate, r)
        r["theme"]["font_pair"] = PACK_ID
        with self.assertRaises(ContractError):
            compile_page(b, r)

    def test_existing_en_font_artifacts_exact_after_generic_migration(self):
        # Captured from immutable font-en-integrated compiler before KO support.
        for ornaments, digest in (
            (False, "3759303be1dcb37358a7f9c5d5ddd9d447a7e0df24918629c5409bb29aa74f3e"),
            (True, "d1b9834199f52e8abc4a345944d48f9b51629ae39addd57ed951ec454408ccc0"),
        ):
            b, r = FontCompilerTests._font_fixture(ornaments=ornaments)
            legacy = _without_standalone_canvas_style(compile_page(b, r), b, r)
            self.assertEqual(hashlib.sha256(legacy.encode()).hexdigest(), digest)
            with self.assertRaisesRegex(ContractError, "standalone"):
                compile_fragment(b, r)


if __name__ == "__main__":
    unittest.main()

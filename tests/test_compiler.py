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


class CompilerTests(unittest.TestCase):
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
        self.assertIn('<html lang="ko">', html)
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
            self.assertEqual(hashlib.sha256(html.encode("utf-8")).hexdigest(), digest)

if __name__ == "__main__":
    unittest.main()

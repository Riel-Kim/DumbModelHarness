"""Compiler-only tests for the opt-in whole-source gallery rail.

Synthetic, metadata-only fixtures; no external media, browser or runtime.
"""
from __future__ import annotations

from copy import deepcopy
from html import escape
import unittest

from dmh.checks import static_check
from dmh.compiler import compile_fragment, compile_page
from dmh.contract import ContractError
from dmh.evaluation import semantic_check
from dmh.font_css import font_style_block
from test_compiler import _Markup, _asset, _brief, _recipe


def gallery_rail_fixture(locale: str = "en"):
    b = _brief(media=True, locale=locale)
    b["id"] = "gallery-rail-fixture"
    b["subject"] = "Fictional color studies"
    b["goal"] = "Introduce three imaginary illustration studies."
    b["audience"] = "Readers interested in illustrated forms"
    b["copy"] = {
        "headline": 'Three small shapes & their colors.',
        "lead": "Look at three original illustration studies.",
        "adjacent_heading": "The studies",
        "adjacent_lead": "Compare their forms and colors.",
    }
    b["actions"] = [{"id": "see", "label": "View the studies", "href": "#dmh-adjacent"}]
    items = [
        ("first", "Folded color", "01", "An imagined folded color study."),
        ("second", "Long color", "02", "An imagined horizontal color study."),
        ("third", "Round color", "03", "An imagined rounded color study."),
    ]
    pack = "en_fraunces_dm"
    if locale == "ko":
        pack = "ko_wanted_variable"
        b["subject"] = "가상의 색 연구"
        b["goal"] = "세 가지 가상의 그림을 소개합니다."
        b["audience"] = "그림에 관심 있는 사람"
        b["copy"] = {
            "headline": "작은 형태와 세 가지 색",
            "lead": "서로 다른 가상의 그림을 살펴보세요.",
            "adjacent_heading": "세 가지 그림",
            "adjacent_lead": "색과 형태의 차이를 비교해 보세요.",
        }
        b["actions"][0]["label"] = "그림 보기"
        items = [
            ("first", "접은 색", "01", "접힌 형태를 표현한 그림입니다."),
            ("second", "긴 색", "02", "가로로 긴 형태를 표현한 그림입니다."),
            ("third", "둥근 색", "03", "둥근 형태를 표현한 그림입니다."),
        ]
    b["assets"] = []
    b["evidence"] = []
    for (aid, title, label, body), (w, h) in zip(
            items, ((900, 1000), (1780, 1000), (1100, 1000)), strict=True):
        a = _asset(aid, w, h)
        a["alt"] = title + (" 그림" if locale == "ko" else " illustration")
        b["assets"].append(a)
        b["evidence"].append({
            "id": "record-" + aid, "title": title, "label": label,
            "body": body, "asset_id": aid,
        })
    b["constraints"].update(allow_ornament=False, font_pack=pack)
    r = _recipe(b, hero_layout="intro_gallery_rail", hero_variant="text",
                adjacent_layout="intro_gallery_rail", adjacent_variant="image")
    r["hero"]["knobs"] = {"rail_ratio": .34}
    r["adjacent"]["knobs"] = {}
    r["theme"].update(font_pair=pack, density="calm")
    r["treatments"] = [
        {"id": "editorial_type", "target": "hero", "knobs": {}},
        {"id": "subject_slot", "target": "adjacent", "knobs": {}},
    ]
    q = {
        "schema": "dmh.task-requirements.v1", "brief_id": b["id"],
        "scope": {
            "artifact": "single_static_html_with_local_rasters_and_pinned_fonts",
            "entry": "index.html", "hero_anchor": "dmh-hero",
            "adjacent_anchor": "dmh-adjacent",
            "shared_static_profile": "static-local-raster-font-r1",
            "protected_original": "brief_and_asset_pack", "font_pack": pack,
        },
        "fixed_copy": deepcopy(b["copy"]),
        "copy": {
            "policy": "exact_normalized_supplied_text",
            "headings": "one_required_h1_hero_and_h2_adjacent",
            "actions": "all_once_hero_in_supplied_order",
            "evidence": "complete_once_adjacent_in_supplied_order",
            "other_copy": "no_extra_factual_claims",
            "hero_fact_excerpt_ids": [], "optional_ui_labels": [],
        },
        "media": {
            "hero": {"required": [], "optional": [], "max": 0},
            "evidence": [{"id": e["id"], "required": [e["asset_id"]],
                          "optional": [], "max": 1} for e in b["evidence"]],
        },
    }
    return b, r, q


class GalleryIntroRailCompilerTests(unittest.TestCase):
    def test_exact_semantic_roles_and_whole_source_roster(self):
        for locale in ("en", "ko"):
            with self.subTest(locale=locale):
                b, r, q = gallery_rail_fixture(locale)
                before = deepcopy((b, r, q))
                page = compile_page(b, r)
                self.assertEqual(compile_page(b, r), page)
                self.assertEqual((b, r, q), before)
                tags = _Markup(page)
                main = tags.named("main")[0]
                self.assertIn("dmh-intro-gallery-rail", main["class"].split())
                self.assertIn("--dmh-rail-lead-fr:34fr;", main["style"])
                self.assertIn("--dmh-rail-main-fr:66fr;", main["style"])
                for prefix in ("--dmh-axis-", "--dmh-hero-lead-", "--dmh-grid-",
                               "--dmh-adjacent-lead-", "--dmh-mixed-"):
                    self.assertNotIn(prefix, main["style"])
                self.assertEqual(len(tags.named("h1")), 1)
                self.assertEqual(len(tags.named("h2")), 1)
                self.assertEqual(len(tags.named("h3")), 3)
                self.assertEqual(len(tags.role("subject-label")), 0)
                self.assertEqual(len(tags.role("hero-media")), 0)
                self.assertEqual(len(tags.role("fact-excerpt")), 0)
                hero = page.split('<section id="dmh-hero"', 1)[1].split("</section>", 1)[0]
                adjacent = page.split('<section id="dmh-adjacent"', 1)[1].split("</section>", 1)[0]
                self.assertIn('<header class="dmh-rail-copy"><h1', hero)
                self.assertIn('</header><div class="dmh-rail-decision">', hero)
                self.assertNotIn("<img", hero)
                self.assertIn('<header class="dmh-adjacent-intro dmh-rail-copy"><h2', adjacent)
                self.assertIn('</header><div class="dmh-evidence-grid">', adjacent)
                self.assertEqual([a["data-evidence-id"] for _, a in tags.role("evidence")],
                                 [e["id"] for e in b["evidence"]])
                self.assertEqual([a["data-asset-id"] for _, a in tags.role("image")],
                                 [e["asset_id"] for e in b["evidence"]])
                for (_, attrs), asset in zip(tags.role("image"), b["assets"], strict=True):
                    self.assertEqual((attrs["src"], attrs["alt"], attrs["width"], attrs["height"]),
                                     (asset["path"], asset["alt"], str(asset["width"]), str(asset["height"])))
                    self.assertIn("object-position:", attrs["style"])
                self.assertEqual([a["href"] for _, a in tags.role("action")], ["#dmh-adjacent"])
                for item in b["evidence"]:
                    for field in ("title", "body", "label"):
                        self.assertIn(escape(item[field], quote=True), page)
                for value in b["copy"].values():
                    self.assertIn(escape(value, quote=True), page)
                self.assertEqual(tags.named("script"), [])
                self.assertEqual(tags.named("svg"), [])
                self.assertEqual(page.split("</head>", 1)[0].count(font_style_block(r["theme"]["font_pair"])), 1)
                for result in (static_check(b, r, page), semantic_check(b, page, q)):
                    self.assertEqual(result["static_status"], "pass", result)
                    self.assertEqual(result["rendered"], "UNOBSERVED")

    def test_equal_shared_input_and_exact_reflow_source(self):
        b, r, _ = gallery_rail_fixture()
        page = compile_page(b, r)
        for token in (
            "grid-template-columns:minmax(0,var(--dmh-rail-lead-fr)) minmax(0,var(--dmh-rail-main-fr));",
            "grid-template-columns:repeat(3,minmax(0,1fr));",
            "aspect-ratio:.9;",
            "object-fit:contain;",
            "min-height:100vh;",
            "justify-content:center;",
            "font-size:clamp(2.65rem,4.1vw,3.5rem);",
            '@media (min-width:1061px)',
            '@media (max-width:1060px)',
            '@media (max-width:740px)',
            "aspect-ratio:auto;",
        ):
            self.assertIn(token, page)
        css = page.split("/* Shared text-only introduction and full-source three-record gallery. */", 1)[1].split("</style>", 1)[0]
        self.assertNotIn("object-fit:cover", css)
        self.assertNotIn("clip-path", css)
        self.assertNotIn("url(", css)
        self.assertNotIn("position:fixed", css)
        self.assertIn('[lang="en"].dmh-font-en-fraunces-dm', css)

    def test_band_uses_only_selected_natural_dimensions(self):
        for locale in ("en", "ko"):
            b, r, q = gallery_rail_fixture(locale)
            original_css = compile_page(b, r).split("</style>")[-2].split("<style>")[-1]
            for dimensions, expected in (
                (((901, 1000), (1200, 1000), (1500, 1000)), ".9"),
                (((1000, 1000), (910, 1000), (1500, 1000)), "0.91"),
                (((1448, 1086), (1448, 1086), (1448, 1086)), "1.33"),
                (((1500, 1000), (1100, 1000), (1400, 1000)), "1.1"),
                (((1780, 1000), (1780, 1000), (1780, 1000)), "1.78"),
            ):
                with self.subTest(locale=locale, dimensions=dimensions):
                    changed = deepcopy(b)
                    for asset, (w, h) in zip(changed["assets"], dimensions, strict=True):
                        asset.update(width=w, height=h)
                    # An available but unused narrower source is irrelevant.
                    changed["assets"].append(_asset("unused", 500, 1000))
                    before = deepcopy((changed, r, q))
                    page = compile_page(changed, r)
                    self.assertEqual(compile_page(changed, r), page)
                    self.assertEqual((changed, r, q), before)
                    css = page.split("</style>")[-2].split("<style>")[-1]
                    self.assertEqual(css, original_css.replace(
                        "aspect-ratio:.9;", "aspect-ratio:" + expected + ";", 1))
                    tags = _Markup(page)
                    self.assertEqual([attrs["data-asset-id"] for _, attrs in tags.role("image")],
                                     [item["asset_id"] for item in changed["evidence"]])
                    for (_, attrs), (w, h) in zip(tags.role("image"), dimensions, strict=True):
                        self.assertEqual((attrs["width"], attrs["height"]), (str(w), str(h)))
                    self.assertIn("aspect-ratio:auto;", css)
                    self.assertIn("object-fit:contain;", css)
                    self.assertEqual(static_check(changed, r, page)["static_status"], "pass")
                    self.assertEqual(semantic_check(changed, page, q)["static_status"], "pass")

    def test_band_not_actor_editable_or_outside_eligible_domain(self):
        b, r, _ = gallery_rail_fixture()
        for region in ("hero", "adjacent"):
            edited = deepcopy(r)
            edited[region]["knobs"]["band_ratio"] = 1.33
            with self.subTest(region=region), self.assertRaises(ContractError):
                compile_page(b, edited)
        for width in (899, 1781):
            invalid = deepcopy(b)
            invalid["assets"][0]["width"] = width
            with self.subTest(width=width), self.assertRaises(ContractError):
                compile_page(invalid, r)

    def test_nonpaired_layout_keeps_no_rail_output(self):
        for locale in ("en", "ko"):
            with self.subTest(locale=locale):
                b, r, q = gallery_rail_fixture(locale)
                r["hero"] = {"layout": "axis_stack", "variant": "text", "media_id": None,
                             "action_ids": [b["actions"][0]["id"]], "knobs": {}}
                r["adjacent"] = {"layout": "evidence_grid", "variant": "image",
                                 "evidence_ids": [e["id"] for e in b["evidence"]],
                                 "knobs": {"columns": 3, "gap_px": 20, "feature_weight": 1}}
                page = compile_page(b, r)
                self.assertNotIn("dmh-intro-gallery-rail", page)
                self.assertNotIn("--dmh-rail-lead-fr", page)
                self.assertNotIn("Shared text-only introduction and full-source three-record gallery", page)
                self.assertIn("dmh-hero-axis-stack", page)
                self.assertEqual(static_check(b, r, page)["static_status"], "pass")
                self.assertEqual(semantic_check(b, page, q)["static_status"], "pass")

    def test_half_pair_and_standalone_guard(self):
        b, r, _ = gallery_rail_fixture()
        with self.assertRaisesRegex(ContractError, "intro gallery rail requires a standalone compiled page"):
            compile_fragment(b, r)
        half = deepcopy(r)
        half["adjacent"]["layout"] = "evidence_grid"
        half["adjacent"]["knobs"] = {"columns": 3, "gap_px": 20, "feature_weight": 1}
        with self.assertRaises(ContractError):
            compile_page(b, half)
        half = deepcopy(r)
        half["hero"]["layout"] = "axis_stack"
        half["hero"]["knobs"] = {}
        with self.assertRaises(ContractError):
            compile_page(b, half)


if __name__ == "__main__":
    unittest.main()

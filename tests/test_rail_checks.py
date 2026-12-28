"""Paired rail producer static qualification on new inert fictional data.

The source-only role checks do not attest raster files, CSS cascade, actual
visibility, contrast, geometry, responsiveness or human quality.
"""
from copy import deepcopy
import re
import unittest

from dmh import catalog, choice
from dmh.checks import static_check
from dmh.compiler import compile_page, compile_fragment
from dmh.contract import ContractError, validate_recipe
from dmh.evaluation import semantic_check
from test_intake import _req


def fixture(locale="en"):
    ko = locale == "ko"
    pack = "ko_wanted_variable" if ko else "en_fraunces_dm"
    text = (
        ["작은 붓 자국의 모음", "세 가지 가상의 붓 자국을 살펴봅니다.",
         "세 가지 종이 예시", "각 기록의 모양과 설명을 비교해 보세요."]
        if ko else
        ["Small marks on paper", "See three fictional brush studies collected in one place.",
         "Three paper studies", "Read each note and compare the supplied image."]
    )
    samples = (
        [("푸른 자국", "가상의 푸른 붓 자국입니다."), ("붉은 자국", "가상의 붉은 붓 자국입니다."),
         ("회색 자국", "가상의 회색 붓 자국입니다.")]
        if ko else
        [("Blue stroke", "A fictional blue brush mark."), ("Red stroke", "A fictional red brush mark."),
         ("Gray stroke", "A fictional gray brush mark.")]
    )
    assets, records = [], []
    for i, ((title, body), (w, h)) in enumerate(zip(samples, [(900,1000),(1780,1000),(1111,1000)])):
        aid, eid = "study-" + str(i+1), "record-" + str(i+1)
        assets.append({"id": aid, "path": "assets/" + aid + ".webp", "alt": title + (" 그림" if ko else " image"),
                       "license": "Fictional test metadata only", "width": w, "height": h,
                       "focal_x": .25, "focal_y": .75})
        records.append({"id": eid, "title": title, "body": body,
                        "label": "" if i == 1 else ("예시 " if ko else "Study ") + str(i+1),
                        "asset_id": aid})
    b = {
        "schema": "dmh.brief.v1", "id": "brush-studies", "locale": locale,
        "goal": "가상의 종이 예시 소개" if ko else "Present fictional brush studies.",
        "subject": "종이 자국" if ko else "Brush studies", "audience": "독자" if ko else "Readers",
        "copy": dict(zip(("headline", "lead", "adjacent_heading", "adjacent_lead"), text)),
        "actions": [{"id": "view", "label": "예시 보기" if ko else "View the studies", "href": "#dmh-adjacent"}],
        "assets": assets, "evidence": records,
        "constraints": {"allow_media": True, "allow_ornament": False, "tone": "calm",
                        "preserve_marker_scope": True, "font_pack": pack},
    }
    r = {
        "schema": "dmh.recipe.v1", "brief_id": b["id"],
        "hero": {"layout": "intro_gallery_rail", "variant": "text", "media_id": None,
                 "action_ids": ["view"], "knobs": {"rail_ratio": .34}},
        "adjacent": {"layout": "intro_gallery_rail", "variant": "image",
                     "evidence_ids": [e["id"] for e in records], "knobs": {}},
        "theme": {"palette": {"canvas":"#FAFAFA","surface":"#EEEEEE","ink":"#111111",
                              "muted":"#444444","accent":"#1D4F47","accent_ink":"#FFFFFF","border":"#B0B0B0"},
                  "font_pair": pack, "density": "calm"},
        "treatments": [{"id":"editorial_type", "target":"hero", "knobs":{}},
                       {"id":"subject_slot", "target":"adjacent", "knobs":{}}],
    }
    q = _req(b)
    q["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                      shared_static_profile="static-local-raster-font-r1", font_pack=pack)
    q["media"]["evidence"] = [{"id":e["id"],"required":[e["asset_id"]],"optional":[],"max":1} for e in records]
    return b, r, q


def codes(result):
    return {row["code"] for row in result["hard_errors"]}


def first_figure(page):
    return re.search(r'<figure[^>]+data-role="evidence-media"[^>]*>.*?</figure>', page, re.S).group()


def legacy_recipe(recipe):
    result = deepcopy(recipe)
    result["hero"].update(layout="split", knobs={})
    result["adjacent"].update(layout="evidence_grid", knobs={})
    return result


class RailProducerChecks(unittest.TestCase):
    def test_exact_compiled_pair_en_ko_source_role_and_hold(self):
        for locale in ("en", "ko"):
            with self.subTest(locale=locale):
                b, r, q = fixture(locale)
                before = deepcopy((b,r,q))
                page = compile_page(b, r)
                self.assertEqual(page, compile_page(b, r))
                own, common = static_check(b, r, page), semantic_check(b, page, q)
                self.assertEqual(own["static_status"], "pass", own)
                self.assertEqual(common["static_status"], "pass", common)
                self.assertIn("rail_declarations_only", {x["code"] for x in own["warnings"]})
                self.assertEqual(own["rendered"], "UNOBSERVED")
                self.assertEqual(own["asset_files"], "UNOBSERVED")
                self.assertEqual(own["scope_original"], "UNOBSERVED")
                self.assertFalse(common["verified_delivery"])
                self.assertEqual(before, (b,r,q))
                with self.assertRaises(ContractError):
                    compile_fragment(b, r)

    def test_exact_three_image_identity_and_role_not_a_bare_roster(self):
        b, r, _ = fixture()
        page = compile_page(b, r)
        figure = first_figure(page)
        wrong_record = page.replace(figure, "", 1).replace("</article>", "</article>"+figure, 1)
        cases = {
            "extra_outside": (page.replace("</main>", "</main>"+figure, 1), "rail_media_scope"),
            "extra_hero": (page.replace("</h1>", "</h1>"+figure, 1), "rail_media_scope"),
            "hidden_selected": (page.replace(figure, figure.replace("<figure ", "<figure hidden ", 1), 1), "rail_media_scope"),
            "missing": (page.replace(figure, "", 1), "rail_media_scope"),
            "wrong_record": (wrong_record, "rail_image_role"),
            "declared_size": (page.replace('width="900" height="1000"', 'width="901" height="1000"', 1), "rail_image_role"),
            "asset_marker": (page.replace('data-asset-id="study-1"', 'data-asset-id="study-2"', 1), "rail_image_role"),
            "missing_alt": (page.replace('alt="Blue stroke image"', 'alt=""', 1), "rail_image_role"),
            "wrong_record_marker": (page.replace('data-evidence-id="record-1"', 'data-evidence-id="record-2"', 1), "rail_evidence_roster"),
            "wrong_title_role": (page.replace('data-role="evidence-title"', 'data-role="evidence-body"', 1), "rail_evidence_roster"),
        }
        for name, (changed, expected) in cases.items():
            with self.subTest(name=name):
                self.assertNotEqual(changed, page)
                result = static_check(b, r, changed)
                self.assertEqual(result["static_status"], "fail", result)
                self.assertIn(expected, codes(result))

    def test_pair_exclusive_full_root_and_real_lanes(self):
        b, r, _ = fixture()
        page = compile_page(b, r)
        old = legacy_recipe(r)
        old_html = compile_page(b, old)
        ordinary = static_check(b, old, old_html)
        self.assertEqual(ordinary["static_status"], "pass", ordinary)
        self.assertNotIn("rail_declarations_only", {x["code"] for x in ordinary["warnings"]})
        self.assertIn("rail_pair_scope", codes(static_check(b, old, page)))
        self.assertIn("rail_pair_scope", codes(static_check(b, r, old_html)))
        for half in ("hero", "adjacent"):
            broken = deepcopy(r)
            broken[half] = deepcopy(old[half])
            with self.assertRaises(ContractError):
                validate_recipe(broken, b)
            self.assertIn("contract_invalid", codes(static_check(b, broken, page)))
        for name, changed in {
            "half_marker": page.replace("dmh-hero-intro-gallery-rail dmh-variant-text", "dmh-hero-split dmh-variant-text", 1),
            "wrapped_root": page.replace("<main ", "<div><main ", 1).replace("</main>", "</main></div>", 1),
            "missing_decision": page.replace('class="dmh-rail-decision"', 'class="other"', 1),
            "wrong_tokens": page.replace("--dmh-rail-lead-fr:34fr", "--dmh-rail-lead-fr:35fr", 1),
        }.items():
            with self.subTest(name=name):
                self.assertNotEqual(changed, page)
                self.assertIn("rail_pair_scope", codes(static_check(b, r, changed)))

    def test_same_owner_literal_in_distinct_roles_is_not_extra_lead(self):
        for locale in ("en", "ko"):
            b, r, q = fixture(locale)
            # A valid short lead can repeat the independently supplied CTA;
            # the adjacent lead can repeat the approved H2. Both are separate
            # actual role occurrences, not duplicate unassociated prose.
            b["copy"]["lead"] = b["actions"][0]["label"]
            b["copy"]["adjacent_lead"] = b["copy"]["adjacent_heading"]
            q["fixed_copy"] = deepcopy(b["copy"])
            before = deepcopy((b, r, q))
            page = compile_page(b, r)
            own = static_check(b, r, page)
            self.assertEqual(own["static_status"], "pass", own)
            self.assertEqual(semantic_check(b, page, q)["static_status"], "pass")
            frozen = choice.freeze_plan(b, requirements=q, catalog_path=catalog.GALLERY_CATALOG)
            rail = [c for c in frozen.plan["choices"]
                    if c["recipe"]["hero"]["layout"] == "intro_gallery_rail"]
            self.assertEqual([c["id"] for c in rail], ["p1"])
            self.assertEqual(choice.resolve_choice(b, frozen, choice.canonical_bytes({"choice_id":"p1"}),
                                                   requirements=q), rail[0]["recipe"])
            for role, key in (("lead", "lead"), ("adjacent-lead", "adjacent_lead")):
                literal = b["copy"][key]
                pattern = r'<p[^>]+data-role="' + role + r'"[^>]*>.*?</p>'
                original = re.search(pattern, page, re.S).group()
                other_lane = "</h1>" if role == "lead" else '<div class="dmh-evidence-grid">'
                for name, changed in {
                    "extra_marked": page.replace(original, original+original, 1),
                    "extra_unmarked": page.replace(original, original+"<p>"+literal+"</p>", 1),
                    "missing_marker": page.replace(original, original.replace('data-role="'+role+'"', 'data-role="other"'), 1),
                    "hidden_lead": page.replace(original, original.replace("<p ", "<p hidden ", 1), 1),
                    "missing_lead": page.replace(original, "", 1),
                    "wrong_lane": page.replace(original, "", 1).replace(other_lane, other_lane+original, 1),
                }.items():
                    with self.subTest(locale=locale, role=role, name=name):
                        result = static_check(b, r, changed)
                        self.assertIn("rail_pair_scope", codes(result))
            self.assertEqual((b, r, q), before)

    def test_derived_band_matches_exact_selected_dimensions_and_narrow_auto(self):
        selector = "[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media"
        rule_pattern = re.escape(selector) + r"\s*\{[^{}]*\}"
        for locale in ("en", "ko"):
            for widths, height, expected in (
                    ([900,1780,1111],1000,".9"),
                    ([913,1500,1780],1000,"0.91"),
                    ([1000,1100,1780],1000,"1"),
                    ([1448,1448,1448],1086,"1.33"),
                    ([1780,1780,1780],1000,"1.78")):
                b, r, q = fixture(locale)
                for asset,w in zip(b["assets"],widths):
                    asset.update(width=w,height=height)
                # This unused narrower image is not a fourth gallery role.
                b["assets"].append({"id":"unused","path":"assets/unused.webp",
                    "alt":"예시 그림" if locale=="ko" else "Unused image",
                    "license":"Fictional metadata only","width":900,"height":1000,
                    "focal_x":.5,"focal_y":.5})
                before = deepcopy((b,r,q))
                page = compile_page(b, r)
                own = static_check(b, r, page)
                self.assertEqual(own["static_status"], "pass", own)
                self.assertEqual(semantic_check(b, page, q)["static_status"], "pass")
                self.assertNotIn("assets/unused.webp", page)
                desktop, narrow = re.findall(rule_pattern, page)
                self.assertIn("aspect-ratio:"+expected+";", desktop)
                self.assertIn("aspect-ratio:auto;", narrow)
                for case,changed in {
                    "wrong_band": page.replace(desktop, desktop.replace("aspect-ratio:"+expected+";", "aspect-ratio:2;"),1),
                    "missing_band": page.replace(desktop, desktop.replace("aspect-ratio:"+expected+";",""),1),
                    "wrong_narrow": page.replace(narrow, narrow.replace("aspect-ratio:auto;","aspect-ratio:"+expected+";"),1),
                    "narrow_outside_media": page.replace(narrow, "",1).replace(desktop,desktop+"\n"+narrow,1),
                    "duplicate_band": page.replace(desktop, desktop+"\n"+desktop,1),
                    "inline_override": page.replace('<figure class="dmh-evidence-media"', '<figure style="aspect-ratio:2" class="dmh-evidence-media"',1),
                }.items():
                    with self.subTest(locale=locale,widths=widths,case=case):
                        self.assertNotEqual(changed,page)
                        self.assertIn("rail_band_declaration", codes(static_check(b,r,changed)))
                self.assertEqual((b,r,q),before)

    def test_dedicated_contain_declaration_and_no_extra_css_asset(self):
        b, r, _ = fixture()
        page = compile_page(b, r)
        selector = "[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media img"
        rule = re.search(re.escape(selector) + r"\s*\{[^{}]*\}", page).group()
        self.assertIn("object-fit:contain", rule)
        figure = first_figure(page)
        for name, changed in {
            "absent": page.replace(rule, "", 1),
            "duplicate": page.replace(rule, rule+"\n"+rule, 1),
            "cover": page.replace(rule, rule.replace("object-fit:contain", "object-fit:cover"), 1),
            "fixed_height": page.replace(rule, rule.replace("height:auto", "height:100%"), 1),
            "explicit_image_fit": page.replace(figure, figure.replace("object-position:", "object-fit:cover;object-position:", 1), 1),
            "extra_explicit_fit": page.replace(rule, rule+"\n.dmh-evidence-media img{object-fit:fill;}", 1),
        }.items():
            with self.subTest(name=name):
                self.assertNotEqual(changed, page)
                self.assertIn("rail_contain_declaration", codes(static_check(b, r, changed)))
        background = page.replace(rule, rule+"\n.dmh-evidence{background-image:url(assets/study-1.webp);}", 1)
        self.assertIn("rail_media_scope", codes(static_check(b, r, background)))


if __name__ == "__main__":
    unittest.main()

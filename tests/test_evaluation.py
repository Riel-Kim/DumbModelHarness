from copy import deepcopy
from html import escape
import unittest

from dmh.evaluation import semantic_check


def fixture():
    b = {
        "schema": "dmh.brief.v1", "id": "paper-work", "locale": "en",
        "goal": "Present independent paper material examples.",
        "subject": "Fictional paper material study", "audience": "Visitors",
        "copy": {
            "headline": "See how paper takes shape",
            "lead": "A small independent material comparison.",
            "adjacent_heading": "Prepared examples",
            "adjacent_lead": "Illustrative samples only.",
        },
        "actions": [
            {"id": "explore", "label": "See examples", "href": "#dmh-adjacent"},
            {"id": "overview", "label": "Overview", "href": "#dmh-hero"},
        ],
        "assets": [
            {"id": id_, "path": f"assets/{id_}.webp", "alt": alt,
             "license": "owner-generated original", "width": 640, "height": 640,
             "focal_x": 0.5, "focal_y": 0.5}
            for id_, alt in (("hero", "An original paper object"),
                             ("fan", "Prepared folded fan"),
                             ("loop", "Prepared loop"))
        ],
        "evidence": [
            {"id": "fold", "title": "Fold & repeat", "body": "An illustrative paper fan.",
             "label": "Sample one", "asset_id": "fan"},
            {"id": "loop", "title": "Loop & turn", "body": "An illustrative paper loop.",
             "label": "Sample two", "asset_id": "loop"},
        ],
        "constraints": {"allow_media": True, "tone": "calm", "preserve_marker_scope": True},
    }
    r = {
        "schema": "dmh.recipe.v1", "brief_id": b["id"],
        "hero": {"layout": "split", "variant": "image", "media_id": "hero",
                 "action_ids": ["explore", "overview"], "knobs": {}},
        "adjacent": {"layout": "evidence_grid", "variant": "image",
                     "evidence_ids": ["fold", "loop"], "knobs": {}},
        "theme": {
            "palette": {"canvas": "#FAFAFA", "surface": "#EEEEEE", "ink": "#111111",
                        "muted": "#444444", "accent": "#1D4F47", "accent_ink": "#FFFFFF",
                        "border": "#B0B0B0"},
            "font_pair": "system_sans", "density": "regular",
        },
        "treatments": [],
    }
    requirements = {
        "schema": "dmh.task-requirements.v1", "brief_id": b["id"],
        "scope": {
            "artifact": "single_static_html_with_local_rasters",
            "entry": "index.html", "hero_anchor": "dmh-hero", "adjacent_anchor": "dmh-adjacent",
            "shared_static_profile": "static-local-raster-r1",
            "protected_original": "brief_and_asset_pack",
        },
        "fixed_copy": deepcopy(b["copy"]),
        "copy": {
            "policy": "exact_normalized_supplied_text",
            "headings": "one_required_h1_hero_and_h2_adjacent",
            "actions": "all_once_hero_in_supplied_order",
            "evidence": "complete_once_adjacent_in_supplied_order",
            "hero_fact_excerpt_ids": [],
            "optional_ui_labels": ["From the details below", "Notes"],
            "other_copy": "no_extra_factual_claims",
        },
        "media": {
            "hero": {"required": ["hero"], "optional": [], "max": 1},
            "evidence": [
                {"id": "fold", "required": ["fan"], "optional": [], "max": 1},
                {"id": "loop", "required": ["loop"], "optional": [], "max": 1},
            ],
        },
    }
    return b, r, requirements


def img(b, id_):
    a = next(a for a in b["assets"] if a["id"] == id_)
    return '<img src="' + escape(a["path"], quote=True) + '" alt="' + escape(a["alt"], quote=True) + '">'


def ordinary(b, *, hero_media=True, evidence_media=True, order=(0, 1),
             action_order=(0, 1), combine=True, nested_copy=False):
    copy = b["copy"]
    actions = "".join('<a href="' + b["actions"][i]["href"] + '">' +
                      escape(b["actions"][i]["label"]) + "</a>" for i in action_order)
    cards = []
    for i in order:
        item = b["evidence"][i]
        label = escape(item.get("label", ""))
        body = escape(item["body"])
        # Valid inline association, not compiler-specific paragraph layout.
        text = ("<p><strong>" + label + "</strong> — " + body + "</p>"
                if combine else "<p>" + label + "</p><p>" + body + "</p>")
        copy_block = "<h3>" + escape(item["title"]) + "</h3>" + text
        if nested_copy:
            copy_block = "<div class='ordinary-copy'>" + copy_block + "</div>"
        cards.append("<article>" + copy_block
                     + (img(b, item["asset_id"]) if evidence_media and item["asset_id"] else "")
                     + "</article>")
    return ("<!doctype html><html lang='en'><head><title>Study</title></head><body><main>"
            "<section id='dmh-hero'><h1>" + escape(copy["headline"]) + "</h1><p>"
            + escape(copy["lead"]) + "</p>" + actions + (img(b, "hero") if hero_media else "")
            + "</section><section id='dmh-adjacent'><h2>"
            + escape(copy["adjacent_heading"]) + "</h2><p>" + escape(copy["adjacent_lead"])
            + "</p>" + "".join(cards) + "</section></main></body></html>")


def repeated_price_fixture(price_label="무료"):
    """A fictional Korean service: tier name and price may be the same literal."""
    b, _, req = fixture()
    b.update(id="fictional-paper-plan-repeat", locale="ko",
             goal="가상의 종이 기록 서비스 예시 요금제를 비교하는 정적 소개 페이지",
             subject="접은 기록", audience="종이 기록에 관심 있는 독자",
             copy={"headline": "기록은 한 장에서 시작합니다.",
                   "lead": "가상의 종이 기록 서비스 요금제 비교입니다. 실제 결제는 제공하지 않습니다.",
                   "adjacent_heading": "세 가지 예시 요금제",
                   "adjacent_lead": "기록 방식에 따라 구성을 비교합니다."},
             actions=[{"id": "plans", "label": "예시 요금제 보기", "href": "#dmh-adjacent"}],
             assets=[], constraints={"allow_media": False, "tone": "절제된 편집 디자인",
                                     "preserve_marker_scope": True},
             evidence=[
                 {"id": "free", "title": "무료", "label": price_label,
                  "body": "개인 기록을 살펴보는 가상의 기본 구성입니다.", "asset_id": None},
                 {"id": "studio", "title": "작업실", "label": "월 9,000원",
                  "body": "여러 기록을 정리하는 가상의 구성입니다.", "asset_id": None},
                 {"id": "group", "title": "모임", "label": "월 15,000원",
                  "body": "함께 작성하는 상황을 가정한 구성입니다.", "asset_id": None},
             ])
    req["brief_id"] = b["id"]
    req["fixed_copy"] = deepcopy(b["copy"])
    req["copy"]["optional_ui_labels"] = []
    req["media"] = {
        "hero": {"required": [], "optional": [], "max": 0},
        "evidence": [{"id": item["id"], "required": [], "optional": [], "max": 0}
                     for item in b["evidence"]],
    }
    return b, req


def ordinary_prices(b, *, order=(0, 1, 2), combine=False, nested_copy=False):
    return ordinary(b, hero_media=False, order=order, action_order=(0,),
                    combine=combine, nested_copy=nested_copy).replace("lang='en'", "lang='ko'")


def codes(result):
    return {row["code"] for row in result["hard_errors"]}


def review_codes(result):
    return {row["code"] for row in result["review_required"]}


class CommonSemanticEvaluationTests(unittest.TestCase):
    def test_same_common_gate_for_marker_free_and_compiled_markup(self):
        from dmh.compiler import compile_page
        b, r, req = fixture()
        before_b, before_req = deepcopy(b), deepcopy(req)
        for artifact in (ordinary(b), ordinary(b, nested_copy=True), compile_page(b, r)):
            result = semantic_check(b, artifact, req)
            self.assertEqual(result["static_status"], "pass", result)
            self.assertEqual(result["status"], "static_pass_render_unobserved")
            self.assertFalse(result["verified_delivery"])
            for field in ("rendered", "runtime_eligibility", "scope_original", "asset_files",
                          "actual_visibility", "actual_contrast", "human_quality"):
                self.assertEqual(result[field], "UNOBSERVED")
        self.assertEqual(b, before_b)
        self.assertEqual(req, before_req)

    def test_optional_role_media_may_be_used_or_omitted(self):
        from dmh.compiler import compile_page
        b, r, req = fixture()
        req["media"]["hero"] = {"required": [], "optional": ["hero"], "max": 1}
        for rule in req["media"]["evidence"]:
            rule["optional"] = rule["required"]
            rule["required"] = []
        r["hero"].update(layout="axis_stack", variant="text", media_id=None)
        r["adjacent"].update(variant="text")
        for artifact in (ordinary(b), ordinary(b, hero_media=False, evidence_media=False),
                         compile_page(b, r)):
            self.assertEqual(semantic_check(b, artifact, req)["static_status"], "pass")

    def test_required_media_and_role_associations(self):
        b, _, req = fixture()
        self.assertIn("media_role", codes(semantic_check(b, ordinary(b, hero_media=False), req)))
        self.assertIn("media_role", codes(semantic_check(b, ordinary(b, evidence_media=False), req)))
        artifact = ordinary(b, nested_copy=True)
        a, z = img(b, "fan"), img(b, "loop")
        swapped = artifact.replace(a, "SWAP_MEDIA_TOKEN").replace(z, a).replace("SWAP_MEDIA_TOKEN", z)
        self.assertIn("media_role", codes(semantic_check(b, swapped, req)))
        artifact = ordinary(b).replace('alt="Prepared folded fan"', 'alt="Unapproved meaning"')
        self.assertIn("asset_reference", codes(semantic_check(b, artifact, req)))

    def test_zero_media_role_and_hidden_media_are_not_valid(self):
        b, _, req = fixture()
        req["media"]["hero"] = {"required": [], "optional": [], "max": 0}
        self.assertIn("asset_reference", codes(semantic_check(b, ordinary(b), req)))
        artifact = ordinary(b, hero_media=False)
        self.assertEqual(semantic_check(b, artifact, req)["static_status"], "pass")
        b, _, req = fixture()
        artifact = ordinary(b).replace(img(b, "hero"), "<div hidden>" + img(b, "hero") + "</div>")
        self.assertIn("media_role", codes(semantic_check(b, artifact, req)))

    def test_evidence_action_order_and_duplicate_records(self):
        b, _, req = fixture()
        self.assertIn("action_roster", codes(semantic_check(b, ordinary(b, action_order=(1, 0)), req)))
        self.assertIn("evidence_order", codes(semantic_check(b, ordinary(b, order=(1, 0)), req)))
        self.assertIn("duplicate_evidence", codes(semantic_check(b, ordinary(b, order=(0, 1, 0)), req)))
        artifact = ordinary(b).replace("An illustrative paper fan.", "Something else.")
        self.assertIn("evidence_text", codes(semantic_check(b, artifact, req)))

    def test_ambiguous_text_association_stays_unknown(self):
        b, _, req = fixture()
        artifact = ordinary(b)
        # Text remains, but two records lack independent semantic presenters.
        artifact = artifact.replace("<article><h3>", "<p><strong>").replace("</h3>", "</strong></p>")
        artifact = artifact.replace("</article>", "")
        result = semantic_check(b, artifact, req)
        self.assertEqual(result["static_status"], "UNKNOWN", result)
        self.assertIn("evidence_association", review_codes(result))

    def test_external_or_unsupported_markup_is_static_refusal_not_rendered(self):
        b, _, req = fixture()
        external = ordinary(b).replace('href="#dmh-adjacent"', 'href="https://example.invalid/"')
        snippets = [
            (external, "local_link"),
            (ordinary(b).replace("</head>", "<style>body{background:url('assets/hero.webp')}</style></head>"),
             "unsupported_style_resource"),
            (ordinary(b).replace("</body>", "<form><input></form></body>"), "unsupported_element"),
        ]
        for artifact, code in snippets:
            result = semantic_check(b, artifact, req)
            self.assertEqual(result["static_status"], "fail")
            self.assertIn(code, codes(result))
            self.assertEqual(result["rendered"], "UNOBSERVED")

    def test_neutral_labels_and_unmapped_meaning_remain_distinct(self):
        b, _, req = fixture()
        a = ordinary(b).replace("</section><section id='dmh-adjacent'>",
                               "<p>Notes</p></section><section id='dmh-adjacent'>")
        self.assertEqual(semantic_check(b, a, req)["static_status"], "pass")
        a = ordinary(b).replace("</section><section id='dmh-adjacent'>",
                               "<p>Seven awards.</p></section><section id='dmh-adjacent'>")
        result = semantic_check(b, a, req)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertIn("unmapped_copy", review_codes(result))
        # Action subtrees are accounted for once, not arbitrary extra prose
        # that repeats the supplied action words or contains another claim.
        extra = ordinary(b).replace("</section><section id='dmh-adjacent'>",
                                   "<p>See examples: seven awards.</p></section><section id='dmh-adjacent'>")
        result = semantic_check(b, extra, req)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertIn("unmapped_copy", review_codes(result))
        outside = ordinary(b) + "Unapproved extra statement."
        result = semantic_check(b, outside, req)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertIn("outside_region_copy", review_codes(result))

    def test_fact_excerpt_optional_only_under_common_requirements(self):
        from dmh.compiler import compile_page
        b, r, req = fixture()
        req["media"]["hero"] = {"required": [], "optional": ["hero"], "max": 1}
        req["copy"]["hero_fact_excerpt_ids"] = ["fold"]
        r["hero"].update(layout="axis_stack", variant="facts", media_id=None)
        self.assertEqual(semantic_check(b, ordinary(b, hero_media=False), req)["static_status"], "pass")
        artifact = compile_page(b, r)
        self.assertEqual(semantic_check(b, artifact, req)["static_status"], "pass")
        req["copy"]["hero_fact_excerpt_ids"] = []
        result = semantic_check(b, artifact, req)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertIn("unmapped_copy", review_codes(result))

    def test_frozen_requirements_and_whitespace_only_optional_copy(self):
        b, _, req = fixture()
        req["fixed_copy"]["headline"] = "Other copy"
        self.assertIn("task_requirements", codes(semantic_check(b, ordinary(b), req)))
        b, _, req = fixture()
        b["copy"]["lead"] = " \n\t "
        b["copy"]["adjacent_lead"] = " "
        b["evidence"][0]["label"] = ""
        req["fixed_copy"] = deepcopy(b["copy"])
        self.assertEqual(semantic_check(b, ordinary(b), req)["static_status"], "pass")


class RepeatedEvidenceLiteralTests(unittest.TestCase):
    def test_explicit_repeat_in_tier_title_and_price_preserves_all_choices(self):
        from dmh.choice import freeze_plan
        from dmh.compiler import compile_page
        from dmh.checks import static_check

        for price in ("무료", "0원"):
            with self.subTest(price=price):
                b, req = repeated_price_fixture(price)
                before = deepcopy((b, req))
                frame = freeze_plan(b, requirements=req)
                self.assertEqual(frame.eligible_choice_ids, ("p1", "p2", "p3", "p4"))
                for card in frame.plan["choices"]:
                    html = compile_page(b, card["recipe"])
                    self.assertEqual(static_check(b, card["recipe"], html)["static_status"], "pass")
                    result = semantic_check(b, html, req)
                    self.assertEqual(result["static_status"], "pass", result)
                    self.assertEqual(result["hard_error_count"], 0)
                    self.assertEqual(result["review_required_count"], 0)
                    self.assertFalse(result["verified_delivery"])
                for combine, nested in ((False, False), (True, False), (True, True)):
                    result = semantic_check(
                        b, ordinary_prices(b, combine=combine, nested_copy=nested), req)
                    self.assertEqual(result["static_status"], "pass", result)
                self.assertEqual((b, req), before)

    def test_approved_title_body_repeat_in_inline_paragraph_remains_valid(self):
        b, req = repeated_price_fixture("요금")
        b["evidence"][0]["body"] = "무료"
        # In ordinary inline copy the body is not a separate exact unit.
        # It was already covered by distinct phrase spans before this change.
        for combined in (False, True):
            with self.subTest(combined=combined):
                artifact = ordinary_prices(b, combine=combined)
                result = semantic_check(b, artifact, req)
                self.assertEqual(result["static_status"], "pass", result)

    def test_repeated_slot_missing_surplus_unassociated_duplicate_or_order_never_passes(self):
        b, req = repeated_price_fixture()
        good = ordinary_prices(b)
        repeated = "<p>무료</p>"
        self.assertEqual(good.count(repeated), 1)
        missing = good.replace(repeated, "", 1)
        surplus = good.replace(repeated, repeated + repeated, 1)
        misplaced = missing.replace("<h3>작업실</h3>", "<h3>작업실</h3>" + repeated, 1)
        for name, html in (
                ("missing repeated slot", missing), ("surplus repeated slot", surplus),
                ("misplaced repeated slot", misplaced),
                ("duplicate presenter", ordinary_prices(b, order=(0, 1, 2, 0))),
                ("wrong order", ordinary_prices(b, order=(1, 0, 2)))):
            with self.subTest(name=name):
                self.assertNotEqual(semantic_check(b, html, req)["static_status"], "pass")

    def test_shared_titles_and_other_slot_collisions_preserve_disjoint_records(self):
        b, req = repeated_price_fixture()
        b["evidence"][1].update(title="무료", body="무료")
        b["evidence"][2]["label"] = "무료"
        good = ordinary_prices(b)
        result = semantic_check(b, good, req)
        self.assertEqual(result["static_status"], "pass", result)
        # A title from a separate record must not discharge the missing
        # repeated occurrence inside the first record.
        self.assertNotEqual(semantic_check(
            b, good.replace("<p>무료</p>", "", 1), req)["static_status"], "pass")
        self.assertNotEqual(semantic_check(
            b, ordinary_prices(b, order=(1, 0, 2)), req)["static_status"], "pass")

    def test_repeated_price_with_required_media_still_requires_the_exact_roles(self):
        b, req = repeated_price_fixture()
        media, _, _ = fixture()
        b["assets"] = [a for a in media["assets"] if a["id"] in ("fan", "loop")]
        b["constraints"]["allow_media"] = True
        for index, identity in enumerate(("fan", "loop")):
            b["evidence"][index]["asset_id"] = identity
            req["media"]["evidence"][index].update(required=[identity], max=1)
        good = ordinary_prices(b, combine=True, nested_copy=True)
        result = semantic_check(b, good, req)
        self.assertEqual(result["static_status"], "pass", result)
        a, z = img(b, "fan"), img(b, "loop")
        swapped = good.replace(a, "SWAP_MEDIA_TOKEN").replace(z, a).replace("SWAP_MEDIA_TOKEN", z)
        for html in (swapped, good.replace(a, "", 1)):
            result = semantic_check(b, html, req)
            self.assertNotEqual(result["static_status"], "pass", result)
            self.assertIn("media_role", codes(result))


class FontCommonSemanticEvaluationTests(unittest.TestCase):
    @staticmethod
    def fonted():
        from dmh.font_pack import PACK_ID
        b, r, req = fixture()
        b["constraints"]["font_pack"] = PACK_ID
        r["theme"]["font_pair"] = PACK_ID
        req["scope"].update(
            artifact="single_static_html_with_local_rasters_and_pinned_fonts",
            shared_static_profile="static-local-raster-font-r1",
            font_pack=PACK_ID,
        )
        return b, r, req

    @staticmethod
    def artifact(b):
        from dmh.font_css import font_style_block
        return ordinary(b).replace("</head>", font_style_block() + "</head>")

    def test_fonted_common_profile_ordinary_semantics_and_exact_scope(self):
        b, _, req = self.fonted()
        a = self.artifact(b)
        before = deepcopy((b, req))
        result = semantic_check(b, a, req)
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(result["font_observation"]["canonical_style"], "match")
        self.assertEqual(result["font_observation"]["literal_text_scalars"], "measured_codepoints")
        for field in ("font_files", "browser_loaded", "browser_glyphs"):
            self.assertEqual(result["font_observation"][field], "UNOBSERVED")
        self.assertEqual(result["rendered"], "UNOBSERVED")
        self.assertFalse(result["verified_delivery"])
        self.assertEqual((b, req), before)
        for change in ({"font_pack": "wrong"},
                       {"shared_static_profile": "static-local-raster-r1"},
                       {"artifact": "single_static_html_with_local_rasters"},
                       {"extra": True}):
            modified = deepcopy(req)
            modified["scope"].update(change)
            self.assertIn("task_requirements", codes(semantic_check(b, a, modified)))
        modified = deepcopy(req)
        del modified["scope"]["font_pack"]
        self.assertIn("task_requirements", codes(semantic_check(b, a, modified)))

    def test_fonted_common_scope_not_automatic_and_default_unchanged(self):
        b, _, req = self.fonted()
        a = self.artifact(b)
        _, _, original = fixture()
        self.assertIn("task_requirements", codes(semantic_check(b, a, original)))
        del b["constraints"]["font_pack"]
        self.assertIn("task_requirements", codes(semantic_check(b, a, req)))
        result = semantic_check(b, ordinary(b), original)
        self.assertEqual(result["static_status"], "pass")
        self.assertNotIn("font_observation", result)
        self.assertIn("unsupported_style_resource", codes(semantic_check(b, a, original)))

    def test_fonted_common_exact_declaration_and_extra_rule_refusals(self):
        from dmh.font_css import font_style_block, font_face_paths
        b, _, req = self.fonted()
        art, block = self.artifact(b), font_style_block()
        for wrong in (
            art.replace(block, ""),
            art.replace(block, block + block),
            art.replace(block, "").replace("</body>", block + "</body>"),
            art.replace(block, "<!--" + block + "-->"),
            art.replace(block, "<!--" + block + "-->" + block.replace("<style ", "<STYLE ")),
            art.replace(block, block.replace("font-style:normal;", "font-style:italic;", 1)),
        ):
            self.assertIn("font_declaration", codes(semantic_check(b, wrong, req)))
        for snippet, code in (
            ('<style>@font-face{font-family:"Extra";src:local("Example");}</style>',
             "font_declaration"),
            ('<style>p{color:\\72 ed}</style>', "font_style_syntax"),
            ('<style>p{background:url("' + font_face_paths()[0] + '")}</style>',
             "unsupported_style_resource"),
            ('<style>p{background:url("assets/hero.webp")}</style>', "unsupported_style_resource"),
        ):
            result = semantic_check(b, art.replace("</head>", snippet + "</head>"), req)
            self.assertEqual(result["static_status"], "fail")
            self.assertIn(code, codes(result))

    def test_fonted_present_optional_neutral_label_coverage_only(self):
        b, _, req = self.fonted()
        art = self.artifact(b)
        req["copy"]["optional_ui_labels"] += ["Café", "가", "☃"]
        # Absent unmeasured optional labels do not introduce actual markup.
        self.assertEqual(semantic_check(b, art, req)["static_status"], "pass")
        marker = "</section><section id='dmh-adjacent'>"
        ok = art.replace(marker, "<p>Café</p>" + marker)
        self.assertEqual(semantic_check(b, ok, req)["static_status"], "pass")
        for value in ("가", "☃", "\u2003"):
            actual = art.replace(marker, "<p>" + value + "</p>" + marker)
            result = semantic_check(b, actual, req)
            self.assertEqual(result["static_status"], "fail")
            self.assertIn("font_text_coverage", codes(result))
        # Aria-hidden may still paint, so the literal profile also refuses
        # unmeasured text here; no claim of computed visibility is made.
        actual = art.replace(marker, '<span aria-hidden="true">☃</span>' + marker)
        self.assertIn("font_text_coverage", codes(semantic_check(b, actual, req)))

    def test_fonted_common_original_semantic_checks_not_weakened(self):
        b, _, req = self.fonted()
        art = self.artifact(b)
        broken = art.replace("An illustrative paper fan.", "A different statement.")
        result = semantic_check(b, broken, req)
        self.assertIn("evidence_text", codes(result))
        broken = art.replace(img(b, "hero"), "")
        self.assertIn("media_role", codes(semantic_check(b, broken, req)))
        extra = art.replace("</section><section id='dmh-adjacent'>",
                            "<p>Unapproved claim.</p></section><section id='dmh-adjacent'>")
        result = semantic_check(b, extra, req)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertIn("unmapped_copy", review_codes(result))


class KoreanFontCommonSemanticEvaluationTests(unittest.TestCase):
    @staticmethod
    def fonted():
        from dmh.font_pack import KO_PACK_ID
        b, r, req = fixture()
        b["locale"] = "ko"
        b["subject"] = "종이 가상 연구"
        b["copy"] = {
            "headline": "한 장의 종이가 만드는 모양",
            "lead": "종이를 접고 펼치며 형태를 살펴봅니다.",
            "adjacent_heading": "두 가지 접기 예시",
            "adjacent_lead": "연습을 위한 가상의 예시입니다.",
        }
        b["actions"][0]["label"] = "예시 보기"
        b["actions"][1]["label"] = "처음으로"
        b["evidence"][0].update(title="접고 펼치기", body="종이를 반으로 접습니다.", label="첫 예시")
        b["evidence"][1].update(title="돌려 보기", body="다른 방향으로 종이를 펼칩니다.", label="둘째 예시")
        b["constraints"]["font_pack"] = KO_PACK_ID
        r["theme"]["font_pair"] = KO_PACK_ID
        req["fixed_copy"] = deepcopy(b["copy"])
        req["scope"].update(
            artifact="single_static_html_with_local_rasters_and_pinned_fonts",
            shared_static_profile="static-local-raster-font-r1",
            font_pack=KO_PACK_ID,
        )
        return b, r, req

    @staticmethod
    def artifact(b):
        from dmh.font_css import font_style_block
        from dmh.font_pack import KO_PACK_ID
        return ordinary(b).replace("lang='en'", "lang='ko'").replace(
            "</head>", font_style_block(KO_PACK_ID) + "</head>")

    def test_korean_selected_common_profile_and_scope_no_automatic_upgrade(self):
        from dmh.font_pack import KO_PACK_ID, PACK_ID
        b, _, req = self.fonted()
        a = self.artifact(b)
        before = deepcopy((b, req))
        result = semantic_check(b, a, req)
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(result["font_observation"]["pack_id"], KO_PACK_ID)
        self.assertEqual(result["font_observation"]["canonical_style"], "match")
        self.assertEqual(result["font_observation"]["literal_text_scalars"], "measured_codepoints")
        self.assertFalse(result["verified_delivery"])
        for field in ("font_files", "browser_loaded", "browser_glyphs"):
            self.assertEqual(result["font_observation"][field], "UNOBSERVED")
        self.assertEqual((b, req), before)
        for wrong in (PACK_ID, "unknown_pack"):
            bad_req = deepcopy(req)
            bad_req["scope"]["font_pack"] = wrong
            self.assertIn("task_requirements", codes(semantic_check(b, a, bad_req)))
            bad = deepcopy(b)
            bad["constraints"]["font_pack"] = wrong
            self.assertIn("task_requirements", codes(semantic_check(bad, a, req)))
        bad = deepcopy(b)
        bad["locale"] = "en"
        self.assertIn("task_requirements", codes(semantic_check(bad, a, req)))

    def test_korean_common_cross_pack_and_mixed_font_rules_refused(self):
        from dmh.font_css import font_style_block, font_face_paths
        from dmh.font_pack import KO_PACK_ID, PACK_ID
        b, _, req = self.fonted()
        art = self.artifact(b)
        ko, en = font_style_block(KO_PACK_ID), font_style_block(PACK_ID)
        for wrong in (art.replace(ko, en),
                      art.replace(ko, ko + en),
                      art.replace(ko, en.replace(PACK_ID, KO_PACK_ID)),
                      art.replace(ko, ko.replace("400 1000", "400 700"))):
            self.assertIn("font_declaration", codes(semantic_check(b, wrong, req)))
        for snippet, code in (
            ('<style>@font-face{font-family:"Other";src:local("Example");}</style>',
             "font_declaration"),
            ('<style>p{background:url("' + font_face_paths(KO_PACK_ID)[0] + '")}</style>',
             "unsupported_style_resource"),
            ('<style>p{color:\\72 ed}</style>', "font_style_syntax"),
        ):
            self.assertIn(code, codes(semantic_check(b, art.replace("</head>", snippet + "</head>"), req)))

    def test_korean_common_present_precomposed_and_decomposed_optional_labels(self):
        b, _, req = self.fonted()
        a = self.artifact(b)
        req["copy"]["optional_ui_labels"] += ["가", "\u1100\u1161"]
        # Unused unsupported optional copy does not cause a font refusal.
        self.assertEqual(semantic_check(b, a, req)["static_status"], "pass")
        marker = "</section><section id='dmh-adjacent'>"
        ok = a.replace(marker, "<p>가</p>" + marker)
        self.assertEqual(semantic_check(b, ok, req)["static_status"], "pass")
        actual = a.replace(marker, "<p>\u1100\u1161</p>" + marker)
        result = semantic_check(b, actual, req)
        self.assertEqual(result["static_status"], "fail")
        self.assertIn("font_text_coverage", codes(result))
        self.assertEqual(result["font_observation"]["literal_text_scalars"], "known_missing")


if __name__ == "__main__":
    unittest.main()

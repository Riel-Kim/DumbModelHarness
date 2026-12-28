"""New owner-approved hero display label, independent common role tests.

Marker-free static HTML data only; no render, actor, raster data, or filesystem
publication. Compiler/planner implementation is a separate integration.
"""
from copy import deepcopy
from html import escape
import unittest

from dmh.contract import ContractError, validate_brief, validate_recipe
from dmh.evaluation import semantic_check
from dmh.intake import inspect_intake
from test_intake import _req
from test_evaluation import fixture as recipe_fixture


def fixture(locale="en", label=True):
    b = {
        "schema": "dmh.brief.v1", "id": "bookmark-craft", "locale": locale,
        "goal": "Introduce a fictional independent bookmark workshop.",
        "subject": "River Paper workshop", "audience": "Readers",
        "copy": {"headline": "Make a small place for a page.",
                 "lead": "Choose a bookmark and read one page.",
                 "adjacent_heading": "One small detail",
                 "adjacent_lead": "Keep a useful record."},
        "actions": [{"id": "details", "label": "Read the detail", "href": "#dmh-adjacent"}],
        "assets": [],
        "evidence": [{"id": "one", "title": "Paper sample", "body": "A folded paper edge.",
                      "label": "Sample 01", "asset_id": None}],
        "constraints": {"allow_media": False, "tone": "calm", "preserve_marker_scope": True},
    }
    if label:
        b["copy"]["hero_subject_label"] = "River Paper"
    if locale == "ko":
        b.update(subject="가상의 책갈피 공방", goal="작은 책갈피 소개", audience="독자")
        b["copy"] = {"headline": "책장을 기억하는 작은 방법", "lead": "종이 책갈피를 살펴봅니다.",
                     "adjacent_heading": "한 가지 종이 예시", "adjacent_lead": "한 장씩 살펴보세요."}
        if label:
            b["copy"]["hero_subject_label"] = "강가 종이"
        b["actions"][0]["label"] = "예시 보기"
        b["evidence"][0].update(title="접은 종이", body="가상의 종이 예시입니다.", label="예시 01")
        b["constraints"]["font_pack"] = "ko_wanted_variable"
    q = _req(b)
    if locale == "ko":
        q["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                          shared_static_profile="static-local-raster-font-r1",
                          font_pack=b["constraints"]["font_pack"])
    return b, q


def recipe(b):
    _, r, _ = recipe_fixture()
    r["brief_id"] = b["id"]
    r["hero"].update(layout="axis_stack", variant="text", media_id=None,
                     action_ids=[a["id"] for a in b["actions"]], knobs={})
    r["adjacent"].update(layout="split", variant="text",
                         evidence_ids=[e["id"] for e in b["evidence"]], knobs={})
    if "font_pack" in b["constraints"]:
        r["theme"]["font_pair"] = b["constraints"]["font_pack"]
    return r


def artifact(b, before="", after="", adjacent_extra="", outside="",
             heading=None, lead=None, lead_before=False):
    c, item, action = b["copy"], b["evidence"][0], b["actions"][0]
    lead = "<p>" + (escape(c["lead"]) if lead is None else lead) + "</p>"
    heading = "<h1>" + (escape(c["headline"]) if heading is None else heading) + "</h1>"
    prelude = ""
    if "font_pack" in b["constraints"]:
        from dmh.font_css import font_style_block
        prelude = font_style_block(b["constraints"]["font_pack"])
    return ("<!doctype html><html lang='" + b["locale"] + "'><head><title>" +
            escape(b["subject"]) + "</title>" + prelude + "</head><body><main>"
            "<section id='dmh-hero'>" + before + (lead if lead_before else "") + heading +
            ("" if lead_before else lead) + after +
            "<a href='" + action["href"] + "'>" + escape(action["label"]) + "</a></section>"
            "<section id='dmh-adjacent'><h2>" + escape(c["adjacent_heading"]) + "</h2>"
            "<p>" + escape(c["adjacent_lead"]) + "</p><article><h3>" + escape(item["title"]) +
            "</h3><p>" + escape(item["label"]) + "</p><p>" + escape(item["body"]) +
            "</p></article>" + adjacent_extra + "</section>" + outside + "</main></body></html>")


def codes(result):
    return {row["code"] for row in result["hard_errors"]}


class OwnerHeroSubjectLabelTests(unittest.TestCase):
    def test_explicit_optional_role_and_conditional_recipe_only(self):
        plain, _ = fixture(label=False)
        normalized = validate_brief(plain)
        self.assertNotIn("hero_subject_label", normalized["copy"])
        self.assertNotIn("subject_label", validate_recipe(recipe(plain), plain)["hero"]["knobs"])
        unapproved = recipe(plain)
        unapproved["hero"]["knobs"]["subject_label"] = "show"
        with self.assertRaises(ContractError):
            validate_recipe(unapproved, plain)
        b, q = fixture()
        before = deepcopy((b, q))
        self.assertEqual(validate_brief(b)["copy"], b["copy"])
        r = recipe(b)
        self.assertEqual(validate_recipe(r, b)["hero"]["knobs"]["subject_label"], "omit")
        for mode in ("show", "omit"):
            r["hero"]["knobs"]["subject_label"] = mode
            self.assertEqual(validate_recipe(r, b)["hero"]["knobs"]["subject_label"], mode)
        for invalid in (True, "", "invent a label"):
            r["hero"]["knobs"]["subject_label"] = invalid
            with self.assertRaises(ContractError):
                validate_recipe(r, b)
        self.assertEqual((b, q), before)

    def test_literal_validation_and_no_complete_role_collision(self):
        b, _ = fixture()
        for invalid in (None, False, "", " ", "x"*81, "River\nPaper", "River\tPaper", "!!!",
                        b["copy"]["headline"], b["actions"][0]["label"], b["evidence"][0]["title"]):
            with self.subTest(invalid=invalid):
                altered = deepcopy(b)
                altered["copy"]["hero_subject_label"] = invalid
                with self.assertRaises(ContractError):
                    validate_brief(altered)
        b["copy"]["hero_subject_label"] = "  River & Paper  "
        self.assertEqual(validate_brief(b)["copy"]["hero_subject_label"], "  River & Paper  ")

    def test_owner_intake_optional_absence_and_separate_proposal_binding(self):
        b, q = fixture()
        source = inspect_intake(b, requirements=q)
        self.assertEqual(source.status, "ready")
        self.assertEqual(source.brief["copy"], b["copy"])
        proposed = inspect_intake(b, requirements=q, origin="proposal")
        self.assertEqual(proposed.status, "proposal")
        approved = inspect_intake(b, requirements=q, origin="proposal", approval=proposed.binding)
        self.assertEqual(approved.status, "ready")
        changed = deepcopy(b)
        changed["copy"]["hero_subject_label"] = "River Paper Studio"
        stale = inspect_intake(changed, requirements=_req(changed), origin="proposal", approval=proposed.binding)
        self.assertEqual(stale.status, "stale_approval")
        self.assertNotEqual(stale.binding.brief_sha256, proposed.binding.brief_sha256)
        changed["copy"]["hero_subject_label"] = None
        incomplete = inspect_intake(changed)
        self.assertEqual(incomplete.status, "needs_owner_input")
        self.assertIn("brief.copy.hero_subject_label", incomplete.questions[0].paths)
        plain, req = fixture(label=False)
        old = inspect_intake(plain, requirements=req)
        self.assertEqual(old.status, "ready")
        self.assertNotIn("hero_subject_label", old.brief["copy"])

    def test_common_marker_free_or_role_marked_once_before_h1_or_omitted(self):
        b, q = fixture()
        for opt in ("", "<header><p>River <em>Paper</em></p></header>",
                    "<p class='dmh-label' data-role='subject-label'>River Paper</p>"):
            with self.subTest(opt=opt):
                result = semantic_check(b, artifact(b, before=opt), q)
                self.assertEqual(result["static_status"], "pass", result)
                self.assertFalse(result["verified_delivery"])
        b2, q2 = fixture(label=False)
        # Metadata title isn't a visible permission, and its standalone
        # display continues to trigger the old unapproved-copy review.
        result = semantic_check(b2, artifact(b2, before="<p>River Paper workshop</p>"), q2)
        self.assertEqual(result["static_status"], "UNKNOWN")
        self.assertTrue(any(x["code"] == "unmapped_copy" for x in result["review_required"]))

    def test_duplicates_wrong_regions_and_ordinary_text_not_silently_accepted(self):
        b, q = fixture()
        label = "<p>River Paper</p>"
        for fields in (
                {"before": label + label},
                {"before": label, "after": label},
                {"after": label},
                {"adjacent_extra": label},
                {"before": label, "adjacent_extra": label},
                {"outside": label},
                {"before": "<p>River Paper Studio</p>"}):
            with self.subTest(fields=fields):
                result = semantic_check(b, artifact(b, **fields), q)
                self.assertNotEqual(result["static_status"], "pass", result)
        # Legacy neutral UI labels cannot tile over a duplicated subject.
        tiled = deepcopy(q)
        tiled["copy"]["optional_ui_labels"] = ["River", "Paper"]
        result = semantic_check(b, artifact(b, before=label+label), tiled)
        self.assertEqual(result["static_status"], "fail")
        result = semantic_check(b, artifact(b, after=label), tiled)
        self.assertEqual(result["static_status"], "fail")
        self.assertIn("subject_label_role", codes(result))
        # A separate subject permission cannot become global neutral copy.
        duplicate_rule = deepcopy(q)
        duplicate_rule["copy"]["optional_ui_labels"] = ["River Paper"]
        self.assertIn("task_requirements", codes(semantic_check(b, artifact(b), duplicate_rule)))
        stale = deepcopy(q)
        stale["fixed_copy"].pop("hero_subject_label")
        self.assertIn("task_requirements", codes(semantic_check(b, artifact(b), stale)))

    def test_noninteractive_subject_role_including_enclosing_containers(self):
        b, q = fixture()
        label = "<p>River Paper</p>"
        valid = artifact(b, before=label)
        self.assertEqual(semantic_check(b, valid, q)["static_status"], "pass")
        for attribute in ("tabindex='0'", "tabindex='-1'", "contenteditable='true'",
                          "contenteditable='false'", "role='button'"):
            cases = {
                "label": valid.replace(label, "<p "+attribute+">River Paper</p>"),
                "child": valid.replace(label, "<p>River <span "+attribute+">Paper</span></p>"),
                "parent": valid.replace(label, "<div "+attribute+">"+label+"</div>"),
                "hero": valid.replace("<section id='dmh-hero'>", "<section id='dmh-hero' "+attribute+">"),
                "outside_hero_parent": valid.replace("<main>", "<main "+attribute+">"),
            }
            for position, changed in cases.items():
                with self.subTest(position=position, attribute=attribute):
                    self.assertNotEqual(changed, valid)
                    result = semantic_check(b, changed, q)
                    self.assertEqual(result["static_status"], "fail", result)
                    self.assertIn("subject_label_role", codes(result))
        # No general prohibition on attributes: the new role must actually
        # occur, and unrelated ordinary semantic content keeps old behavior.
        for active in (False, True):
            omitted, req = fixture(label=active)
            page = artifact(omitted).replace("<main>", "<main tabindex='0'>")
            self.assertEqual(semantic_check(omitted, page, req)["static_status"], "pass")
        unrelated = valid.replace("<p>Keep a useful record.</p>",
                                  "<p tabindex='0'>Keep a useful record.</p>")
        self.assertEqual(semantic_check(b, unrelated, q)["static_status"], "pass")
        outer_article = valid.replace("<main>", "<main><article>").replace("</main>", "</article></main>")
        self.assertEqual(semantic_check(b, outer_article, q)["static_status"], "pass")

    def test_locked_phrase_substrings_and_explicit_longer_neutral_label(self):
        b, _ = fixture()
        b["copy"]["headline"] = "River Paper offers a bookmark."
        b["copy"]["lead"] = "River Paper uses folded paper."
        q = _req(b)
        h = "<em>River Paper</em> offers a bookmark."
        l = "<span>River Paper</span> uses folded paper."
        # The subject inside longer required copy must not count as an extra
        # label, including a legitimate lead before the heading.
        for opt in ("", "<p>River Paper</p>"):
            result = semantic_check(b, artifact(b, before=opt, heading=h, lead=l, lead_before=True), q)
            self.assertEqual(result["static_status"], "pass", result)
        q["copy"]["optional_ui_labels"] = ["River Paper information"]
        result = semantic_check(b, artifact(b, before="<p><span>River Paper</span> information</p>"), q)
        self.assertEqual(result["static_status"], "pass", result)
        # A second apparent label in a larger neutral phrase assembled
        # from separate blocks is ambiguous, not globally erasable.
        a = artifact(b, before="<p>River Paper</p>",
                     after="<div><p>River Paper</p><p>information</p></div>")
        self.assertNotEqual(semantic_check(b, a, q)["static_status"], "pass")
        # Label before H1 cannot make an absent longer lead appear complete.
        a = artifact(b, before="<p>River Paper</p>", lead="uses folded paper.", lead_before=True)
        result = semantic_check(b, a, q)
        self.assertNotEqual(result["static_status"], "pass")

    def test_opted_in_korean_exact_coverage_and_escaped_text(self):
        b, q = fixture(locale="ko")
        result = semantic_check(b, artifact(b, before="<p>강가 종이</p>"), q)
        self.assertEqual(result["static_status"], "pass", result)
        self.assertEqual(result["font_observation"]["literal_text_scalars"], "measured_codepoints")
        self.assertEqual(result["font_observation"]["browser_loaded"], "UNOBSERVED")
        bad = deepcopy(b)
        bad["copy"]["hero_subject_label"] = "한"
        with self.assertRaises(ContractError):
            validate_brief(bad)
        b, _ = fixture()
        b["copy"]["hero_subject_label"] = "River & Paper"
        q = _req(b)
        result = semantic_check(b, artifact(b, before="<p>River &amp; Paper</p>"), q)
        self.assertEqual(result["static_status"], "pass", result)


if __name__ == "__main__":
    unittest.main()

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


if __name__ == "__main__":
    unittest.main()

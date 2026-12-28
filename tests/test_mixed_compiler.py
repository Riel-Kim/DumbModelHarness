"""Mixed evidence compiler tests on independent synthetic development briefs."""
from copy import deepcopy
from hashlib import sha256
from html import escape
import unittest

from dmh.checks import static_check
from dmh.compiler import compile_fragment, compile_page
from dmh.contract import ContractError, validate_recipe
from dmh.evaluation import semantic_check
from dmh.font_css import font_style_block
from dmh.project import END_MARKER, START_MARKER, ProjectScopeError, stage_project
from test_compiler import _Markup, _brief, _recipe


def mixed_fixture(ko=False):
    """Original fictional tactile paper archive, metadata-only images."""
    b = {
        "schema": "dmh.brief.v1", "id": "paper-archive-study", "locale": "en",
        "goal": "Introduce an imaginary paper material archive.",
        "subject": "Paper archive", "audience": "Curious readers",
        "copy": {
            "headline": "The ways paper holds a story.",
            "lead": "Browse three original examples and three short notes.",
            "adjacent_heading": "A small collection",
            "adjacent_lead": "Look at the samples and read the notes in order.",
        },
        "actions": [{"id": "browse", "label": "Browse the archive", "href": "#dmh-adjacent"}],
        "assets": [], "evidence": [],
        "constraints": {"allow_media": True, "tone": "quiet editorial", "preserve_marker_scope": True},
    }
    items = [
        ("a", "Folded corner", "A folded section of a fictional paper sample.", "01", "fold"),
        ("b", "A curved edge", "An original illustrated paper edge.", "02", "curve"),
        ("c", "Keep a note", "A note can describe a material without a picture.", "03", None),
        ("d", "Look again", "Record an impression before choosing another sample.", "04", "unused"),
        ("e", "A narrow ribbon", "A portrait-format original paper ribbon.", "05", "ribbon"),
        ("f", "Remember the form", "Keep the description beside the record.", "06", None),
    ]
    if ko:
        b.update(locale="ko", goal="가상의 종이 자료를 소개합니다.", subject="종이 기록",
                 audience="종이 자료에 관심 있는 사람")
        b["copy"] = {"headline": "종이에 남은 여러 가지 이야기",
                     "lead": "세 가지 그림과 세 가지 짧은 기록을 살펴보세요.",
                     "adjacent_heading": "작은 자료 모음",
                     "adjacent_lead": "그림과 기록을 순서대로 살펴보세요."}
        b["actions"][0]["label"] = "자료 살펴보기"
        b["constraints"]["font_pack"] = "ko_wanted_variable"
        items = [
            ("a", "접은 모서리", "종이 모서리를 표현한 그림입니다.", "01", "fold"),
            ("b", "곡선의 끝", "종이의 곡선을 표현한 그림입니다.", "02", "curve"),
            ("c", "작은 기록", "그림 없이도 종이의 특징을 기록합니다.", "03", None),
            ("d", "다시 살펴보기", "자료에 대한 느낌을 짧게 적어 봅니다.", "04", "unused"),
            ("e", "종이 띠", "세로로 긴 종이 띠를 표현한 그림입니다.", "05", "ribbon"),
            ("f", "형태 기억하기", "자료와 설명을 함께 기록합니다.", "06", None),
        ]
    for key, title, body, label, aid in items:
        b["evidence"].append({"id": key, "title": title, "body": body,
                               "label": label, "asset_id": aid})
        if aid is not None:
            w, h = {"fold": (1000, 840), "curve": (1240, 700),
                    "ribbon": (800, 1200), "unused": (900, 900)}[aid]
            b["assets"].append({"id": aid, "path": f"assets/{aid}.webp",
                                "alt": title + (" 그림" if ko else " illustration"),
                                "license": "Original fictional metadata fixture",
                                "width": w, "height": h, "focal_x": .5, "focal_y": .5})
    r = _recipe(b, adjacent_layout="evidence_grid", adjacent_variant="mixed")
    r["adjacent"]["image_evidence_ids"] = ["a", "b", "e"]
    r["adjacent"]["knobs"] = {"columns": 3, "gap_px": 20, "feature_weight": 1}
    if ko:
        r["theme"]["font_pair"] = "ko_wanted_variable"
    r["treatments"] = [
        {"id": "subject_slot", "target": "adjacent", "knobs": {}},
        {"id": "quiet_seam", "target": "adjacent", "knobs": {}},
    ]
    req = {
        "schema": "dmh.task-requirements.v1", "brief_id": b["id"],
        "scope": {"artifact": "single_static_html_with_local_rasters",
                  "entry": "index.html", "hero_anchor": "dmh-hero",
                  "adjacent_anchor": "dmh-adjacent",
                  "shared_static_profile": "static-local-raster-r1",
                  "protected_original": "brief_and_asset_pack"},
        "fixed_copy": deepcopy(b["copy"]),
        "copy": {"policy": "exact_normalized_supplied_text",
                 "headings": "one_required_h1_hero_and_h2_adjacent",
                 "actions": "all_once_hero_in_supplied_order",
                 "evidence": "complete_once_adjacent_in_supplied_order",
                 "other_copy": "no_extra_factual_claims",
                 "hero_fact_excerpt_ids": [], "optional_ui_labels": []},
        "media": {"hero": {"required": [], "optional": [], "max": 0},
                  "evidence": [
                      {"id": item["id"],
                       "required": [item["asset_id"]] if item["id"] in ("a", "b", "e") else [],
                       "optional": [item["asset_id"]] if item["id"] == "d" else [],
                       "max": 1 if item["asset_id"] is not None else 0}
                      for item in b["evidence"]
                  ]},
    }
    if ko:
        req["scope"].update(artifact="single_static_html_with_local_rasters_and_pinned_fonts",
                            shared_static_profile="static-local-raster-font-r1",
                            font_pack="ko_wanted_variable")
    return b, r, req


def observed_rows(markup):
    rows = []
    for tag, attrs in markup.tags:
        if tag == "div" and "dmh-mixed-row" in (attrs.get("class") or "").split():
            rows.append({"class": attrs["class"], "style": attrs["style"], "ids": [], "images": []})
        elif rows and tag == "article" and attrs.get("data-role") == "evidence":
            rows[-1]["ids"].append(attrs["data-evidence-id"])
        elif rows and tag == "img":
            rows[-1]["images"].append(attrs["data-asset-id"])
    return rows


class MixedCompilerTests(unittest.TestCase):
    def test_ordered_exact_mixed_runs_no_placeholders_and_locked_roles(self):
        for ko in (False, True):
            with self.subTest(ko=ko):
                b, r, req = mixed_fixture(ko)
                before = deepcopy((b, r, req))
                html = compile_page(b, r)
                self.assertEqual(html, compile_page(b, r))
                self.assertEqual(before, (b, r, req))
                tags = _Markup(html)
                rows = observed_rows(tags)
                self.assertEqual([x["ids"] for x in rows], [["a", "b"], ["c", "d"], ["e"], ["f"]])
                self.assertEqual([x["images"] for x in rows], [["fold", "curve"], [], ["ribbon"], []])
                for row, cols in zip(rows, (2, 2, 1, 1), strict=True):
                    self.assertIn(f"--dmh-mixed-row-cols:{cols};", row["style"])
                self.assertIn("dmh-mixed-row-single", rows[2]["class"].split())
                self.assertIn("dmh-mixed-row-single", rows[3]["class"].split())
                self.assertIn("--dmh-mixed-single-ratio:0.666667;", rows[2]["style"])
                self.assertNotIn("--dmh-mixed-single-ratio", rows[3]["style"])
                self.assertEqual([a["data-evidence-id"] for _, a in tags.role("evidence")],
                                 [item["id"] for item in b["evidence"]])
                self.assertEqual([a["data-asset-id"] for _, a in tags.role("image")],
                                 ["fold", "curve", "ribbon"])
                self.assertNotIn("assets/unused.webp", html)
                known = {asset["id"]: asset for asset in b["assets"]}
                for _, a in tags.role("image"):
                    item = known[a["data-asset-id"]]
                    self.assertEqual((a["src"], a["alt"], a["width"], a["height"]),
                                     (item["path"], item["alt"], str(item["width"]), str(item["height"])))
                self.assertEqual([a["href"] for _, a in tags.role("action")], ["#dmh-adjacent"])
                self.assertEqual(len(tags.named("h1")), 1)
                self.assertEqual(len(tags.named("h2")), 1)
                self.assertEqual(len(tags.named("h3")), 6)
                for item in b["evidence"]:
                    for field in ("title", "label", "body"):
                        self.assertIn(escape(item[field], quote=True), html)
                self.assertEqual(tags.named("script"), [])
                self.assertEqual(tags.named("svg"), [])
                self.assertNotIn("object-fit:cover;", html)
                self.assertIn("object-fit:contain;", html)
                self.assertIn("--dmh-mixed-gap:20px;", tags.named("main")[0]["style"])
                for token in ("repeat(var(--dmh-mixed-row-cols),minmax(0,1fr))",
                              "clamp(240px,33vw,420px)",
                              "calc(var(--dmh-mixed-single-height) * var(--dmh-mixed-single-ratio))",
                              "grid-template-columns:minmax(0,.38fr) minmax(0,.62fr)",
                              "@media (max-width:740px)"):
                    self.assertIn(token, html)
                own = static_check(b, r, html)
                common = semantic_check(b, html, req)
                for result in (own, common):
                    self.assertEqual(result["static_status"], "pass", result)
                    self.assertEqual(result["rendered"], "UNOBSERVED")
                if ko:
                    self.assertEqual(html.split("</head>", 1)[0].count(
                        font_style_block("ko_wanted_variable")), 1)

    def test_count_aware_runs_and_text_first(self):
        b, r, _ = mixed_fixture()
        # Different order in a new synthetic brief, never reorder by modality.
        order = ["c", "a", "b", "e", "d", "f"]
        lookup = {x["id"]: x for x in b["evidence"]}
        b["evidence"] = [lookup[i] for i in order]
        r["adjacent"]["evidence_ids"] = order
        r["adjacent"]["image_evidence_ids"] = ["a", "b", "e"]
        for columns, expected in (
            (2, [["c"], ["a", "b"], ["e"], ["d", "f"]]),
            (3, [["c"], ["a", "b", "e"], ["d", "f"]]),
        ):
            r["adjacent"]["knobs"]["columns"] = columns
            html = compile_page(b, r)
            rows = observed_rows(_Markup(html))
            self.assertEqual([x["ids"] for x in rows], expected)
            self.assertEqual([i for row in rows for i in row["ids"]], order)
            self.assertEqual([i for row in rows for i in row["images"]], ["fold", "curve", "ribbon"])
            for row in rows:
                self.assertIn("--dmh-mixed-row-cols:" + str(len(row["ids"])) + ";", row["style"])
            self.assertEqual(len(_Markup(html).named("img")), 3)

    def test_mixed_only_standalone_marker_boundary(self):
        b, r, _ = mixed_fixture()
        checked = validate_recipe(r, b)
        source = (b'<!doctype html><html><head><title>Original</title></head><body>'
                  + START_MARKER + b'<p>old region</p>' + END_MARKER + b'</body></html>')
        original = sha256(source).hexdigest()
        with self.assertRaisesRegex(ContractError, "mixed evidence grid requires a standalone"):
            compile_fragment(b, checked)
        with self.assertRaisesRegex(ProjectScopeError, "standalone"):
            stage_project(source, expected_source_sha256=original, brief=b, recipe=checked)
        self.assertEqual(sha256(source).hexdigest(), original)

    def test_invalid_mask_or_cross_variant_fields_are_refused(self):
        b, r, _ = mixed_fixture()
        for ids in ([], ["b", "a"], ["a", "a"], ["c"], ["a", "unknown"]):
            candidate = deepcopy(r)
            candidate["adjacent"]["image_evidence_ids"] = ids
            with self.assertRaises(ContractError):
                compile_page(b, candidate)
        invalid = deepcopy(r)
        invalid["adjacent"]["knobs"]["feature_weight"] = 1.8
        with self.assertRaises(ContractError):
            compile_page(b, invalid)
        invalid = deepcopy(r)
        invalid["adjacent"]["variant"] = "text"
        with self.assertRaises(ContractError):
            compile_page(b, invalid)

    def test_existing_old_grid_and_fragment_have_no_mixed_styles(self):
        b = _brief()
        r = _recipe(b, adjacent_layout="evidence_grid", adjacent_variant="text")
        html = compile_page(b, r)
        fragment = compile_fragment(b, r)
        for output in (html, fragment):
            self.assertNotIn("dmh-mixed-grid", output)
            self.assertNotIn("--dmh-mixed-gap", output)
        self.assertIn("dmh-evidence-grid", html)

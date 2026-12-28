"""Focused first-slice contract tests. No network or target-project execution."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from dmh.contract import (
    ContractError,
    MAX_JSON_BYTES,
    contrast_ratio,
    load_brief,
    load_recipe,
    validate_brief,
    validate_recipe,
)


def brief_fixture() -> dict:
    return {
        "schema": "dmh.brief.v1",
        "id": "small-studio",
        "locale": "ko",
        "goal": "독립적인 자료 모음 소개",
        "subject": "손으로 만든 종이",
        "audience": "편집과 재료에 관심 있는 사람",
        "copy": {
            "headline": "작은 종이, 큰 가능성",
            "lead": "직접 만든 자료를 차분하게 소개합니다.",
            "adjacent_heading": "종이의 세 가지 특징",
            "adjacent_lead": "샘플 노트를 읽고 재료를 비교할 수 있습니다.",
        },
        "actions": [
            {"id": "explore", "label": "재료 기록 보기", "href": "#dmh-adjacent"},
            {"id": "home", "label": "처음으로", "href": "#dmh-hero"},
        ],
        "assets": [
            {
                "id": "paper-one", "path": "assets/종이-1.webp",
                "alt": "직접 만든 흰 종이의 표면", "license": "Original sample",
                "width": 900, "height": 600, "focal_x": 0.35, "focal_y": 0.5,
            },
            {
                "id": "paper-two", "path": "assets/paper/two.PNG",
                "alt": "회색 종이 표면", "license": "Original sample",
                "width": 1000, "height": 800, "focal_x": 0.5, "focal_y": 0.4,
            },
        ],
        "evidence": [
            {"id": "fiber", "title": "섬유", "body": "표면 질감을 관찰한 기록",
             "asset_id": "paper-one", "label": "01"},
            {"id": "surface", "title": "표면", "body": "밝은 색과 어두운 색 샘플",
             "asset_id": "paper-two"},
        ],
        "constraints": {
            "allow_media": True, "tone": "calm", "preserve_marker_scope": True,
        },
    }


def recipe_fixture() -> dict:
    return {
        "schema": "dmh.recipe.v1",
        "brief_id": "small-studio",
        "hero": {"layout": "axis_stack", "variant": "text", "media_id": None,
                 "action_ids": ["explore", "home"], "knobs": {}},
        "adjacent": {"layout": "ruled_ledger", "variant": "text",
                     "evidence_ids": ["fiber", "surface"], "knobs": {}},
        "theme": {
            "palette": {
                "canvas": "#f7f4ed", "surface": "#FFFFFF", "ink": "#181715",
                "muted": "#3e4a47", "accent": "#26503b",
                "accent_ink": "#ffffff", "border": "#cdc7ba",
            },
            "font_pair": "system_editorial", "density": "calm",
        },
        "treatments": [
            {"id": "editorial_type", "target": "hero", "knobs": {}},
            {"id": "quiet_seam", "target": "adjacent", "knobs": {}},
        ],
    }


class BriefContractTests(unittest.TestCase):
    def test_exact_unicode_copy_optional_label_and_no_mutation(self):
        b = brief_fixture()
        b["copy"]["headline"] = "  예쁜 종이 & 색감 < 3  "
        b["copy"]["lead"] = "한글\u0301\n둘째 줄\t공백!"  # combining mark, plain-text separators
        original = copy.deepcopy(b)
        out = validate_brief(b)
        self.assertEqual(b, original)
        self.assertEqual(out["copy"], original["copy"])
        self.assertEqual(out["actions"], original["actions"])
        self.assertEqual(out["evidence"][1]["label"], "")
        self.assertNotIn("label", b["evidence"][1])
        out["copy"]["headline"] = "다른 문자열"
        out["assets"][0]["alt"] = "다른 설명"
        self.assertEqual(b, original)

    def test_long_korean_within_limit_not_word_count_restricted(self):
        b = brief_fixture()
        b["copy"]["headline"] = "한" * 200
        self.assertEqual(validate_brief(b)["copy"]["headline"], "한" * 200)
        b["copy"]["headline"] += "글" * 41
        with self.assertRaises(ContractError):
            validate_brief(b)

    def test_empty_action_and_asset_inventory_valid(self):
        b = brief_fixture()
        b["actions"] = []
        b["assets"] = []
        b["constraints"]["allow_media"] = False
        b["evidence"][0]["asset_id"] = None
        b["evidence"][1]["asset_id"] = None
        out = validate_brief(b)
        self.assertEqual(out["actions"], [])
        self.assertEqual(out["assets"], [])
        self.assertEqual(len(out["evidence"]), 2)

    def test_required_copy_and_goal_nonempty(self):
        for path in ("goal", "subject", "headline", "adjacent_heading"):
            with self.subTest(path=path):
                b = brief_fixture()
                target = b["copy"] if path in b["copy"] else b
                target[path] = " \n "
                with self.assertRaises(ContractError):
                    validate_brief(b)

    def test_scope_must_be_true_not_integer(self):
        for bad in [False, 1, "true", None]:
            with self.subTest(bad=bad):
                b = brief_fixture()
                b["constraints"]["preserve_marker_scope"] = bad
                with self.assertRaises(ContractError):
                    validate_brief(b)

    def test_locale_id_schema_and_strict_unknown_keys(self):
        for key, value in (
            ("locale", "jp"), ("id", "Bad_Id"), ("id", "a" * 65),
            ("schema", "dmh.brief.v2"), ("extra", "unexpected"),
        ):
            with self.subTest(key=key,value=value):
                b = brief_fixture()
                b[key] = value
                with self.assertRaises(ContractError):
                    validate_brief(b)
        b = brief_fixture()
        b["copy"]["extra"] = "unexpected"
        with self.assertRaises(ContractError):
            validate_brief(b)

    def test_untrusted_asset_paths_and_unsupported_formats(self):
        for path in (
            "/assets/a.png", "assets//a.png", "assets/../a.png",
            "assets/./a.png", "assets/%2e%2e/a.png", "assets\\x.png",
            "https://example.invalid/a.png", "assets/x.png?x=1",
            "assets/dir/a.png#part", "assets/x.svg", "assets/a.gif",
            "assets/a.avif", "assets/a.txt", "assets/.hidden.png",
            "assets/NUL.png", "assets/folder/CON.webp", "assets/x.png\n",
            "assets/C:/x.png", "asset/x.png",
        ):
            with self.subTest(path=path):
                b = brief_fixture()
                b["assets"][0]["path"] = path
                with self.assertRaises(ContractError):
                    validate_brief(b)

    def test_asset_metadata_bounds_and_types(self):
        for key, bad in (
            ("width", True), ("height", 0), ("width", 1.5),
            ("height", 100_000), ("focal_x", float("nan")),
            ("focal_y", float("inf")), ("focal_y", -0.1),
            ("focal_x", "0.1"), ("license", ""),
        ):
            with self.subTest(key=key,bad=bad):
                b = brief_fixture()
                b["assets"][0][key] = bad
                with self.assertRaises(ContractError):
                    validate_brief(b)
        b = brief_fixture()
        b["assets"][0]["width"] = 16000
        b["assets"][0]["height"] = 16000
        with self.assertRaises(ContractError):
            validate_brief(b)

    def test_duplicate_ids_and_case_insensitive_path_alias(self):
        for field in ("assets", "actions", "evidence"):
            with self.subTest(field=field):
                b = brief_fixture()
                b[field].append(copy.deepcopy(b[field][0]))
                with self.assertRaises(ContractError):
                    validate_brief(b)
        b = brief_fixture()
        b["assets"][1]["path"] = "ASSETS/paper/two.png"
        with self.assertRaises(ContractError):
            validate_brief(b)
        b = brief_fixture()
        b["assets"][1]["path"] = "assets/종이-1.WEBP"
        with self.assertRaises(ContractError):
            validate_brief(b)

    def test_unauthorized_action_and_dangling_asset(self):
        for bad in ("https://example.invalid", "#elsewhere", "javascript:alert(1)", "/buy"):
            with self.subTest(bad=bad):
                b = brief_fixture()
                b["actions"][0]["href"] = bad
                with self.assertRaises(ContractError):
                    validate_brief(b)
        b = brief_fixture()
        b["evidence"][0]["asset_id"] = "unknown-asset"
        with self.assertRaises(ContractError):
            validate_brief(b)

    def test_control_and_surrogate_rejected_without_rewriting_text(self):
        for bad in ("고양이\u0000", "x\u0085y", "bad\ud800", "line\rbreak"):
            with self.subTest(bad=repr(bad)):
                b = brief_fixture()
                b["copy"]["headline"] = bad
                with self.assertRaises(ContractError):
                    validate_brief(b)


class RecipeContractTests(unittest.TestCase):
    def test_defaults_copy_and_input_identity(self):
        b, r = brief_fixture(), recipe_fixture()
        prior_b, prior_r = copy.deepcopy(b), copy.deepcopy(r)
        out = validate_recipe(r, b)
        self.assertEqual(out["hero"]["knobs"], {
            "text_width": 0.60, "stage_height": 0.78, "content_align": "center",
        })
        self.assertEqual(out["adjacent"]["knobs"], {"label_weight": 0.33, "row_pad_px": 24})
        self.assertEqual(out["theme"]["palette"]["surface"], "#ffffff")
        self.assertEqual(r, prior_r)
        self.assertEqual(b, prior_b)
        out["hero"]["action_ids"].clear()
        out["treatments"][0]["knobs"]["bad"] = "not in input"
        self.assertEqual(r, prior_r)

    def test_valid_image_split_and_image_grid(self):
        b, r = brief_fixture(), recipe_fixture()
        r["hero"].update(layout="split", variant="image", media_id="paper-one")
        r["adjacent"].update(layout="evidence_grid", variant="image",
                             knobs={"columns": 3, "feature_weight": 1.5})
        r["treatments"] = [
            {"id": "subject_slot", "target": "hero", "knobs": {}},
            {"id": "subject_slot", "target": "adjacent", "knobs": {}},
            {"id": "ink_outline", "target": "adjacent", "knobs": {}},
        ]
        out = validate_recipe(r, b)
        self.assertEqual(out["hero"]["media_id"], "paper-one")
        self.assertEqual(out["hero"]["knobs"]["media_aspect"], 1.4)
        self.assertEqual(out["adjacent"]["knobs"], {
            "columns": 3, "gap_px": 20, "feature_weight": 1.5,
        })

    def test_facts_and_no_asset_use_true_evidence(self):
        b, r = brief_fixture(), recipe_fixture()
        b["constraints"]["allow_media"] = False
        for e in b["evidence"]:
            e["asset_id"] = None
        b["assets"] = []
        r["hero"].update(layout="split", variant="facts", media_id=None)
        r["adjacent"]["variant"] = "facts"
        self.assertEqual(validate_recipe(r, b)["hero"]["variant"], "facts")

    def test_no_evidence_truthful_copy_split_only(self):
        b, r = brief_fixture(), recipe_fixture()
        b["evidence"] = []
        b["assets"] = []
        r["adjacent"]["evidence_ids"] = []
        for layout in ("ruled_ledger", "evidence_grid"):
            r["adjacent"].update(layout=layout, variant="text", knobs={})
            with self.assertRaises(ContractError):
                validate_recipe(r, b)
        r["adjacent"].update(layout="split", variant="text", knobs={})
        self.assertEqual(validate_recipe(r, b)["adjacent"]["evidence_ids"], [])
        b["copy"]["adjacent_lead"] = ""
        with self.assertRaises(ContractError):
            validate_recipe(r, b)

    def test_missing_lead_for_split_text_rejected(self):
        b, r = brief_fixture(), recipe_fixture()
        b["copy"]["lead"] = ""
        r["hero"]["layout"] = "split"
        with self.assertRaises(ContractError):
            validate_recipe(r, b)

    def test_all_evidence_and_actions_preserved_exact_order(self):
        for region, field, bad in (
            ("hero", "action_ids", ["home"]),
            ("hero", "action_ids", ["home", "explore"]),
            ("hero", "action_ids", ["explore", "explore"]),
            ("hero", "action_ids", ["explore", "unknown"]),
            ("adjacent", "evidence_ids", ["fiber"]),
            ("adjacent", "evidence_ids", ["surface", "fiber"]),
            ("adjacent", "evidence_ids", ["fiber", "fiber"]),
            ("adjacent", "evidence_ids", ["fiber", "unknown"]),
        ):
            with self.subTest(region=region,field=field,bad=bad):
                b, r = brief_fixture(), recipe_fixture()
                r[region][field] = bad
                with self.assertRaises(ContractError):
                    validate_recipe(r, b)

    def test_valid_empty_actions_preserved(self):
        b, r = brief_fixture(), recipe_fixture()
        b["actions"] = []
        r["hero"]["action_ids"] = []
        self.assertEqual(validate_recipe(r, b)["hero"]["action_ids"], [])

    def test_invalid_knobs_disallow_boolean_nonfinite_and_css(self):
        for knobs in (
            {"text_width": True}, {"text_width": float("nan")},
            {"text_width": float("inf")}, {"text_width": "60%"},
            {"stage_height": 1.01}, {"content_align": "end"},
            {"transform": "rotate(10deg)"}, {"text_width": 0.1},
        ):
            with self.subTest(knobs=knobs):
                b, r = brief_fixture(), recipe_fixture()
                r["hero"]["knobs"] = knobs
                with self.assertRaises(ContractError):
                    validate_recipe(r, b)
        for columns in [True, 2.5, 4, "2"]:
            with self.subTest(columns=columns):
                b, r = brief_fixture(), recipe_fixture()
                r["adjacent"].update(layout="evidence_grid", knobs={"columns": columns})
                with self.assertRaises(ContractError):
                    validate_recipe(r, b)

    def test_invalid_variants_media_reference_and_constraints(self):
        b, r = brief_fixture(), recipe_fixture()
        r["hero"]["media_id"] = "paper-one"  # text variant cannot silently use media
        with self.assertRaises(ContractError):
            validate_recipe(r, b)
        r["hero"].update(variant="image", media_id="unknown")
        with self.assertRaises(ContractError):
            validate_recipe(r, b)
        r["hero"]["media_id"] = "paper-one"
        b["constraints"]["allow_media"] = False
        with self.assertRaises(ContractError):
            validate_recipe(r, b)
        b["constraints"]["allow_media"] = True
        b["assets"][0]["alt"] = ""
        with self.assertRaises(ContractError):
            validate_recipe(r, b)
        b, r = brief_fixture(), recipe_fixture()
        r["adjacent"]["variant"] = "image"  # ruled ledger does not support image
        with self.assertRaises(ContractError):
            validate_recipe(r, b)
        r["adjacent"].update(layout="evidence_grid", variant="image", knobs={})
        b["evidence"][1]["asset_id"] = None
        with self.assertRaises(ContractError):
            validate_recipe(r, b)

    def test_treatments_target_combinations_and_duplicate(self):
        for treatments in (
            [{"id": "quiet_seam", "target": "hero", "knobs": {}}],
            [{"id": "subject_slot", "target": "hero", "knobs": {}}],
            [{"id": "editorial_type", "target": "hero", "knobs": {"css": "x"}}],
            [{"id": "unknown", "target": "hero", "knobs": {}}],
            [{"id": "ink_outline", "target": "hero", "knobs": {}}],
            [{"id": "editorial_type", "target": "hero", "knobs": {}},
             {"id": "editorial_type", "target": "hero", "knobs": {}}],
        ):
            with self.subTest(treatments=treatments):
                b, r = brief_fixture(), recipe_fixture()
                r["treatments"] = treatments
                with self.assertRaises(ContractError):
                    validate_recipe(r, b)

    def test_palette_validation_all_required_text_pairs(self):
        self.assertAlmostEqual(contrast_ratio("#ffffff", "#000000"), 21.0)
        self.assertAlmostEqual(contrast_ratio("#666666", "#666666"), 1.0)
        for key, bad in (
            ("ink", "#ffffff"), ("muted", "#eeeeee"),
            ("accent_ink", "#26503b"), ("accent", "#ffffff"),
            ("canvas", "white"), ("border", "#123"), ("ink", "#12345678"),
        ):
            with self.subTest(key=key,bad=bad):
                b, r = brief_fixture(), recipe_fixture()
                r["theme"]["palette"][key] = bad
                with self.assertRaises(ContractError):
                    validate_recipe(r,b)

    def test_schema_brief_identity_and_nested_unknown_fields(self):
        for key,bad in (("schema","dmh.recipe.v2"),("brief_id","other")):
            with self.subTest(key=key,bad=bad):
                b,r=brief_fixture(),recipe_fixture()
                r[key]=bad
                with self.assertRaises(ContractError):
                    validate_recipe(r,b)
        b,r=brief_fixture(),recipe_fixture()
        r["hero"]["raw_html"]="<p>foreign text</p>"
        with self.assertRaises(ContractError):
            validate_recipe(r,b)


class LoaderTests(unittest.TestCase):
    def test_load_utf8_roundtrip_and_recipe_defaults(self):
        b, r = brief_fixture(), recipe_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            bp, rp = Path(tmp) / "brief.json", Path(tmp) / "recipe.json"
            bp.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            rp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            loaded = load_brief(bp)
            self.assertEqual(loaded["copy"], b["copy"])
            self.assertEqual(load_recipe(rp, loaded), validate_recipe(r,b))

    def test_loader_reject_duplicate_key_nonfinite_invalid_utf8_and_too_large(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "brief.json"
            payloads = [
                b'{"schema":"dmh.brief.v1","schema":"dmh.brief.v1"}',
                b'{"x":NaN}',
                b'{"x":Infinity}',
                b"\xff",
                b"[" + b" " * MAX_JSON_BYTES + b"]",
            ]
            for payload in payloads:
                with self.subTest(payload_size=len(payload)):
                    p.write_bytes(payload)
                    with self.assertRaises(ContractError):
                        load_brief(p)

    def test_loader_missing_document_reports_contract_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ContractError):
                load_brief(Path(tmp) / "absent.json")


if __name__ == "__main__":
    unittest.main()

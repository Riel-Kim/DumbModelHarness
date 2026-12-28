"""Focused first-slice contract tests. No network or target-project execution."""
from __future__ import annotations

import copy
import hashlib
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


class IntroPanoramaContractTests(unittest.TestCase):
    @staticmethod
    def _inputs(width=1800, height=900):
        b, r = brief_fixture(), recipe_fixture()
        b["assets"][0].update(width=width, height=height)
        r["hero"].update(layout="intro_panorama", variant="image", media_id="paper-one")
        return b, r

    def test_panorama_defaults_explicit_equivalence_and_no_mutation(self):
        b, r = self._inputs()
        defaults = {"intro_mode": "split_decision", "wrap_width": 0.90, "intro_gap_px": 36}
        original_b, original_r = copy.deepcopy(b), copy.deepcopy(r)
        result = validate_recipe(r, b)
        self.assertEqual(result["hero"], {
            "layout": "intro_panorama", "variant": "image", "media_id": "paper-one",
            "action_ids": ["explore", "home"], "knobs": defaults,
        })
        self.assertEqual(b, original_b)
        self.assertEqual(r, original_r)
        r["hero"]["knobs"] = defaults.copy()
        self.assertEqual(validate_recipe(r, b), result)
        self.assertEqual(validate_recipe(result, b), result)
        result["hero"]["knobs"]["wrap_width"] = 0.87
        self.assertEqual(r["hero"]["knobs"], defaults)

    def test_panorama_both_modes_and_nonempty_split_lead(self):
        for mode in ("center", "split_decision"):
            with self.subTest(mode=mode):
                b, r = self._inputs()
                r["hero"]["knobs"] = {"intro_mode": mode, "wrap_width": 0.87, "intro_gap_px": 32}
                self.assertEqual(validate_recipe(r, b)["hero"]["knobs"], r["hero"]["knobs"])
                self.assertEqual(validate_brief(b)["copy"], b["copy"])
        for lead in ("", " \n\t "):
            b, r = self._inputs()
            b["copy"]["lead"] = lead
            with self.subTest(lead=repr(lead), mode="default_split_decision"):
                with self.assertRaisesRegex(ContractError, "recipe.hero.knobs.intro_mode"):
                    validate_recipe(r, b)
            r["hero"]["knobs"] = {"intro_mode": "center"}
            b["actions"] = []
            r["hero"]["action_ids"] = []
            out = validate_recipe(r, b)
            self.assertEqual(out["hero"]["action_ids"], [])
            self.assertEqual(out["hero"]["knobs"]["intro_mode"], "center")

    def test_panorama_exact_declared_aspect_envelope_inclusive(self):
        for width, height in ((1650, 1000), (2800, 1000), (33, 20), (14, 5), (1800, 900)):
            with self.subTest(width=width, height=height):
                b, r = self._inputs(width, height)
                self.assertEqual(validate_recipe(r, b)["hero"]["media_id"], "paper-one")
        for width, height in ((1649, 1000), (2801, 1000), (1000, 1000), (600, 900)):
            with self.subTest(width=width, height=height):
                b, r = self._inputs(width, height)
                with self.assertRaisesRegex(ContractError, "recipe.hero.media_id"):
                    validate_recipe(r, b)
        # The narrow envelope belongs to this hero, not the whole asset
        # inventory or the pre-existing flexible split and axis geometries.
        b, r = self._inputs(1200, 900)
        for layout in ("axis_stack", "split"):
            with self.subTest(layout=layout):
                r["hero"]["layout"] = layout
                self.assertEqual(validate_recipe(r, b)["hero"]["media_id"], "paper-one")

    def test_panorama_requires_real_declaration_and_meaningful_alt(self):
        for variant in ("text", "facts"):
            b, r = self._inputs()
            r["hero"].update(variant=variant, media_id=None)
            with self.subTest(variant=variant):
                with self.assertRaisesRegex(ContractError, "recipe.hero.variant"):
                    validate_recipe(r, b)
        for bad in (None, "unknown"):
            b, r = self._inputs()
            r["hero"]["media_id"] = bad
            with self.subTest(media_id=bad):
                with self.assertRaisesRegex(ContractError, "recipe.hero.media_id"):
                    validate_recipe(r, b)
        for alt in ("", " \t "):
            b, r = self._inputs()
            b["assets"][0]["alt"] = alt
            with self.subTest(alt=repr(alt)):
                with self.assertRaisesRegex(ContractError, "recipe.hero.media_id"):
                    validate_recipe(r, b)
        b, r = self._inputs()
        b["constraints"]["allow_media"] = False
        with self.assertRaisesRegex(ContractError, "recipe.hero.variant"):
            validate_recipe(r, b)

    def test_panorama_keeps_existing_raster_and_dimension_contract(self):
        for path in ("assets/a.png", "assets/a.jpg", "assets/a.JPEG", "assets/a.webp"):
            b, r = self._inputs()
            b["assets"][0]["path"] = path
            with self.subTest(path=path):
                self.assertEqual(validate_recipe(r, b)["hero"]["media_id"], "paper-one")
                self.assertEqual(validate_brief(b)["assets"][0]["path"], path)
        for path in ("assets/a.svg", "assets/../a.webp", "https://example.invalid/a.png"):
            b, r = self._inputs()
            b["assets"][0]["path"] = path
            with self.subTest(path=path):
                with self.assertRaisesRegex(ContractError, "brief.assets"):
                    validate_recipe(r, b)
        for key, bad in (("width", True), ("height", 0), ("width", 16385), ("height", 1.5)):
            b, r = self._inputs()
            b["assets"][0][key] = bad
            with self.subTest(key=key, bad=bad):
                with self.assertRaisesRegex(ContractError, "brief.assets"):
                    validate_recipe(r, b)

    def test_panorama_knob_types_bounds_and_no_unused_controls(self):
        for width, gap in ((0.84, 24), (0.94, 64)):
            b, r = self._inputs()
            r["hero"]["knobs"] = {"intro_mode": "center", "wrap_width": width, "intro_gap_px": gap}
            self.assertEqual(validate_recipe(r, b)["hero"]["knobs"], r["hero"]["knobs"])
        for knobs in (
            {"intro_mode": "start"}, {"intro_mode": True},
            {"wrap_width": True}, {"wrap_width": float("inf")},
            {"wrap_width": float("nan")}, {"wrap_width": "90%"},
            {"wrap_width": 0.839}, {"wrap_width": 0.941},
            {"intro_gap_px": 23}, {"intro_gap_px": 65},
            {"intro_gap_px": 36.0}, {"intro_gap_px": True},
            {"intro_gap_px": "36"}, {"title_weight": 0.56}, {"media_aspect": 2.0},
        ):
            with self.subTest(knobs=knobs):
                b, r = self._inputs()
                r["hero"]["knobs"] = knobs
                with self.assertRaisesRegex(ContractError, "recipe.hero.knobs"):
                    validate_recipe(r, b)

    def test_panorama_same_action_evidence_scope_and_treatment_rules(self):
        b, r = self._inputs()
        r["treatments"] += [{"id": "subject_slot", "target": "hero", "knobs": {}}]
        self.assertEqual(validate_recipe(r, b)["treatments"], r["treatments"])
        for treatment in ("ink_outline", "quiet_seam"):
            with self.subTest(treatment=treatment):
                b, r = self._inputs()
                r["treatments"] = [{"id": treatment, "target": "hero", "knobs": {}}]
                with self.assertRaisesRegex(ContractError, "recipe.treatments"):
                    validate_recipe(r, b)
        for region, field, ids in (
            ("hero", "action_ids", ["home", "explore"]),
            ("hero", "action_ids", ["explore"]),
            ("adjacent", "evidence_ids", ["surface", "fiber"]),
            ("adjacent", "evidence_ids", ["fiber"]),
        ):
            b, r = self._inputs()
            r[region][field] = ids
            with self.subTest(region=region, field=field, ids=ids):
                with self.assertRaisesRegex(ContractError, "must preserve all supplied IDs"):
                    validate_recipe(r, b)
        b, r = self._inputs()
        b["constraints"]["preserve_marker_scope"] = False
        with self.assertRaisesRegex(ContractError, "brief.constraints.preserve_marker_scope"):
            validate_recipe(r, b)



class OrnamentContractTests(unittest.TestCase):
    @staticmethod
    def _inputs():
        b, r = brief_fixture(), recipe_fixture()
        b["constraints"]["allow_media"] = False
        b["constraints"]["allow_ornament"] = True
        b["assets"] = []
        for item in b["evidence"]:
            item["asset_id"] = None
        r["hero"].update(variant="ornament", media_id=None)
        r["treatments"].append({"id": "semantic_ornament", "target": "hero",
                                "knobs": {"form": "fold"}})
        return b, r

    def test_frozen_legacy_normalized_identity_exact(self):
        def digest(value):
            raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
            return hashlib.sha256(raw).hexdigest()
        b = brief_fixture()
        self.assertEqual(digest(validate_brief(b)),
                         "ce9cf8fa48e48dfa283175fa4bb8a6b50dc147c490f83c6fd63c3c44b0d2561b")
        self.assertEqual(digest(validate_recipe(recipe_fixture(), b)),
                         "22722e4f624ace0b4d333de57bfd2390421c2d5c446605a5e8de6218a5f5be27")

    def test_brief_ornament_permission_optional_exact_boolean(self):
        b = brief_fixture()
        empty = validate_brief(b)
        self.assertNotIn("allow_ornament", empty["constraints"])
        for flag in (False, True):
            b["constraints"]["allow_ornament"] = flag
            result = validate_brief(b)
            self.assertIs(result["constraints"]["allow_ornament"], flag)
            # Opt-in may be recorded even when the recipe remains text-only.
            self.assertEqual(validate_recipe(recipe_fixture(), b),
                             validate_recipe(recipe_fixture(), empty))
            result["constraints"].pop("allow_ornament")
            self.assertEqual(result, empty)
            self.assertIs(b["constraints"]["allow_ornament"], flag)
        for flag in (None, 1, 0, "true", "false", [], {}):
            with self.subTest(flag=flag), self.assertRaisesRegex(ContractError, "allow_ornament"):
                b["constraints"]["allow_ornament"] = flag
                validate_brief(b)

    def test_valid_ornament_shapes_modes_defaults_and_full_normalization(self):
        for layout, aligns in (("axis_stack", ("center",)), ("split", ("start", "center"))):
            for form in ("fold", "weave"):
                for align in aligns:
                    with self.subTest(layout=layout, form=form, align=align):
                        b, r = self._inputs()
                        r["hero"].update(layout=layout, knobs={"content_align": align})
                        r["treatments"][-1]["knobs"] = {"form": form}
                        saved_b, saved_r = copy.deepcopy(b), copy.deepcopy(r)
                        result = validate_recipe(r, b)
                        expected = {"form": form, "relief": "contour", "repeats": 3}
                        self.assertEqual(result["treatments"][-1]["knobs"], expected)
                        self.assertEqual(result["hero"]["action_ids"], r["hero"]["action_ids"])
                        self.assertEqual(result["adjacent"]["evidence_ids"], r["adjacent"]["evidence_ids"])
                        self.assertIsNone(result["hero"]["media_id"])
                        self.assertEqual(validate_recipe(result, b), result)
                        self.assertEqual((b,r), (saved_b,saved_r))
                        for repeats in (3, 4, 5):
                            r["treatments"][-1]["knobs"] = {"form": form, "relief": "layered", "repeats": repeats}
                            self.assertEqual(validate_recipe(r,b)["treatments"][-1]["knobs"],
                                             r["treatments"][-1]["knobs"])

    def test_ornament_requires_permission_not_inferred_from_media(self):
        for allow_media in (False, True):
            for permission in (False, None):
                b, r = self._inputs()
                b["constraints"]["allow_media"] = allow_media
                if permission is None:
                    b["constraints"].pop("allow_ornament")
                else:
                    b["constraints"]["allow_ornament"] = permission
                with self.subTest(allow_media=allow_media, permission=permission):
                    with self.assertRaisesRegex(ContractError, "explicit brief permission"):
                        validate_recipe(r, b)

    def test_ornament_independent_raster_gate_and_genuine_adjacent_image(self):
        # Decoration is not a raster. Real adjacent image treatment remains
        # available only with the separate pre-existing file-image permission.
        b, r = brief_fixture(), recipe_fixture()
        b["constraints"]["allow_ornament"] = True
        r["hero"].update(layout="split", variant="ornament", media_id=None)
        r["treatments"] += [
            {"id": "semantic_ornament", "target": "hero", "knobs": {"form": "weave"}},
            {"id": "ink_outline", "target": "adjacent", "knobs": {}},
            {"id": "subject_slot", "target": "adjacent", "knobs": {}},
        ]
        r["adjacent"].update(layout="evidence_grid", variant="image", knobs={})
        self.assertEqual(validate_recipe(r, b)["adjacent"]["variant"], "image")
        b["constraints"]["allow_media"] = False
        with self.assertRaisesRegex(ContractError, "recipe.adjacent.variant"):
            validate_recipe(r, b)
        r["adjacent"]["variant"] = "text"
        r["treatments"].pop()
        self.assertEqual(validate_recipe(r, b)["hero"]["variant"], "ornament")

    def test_ornament_wrong_layout_alignment_and_raster_refused(self):
        for field, invalid in (("layout", "intro_panorama"),
                               ("knobs", {"content_align": "start"}),
                               ("media_id", "paper-one")):
            b, r = self._inputs()
            r["hero"][field] = invalid
            with self.subTest(field=field, invalid=invalid), self.assertRaises(ContractError):
                validate_recipe(r, b)
        b, r = self._inputs()
        r["adjacent"]["variant"] = "ornament"
        with self.assertRaisesRegex(ContractError, "recipe.adjacent.variant"):
            validate_recipe(r, b)

    def test_missing_duplicate_wrong_target_and_competing_treatments_refused(self):
        for mode in ("missing", "duplicate", "wrong target", "outline", "subject slot"):
            b, r = self._inputs()
            item = r["treatments"][-1]
            if mode == "missing":
                r["treatments"].pop()
            elif mode == "duplicate":
                r["treatments"].append(copy.deepcopy(item))
            elif mode == "wrong target":
                item["target"] = "adjacent"
            else:
                r["treatments"].append({"id": "ink_outline" if mode == "outline" else "subject_slot",
                                        "target": "hero", "knobs": {}})
                r["hero"]["layout"] = "split"
            with self.subTest(mode=mode), self.assertRaisesRegex(ContractError, "recipe.treatments"):
                validate_recipe(r, b)
        for variant in ("text", "facts", "image"):
            b, r = self._inputs()
            if variant == "image":
                b = brief_fixture()
                b["constraints"]["allow_ornament"] = True
                r["hero"]["media_id"] = "paper-one"
            r["hero"]["variant"] = variant
            with self.subTest(variant=variant), self.assertRaisesRegex(ContractError, "recipe.treatments"):
                validate_recipe(r, b)

    def test_form_explicit_typed_knobs_bounds_and_no_geometry_or_copy(self):
        for knobs in ({}, {"form": None}, {"form": False}, {"form": "gather"},
                      {"form": "grow"}, {"form": "logo"}, {"form": ["fold"]},
                      {"form": "fold", "relief": "gradient"}, {"form": "fold", "relief": None},
                      {"form": "fold", "repeats": False}, {"form": "fold", "repeats": "3"},
                      {"form": "fold", "repeats": 3.0}, {"form": "fold", "repeats": 2},
                      {"form": "fold", "repeats": 6}, {"form": "fold", "repeats": float("nan")},
                      {"form": "fold", "path": "M 0 0"}, {"form": "fold", "css": "width:10px"},
                      {"form": "fold", "text": "new claim"}, {"form": "fold", "asset": "x.png"}):
            b, r = self._inputs()
            r["treatments"][-1]["knobs"] = knobs
            with self.subTest(knobs=knobs), self.assertRaisesRegex(ContractError, "recipe.treatments"):
                validate_recipe(r, b)

    def test_ornament_preserves_action_evidence_scope_and_legacy_domains(self):
        b, r = self._inputs()
        for layout, end in (("axis_stack", {"text_width": 0.78, "stage_height": 0.58}),
                            ("split", {"lead_weight": 0.63, "gap_w": 0.085, "media_aspect": 2.4})):
            r["hero"].update(layout=layout, knobs=end)
            normalized = validate_recipe(r, b)
            for key, value in end.items():
                self.assertEqual(normalized["hero"]["knobs"][key], value)
        for region, field, ids in (("hero", "action_ids", []), ("hero", "action_ids", ["home","explore"]),
                                   ("adjacent", "evidence_ids", ["surface"]),
                                   ("adjacent", "evidence_ids", ["surface","fiber"])):
            b, r = self._inputs()
            r[region][field] = ids
            with self.subTest(region=region, ids=ids), self.assertRaisesRegex(ContractError, "must preserve"):
                validate_recipe(r, b)
        b, r = self._inputs()
        b["constraints"]["preserve_marker_scope"] = False
        with self.assertRaisesRegex(ContractError, "preserve_marker_scope"):
            validate_recipe(r, b)




class FontPackContractTests(unittest.TestCase):
    @staticmethod
    def _inputs():
        b, r = brief_fixture(), recipe_fixture()
        b["locale"] = "en"
        b["subject"] = "Independent paper material study"
        # These non-rendered fields deliberately remain Korean. License text
        # and path metadata are not assigned display roles by the compiler.
        b["copy"] = {"headline": "Small paper, new possibilities",
                     "lead": "See the collection — start with one sheet.",
                     "adjacent_heading": "Materials and examples",
                     "adjacent_lead": "Original notes only."}
        for i, action in enumerate(b["actions"]):
            action["label"] = ("Read the notes", "Back to top")[i]
        for i, item in enumerate(b["evidence"]):
            item.update(title=f"Paper sample {i + 1}", body="An independent example.")
        for item in b["assets"]:
            item["alt"] = "Original paper surface"
        b["constraints"]["font_pack"] = "en_fraunces_dm"
        r["theme"]["font_pair"] = "en_fraunces_dm"
        return b, r

    def test_font_pair_explicit_fixed_no_mutation_or_other_layout_changes(self):
        b, r = self._inputs()
        before = copy.deepcopy((b, r))
        out = validate_brief(b)
        self.assertEqual(out["constraints"]["font_pack"], "en_fraunces_dm")
        self.assertEqual(out["goal"], b["goal"])
        self.assertEqual(out["audience"], b["audience"])
        self.assertEqual(out["copy"], b["copy"])
        self.assertEqual(out["assets"], b["assets"])
        result = validate_recipe(r, b)
        self.assertEqual(result["theme"]["font_pair"], "en_fraunces_dm")
        self.assertEqual(validate_recipe(result, out), result)
        self.assertEqual((b, r), before)
        no_pack = copy.deepcopy(b)
        no_pack["constraints"].pop("font_pack")
        prior = copy.deepcopy(r)
        prior["theme"]["font_pair"] = "system_editorial"
        expected = validate_recipe(prior, no_pack)
        expected["theme"]["font_pair"] = "en_fraunces_dm"
        self.assertEqual(result, expected)
        for pair in ("system_sans", "system_editorial", "", "another", None, False):
            r["theme"]["font_pair"] = pair
            with self.subTest(pair=pair), self.assertRaisesRegex(ContractError, "recipe.theme.font_pair"):
                validate_recipe(r, b)
        r["theme"]["font_pair"] = "en_fraunces_dm"
        with self.assertRaisesRegex(ContractError, "recipe.theme.font_pair"):
            validate_recipe(r, no_pack)

    def test_font_pack_only_exact_id_and_english_locale(self):
        b, _ = self._inputs()
        for value in (True, False, None, "", 1, "Fraunces", "EN_fraunces_dm",
                      "other_font", "fonts/fraunces/Fraunces_700Bold.ttf", [], {}):
            b["constraints"]["font_pack"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ContractError, "brief.constraints.font_pack"):
                validate_brief(b)
        b["constraints"]["font_pack"] = "en_fraunces_dm"
        b["locale"] = "ko"
        with self.assertRaisesRegex(ContractError, "English brief"):
            validate_brief(b)

    def test_all_renderable_text_roles_gate_missing_and_unmeasured_chars(self):
        fields = [("subject", None, None)] + [
            ("copy", None, k) for k in ("headline", "lead", "adjacent_heading", "adjacent_lead")
        ] + [
            ("actions", 1, "label"), ("evidence", 1, "title"),
            ("evidence", 1, "body"), ("evidence", 1, "label"),
            ("assets", 1, "alt"),
        ]
        # These probes are stable across the original and broadened measured
        # cmap intersection; decorative emoji are not currently qualified.
        for field, index, key in fields:
            for text, state in (("한글", "known missing"), ("😀", "unmeasured")):
                b, r = self._inputs()
                if key is None:
                    b[field] = text
                elif index is None:
                    b[field][key] = text
                else:
                    b[field][index][key] = text
                before = copy.deepcopy(b)
                with self.subTest(field=field, index=index, key=key, text=text):
                    with self.assertRaisesRegex(ContractError, "native font pack coverage refused: " + state):
                        validate_brief(b)
                    with self.assertRaises(ContractError):
                        validate_recipe(r, b)
                    self.assertEqual(before, b)
                    b["constraints"].pop("font_pack")
                    r["theme"]["font_pair"] = "system_sans"
                    self.assertEqual(validate_recipe(r, b)["theme"]["font_pair"], "system_sans")

    def test_pack_coverage_only_measured_roles_not_new_copy_rewrites(self):
        b, r = self._inputs()
        b["copy"]["headline"] = "“Good paper” — £12"
        b["copy"]["lead"] = "First line.\nSecond line\twith space."
        b["copy"]["adjacent_lead"] = ""
        b["assets"][0]["alt"] = ""
        original = copy.deepcopy(b)
        normalized = validate_brief(b)
        self.assertEqual(normalized["copy"], original["copy"])
        self.assertEqual(normalized["assets"], original["assets"])
        self.assertEqual(validate_recipe(r, normalized)["theme"]["font_pair"], "en_fraunces_dm")
        # Existing meaningful image alt gate still applies if that file is used.
        r["hero"].update(layout="split", variant="image", media_id="paper-one")
        with self.assertRaisesRegex(ContractError, "alternative text"):
            validate_recipe(r, b)

    def test_font_pack_independent_of_media_and_native_ornament(self):
        b, r = self._inputs()
        b["constraints"]["allow_media"] = False
        b["constraints"]["allow_ornament"] = True
        r["hero"].update(layout="split", variant="ornament", media_id=None)
        r["treatments"].append({"id": "semantic_ornament", "target": "hero",
                                "knobs": {"form": "weave", "relief": "layered", "repeats": 4}})
        result = validate_recipe(r, b)
        self.assertEqual(result["theme"]["font_pair"], "en_fraunces_dm")
        self.assertEqual(result["hero"]["variant"], "ornament")
        self.assertEqual(result["treatments"][-1]["knobs"]["repeats"], 4)
        b["constraints"]["allow_ornament"] = False
        with self.assertRaisesRegex(ContractError, "explicit brief permission"):
            validate_recipe(r, b)
        r["hero"].update(layout="split", variant="image", media_id="paper-one")
        r["treatments"].pop()
        with self.assertRaisesRegex(ContractError, "media is not permitted"):
            validate_recipe(r, b)
        b["constraints"]["allow_media"] = True
        self.assertEqual(validate_recipe(r, b)["hero"]["media_id"], "paper-one")

    def test_legacy_without_opt_in_keeps_frozen_or_existing_ornament_identity(self):
        b, r = OrnamentContractTests._inputs()
        result = validate_brief(b)
        self.assertNotIn("font_pack", result["constraints"])
        self.assertEqual(validate_recipe(r, b)["theme"]["font_pair"], "system_editorial")
        # Explicitly allow original Korean and independent unmeasured symbols
        # when no local Latin-only font has been requested.
        b["copy"]["headline"] = "한글 😀"
        self.assertEqual(validate_brief(b)["copy"]["headline"], "한글 😀")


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

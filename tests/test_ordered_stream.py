"""Opt-in ordered instruction profile: inert owner/controller fixtures only."""
from copy import deepcopy
from html import escape
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from dmh import browser, catalog, choice, cli, intake, repair
from dmh.checks import static_check
from dmh.compiler import compile_fragment, compile_page
from dmh.contract import ContractError, ORDERED_PURPOSE, validate_brief, validate_recipe
from dmh.evaluation import semantic_check
from test_cli import _png
from test_gallery_profile_cli import call
from test_intake import _req
from test_palette_choice import selection

PROFILE = ("--catalog-profile", "ordered-stream")
RAW = b'{"choice_id":"p1","overrides":{}}'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture(locale="en", ordered=True):
    title, lead, heading, adjacent, action, rows = {
        "en": ("Arrange three samples", "Follow the supplied diagrams in order.",
               "From a blank frame", "Inspect each original stage before continuing.", "See the stages",
               [("Opening", "Set the frame", "Place the empty frame on the surface."),
                ("Middle", "Place the centre", "Keep space around the central sample."),
                ("Finish", "Place the edges", "Bring the two remaining samples into the frame.")]),
        "ko": ("세 가지 색을 놓는 시간", "세 장의 설명 그림을 순서대로 봅니다.",
               "비어 있는 틀부터", "각 그림의 배치를 차례대로 살펴봅니다.", "순서 보기",
               [("처음", "빈 틀을 놓습니다", "비어 있는 가로 틀을 놓습니다."),
                ("가운데", "중앙을 채웁니다", "가운데에 한 장을 놓고 옆을 비워 둡니다."),
                ("마지막", "양옆을 정리합니다", "남은 두 장을 각각 양옆에 놓습니다.")]),
    }[locale]
    keys = ("open", "middle", "finish")
    assets = [{"id": "art-" + k, "path": f"assets/{k}.png",
               "alt": ("Original diagram " + k) if locale == "en" else f"원본 단계 그림 {k}",
               "license": "Self-authored inert structural fixture", "width": 12, "height": 8,
               "focal_x": .5, "focal_y": .5} for k in keys]
    b = {"schema": "dmh.brief.v1", "id": "original-stage-guide", "locale": locale,
         "goal": "Illustrated chronological guide", "subject": "Original synthetic diagram guide",
         "audience": "", "copy": {"headline": title, "lead": lead,
         "adjacent_heading": heading, "adjacent_lead": adjacent},
         "actions": [{"id": "stages", "href": "#dmh-adjacent", "label": action}],
         "assets": assets, "evidence": [{"id": k, "label": l, "title": t,
              "body": body, "asset_id": a["id"]} for k, (l, t, body), a in zip(keys, rows, assets)],
         "constraints": {"allow_media": True, "tone": "", "preserve_marker_scope": True}}
    if ordered:
        b["constraints"]["evidence_purpose"] = ORDERED_PURPOSE
    q = _req(b)
    q["media"]["evidence"] = [{"id": e["id"], "required": [e["asset_id"]], "optional": [], "max": 1}
                              for e in b["evidence"]]
    files = {a["path"]: _png(12, 8, (45+i*50, 100, 140, 255)) for i, a in enumerate(assets)}
    ids = [{"id": a["id"], "path": a["path"], "width": 12, "height": 8,
            "bytes": len(files[a["path"]]), "sha256": digest(files[a["path"]]), "authorized": True}
           for a in assets]
    return b, q, ids, files


def ordered_frame(b, q, **kwargs):
    return choice.freeze_plan(b, catalog.ORDERED_CATALOG, requirements=q, **kwargs)


class OrderedStreamTests(unittest.TestCase):
    def test_unopted_exact_prior_default_plan_packet_recipe_and_page_pins(self):
        # This ordinary task has chronological words and the exact same stage
        # structure, but no explicit purpose. Never infer the profile from it.
        self.assertEqual(digest(catalog.DEFAULT_CATALOG.read_bytes()),
                         "2b52881bdd44344873bff05c11c1abdad85a2e659bb8a3baeff09cf30ed809d6")
        pins = LEGACY_PINS
        for loc, expected in pins.items():
            b, q, ids, _ = fixture(loc, ordered=False)
            f = choice.freeze_plan(b, requirements=q)
            r = choice.resolve_choice(b, f, RAW, requirements=q)
            actual = (f.plan_sha256, f.packet_sha256, f.identity_sha256,
                      digest(choice.canonical_bytes(r)), digest(compile_page(b, r).encode()))
            self.assertEqual(actual, expected)
            self.assertFalse(any(c["recipe"]["adjacent"]["layout"] == "ordered_stream" for c in f.plan["choices"]))
            self.assertNotIn("evidence_purpose", validate_brief(b)["constraints"])
            self.assertNotIn("evidence_purpose", intake.inspect_intake(b, requirements=q,
                             asset_identities=ids).brief["constraints"])

    def test_intake_exact_optional_purpose_and_missing_stage_decisions(self):
        for loc in ("en", "ko"):
            b, q, ids, _ = fixture(loc)
            before = deepcopy(b)
            pending = intake.inspect_intake(b)
            self.assertEqual((pending.status, pending.controller_pending),
                             ("needs_controller_input", ("requirements", "asset_identities")))
            self.assertEqual(intake.inspect_intake(b, requirements=q).controller_pending, ("asset_identities",))
            self.assertEqual(intake.inspect_intake(b, asset_identities=ids).controller_pending, ("requirements",))
            proposal = intake.inspect_intake(b, requirements=q, asset_identities=ids, origin="proposal")
            self.assertEqual(proposal.status, "proposal")
            self.assertEqual(intake.inspect_intake(b, requirements=q, asset_identities=ids,
                                 origin="proposal", approval=proposal.binding).status, "ready")
            self.assertEqual(b, before)
            for value in (None, "", " "):
                x = deepcopy(b); x["constraints"]["evidence_purpose"] = value
                result = intake.inspect_intake(x, requirements=q, asset_identities=ids)
                self.assertEqual(result.status, "needs_owner_input")
                self.assertEqual([p for a in result.questions for p in a.paths],
                                 ["brief.constraints.evidence_purpose"])
            for value in ("grid", "ordered-stream", True, 1, {}, []):
                x = deepcopy(b); x["constraints"]["evidence_purpose"] = value
                self.assertEqual(intake.inspect_intake(x).status, "refused")
            x = deepcopy(b); x["evidence"][0]["asset_id"] = None
            del x["evidence"][1]["label"]; x["assets"][2]["alt"] = ""
            result = intake.inspect_intake(x, requirements=q, asset_identities=ids)
            self.assertEqual(result.status, "needs_owner_input")
            self.assertEqual({p for a in result.questions for p in a.paths},
                             {"brief.evidence[0].asset_id", "brief.evidence[1].label", "brief.assets[2].alt"})
            self.assertTrue(all("brief." not in a.prompt for a in result.questions))
            self.assertTrue(any(phrase in a.prompt for a in result.questions for phrase in
                                ("required stage image ID", "필수 단계 이미지 ID")))
            self.assertTrue(all("null if none" not in a.prompt and "없으면 null" not in a.prompt
                                for a in result.questions))
            missing_lists = deepcopy(b)
            for key in ("actions", "evidence", "assets"):
                del missing_lists[key]
            questions = intake.inspect_intake(missing_lists).questions
            expected = ("Please supply only: one local action to the adjacent section.",
                        "Please supply only: three stages in supplied order.",
                        "Please supply only: three distinct stage image files.") if loc == "en" else (
                        "다음 항목만 알려주세요: 인접 섹션으로 이동하는 동작 1개.",
                        "다음 항목만 알려주세요: 순서가 있는 단계 3개.",
                        "다음 항목만 알려주세요: 단계별로 사용할 서로 다른 파일 3개.")
            self.assertEqual(tuple(a.prompt for a in questions), expected)
            del missing_lists["constraints"]["evidence_purpose"]
            ordinary_lists = intake.inspect_intake(missing_lists).questions
            self.assertTrue(all(("empty if none" if loc == "en" else "없으면 빈 목록")
                                in a.prompt for a in ordinary_lists))
            stale = deepcopy(b); stale["evidence"][0]["body"] += "!"
            self.assertEqual(intake.inspect_intake(stale, requirements=q, asset_identities=ids,
                                 origin="proposal", approval=proposal.binding).status, "stale_approval")
            duplicate = deepcopy(ids); duplicate[1]["sha256"] = duplicate[0]["sha256"]
            self.assertEqual(intake.inspect_intake(b, requirements=q, asset_identities=duplicate).status, "refused")
            wrong_count = deepcopy(b); wrong_count["evidence"].pop()
            del wrong_count["copy"]["lead"]
            self.assertEqual(intake.inspect_intake(wrong_count).status, "refused")

    def test_declared_purpose_rejects_wrong_structural_inputs_and_recipes(self):
        b, q, ids, _ = fixture()
        f = ordered_frame(b, q); r = choice.resolve_choice(b, f, RAW, requirements=q)
        ordinary, _, _, _ = fixture(ordered=False)
        ordinary_frame = choice.freeze_plan(ordinary, requirements=q)
        grid = choice.resolve_choice(ordinary, ordinary_frame, RAW, requirements=q)
        with self.assertRaises(ContractError):
            validate_recipe(r, ordinary)
        with self.assertRaises(ContractError):
            validate_recipe(grid, b)
        for change in (
            lambda x: x["evidence"].pop(),
            lambda x: x["evidence"][0].update(label=""),
            lambda x: x["evidence"][0].update(asset_id=x["evidence"][1]["asset_id"]),
            lambda x: x["assets"][0].update(alt=""),
            lambda x: x["assets"][0].update(width=11),
            lambda x: x["assets"].append({**x["assets"][0], "id":"extra", "path":"assets/extra.png"}),
            lambda x: x["constraints"].update(allow_media=False),
            lambda x: x["constraints"].update(allow_ornament=True),
            lambda x: x["constraints"].update(font_pack="en_fraunces_dm"),
            lambda x: x["copy"].update(hero_subject_label="Extra text"),
            lambda x: x["actions"][0].update(href="#dmh-hero"),
        ):
            x = deepcopy(b); change(x)
            with self.subTest(x=x):
                with self.assertRaises(ContractError):
                    validate_brief(x)
                self.assertEqual(intake.inspect_intake(x, requirements=q, asset_identities=ids).status
                                 in ("refused", "needs_owner_input"), True)
        for change in (
            lambda x: x["adjacent"]["evidence_ids"].reverse(),
            lambda x: x["adjacent"].update(variant="text"),
            lambda x: x["adjacent"]["knobs"].update(columns=3),
            lambda x: x["hero"]["knobs"].update(text_width=.5),
            lambda x: x["hero"].update(variant="image", media_id="art-open"),
            lambda x: x["theme"].update(density="compact"),
            lambda x: x["theme"].update(font_pair="system_sans"),
            lambda x: x["treatments"].pop(),
        ):
            x = deepcopy(r); change(x)
            with self.assertRaises(ContractError):
                validate_recipe(x, b)
        with self.assertRaisesRegex(ContractError, "standalone"):
            compile_fragment(b, r)

    def test_plan_profile_and_mandatory_roles_never_fall_back(self):
        b, q, ids, _ = fixture()
        for path in (None, catalog.DEFAULT_CATALOG, catalog.GALLERY_CATALOG, catalog.MIXED_CATALOG):
            with self.assertRaises(ContractError):
                catalog.plan(b, path, requirements=q)
        ordinary, _, _, _ = fixture(ordered=False)
        with self.assertRaises(ContractError):
            catalog.plan(ordinary, catalog.ORDERED_CATALOG, requirements=q)
        with self.assertRaises(ContractError):
            catalog.plan(b, catalog.ORDERED_CATALOG)
        html = compile_page(b, choice.resolve_choice(b, ordered_frame(b, q), RAW, requirements=q))
        for change in (
            lambda x: x["media"]["hero"].update(required=["art-open"], max=1),
            lambda x: x["media"]["evidence"][0].update(required=[], optional=["art-open"]),
            lambda x: x["media"]["evidence"][0].update(required=[], max=0),
            lambda x: x["media"]["evidence"].reverse(),
            lambda x: x["copy"].update(hero_fact_excerpt_ids=["open"]),
            lambda x: x["copy"].update(optional_ui_labels=["A new label"]),
        ):
            bad = deepcopy(q); change(bad)
            with self.assertRaises(ContractError):
                catalog.plan(b, catalog.ORDERED_CATALOG, requirements=bad)
            self.assertEqual(intake.inspect_intake(b, requirements=bad, asset_identities=ids).status, "refused")
            common = semantic_check(b, html, bad)
            self.assertEqual(common["static_status"], "fail")
            self.assertIn("task_requirements", {e["code"] for e in common["hard_errors"]})
        with patch.object(catalog, "prequalify_recipe", return_value="production_rejected"):
            p = catalog.plan(b, catalog.ORDERED_CATALOG, requirements=q)
            self.assertEqual((p["status"], p["choices"]), ("unsupported", []))

    def test_frozen_exact_one_card_no_overrides_and_approved_palette_read_only(self):
        b, q, _, _ = fixture()
        for approval in (None, selection(b)):
            f = ordered_frame(b, q, palette_selection=approval)
            self.assertEqual(f.source_plan["catalog_profile"], "ordered-stream")
            self.assertEqual(f.packet["plan"]["catalog_profile"], "ordered-stream")
            self.assertEqual(f.catalog_sha256, digest(catalog.ORDERED_CATALOG.read_bytes()))
            self.assertEqual(f.eligible_choice_ids, ("p1",))
            self.assertEqual(f.packet["theme_domains"], {})
            self.assertEqual(f.packet["knob_domains"], {"hero":{"axis_stack":{}}, "adjacent":{"ordered_stream":{}}})
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(f.packet)), f.plan_bytes)
            r = choice.resolve_choice(b, f, RAW, requirements=q)
            self.assertEqual(r, f.plan["choices"][0]["recipe"])
            if approval:
                self.assertEqual(r["theme"]["palette"], approval["palettes"][approval["default_id"]])
            for response in (b'{"choice_id":"p2"}',
                             b'{"choice_id":"p1","layout":"evidence_grid"}',
                             b'{"choice_id":"p1","overrides":{"hero":{"knobs":{"text_width":0.6}}}}',
                             b'{"choice_id":"p1","overrides":{"theme":{"density":"calm"}}}',
                             b'{"choice_id":"p1","overrides":{"theme":{"palette_id":"art_dark"}}}'):
                with self.assertRaises(ContractError):
                    choice.resolve_choice(b, f, response, requirements=q)
            with self.assertRaises(ContractError):
                choice.resolve_choice(b, f, RAW)
            with self.assertRaisesRegex(ContractError, "held"):
                repair.start_run(b, f, q, repair.InputSeal("1"*64, "2"*64, "3"*64))
        with tempfile.TemporaryDirectory() as t:
            alt = Path(t)/"extension.json"
            data = json.loads(catalog.ORDERED_CATALOG.read_bytes())
            data["region"]["observed"].append("Altered catalog identity")
            alt.write_bytes(choice.canonical_bytes(data))
            with patch.object(catalog, "ORDERED_CATALOG", alt):
                with self.assertRaisesRegex(ContractError, "exact installed profile"):
                    choice.resolve_choice(b, f, RAW, requirements=q)

    def test_common_requirements_cannot_weaken_declared_mandatory_stage_images(self):
        b, q, _, _ = fixture()
        r = choice.resolve_choice(b, ordered_frame(b, q), RAW, requirements=q)
        page = compile_page(b, r)
        no_images, count = re.subn(r'<figure class="dmh-evidence-media"[^>]*>.*?</figure>', "", page)
        self.assertEqual(count, 3)
        self.assertNotIn("<img", no_images)
        weak = deepcopy(q)
        for role in weak["media"]["evidence"]:
            role.update(required=[], optional=[], max=0)
        # R1 admitted the changed requirements and this image-free page,
        # contradicting the typed owner purpose even though planning refused.
        result = semantic_check(b, no_images, weak)
        self.assertEqual(result["static_status"], "fail")
        self.assertIn("task_requirements", {e["code"] for e in result["hard_errors"]})
        self.assertEqual(semantic_check(b, no_images, q)["static_status"], "fail")
        # No new layout requirement in the common evaluator: ordinary
        # owner brief permits intentionally text-only evidence with weak roles.
        ordinary = deepcopy(b); del ordinary["constraints"]["evidence_purpose"]
        self.assertEqual(semantic_check(ordinary, no_images, weak)["static_status"], "pass")

    def test_measured_rows_copy_first_and_exact_common_independent_evaluator(self):
        for loc in ("en", "ko"):
            b, q, _, _ = fixture(loc); f = ordered_frame(b, q)
            r = choice.resolve_choice(b, f, RAW, requirements=q)
            html = compile_page(b, r)
            self.assertEqual(static_check(b, r, html)["static_status"], "pass")
            self.assertEqual(semantic_check(b, html, q)["static_status"], "pass")
            self.assertIn(".dmh-adjacent-ordered-stream.dmh-variant-image .dmh-evidence-grid", html)
            self.assertIn("@media (min-width:741px)", html)
            self.assertNotIn("--dmh-grid-columns:3;", html)
            records = re.findall(r'<article class="dmh-evidence dmh-evidence-image"[^>]*>(.*?)</article>', html)
            self.assertEqual(len(records), 3)
            for e, article in zip(b["evidence"], records):
                self.assertLess(article.index('class="dmh-evidence-copy"'), article.index("<figure"))
                self.assertEqual(article.count(f'<p class="dmh-label" data-role="evidence-label">{escape(e["label"])}</p>'), 1)
                self.assertEqual(article.count('data-role="evidence-label"'), 1)
            first = records[0]
            copy, figure = first.split("<figure", 1)
            bad = html.replace(first, "<figure" + figure + copy, 1)
            self.assertEqual(static_check(b, r, bad)["static_status"], "fail")
            for bad in (html.replace('data-asset-id="art-open"', 'data-asset-id="art-finish"', 1),
                        html.replace('width="12"', 'width="11"', 1),
                        html.replace(f'data-role="evidence-label">{escape(b["evidence"][0]["label"])}</p>',
                                     'data-role="evidence-label">Unapproved step</p>', 1)):
                self.assertEqual(static_check(b, r, bad)["static_status"], "fail")
            ordinary = deepcopy(b); del ordinary["constraints"]["evidence_purpose"]
            ordinary_frame = choice.freeze_plan(ordinary, requirements=q)
            grid = choice.resolve_choice(ordinary, ordinary_frame, RAW, requirements=q)
            # The common marker-free evaluator must remain fair: same user roles,
            # not a requirement to use the new producer selector.
            self.assertEqual(semantic_check(b, compile_page(ordinary, grid), q)["static_status"], "pass")

    def test_actual_local_cli_profile_lock_build_and_no_native_marker_repair(self):
        b, q, ids, files = fixture()
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            owner, req, idfile, locked, frame, response, recipe = [root/x for x in
                ("owner.json","req.json","ids.json","locked.json","frame.json","response.json","recipe.json")]
            for p, value in ((owner,b),(req,q),(idfile,ids)):
                p.write_bytes(choice.canonical_bytes(value))
            response.write_bytes(RAW)
            for path, raw in files.items():
                dst = root/path; dst.parent.mkdir(exist_ok=True); dst.write_bytes(raw)
            original = {p:p.read_bytes() for p in (owner,req,idfile)}
            self.assertEqual(call("intake",owner,"--origin","owner","--brief-out",locked)[0],3)
            self.assertFalse(locked.exists())
            self.assertEqual(call("intake",owner,"--origin","owner","--requirements",req,"--asset-identities",idfile,
                                  "--brief-out",locked)[0],0)
            self.assertEqual(call("plan",locked,"--requirements",req)[0],2)
            self.assertEqual(call("plan",locked,"--requirements",req,"--catalog",catalog.ORDERED_CATALOG)[0],2)
            rc, out, _ = call("plan",locked,"--requirements",req,*PROFILE)
            self.assertEqual(rc,0); self.assertEqual(json.loads(out)["catalog_profile"],"ordered-stream")
            self.assertEqual(call("freeze",locked,"--requirements",req,"--frame-out",frame)[0],2)
            self.assertFalse(frame.exists())
            rc, out, _ = call("freeze",locked,"--requirements",req,*PROFILE,"--frame-out",frame)
            self.assertEqual(rc,0); self.assertEqual(cli._decode_frame(frame.read_bytes()).packet_bytes,out)
            self.assertEqual(call("resolve",locked,frame,response,"--requirements",req,"--recipe-out",recipe)[0],2)
            self.assertFalse(recipe.exists())
            self.assertEqual(call("resolve",locked,frame,response,"--requirements",req,*PROFILE,"--recipe-out",recipe)[0],0)
            ordinary, _, _, _ = fixture(ordered=False)
            ordinary_path = root/"ordinary.json"; ordinary_path.write_bytes(choice.canonical_bytes(ordinary))
            grid_frame = choice.freeze_plan(ordinary, requirements=q)
            grid_recipe = choice.resolve_choice(ordinary, grid_frame, RAW, requirements=q)
            grid_path = root/"grid.json"; grid_path.write_bytes(choice.canonical_bytes(grid_recipe))
            for wrong_brief, wrong_recipe in ((ordinary_path, recipe), (locked, grid_path)):
                denied = root/"wrong-purpose"
                self.assertEqual(call("build",wrong_brief,wrong_recipe,"--out",denied)[0],2)
                self.assertFalse(denied.exists())
            candidate = root/"candidate"
            self.assertEqual(call("build",locked,recipe,"--out",candidate)[0],0)
            self.assertEqual(call("evaluate",locked,req,candidate/"index.html")[0],0)
            self.assertEqual(call("check",locked,grid_path,"--page",candidate/"index.html","--browser","none")[0],2)
            self.assertEqual(call("check",ordinary_path,recipe,"--page",candidate/"index.html","--browser","none")[0],2)
            with patch.object(browser,"_load_playwright",side_effect=AssertionError("native launch")):
                rc, out, _ = call("check",locked,recipe,"--page",candidate/"index.html","--browser","auto")
                self.assertEqual(rc,3)
                self.assertEqual(json.loads(out)["receipt"]["status"],"PASS")
                result = browser.browser_check(candidate/"index.html",backend="auto",brief=b,
                                               recipe=json.loads(recipe.read_bytes()))
                self.assertEqual(result["status"],"UNOBSERVED")
            for p, raw in original.items():
                self.assertEqual(p.read_bytes(), raw)
            source = root/"host.html"; source.write_bytes(b'<!doctype html><html><body><!-- dmh:region:start --><p>Old</p><!-- dmh:region:end --></body></html>')
            staged = root/"stage.html"
            self.assertEqual(call("stage-region",locked,recipe,"--source",source,
                                 "--expected-source-sha256",digest(source.read_bytes()),"--candidate-out",staged)[0],2)
            self.assertFalse(staged.exists())
            # Distinct file bytes independently required, not a claim about
            # perceptual uniqueness or ownership.
            path = root/"assets/middle.png"
            path.write_bytes((root/"assets/open.png").read_bytes())
            denied = root/"denied"
            self.assertEqual(call("build",locked,recipe,"--out",denied)[0],2)
            self.assertFalse(denied.exists())


# Exact preceding #205 compiler/plan over the same synthetic fixtures.
LEGACY_PINS = {
    "en": ("48ca9e99c244600db8fc70650cd414f2b888b4a7b93c3328d5f63002e6f23eb2",
           "d3dce8285e136dcc88284833383cb0d9474930fc36a568c9c3f7cd8c7d5126b6",
           "45d58fd1d3ed3f480885e7231db161d33479d3ab76ba312f432aba1e13ac03b7",
           "1a4844e9024172565f456ce5076b96b5b7178ba4c59a7b421f21dec4751a7295",
           "d11c561fcabb5edcb9897a269ba0358d7e19c638993d093c603feef06dc3b421"),
    "ko": ("da2a910a8a3a16ca54f6c351669accc24f44e1a82cef259177ad1dde62ab4074",
           "cf8bbc27fce7a7b4e85c0211ec47852dcc9077c17a76dba4cb2be4214f36ba2a",
           "396bfd3fe7046d055c17354042d1ede6bb58fd20c7384ed7e4ca0f35b4e9a779",
           "1a4844e9024172565f456ce5076b96b5b7178ba4c59a7b421f21dec4751a7295",
           "e267a73bcff2ecef77d836bb00ce5c2215746da5e58422a004075630d3a89c42"),
}

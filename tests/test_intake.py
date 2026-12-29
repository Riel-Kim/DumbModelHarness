"""Pure intake tests on synthetic owner content, no held-out tasks or I/O."""
from __future__ import annotations

from copy import deepcopy
import unittest
from unittest.mock import patch

from dmh.choice import canonical_bytes, freeze_plan, resolve_choice
from dmh.contract import ContractError, validate_brief
from dmh.intake import inspect_intake


def _brief():
    return {
        "schema": "dmh.brief.v1", "id": "mailbox-intake", "locale": "ko",
        "goal": "공용 우편함의 이용 방법을 소개합니다.", "subject": "작은 우편함 이용 안내",
        "audience": "", "copy": {"headline": "편지를 꺼내는 방법", "lead": "이름을 확인합니다.",
                                  "adjacent_heading": "확인 사항", "adjacent_lead": "다른 우편물은 그대로 둡니다."},
        "actions": [{"id": "details", "label": "이용 방법 보기", "href": "#dmh-adjacent"}],
        "evidence": [{"id":"one","title":"이름 확인","body":"봉투에 적힌 이름을 확인합니다.","asset_id":None}],
        "assets": [], "constraints": {"allow_media":False,"tone":"","preserve_marker_scope":True},
    }


def _req(b, required=False):
    return {
        "schema":"dmh.task-requirements.v1","brief_id":b["id"],
        "scope":{"artifact":"single_static_html_with_local_rasters",
                 "entry":"index.html","hero_anchor":"dmh-hero","adjacent_anchor":"dmh-adjacent",
                 "shared_static_profile":"static-local-raster-r1","protected_original":"brief_and_asset_pack"},
        "fixed_copy":deepcopy(b["copy"]),
        "copy":{"policy":"exact_normalized_supplied_text","headings":"one_required_h1_hero_and_h2_adjacent",
                "actions":"all_once_hero_in_supplied_order","evidence":"complete_once_adjacent_in_supplied_order",
                "hero_fact_excerpt_ids":[],"optional_ui_labels":[],"other_copy":"no_extra_factual_claims"},
        "media":{"hero":{"required":["envelope"] if required else [],"optional":[],"max":1 if required else 0},
                 "evidence":[{"id":e["id"],"required":[],"optional":[],"max":0} for e in b["evidence"]]},
    }


def _media():
    b = _brief()
    b["constraints"]["allow_media"] = True
    b["assets"] = [{"id":"envelope","path":"assets/envelope.png","alt":"원본 봉투 사진",
                    "license":"Owner-supplied authorized test metadata","width":20,"height":30,
                    "focal_x":.5,"focal_y":.5}]
    records = [{"id":"envelope","path":"assets/envelope.png","sha256":"a"*64,"bytes":123,
                "width":20,"height":30,"authorized":True}]
    return b, records


class IntakeTests(unittest.TestCase):
    def test_topic_only_groups_missing_decisions_without_inventing_copy(self):
        partial = {"locale":"ko","subject":"독립 공방"}
        before = deepcopy(partial)
        result = inspect_intake(partial)
        self.assertEqual(result.status, "needs_owner_input")
        self.assertIsNone(result.brief)
        self.assertIsNone(result.binding)
        self.assertEqual([q.id for q in result.questions], ["purpose","content","media"])
        self.assertEqual(partial, before)
        paths = {p for q in result.questions for p in q.paths}
        self.assertIn("brief.goal", paths)
        self.assertIn("brief.actions", paths)
        self.assertIn("brief.copy.headline", paths)
        self.assertIn("brief.evidence", paths)
        self.assertNotIn("brief.audience", paths)
        self.assertNotIn("brief.constraints.tone", paths)
        self.assertNotIn("brief.id", paths)

    def test_pending_prompts_request_only_the_missing_fields(self):
        examples = (
            ("ko", "모서리 서가", "종이가 접힐 때, 면이 생긴다.", (
                "다음 항목만 알려주세요: 페이지 목적; 페이지 내 이동 동작(없으면 빈 목록).",
                "다음 항목만 알려주세요: 인접 섹션 제목; 인접 섹션 정보·예시(없으면 빈 목록).",
                "다음 항목만 알려주세요: 사용할 파일 목록(없으면 빈 목록); 미디어 사용 허용 여부.",
            )),
            ("en", "Corner Shelf", "A fold makes a plane.", (
                "Please supply only: page goal; local action list (empty if none).",
                "Please supply only: adjacent section heading; adjacent information or examples (empty if none).",
                "Please supply only: file list (empty if none); whether to allow media.",
            )),
        )
        for locale, subject, headline, prompts in examples:
            with self.subTest(locale=locale):
                partial = {"locale": locale, "subject": subject,
                           "copy": {"headline": headline}}
                result = inspect_intake(partial)
                self.assertEqual(result.status, "needs_owner_input")
                self.assertEqual([(q.id, q.paths, q.prompt) for q in result.questions], [
                    ("purpose", ("brief.goal", "brief.actions"), prompts[0]),
                    ("content", ("brief.copy.adjacent_heading", "brief.evidence"), prompts[1]),
                    ("media", ("brief.assets", "brief.constraints.allow_media"), prompts[2]),
                ])
                self.assertIsNone(result.brief)
                self.assertIsNone(result.binding)

    def test_nested_prompts_name_only_the_field_of_the_affected_record(self):
        for locale, prefix, expected in (
                ("ko", "다음 항목만 알려주세요: ", (
                    "이동 동작 1의 버튼 문구", "정보 항목 1의 본문",
                    "파일 1의 대체 텍스트", "파일 1의 사용 권리·라이선스")),
                ("en", "Please supply only: ", (
                    "action 1: link text", "evidence item 1: body",
                    "file 1: alternative text", "file 1: usage rights or license"))):
            for group, path, phrase in zip(
                ("purpose", "content", "media", "media"),
                ("brief.actions[0].label", "brief.evidence[0].body",
                 "brief.assets[0].alt", "brief.assets[0].license"),
                expected, strict=True,
            ):
                with self.subTest(locale=locale, path=path):
                    if group == "media":
                        b, identities = _media()
                    else:
                        b, identities = _brief(), None
                    b["locale"] = locale
                    requirements = _req(b, required=True) if path.endswith(".alt") else None
                    if group == "purpose":
                        b["actions"][0].pop("label")
                    elif group == "content":
                        b["evidence"][0].pop("body")
                    elif path.endswith(".alt"):
                        # A declared but empty required alt is detected after
                        # initial field discovery and brief validation.
                        b["assets"][0]["alt"] = ""
                    else:
                        b["assets"][0].pop("license")
                        b["assets"][0].pop("width")
                    result = inspect_intake(b, requirements=requirements, asset_identities=identities)
                    self.assertEqual(result.status, "needs_owner_input")
                    self.assertEqual([(q.id, q.paths, q.prompt) for q in result.questions],
                                     [(group, (path,), prefix + phrase + ".")])
                    if path.endswith(".license"):
                        self.assertEqual(result.controller_pending, ("brief.assets[0].width",))
                    self.assertIsNone(result.binding)

    def test_complete_owner_no_ask_and_exact_text(self):
        b = _brief()
        b["copy"]["headline"] = "  한 줄 <보기> & 확인  "
        req = _req(b)
        saved = deepcopy((b,req))
        # The pure intake itself does not read files.
        with patch("builtins.open", side_effect=AssertionError("unexpected file access")):
            result = inspect_intake(b, requirements=req)
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.questions, ())
        self.assertEqual(result.brief, validate_brief(b))
        self.assertEqual(result.brief["copy"], b["copy"])
        self.assertEqual(result.brief["audience"], "")
        self.assertEqual(result.brief["constraints"]["tone"], "")
        self.assertEqual((b,req), saved)
        f = freeze_plan(result.brief)
        self.assertEqual(f.brief_sha256, result.binding.brief_sha256)
        self.assertEqual(resolve_choice(result.brief, f, canonical_bytes({
            "choice_id": f.eligible_choice_ids[0]}))["brief_id"], b["id"])
        result.brief["copy"]["headline"] = "altered return value"
        self.assertEqual((b,req), saved)

    def test_missing_versus_explicit_empty_rows_and_mechanical_defaults(self):
        b = _brief()
        for key in ("id","schema","audience","actions","assets"):
            b.pop(key)
        b["constraints"].pop("tone")
        b["constraints"].pop("preserve_marker_scope")
        r = inspect_intake(b)
        self.assertEqual(r.status, "needs_owner_input")
        self.assertEqual(r.questions[0].paths, ("brief.actions",))
        b["actions"] = []
        b["evidence"] = []
        r = inspect_intake(b)
        self.assertEqual(r.status, "ready")
        self.assertEqual(r.brief["actions"], [])
        self.assertEqual(r.brief["assets"], [])
        self.assertEqual(r.brief["evidence"], [])
        self.assertEqual(r.brief["audience"], "")
        self.assertEqual(r.brief["schema"], "dmh.brief.v1")
        self.assertTrue(r.brief["id"].startswith("brief-"))
        self.assertEqual(inspect_intake(b).binding, r.binding)
        self.assertIsNone(r.binding.requirements_sha256)
        # Explicit empty optional supporting text remains owner data; the
        # separate planner decides whether there is a compatible formula.
        b["copy"]["adjacent_lead"] = ""
        self.assertEqual(inspect_intake(b).status, "ready")

    def test_proposed_draft_needs_approval_and_changed_binding_stale(self):
        b = _brief()
        req = _req(b)
        p = inspect_intake(b, origin="proposal", requirements=req, context_sha256="a"*64)
        self.assertEqual(p.status, "proposal")
        q = inspect_intake(b, origin="proposal", requirements=req, context_sha256="a"*64,
                           approval=p.binding)
        self.assertEqual(q.status, "ready")
        self.assertEqual(p.binding, q.binding)
        for kind in ("copy","action","requirements","context"):
            other = deepcopy(b)
            r = deepcopy(req)
            context = "a"*64
            if kind=="copy":
                other["copy"]["headline"]="편지를 확인하는 방법"
                r["fixed_copy"]=deepcopy(other["copy"])
            elif kind=="action":
                other["actions"][0]["label"]="확인 사항 보기"
            elif kind=="requirements":
                r["copy"]["optional_ui_labels"]=["안내"]
            else:
                context="b"*64
            with self.subTest(kind=kind):
                z=inspect_intake(other, origin="proposal", requirements=r, context_sha256=context,
                                 approval=p.binding)
                self.assertEqual(z.status, "stale_approval")
                self.assertNotEqual(z.binding.identity_sha256, p.binding.identity_sha256)
                if kind in ("requirements","context"):
                    self.assertEqual(z.binding.brief_sha256, p.binding.brief_sha256)
        fresh = freeze_plan(b)
        edited=deepcopy(b);edited["copy"]["headline"]="다른 제목"
        with self.assertRaises(ContractError):
            resolve_choice(edited, fresh, canonical_bytes({"choice_id":fresh.eligible_choice_ids[0]}))

    def test_unknown_media_rights_and_measured_metadata_stay_explicit(self):
        b, records = _media()
        a=b["assets"][0]
        a["license"]=None
        a["width"]=None
        result=inspect_intake(b)
        self.assertEqual(result.status,"needs_owner_input")
        self.assertEqual(result.questions[0].id,"media")
        self.assertIn("brief.assets[0].license",result.questions[0].paths)
        self.assertIn("brief.assets[0].width",result.controller_pending)
        a["license"]="Owner-supplied authorized metadata"
        result=inspect_intake(b)
        self.assertEqual(result.status,"needs_controller_input")
        self.assertEqual(result.questions,())
        a["width"]=20
        result=inspect_intake(b)
        self.assertEqual(result.status,"needs_controller_input")
        self.assertEqual(result.controller_pending,("asset_identities",))
        # Declared and authorized metadata from controller, not file proof.
        result=inspect_intake(b,asset_identities=records,requirements=_req(b,required=True))
        self.assertEqual(result.status,"ready")
        self.assertEqual(result.brief["assets"][0]["license"],a["license"])
        changed=deepcopy(records);changed[0]["sha256"]="b"*64
        q=inspect_intake(b,asset_identities=changed,requirements=_req(b,required=True),
                         approval=result.binding)
        self.assertEqual(q.status,"stale_approval")
        self.assertEqual(q.binding.brief_sha256,result.binding.brief_sha256)
        self.assertNotEqual(q.binding.asset_identities_sha256,result.binding.asset_identities_sha256)
        for key,bad in (("authorized",False),("authorized",None),("width",21),
                        ("sha256","wrong"),("bytes",True),("path","assets/other.png")):
            r=deepcopy(records);r[0][key]=bad
            with self.subTest(key=key,bad=bad):
                self.assertEqual(inspect_intake(b,asset_identities=r).status,"refused")

    def test_required_meaningful_image_alt_question_only_if_used(self):
        b, records=_media()
        b["assets"][0]["alt"]=""
        r=inspect_intake(b,requirements=_req(b,required=True),asset_identities=records)
        self.assertEqual(r.status,"needs_owner_input")
        self.assertEqual(r.questions[0].paths,("brief.assets[0].alt",))
        r=inspect_intake(b,requirements=_req(b),asset_identities=records)
        self.assertEqual(r.status,"ready")

    def test_unsupported_or_invalid_supplied_data_refused_not_silently_changed(self):
        b=_brief()
        for mode in ("external","scope","font","unknown","wrong_req","unknown_context"):
            value=deepcopy(b)
            req=None
            context=None
            if mode=="external": value["actions"][0]["href"]="https://example.invalid"
            elif mode=="scope": value["constraints"]["preserve_marker_scope"]=False
            elif mode=="font": value["constraints"]["font_pack"]="en_fraunces_dm"
            elif mode=="unknown": value["copy"]["extra"]="another header"
            elif mode=="wrong_req": req=_req(value);req["fixed_copy"]["headline"]="unapproved wording"
            else: context="not a digest"
            saved=deepcopy(value)
            with self.subTest(mode=mode):
                result=inspect_intake(value,requirements=req,context_sha256=context)
                self.assertEqual(result.status,"refused")
                self.assertIsNone(result.binding)
                self.assertEqual(value,saved)
        value=deepcopy(b);value["evidence"][0].pop("body")
        result=inspect_intake(value)
        self.assertEqual(result.status,"needs_owner_input")
        self.assertEqual(result.questions[0].paths,("brief.evidence[0].body",))
        value=deepcopy(b);value["constraints"]["font_pack"]="ko_wanted_variable"
        value["copy"]["headline"]="한"
        self.assertEqual(inspect_intake(value).status,"refused")
        for malformed in ({1:"bad"}, {"goal":float("nan")},{"actions":(1,2)}):
            self.assertEqual(inspect_intake(malformed).status,"refused")


if __name__ == "__main__":
    unittest.main()

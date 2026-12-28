"""Measured Korean variable-pack contract and unchanged generic fixed choice.

No rendering, actual glyph selection, font installs, asset downloads or owner
approval inference. Palette report fixtures are synthetic data only.
"""
from __future__ import annotations

from copy import deepcopy
import unicodedata
import unittest

from dmh.catalog import plan
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.contract import ContractError, validate_brief, validate_recipe
from dmh.font_pack import PACK_ID, KO_PACK_ID, font_pack_coverage
from test_choice import brief, action
from test_palette_choice import selection


def _korean(media=False):
    b = brief(media)
    b.update(locale="ko", subject="작은 기록", goal="원본 연습 페이지", audience="독자")
    b["copy"] = {
        "headline": "오늘 읽은 한 줄",
        "lead": "마음에 남은 “한 줄”을 기록해 보세요.",
        "adjacent_heading": "두 가지 기록 연습",
        "adjacent_lead": "내 생각을 천천히 적어 봅니다.",
    }
    for a in b["actions"]:
        a["label"] = "기록 연습 보기"
    for i, e in enumerate(b["evidence"]):
        e.update(title=("한 줄 고르기", "내 말로 적기")[i],
                 body=("지금 마음에 남는 문장을 골라 봅니다.",
                       "문장 옆에 짧은 생각을 덧붙입니다.")[i],
                 label=("01 — 고르기", "02 — 적기")[i])
    for a in b["assets"]:
        a["alt"] = "원본 예시 재료"
    b["constraints"]["font_pack"] = KO_PACK_ID
    return b


class KoreanPackContractChoiceTests(unittest.TestCase):
    def test_korean_precomposed_lock_and_no_input_normalization(self):
        b = _korean(True)
        before = deepcopy(b)
        canonical = validate_brief(b)
        self.assertEqual(canonical["constraints"]["font_pack"], KO_PACK_ID)
        self.assertEqual(canonical["copy"], b["copy"])
        self.assertEqual(canonical["actions"], b["actions"])
        self.assertEqual(canonical["evidence"], b["evidence"])
        self.assertEqual(canonical["assets"], b["assets"])
        self.assertEqual(canonical, validate_brief(canonical))
        self.assertEqual(b, before)
        for text in ("한글 가나다 가나다", "“한 줄” — 01", "ㄱ", "가", "힣"):
            self.assertEqual(font_pack_coverage(KO_PACK_ID, text), "measured_codepoints")

    def test_locale_pairing_is_explicit_not_inferred_from_supported_scalars(self):
        b = _korean()
        english = brief()
        english["constraints"]["font_pack"] = KO_PACK_ID
        with self.assertRaisesRegex(ContractError, "requires a Korean brief"):
            validate_brief(english)
        b["constraints"]["font_pack"] = PACK_ID
        with self.assertRaisesRegex(ContractError, "requires an English brief"):
            validate_brief(b)
        for invalid in ("wanted", "unknown", None, 1, True, [KO_PACK_ID], "fonts/wanted/font.woff2"):
            b["constraints"]["font_pack"] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ContractError, "brief.constraints.font_pack"):
                validate_brief(b)

    def test_korean_decomposed_unmeasured_rejected_in_all_visible_roles_no_rewriting(self):
        fields = [("subject", None, None)] + [
            ("copy", None, k) for k in ("headline", "lead", "adjacent_heading", "adjacent_lead")
        ] + [("actions",0,"label"), ("evidence",1,"title"), ("evidence",1,"body"),
             ("evidence",1,"label"), ("assets",1,"alt")]
        for text, reason in ((unicodedata.normalize("NFD", "한"), "known missing"),
                             ("☕", "unmeasured")):
            for field, i, key in fields:
                b = _korean(True)
                if key is None:
                    b[field] = text
                elif i is None:
                    b[field][key] = text
                else:
                    b[field][i][key] = text
                saved = deepcopy(b)
                with self.subTest(reason=reason, field=field, key=key):
                    with self.assertRaisesRegex(ContractError, "native font pack coverage refused: " + reason):
                        validate_brief(b)
                    self.assertEqual(b, saved)
                    b["constraints"].pop("font_pack")
                    no_pack = validate_brief(b)
                    # No writing/normalization of the original text even
                    # when a separately chosen system font brief admits it.
                    value = no_pack[field] if key is None else (
                        no_pack[field][key] if i is None else no_pack[field][i][key])
                    self.assertEqual(value, text)
        b = _korean()
        b["goal"] = "☕"  # not a rendered role
        self.assertEqual(validate_brief(b)["goal"], "☕")

    def test_fixed_korean_choice_does_not_change_layout_palette_or_ornament_roster(self):
        for media in (False, True):
            for ornament in (False, True):
                b = _korean(media)
                b["constraints"]["allow_ornament"] = ornament
                default = deepcopy(b)
                default["constraints"].pop("font_pack")
                expected = plan(default)
                for c in expected["choices"]:
                    c["recipe"]["theme"]["font_pair"] = KO_PACK_ID
                self.assertEqual(plan(b), expected)
                f = freeze_plan(b)
                self.assertEqual(f.plan, expected)
                self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
                self.assertEqual(f.packet["theme_domains"]["font_pair"], [KO_PACK_ID])
                self.assertTrue(f.packet["choices"])
                for card in f.packet["choices"]:
                    self.assertEqual(card["theme"]["font_pair"], KO_PACK_ID)
                    r = resolve_choice(b, f, action(card["id"]))
                    self.assertEqual(r, validate_recipe(r, b))
                    self.assertEqual(r["theme"]["font_pair"], KO_PACK_ID)
                    self.assertEqual(resolve_choice(b, f, action(card["id"], {"theme":{
                        "font_pair": KO_PACK_ID}})), r)

    def test_korean_font_selection_rejects_cross_pack_fallback_and_stale_brief(self):
        b = _korean()
        f = freeze_plan(b)
        key = f.eligible_choice_ids[0]
        for bad in (PACK_ID, "system_sans", "system_editorial", None, 1, [KO_PACK_ID]):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                resolve_choice(b, f, action(key, {"theme":{"font_pair": bad}}))
        old = deepcopy(b)
        old["constraints"].pop("font_pack")
        with self.assertRaises(ContractError):
            resolve_choice(old, f, action(key))
        system = freeze_plan(old)
        with self.assertRaises(ContractError):
            resolve_choice(old, system, action(system.eligible_choice_ids[0], {
                "theme":{"font_pair": KO_PACK_ID}}))

    def test_korean_pair_separate_palette_binding_and_ornament_subset(self):
        b = _korean(True)
        b["constraints"]["allow_ornament"] = True
        palette = selection(b)
        full = freeze_plan(b, palette_selection=palette)
        art = [c["id"] for c in full.plan["choices"]
               if c["recipe"]["hero"]["variant"] == "ornament"]
        self.assertEqual(len(art), 2)
        f = freeze_plan(b, palette_selection=palette, eligible_choice_ids=[art[-1]])
        self.assertEqual(f.eligible_choice_ids, (art[-1],))
        self.assertEqual(f.packet["theme_domains"]["font_pair"], [KO_PACK_ID])
        self.assertEqual(f.packet["theme_domains"]["palette_id"], palette["ids"])
        self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
        r = resolve_choice(b, f, action(art[-1], {"theme":{"palette_id":"art_dark","font_pair":KO_PACK_ID},
                               "treatments":{"semantic_ornament":{"form":"weave","repeats":4}}}))
        self.assertEqual(r["theme"]["font_pair"], KO_PACK_ID)
        self.assertEqual(r["theme"]["palette"], palette["palettes"]["art_dark"])
        self.assertEqual(next(t for t in r["treatments"] if t["id"]=="semantic_ornament")["knobs"]["repeats"], 4)
        old = deepcopy(b)
        old["constraints"].pop("font_pack")
        with self.assertRaisesRegex(ContractError, "stale brief identity"):
            freeze_plan(b, palette_selection=selection(old))

    def test_existing_en_pack_with_palette_ornament_subset_exact_identity(self):
        # Exact pre-KO observation from font-en-integrated, not a new golden.
        b = brief(True)
        b["constraints"].update(font_pack=PACK_ID, allow_ornament=True)
        f = freeze_plan(b, palette_selection=selection(b), eligible_choice_ids=["p1","p3"])
        self.assertEqual((f.brief_sha256, f.plan_sha256, f.packet_sha256,
                          f.identity_sha256, f.eligibility_sha256), (
            "8103c0878752d138ccb4d0b71431fd14e9b8204638ee7a7a0523bcf3622db767",
            "85a466dea1b39a00402442cfd4d7b7982c47102673825aa951c0ba9b11229dda",
            "f2df6f4e0124b740278839e8937f33e77d41e70828815787bf066e3114b419f3",
            "3c203a98bf7f99f0721f96b9fa50c7c5bf1e61badfd9089f351e4fab99e47f55",
            "602c29e38767fcb8adb8ff85453505b32cf3c3db267aa8e004e97249fe9e087d"))


if __name__ == "__main__":
    unittest.main()

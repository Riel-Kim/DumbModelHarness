"""Controller palette approval and exact compact choice protocol regressions.

All report data here is a synthetic structural fixture: no real raster
sampling, asset reads, model responses, or claims of actual human approval.
The separate optional decoder has its own source/sample tests.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import hashlib
import unittest

from dmh.catalog import plan
from dmh.choice import canonical_bytes, expand_packet_plan, freeze_plan, resolve_choice
from dmh.contract import ContractError, PALETTE_ROLES, contrast_ratio, validate_brief, validate_recipe
from dmh.palette_selection import build_palette_selection, validate_palette_selection
from test_choice import action, brief, choose


_LIGHT = {"canvas": "#fdf6ea", "surface": "#fffdf7", "ink": "#2c251d",
          "muted": "#5e574a", "accent": "#7b3026", "accent_ink": "#ffffff", "border": "#c6b298"}
_DARK = {"canvas": "#202838", "surface": "#30394a", "ink": "#fff5df",
         "muted": "#d5cdbd", "accent": "#e2b574", "accent_ink": "#202838", "border": "#656f80"}
_SECONDARY = {"canvas": "#f4faf7", "surface": "#ffffff", "ink": "#20362c",
              "muted": "#405c50", "accent": "#265849", "accent_ink": "#ffffff", "border": "#adbdaf"}


def modeled_suggestion(id, palette, *, owner=False):
    pairs = (("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
             ("muted", "surface"), ("accent_ink", "accent"))
    return {"id": id, "palette": dict(palette),
            "role_provenance": {
                k: {"sample_swatches": [] if owner else ["dominant"],
                    "derivation": "synthetic control only", "observed_pixel_claim": False}
                for k in PALETTE_ROLES
            },
            "nominal_contrast": {f"{f}_on_{g}": round(contrast_ratio(palette[f], palette[g]), 6)
                                 for f, g in pairs}}


def modeled_report(b, *, owner=False):
    r = {"schema": "dmh.palette-suggestions.v1", "brief_id": b["id"],
         "theme_applied": False, "actual_render_contrast": "UNOBSERVED",
         "human_quality": "UNOBSERVED"}
    if owner:
        pal = {k: v.upper() for k, v in _LIGHT.items()}
        return {**r, "status": "explicit_theme", "reason": "owner_roles_unchanged",
                "asset": None, "sample": None,
                "suggestions": [modeled_suggestion("owner_supplied", pal, owner=True)]}
    a = b["assets"][0]
    w, h = a["width"], a["height"]
    nx, ny = min(48, w), min(48, h)
    return {**r, "status": "available", "reason": "sampled_art_suggestions_only",
            "asset": {"id": a["id"], "path": a["path"], "sha256": "a" * 64,
                      "bytes": 9876, "declared_width": w, "declared_height": h,
                      "expected_sha256_matched": True},
            "sample": {"method": "uniform_pixel_grid_centres_v1",
                       "colour_basis": "decoder RGB code values, not perceptual measurement",
                       "columns": nx, "rows": ny, "positions": nx * ny,
                       "near_opaque_pixels": nx * ny, "excluded_alpha_positions": 0,
                       "minimum_alpha": 250, "decoded_width": w, "decoded_height": h,
                       "decoder": "Pillow synthetic report fixture", "embedded_icc_present": False,
                       "icc_transform_applied": False, "exif_orientation_applied": False,
                       "swatches": {"dominant": {"hex": "#aa6633", "actual_observed_member": True,
                                                 "member_count": nx * ny, "sample_fraction": 1.0,
                                                 "selection": "synthetic group metadata"}}},
            "suggestions": [modeled_suggestion("art_light", _LIGHT),
                            modeled_suggestion("art_dark", _DARK),
                            modeled_suggestion("art_light_secondary", _SECONDARY)]}


def selection(b):
    return build_palette_selection(b, modeled_report(b),
                                   ["art_dark", "art_light"], default_id="art_light")


class PaletteChoiceTests(unittest.TestCase):
    def test_legacy_identity_actual_ornament_stage_pins_and_none_unchanged(self):
        # Independently captured from the exact prior ornament-stage catalog
        # 2b52881b... and no selection path, not from this change.
        old = {
            "text": ("eed849138b1adb5a1db53b654315ff3c63d7421c57dfbdff7a802fb42f9593a4",
                     "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038",
                     "5110796a83a2b674e3cd345c06f0b4775061862d471a4641e7bb0b3696e4cca8",
                     "96bd48343c234a6a9f019094504314ac53d1599a19e8e00a214dd4b490fcfb3e"),
            "media": ("9a0e80d7eb2c9321477280c697e09fbe46abf51f7cbb40c34a0180007e6a80ba",
                      "68d97fea554d5e527f40b1cb9ce64abaf4ab5d152f266d4ec1b0285abcfed32f",
                      "c2b22ac1bfe3f03945ff44aa93279edd2d58d3f9032f3fc846876ebac77b7e3b",
                      "5c59ffca1c57aad97b976ef519b4500f72937ada2f03f3a0465327f4cb58ac5d"),
            "ornament": ("2bf6c2fc2ede274a957782150e54a796ae00539b8ec077b41ff9d0fa3008804d",
                         "7d8fca49260093208ee22e55b72a6d7b3413433b8fd60f8e40efbc21724b4dec",
                         "1a74f183960d46a56e43adc9f85990b75fc942f6674a494cc5a0abca7beca928",
                         "229cebdece93aa6adc65b18c99afbee221ef26db3b5cf1db90a3e24a0761ff38"),
            "explicit-subset": ("bd9678c02ee4f4897d3aeced82a838c51d55bdb2a22ff34ae6b0aab5209ed185",
                                "d5a2d69990d350252f364cade48abcf323ee0b81889d4b89226475bc1eb3bb6a",
                                "e3eca9347929a26d2616fe3a71e3ed25075d12ad9fcf641416150a96f9d6665f",
                                "49e3671d2a6b5c88dc5077be225edf16999ac83ffa6c84248d922e3392752bea"),
        }
        for kind, expected in old.items():
            with self.subTest(kind=kind):
                b = brief(kind != "text")
                opts = {}
                if kind in ("ornament", "explicit-subset"):
                    b["constraints"]["allow_ornament"] = True
                if kind == "explicit-subset":
                    opts["eligible_choice_ids"] = ["p1", "p3"]
                f = freeze_plan(b, **opts)
                self.assertEqual((f.plan_sha256, f.packet_sha256, f.identity_sha256, f.eligibility_sha256), expected)
                self.assertEqual(f, freeze_plan(b, palette_selection=None, **opts))
                self.assertNotIn("palette_selection", f.plan)
                self.assertNotIn("palette_selection", f.packet["plan"])
                self.assertNotIn("palette_id", f.packet["theme_domains"])
                self.assertIn("palette", f.packet["theme_domains"])

    def test_build_selection_pins_exact_report_brief_and_approved_ids(self):
        b = brief(True)
        r = modeled_report(b)
        before = deepcopy((b, r))
        chosen = build_palette_selection(b, r, ["art_light_secondary", "art_light"],
                                         default_id="art_light_secondary")
        self.assertEqual(chosen["ids"], ["art_light", "art_light_secondary"])
        self.assertEqual(chosen["default_id"], "art_light_secondary")
        self.assertEqual(chosen["palettes"], {"art_light": _LIGHT, "art_light_secondary": _SECONDARY})
        self.assertEqual(chosen["source"]["report_sha256"], hashlib.sha256(canonical_bytes(r)).hexdigest())
        self.assertEqual(chosen["brief_sha256"], hashlib.sha256(canonical_bytes(validate_brief(b))).hexdigest())
        self.assertEqual(chosen["source"]["asset_sha256"], "a" * 64)
        self.assertTrue(chosen["source"]["expected_asset_sha256_matched"])
        self.assertEqual(validate_palette_selection(b, chosen), chosen)
        self.assertEqual((b, r), before)
        altered = deepcopy(b)
        altered["copy"]["headline"] += " today"
        with self.assertRaises(ContractError):
            validate_palette_selection(altered, chosen)
        chosen["palettes"]["art_light"]["accent"] = "#000000"
        self.assertEqual(r, before[1])

    def test_bad_report_or_explicit_approval_is_not_legacy_fallback(self):
        b = brief(True)
        base = modeled_report(b)
        for target, key, value in (
            ("", "status", "unavailable"), ("", "brief_id", "other"),
            ("", "actual_render_contrast", "PASS"),
            ("asset", "expected_sha256_matched", None),
            ("asset", "expected_sha256_matched", False),
            ("asset", "path", "assets/other.webp"),
            ("asset", "id", "not-declared"),
            ("asset", "sha256", "x" * 64),
            ("asset", "bytes", 0),
            ("sample", "decoded_width", 1),
            ("sample", "near_opaque_pixels", 0),
        ):
            r = deepcopy(base)
            (r[target] if target else r)[key] = value
            with self.subTest(target=target, key=key, value=value):
                with self.assertRaises(ContractError):
                    build_palette_selection(b, r, ["art_light"], default_id="art_light")
        for ids, default in (([], "art_light"), (["art_light", "art_light"], "art_light"),
                             (["imaginary"], "imaginary"), (["art_light"], "art_dark"),
                             (["art_light"], None), ("art_light", "art_light")):
            with self.subTest(ids=ids, default=default):
                with self.assertRaises(ContractError):
                    build_palette_selection(b, base, ids, default_id=default)
        for edit in ("missing_role", "bad_colour", "low_contrast", "false_contrast"):
            r = deepcopy(base)
            pal = r["suggestions"][0]["palette"]
            if edit == "missing_role":
                del pal["ink"]
            elif edit == "bad_colour":
                pal["accent"] = "red"
            elif edit == "low_contrast":
                pal["ink"] = pal["canvas"]
            else:
                r["suggestions"][0]["nominal_contrast"]["ink_on_canvas"] = 99
            with self.subTest(edit=edit):
                with self.assertRaises(ContractError):
                    build_palette_selection(b, r, ["art_light"], default_id="art_light")
        chosen = selection(b)
        for edit in ("wrong_scope", "missing_role", "wrong_default", "unapproved_extra"):
            d = deepcopy(chosen)
            if edit == "wrong_scope":
                d["source"]["decoded_width"] = 1
            elif edit == "missing_role":
                del d["palettes"]["art_light"]["ink"]
            elif edit == "wrong_default":
                d["default_id"] = "unknown"
            else:
                d["palettes"]["unapproved"] = _SECONDARY
            with self.subTest(edit=edit):
                with self.assertRaises(ContractError):
                    plan(b, palette_selection=d)
        with self.assertRaises(ContractError):
            freeze_plan(b, palette_selection={})

    def test_exact_geometry_roster_single_table_projection_and_default(self):
        b = brief(True)
        chosen = selection(b)
        before = deepcopy((b, chosen))
        legacy = plan(b)
        f = freeze_plan(b, palette_selection=chosen)
        self.assertEqual(f, freeze_plan(deepcopy(b), palette_selection=deepcopy(chosen)))
        self.assertEqual(f.source_plan, plan(b, palette_selection=chosen))
        self.assertEqual(f.plan["palette_selection"], chosen)
        self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
        self.assertEqual(f.packet["palettes"], chosen["palettes"])
        self.assertNotIn("palettes", f.packet["plan"]["palette_selection"])
        self.assertEqual(f.packet["theme_domains"]["palette_id"], chosen["ids"])
        self.assertNotIn("palette", f.packet["theme_domains"])
        restored = deepcopy(f.plan)
        del restored["palette_selection"]
        for card, old in zip(restored["choices"], legacy["choices"]):
            self.assertEqual(card["id"], old["id"])
            self.assertEqual(card["recipe"]["theme"]["palette"], _LIGHT)
            card["recipe"]["theme"]["palette"] = old["recipe"]["theme"]["palette"]
        self.assertEqual(restored, legacy)
        self.assertTrue(all(c["theme"]["palette_id"] == "art_light" for c in f.packet["choices"]))
        self.assertEqual((b, chosen), before)

    def test_selection_is_atomic_whole_map_and_repair_default(self):
        b = brief(True)
        f = freeze_plan(b, palette_selection=selection(b))
        base = f.plan["choices"][0]
        initial = resolve_choice(b, f, action(base["id"]))
        self.assertEqual(initial, base["recipe"])
        changed = resolve_choice(b, f, action(base["id"], {"theme": {"palette_id": "art_dark"}}))
        expected = deepcopy(base["recipe"])
        expected["theme"]["palette"] = _DARK
        self.assertEqual(changed, expected)
        self.assertEqual(validate_recipe(changed, b), expected)
        # A repair is a new response, not a patch over the previous palette.
        self.assertEqual(resolve_choice(b, f, action(base["id"])), initial)
        changed["theme"]["palette"]["canvas"] = "#000000"
        self.assertEqual(resolve_choice(b, f, action(base["id"], {"theme": {"palette_id": "art_dark"}})), expected)

    def test_actor_cannot_add_palette_id_or_override_raw_roles_in_opt_in(self):
        b = brief(True)
        f = freeze_plan(b, palette_selection=selection(b))
        key = f.plan["choices"][0]["id"]
        for override in ({"palette_id": "art_light_secondary"}, {"palette_id": True},
                         {"palette": {"accent": "#112233"}}, {"palette": _LIGHT},
                         {"palette_id": "art_dark", "palette": {}},
                         {"palette_id": "owner_supplied"}):
            with self.subTest(override=override):
                with self.assertRaises(ContractError):
                    resolve_choice(b, f, action(key, {"theme": override}))
        old = freeze_plan(b)
        with self.assertRaises(ContractError):
            resolve_choice(b, old, action(old.plan["choices"][0]["id"],
                                          {"theme": {"palette_id": "art_dark"}}))
        legacy = resolve_choice(b, old, action(old.plan["choices"][0]["id"],
                                               {"theme": {"palette": {"accent": "#184f36"}}}))
        self.assertEqual(legacy["theme"]["palette"]["accent"], "#184f36")

    def test_palette_and_ornament_subset_domains_are_independent(self):
        b = brief(True)
        b["constraints"]["allow_ornament"] = True
        chosen = selection(b)
        full = freeze_plan(b, palette_selection=chosen)
        ornament = choose(full, ("split", "ornament"))
        image = choose(full, ("split", "image"))
        f = freeze_plan(b, eligible_choice_ids=[ornament["id"], image["id"]],
                        palette_selection=chosen)
        self.assertEqual(f.source_plan, full.source_plan)
        self.assertEqual(f.plan["palette_selection"], chosen)
        self.assertEqual(f.packet["treatment_domains"]["semantic_ornament"]["choice_ids"], [ornament["id"]])
        self.assertEqual(canonical_bytes(expand_packet_plan(f.packet)), f.plan_bytes)
        r = resolve_choice(b, f, action(ornament["id"], {
            "theme": {"palette_id": "art_dark"},
            "treatments": {"semantic_ornament": {"repeats": 4}},
        }))
        expected = deepcopy(ornament["recipe"])
        expected["theme"]["palette"] = _DARK
        next(t for t in expected["treatments"] if t["id"] == "semantic_ornament")["knobs"]["repeats"] = 4
        self.assertEqual(r, expected)
        other = next(c for c in full.plan["choices"] if c["id"] not in f.eligible_choice_ids)
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(other["id"], {"theme": {"palette_id": "art_light"}}))

    def test_explicit_owner_theme_and_no_candidate_do_not_invent_option(self):
        b = brief()
        report = modeled_report(b, owner=True)
        selection_record = build_palette_selection(b, report, ["owner_supplied"], default_id="owner_supplied")
        self.assertEqual(selection_record["palettes"], {"owner_supplied": _LIGHT})
        self.assertEqual(selection_record["source"]["kind"], "owner_supplied")
        self.assertIsNone(selection_record["source"]["asset_sha256"])
        self.assertEqual(selection_record["source"]["report_sha256"], hashlib.sha256(canonical_bytes(report)).hexdigest())
        f = freeze_plan(b, palette_selection=selection_record)
        self.assertEqual(f.packet["palettes"], {"owner_supplied": _LIGHT})
        self.assertEqual(resolve_choice(b, f, action(f.plan["choices"][0]["id"]))["theme"]["palette"], _LIGHT)
        with self.assertRaises(ContractError):
            resolve_choice(b, f, action(f.plan["choices"][0]["id"], {"theme": {"palette_id": "art_dark"}}))
        empty = brief()
        empty["evidence"], empty["copy"]["adjacent_lead"] = [], " "
        choice = build_palette_selection(empty, modeled_report(empty, owner=True),
                                         ["owner_supplied"], default_id="owner_supplied")
        g = freeze_plan(empty, palette_selection=choice)
        self.assertEqual(g.plan["choices"], [])
        self.assertEqual(g.packet["response"], "No eligible choices; no response is admitted.")
        self.assertEqual(canonical_bytes(expand_packet_plan(g.packet)), g.plan_bytes)
        with self.assertRaises(ContractError):
            resolve_choice(empty, g, action("p1"))

    def test_stale_packet_and_approval_projection_fail_closed(self):
        b = brief(True)
        f = freeze_plan(b, palette_selection=selection(b))
        packet = f.packet
        packet["palettes"]["art_light_secondary"] = _SECONDARY
        with self.assertRaises(ContractError):
            expand_packet_plan(packet)
        packet = f.packet
        packet["choices"][0]["theme"]["palette_id"] = "art_dark"
        with self.assertRaises(ContractError):
            expand_packet_plan(packet)
        packet = f.packet
        packet["palettes"]["art_light"]["accent"] = "#000000"
        broken = replace(f, packet_bytes=canonical_bytes(packet))
        with self.assertRaises(ContractError):
            resolve_choice(b, broken, action(f.plan["choices"][0]["id"]))

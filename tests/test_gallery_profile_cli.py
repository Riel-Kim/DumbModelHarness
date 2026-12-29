"""Controller-selected gallery profile transport; no provider or renderer.

Pure tests exercise the actual planner, compiler/checkers and frame hashes.
Only the local font-byte and publication seams are simulated where marked.
Optional operator-supplied original font packs enable real file CLI roundtrips.
"""
from copy import deepcopy
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dmh import catalog, choice, cli, repair_local
from dmh.compiler import compile_page
from dmh.contract import ContractError
from test_gallery_rail_choice import rail_fixture, rail_cards, raw
from test_choice import brief as ordinary_brief
from test_compiler import _without_standalone_canvas_style
from test_cli import _png


PROFILE = ("--catalog-profile", "intro-gallery-rail")
REQ = ("--requirements", "req")
FONT = ("--font-pack-root", "/synthetic-font-seam")


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = cli.main([str(v) for v in argv])
    return rc, out.getvalue().encode("utf-8"), err.getvalue().encode("utf-8")


class GalleryProfilePureTests(unittest.TestCase):
    def harness(self, b, q, *, answer=None):
        # Only caller-input files/final publication and font bytes are mocked.
        # The installed extension and base still use actual bounded local reads.
        self.files = {"brief": choice.canonical_bytes(b), "req": choice.canonical_bytes(q)}
        self.files["answer"] = answer or b'{"choice_id":"p1"}'
        actual_read = cli._read_inputs

        def read(specs):
            if tuple(p for p, _ in specs) == (catalog.GALLERY_CATALOG, catalog.DEFAULT_CATALOG):
                return actual_read(specs)
            inputs = [(str(p), self.files[str(p)]) for p, _ in specs]
            def verify():
                if any(self.files[p] != data for p, data in inputs):
                    raise ContractError("simulated changed caller input")
            return [data for _, data in inputs], verify

        def publish(path, data, verify):
            verify()
            self.assertNotIn(str(path), self.files)
            verify()
            self.files[str(path)] = data

        for name, kwargs in (
            ("_read_inputs", {"side_effect": read}),
            ("_font_payload", {"return_value": ({}, {"synthetic": True})}),
            ("_publish_file", {"side_effect": publish}),
        ):
            p = patch.object(cli, name, **kwargs)
            self.addCleanup(p.stop)
            setattr(self, name.removeprefix("_") + "_mock", p.start())

    def freeze(self, name="frame", *extra, profile=True):
        rc, packet, err = call("freeze", "brief", "--frame-out", name, *FONT, *REQ,
                               *(PROFILE if profile else ()), *extra)
        self.assertEqual((rc, err), (0, b""))
        frame = cli._decode_frame(self.files[name])
        self.assertEqual(packet, frame.packet_bytes)
        return frame

    def resolve(self, frame="frame", name="recipe", *extra, profile=True):
        return call("resolve", "brief", frame, "answer", "--recipe-out", name,
                    *REQ, *(PROFILE if profile else ()), *extra)

    def test_new_profile_header_preserves_legacy_and_existing_rail_recipe_html(self):
        self.assertEqual(choice.freeze_plan(ordinary_brief()).packet_sha256,
                         "4396dabf086ff369e91823c78102730c1de883f1666ddea4070ccd65d0b8e038")
        # Independently recorded pre-profile-marker private development pins.
        prior = {
            "en": ("7d3e4a7f49f55678e78ef5a1b9ccf0b5eff260f51bdcda80c53113f9a0cfd7b9",
                   "aa8dde78451045b7fc7773f9b987770cb47a11866c45aa7f9efa2ef333d018be",
                   "ffa44ffce2d173b3a0eac8afe3f35fe60184eefd9b8f86a0224b26dad07756f5"),
            "ko": ("12fe32ab4cb3e97031d216630aebc82ccbaac4dce3607cbd17cb9b2a5d532766",
                   "4b95a24c555b1f18db65bc0b9c1bc451454566160a033e515ed1f989540068f8",
                   "77be1ed0898a876aed3a62ef0b6e7549f2cbd3ea77d63d16cde5b7db1604ccd0"),
        }
        for loc, pins in prior.items():
            b, _, q = rail_fixture(loc)
            ordinary = choice.freeze_plan(b, requirements=q)
            self.assertNotIn("catalog_profile", ordinary.plan)
            frame = choice.freeze_plan(b, requirements=q, catalog_path=catalog.GALLERY_CATALOG)
            self.assertEqual(frame.source_plan["catalog_profile"], "intro-gallery-rail")
            self.assertEqual(frame.packet["plan"]["catalog_profile"], "intro-gallery-rail")
            self.assertNotEqual(frame.identity_sha256, pins[0])
            self.assertEqual(choice.canonical_bytes(choice.expand_packet_plan(frame.packet)), frame.plan_bytes)
            r = choice.resolve_choice(b, frame, raw(rail_cards(frame.plan)[0]), requirements=q)
            self.assertEqual(cli._sha(choice.canonical_bytes(r)), pins[1])
            legacy = _without_standalone_canvas_style(compile_page(b, r), b, r)
            self.assertEqual(cli._sha(legacy.encode("utf-8")), pins[2])

    def test_cli_plan_freeze_resolve_profile_repeat_and_actor_no_authority(self):
        b, _, q = rail_fixture()
        self.harness(b, q)
        rc, out, err = call("plan", "brief", *REQ, *FONT, *PROFILE)
        self.assertEqual((rc, err), (0, b""))
        full = json.loads(out)
        self.assertEqual(full["catalog_profile"], "intro-gallery-rail")
        frame = self.freeze()
        self.assertEqual(frame.source_plan, full)
        self.assertEqual(frame.catalog_sha256, cli._sha(catalog.GALLERY_CATALOG.read_bytes()))
        self.assertEqual(self.resolve(profile=False)[0], 2)
        self.assertNotIn("recipe", self.files)
        self.assertEqual(self.resolve()[0], 0)
        self.assertEqual(json.loads(self.files["recipe"]), rail_cards(full)[0]["recipe"])
        self.files["answer"] = b'{"choice_id":"p1","catalog_profile":"intro-gallery-rail"}'
        self.assertEqual(self.resolve("frame", "forbidden")[0], 2)
        self.assertNotIn("forbidden", self.files)
        self.files["answer"] = b'{"choice_id":"p1"}'
        ordinary = self.freeze("ordinary", profile=False)
        self.assertNotIn("catalog_profile", ordinary.source_plan)
        self.assertEqual(self.resolve("ordinary", "wrong")[0], 2)
        self.assertNotIn("wrong", self.files)
        self.assertEqual(self.resolve("ordinary", "ordinary-recipe", profile=False)[0], 0)
        # Existing arbitrary --catalog data path remains plan-only, and the
        # built-in gallery flag cannot be combined with a caller path.
        self.assertEqual(call("plan", "brief", *REQ, *FONT, "--catalog", catalog.GALLERY_CATALOG)[0], 0)
        with self.assertRaises(SystemExit) as exc:
            call("plan", "brief", *REQ, *FONT, *PROFILE, "--catalog", catalog.GALLERY_CATALOG)
        self.assertEqual(exc.exception.code, 2)
        for prefix in (("plan", "brief", *FONT), ("freeze", "brief", "--frame-out", "missing", *FONT),
                       ("resolve", "brief", "frame", "answer", "--recipe-out", "missing")):
            self.assertEqual(call(*prefix, *PROFILE)[0], 2)
        self.assertNotIn("missing", self.files)

    def test_profile_not_lost_by_eligibility_or_unqualified_pair(self):
        b, _, q = rail_fixture()
        self.harness(b, q)
        frame = self.freeze("subset", "--eligible", "p2")
        self.assertFalse(rail_cards(frame.plan))
        self.assertEqual(len(rail_cards(frame.source_plan)), 1)
        self.assertEqual(frame.plan["catalog_profile"], "intro-gallery-rail")
        self.files["answer"] = b'{"choice_id":"p2"}'
        self.assertEqual(self.resolve("subset", "missing", profile=False)[0], 2)
        self.assertEqual(self.resolve("subset", "selected")[0], 0)
        self.assertNotIn("missing", self.files)
        # Incompatible exact owner roles may retain ordinary siblings only.
        altered = deepcopy(q)
        altered["media"]["evidence"][1].update(required=[], optional=["wide"])
        self.files["req"] = choice.canonical_bytes(altered)
        self.files["answer"] = b'{"choice_id":"p1"}'
        frame = self.freeze("incompatible")
        self.assertFalse(rail_cards(frame.source_plan))
        self.assertIn("GALLERY_RAIL_INCOMPATIBLE", {r["tag"] for r in frame.plan["reasons"]})
        self.assertEqual(self.resolve("incompatible", "missing", profile=False)[0], 2)
        self.assertEqual(self.resolve("incompatible", "ordinary-sibling")[0], 0)
        # Simulated new pair failure is not a successful rail observation.
        self.files["req"] = choice.canonical_bytes(q)
        actual = catalog.prequalify_recipe
        def reject(brief, recipe, req, **kwargs):
            if recipe["hero"]["layout"] == "intro_gallery_rail":
                return "production_rejected"
            return actual(brief, recipe, req, **kwargs)
        with patch.object(catalog, "prequalify_recipe", side_effect=reject):
            frame = self.freeze("static-rejected")
            self.assertFalse(rail_cards(frame.source_plan))
            self.assertIn("GALLERY_RAIL_STATIC_REJECTED", {r["tag"] for r in frame.plan["reasons"]})
            self.assertEqual(self.resolve("static-rejected", "missing", profile=False)[0], 2)
            self.assertEqual(self.resolve("static-rejected", "static-sibling")[0], 0)
        self.assertNotIn("missing", self.files)

    def test_exact_gallery_catalog_and_requirements_custody(self):
        b, _, q = rail_fixture()
        self.harness(b, q)
        frame = self.freeze()
        original_req = self.files["req"]
        changed = deepcopy(q)
        changed["copy"]["optional_ui_labels"].append("changed")
        self.files["req"] = choice.canonical_bytes(changed)
        self.assertEqual(self.resolve()[0], 2)
        self.files["req"] = original_req
        self.assertNotIn("recipe", self.files)
        real_read = cli._read_regular
        # These explicit controls affect only the selected trusted source read,
        # never real installed files.
        for pathname, data in (
            (catalog.GALLERY_CATALOG, b"{}"),
            (catalog.DEFAULT_CATALOG, catalog.DEFAULT_CATALOG.read_bytes() + b" "),
            (catalog.GALLERY_CATALOG, catalog.GALLERY_CATALOG.read_bytes() + b" "),
        ):
            def changed_read(path, limit):
                return data if path == pathname else real_read(path, limit)
            with patch.object(cli, "_read_regular", side_effect=changed_read):
                self.assertEqual(self.resolve()[0], 2)
            self.assertNotIn("recipe", self.files)
        # Simulate a selected source changing after the pre-publication check.
        # The publication seam must invoke both checks; the real exclusive
        # publication helper already owns failure cleanup.
        old_source = catalog.GALLERY_CATALOG.read_bytes()
        changed_flag = False
        def source_read(path, limit):
            if path == catalog.GALLERY_CATALOG and changed_flag:
                return old_source + b" "
            return real_read(path, limit)
        def verify_twice(path, data, verify):
            nonlocal changed_flag
            verify()
            changed_flag = True
            verify()
            self.fail("changed source was not refused")
        with patch.object(cli, "_read_regular", side_effect=source_read), \
                patch.object(cli, "_publish_file", side_effect=verify_twice):
            self.assertEqual(self.resolve()[0], 2)
        self.assertNotIn("recipe", self.files)
        self.assertEqual(cli._decode_frame(self.files["frame"]), frame)
        self.assertEqual(self.resolve()[0], 0)

    def test_gallery_frame_is_explicitly_held_for_local_repair(self):
        b, _, q = rail_fixture()
        self.harness(b, q)
        self.freeze()
        with self.assertRaisesRegex(ContractError, "gallery profile repair is held"):
            repair_local._read_bound_inputs({"brief": "brief", "frame": "frame", "requirements": "req"})


class GalleryProfileFileTests(unittest.TestCase):
    def test_real_cli_files_with_optional_exact_original_font_packs(self):
        roots = {loc: os.environ.get(var) for loc, var in
                 (("en", "DMH_TEST_FONT_PACK_ROOT"), ("ko", "DMH_TEST_KO_FONT_PACK_ROOT"))}
        if not all(roots.values()):
            self.skipTest("optional operator-supplied exact original EN and KO font packs")
        for loc, font_root in roots.items():
            with self.subTest(locale=loc), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp).resolve()
                b, _, q = rail_fixture(loc)
                (path / "assets").mkdir()
                originals = {}
                for i, asset in enumerate(b["assets"]):
                    asset["path"] = asset["path"].replace(".webp", ".png")
                    data = _png(asset["width"], asset["height"], (30+i*30,60+i*30,100+i*30,255))
                    (path / asset["path"]).write_bytes(data)
                    originals[asset["path"]] = data
                for filename, obj in (("brief.json", b), ("requirements.json", q)):
                    data = choice.canonical_bytes(obj)
                    (path / filename).write_bytes(data)
                    originals[filename] = data
                brief = path / "brief.json"
                req = ("--requirements", path / "requirements.json")
                font = ("--font-pack-root", font_root)
                frame_path = path / "frame.json"
                response = path / "response.json"
                recipe = path / "recipe.json"
                page = path / "candidate"
                response.write_bytes(b'{"choice_id":"p1"}')
                originals["response.json"] = response.read_bytes()
                rc, packet, err = call("freeze", brief, *req, *font, *PROFILE, "--frame-out", frame_path)
                self.assertEqual((rc, err), (0, b""))
                frame = cli._decode_frame(frame_path.read_bytes())
                self.assertEqual(packet, frame.packet_bytes)
                originals["frame.json"] = frame_path.read_bytes()
                self.assertEqual(call("resolve", brief, frame_path, response, *req, "--recipe-out", recipe)[0], 2)
                self.assertFalse(recipe.exists())
                self.assertEqual(call("resolve", brief, frame_path, response, *req, *PROFILE, "--recipe-out", recipe)[0], 0)
                originals["recipe.json"] = recipe.read_bytes()
                self.assertEqual(call("build", brief, recipe, *font, "--assets", path, "--out", page)[0], 0)
                self.assertEqual(call("check", brief, recipe, "--page", page / "index.html", "--browser", "none")[0], 3)
                result = call("evaluate", brief, path / "requirements.json", page / "index.html")
                self.assertEqual(result[0], 0)
                self.assertFalse(json.loads(result[1])["verified_delivery"])
                for rel, data in originals.items():
                    self.assertEqual((path / rel).read_bytes(), data)
                # Real output publication cleanup if the selected extension
                # changes in the observation after hardlink publication.
                target = path / "after-change.json"
                read_real = cli._read_regular
                extension = catalog.GALLERY_CATALOG.read_bytes()
                def changed_after_output(p, limit):
                    if p == catalog.GALLERY_CATALOG and target.exists():
                        return extension + b" "
                    return read_real(p, limit)
                with patch.object(cli, "_read_regular", side_effect=changed_after_output):
                    rc, _, _ = call("resolve", brief, frame_path, response, *req, *PROFILE, "--recipe-out", target)
                self.assertEqual(rc, 2)
                self.assertFalse(target.exists())
                self.assertFalse(list(path.glob(".dmh-publish-*")))
                target = path / "after-change-frame.json"
                with patch.object(cli, "_read_regular", side_effect=changed_after_output):
                    rc, _, _ = call("freeze", brief, *req, *font, *PROFILE, "--frame-out", target)
                self.assertEqual(rc, 2)
                self.assertFalse(target.exists())
                self.assertFalse(list(path.glob(".dmh-publish-*")))
                self.assertEqual(call("repair-start", brief, frame_path, path / "requirements.json",
                                      "--run-dir", path / "repair", "--assets", path, *font)[0], 2)
                self.assertFalse((path / "repair").exists())


if __name__ == "__main__":
    unittest.main()

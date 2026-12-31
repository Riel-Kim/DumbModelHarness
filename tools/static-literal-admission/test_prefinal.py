import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from prefinal import run


class PrefinalTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.root = self.work / "draft"
        self.root.mkdir()
        self.supply = {"entry": "draft/index.html", "expected_lang": "en", "assets": {}}

    def put(self, rel, data, supply=False):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode() if isinstance(data, str) else data)
        if supply:
            self.supply["assets"]["draft/" + rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        return p

    def html(self, body="", language="en", head=""):
        self.put("index.html", f'<!doctype html><html lang="{language}"><head>{head}</head><body>{body}</body></html>')

    def go(self, supply=None):
        manifest = self.supply if supply is None else supply
        raw = manifest if isinstance(manifest, bytes) else json.dumps(manifest).encode()
        # Record every regular input's bytes and symlink targets without following links.
        def snapshot():
            return {str(p.relative_to(self.root)): ("link", str(p.readlink())) if p.is_symlink() else
                    ("file", hashlib.sha256(p.read_bytes()).hexdigest()) if p.is_file() else ("dir",)
                    for p in self.root.rglob("*")}
        before = snapshot()
        result = run(self.root, raw)
        self.assertEqual(before, snapshot())
        self.assertEqual(result["manifest_sha256"], hashlib.sha256(raw).hexdigest())
        return result

    def assert_status(self, r, overall, literal=None, lang=None):
        self.assertEqual(r["status"], overall)
        if literal:
            self.assertEqual(r["literal_scope"]["status"], literal)
        if lang:
            self.assertEqual(r["language"]["status"], lang)

    def test_good_relative_from_document_and_stylesheet(self):
        self.put("assets/face.woff2", b"opaque font bytes", True)
        self.put("media/poster.png", b"opaque illustration bytes", True)
        self.put("styles/site.css", "@font-face{font-family:Face;src:url(../assets/face.woff2)}", True)
        self.html('<img src="media/poster.png"><h1>Hello</h1>', head='<link rel="stylesheet" href="styles/site.css">', language="EN-us")
        r = self.go()
        self.assert_status(r, "CHECKED_IN_SCOPE", "ADMITTED_STATIC_LITERAL_SCOPE", "MATCH")
        self.assertEqual({e["file"] for e in r["literal_scope"]["dependencies"]},
                         {"assets/face.woff2", "media/poster.png", "styles/site.css"})
        self.assertEqual(r["source_snapshot"]["sha256"], hashlib.sha256((self.root/"index.html").read_bytes()).hexdigest())
        self.assertTrue(r["source_snapshot"]["same_sha_after"])

    def test_literal_outside_dominates_script_hold(self):
        self.put("assets/fonts/PretendardVariable.woff2", b"opaque permitted", True)
        self.html('<h1>책상 위 도크</h1><script>const a=1</script>', language="ko",
                  head='<style>@font-face{font-family:Face;src:url("../assets/fonts/PretendardVariable.woff2")}</style>')
        self.supply["expected_lang"] = "ko"
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "MATCH")
        self.assertTrue(any("outside root" in q["message"] and q["level"] == "REJECT" for q in r["literal_scope"]["issues"]))
        self.assertTrue(any("script" in q["message"] and q["level"] == "HOLD" for q in r["literal_scope"]["issues"]))

    def test_local_script_is_hold_not_task_failure(self):
        self.html('<h1>Useful tool</h1><script>throw new Error("this code must never run")</script>')
        r = self.go()
        self.assert_status(r, "LIMITED", "HOLD", "MATCH")
        self.assertEqual(r["language"]["body_source_script_counts"], {"hangul": 0, "ascii_latin": 10})

    def test_declared_wrong_language_separate_from_scope(self):
        self.html('<h1>주제가 살아남는 프레임을 확인하세요.</h1><p>한국어로만 설명하는 다른 내용입니다.</p><script>const a=1</script>', language="ko")
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "HOLD", "MISMATCH")
        self.assertIn("OPPOSITE_SCRIPT_DOMINANCE_REVIEW", r["language"]["advisory"])

    def test_lang_match_but_korean_prose_is_advisory_not_failure(self):
        self.html('<h1>주제가 사라지지 않는지 확인하세요.</h1><p>다른 프레임에서 어떤 내용이 보이는지 선택해 보세요.</p>')
        r = self.go()
        self.assert_status(r, "CHECKED_IN_SCOPE", "ADMITTED_STATIC_LITERAL_SCOPE", "MATCH")
        self.assertIn("OPPOSITE_SCRIPT_DOMINANCE_REVIEW", r["language"]["advisory"])

    def test_english_mixed_brand_korean_quote_kept(self):
        self.html('<h1>Meet the tool Beta</h1><p>This practical sample includes the Korean quote “한 가닥”.</p>')
        r = self.go()
        self.assert_status(r, "CHECKED_IN_SCOPE", "ADMITTED_STATIC_LITERAL_SCOPE", "MATCH")
        self.assertEqual(r["language"]["body_source_script_counts"]["hangul"], 3)
        self.assertEqual(r["language"]["advisory"], [])

    def test_korean_mixed_brand_kept(self):
        self.supply["expected_lang"] = "ko"
        self.html('<h1>SAMPLE 케이블 도크</h1><p>한 가닥 또는 세 가닥을 집에서 정리해 보세요.</p>', language="ko")
        r = self.go()
        self.assert_status(r, "CHECKED_IN_SCOPE", "ADMITTED_STATIC_LITERAL_SCOPE", "MATCH")
        self.assertGreater(r["language"]["body_source_script_counts"]["ascii_latin"], 0)
        self.assertEqual(r["language"]["advisory"], [])

    def test_ignored_source_not_prose(self):
        self.html('<h1>Plain text</h1><!-- 한글 한글 --><template>한국어 내용이 아무리 길어도 읽지 않는다.<html lang="ko"></html></template><style>/* 한국어 */</style><script>"한국어 한국어"</script>',
                  head='<title>한국어 한국어 한국어</title>')
        r = self.go()
        self.assert_status(r, "LIMITED", "HOLD", "MATCH")
        self.assertEqual(r["language"]["body_source_script_counts"], {"hangul": 0, "ascii_latin": 9})

    def test_missing_duplicate_malformed_lang(self):
        cases = [
            ("<html>", "MISSING"), ("<html lang>", "MALFORMED"),
            ('<html lang="">', "MALFORMED"), ('<html lang="en_US">', "MALFORMED"),
            ('<html lang="en" lang="ko">', "DUPLICATE")
        ]
        for tag, expected in cases:
            with self.subTest(tag=tag):
                self.put("index.html", "<!doctype html>"+tag+"<body><p>text</p></body></html>")
                self.assert_status(self.go(), "NEEDS_FIX", lang=expected)

    def test_duplicate_root_detected(self):
        self.put("index.html", '<!doctype html><html lang="en"><body>Text</body></html><html lang="en"></html>')
        self.assert_status(self.go(), "NEEDS_FIX", lang="DUPLICATE")

    def test_bad_expected_language_is_input_hold(self):
        self.html()
        for expected in [None, "fr", "en-US", ["en"]]:
            with self.subTest(expected=expected):
                self.assert_status(self.go({**self.supply, "expected_lang": expected}), "INPUT_HOLD")

    def test_strict_manifest_keys_and_entry(self):
        self.html()
        for m in [{**self.supply, "unrequested": True},
                  {**self.supply, "entry": "draft/../index.html"},
                  b'{"entry":"draft/index.html","expected_lang":"en","expected_lang":"ko","assets":{}}']:
            self.assert_status(self.go(m), "INPUT_HOLD")

    def test_unsafe_or_reserved_asset_manifest_path(self):
        self.html()
        for path in ["media/a.png", "draft/../a.png", "draft//a.png", "draft/%2e%2e/a.png",
                     "draft/media/./a.png", "draft/index.html", "draft/_review/prefinal.json", "draft/"]:
            with self.subTest(path=path):
                self.assert_status(self.go({**self.supply, "assets": {path: "0"*64}}), "INPUT_HOLD")

    def test_reject_unlisted_existing_file_no_scope_broadening(self):
        self.put("media/unlisted.png", b"do not read as dependency")
        self.html('<img src="media/unlisted.png">')
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "MATCH")
        self.assertFalse(r["literal_scope"]["dependencies"])

    def test_author_manifest_does_not_supply_entry_digest(self):
        self.html()
        self.supply["assets"]["draft/index.html"] = "0"*64
        self.assert_status(self.go(), "INPUT_HOLD")

    def test_asset_hash_mismatch_even_when_unreferenced(self):
        self.put("media/one.jpg", b"first payload", True)
        self.put("media/one.jpg", b"changed supplied bytes")
        self.html()
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "MATCH")
        self.assertTrue(any("SHA-256 mismatch" in i["message"] for i in r["literal_scope"]["issues"]))

    def test_missing_asset(self):
        self.supply["assets"]["draft/missing.svg"] = "0"*64
        self.html()
        self.assert_status(self.go(), "NEEDS_FIX", "REJECT", "MATCH")

    def test_symlink_asset_outside_rejected(self):
        target = self.work / "outside.txt"
        target.write_text("outside must not be read")
        (self.root / "face.woff2").symlink_to(target)
        self.supply["assets"]["draft/face.woff2"] = "0"*64
        self.html()
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "MATCH")
        self.assertTrue(any("symlink" in i["message"] for i in r["literal_scope"]["issues"]))

    def test_symlink_entry_does_not_get_snapshot(self):
        target = self.work / "other.html"
        target.write_text('<html lang="en">outside</html>')
        (self.root/"index.html").symlink_to(target)
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "UNAVAILABLE")
        self.assertNotIn("source_snapshot", r)

    def test_missing_or_directory_entry(self):
        self.assert_status(self.go(), "NEEDS_FIX", "REJECT", "UNAVAILABLE")
        (self.root/"index.html").mkdir()
        self.assert_status(self.go(), "NEEDS_FIX", "REJECT", "UNAVAILABLE")

    def test_root_not_lexically_draft(self):
        self.html()
        (self.work/"link").symlink_to(self.root)
        raw = json.dumps(self.supply).encode()
        self.assertEqual(run(self.work/"link", raw)["status"], "INPUT_HOLD")
        self.assertEqual(run(self.root/".."/"draft", raw)["status"], "INPUT_HOLD")

    def test_root_self_loop_is_structured_input_hold(self):
        self.root.rmdir()
        self.root.symlink_to(self.root.name)
        raw = json.dumps(self.supply).encode()
        self.assert_status(run(self.root, raw), "INPUT_HOLD")
        self.assertEqual(self.root.readlink(), Path("draft"))
        manifest = self.work/"supply.json"
        manifest.write_bytes(raw)
        p = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("prefinal.py")),
                            "--root", str(self.root), "--supply-manifest", str(manifest)],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertFalse(p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "INPUT_HOLD")

    def test_entry_self_loop_remains_structured_needs_fix(self):
        entry = self.root/"index.html"
        entry.symlink_to(entry.name)
        r = self.go()
        self.assert_status(r, "NEEDS_FIX", "REJECT", "UNAVAILABLE")
        self.assertNotIn("source_snapshot", r)
        self.assertEqual(entry.readlink(), Path("index.html"))

    def test_final_entry_resolve_runtime_error_marks_unstable(self):
        self.html("<h1>Hello</h1>")
        entry = self.root/"index.html"
        from prefinal import Gate
        original_resolve = Path.resolve
        original_run = Gate.run
        gate_done = False

        def gate_run(gate):
            nonlocal gate_done
            result = original_run(gate)
            gate_done = True
            return result

        def resolve(path, *args, **kwargs):
            if gate_done and path == entry:
                raise RuntimeError("synthetic resolution failure at stable check")
            return original_resolve(path, *args, **kwargs)

        with patch.object(Gate, "run", gate_run), patch.object(Path, "resolve", resolve):
            r = self.go()
        self.assert_status(r, "INPUT_HOLD")
        self.assertFalse(r["source_snapshot"]["same_sha_after"])

    def test_cli_stdout_exit_and_no_source_write(self):
        self.html('<h1>Hello</h1><script>throw 1</script>')
        manifest = self.work/"supply.json"
        manifest.write_text(json.dumps(self.supply))
        before = (self.root/"index.html").read_bytes()
        r = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("prefinal.py")),
                            "--root", str(self.root), "--supply-manifest", str(manifest)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "LIMITED")
        self.assertEqual((self.root/"index.html").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()

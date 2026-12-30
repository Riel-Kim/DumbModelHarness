import tempfile
import unittest
from pathlib import Path

from admission import Gate, sha


EXTERNAL_STYLESHEET = "@import url('https://example.test/fonts.css?family=Demo+Text&weight=400;700');"


class StaticDependency(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.manifest = {"entry":"index.html","files":{}}

    def put(self, rel, text="", allow=True):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if allow:
            self.manifest["files"][rel] = sha(p)

    def html(self, s):
        self.put("index.html", s)

    def outcome(self, expected):
        r = Gate(self.root, self.manifest).run()
        self.assertEqual(r["status"], expected, r)
        return r

    def test_external_stylesheet_import(self):
        self.html(f"<html><style>{EXTERNAL_STYLESHEET}</style><main>Fictional note</main></html>")
        r = self.outcome("REJECT")
        self.assertTrue(any("example.test/fonts.css" in i["message"] and i["level"]=="REJECT" for i in r["issues"]))

    def test_local_asset_and_anchor_srcset(self):
        self.put("a.png","fixture bytes")
        self.put("b.webp","fixture bytes")
        self.html('<link rel="icon" href="a.png"><img src="./a.png" srcset="a.png 1x, b.webp 2x"><a href="#">Top</a><a href="#end">End</a><div id="end"></div>')
        r = self.outcome("ADMITTED_STATIC_LITERAL_SCOPE")
        self.assertEqual({x["file"] for x in r["dependencies"]},{"a.png","b.webp"})

    def test_namespace_and_local_svg_paint(self):
        self.html('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><defs><linearGradient id="g"/></defs><path fill="url(#g)"/><use xlink:href="#g"/></svg><style>@namespace svg url(http://www.w3.org/2000/svg);svg|path{stroke:red}</style>')
        self.assertEqual(self.outcome("ADMITTED_STATIC_LITERAL_SCOPE")["dependencies"],[])

    def test_missing_unlisted_and_outside(self):
        self.put("unlisted.png","fixture",allow=False)
        self.html('<img src="missing.png"><img src="../outside.png"><img src="unlisted.png">')
        r=self.outcome("REJECT")
        self.assertEqual(len(r["issues"]),3)

    def test_recursive_import_and_css_relative(self):
        self.put("assets/face.woff2","fixture")
        self.put("styles/font.css","@font-face{font-family:Face;src:url(../assets/face.woff2) format('woff2')}")
        self.put("styles/main.css",'@import "font.css" screen; h1{font-family:Face}')
        self.html('<link rel="stylesheet" href="styles/main.css"><h1>Local</h1>')
        r = self.outcome("ADMITTED_STATIC_LITERAL_SCOPE")
        self.assertEqual(r["scanned"],["index.html","styles/font.css","styles/main.css"])

    def test_recursive_external_css_or_svg(self):
        self.put("nested.css","body{background:url(https://example.test/pixel.png)}")
        self.put("art.svg",'<svg xmlns="http://www.w3.org/2000/svg"><image href="//example.test/pixel.png"/></svg>')
        self.html('<style>@import "nested.css";</style><img src="art.svg">')
        r = self.outcome("REJECT")
        self.assertEqual({i["source"] for i in r["issues"]},{"nested.css","art.svg"})

    def test_unknown_dynamic_and_unparseable(self):
        self.html('<style>.art{background:url(var(--image))}</style><script>document.write("dynamic")</script>')
        r = self.outcome("HOLD")
        self.assertTrue(any("nonliteral" in i["message"] for i in r["issues"]))
        self.assertTrue(any("script" in i["message"] for i in r["issues"]))

    def test_css_image_set_hold_and_escape(self):
        self.html(r'<style>div{background:image-set("foo.png" 1x); content:"\2192"}</style>')
        self.outcome("HOLD")

    def test_manifest_hash_mismatch(self):
        self.html('<img src="a.png">')
        self.put("a.png","fixture")
        (self.root/"a.png").write_text("changed")
        self.outcome("REJECT")

    def test_link_external_poster_and_inline_style(self):
        self.html('<video poster="data:image/png;base64,AA"></video><link rel="preconnect" href="https://example.test"><div style="background:url(//example.test/i)"></div>')
        self.outcome("REJECT")

    def test_rebasing_and_dynamic_href_hold(self):
        self.html('<svg xmlns="http://www.w3.org/2000/svg" xml:base="https://example.test"><use href="#shape"/></svg>')
        self.outcome("HOLD")

    def test_inline_handler_outside_static_scope(self):
        self.html('<a href="#note" onclick="return false">Read</a><p id="note">Note</p>')
        r = self.outcome("HOLD")
        self.assertTrue(any("a@onclick" in i["message"] and i["level"]=="HOLD" for i in r["issues"]))

    def test_supported_simple_fixture(self):
        self.html('<!doctype html><html lang="en"><style>h1{font-size:clamp(2rem,5vw,5rem)} @media(max-width:650px){h1{font-size:2rem}}</style><main id="start"><svg xmlns="http://www.w3.org/2000/svg"><circle cx="1" cy="1" r="1"/></svg><h1>Fictional note</h1><a href="#start">Return</a></main></html>')
        self.outcome("ADMITTED_STATIC_LITERAL_SCOPE")


if __name__ == "__main__":
    unittest.main()

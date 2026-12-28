"""Fixed two-pack canonical stylesheet metadata, not font or browser loading."""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from html.parser import HTMLParser
import unittest
from unittest.mock import patch

from dmh import font_css as css
from dmh.font_pack import PACK_ID, KO_PACK_ID, get_font_pack_manifest


class _StyleWitness(HTMLParser):
    def __init__(self):
        super().__init__()
        self.starts = []
        self.ends = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.starts.append((tag, attrs))

    def handle_endtag(self, tag):
        self.ends.append(tag)

    def handle_data(self, text):
        self.text.append(text)


class MultiPackPreludeTests(unittest.TestCase):
    def test_exact_legacy_english_default_bytes_and_explicit_identity(self):
        text = css.font_style_text()
        block = css.font_style_block()
        self.assertEqual((len(text.encode()), sha256(text.encode()).hexdigest()),
                         (473, "0301b54c25dbe2b7b513803fbced151c50e3dcb1a5dc143812ac7ccef354c237"))
        self.assertEqual((len(block.encode()), sha256(block.encode()).hexdigest()),
                         (525, "7c2a158f1f0b8178fbbef0af66383d597c7fa42a238209a9e6acc844e7df0d4e"))
        self.assertEqual(css.font_style_text(PACK_ID), text)
        self.assertEqual(css.font_style_block(pack_id=PACK_ID), block)
        self.assertEqual(css.font_face_paths(PACK_ID), css.font_face_paths())
        self.assertEqual(css.font_aliases(), (css.BODY_ALIAS, css.DISPLAY_ALIAS))
        self.assertEqual(css.font_stacks(), (css.BODY_STACK, css.DISPLAY_STACK))

    def test_single_original_korean_variable_declaration_and_marker(self):
        expected = (
            '\n@font-face {font-family:"DMH Wanted Sans Variable";'
            'src:url("fonts/wanted/WantedSansVariable.woff2") format("woff2");'
            'font-style:normal;font-weight:400 1000;font-display:swap;}\n'
        )
        self.assertEqual(css.font_style_text(KO_PACK_ID), expected)
        self.assertEqual(css.font_face_paths(KO_PACK_ID), ("fonts/wanted/WantedSansVariable.woff2",))
        block = css.font_style_block(KO_PACK_ID)
        self.assertEqual(block, '<style data-dmh-font-pack="ko_wanted_variable">' + expected + "</style>\n")
        p = _StyleWitness()
        p.feed(block)
        p.close()
        self.assertEqual(p.starts, [("style", [("data-dmh-font-pack", KO_PACK_ID)])])
        self.assertEqual(p.ends, ["style"])
        self.assertEqual("".join(p.text), expected + "\n")
        self.assertEqual(expected.count("url("), 1)
        for forbidden in ("OFL.txt", "local(", "data:", "http:", "https:", "@import", "unicode-range"):
            self.assertNotIn(forbidden.lower(), expected.lower())
        self.assertNotIn("DMH Fraunces", expected)

    def test_fixed_korean_body_display_aliases_and_real_role_weights(self):
        self.assertEqual(css.font_aliases(KO_PACK_ID), ("DMH Wanted Sans Variable",) * 2)
        self.assertEqual(css.font_stacks(KO_PACK_ID), ('"DMH Wanted Sans Variable",system-ui,sans-serif',) * 2)
        expected = {"display": 700, "body": 400, "emphasis": 700, "action": 700, "label": 700}
        self.assertEqual(dict(css.font_role_weights(KO_PACK_ID)), expected)
        self.assertEqual(dict(css.font_role_weights()), expected)

    def test_unknown_ids_never_emit_resource_or_marker(self):
        for item in ("unknown", "", "../font", 'x"><script>', None, False, 123, [], {}):
            for function in (css.font_style_text, css.font_style_block, css.font_face_paths,
                             css.font_aliases, css.font_stacks, css.font_role_weights):
                with self.subTest(item=item, function=function.__name__):
                    with self.assertRaises(ValueError):
                        function(pack_id=item)

    def test_inconsistent_manifest_does_not_emit_wrong_face_declaration(self):
        m = get_font_pack_manifest(KO_PACK_ID)
        for changed in (
            replace(m, format="truetype"),
            replace(m, faces=()),
            replace(m, faces=(replace(m.faces[0], weight=400),)),
            replace(m, faces=(replace(m.faces[0], style="italic"),)),
        ):
            with patch("dmh.font_css.get_font_pack_manifest", return_value=changed):
                with self.assertRaises(ValueError):
                    css.font_style_block(KO_PACK_ID)


if __name__ == "__main__":
    unittest.main()

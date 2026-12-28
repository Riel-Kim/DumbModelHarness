"""Pure declarations: not a font load, shaping test, or actual file verification."""
from __future__ import annotations

from html.parser import HTMLParser
import re
import unittest

from dmh import font_css as css
from dmh.font_pack import FACES, PACK_ID


class _Styles(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = ""
        self.closed = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))

    def handle_data(self, data):
        self.text += data

    def handle_endtag(self, tag):
        self.closed.append(tag)


class FontPreludeTests(unittest.TestCase):
    def test_fixed_face_paths_weights_and_aliases(self):
        text = css.font_style_text()
        pattern = (
            r'@font-face \{font-family:"([^"]+)";'
            r'src:url\("([^"]+)"\) format\("truetype"\);'
            r'font-style:normal;font-weight:(400|700);font-display:swap;\}'
        )
        rows = re.findall(pattern, text)
        paths = tuple("fonts/" + f.file.path for f in FACES)
        self.assertEqual(css.font_face_paths(), paths)
        self.assertEqual(rows, [
            ("DMH Fraunces", paths[0], "700"),
            ("DMH DM Sans", paths[1], "400"),
            ("DMH DM Sans", paths[2], "700"),
        ])
        self.assertEqual(re.sub(pattern, "", text), "\n\n\n\n")
        self.assertEqual(text.count("url("), 3)
        self.assertNotIn("OFL.txt", text)
        for token in ("local(", "data:", "http:", "https:", "@import", "unicode-range"):
            self.assertNotIn(token, text.lower())

    def test_exact_dedicated_block_and_text_without_other_attributes(self):
        parser = _Styles()
        prelude = css.font_style_block()
        parser.feed(prelude)
        parser.close()
        self.assertEqual(parser.tags, [("style", [("data-dmh-font-pack", PACK_ID)])])
        self.assertEqual(parser.closed, ["style"])
        self.assertTrue(prelude.endswith("</style>\n"))
        # The outer LF is not part of the stylesheet text.
        self.assertEqual(parser.text, css.font_style_text() + "\n")
        self.assertEqual(prelude, css.font_style_block())

    def test_family_stacks_name_the_declared_aliases_only(self):
        self.assertEqual(css.DISPLAY_ALIAS, "DMH Fraunces")
        self.assertEqual(css.BODY_ALIAS, "DMH DM Sans")
        self.assertEqual(css.DISPLAY_STACK, '"DMH Fraunces",serif')
        self.assertEqual(css.BODY_STACK, '"DMH DM Sans",sans-serif')


if __name__ == "__main__":
    unittest.main()

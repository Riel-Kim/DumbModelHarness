"""Source contract checks for the standalone emitter (no browser required)."""
from collections import Counter
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

from choice_pair import ChoiceDocument, ContractError


EXAMPLE = Path(__file__).with_name("example.json").read_bytes()


def encode(value):
    return json.dumps(value).encode("utf-8")


class Tags(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.nodes = []
        self.feed(markup)
        self.close()

    def at(self, tag):
        return [attrs for name, attrs in self.nodes if name == tag]

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))


class ChoiceTests(unittest.TestCase):
    def test_example_routes(self):
        part = ChoiceDocument(EXAMPLE).choice_pair("one", "sorter", instance_label="Play bench")
        tags = Tags(part.html)
        radios = {n["id"]: n for n in tags.at("input")}
        self.assertEqual(len(radios), 4)
        self.assertTrue(all(r["type"] == "radio" and "required" in r and "checked" not in r
                            for r in radios.values()))
        self.assertEqual(sorted(Counter(r["name"] for r in radios.values()).values()), [2, 2])
        self.assertCountEqual(radios, [n["for"] for n in tags.at("label")])
        self.assertIn("#cp-one > .cp-readback > .cp-status > .cp-result { display: none; }", part.css)

        # Resolve each visible-row selector to two real radio values and a result.
        expected = {("green", "near"): "Bin A, upper shelf.", ("green", "far"): "Bin B, upper shelf.",
                    ("silver", "near"): "Bin A, lower shelf.", ("silver", "far"): "Bin B, lower shelf."}
        outputs = dict(re.findall(r'<p class="cp-result" id="([^"]+)">([^<]+)</p>', part.html))
        rules = re.findall(r'^#cp-one:has\(#([^:]+):checked\):has\(#([^:]+):checked\)'
                           r' > \.cp-readback > \.cp-status > #([\w-]+) \{ display: block; \}$',
                           part.css, re.M)
        self.assertEqual(len(rules), 4)
        self.assertCountEqual(outputs, [result for _, _, result in rules])
        actual = {(radios[left]["value"], radios[right]["value"]): outputs[result]
                  for left, right, result in rules}
        self.assertEqual(actual, expected)

    def test_multiple_instances(self):
        doc = ChoiceDocument(EXAMPLE)
        fragments = [doc.choice_pair(key, "sorter", instance_label=name)
                     for key, name in [("one", "Left bench"), ("two", "Right bench")]]
        ids, names = set(), set()
        for f in fragments:
            tags = Tags(f.html)
            own = [attrs["id"] for _, attrs in tags.nodes if "id" in attrs]
            self.assertEqual(len(own), len(set(own)))
            own_names = {node["name"] for node in tags.at("input")}
            self.assertFalse(ids.intersection(own))
            self.assertFalse(names.intersection(own_names))
            labelled = [node for _, node in tags.nodes if "aria-labelledby" in node]
            self.assertEqual(len(labelled), 4)  # compound group, two fieldsets, status
            for node in labelled:
                self.assertLessEqual(set(node["aria-labelledby"].split()), set(own))
            ids.update(own)
            names.update(own_names)

    def test_names_and_refused_calls(self):
        doc = ChoiceDocument(EXAMPLE)
        doc.choice_pair("one", "sorter", instance_label="Left bench")
        for context in [None, "  ", " LEFT   BENCH ", "Left\u200b bench", "Left bench Gate"]:
            with self.subTest(context=context), self.assertRaises(ContractError):
                doc.choice_pair("two", "sorter", instance_label=context)
        doc.choice_pair("two", "sorter", instance_label="Right bench")
        with self.assertRaises(ContractError):
            doc.choice_pair("two", "sorter", instance_label="Third bench")

    def test_exact_pair_coverage(self):
        for case in ("missing", "duplicate", "wrong group", "unknown field", "repeated label"):
            facts = json.loads(EXAMPLE)
            table = facts["tables"][0]
            if case == "missing":
                table["results"].pop()
            elif case == "duplicate":
                table["results"][1]["when"] = table["results"][0]["when"]
            elif case == "wrong group":
                table["results"][0]["when"]["marble"] = "near"
            elif case == "unknown field":
                table["results"][0]["extra"] = "not a field"
            else:
                table["groups"][0]["options"][1]["label"] = "Green"
            with self.subTest(case=case), self.assertRaises(ContractError):
                ChoiceDocument(encode(facts))

    def test_escaped_unicode_text(self):
        facts = json.loads(EXAMPLE)
        text = 'Mint & jade <paired> "구슬"'
        facts["tables"][0]["results"][0]["text"] = text
        part = ChoiceDocument(encode(facts)).choice_pair("one", "sorter", instance_label="Bench & shelf")
        self.assertIn(escape(text), part.html)
        self.assertNotIn(text, part.html)
        self.assertIn("Bench &amp; shelf", part.html)

    def test_input_boundaries(self):
        with self.assertRaisesRegex(ContractError, "duplicate JSON key"):
            ChoiceDocument(b'{"tables":[], "tables":[]}')
        for payload in [b"", b" " * (262144 + 1), b'{"tables":[1]}', b'\xff']:
            with self.subTest(size=len(payload)), self.assertRaises(ContractError):
                ChoiceDocument(payload)
        with self.assertRaises(ContractError):
            ChoiceDocument(EXAMPLE).choice_pair("Bad ID", "sorter", instance_label="Bench")


if __name__ == "__main__":
    unittest.main()

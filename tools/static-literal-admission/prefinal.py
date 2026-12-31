"""Private prefinal task/source receipt; delegates literal path checks to admission.
No authorization, execution, language inference, or browser-quality guarantee.
"""
import argparse
from collections import Counter
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import stat
from admission import Gate, no_duplicate_keys, sha

ENTRY = "draft/index.html"
LANGUAGES = {"en", "ko"}
MAX_SOURCE = 2_000_000
HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\ua960-\ua97f\uac00-\ud7af\ud7b0-\ud7ff]")
LATIN = re.compile(r"[A-Za-z]")
TAG = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*\Z")
SKIP = {"head", "script", "style", "template", "noscript"}
LANG_DEFECT = {"MISSING", "DUPLICATE", "MALFORMED", "MISMATCH"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_supply(m):
    """Translate only explicit operator permissions, never discover extra assets."""
    if not isinstance(m, dict) or set(m) != {"entry", "expected_lang", "assets"}:
        raise ValueError("operator manifest must have exactly entry, expected_lang, assets")
    if m["entry"] != ENTRY or not isinstance(m["expected_lang"], str) or m["expected_lang"] not in LANGUAGES:
        raise ValueError("entry must be draft/index.html and expected_lang explicitly en or ko")
    if not isinstance(m["assets"], dict):
        raise ValueError("assets must be {draft/relative_path:sha256}")
    assets = {}
    for full, value in m["assets"].items():
        if not isinstance(full, str) or not full.startswith("draft/"):
            raise ValueError("asset must have exact draft/ prefix")
        rel = full[len("draft/"):]
        if (not rel or rel in {"index.html", "_review"} or rel.startswith("_review/")
                or any(s in {"", ".", ".."} for s in rel.split("/"))
                or re.search(r"[\\:%?#\x00-\x20]", rel)
                or not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)):
            raise ValueError(f"noncanonical, reserved or invalid asset entry: {full}")
        assets[rel] = value
    return assets


class LanguageObservation(HTMLParser):
    """Entry-only lexical observation. No CSS, JS, or visibility evaluation."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.declarations = []
        self.body = False
        self.body_seen = False
        self.skip = []
        self.counts = Counter()
        self.heading = None
        self.headings = []

    def handle_starttag(self, tag, attrs):
        if tag == "html" and not self.skip:
            self.declarations.append([v for k, v in attrs if k == "lang"])
        if tag == "body" and not self.skip:
            self.body = self.body_seen = True
        if tag in SKIP:
            self.skip.append(tag)
        if tag == "h1" and self.body and not self.skip:
            self.heading = []

    def handle_endtag(self, tag):
        if tag == "body" and not self.skip:
            self.body = False
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()
        if tag == "h1" and self.heading is not None and not self.skip:
            if len(self.headings) < 3:
                self.headings.append(" ".join(" ".join(self.heading).split())[:120])
            self.heading = None

    def handle_data(self, data):
        if self.body and not self.skip:
            self.counts["hangul"] += len(HANGUL.findall(data))
            self.counts["ascii_latin"] += len(LATIN.findall(data))
            if self.heading is not None and sum(map(len, self.heading)) < 160:
                self.heading.append(data[:160])

    def report(self, expected):
        declarations = self.declarations
        if not declarations or (len(declarations) == 1 and not declarations[0]):
            status, primary = "MISSING", None
        elif len(declarations) > 1 or len(declarations[0]) > 1:
            status, primary = "DUPLICATE", None
        else:
            value = declarations[0][0]
            if not isinstance(value, str) or not TAG.fullmatch(value):
                status, primary = "MALFORMED", None
            else:
                primary = value.split("-", 1)[0].lower()
                status = "MATCH" if primary == expected else "MISMATCH"
        ko, en = self.counts["hangul"], self.counts["ascii_latin"]
        warnings = []
        if not self.body_seen:
            warnings.append("NO_EXPLICIT_BODY_OBSERVED")
        if (expected == "en" and ko >= 20 and ko > en) or (expected == "ko" and en >= 20 and en > ko):
            warnings.append("OPPOSITE_SCRIPT_DOMINANCE_REVIEW")
        return {
            "expected_primary": expected,
            "declared_html_lang_values_by_tag": declarations,
            "declared_primary": primary,
            "status": status,
            "body_source_script_counts": {"hangul": ko, "ascii_latin": en},
            "body_h1_excerpts": self.headings,
            "advisory": warnings,
            "limitations": "Lexical entry/body observation only; not rendered or inferred language. Mixed-script text is allowed. Advisory never changes status."
        }


def unavailable_lang(expected, reason):
    return {"expected_primary": expected, "status": "UNAVAILABLE", "reason": reason}


def run(root, supply_bytes, *, check_inline_syntax=False):
    """Use stable, operator-provided root/input bytes. No writes."""
    receipt = {"manifest_sha256": digest(supply_bytes)}
    try:
        m = json.loads(supply_bytes.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
        assets = validate_supply(m)
        root = Path(root).absolute()
        if root.name != "draft" or root.resolve(strict=True) != root or not root.is_dir():
            raise ValueError("root must be an existing lexical draft directory, no symlink or traversal")
    except (OSError, ValueError, TypeError, UnicodeError, RuntimeError) as exc:
        return {**receipt, "status": "INPUT_HOLD", "input_issue": str(exc)}
    expected = m["expected_lang"]
    entry = root / "index.html"
    receipt.update({"entry": ENTRY, "expected_primary": expected})
    try:
        if not stat.S_ISREG(entry.lstat().st_mode) or entry.resolve(strict=True) != entry:
            raise ValueError("entry is not a regular contained non-symlink file")
        first_sha = sha(entry)
        size = entry.stat().st_size
    except (OSError, ValueError, RuntimeError) as exc:
        return {**receipt, "status": "NEEDS_FIX",
                "literal_scope": {"status": "REJECT", "scanned": [], "dependencies": [],
                                  "issues": [{"level": "REJECT", "source": "index.html", "message": str(exc)}]},
                "language": unavailable_lang(expected, "entry missing or nonregular")}
    receipt["source_snapshot"] = {"sha256": first_sha, "bytes": size}
    lang = unavailable_lang(expected, "entry exceeds bounded source read")
    syntax = {"status": "LIMITED", "reason": "entry unavailable for bounded observation"}
    if size <= MAX_SOURCE:
        try:
            raw = entry.read_bytes()
            if digest(raw) != first_sha:
                raise ValueError("source changed before language observation")
            parser = LanguageObservation()
            source = raw.decode("utf-8-sig")
            parser.feed(source)
            parser.close()
            lang = parser.report(expected)
            if check_inline_syntax:
                from script_syntax import observe_inline_script
                syntax = observe_inline_script(source)
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            lang = unavailable_lang(expected, str(exc))
    literal_scope = Gate(root, {"entry": "index.html",
                               "files": {**assets, "index.html": first_sha}}).run()
    try:
        stable = stat.S_ISREG(entry.lstat().st_mode) and entry.resolve(strict=True) == entry and sha(entry) == first_sha
    except (OSError, RuntimeError):
        stable = False
    receipt["source_snapshot"]["same_sha_after"] = stable
    receipt.update({"literal_scope": literal_scope, "language": lang})
    if check_inline_syntax:
        receipt["inline_script_syntax"] = syntax if stable else {"status": "LIMITED", "reason": "entry changed"}
    if not stable:
        status = "INPUT_HOLD"
    elif (literal_scope["status"] == "REJECT" or lang["status"] in LANG_DEFECT
          or (check_inline_syntax and syntax["status"] == "SYNTAX_ERROR")):
        status = "NEEDS_FIX"
    elif (literal_scope["status"] == "HOLD" or lang["status"] == "UNAVAILABLE"
          or (check_inline_syntax and syntax["status"] == "LIMITED")):
        status = "LIMITED"
    else:
        status = "CHECKED_IN_SCOPE"
    receipt["status"] = status
    return receipt


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, help="operator-authorized draft directory")
    p.add_argument("--supply-manifest", required=True, help="operator manifest, not a self-declared allowlist")
    p.add_argument("--inline-script-syntax", action="store_true", help="optional bounded classic inline script Node parse-only observation")
    args = p.parse_args(argv)
    try:
        receipt = run(args.root, Path(args.supply_manifest).read_bytes(), check_inline_syntax=args.inline_script_syntax)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        receipt = {"status": "INPUT_HOLD", "input_issue": str(exc)}
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return {"CHECKED_IN_SCOPE": 0, "NEEDS_FIX": 1, "LIMITED": 2, "INPUT_HOLD": 2}[receipt["status"]]


if __name__ == "__main__":
    raise SystemExit(main())

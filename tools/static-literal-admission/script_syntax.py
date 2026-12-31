"""Optional bounded parse-only observation of one closed classic inline script.

Not a browser parser, runtime test, security boundary, or authorization.
"""
from html.parser import HTMLParser
import re
import shutil
import subprocess
from pathlib import Path

MAX_SCRIPT_BYTES = 256_000
TIMEOUT_SECONDS = 3
CLASSIC_TYPES = {"", "text/javascript", "application/javascript"}
AMBIGUOUS_CONTEXTS = {
    "template", "noscript", "svg", "math", "textarea", "xmp",
    "iframe", "noembed", "noframes", "plaintext"
}


class OneScript(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.count = 0
        self.line = None
        self.parts = []
        self.active = False
        self.closed = False
        self.ambiguous = False
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        # Decline HTML parsing contexts not modeled by HTMLParser.
        if tag == "title":
            self.in_title = True
        if tag in AMBIGUOUS_CONTEXTS:
            self.ambiguous = True
        if tag != "script":
            return
        # HTMLParser versions can discard non-HTML whitespace while parsing attrs.
        raw_tag = self.get_starttag_text()
        if (self.in_title or not isinstance(raw_tag, str)
                or not raw_tag.isascii()
                or any(c.isspace() and c not in " \t\n\r\f" for c in raw_tag)):
            self.ambiguous = True
        self.count += 1
        self.active = True
        self.line = self.getpos()[0]
        if attrs and (len(attrs) != 1 or attrs[0][0] != "type"
                      or not isinstance(attrs[0][1], str)
                      or not attrs[0][1].isascii()
                      or attrs[0][1].strip(" \t\n\r\f").lower() not in CLASSIC_TYPES):
            self.ambiguous = True

    def handle_startendtag(self, tag, attrs):
        if tag == "script" or tag in AMBIGUOUS_CONTEXTS:
            self.ambiguous = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script":
            if not self.active:
                self.ambiguous = True
            self.active = False
            self.closed = True

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)


def limited(reason):
    return {"status": "LIMITED", "reason": reason}


def observe_inline_script(source):
    """Check only one supported script with a single local Node --check invocation."""
    parser = OneScript()
    try:
        parser.feed(source)
        parser.close()
    except (ValueError, RecursionError):
        return limited("ambiguous lexical HTML")
    if parser.ambiguous or parser.in_title or parser.count > 1 or parser.active or (parser.count and not parser.closed):
        return limited("unsupported script type, attributes, count or HTML context")
    if not parser.count:
        return {"status": "NOT_PRESENT"}
    content = "".join(parser.parts)
    if "<!--" in content or "<script" in content.lower():
        return limited("unsupported script escaped-data context")
    body = content.encode("utf-8")
    if len(body) > MAX_SCRIPT_BYTES:
        return limited("inline script exceeds bounded size")
    node = shutil.which("node")
    if not node or not Path(node).is_absolute():
        return limited("absolute operator Node executable unavailable")
    try:
        result = subprocess.run([node, "--check", "--input-type=commonjs", "-"],
                                input=body, capture_output=True, timeout=TIMEOUT_SECONDS,
                                cwd="/", env={}, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return limited("Node parse-only invocation unavailable")
    if result.returncode == 0 and not result.stdout and not result.stderr:
        return {"status": "PARSED", "script_start_tag_line": parser.line}
    # Do not echo Node output, which may include source. Attribute only its
    # canonical stdin SyntaxError diagnostic, not arbitrary tool failures.
    match = re.match(rb"\[stdin\]:(\d+)\r?\n", result.stderr)
    if (result.returncode == 1 and not result.stdout and match
            and re.search(rb"(?m)^SyntaxError: ", result.stderr)):
        return {"status": "SYNTAX_ERROR", "script_start_tag_line": parser.line,
                "script_relative_line": int(match.group(1))}
    return limited("unclassified Node parse-only result")

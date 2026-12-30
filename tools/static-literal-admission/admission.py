"""Bounded static local-dependency diagnostic. Never executes a page."""
import argparse
import hashlib
import json
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit


NAMESPACES = {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink",
              "http://www.w3.org/XML/1998/namespace", "http://www.w3.org/1999/xhtml"}
STATIC = {".html", ".htm", ".css", ".svg"}
OPAQUE = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".ico",
          ".woff", ".woff2", ".ttf", ".otf"}
PRESENTATION = {"fill", "stroke", "filter", "clip-path", "mask", "cursor",
                "marker", "marker-start", "marker-mid", "marker-end"}
REFS = {"href", "xlink:href", "src", "poster", "background", "lowsrc",
        "dynsrc", "manifest", "action", "formaction", "longdesc"}
DYNAMIC_TAGS = {"script", "iframe", "frame", "object", "embed", "base",
                "applet", "portal", "fencedframe", "animate", "animatetransform", "animatemotion",
                "set", "foreignobject"}
AT = {"media", "supports", "container", "font-face", "keyframes",
      "-webkit-keyframes", "layer", "charset", "page", "property", "starting-style"}
# Unknown function syntax is intentionally HOLD, not deemed harmless.
FUNCTIONS = set("""calc min max clamp var rgb rgba hsl hsla hwb lab lch oklab oklch color
 color-mix linear-gradient radial-gradient conic-gradient repeating-linear-gradient
 repeating-radial-gradient repeating-conic-gradient fit-content minmax repeat
 translate translatex translatey translatez translate3d scale scalex scaley
 scalez scale3d rotate rotatex rotatey rotatez rotate3d skew skewx skewy
 matrix matrix3d perspective blur brightness contrast drop-shadow grayscale hue-rotate
 invert opacity saturate sepia cubic-bezier steps linear circle ellipse inset polygon
 path rect xywh format local tech selector not is where has nth-child
 nth-last-child nth-of-type nth-last-of-type lang dir state counter counters
 env layer supports font-face index and or""".split())
TOKEN = re.compile(r"""\s+|/\*[\s\S]*?\*/|"[^"\\\r\n]*"|'[^'\\\r\n]*'|@?[-_a-zA-Z\u0080-\uffff][-\w]*|.""", re.S)


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")
        obj[key] = value
    return obj


class Gate:
    def __init__(self, root, manifest):
        self.root = Path(root).resolve(strict=True)
        self.manifest = manifest
        self.files = {}
        self.seen = set()
        self.edges = []
        self.issues = []

    def issue(self, level, source, message):
        item = {"level": level, "source": source, "message": message}
        if item not in self.issues:
            self.issues.append(item)

    def check_manifest(self):
        m = self.manifest
        if not isinstance(m, dict) or set(m) != {"entry", "files"} or not isinstance(m["files"], dict):
            self.issue("HOLD", "manifest", "expected {entry,files:{relative_path:sha256}}")
            return False
        for key, digest in m["files"].items():
            if (not isinstance(key, str) or not key or
                any(part in ("", ".", "..") for part in key.split("/")) or
                re.search(r"[\\:%?#\x00-\x20]", key) or not isinstance(digest, str) or
                not re.fullmatch(r"[0-9a-f]{64}", digest)):
                self.issue("REJECT", "manifest", f"noncanonical path/digest: {key}")
                continue
            path = self.root
            for part in key.split("/"):
                path = path / part
                if path.is_symlink():
                    self.issue("REJECT", "manifest", f"symlink not admitted: {key}")
                    break
            else:
                if not path.resolve().is_relative_to(self.root) or not path.is_file():
                    self.issue("REJECT", "manifest", f"missing/outside/nonregular file: {key}")
                elif sha(path) != digest:
                    self.issue("REJECT", "manifest", f"SHA-256 mismatch: {key}")
                else:
                    self.files[key] = path
        entry = m["entry"]
        if not isinstance(entry, str) or entry not in self.files or Path(entry).suffix.lower() not in {".html", ".htm"}:
            self.issue("REJECT", "manifest", "entry must be an exact listed HTML file")
            return False
        return not self.issues

    def ref(self, raw, source, construct, expected=None):
        value = raw.strip()
        if value.startswith("#"):
            if expected:
                self.issue("HOLD", source, f"{construct}: expected an actual local file")
            return  # same-document anchors/SVG local paint references
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", value) or value.startswith(("//", "/", "\\")):
            self.issue("REJECT", source, f"{construct}: forbidden nonlocal reference {value}")
            return
        if not value or re.search(r"[\\%?\x00-\x20]", value):
            self.issue("HOLD", source, f"{construct}: ambiguous/nonliteral reference {value!r}")
            return
        try:
            parsed = urlsplit(value)
        except ValueError:
            self.issue("HOLD", source, f"{construct}: unparseable reference")
            return
        if parsed.scheme or parsed.netloc or not parsed.path:
            self.issue("REJECT", source, f"{construct}: nonlocal reference {value!r}")
            return
        key = posixpath.normpath(posixpath.join(posixpath.dirname(source), parsed.path))
        if key in (".", "..") or key.startswith("../"):
            self.issue("REJECT", source, f"{construct}: outside root {value!r}")
            return
        if key not in self.files:
            self.issue("REJECT", source, f"{construct}: missing or unlisted {key!r}")
            return
        suffix = Path(key).suffix.lower()
        if expected and suffix != expected:
            self.issue("HOLD", source, f"{construct}: expected {expected} literal, got {key}")
            return
        self.edges.append({"source": source, "reference": value, "file": key,
                           "construct": construct, "sha256": self.manifest["files"][key]})
        if suffix in STATIC:
            self.scan(key)
        elif suffix not in OPAQUE:
            self.issue("HOLD", source, f"{construct}: unsupported dependency type {key!r}")

    def css(self, code, source, construct):
        def hold(message):
            self.issue("HOLD", source, f"{construct}: {message}")
        tokens = [m for m in TOKEN.finditer(code) if not m.group().isspace() and not m.group().startswith("/*")]
        vals = [m.group() for m in tokens]
        if len(code) > 2_000_000:
            hold("CSS exceeds bounded scanner size")
            return
        if any(v in ("\\", "'", '"') or (v == "/" and i+1 < len(vals) and vals[i+1] == "*")
               for i, v in enumerate(vals)):
            hold("CSS escape, malformed quote or comment not supported")
        stack = []
        for v in vals:
            if v in ("(", "{", "["):
                stack.append(v)
            elif v in (")", "}", "]"):
                if not stack or stack.pop() != {")":"(", "}":"{", "]":"["}[v]:
                    hold("unbalanced CSS delimiters")
                    break
        if stack:
            hold("unbalanced CSS delimiters")

        def literal(i):
            """Return a sole string/URL and next token, or unknown."""
            if i >= len(vals):
                return None, i
            v = vals[i]
            if v.startswith(("'", '"')) and len(v) > 1:
                return v[1:-1], i+1
            if v.lower() != "url" or vals[i+1:i+2] != ["("]:
                return None, i+1
            j = i+2
            while j < len(vals) and vals[j] not in ("(", ")"):
                j += 1
            if j >= len(vals) or vals[j] != ")":
                return None, i+2
            if j == i+3 and vals[i+2].startswith(("'", '"')) and len(vals[i+2]) > 1:
                return vals[i+2][1:-1], j+1
            text = code[tokens[i+1].end():tokens[j].start()].strip()
            if not text or re.search(r"""[\s"'\\]|/\*""", text):
                return None, j+1
            return text, j+1

        i = 0
        ident = re.compile(r"[-_a-zA-Z\u0080-\uffff][-\w]*\Z")
        while i < len(vals):
            v = vals[i].lower()
            if v in ("@import", "@namespace"):
                j = i+1
                if v == "@namespace" and j < len(vals) and ident.fullmatch(vals[j]) and vals[j].lower() != "url":
                    j += 1  # optional namespace prefix
                value, end = literal(j)
                if value is None:
                    hold(f"{v} not a bounded literal")
                elif v == "@import":
                    self.ref(value, source, "@import", ".css")
                elif value not in NAMESPACES:
                    hold("unknown inert namespace URI")
                i = max(end, i+1)
                if v == "@namespace" and vals[i:i+1] != [";"]:
                    hold("unparseable namespace declaration")
                if v == "@import":
                    balance = 0
                    terminated = False
                    for tail in vals[i:]:
                        if tail == "(":
                            balance += 1
                        elif tail == ")":
                            balance -= 1
                        elif not balance and tail in (";", "{", "}", "@import"):
                            terminated = tail == ";"
                            break
                    if not terminated:
                        hold("unterminated import")
                continue
            if v.startswith("@") and v != "@" and v[1:] not in AT:
                hold(f"unknown at-rule {v}")
            if v == "url" and vals[i+1:i+2] == ["("]:
                value, end = literal(i)
                if value is None:
                    hold("nonliteral/dynamic url()")
                else:
                    self.ref(value, source, "url()")
                i = max(end, i+1)
                continue
            if ident.fullmatch(vals[i]) and vals[i+1:i+2] == ["("] and v not in FUNCTIONS:
                hold(f"unknown/dynamic CSS function {v}()")
            i += 1

    def srcset(self, raw, source):
        for item in raw.split(","):
            fields = item.strip().split()
            if not fields:
                self.issue("HOLD", source, "empty srcset candidate")
                continue
            self.ref(fields[0], source, "srcset")
            if len(fields) > 2 or (len(fields) == 2 and not re.fullmatch(r"(?:[1-9]\d*w|(?:\d+(?:\.\d+)?|\.\d+)x)", fields[1])):
                self.issue("HOLD", source, "unsupported srcset descriptor")

    def scan(self, key):
        if key in self.seen:
            return
        self.seen.add(key)
        path = self.files[key]
        try:
            if path.stat().st_size > 2_000_000:
                self.issue("HOLD", key, "text dependency exceeds bounded size")
                return
            text = path.read_text(encoding="utf-8-sig")
            if path.suffix.lower() == ".css":
                self.css(text, key, "stylesheet")
            else:
                parser = NativeHTML(self, key)
                parser.feed(text)
                parser.close()
                if parser.style is not None:
                    self.issue("HOLD", key, "unclosed style element")
        except (ValueError, UnicodeError, OSError, RecursionError) as exc:
            self.issue("HOLD", key, f"unparseable text dependency: {exc}")

    def run(self):
        if self.check_manifest():
            self.scan(self.manifest["entry"])
        status = ("REJECT" if any(i["level"] == "REJECT" for i in self.issues)
                  else "HOLD" if self.issues else "ADMITTED_STATIC_LITERAL_SCOPE")
        return {"status": status, "scanned": sorted(self.seen), "dependencies": self.edges, "issues": self.issues}


class NativeHTML(HTMLParser):
    def __init__(self, gate, source):
        super().__init__(convert_charrefs=True)
        self.gate, self.source, self.style = gate, source, None

    def hold(self, message):
        self.gate.issue("HOLD", self.source, message)

    def handle_starttag(self, tag, attrs):
        names = [k for k, _ in attrs]
        if len(names) != len(set(names)):
            self.hold(f"duplicate attributes on {tag}")
        d = dict(attrs)
        if tag in DYNAMIC_TAGS:
            self.hold(f"unsupported/dynamic <{tag}>")
        if tag == "meta" and str(d.get("http-equiv", "")).lower().strip() == "refresh":
            self.hold("dynamic meta refresh")
        if tag == "style":
            if self.style is not None:
                self.hold("nested style element")
            self.style = []
        for key, value in attrs:
            s = value or ""
            if key.startswith("on") or key in {"srcdoc", "ping", "archive", "codebase", "xml:base"}:
                self.hold(f"unknown/dynamic {tag}@{key}")
            elif key == "xmlns" or key.startswith("xmlns:"):
                if s not in NAMESPACES:
                    self.hold(f"unknown inert namespace {key}")
            elif key in REFS or (key == "data" and tag == "object"):
                expected = ".css" if tag == "link" and key == "href" and "stylesheet" in (d.get("rel") or "").lower().split() else None
                self.gate.ref(s, self.source, f"{tag}@{key}", expected)
            elif key in {"srcset", "imagesrcset"}:
                self.gate.srcset(s, self.source)
            elif key == "style" or key in PRESENTATION:
                self.gate.css(s, self.source, f"{tag}@{key}")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "style":
            if self.style is None:
                self.hold("unmatched style end")
            else:
                self.gate.css("".join(self.style), self.source, "style element")
                self.style = None

    def handle_data(self, data):
        if self.style is not None:
            self.style.append(data)
        elif re.search(r"<[a-zA-Z!/][^>]*$", data):
            self.hold("possibly unparsed markup")

    def handle_decl(self, decl):
        if decl.strip().lower() != "doctype html":
            self.hold("unsupported markup declaration")

    def unknown_decl(self, data):
        self.hold("unknown markup declaration")

    def handle_pi(self, data):
        if not (self.source.lower().endswith(".svg") and data.lower().startswith("xml ")):
            self.hold("unsupported processing instruction")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True)
    p.add_argument("--manifest", required=True)
    args = p.parse_args(argv)
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys)
        result = Gate(args.root, manifest).run()
    except (OSError, ValueError, TypeError) as exc:
        result = {"status": "HOLD", "issues": [{"level":"HOLD","source":"gate","message":str(exc)}]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"ADMITTED_STATIC_LITERAL_SCOPE":0, "REJECT":1, "HOLD":2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())


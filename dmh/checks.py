"""Bounded semantic checks of one supplied static landing-page artifact.

This is not a browser, HTML/CSS conformance or security validator.  It checks
declared local resources, actual markup/semantic records, and recipe color
pairs.  Source preservation, computed visibility, composed contrast, device
behavior and human quality require separate evidence.
"""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import re

from .contract import ContractError, validate_brief, validate_recipe
from .font_css import FONT_STYLE_ATTRIBUTE, font_style_block, font_style_text
from .font_pack import font_pack_coverage, get_font_pack_manifest

_MAX_HTML = 1024 * 1024
_MAX_NODES = 12000
_MAX_DEPTH = 96
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_BLOCK = frozenset(
    "address article aside blockquote dd div dl dt fieldset figcaption figure "
    "footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section "
    "table tbody td th thead tr ul".split()
)
_NONCONTENT = frozenset(("head", "style", "script", "template", "noscript", "title"))
_GROUPS = frozenset(("article", "li", "tr", "div", "section", "figure", "dl", "dd", "aside"))
_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
_CSS_URL = re.compile(r'''url\s*\(\s*(?:(["'])(.*?)\1|([^)]*?))\s*\)''', re.I | re.S)


def _normal(text):
    return " ".join(text.split())


def _issue(code, detail, role="page"):
    return {"role": role, "code": code, "detail": detail}


class _ParseLimit(ValueError):
    pass


class _Node:
    __slots__ = ("tag", "attrs", "parent", "parts", "children", "order",
                 "hidden", "_text", "_raw")

    def __init__(self, tag, attrs, parent, order):
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.parts = []
        self.children = []
        self.order = order
        self.hidden = (
            (parent is not None and parent.hidden)
            or tag in _NONCONTENT
            or "hidden" in attrs
            or (attrs.get("aria-hidden") or "").strip().lower() == "true"
        )
        self._text = None
        self._raw = None

    def add(self, child):
        self.parts.append(child)
        self.children.append(child)

    def visible_text(self):
        if self._text is None:
            if self.hidden:
                self._text = ""
            else:
                self._text = _normal(self.raw_text())
        return self._text

    def raw_text(self):
        if self._raw is None:
            parts = []
            for part in self.parts:
                if isinstance(part, str):
                    parts.append(part)
                elif not part.hidden:
                    value = part.raw_text()
                    if part.tag in _BLOCK or part.tag == "br":
                        parts.extend((" ", value, " "))
                    else:
                        parts.append(value)
            self._raw = "".join(parts)
        return self._raw


class _Page(HTMLParser):
    """Small bounded tree for this HTML profile, not a browser DOM."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("#document", {}, None, -1)
        self.stack = [self.root]
        self.nodes = []
        self.duplicate_attributes = False
        self.font_marked = []

    def _start(self, tag, attrs, closed):
        if len(self.nodes) >= _MAX_NODES:
            raise _ParseLimit("HTML exceeds the bounded element count")
        if len(self.stack) >= _MAX_DEPTH:
            raise _ParseLimit("HTML exceeds the bounded nesting depth")
        # Usual omitted end tags of flat article/list/table fixtures.  This
        # deliberate subset does not claim full HTML5 parsing behavior.
        if self.stack[-1].tag == "p" and tag in _BLOCK:
            self.stack.pop()
        if ((tag == "li" and self.stack[-1].tag == "li")
                or (tag in ("dt", "dd") and self.stack[-1].tag in ("dt", "dd"))
                or (tag in ("td", "th") and self.stack[-1].tag in ("td", "th"))
                or (tag == "tr" and self.stack[-1].tag == "tr")):
            self.stack.pop()
        names = [key for key, _ in attrs]
        if len(names) != len(set(names)):
            self.duplicate_attributes = True
        node = _Node(tag, dict(attrs), self.stack[-1], len(self.nodes))
        self.nodes.append(node)
        if FONT_STYLE_ATTRIBUTE in node.attrs:
            self.font_marked.append((node, self.getpos()))
        self.stack[-1].add(node)
        if not closed and tag not in _VOID:
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, True)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].parts.append(data)



def _font_observation(brief):
    """Optional profile evidence only; never attest loading or rendering."""
    selected = brief["constraints"].get("font_pack")
    if selected is None:
        return None
    manifest = get_font_pack_manifest(selected)
    if manifest is None or manifest.locale != brief["locale"]:
        raise ContractError("font observation requires the selected locale-matching manifest")
    return {
        "pack_id": manifest.pack_id,
        "canonical_style": "UNOBSERVED",
        "literal_text_scalars": "UNOBSERVED",
        "font_files": "UNOBSERVED",
        "browser_loaded": "UNOBSERVED",
        "browser_glyphs": "UNOBSERVED",
    }


def _font_profile(page, html, observation, errors):
    """Admit only the exact dedicated canonical declaration, not other CSS.

    The location is bound to the parser's observed start position so a
    matching literal in an HTML comment cannot authorize another element.
    This bounded markup/syntax check is not browser CSS parsing or a sanitizer.
    """
    if observation is None:
        return None
    pack_id = observation["pack_id"]
    heads = [n for n in page.nodes if n.tag == "head"]
    marked = page.font_marked
    valid = len(marked) == 1 and len(heads) == 1
    node = None
    if valid:
        node, (line, column) = marked[0]
        head = heads[0]
        valid = (
            node.tag == "style" and node.parent is head
            and head.parent is not None and head.parent.tag == "html"
            and head.parent.parent is page.root
            and node.attrs == {FONT_STYLE_ATTRIBUTE: pack_id}
            and not node.children
            and "".join(node.parts) == font_style_text(pack_id)
        )
        if valid:
            # HTMLParser line numbers count LF, not other Unicode line breaks.
            tail = html.split("\n", line - 1)
            offset = len(html) - len(tail[-1]) + column
            valid = len(tail) == line and html.startswith(font_style_block(pack_id), offset)
    observation["canonical_style"] = "match" if valid else "mismatch"
    if not valid:
        errors.append(_issue("font_declaration",
            "opt-in font pack requires exactly one canonical dedicated style in head"))

    # Check literal actual page text, not normalized semantic comparison text.
    # An absent optional label in requirements is not used here. Include
    # aria-hidden body markup because aria-hidden alone does not prevent paint.
    # Head/title, style and other non-content text do not use body typography.
    state = "measured_codepoints"
    stack = [page.root]
    while stack:
        item = stack.pop()
        if item.tag in _NONCONTENT:
            continue
        for part in item.parts:
            if isinstance(part, str):
                coverage = font_pack_coverage(pack_id, part)
                if coverage == "known_missing":
                    state = coverage
                elif coverage != "measured_codepoints" and state != "known_missing":
                    state = "unmeasured"
        stack.extend(item.children)
    observation["literal_text_scalars"] = state
    if state != "measured_codepoints":
        errors.append(_issue("font_text_coverage",
            "actual literal page text falls outside the measured common cmap"))
    return node if valid else None


def _font_extra_style(style, errors, role="page"):
    """Extra syntax bounds for this opt-in profile, not a CSS security parser."""
    if "\\" in style:
        errors.append(_issue("font_style_syntax",
            "CSS escapes outside the canonical font declaration are unsupported", role))
    if re.search(r"@font-face\b", style, re.I):
        errors.append(_issue("font_declaration",
            "additional font-face rules are outside the opt-in font profile", role))


def _walk(node, include_self=True):
    if include_self:
        yield node
    for child in node.children:
        yield from _walk(child)


def _inside(node, parent):
    while node is not None:
        if node is parent:
            return True
        node = node.parent
    return False


def _match_units(node, text):
    """Smallest actual semantic text units matching normalized supplied text."""
    text = _normal(text)
    if not text:
        return []
    matches = [
        part for part in _walk(node)
        if not part.hidden and part.visible_text() == text
    ]
    ids = {part.order for part in matches}
    return [
        part for part in matches
        if not any(child.order in ids for child in _walk(part, False))
    ]


def _heading_level(node):
    if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return int(node.tag[1])
    if node.attrs.get("role") == "heading":
        value = node.attrs.get("aria-level")
        if value in ("1", "2", "3", "4", "5", "6"):
            return int(value)
    return None


def _images(roots, *, visible_only=True):
    return [
        (part.attrs.get("src"), part.attrs.get("alt"))
        for root in roots for part in _walk(root)
        if part.tag == "img" and (not visible_only or not part.hidden)
    ]


def _orders(roots):
    return frozenset(part.order for root in roots for part in _walk(root))


def _evidence_strings(entry):
    return [_normal(entry[k]) for k in ("title", "body", "label")
            if _normal(entry.get(k, ""))]


def _group_matches(roots, entry, assets, other_titles, require_media):
    counts = Counter(_evidence_strings(entry))
    for value, count in counts.items():
        found = {part.order for root in roots for part in _match_units(root, value)}
        if len(found) < count:
            return False
    # Do not allow an unrelated entry title in the common parent to stand
    # in for the correct per-record presenter.
    if any(_match_units(root, title)
           for root in roots for title in other_titles):
        return False
    expected = []
    if require_media and entry["asset_id"] is not None:
        asset = assets[entry["asset_id"]]
        expected.append((asset["path"], asset["alt"]))
    return _images(roots) == expected and _images(roots, visible_only=False) == expected


def _sibling_group(unit, boundary):
    """Also allow ordinary dt/dd or heading-followed-by-content records."""
    node = unit
    while node is not None and node is not boundary:
        level = _heading_level(node)
        if node.tag == "dt" or (level is not None and level >= 3):
            parent = node.parent
            if parent is None:
                return ()
            siblings = parent.children
            items = [node]
            for sibling in siblings[siblings.index(node) + 1:]:
                if node.tag == "dt":
                    if sibling.tag != "dd":
                        break
                else:
                    next_level = _heading_level(sibling)
                    if next_level is not None and next_level <= level:
                        break
                items.append(sibling)
            return tuple(items)
        node = node.parent
    return ()


def _evidence_candidates(adjacent, entry, assets, entries, require_media):
    title = _normal(entry["title"])
    others = {
        _normal(item["title"]) for item in entries
        if _normal(item["title"]) != title
    } - set(_evidence_strings(entry))
    candidates = {}
    for unit in _match_units(adjacent, title):
        node = unit
        found = False
        while node is not None and node is not adjacent:
            if node.tag in _GROUPS and _group_matches((node,), entry, assets, others, require_media):
                roots = (node,)
                candidates[_orders(roots)] = roots
                found = True
                break
            node = node.parent
        if not found:
            roots = _sibling_group(unit, adjacent)
            if roots and _group_matches(roots, entry, assets, others, require_media):
                candidates[_orders(roots)] = roots
    # Prefer minimal independent presenters, not arbitrary shared parents.
    return sorted(
        (key for key in candidates if not any(other < key for other in candidates)),
        key=lambda key: (min(key), len(key)),
    )


def _luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
              for v in parts]
    return sum(c * v for c, v in zip((0.2126, 0.7152, 0.0722), linear))


def _ratio(a, b):
    x, y = sorted((_luminance(a), _luminance(b)))
    return (y + 0.05) / (x + 0.05)


def _contrast(recipe, errors):
    rows = []
    if type(recipe) is not dict or type(recipe.get("theme")) is not dict:
        return rows
    palette = recipe["theme"].get("palette")
    if type(palette) is not dict:
        return rows
    for fg, bg in (("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
                   ("muted", "surface"), ("accent_ink", "accent")):
        a, b = palette.get(fg), palette.get(bg)
        if type(a) is not str or type(b) is not str or not _HEX.fullmatch(a) or not _HEX.fullmatch(b):
            continue  # Contract validation covers malformed values.
        ratio = _ratio(a, b)
        passed = ratio >= 4.5
        rows.append({"foreground": fg, "background": bg, "ratio": round(ratio, 4),
                     "minimum": 4.5, "pass": passed})
        if not passed:
            errors.append(_issue("declared_contrast", f"{fg}/{bg} is below 4.5:1",
                                 "theme"))
    return rows


def _result(errors, warnings, ratios, font_observation=None):
    passed = not errors
    if len(errors) > 80:
        total = len(errors)
        errors = errors[:80] + [_issue("diagnostic_limit", f"{total} issues; first 80 shown")]
    result = {
        "status": "static_pass_render_unobserved" if passed else "fail",
        "static_status": "pass" if passed else "fail",
        "hard_errors": errors,
        "warnings": warnings,
        "declared_contrast": {"basis": "solid_recipe_palette_only", "pairs": ratios},
        "rendered": "UNOBSERVED",
        "browser": "UNOBSERVED",
        "device": "UNOBSERVED",
        "native": "UNOBSERVED",
        "actual_composed_contrast": "UNOBSERVED",
        "asset_files": "UNOBSERVED",
        "scope_original": "UNOBSERVED",
        "human_quality": "UNOBSERVED",
        "unmodelled_factual_claims": "UNOBSERVED",
    }
    if font_observation is not None:
        result["font_observation"] = font_observation
    return result


def _subject_copy(node, excluded):
    """Source-visible text without independently checked action subtrees."""
    if node.hidden or node.order in excluded:
        return ""
    parts = []
    for child in node.parts:
        if isinstance(child, str):
            parts.append(child)
        elif child.order in excluded:
            parts.append(" ")
        else:
            value = _subject_copy(child, excluded)
            if child.tag in _BLOCK or child.tag == "br":
                parts.extend((" ", value, " "))
            else:
                parts.append(value)
    return "".join(parts)


def _subject_positions(text, phrase):
    """Literal normalized phrase boundaries, streamed rather than accumulated."""
    if not phrase:
        return
    pos = 0
    while True:
        i = text.find(phrase, pos)
        if i < 0:
            return
        j = i + len(phrase)
        if ((i == 0 or not (text[i - 1].isalnum() and phrase[0].isalnum()))
                and (j == len(text) or not (text[j].isalnum() and phrase[-1].isalnum()))):
            yield i, j
        pos = i + 1


def _subject_label_check(page, hero, brief, recipe, errors):
    """Actual producer role check for the opted-in brief, not the common gate.

    No marker requirement is added to the ordinary direct evaluator. Here
    the compiler's dedicated role must match its selected show/omit knob;
    separately count residual label text after accounting for locked copy.
    """
    label = _normal(brief["copy"].get("hero_subject_label", ""))
    if not label:
        return  # exact legacy behavior
    show = recipe["hero"]["knobs"]["subject_label"] == "show"
    marked = [n for n in page.nodes if n.attrs.get("data-role") == "subject-label"]
    if len(marked) != int(show):
        errors.append(_issue("subject_label_count", "subject label role does not match selected show/omit", "hero"))
    elif show:
        node = marked[0]
        headings = [n for n in _walk(hero) if not n.hidden and _heading_level(n) == 1]
        ancestor = node.parent
        # Match the scoped noninteractive label rule through enclosing
        # containers, including the hero itself. No global attribute rule.
        while ancestor is not None:
            if (ancestor.tag in {"a", "button"}
                    or (_inside(ancestor, hero) and (ancestor.tag == "article" or _heading_level(ancestor) is not None))
                    or any(key in ancestor.attrs for key in ("href", "tabindex", "contenteditable"))
                    or bool(set((ancestor.attrs.get("role") or "").lower().split()) & {"link", "button"})):
                break
            ancestor = ancestor.parent
        if (node.tag != "p" or node.hidden or node.children or node.visible_text() != label
                or not _inside(node, hero) or node is hero or ancestor is not None
                or any(key in node.attrs for key in ("href", "tabindex", "contenteditable"))
                or bool(set((node.attrs.get("role") or "").lower().split()) & {"link", "button"})
                or len(headings) != 1 or node.order >= headings[0].order):
            errors.append(_issue("subject_label_role", "expected one exact noninteractive label before H1", "hero"))

    # Other locked text can legitimately contain the subject as a substring.
    # Account for it once in each supplied role, not a global subject
    # whitelist. Act on actual ordinary markup text, not generated CSS.
    excluded = {n.order for n in _walk(hero) if not n.hidden and n.tag == "a"}
    remainder = _normal(_subject_copy(page.root, excluded))
    owned = [_normal(value) for key, value in brief["copy"].items()
             if key != "hero_subject_label" and _normal(value)]
    for entry in brief["evidence"]:
        owned.extend(_evidence_strings(entry))
    if recipe["hero"]["variant"] == "facts":
        owned.extend(_evidence_strings(brief["evidence"][0]))
        owned.append("From the details below" if brief["locale"] == "en" else "아래 상세 정보에서")
    for phrase in sorted(owned, key=len, reverse=True):
        span = next(_subject_positions(remainder, phrase), None)
        if span is None:
            errors.append(_issue("subject_label_association", "locked text cannot be separated from subject label", "hero"))
            return
        i, j = span
        remainder = remainder[:i] + " " * (j - i) + remainder[j:]
    count = 0
    for _ in _subject_positions(remainder, label):
        count += 1
        if count > int(show):
            break  # only 0/1 is eligible; do not accumulate repeated text
    if count != int(show):
        errors.append(_issue("subject_label_count", "unexpected extra or missing subject-label text", "hero"))


def _rail_check(page, hero, adjacent, brief, recipe, entries, assets, font_node, errors, warnings):
    """Source-only paired rail and actual semantic image-role declarations.

    This producer profile names its generated containers. It is not the
    marker-free common evaluator and does not resolve CSS or measure layout.
    """
    rail = recipe["hero"]["layout"] == "intro_gallery_rail"
    root_class = "dmh-intro-gallery-rail"
    hero_class = "dmh-hero-intro-gallery-rail"
    adjacent_class = "dmh-adjacent-intro-gallery-rail"

    def classes(node):
        return (node.attrs.get("class") or "").split()

    found = {name: [] for name in (root_class, hero_class, adjacent_class)}
    for node in page.nodes:
        for name in classes(node):
            if name in found:
                found[name].append(node)
    marked = list(found.values())
    if not rail:
        if any(marked):
            errors.append(_issue("rail_pair_scope", "rail markers require the explicit paired recipe"))
        return
    warnings.append(_issue("rail_declarations_only",
        "paired structure and contain declarations only; tracks, image visibility, cropping and geometry are unobserved"))
    roots = [n for n in page.nodes if "data-dmh-root" in n.attrs]
    if (len(roots) != 1 or marked != [roots, [hero], [adjacent]]
            or roots[0].tag != "main" or roots[0].hidden
            or roots[0].parent.tag != "body" or roots[0].parent.parent.tag != "html"
            or roots[0].parent.parent.parent is not page.root
            or roots[0].children != [hero, adjacent]):
        errors.append(_issue("rail_pair_scope", "expected one standalone rail root and its two ordered region sections"))
        return
    root = roots[0]
    if (hero.tag != "section" or adjacent.tag != "section"
            or "dmh-variant-text" not in classes(hero)
            or "dmh-variant-image" not in classes(adjacent)):
        errors.append(_issue("rail_pair_scope", "rail regions must have their paired text/image declarations"))

    def inner_pair(region, left_class, right_class):
        if len(region.children) != 1:
            return None
        inner = region.children[0]
        if "dmh-inner" not in classes(inner) or len(inner.children) != 2:
            return None
        left, right = inner.children
        if (left.hidden or right.hidden or left.tag != "header" or right.tag != "div"
                or left_class not in classes(left) or right_class not in classes(right)):
            return None
        return left, right

    claim = inner_pair(hero, "dmh-rail-copy", "dmh-rail-decision")
    gallery = inner_pair(adjacent, "dmh-rail-copy", "dmh-evidence-grid")
    if claim is None or gallery is None:
        errors.append(_issue("rail_pair_scope", "expected both rail/reading lane pairs"))
        return
    def one_lane_lead(lane, role, literal, other):
        # The producer's dedicated paragraph is the lead. A different
        # independently checked role (CTA/H2) may have the same approved text.
        # Keep duplicate/unassociated lead text and extra role markers invalid.
        marked_leads = [n for n in page.nodes if n.attrs.get("data-role") == role]
        if len(marked_leads) != 1:
            return False
        lead = marked_leads[0]
        return (lead.tag == "p" and not lead.hidden and _inside(lead, lane)
                and lead.visible_text() == _normal(literal)
                and all(_inside(unit, lead) or _inside(unit, other)
                        for unit in _match_units(lane, literal)))

    actions = [n for n in _walk(claim[1]) if n.tag == "a" and not n.hidden]
    headings = [n for n in _walk(gallery[0]) if not n.hidden and _heading_level(n) == 2]
    if (len([n for n in _walk(claim[0]) if not n.hidden and _heading_level(n) == 1]) != 1
            or any(n.tag == "a" for n in _walk(claim[0]))
            or len(actions) != 1
            or not one_lane_lead(claim[1], "lead", brief["copy"]["lead"], actions[0])
            or len(headings) != 1
            or not one_lane_lead(gallery[0], "adjacent-lead", brief["copy"]["adjacent_lead"], headings[0])):
        errors.append(_issue("rail_pair_scope", "hero claim/action or adjacent introduction is in the wrong rail lane"))

    records = [n for n in page.nodes
               if n.attrs.get("data-role") == "evidence" or "data-evidence-id" in n.attrs]
    images = [n for n in page.nodes if n.tag == "img"
              or n.attrs.get("data-role") == "image" or "data-asset-id" in n.attrs]
    if (len(records) != 3 or records != gallery[1].children
            or [n.attrs.get("data-evidence-id") for n in records] != [e["id"] for e in entries]
            or any(n.tag != "article" or n.hidden or n.attrs.get("data-role") != "evidence" for n in records)):
        errors.append(_issue("rail_evidence_roster", "expected exactly the three ordered evidence articles", "adjacent"))
    figures = [n for n in page.nodes if n.attrs.get("data-role") in ("evidence-media", "hero-media")]
    if (len(images) != 3 or figures != [n.parent for n in images]
            or any(n.tag != "img" or n.hidden or not _inside(n, gallery[1]) for n in images)):
        errors.append(_issue("rail_media_scope", "rail images must appear only in the three visible gallery records"))
    if len(records) == len(images) == 3:
        for entry, record, image in zip(entries, records, images):
            asset = assets[entry["asset_id"]]
            figure = image.parent
            wanted = {"data-role": "image", "data-asset-id": asset["id"],
                      "src": asset["path"], "alt": asset["alt"],
                      "width": str(asset["width"]), "height": str(asset["height"])}
            if (figure.tag != "figure" or figure.parent is not record
                    or figure.attrs.get("data-role") != "evidence-media"
                    or "dmh-evidence-media" not in classes(figure) or figure.children != [image]
                    or any(image.attrs.get(k) != v for k, v in wanted.items())):
                errors.append(_issue("rail_image_role", "image identity or declared intrinsic dimensions differ from its evidence role", "adjacent"))
            for field in ("title", "body", "label"):
                literal = _normal(entry.get(field, ""))
                units = [n for n in _walk(record) if n.attrs.get("data-role") == "evidence-" + field]
                if (len(units) != int(bool(literal))
                        or any(n.hidden or n.visible_text() != literal for n in units)):
                    errors.append(_issue("rail_evidence_roster", "evidence text role differs from its locked record", "adjacent"))

    # Source declarations from the canonical producer, not a CSS cascade
    # simulation. Recognize the dedicated rule and explicit fit overrides;
    # other rendered geometry and actual source visibility remain unobserved.
    styles = []
    inline = []
    for node in page.nodes:
        if node is not font_node and node.tag == "style":
            styles.append(re.sub(r"/\*.*?\*/", "", "".join(part for part in node.parts
                                                          if isinstance(part, str)), flags=re.S))
        if node.attrs.get("style"):
            inline.append(re.sub(r"/\*.*?\*/", "", node.attrs["style"], flags=re.S))
    selector = "[data-dmh-root].dmh-intro-gallery-rail .dmh-adjacent-intro-gallery-rail .dmh-evidence-media img"
    css = "\n".join(styles)
    rules = re.findall(re.escape(selector) + r"\s*\{([^{}]*)\}", css)

    def values(text, key):
        return [v.strip() for v in re.findall(r"(?:^|[;{])\s*" + re.escape(key)
                                                + r"\s*:\s*([^;}]+)", text,
                                                flags=0 if key.startswith("--") else re.I)]

    tokens = root.attrs.get("style") or ""
    if (values(tokens, "--dmh-rail-lead-fr") != ["34fr"]
            or values(tokens, "--dmh-rail-main-fr") != ["66fr"]):
        errors.append(_issue("rail_pair_scope", "expected the one fixed shared 34/66 source track declaration"))
    # The band is derived from the shortest admissible aspect (rounded
    # down in integer hundredths), never a recipe knob or file observation.
    # Verify the two known source rules and their scope, not general CSS.
    hundredths = min(100 * assets[e["asset_id"]]["width"] // assets[e["asset_id"]]["height"]
                     for e in entries)
    expected_band = (".9" if hundredths == 90 else
                     f"{hundredths // 100}.{hundredths % 100:02d}".rstrip("0").rstrip("."))
    band_rules = list(re.finditer(re.escape(selector.removesuffix(" img"))
                                  + r"\s*\{([^{}]*)\}", css))

    def narrow_rule(match):
        prefix = css[:match.start()]
        header = "@media (max-width:740px) {"
        start = prefix.rfind(header)
        if start < 0:
            return False
        depth = 1
        for ch in prefix[start + len(header):]:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return False  # that narrow source block already closed
        return depth == 1

    if (len(band_rules) != 2
            or css[:band_rules[0].start()].count("{") != css[:band_rules[0].start()].count("}")
            or values(band_rules[0].group(1), "aspect-ratio") != [expected_band]
            or not narrow_rule(band_rules[1])
            or values(band_rules[1].group(1), "aspect-ratio") != ["auto"]
            or any(values(n.attrs.get("style") or "", "aspect-ratio") for n in figures)):
        errors.append(_issue("rail_band_declaration", "expected one derived gallery band and narrow intrinsic declaration", "adjacent"))
    if (len(rules) != 1
            or any(values(rules[0], key) != [value] for key, value in
                   (("width", "100%"), ("height", "auto"), ("max-width", "100%"), ("object-fit", "contain")))
            or any(value.lower() != "contain" for style in styles + inline
                   for value in values(style, "object-fit"))):
        errors.append(_issue("rail_contain_declaration", "expected dedicated natural-size contain declarations without a conflicting explicit fit", "adjacent"))


def _ordered_stream_check(page, adjacent, entries, assets, errors):
    """Producer-only structural witness, not a rendered-layout assertion."""
    def has_class(node, value):
        return value in (node.attrs.get("class") or "").split()

    if (not has_class(adjacent, "dmh-adjacent-ordered-stream") or len(adjacent.children) != 1
            or not has_class(adjacent.children[0], "dmh-inner")
            or len(adjacent.children[0].children) != 2):
        errors.append(_issue("ordered_stream_scope", "expected the fixed ordered instruction region", "adjacent"))
        return
    header, group = adjacent.children[0].children
    records = [n for n in page.nodes if n.attrs.get("data-role") == "evidence" or "data-evidence-id" in n.attrs]
    images = [n for n in page.nodes if n.tag == "img" or n.attrs.get("data-role") == "image"
              or "data-asset-id" in n.attrs]
    if (header.tag != "header" or header.hidden or group.tag != "div" or group.hidden
            or not has_class(group, "dmh-evidence-grid") or records != group.children
            or len(records) != 3 or len(images) != 3
            or [r.attrs.get("data-evidence-id") for r in records] != [e["id"] for e in entries]):
        errors.append(_issue("ordered_stream_scope", "expected three ordered stage articles and images only", "adjacent"))
        return
    for entry, record, image in zip(entries, records, images):
        if (record.tag != "article" or record.hidden or record.attrs.get("data-role") != "evidence"
                or len(record.children) != 2):
            errors.append(_issue("ordered_stream_stage", "expected a visible copy-first stage article", "adjacent"))
            continue
        copy, figure = record.children
        expected = [("h3", "evidence-title", entry["title"]),
                    ("p", "evidence-label", entry["label"]),
                    ("p", "evidence-body", entry["body"])]
        actual = [(n.tag, n.attrs.get("data-role"), n.visible_text()) for n in copy.children]
        asset = assets[entry["asset_id"]]
        wanted = {"data-role": "image", "data-asset-id": asset["id"], "src": asset["path"],
                  "alt": asset["alt"], "width": str(asset["width"]), "height": str(asset["height"])}
        literal = _normal(" ".join(value for _, _, value in expected))
        if (copy.tag != "div" or copy.hidden or not has_class(copy, "dmh-evidence-copy")
                or actual != [(tag, role, _normal(value)) for tag, role, value in expected]
                or any(n.hidden for n in copy.children)
                or record.visible_text() != literal
                or figure.tag != "figure" or figure.hidden or figure.attrs.get("data-role") != "evidence-media"
                or figure.children != [image] or image.tag != "img" or image.hidden
                or any(image.attrs.get(k) != v for k, v in wanted.items())):
            errors.append(_issue("ordered_stream_stage", "stage copy, order or linked image differs", "adjacent"))


def static_check(brief, recipe, html):
    """Check actual markup against locked roles; success is static only."""
    errors, warnings = [], []
    font_observation = None
    # Independently evaluate well-formed color pairs even if the contract
    # already refuses them.  This does not assert what the CSS painted.
    ratios = _contrast(recipe, errors)
    try:
        brief = validate_brief(brief)
        font_observation = _font_observation(brief)
        recipe = validate_recipe(recipe, brief)
    except ContractError as exc:
        errors.append(_issue("contract_invalid", str(exc), "input"))
        return _result(errors, warnings, ratios, font_observation)

    if type(html) is not str:
        errors.append(_issue("html_type", "expected a text HTML artifact"))
        return _result(errors, warnings, ratios, font_observation)
    try:
        size = len(html.encode("utf-8"))
    except UnicodeError:
        errors.append(_issue("html_encoding", "invalid Unicode HTML"))
        return _result(errors, warnings, ratios, font_observation)
    if not size or size > _MAX_HTML:
        errors.append(_issue("html_size", "empty or oversized HTML"))
        return _result(errors, warnings, ratios, font_observation)
    page = _Page()
    try:
        page.feed(html)
        page.close()
    except (_ParseLimit, ValueError, RecursionError, AssertionError):
        errors.append(_issue("html_parse", "HTML parsing failed or exceeded bounds"))
        return _result(errors, warnings, ratios, font_observation)
    if page.duplicate_attributes:
        errors.append(_issue("duplicate_attribute", "duplicate HTML attribute"))
    font_node = _font_profile(page, html, font_observation, errors)
    if font_observation is not None:
        warnings.append(_issue("font_declarations_only",
            "font declarations and literal markup scalars only; CSS generated text, files, font load and glyph selection are not observed"))

    ids = {}
    for node in page.nodes:
        if "id" in node.attrs:
            ids.setdefault(node.attrs["id"], []).append(node)
    if any(len(nodes) > 1 for nodes in ids.values()):
        errors.append(_issue("duplicate_id", "HTML IDs must be unique"))
    hero = ids.get("dmh-hero", [])
    adjacent = ids.get("dmh-adjacent", [])
    regions = len(hero) == len(adjacent) == 1
    if regions:
        hero, adjacent = hero[0], adjacent[0]
        regions = (
            not hero.hidden and not adjacent.hidden
            and hero.order < adjacent.order
            and not _inside(adjacent, hero) and not _inside(hero, adjacent)
        )
    if not regions:
        errors.append(_issue("region_scope", "expected ordered distinct visible hero and adjacent anchors"))
        return _result(errors, warnings, ratios, font_observation)

    assets = {asset["id"]: asset for asset in brief["assets"]}
    # Text/facts adjacent variants retain semantic evidence and intentionally
    # leave optional linked media unused. Only declared recipe-selected media
    # can appear as generated page resources.
    adjacent_recipe = recipe["adjacent"]
    variant = adjacent_recipe["variant"]
    image_entry_ids = set(
        adjacent_recipe["image_evidence_ids"] if variant == "mixed" else
        adjacent_recipe["evidence_ids"] if variant == "image" else ()
    )
    entries_by_id = {item["id"]: item for item in brief["evidence"]}
    entries = [entries_by_id[key] for key in adjacent_recipe["evidence_ids"]]
    selected = set()
    if recipe["hero"]["media_id"] is not None:
        selected.add(recipe["hero"]["media_id"])
    selected.update(entry["asset_id"] for entry in entries
                    if entry["id"] in image_entry_ids and entry["asset_id"] is not None)
    paths = {assets[key]["path"] for key in selected}
    image_roles = {(assets[key]["path"], assets[key]["alt"]) for key in selected}

    # Only the first static profile: no external resources/interactivity.
    # This is a limited markup check, not a sanitizer or network attestation.
    for node in page.nodes:
        role = "hero" if _inside(node, hero) else "adjacent" if _inside(node, adjacent) else "page"
        if node.tag in ("script", "iframe", "frame", "object", "embed", "base", "form"):
            errors.append(_issue("unsupported_element", f"{node.tag} is not in the static profile", role))
        if node.tag in ("button", "input", "select", "textarea") and role != "page":
            errors.append(_issue("unsupported_control", "use an actual declared local anchor", role))
        if node.tag == "img":
            key = (node.attrs.get("src"), node.attrs.get("alt"))
            if key not in image_roles or not brief["constraints"]["allow_media"]:
                errors.append(_issue("asset_reference", "image source/alt is not an allowed media record", role))
        elif "src" in node.attrs or "poster" in node.attrs:
            errors.append(_issue("unsupported_resource", "unexpected resource in static profile", role))
        if "srcset" in node.attrs:
            errors.append(_issue("unsupported_resource", "srcset not supported in this profile", role))
        if "href" in node.attrs:
            href = node.attrs.get("href") or ""
            if not href.startswith("#") or len(href) == 1 or len(ids.get(href[1:], [])) != 1:
                errors.append(_issue("local_link", "href must identify a unique local target", role))
            elif node.tag == "a" and role in ("hero", "adjacent") and href not in ("#dmh-hero", "#dmh-adjacent"):
                errors.append(_issue("action_target", "region link target is not declared for this profile", role))
        if node.tag == "a" and "href" not in node.attrs and role != "page":
            errors.append(_issue("action_target", "region anchor has no actual href", role))
        style = node.attrs.get("style") or ""
        if node.tag == "style":
            style += "".join(part for part in node.parts if isinstance(part, str))
        if style and node is not font_node:
            style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
            if font_observation is not None:
                _font_extra_style(style, errors, role)
            if re.search(r"@import\b", style, re.I):
                errors.append(_issue("style_resource", "stylesheet imports not supported", role))
            for match in _CSS_URL.finditer(style):
                url = (match.group(2) if match.group(1) else match.group(3)).strip()
                if recipe["hero"]["layout"] == "intro_gallery_rail":
                    errors.append(_issue("rail_media_scope", "rail gallery images must be semantic img elements", role))
                elif adjacent_recipe["layout"] == "ordered_stream":
                    errors.append(_issue("ordered_stream_scope", "stage images must be semantic img elements", role))
                elif variant == "mixed" and url in paths:
                    errors.append(_issue("mixed_media_scope", "mixed role images must be semantic img elements", role))
                elif url not in paths and not (url.startswith("#") and len(ids.get(url[1:], [])) == 1):
                    errors.append(_issue("style_resource", "stylesheet resource not declared locally", role))

    copy = brief["copy"]
    pairs = ((hero, "headline", "lead", 1, "hero"),
             (adjacent, "adjacent_heading", "adjacent_lead", 2, "adjacent"))
    for region, heading_key, lead_key, level, role in pairs:
        headings = [
            n for n in _walk(region)
            if not n.hidden and _heading_level(n) == level
            and n.visible_text() == _normal(copy[heading_key])
        ]
        if len(headings) != 1:
            errors.append(_issue("required_heading", "expected supplied heading once", role))
        if _normal(copy[lead_key]) and not _match_units(region, copy[lead_key]):
            errors.append(_issue("required_lead", "missing supplied lead text", role))

    actions = Counter((_normal(item["label"]), item["href"]) for item in brief["actions"])
    actual = Counter((n.visible_text(), n.attrs.get("href"))
                     for n in _walk(hero) if n.tag == "a" and not n.hidden)
    if actual != actions:
        errors.append(_issue("action_roster", "visible hero actions differ from supplied action roster", "hero"))
    if any(n.tag == "a" and not n.hidden for n in _walk(adjacent)):
        errors.append(_issue("action_roster", "unexpected adjacent action in first profile", "adjacent"))

    hero_expected = []
    media_id = recipe["hero"]["media_id"]
    if media_id is not None:
        asset = assets[media_id]
        hero_expected.append((asset["path"], asset["alt"]))
    if (_images((hero,)) != hero_expected
            or _images((hero,), visible_only=False) != hero_expected):
        errors.append(_issue("hero_media", "visible hero media differs from selected asset", "hero"))

    expected_adjacent_images = [
        (assets[entry["asset_id"]]["path"], assets[entry["asset_id"]]["alt"])
        for entry in entries
        if entry["id"] in image_entry_ids and entry["asset_id"] is not None
    ]
    if (_images((adjacent,)) != expected_adjacent_images
            or _images((adjacent,), visible_only=False) != expected_adjacent_images):
        errors.append(_issue("adjacent_media", "adjacent visible media roster/order differs", "adjacent"))
    if variant == "mixed" and _images((page.root,), visible_only=False) != hero_expected + expected_adjacent_images:
        errors.append(_issue("mixed_media_scope", "mixed image roster must contain only declared role images"))

    # Locate one disjoint presenter per entry in DOM order based on actual
    # semantic text AND matching media; no compiler-only data attributes.
    used = set()
    last = -1
    all_candidates = set()
    for entry in entries:
        candidates = _evidence_candidates(
            adjacent, entry, assets, entries, entry["id"] in image_entry_ids)
        all_candidates.update(candidates)
        chosen = next((key for key in candidates if not used.intersection(key) and min(key) > last), None)
        if chosen is None:
            errors.append(_issue("evidence_record", f"missing/mismatched/out-of-order record {entry['id']}",
                                 "adjacent"))
        else:
            used.update(chosen)
            last = max(chosen)
    if any(not used.intersection(key) for key in all_candidates):
        errors.append(_issue("duplicate_evidence", "extra visible copy of a declared record", "adjacent"))
    for node in _walk(adjacent, False):
        if (node.tag == "article" and not node.hidden and node.visible_text()
                and not used.intersection(_orders((node,)))):
            errors.append(_issue("unexpected_article", "extra unassociated evidence article", "adjacent"))

    if recipe["hero"]["variant"] == "facts":
        entry = brief["evidence"][0]
        for value, count in Counter(_evidence_strings(entry)).items():
            if len(_match_units(hero, value)) < count:
                errors.append(_issue("fact_excerpt", "missing actual supplied fact excerpt", "hero"))
                break

    _subject_label_check(page, hero, brief, recipe, errors)
    _rail_check(page, hero, adjacent, brief, recipe, entries, assets, font_node, errors, warnings)
    if adjacent_recipe["layout"] == "ordered_stream":
        _ordered_stream_check(page, adjacent, entries, assets, errors)

    # The locked content slots above are hard checks.  Unmapped authored
    # prose is only a review warning, not a purported factuality classifier.
    allowed = {_normal(v) for v in copy.values() if _normal(v)}
    allowed.update(_normal(a["label"]) for a in brief["actions"])
    for entry in entries:
        allowed.update(_evidence_strings(entry))
    for role, region in (("hero", hero), ("adjacent", adjacent)):
        unmapped = False
        for node in _walk(region, False):
            if node.hidden or node.tag not in _BLOCK:
                continue
            value = node.visible_text()
            if (value and value not in allowed and not value.isdecimal()
                    and not any(not child.hidden and child.tag in _BLOCK
                                and child.visible_text() for child in _walk(node, False))):
                unmapped = True
                break
        if unmapped:
            warnings.append(_issue("unmapped_copy", "additional visible copy needs independent factual review", role))

    warnings.append(_issue("static_only", "actual rendered visibility, CSS scope, retained originals, files and human quality are not attested"))
    return _result(errors, warnings, ratios, font_observation)

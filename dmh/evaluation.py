"""Pilot task-level static semantics shared by direct and recipe-based artifacts.

The same frozen brief and explicit requirements go to both workflows.  This
module neither uses a recipe nor runs, rewrites or admits HTML for execution.
Resource/profile checks are deliberately bounded markup observations, not a
security sanitizer.  Actual source/asset custody, rendered visibility,
computed contrast, device behavior and human quality require other evidence.
"""
from __future__ import annotations

from collections import Counter
import re

from .contract import ContractError, ORDERED_PURPOSE, validate_brief
from .checks import (
    _BLOCK, _GROUPS, _MAX_HTML, _Page, _ParseLimit, _heading_level, _images,
    _inside, _match_units, _normal, _orders, _sibling_group, _walk,
    _font_observation, _font_profile, _font_extra_style,
)

_SCOPE = {
    "artifact": "single_static_html_with_local_rasters",
    "entry": "index.html",
    "hero_anchor": "dmh-hero",
    "adjacent_anchor": "dmh-adjacent",
    "shared_static_profile": "static-local-raster-r1",
    "protected_original": "brief_and_asset_pack",
}
_FONT_SCOPE = {
    **_SCOPE,
    "artifact": "single_static_html_with_local_rasters_and_pinned_fonts",
    "shared_static_profile": "static-local-raster-font-r1",
}
_COPY_POLICY = {
    "policy": "exact_normalized_supplied_text",
    "headings": "one_required_h1_hero_and_h2_adjacent",
    "actions": "all_once_hero_in_supplied_order",
    "evidence": "complete_once_adjacent_in_supplied_order",
    "other_copy": "no_extra_factual_claims",
}
_TAGS = frozenset(
    "html head meta title style body main header footer nav section article aside "
    "div span h1 h2 h3 h4 h5 h6 p ul ol li dl dt dd table caption thead tbody "
    "tfoot tr th td colgroup col figure figcaption img a strong em b i small "
    "mark br hr s sup sub time address blockquote code pre wbr abbr cite kbd "
    "samp u q".split()
)
_RESOURCE_ATTRS = frozenset(
    "src srcset href poster action formaction background ping data cite".split()
)
_CSS_RESOURCE = re.compile(r"@import\b|url\s*\(", re.I)
_GROUP_FIELDS = ("title", "body", "label")
_MAX_SPAN_STEPS = 4096


def _issue(code, detail, role="page"):
    return {"role": role, "code": code, "detail": detail}


def _result(errors, reviews, warnings, font_observation=None):
    state = "fail" if errors else "UNKNOWN" if reviews else "pass"
    status = ("fail" if errors else "semantic_review_required" if reviews else
              "static_pass_render_unobserved")
    result = {
        "status": status,
        "static_status": state,
        "hard_errors": errors[:80],
        "hard_error_count": len(errors),
        "review_required": reviews[:80],
        "review_required_count": len(reviews),
        "warnings": warnings,
        "basis": "shared_frozen_task_semantics_and_bounded_static_profile",
        "runtime_eligibility": "UNOBSERVED",
        "rendered": "UNOBSERVED",
        "browser": "UNOBSERVED",
        "device": "UNOBSERVED",
        "actual_visibility": "UNOBSERVED",
        "actual_contrast": "UNOBSERVED",
        "asset_files": "UNOBSERVED",
        "scope_original": "UNOBSERVED",
        "human_quality": "UNOBSERVED",
        "verified_delivery": False,
    }
    if font_observation is not None:
        result["font_observation"] = font_observation
    return result


def _object(value, keys, where):
    if type(value) is not dict or set(value) != set(keys):
        raise ContractError(f"{where}: exact fields required")
    return value


def _string_list(value, cap, where):
    if (type(value) is not list or len(value) > cap
            or any(type(x) is not str for x in value)
            or len(set(value)) != len(value)):
        raise ContractError(f"{where}: expected bounded unique string list")
    return value


def _media_role(value, known, where, with_id=False):
    keys = {"required", "optional", "max"} | ({"id"} if with_id else set())
    r = _object(value, keys, where)
    required = _string_list(r["required"], 1, where + ".required")
    optional = _string_list(r["optional"], 12, where + ".optional")
    if type(r["max"]) is not int or r["max"] not in (0, 1):
        raise ContractError(f"{where}: max must be zero or one")
    if set(required) & set(optional) or not set(required + optional) <= known:
        raise ContractError(f"{where}: ambiguous or unknown media")
    if len(required) > r["max"] or (r["max"] == 0 and optional):
        raise ContractError(f"{where}: inconsistent media limits")
    return r


def ordered_stream_requirements_eligible(brief: dict, requirements: dict | None,
                                         whole_hero_asset_id: str | None = None) -> bool:
    """Exact common mandatory roles of a validated explicit ordered brief."""
    if (brief["constraints"].get("evidence_purpose") != ORDERED_PURPOSE
            or requirements is None or whole_hero_asset_id is not None
            or requirements["copy"]["hero_fact_excerpt_ids"] or requirements["copy"]["optional_ui_labels"]
            or requirements["media"]["hero"] != {"required": [], "optional": [], "max": 0}):
        return False
    return requirements["media"]["evidence"] == [
        {"id": e["id"], "required": [e["asset_id"]], "optional": [], "max": 1}
        for e in brief["evidence"]
    ]


def _requirements(brief, requirements):
    req = _object(requirements, {"schema", "brief_id", "scope", "fixed_copy",
                                 "copy", "media"}, "requirements")
    if req["schema"] != "dmh.task-requirements.v1" or req["brief_id"] != brief["id"]:
        raise ContractError("requirements: schema or brief identity mismatch")
    pack = brief["constraints"].get("font_pack")
    scope = {**_FONT_SCOPE, "font_pack": pack} if pack is not None else _SCOPE
    if req["scope"] != scope or type(req["scope"]) is not dict:
        raise ContractError("requirements: unsupported common scope")
    if type(req["fixed_copy"]) is not dict or req["fixed_copy"] != brief["copy"]:
        raise ContractError("requirements: fixed copy differs from approved brief")
    copy = _object(req["copy"], set(_COPY_POLICY) | {"hero_fact_excerpt_ids",
                    "optional_ui_labels"}, "requirements.copy")
    if any(copy[key] != value for key, value in _COPY_POLICY.items()):
        raise ContractError("requirements.copy: unsupported shared copy policy")
    excerpt = _string_list(copy["hero_fact_excerpt_ids"], 1, "copy.hero_fact_excerpt_ids")
    if excerpt and (not brief["evidence"] or excerpt != [brief["evidence"][0]["id"]]):
        raise ContractError("requirements.copy: only first evidence excerpt may be permitted")
    labels = _string_list(copy["optional_ui_labels"], 32, "copy.optional_ui_labels")
    normalized = []
    for value in labels:
        if (not _normal(value) or len(value) > 120
                or any((ord(ch) < 32 and ch not in "\n\t")
                       or 127 <= ord(ch) <= 159 or 0xD800 <= ord(ch) <= 0xDFFF
                       for ch in value)):
            raise ContractError("requirements.copy: invalid neutral UI label")
        normalized.append(_normal(value))
    if len(set(normalized)) != len(normalized):
        raise ContractError("requirements.copy: duplicate normalized UI label")
    if ("hero_subject_label" in brief["copy"]
            and _normal(brief["copy"]["hero_subject_label"]) in normalized):
        raise ContractError("requirements.copy: hero subject label is a distinct role, not an optional UI label")
    media = _object(req["media"], {"hero", "evidence"}, "requirements.media")
    known = {a["id"] for a in brief["assets"]} if brief["constraints"]["allow_media"] else set()
    _media_role(media["hero"], known, "media.hero")
    evidence = media["evidence"]
    if type(evidence) is not list or len(evidence) != len(brief["evidence"]):
        raise ContractError("requirements.media: evidence roster mismatch")
    for item, role in zip(brief["evidence"], evidence):
        own = {item["asset_id"]} & known
        _media_role(role, own, "media.evidence", with_id=True)
        if role["id"] != item["id"]:
            raise ContractError("requirements.media: evidence role order mismatch")
    # The declared instructional purpose is an owner obligation shared by
    # both workflows, not a reason to enforce any renderer or CSS selector.
    if (brief["constraints"].get("evidence_purpose") == ORDERED_PURPOSE
            and not ordered_stream_requirements_eligible(brief, req)):
        raise ContractError("requirements: ordered instructions require exact mandatory stage image roles")
    return req


def _phrases(entry):
    return [_normal(entry[k]) for k in _GROUP_FIELDS if _normal(entry.get(k, ""))]


def _spans(text, phrase):
    """Exact normalized contiguous phrase, not arbitrary substring matching."""
    if not phrase:
        return []
    found, start = [], 0
    while True:
        i = text.find(phrase, start)
        if i < 0:
            return found
        j = i + len(phrase)
        left = i == 0 or not (text[i - 1].isalnum() and phrase[0].isalnum())
        right = j == len(text) or not (text[j].isalnum() and phrase[-1].isalnum())
        if left and right:
            found.append((i, j))
            if len(found) > 256:
                raise _ParseLimit("too many repeated text positions to resolve statically")
        start = i + 1


def _has_phrases(text, phrases):
    """Find non-overlapping exact spans, including the same phrase twice."""
    options = sorted((_spans(text, p) for p in phrases if p), key=len)
    if any(not option for option in options):
        return False
    attempts = 0

    def assign(i, used):
        nonlocal attempts
        if i == len(options):
            return True
        for left, right in options[i]:
            attempts += 1
            if attempts > _MAX_SPAN_STEPS:
                raise _ParseLimit("text association ambiguity exceeds bounds")
            if all(right <= a or left >= b for a, b in used):
                if assign(i + 1, used + [(left, right)]):
                    return True
        return False

    return assign(0, [])


def _group_text(roots):
    return _normal(" ".join(root.visible_text() for root in roots))


def _media_matches(roots, rule, pairs):
    all_images = _images(roots, visible_only=False)
    visible_images = _images(roots)
    actual = [pairs.get(image) for image in all_images]
    return (all_images == visible_images and None not in actual
            and len(actual) == len(set(actual)) and len(actual) <= rule["max"]
            and set(rule["required"]) <= set(actual)
            and set(actual) <= set(rule["required"] + rule["optional"]))


def _record_candidates(region, entry, all_entries, *, exclude_h1=False,
                       rule=None, pairs=None):
    """Independent coherent text/asset presenter, not a compiler selector."""
    title = _normal(entry["title"])
    phrases = _phrases(entry)
    other_titles = {
        _normal(item["title"]) for item in all_entries
        if _normal(item["title"]) != title
    } - set(phrases)
    candidates = {}

    def matches(roots, unit):
        own_titles = {n.order for root in roots for n in _match_units(root, title)}
        title_matches = len(own_titles) == 1
        if not title_matches and len(own_titles) == phrases.count(title):
            # A separately presented label/body can intentionally repeat the
            # title. Admit extra exact units only from one semantic title's
            # seed, not from the repeated text or a shared multi-title group.
            headings = [n for root in roots for n in _walk(root)
                        if not n.hidden and (n.tag == "dt" or (_heading_level(n) or 0) >= 3)
                        and n.visible_text() == title]
            title_matches = len(headings) == 1 and _inside(unit, headings[0])
        return (title_matches
                and _has_phrases(_group_text(roots), phrases)
                and not any(_match_units(root, other)
                            for root in roots for other in other_titles))

    for unit in _match_units(region, title):
        if exclude_h1 and any(
                _heading_level(node) == 1 and _inside(unit, node)
                for node in _walk(region)):
            continue
        by_unit = {}
        node = unit
        while node is not None and node is not region:
            if node.tag in _GROUPS and matches((node,), unit):
                roots = (node,)
                by_unit[_orders(roots)] = roots
            node = node.parent
        roots = _sibling_group(unit, region)
        if roots and matches(roots, unit):
            by_unit[_orders(roots)] = roots

        # The text copy can be in a nested wrapper, with its matching semantic
        # picture as sibling.  Resolve the smallest *complete* role presenter;
        # if no media-valid group exists, retain a minimal textual presenter
        # so the independent media check can report a real failure.
        # One distinct recognized title prevents widening across other records.
        if rule is not None:
            fitting = {key: group for key, group in by_unit.items()
                       if _media_matches(group, rule, pairs)}
            if fitting:
                # Optional but legitimately present media stays associated,
                # rather than being lost by choosing a smaller text-only div.
                amount = max(len(_images(group)) for group in fitting.values())
                by_unit = {key: group for key, group in fitting.items()
                           if len(_images(group)) == amount}
        for key, group in by_unit.items():
            if not any(other < key for other in by_unit):
                candidates[key] = group
    return sorted(candidates.items(), key=lambda pair: (min(pair[0]), len(pair[0])))


def _check_head_lead(region, level, heading, lead, role, errors, reviews):
    headings = [node for node in _walk(region)
                if not node.hidden and _heading_level(node) == level]
    if len(headings) != 1 or headings[0].visible_text() != _normal(heading):
        errors.append(_issue("required_heading", "required semantic heading differs or is not unique", role))
    required = [_normal(heading)]
    if _normal(lead):
        required.append(_normal(lead))
        if not _has_phrases(region.visible_text(), required):
            errors.append(_issue("required_lead", "supplied visible lead is missing", role))
    return required


def _check_media(roots, rule, pairs, role, errors):
    if not _media_matches(roots, rule, pairs):
        errors.append(_issue("media_role", "actual images do not match frozen media role", role))


def _without_verified_actions(node, excluded):
    # CTA text is already checked exactly in its own semantic slot, independent
    # of design/CSS.  Do not require whitespace separating adjacent inline
    # anchors in source: ordinary flex/block layout can provide that separation.
    if node.hidden or node.order in excluded:
        return ""
    parts = []
    for part in node.parts:
        if isinstance(part, str):
            parts.append(part)
        elif part.order in excluded:
            parts.append(" ")
        else:
            value = _without_verified_actions(part, excluded)
            if part.tag in _BLOCK or part.tag == "br":
                parts.extend((" ", value, " "))
            else:
                parts.append(value)
    return "".join(parts)


def _after_required(text, required):
    remainder = text
    for phrase in sorted((x for x in required if x), key=len, reverse=True):
        positions = _spans(remainder, phrase)
        if not positions:
            return None
        i, j = positions[0]
        remainder = remainder[:i] + " " * (j - i) + remainder[j:]
    return remainder


def _rest(text, required, neutral):
    """Return meaningful unmapped text.  No automatic factual inference."""
    remainder = _after_required(text, required)
    if remainder is None:
        return None
    for phrase in sorted((_normal(x) for x in neutral), key=len, reverse=True):
        for i, j in reversed(_spans(remainder, phrase)):
            remainder = remainder[:i] + " " * (j - i) + remainder[j:]
    return "".join(ch for ch in remainder if ch.isalnum())


def _hero_subject_unit(page, hero, brief, req, errors, reviews):
    """Find one exact separate, noninteractive label before the hero H1.

    No compiler markers. An inline part of a longer approved phrase is not
    an independent label. If a larger approved phrase spans distinct blocks,
    association is uncertain rather than grounds for counting or erasing it.
    """
    label = _normal(brief["copy"].get("hero_subject_label", ""))
    if not label:
        return None
    headings = [n for n in _walk(hero) if not n.hidden and _heading_level(n) == 1]
    if len(headings) != 1:
        return None  # the required heading gate diagnoses this
    heading = headings[0]
    locked = [v for key, v in brief["copy"].items() if key != "hero_subject_label"]
    locked += [a["label"] for a in brief["actions"]]
    locked += [v for entry in brief["evidence"] for v in _phrases(entry)]
    locked += req["copy"]["optional_ui_labels"]
    locked_units = [n for text in locked for n in _match_units(page.root, text)]
    def interactive_or_heading(n):
        return (n.tag in {"a", "button"}
                or (_inside(n, hero) and (n.tag == "article" or _heading_level(n) is not None))
                or bool(set((n.attrs.get("role") or "").lower().split()) & {"link", "button"})
                or any(key in n.attrs for key in ("href", "tabindex", "contenteditable")))

    candidates = []
    for node in _match_units(page.root, label):
        enclosing = [unit for unit in locked_units if unit is not node and _inside(node, unit)]
        inline = False
        for unit in enclosing:
            ancestor = node
            while ancestor is not unit and ancestor.tag not in _BLOCK and ancestor.tag != "br":
                ancestor = ancestor.parent
            if ancestor is unit:
                inline = True
                break
        if inline:
            continue  # part of a longer exact approved phrase, not a new label
        if enclosing:
            reviews.append(_issue("subject_label_association",
                                  "subject text within a larger multi-unit phrase needs role review"))
            continue
        allowed = (_inside(node, hero) and node is not hero and node.order < heading.order
                   and not _inside(heading, node)
                   and not any(interactive_or_heading(n) for n in _walk(node)))
        ancestor = node.parent
        # Inspect enclosing focus/editability even at or above the hero.
        # The old article/heading exclusion stays local to the hero role.
        while ancestor is not None and not interactive_or_heading(ancestor):
            ancestor = ancestor.parent
        if allowed and ancestor is None:
            candidates.append(node)
        else:
            errors.append(_issue("subject_label_role",
                                 "separate subject label is outside its approved pre-heading hero role"))
    if len(candidates) > 1:
        errors.append(_issue("subject_label_duplicate", "approved hero subject label appears more than once", "hero"))
        return None
    return candidates[0] if candidates else None


def _subject_remainder(text, required, neutral, label):
    """Additional subject-label text after locked role matching.

    A label contained in another complete expressly approved neutral phrase
    is not an independent duplicate. A collection of smaller neutral labels
    cannot silently erase a separate complete subject label.
    """
    remainder = _after_required(text, required)
    if remainder is None:
        return False  # the ordinary required/prose gate diagnoses uncertainty
    spans = _spans(remainder, label)
    if not spans:
        return False
    allowed = [span for phrase in neutral for span in _spans(remainder, _normal(phrase))
               if _normal(phrase) != label]
    return any(not any(l <= a and b <= r for l, r in allowed) for a, b in spans)


def _profile(page, ids, allowed_pairs, errors, font_node=None, font_observation=None):
    """Explicitly limited shared static profile, not render approval."""
    for node in page.nodes:
        if node.tag not in _TAGS:
            errors.append(_issue("unsupported_element", f"unsupported static element: {node.tag}"))
        for key in node.attrs:
            if key.startswith("on"):
                errors.append(_issue("unsupported_behavior", "event attributes are outside static profile"))
            if key in _RESOURCE_ATTRS and not (
                    (node.tag == "img" and key == "src")
                    or (node.tag == "a" and key == "href")):
                errors.append(_issue("unsupported_resource", "unsupported resource attribute"))
        if node.tag == "meta" and "http-equiv" in node.attrs:
            errors.append(_issue("unsupported_behavior", "meta HTTP directives are outside static profile"))
        if node.tag == "img" and (node.attrs.get("src"), node.attrs.get("alt")) not in allowed_pairs:
            errors.append(_issue("asset_reference", "image source/alternative text is not allowed"))
        if node.tag == "a":
            href = node.attrs.get("href") or ""
            if (not href.startswith("#") or len(href) == 1
                    or len(ids.get(href[1:], ())) != 1):
                errors.append(_issue("local_link", "expected a unique owned local target"))
        style = node.attrs.get("style") or ""
        if node.tag == "style":
            style += "".join(x for x in node.parts if isinstance(x, str))
        if style and node is not font_node:
            style = re.sub(r"/\*.*?\*/", "", style, flags=re.S)
            if font_observation is not None:
                _font_extra_style(style, errors)
            if _CSS_RESOURCE.search(style):
                errors.append(_issue("unsupported_style_resource",
                                     "first common profile uses semantic local img, not CSS resource URLs"))


def _assess(brief, req, page, errors, reviews, warnings, font_node=None, font_observation=None):
    if page.duplicate_attributes:
        errors.append(_issue("duplicate_attribute", "duplicate markup attribute"))
    ids = {}
    for node in page.nodes:
        if "id" in node.attrs:
            ids.setdefault(node.attrs["id"], []).append(node)
    if any(len(nodes) != 1 for nodes in ids.values()):
        errors.append(_issue("duplicate_id", "document IDs must be unique"))
    h, a = ids.get("dmh-hero", []), ids.get("dmh-adjacent", [])
    if len(h) != 1 or len(a) != 1:
        errors.append(_issue("region_scope", "required local anchors missing or duplicated"))
        return
    hero, adjacent = h[0], a[0]
    if (hero.hidden or adjacent.hidden or hero.order >= adjacent.order
            or _inside(adjacent, hero) or _inside(hero, adjacent)):
        errors.append(_issue("region_scope", "required regions not distinct and ordered"))
        return

    roles = req["media"]
    allowed_ids = set(roles["hero"]["required"] + roles["hero"]["optional"])
    for rule in roles["evidence"]:
        allowed_ids.update(rule["required"] + rule["optional"])
    pairs = {
        (asset["path"], asset["alt"]): asset["id"] for asset in brief["assets"]
        if asset["id"] in allowed_ids
    }
    _profile(page, ids, pairs, errors, font_node, font_observation)
    if errors:
        return  # unsupported-profile/source result; no semantic score inferred

    copy = req["fixed_copy"]
    hero_text = _check_head_lead(hero, 1, copy["headline"], copy["lead"], "hero", errors, reviews)
    adjacent_text = _check_head_lead(adjacent, 2, copy["adjacent_heading"],
                                    copy["adjacent_lead"], "adjacent", errors, reviews)

    expected_actions = [(_normal(action["label"]), action["href"])
                        for action in brief["actions"]]
    actual_action_nodes = [n for n in page.nodes
                           if n.tag == "a" and not n.hidden and _inside(n, hero)]
    actual_actions = [(n.visible_text(), n.attrs.get("href")) for n in actual_action_nodes]
    actions_verified = actual_actions == expected_actions and not any(
        node.tag == "a" and (node.hidden or not _inside(node, hero))
        for node in page.nodes)
    if not actions_verified:
        errors.append(_issue("action_roster", "declared actions must appear once in supplied hero order", "hero"))
    # Skip exactly the verified anchor subtrees once in prose coverage; the
    # exact roster/target/label contract above remains a hard requirement.
    excluded_actions = {node.order for node in actual_action_nodes} if actions_verified else set()
    if not actions_verified:
        hero_text.extend(label for label, _ in expected_actions)
    _check_media((hero,), roles["hero"], pairs, "hero", errors)

    entries = brief["evidence"]
    chosen_nodes = set()
    last = -1
    all_candidates = set()
    uncertain = False
    for item, rule in zip(entries, roles["evidence"]):
        candidates = _record_candidates(adjacent, item, entries, rule=rule, pairs=pairs)
        all_candidates.update(key for key, _ in candidates)
        eligible = [(key, roots) for key, roots in candidates
                    if not chosen_nodes.intersection(key) and min(key) > last]
        if not eligible:
            if candidates:
                errors.append(_issue("evidence_order", "duplicate or out-of-order record", item["id"]))
            elif not _has_phrases(adjacent.visible_text(), _phrases(item)):
                errors.append(_issue("evidence_text", "declared record copy missing", item["id"]))
            else:
                uncertain = True
                reviews.append(_issue("evidence_association",
                                      "record text is present but independent semantic grouping is unresolved",
                                      item["id"]))
        else:
            key, roots = eligible[0]
            # Multiple distinct matching groups not explained by another
            # record are diagnosed below; overlapping ambiguous groups need
            # review rather than claiming one interpretation of author intent.
            if any(key != other and key.intersection(other)
                   for other, _ in eligible):
                uncertain = True
                reviews.append(_issue("evidence_association",
                                      "competing overlapping structural groups", item["id"]))
            chosen_nodes.update(key)
            last = max(key)
            _check_media(roots, rule, pairs, item["id"], errors)
        adjacent_text.extend(_phrases(item))

    if not uncertain:
        if any(not chosen_nodes.intersection(key) for key in all_candidates):
            errors.append(_issue("duplicate_evidence", "extra presenter for supplied record", "adjacent"))
        for node in _walk(adjacent, False):
            if (node.tag == "article" and not node.hidden and node.visible_text()
                    and not chosen_nodes.intersection(_orders((node,)))):
                errors.append(_issue("unexpected_article", "unassociated extra evidence article", "adjacent"))
            if node.tag == "img" and node.order not in chosen_nodes:
                errors.append(_issue("unassociated_image", "unassociated adjacent image", "adjacent"))

    if req["copy"]["hero_fact_excerpt_ids"]:
        first = entries[0]
        candidates = _record_candidates(hero, first, entries, exclude_h1=True)
        if len(candidates) == 1:
            hero_text.extend(_phrases(first))
        elif len(candidates) > 1:
            reviews.append(_issue("excerpt_association", "multiple possible permitted excerpts", "hero"))

    subject = _normal(copy.get("hero_subject_label", ""))
    label_unit = _hero_subject_unit(page, hero, brief, req, errors, reviews) if subject else None
    if label_unit is not None:
        # Remove only the verified node, separately from the verified actions.
        # It cannot substitute for a required heading/lead.
        excluded_actions.add(label_unit.order)
    for role, region, values in (("hero", hero, hero_text),
                                 ("adjacent", adjacent, adjacent_text)):
        visible_copy = (_normal(_without_verified_actions(region, excluded_actions))
                        if role == "hero" else region.visible_text())
        if subject and _subject_remainder(visible_copy, values,
                                          req["copy"]["optional_ui_labels"], subject):
            errors.append(_issue("subject_label_role", "subject label is duplicated or outside its approved hero label role", role))
        remainder = _rest(visible_copy, values, req["copy"]["optional_ui_labels"])
        if remainder is None or remainder:
            reviews.append(_issue("unmapped_copy",
                "visible copy needs independent factual association/review; not silently accepted", role))
    outside = [
        part for node in (page.root, *page.nodes) if not node.hidden
        and not _inside(node, hero) and not _inside(node, adjacent)
        for part in node.parts if isinstance(part, str) and _normal(part)
    ]
    if outside:
        reviews.append(_issue("outside_region_copy", "visible copy outside the two required regions"))
    if any(node.tag == "img" and not _inside(node, hero) and not _inside(node, adjacent)
           for node in page.nodes):
        errors.append(_issue("unassociated_image", "image outside the two declared roles"))
    if not brief["evidence"] and any(node.tag == "article" for node in _walk(adjacent)):
        reviews.append(_issue("extra_evidence", "no evidence roster supplied; extra article needs review"))


def semantic_check(brief, html, requirements):
    """Static-only task semantics; no recipe, canonical output or role markers."""
    errors, reviews, warnings = [], [], [
        _issue("static_only", "no actual rendering, security certification, original-byte proof or human quality evaluation")
    ]
    font_observation = None
    try:
        brief = validate_brief(brief)
        font_observation = _font_observation(brief)
        req = _requirements(brief, requirements)
    except (ContractError, TypeError) as exc:
        errors.append(_issue("task_requirements", str(exc), "input"))
        return _result(errors, reviews, warnings, font_observation)
    if type(html) is not str:
        errors.append(_issue("html_type", "expected one text HTML artifact"))
        return _result(errors, reviews, warnings, font_observation)
    try:
        if not html or len(html.encode("utf-8")) > _MAX_HTML:
            errors.append(_issue("html_size", "empty or oversized HTML artifact"))
            return _result(errors, reviews, warnings, font_observation)
    except UnicodeError:
        errors.append(_issue("html_encoding", "invalid Unicode HTML"))
        return _result(errors, reviews, warnings, font_observation)
    page = _Page()
    try:
        page.feed(html)
        page.close()
    except (ValueError, RecursionError, AssertionError):
        errors.append(_issue("html_parse", "HTML parsing failed or exceeded bounds"))
        return _result(errors, reviews, warnings, font_observation)
    font_node = _font_profile(page, html, font_observation, errors)
    if font_observation is not None:
        warnings.append(_issue("font_declarations_only",
            "font declarations and literal markup scalars only; CSS generated text, files, font load and glyph selection are not observed"))
    try:
        _assess(brief, req, page, errors, reviews, warnings, font_node, font_observation)
    except (_ParseLimit, RecursionError):
        reviews.append(_issue("association_unobserved", "bounded static association incomplete"))
    return _result(errors, reviews, warnings, font_observation)

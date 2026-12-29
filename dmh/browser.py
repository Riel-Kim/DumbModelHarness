"""Optional local browser observations for an exact, generated static DMH page.

No browser is installed/launched on import. The opt-in backend uses the ordinary
user-installed Playwright Chromium with its sandbox enabled; no executable,
network, policy or environment fallback. Source-only and partial observations
are never presented as a verified delivery or aesthetic/accessibility judgment.
"""
from __future__ import annotations

from hashlib import sha256
import math
from pathlib import Path
from typing import Any

_PROFILES = (
    ("desktop", 1363, 936, "no-preference"),
    ("narrow", 390, 844, "no-preference"),
    ("narrow-reduced", 390, 844, "reduce"),
)
# A fixed observation of our canonical static DOM, not recipe-supplied script.
# Text ranges approximate line boxes, not optical glyph ink.
_OBSERVE = r"""() => {
  const root = document.querySelector('[data-dmh-root]');
  const box = r => ({x:r.x,y:r.y,w:r.width,h:r.height});
  const css = e => getComputedStyle(e);
  const bounds = e => box(e.getBoundingClientRect());
  const key = e => {
    const owner=e.closest('[data-evidence-id],[data-action-id]');
    return [e.getAttribute('data-role') || e.tagName.toLowerCase(),
      owner?.getAttribute('data-evidence-id') || owner?.getAttribute('data-action-id') ||
      e.getAttribute('data-asset-id') || ''].join(':');
  };
  const clipping = (e,r) => {
    for (let a=e; a && a!==document.body && a!==document.documentElement; a=a.parentElement) {
      const s=css(a), b=a.getBoundingClientRect();
      const x=b.x+a.clientLeft, y=b.y+a.clientTop;
      if (['hidden','clip','scroll','auto'].includes(s.overflowX) &&
          (r.x<x-2 || r.x+r.w>x+a.clientWidth+2)) return true;
      if (['hidden','clip','scroll','auto'].includes(s.overflowY) &&
          (r.y<y-2 || r.y+r.h>y+a.clientHeight+2)) return true;
    }
    return false;
  };
  const visible = e => {
    for (let a=e; a; a=a.parentElement) {
      const s=css(a);
      if (s.display==='none' || s.visibility==='hidden' ||
          s.visibility==='collapse' || Number(s.opacity)<0.01 ||
          a.getAttribute('aria-hidden')==='true' || a.inert) return false;
    }
    const r=bounds(e); return r.w>0 && r.h>0;
  };
  const lines = e => {
    const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT), out=[];
    for (let n=w.nextNode();n;n=w.nextNode()) {
      if (!n.textContent.trim()) continue;
      const range=document.createRange(); range.selectNodeContents(n);
      for (const r of range.getClientRects()) if(r.width>0&&r.height>0) out.push(box(r));
    }
    return out;
  };
  const color = s => {
    const match=s.match(/^rgba?\(\s*(\d+(?:\.\d+)?)[,\s]+(\d+(?:\.\d+)?)[,\s]+(\d+(?:\.\d+)?)(?:[,\s\/]+(\d+(?:\.\d+)?))?\s*\)$/);
    if(!match) return null;
    return [Number(match[1]),Number(match[2]),Number(match[3]),match[4]===undefined?1:Number(match[4])];
  };
  const over = (a,b) => {
    const alpha=a[3]+b[3]*(1-a[3]);
    return alpha===0?[0,0,0,0]:[
      (a[0]*a[3]+b[0]*b[3]*(1-a[3]))/alpha,
      (a[1]*a[3]+b[1]*b[3]*(1-a[3]))/alpha,
      (a[2]*a[3]+b[2]*b[3]*(1-a[3]))/alpha,alpha];
  };
  const lum=c=>c.slice(0,3).map(v=>{const t=v/255;return t<=0.04045?t/12.92:((t+.055)/1.055)**2.4;})
    .reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
  const solidContrast=e=>{
    const s=css(e), fg=color(s.color);
    const size=parseFloat(s.fontSize), weight=parseInt(s.fontWeight,10);
    const threshold=size>=24||(size>=18.6667&&weight>=700)?3:4.5;
    if(!fg||fg[3]!==1) return {ratio:null,threshold,reason:'foreground-not-opaque'};
    // Only certify a simple computed solid backing. Never infer image/pixel contrast.
    let back=[0,0,0,0];
    for(let a=e;a;a=a.parentElement){
      const c=css(a);
      if(Number(c.opacity)!==1 || c.mixBlendMode!=='normal' ||
          c.filter!=='none' || (c.backdropFilter&&c.backdropFilter!=='none'))
        return {ratio:null,threshold,reason:'composite-not-established'};
      if(back[3]<1) {
        if(c.backgroundImage!=='none') return {ratio:null,threshold,reason:'image-or-gradient-backing'};
        const bg=color(c.backgroundColor);
        if(!bg) return {ratio:null,threshold,reason:'background-not-established'};
        back=over(back,bg);
      }
    }
    if(back[3]<0.999999)return {ratio:null,threshold,reason:'opaque-backing-not-established'};
    const a=lum(fg), b=lum(back);
    return {ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),threshold,
      foreground:fg,background:back,method:'computed-solid-backing'};
  };
  if (!root) return {root_present:false};
  const selector='[data-role="subject-label"],[data-role="headline"],[data-role="lead"],[data-role="adjacent-heading"],' +
    '[data-role="adjacent-lead"],[data-role="action"],[data-role="image"],' +
    '[data-role="evidence-title"],[data-role="evidence-body"],[data-role="evidence-label"],' +
    '[data-role="fact-excerpt"] h2,[data-role="fact-excerpt"] h3,' +
    '[data-role="fact-title"],[data-role="fact-excerpt"] p';
  const elements=Array.from(root.querySelectorAll(selector));
  const roles=elements.map((e,i)=>{
    const r=bounds(e), s=css(e), image=e.tagName==='IMG', action=e.matches('[data-role="action"]');
    const lineBoxes=image?[]:lines(e), shapes=image||action?[r]:lineBoxes;
    return {key:key(e),seq:i,role:e.getAttribute('data-role')||e.tagName.toLowerCase(),
      rect:r,visible:visible(e),line_boxes:lineBoxes,shapes,
      clipped:[...shapes,...lineBoxes].some(b=>clipping(e,b)),
      horizontal_outside:[...shapes,...lineBoxes].some(b=>b.x < -2 || b.x+b.w > document.documentElement.clientWidth+2),
      contrast:image?null:solidContrast(e),font_family:image?null:s.fontFamily,
      font_size:image?null:parseFloat(s.fontSize),
      asset_id:image?e.getAttribute('data-asset-id'):null,
      loaded:image?e.complete&&e.naturalWidth>0&&e.naturalHeight>0:null,
      natural_width:image?e.naturalWidth:null,natural_height:image?e.naturalHeight:null,
      actual_href:action?e.getAttribute('href'):null,
      ...(e.matches('[data-role="subject-label"]')?{
        text:e.textContent,tag:e.tagName.toLowerCase(),
        in_hero_claim:!!e.closest('#dmh-hero .dmh-claim'),
        font_weight:s.fontWeight,font_style:s.fontStyle}: {})};
  });
  const overlap=[];
  for(let i=0;i<roles.length;i++) for(let j=i+1;j<roles.length;j++){
    if(elements[i].contains(elements[j])||elements[j].contains(elements[i])) continue;
    const hit=roles[i].shapes.some(a=>roles[j].shapes.some(b=>{
      const w=Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x);
      const h=Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y);
      return w>2&&h>2&&w*h>16;
    }));
    if(hit) overlap.push([roles[i].key,roles[j].key]);
  }
  return {root_present:true,root_count:document.querySelectorAll('[data-dmh-root]').length,
    root_rect:bounds(root), h1_count:root.querySelectorAll('h1').length,
    h2_count:root.querySelectorAll('h2').length,
    adjacent_heading_count:root.querySelectorAll('#dmh-adjacent h2[data-role="adjacent-heading"]').length,
    inner_width:innerWidth,inner_height:innerHeight,client_width:document.documentElement.clientWidth,
    client_height:document.documentElement.clientHeight,scroll_width:document.documentElement.scrollWidth,
    scroll_height:document.documentElement.scrollHeight,scroll_y:scrollY,
    font_status:document.fonts?.status||null,
    font_identity:'computed-family-stack-only',
    reduced_motion:matchMedia('(prefers-reduced-motion: reduce)').matches,
    action_ids:Array.from(root.querySelectorAll('[data-action-id]'),e=>e.dataset.actionId),
    evidence_ids:Array.from(root.querySelectorAll('[data-role="evidence"]'),e=>e.dataset.evidenceId),
    roles,overlap};
}"""
_HIT = r"""e => {
  const r=e.getBoundingClientRect(), x=r.x+r.width/2,y=r.y+r.height/2;
  const hit=(x>=0&&x<innerWidth&&y>=0&&y<innerHeight)?document.elementFromPoint(x,y):null;
  return {reachable:!!hit&&(hit===e||e.contains(hit)),x,y,w:r.width,h:r.height};
}"""
_ANCHOR = r"""href => {
  const target=document.getElementById(href.slice(1));
  const heading=target?.querySelector('h1,h2');
  const rect=heading?.getBoundingClientRect();
  if(!rect) return {hash:location.hash,visible:false,unoccluded:false};
  const x=Math.max(0,(Math.max(0,rect.left)+Math.min(innerWidth,rect.right))/2);
  const y=Math.max(0,(Math.max(0,rect.top)+Math.min(innerHeight,rect.bottom))/2);
  const visible=rect.bottom>0&&rect.top<innerHeight&&rect.right>0&&rect.left<innerWidth;
  const hit=visible?document.elementFromPoint(x,y):null;
  return {hash:location.hash,visible,unoccluded:!!hit&&(hit===heading||heading.contains(hit)),
    rect:{x:rect.x,y:rect.y,w:rect.width,h:rect.height},scroll_y:scrollY};
}"""
_FOCUS = r"""() => {
  const e=document.activeElement,s=e?getComputedStyle(e):null;
  const r=e?.getBoundingClientRect();
  const focused=e?.matches(':focus-visible')||false;
  const decorated=!!s&&((s.outlineStyle!=='none'&&s.outlineStyle!=='hidden'&&
    parseFloat(s.outlineWidth)>0&&s.outlineColor!=='rgba(0, 0, 0, 0)')||s.boxShadow!=='none');
  const hit=r&&r.right>0&&r.left<innerWidth&&r.bottom>0&&r.top<innerHeight?
    document.elementFromPoint((Math.max(0,r.left)+Math.min(innerWidth,r.right))/2,
      (Math.max(0,r.top)+Math.min(innerHeight,r.bottom))/2):null;
  return {id:e?.getAttribute('data-action-id')||null,focus_visible:focused,
    indicator_style:decorated,unoccluded:!!hit&&(hit===e||e.contains(hit))};
}"""


def _issue(code: str, detail: str, role: str = "page") -> dict[str, str]:
    return {"code": code, "role": role, "detail": detail}


def _empty(backend: str) -> dict[str, Any]:
    return {
        "status": "UNOBSERVED", "rendered": "UNOBSERVED",
        "visual_quality": "UNOBSERVED", "accessibility_certification": "UNOBSERVED",
        "verified_delivery": False,
        "capability": {"backend": backend, "imported": False, "launched": False,
                       "observed": False},
        "errors": [], "warnings": [], "unknowns": [], "observations": [],
    }


def _prepare(page: str | Path, brief: dict, recipe: dict) -> tuple[Path, dict, dict, set[str], str]:
    """Only exact canonical HTML and explicitly listed local raster paths."""
    from .contract import RASTER_EXTENSIONS, validate_brief, validate_recipe
    from .compiler import compile_page
    from .checks import static_check

    b = validate_brief(brief)
    r = validate_recipe(recipe, b)
    expected = compile_page(b, r)
    exact = expected.encode("utf-8")
    p = Path(page).resolve(strict=True)
    if not p.is_file() or p.stat().st_size != len(exact) or p.read_bytes() != exact:
        raise ValueError("page is not the exact generated artifact")
    checked = static_check(b, r, expected)
    if checked.get("static_status") != "pass":
        raise ValueError("static acceptance did not pass")
    root = p.parent.resolve(strict=True)
    allowed = {p.as_uri()}
    needed = set(_expected_images(b, r))
    for a in b["assets"]:
        if a["id"] not in needed:
            continue
        path = root / a["path"]
        actual = path.resolve(strict=True)
        if (not actual.is_relative_to(root) or not actual.is_file()
                or path.suffix.lower() not in RASTER_EXTENSIONS):
            raise ValueError("asset is not a declared local raster in the artifact pack")
        allowed.add(path.as_uri())
        allowed.add(actual.as_uri())
    # CLI independently checks raster bytes/dimensions and copy identities;
    # this guard rechecks paths and canonical source, not a second asset parser.
    return p, b, r, allowed, sha256(exact).hexdigest()


def _expected_image_roles(brief: dict, recipe: dict) -> list[tuple[str, str]]:
    """The compiled hero asset and ordered evidence owner/asset pairs."""
    roles = []
    if recipe["hero"]["variant"] == "image":
        media = recipe["hero"]["media_id"]
        roles.append(("image:" + media, media))
    adjacent = recipe["adjacent"]
    if adjacent["variant"] in ("image", "mixed"):
        items = {item["id"]: item for item in brief["evidence"]}
        selected = (adjacent["image_evidence_ids"] if adjacent["variant"] == "mixed"
                    else adjacent["evidence_ids"])
        roles.extend(("image:" + key, items[key]["asset_id"]) for key in selected)
    return roles


def _expected_images(brief: dict, recipe: dict) -> list[str]:
    return [media for _, media in _expected_image_roles(brief, recipe)]


def _load_playwright():
    from playwright.sync_api import sync_playwright
    return sync_playwright


def _profile(page, url: str, name: str, w: int, h: int, motion: str,
             actions: list[dict]) -> dict:
    """Observe an owned static document; use normal local link/keyboard actions."""
    def open_page():
        page.goto(url, wait_until="load", timeout=8000)
        page.wait_for_function("!document.fonts || document.fonts.status === 'loaded'", timeout=4000)

    def snapshot():
        data = page.evaluate(_OBSERVE)
        data["screenshot_sha256"] = sha256(page.screenshot(
            animations="disabled", timeout=6000)).hexdigest()
        return data

    open_page()
    out = {"profile": name, "viewport_requested": {"width": w, "height": h},
           "motion_requested": motion, "initial": snapshot(), "actions": [],
           "focus": [], "adjacent": None}
    # A next section must be actually inspectable even when no CTA is supplied.
    try:
        page.locator('[data-role="adjacent-heading"]').scroll_into_view_if_needed(timeout=4000)
        out["adjacent"] = snapshot()
    except Exception as exc:
        out["adjacent_unobserved_reason"] = type(exc).__name__
    for action in actions:
        record = {"id": action["id"], "href": action["href"], "observed": False}
        try:
            open_page()
            link = page.locator(f'[data-action-id="{action["id"]}"]')
            record["count"] = link.count()
            if record["count"] != 1:
                out["actions"].append(record)
                continue
            link.scroll_into_view_if_needed(timeout=4000)
            record["hit"] = link.evaluate(_HIT)
            if not record["hit"]["reachable"]:
                out["actions"].append(record)
                continue
            # Exact accepted hrefs are local anchors; no other click is issued.
            if link.get_attribute("href") != action["href"]:
                record["href_mismatch"] = True
                out["actions"].append(record)
                continue
            link.click(timeout=4000)
            try:
                page.wait_for_function(r"""href => {
                  const t=document.getElementById(href.slice(1)), h=t?.querySelector('h1,h2');
                  const r=h?.getBoundingClientRect();
                  return location.hash===href&&!!r&&r.bottom>0&&r.top<innerHeight;
                }""", arg=action["href"], timeout=4000)
            except Exception as exc:
                record["settling_unconfirmed"] = type(exc).__name__
            record["target"] = page.evaluate(_ANCHOR, action["href"])
            record["observed"] = True
        except Exception as exc:  # optional observation failure, not a fake success
            record["unobserved_reason"] = type(exc).__name__
        out["actions"].append(record)
    if actions:
        try:
            open_page()
            for _ in actions:
                page.keyboard.press("Tab")
                out["focus"].append(page.evaluate(_FOCUS))
        except Exception as exc:
            out["focus_unobserved_reason"] = type(exc).__name__
    return out


def _positive_pixel(value) -> bool:
    # The observed DOM viewport, client and scroll widths are integer
    # CSS pixels. Zero is not a live document/viewport measurement.
    return type(value) is int and value > 0 and _finite(value)


def _finite(value) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _observed_count(value) -> bool:
    return type(value) is int and value >= 0 and _finite(value)


def _rectangles(value):
    """Keep measured rectangles without treating malformed rows as empty."""
    if type(value) is not list:
        return False, []
    valid = []
    for box in value:
        if (type(box) is dict
                and all(_finite(box.get(k)) for k in ("x", "y", "w", "h"))
                and box["w"] >= 0 and box["h"] >= 0
                and _finite(box["x"] + box["w"]) and _finite(box["y"] + box["h"])):
            valid.append(box)
    return len(valid) == len(value), valid


def _positive_rectangles(rectangles):
    return [b for b in rectangles if b["w"] > 0 and b["h"] > 0]


def _assess_subject_label(roles: list[dict], brief: dict, recipe: dict,
                          state: str, errors: list, unknowns: list) -> None:
    """Check only the explicitly owned optional role; never infer subject copy."""
    desired = (brief["copy"].get("hero_subject_label") if
               recipe["hero"].get("knobs", {}).get("subject_label") == "show"
               else None)
    found = [(index, role) for index, role in enumerate(roles)
             if role.get("role") == "subject-label" or role["key"].startswith("subject-label:")]
    key = "subject-label:"
    if desired is None:
        if found:
            errors.append(_issue("unexpected_subject_label", state, key))
        return
    if len(found) != 1 or found[0][1]["key"] != key:
        errors.append(_issue("required_role_count", f"{state}: {key}", key))
        return
    index, role = found[0]
    head = next(((i, r) for i, r in enumerate(roles) if r["key"] == "headline:"), None)
    # Existing required role/visibility, clipping, contrast and overlap checks
    # still run below. Order here also checks actual visual line positions.
    if head is not None:
        head_index, headline = head
        lhs_ok, lhs = _rectangles(role.get("line_boxes"))
        rhs_ok, rhs = _rectangles(headline.get("line_boxes"))
        lhs, rhs = _positive_rectangles(lhs), _positive_rectangles(rhs)
        if index >= head_index or (lhs_ok and rhs_ok and lhs and rhs and
                max(b["y"] + b["h"] for b in lhs) > min(b["y"] for b in rhs) + 2):
            errors.append(_issue("subject_label_order", state, key))
    text, tag, claim = (role.get(k) for k in ("text", "tag", "in_hero_claim"))
    text_ok, tag_ok = type(text) is str, type(tag) is str
    if not text_ok or not tag_ok or type(claim) is not bool:
        unknowns.append(_issue("subject_label_binding_unobserved", state, key))
    if ((text_ok and text != desired) or (tag_ok and tag != "p") or claim is False):
        errors.append(_issue("subject_label_binding_mismatch", state, key))
    pack = brief.get("constraints", {}).get("font_pack")
    if pack is not None:
        from .font_css import font_aliases
        body_alias, _ = font_aliases(pack)
        family, weight, style = (role.get(k) for k in
                                 ("font_family", "font_weight", "font_style"))
        if not all(isinstance(v, str) and v for v in (family, weight, style)):
            unknowns.append(_issue("subject_label_font_unobserved", state, key))
        elif (family.split(",", 1)[0].strip().strip('"\'') != body_alias
              or weight != "700" or style != "normal"):
            # Computed declaration evidence only, not selected glyph/face bytes.
            errors.append(_issue("subject_label_computed_font_mismatch", state, key))


def _assess_profile(view: dict, brief: dict, recipe: dict) -> tuple[list, list, list]:
    """Pure classification of observations; tests here may use labelled simulants."""
    errors, warnings, unknowns = [], [], []
    actions = recipe["hero"]["action_ids"]
    evidence = recipe["adjacent"]["evidence_ids"]
    assets = {a["id"]: a for a in brief["assets"]}
    for state in ("initial", "adjacent"):
        obs = view.get(state)
        label = f'{view["profile"]}/{state}'
        if not obs:
            unknowns.append(_issue("state_unobserved", label))
            continue
        present, count = obs.get("root_present"), obs.get("root_count")
        # Native observation of an absent root has no remaining document
        # measurements; a malformed presence/count is not the same result.
        if present is False:
            errors.append(_issue("root_count", label))
            continue
        if type(present) is not bool or not _observed_count(count):
            unknowns.append(_issue("root_count_unobserved", label))
        if _observed_count(count) and count != 1:
            errors.append(_issue("root_count", label))
            continue
        if present is not True:
            continue
        headings = (obs.get("h1_count"), obs.get("adjacent_heading_count"))
        if any(not _observed_count(n) for n in headings):
            unknowns.append(_issue("primary_heading_count_unobserved", label))
        if any(_observed_count(n) and n != 1 for n in headings):
            errors.append(_issue("primary_heading_count", label))
        if obs.get("action_ids") != actions or obs.get("evidence_ids") != evidence:
            errors.append(_issue("rendered_roster_mismatch", label))
        iw, ih = obs.get("inner_width"), obs.get("inner_height")
        cw, sw = obs.get("client_width"), obs.get("scroll_width")
        viewport_ok = (_positive_pixel(iw) and _positive_pixel(ih)
                       and iw == view["viewport_requested"]["width"]
                       and ih == view["viewport_requested"]["height"])
        if not viewport_ok:
            unknowns.append(_issue("viewport_mismatch", label))
        client_ok = _positive_pixel(cw) and _positive_pixel(iw) and cw <= iw
        widths_ok = _positive_pixel(cw) and _positive_pixel(sw)
        if not client_ok or not widths_ok or sw < cw:
            unknowns.append(_issue("document_width_unobserved", label))
        if widths_ok and sw > cw + 1:
            errors.append(_issue("horizontal_document_overflow", f"{label}: {sw} > {cw}"))
        if obs.get("reduced_motion") is not (view["motion_requested"] == "reduce"):
            unknowns.append(_issue("motion_preference_unconfirmed", label))
        if obs.get("font_status") != "loaded":
            unknowns.append(_issue("font_readiness_unobserved", label))
        roles = obs.get("roles", [])
        keys = [role["key"] for role in roles]
        _assess_subject_label(roles, brief, recipe, label, errors, unknowns)
        required_keys = ["headline:", "adjacent-heading:"]
        for label_key in ("lead", "adjacent_lead"):
            if brief["copy"][label_key].strip():
                required_keys.append(label_key.replace("_", "-") + ":")
        for item in brief["evidence"]:
            required_keys.extend(("evidence-title:" + item["id"], "evidence-body:" + item["id"]))
            if item["label"].strip():
                required_keys.append("evidence-label:" + item["id"])
        for action_id in actions:
            required_keys.append("action:" + action_id)
        if recipe["hero"]["variant"] == "facts":
            required_keys.extend(("fact-title:", "fact-body:"))
            if brief["evidence"][0]["label"].strip():
                required_keys.append("fact-label:")
        for required in required_keys:
            if keys.count(required) != 1:
                errors.append(_issue("required_role_count", f"{label}: {required}", required))
        for role in roles:
            name = f'{label}:{role["key"]}'
            visible, clipped, outside = (role.get(k) for k in
                                           ("visible", "clipped", "horizontal_outside"))
            shapes_ok, shapes = _rectangles(role.get("shapes"))
            text_role = role["asset_id"] is None
            lines_ok, lines = (_rectangles(role.get("line_boxes"))
                               if text_role else (True, []))
            positive_shapes = _positive_rectangles(shapes)
            positive_lines = _positive_rectangles(lines)
            # Native text-line observations omit zero-area rectangles.
            # A mixed list is incomplete, not equivalent to a healthy
            # positive-only list. A measured empty/all-zero role still fails.
            mixed = (0 < len(positive_shapes) < len(shapes)
                     or 0 < len(positive_lines) < len(lines))
            if (not shapes_ok or not lines_ok or mixed
                    or any(type(v) is not bool for v in (visible, clipped, outside))):
                unknowns.append(_issue("role_geometry_unobserved", name, role["key"]))
            if (visible is False or (shapes_ok and not positive_shapes)
                    or (text_role and lines_ok and not positive_lines)):
                errors.append(_issue("required_role_not_visible", name, role["key"]))
            # Same horizontal predicate/tolerance as _OBSERVE on valid
            # positive-area boxes. Retain a directly measured negative in
            # an incomplete list; a zero-area phantom in a mixed list is
            # not independent overflow evidence. The explicit observed flag
            # is checked separately.
            measured_outside = client_ok and any(
                b["x"] < -2 or b["x"] + b["w"] > cw + 2
                for b in positive_shapes + positive_lines)
            if client_ok and ((measured_outside and outside is False)
                    or (shapes_ok and lines_ok and not mixed and positive_shapes
                        and (not text_role or positive_lines)
                        and not measured_outside and outside is True)):
                unknowns.append(_issue("role_horizontal_measurement_conflict", name, role["key"]))
            if clipped is True or outside is True or measured_outside:
                errors.append(_issue("role_clipping_or_overflow", name, role["key"]))
            if role["asset_id"] is not None:
                a = assets.get(role["asset_id"])
                loaded = role.get("loaded")
                width, height = role.get("natural_width"), role.get("natural_height")
                if type(loaded) is not bool or not _observed_count(width) or not _observed_count(height):
                    unknowns.append(_issue("actual_image_measurement_unobserved", name, role["key"]))
                if (loaded is False or not a
                        or (_observed_count(width) and width != a["width"])
                        or (_observed_count(height) and height != a["height"])):
                    errors.append(_issue("actual_image_load_or_dimensions", name, role["key"]))
            contrast = role.get("contrast")
            # A raster has no text contrast predicate. A missing, malformed
            # or non-finite text measurement is not evidence of good contrast.
            if role["asset_id"] is None or contrast is not None:
                data = contrast if type(contrast) is dict else {}
                ratio, threshold = data.get("ratio"), data.get("threshold")
                if (type(ratio) not in (int, float) or not 1 <= ratio <= 21.000000001
                        or type(threshold) not in (int, float) or threshold not in (3, 4.5)):
                    reason = data.get("reason")
                    if ratio is not None or type(reason) is not str or not reason:
                        reason = "measurement missing or invalid"
                    unknowns.append(_issue("runtime_solid_contrast_unobserved",
                                           f"{name}: {reason}", role["key"]))
                elif ratio < threshold:
                    errors.append(_issue("runtime_solid_contrast",
                        f"{name}: {ratio:.3f} < {threshold}", role["key"]))
        expected_roles = _expected_image_roles(brief, recipe)
        actual_media = [role["asset_id"] for role in roles if role["asset_id"] is not None]
        if actual_media != [media for _, media in expected_roles]:
            errors.append(_issue("rendered_image_roster_mismatch", label))
        # The asset sequence alone does not establish that each image
        # belongs to the approved semantic owner, even in an ordinary
        # layout with the same asset in more than one distinct role.
        image_roles = [(role["key"], role["asset_id"]) for role in roles
                       if role["asset_id"] is not None or role["key"].startswith("image:")]
        if image_roles != expected_roles:
            errors.append(_issue("rendered_image_role_mismatch", label))
        overlap = obs.get("overlap")
        if type(overlap) is not list:
            unknowns.append(_issue("role_overlap_unobserved", label))
        else:
            for pair in overlap:
                if (type(pair) is not list or len(pair) != 2
                        or any(type(k) is not str or k not in keys for k in pair)):
                    unknowns.append(_issue("role_overlap_unobserved", label))
                    continue
                errors.append(_issue("essential_role_overlap", f"{label}: {pair[0]} / {pair[1]}"))
    observed_actions = view.get("actions")
    if type(observed_actions) is not list:
        unknowns.append(_issue("action_observation_roster", view["profile"]))
        observed_actions = []
    else:
        valid = [a for a in observed_actions
                 if type(a) is dict and type(a.get("id")) is str]
        if len(valid) != len(observed_actions) or [a["id"] for a in valid] != actions:
            unknowns.append(_issue("action_observation_roster", view["profile"]))
        # Missing/malformed rows do not erase a measured negative in a
        # different, valid row.
        observed_actions = valid
    expected_hrefs = {a["id"]: a["href"] for a in brief["actions"]}
    for a in observed_actions:
        aid = a["id"]
        if aid not in actions:
            continue
        href = a.get("href")
        count = a.get("count")
        count_measured = type(count) is int and count >= 0
        hit = a.get("hit")
        reachable = hit.get("reachable") if type(hit) is dict else None
        mismatch = a.get("href_mismatch", False)
        if ((count_measured and count != 1) or reachable is False or mismatch is True
                or (type(href) is str and href != expected_hrefs[aid])):
            errors.append(_issue("action_not_reachable", aid, aid))
        elif (not count_measured or reachable is not True or type(href) is not str
                or type(mismatch) is not bool):
            unknowns.append(_issue("action_reachability_unobserved", aid, aid))
        elif a.get("observed") is not True:
            unknowns.append(_issue("action_activation_unobserved", aid, aid))
        else:
            t = a.get("target")
            target = t if type(t) is dict else {}
            actual_hash = target.get("hash")
            visible, unoccluded = target.get("visible"), target.get("unoccluded")
            if ((type(actual_hash) is str and actual_hash != expected_hrefs[aid])
                    or visible is False or unoccluded is False):
                errors.append(_issue("action_target_not_visible", aid, aid))
            elif type(actual_hash) is not str or visible is not True or unoccluded is not True:
                unknowns.append(_issue("action_target_unobserved", aid, aid))
    if actions:
        focus = view.get("focus")
        incomplete, negative = False, False
        if type(focus) is not list:
            incomplete = True
        else:
            incomplete = len(focus) != len(actions)
            for index, row in enumerate(focus[:len(actions)]):
                if type(row) is not dict:
                    incomplete = True
                    continue
                # A measured null id means no action was focused; absence
                # of the id field is not an observed focus result.
                if "id" not in row or (row["id"] is not None and type(row["id"]) is not str):
                    incomplete = True
                elif row["id"] != actions[index]:
                    negative = True
                for key in ("focus_visible", "indicator_style", "unoccluded"):
                    flag = row.get(key)
                    if type(flag) is not bool:
                        incomplete = True
                    elif flag is False:
                        negative = True
        if incomplete:
            unknowns.append(_issue("keyboard_focus_unobserved", view["profile"]))
        if negative:
            errors.append(_issue("keyboard_focus_path", view["profile"]))
    warnings.append(_issue("scope_limit",
        f'{view["profile"]}: line boxes and computed solid color only; no optical ink, pixel contrast, device or human quality claim'))
    return errors, warnings, unknowns


def browser_check(page: str | Path, *, backend: str = "none",
                  brief: dict | None = None, recipe: dict | None = None) -> dict:
    """Opt-in actual observations. 'none' performs no I/O or runtime import."""
    result = _empty(backend)
    if backend == "none":
        result["unknowns"].append(_issue("browser_not_requested", "No browser observation"))
        return result
    if backend != "auto":
        result["unknowns"].append(_issue("browser_backend_unsupported", "Only none or auto is supported"))
        return result
    if brief is None or recipe is None:
        result["unknowns"].append(_issue("canonical_input_required", "Brief and recipe required"))
        return result
    try:
        p, b, r, allowed, page_hash = _prepare(page, brief, recipe)
        result["page_sha256"] = page_hash
        result["expected_image_ids"] = _expected_images(b, r)
        if r.get("adjacent", {}).get("layout") == "ordered_stream":
            result["unknowns"].append(_issue("ordered_stream_native_held", "Native ordered stream qualification is held"))
            return result
    except (ValueError, OSError, TypeError, KeyError) as exc:
        result["status"] = "FAIL"
        result["errors"].append(_issue("canonical_artifact_refused", str(exc)))
        return result
    try:
        sync_playwright = _load_playwright()
        result["capability"]["imported"] = True
    except (ImportError, OSError) as exc:
        result["unknowns"].append(_issue("browser_dependency_unavailable", type(exc).__name__))
        return result
    blocked = 0

    def route_local_only(route):
        nonlocal blocked
        if route.request.url in allowed:
            route.continue_()
        else:
            blocked += 1
            route.abort()

    phase = "startup"
    try:
        with sync_playwright() as playwright:
            phase = "launch"
            # Ordinary supported user-installed Chromium. No other executable,
            # disabled sandbox, privileged mode, installation or retry fallback.
            browser = playwright.chromium.launch(headless=True, chromium_sandbox=True)
            result["capability"]["launched"] = True
            result["capability"]["browser_version"] = browser.version
            try:
                for name, w, h, motion in _PROFILES:
                    phase = name
                    context = browser.new_context(viewport={"width": w, "height": h},
                        reduced_motion=motion, java_script_enabled=False,
                        service_workers="block")
                    try:
                        context.route("**/*", route_local_only)
                        actual = context.new_page()
                        ordered_actions = {a["id"]: a for a in b["actions"]}
                        view = _profile(actual, p.as_uri(), name, w, h, motion,
                                        [ordered_actions[i] for i in r["hero"]["action_ids"]])
                        result["observations"].append(view)
                        e, warn, unknown = _assess_profile(view, b, r)
                        result["errors"].extend(e)
                        result["warnings"].extend(warn)
                        result["unknowns"].extend(unknown)
                    finally:
                        context.close()
            finally:
                browser.close()
    except Exception as exc:  # runtime unavailable/unsupported remains unobserved
        result["unknowns"].append(_issue("supported_browser_observation_incomplete",
                                        f"{phase}: {type(exc).__name__}; no fallback attempted"))
    try:
        if sha256(p.read_bytes()).hexdigest() != page_hash:
            result["errors"].append(_issue("candidate_changed", "Page bytes changed during observation"))
    except OSError:
        result["errors"].append(_issue("candidate_readback_unavailable", "Exact page readback unavailable"))
    if blocked:
        result["errors"].append(_issue("unexpected_resource_request",
                                       f"{blocked} non-authorized resource requests blocked"))
    if result["observations"]:
        result["rendered"] = "OBSERVED"
        result["capability"]["observed"] = True
    if len(result["observations"]) != len(_PROFILES):
        result["unknowns"].append(_issue("browser_profiles_incomplete",
            f'{len(result["observations"])}/{len(_PROFILES)} observed'))
    result["status"] = ("FAIL" if result["errors"] else
                        "UNOBSERVED" if result["unknowns"] else "PASS")
    return result

"""Fixed local CSS declarations for explicitly selected manifest-bound font packs.

Pure data; does not verify font bytes or establish actual font load or glyph
selection. This stylesheet is only for a standalone opt-in artifact whose
controller independently stages the exact files and their OFL notices.
"""
from __future__ import annotations

from .font_pack import (BODONI_PACK_ID, FACES, KO_PACK_ID, PACK_ID, SPACE_PACK_ID,
                        get_font_pack_manifest)

FONT_PREFIX = "fonts/"
FONT_STYLE_ATTRIBUTE = "data-dmh-font-pack"
DISPLAY_ALIAS = "DMH Fraunces"
BODY_ALIAS = "DMH DM Sans"
DISPLAY_STACK = f'"{DISPLAY_ALIAS}",serif'
BODY_STACK = f'"{BODY_ALIAS}",sans-serif'
KO_ALIAS = "DMH Wanted Sans Variable"
KO_STACK = f'"{KO_ALIAS}",system-ui,sans-serif'
SPACE_ALIAS = "DMH Space Grotesk"
BODONI_ALIAS = "DMH Bodoni Moda"
SPACE_STACK = f'"{SPACE_ALIAS}",sans-serif'
BODONI_STACK = f'"{BODONI_ALIAS}",serif'

# Face IDs, aliases, weights and formats are owned, not model inputs.
_FACE_ALIASES = {
    "fraunces_bold": (DISPLAY_ALIAS, 700),
    "dm_sans_regular": (BODY_ALIAS, 400),
    "dm_sans_bold": (BODY_ALIAS, 700),
}
_NEW_EN_PROFILES = {
    SPACE_PACK_ID: (SPACE_ALIAS, SPACE_STACK, {
        "space_grotesk_bold": (SPACE_ALIAS, 700),
        "dm_sans_regular": _FACE_ALIASES["dm_sans_regular"],
        "dm_sans_bold": _FACE_ALIASES["dm_sans_bold"],
    }),
    BODONI_PACK_ID: (BODONI_ALIAS, BODONI_STACK, {
        "bodoni_moda_bold": (BODONI_ALIAS, 700),
        "dm_sans_regular": _FACE_ALIASES["dm_sans_regular"],
        "dm_sans_bold": _FACE_ALIASES["dm_sans_bold"],
    }),
}
_KO_FACE_ALIASES = {
    "wanted_sans_variable": (KO_ALIAS, (400, 1000)),
}


def _profile(pack_id: str):
    if type(pack_id) is not str:
        raise ValueError("font CSS requires an explicitly known pack ID")
    manifest = get_font_pack_manifest(pack_id)
    if manifest is None:
        raise ValueError("font CSS requires an explicitly known pack ID")
    if pack_id == PACK_ID and manifest.format == "truetype":
        return manifest, _FACE_ALIASES
    if pack_id in _NEW_EN_PROFILES and manifest.format == "truetype":
        return manifest, _NEW_EN_PROFILES[pack_id][2]
    if pack_id == KO_PACK_ID and manifest.format == "woff2":
        return manifest, _KO_FACE_ALIASES
    raise ValueError("font CSS pack format differs from the fixed declaration")


def font_aliases(pack_id: str = PACK_ID) -> tuple[str, str]:
    """Body, display aliases in compiler role order (not actual selected faces)."""
    _profile(pack_id)
    if pack_id in _NEW_EN_PROFILES:
        return BODY_ALIAS, _NEW_EN_PROFILES[pack_id][0]
    return (BODY_ALIAS, DISPLAY_ALIAS) if pack_id == PACK_ID else (KO_ALIAS, KO_ALIAS)


def font_stacks(pack_id: str = PACK_ID) -> tuple[str, str]:
    """Body, display CSS stacks in compiler role order; fallback isn't proof."""
    _profile(pack_id)
    if pack_id in _NEW_EN_PROFILES:
        return BODY_STACK, _NEW_EN_PROFILES[pack_id][1]
    return (BODY_STACK, DISPLAY_STACK) if pack_id == PACK_ID else (KO_STACK, KO_STACK)


def font_role_weights(pack_id: str = PACK_ID) -> tuple[tuple[str, int], ...]:
    """Immutable selected role weights; not an actor-editable axis range."""
    manifest, _ = _profile(pack_id)
    return manifest.role_weights


def _face_rows(pack_id: str = PACK_ID):
    """Exactly the manifest faces, in manifest order; never an asset path input."""
    manifest, aliases = _profile(pack_id)
    if tuple(f.id for f in manifest.faces) != tuple(aliases):
        raise ValueError("font CSS requires the fixed manifest faces")
    for face in manifest.faces:
        alias, weight = aliases[face.id]
        if face.weight != weight or face.style != "normal":
            raise ValueError("font CSS face weight/style differs from the fixed declaration")
        weight_text = " ".join(map(str, weight)) if isinstance(weight, tuple) else str(weight)
        yield alias, weight_text, FONT_PREFIX + face.file.path, manifest.format


def font_face_paths(pack_id: str = PACK_ID) -> tuple[str, ...]:
    """The only local resource paths referenced by the canonical prelude."""
    return tuple(path for _alias, _weight, path, _format in _face_rows(pack_id))


def font_style_text(pack_id: str = PACK_ID) -> str:
    """Exact text of the dedicated style element, including boundary LF."""
    return "\n" + "\n".join(
        (
            '@font-face {font-family:"' + alias + '";'
            'src:url("' + path + '") format("' + format_id + '");'
            f'font-style:normal;font-weight:{weight};font-display:swap;}}'
        )
        for alias, weight, path, format_id in _face_rows(pack_id)
    ) + "\n"


def font_style_block(pack_id: str = PACK_ID) -> str:
    """Exact HTML prelude, separate from generated scoped role/layout CSS."""
    style = font_style_text(pack_id)
    return f'<style {FONT_STYLE_ATTRIBUTE}="{pack_id}">' + style + "</style>\n"

"""Optional, local still-art palette suggestions; no recipe or source changes.

The trusted caller supplies a validated brief, one asset ID and an explicit
owned pack root, never model-selected paths or network resources. Results are
suggestions from bounded sampled decoder RGB values, not perceptual colour,
image-backed contrast, rights, visual quality, or delivery verification.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import ExitStack
import colorsys
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import re
import stat
import warnings

from .contract import ContractError, PALETTE_ROLES, contrast_ratio, validate_brief

MAX_ART_BYTES = 8 * 1024 * 1024
MAX_ART_PIXELS = 8 * 1024 * 1024
GRID_LIMIT = 48
_MIN_ALPHA = 250
_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_HEX = re.compile(r"#[0-9a-fA-F]{6}\Z")
_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
_CONTRAST = (("ink", "canvas"), ("ink", "surface"), ("muted", "canvas"),
             ("muted", "surface"), ("accent_ink", "accent"))


class _Unavailable(Exception):
    """An expected optional-suggestion limitation, not a recipe error."""


def _safe_local_read_supported() -> bool:
    return (hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY")
            and hasattr(os, "O_NONBLOCK") and os.open in os.supports_dir_fd
            and os.stat in os.supports_dir_fd
            and os.stat in os.supports_follow_symlinks)


def _stamp(st: os.stat_result) -> tuple:
    return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns)


def _read_declared(root: str | Path, relative: str) -> bytes:
    """Single bounded no-symlink read from an explicitly owned stable pack.

    Each already validated relative component is opened against its parent
    directory descriptor. Do not fall back to weaker path-based reads on
    platforms without this capability. The root is chosen by the caller.
    """
    if not _safe_local_read_supported():
        raise _Unavailable("safe_local_read_unavailable")
    if not isinstance(root, (str, Path)):
        raise _Unavailable("explicit_pack_root_required")
    path = Path(root)
    if (not path.is_absolute() or ".." in path.parts
            or any(ord(c) < 32 for c in str(root))):
        raise _Unavailable("explicit_absolute_pack_root_required")
    # relative has already passed validate_brief. Keep the entry boundary
    # explicit here too; no standalone arbitrary-file entrypoint.
    parts = PurePosixPath(relative).parts
    if (len(parts) < 2 or parts[0] != "assets"
            or str(PurePosixPath(relative)) != relative
            or any(p == ".." or p.startswith(".") for p in parts)):
        raise _Unavailable("asset_not_under_pack_assets")
    dflags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fflags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with ExitStack() as stack:
        initial = os.stat(path, follow_symlinks=False)
        if not stat.S_ISDIR(initial.st_mode):
            raise _Unavailable("pack_root_not_directory")
        fd = os.open(path, dflags)
        stack.callback(os.close, fd)
        if _stamp(os.fstat(fd)) != _stamp(initial):
            raise _Unavailable("pack_changed_during_read")
        root_fd = fd
        links = []
        for i, part in enumerate(parts):
            final = i == len(parts) - 1
            before = os.stat(part, dir_fd=fd, follow_symlinks=False)
            if final:
                if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                        or not 0 < before.st_size <= MAX_ART_BYTES):
                    raise _Unavailable("asset_not_bounded_regular_single_link")
            elif not stat.S_ISDIR(before.st_mode):
                raise _Unavailable("asset_component_not_directory")
            child = os.open(part, fflags if final else dflags, dir_fd=fd)
            stack.callback(os.close, child)
            if _stamp(os.fstat(child)) != _stamp(before):
                raise _Unavailable("pack_changed_during_read")
            links.append((fd, part, child, _stamp(before)))
            fd = child
        with os.fdopen(fd, "rb", closefd=False) as inp:
            data = inp.read(MAX_ART_BYTES + 1)
        if len(data) != before.st_size or len(data) > MAX_ART_BYTES:
            raise _Unavailable("asset_changed_or_exceeds_byte_cap")
        for parent, part, child, expected in links:
            if (_stamp(os.fstat(child)) != expected
                    or _stamp(os.stat(part, dir_fd=parent, follow_symlinks=False)) != expected):
                raise _Unavailable("pack_changed_during_read")
        if (_stamp(os.fstat(root_fd)) != _stamp(initial)
                or _stamp(os.stat(path, follow_symlinks=False)) != _stamp(initial)):
            raise _Unavailable("pack_changed_during_read")
    return data


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{v:02x}" for v in rgb)


def _mix(a: tuple, b: tuple, percent: int) -> tuple:
    """Deterministic integer interpolation of RGB code values, not a sample."""
    return tuple((x * (100 - percent) + y * percent + 50) // 100
                 for x, y in zip(a, b))


def _representative(pixels: list[tuple]) -> tuple:
    """Return an actual observed member nearest the group's RGB mean."""
    n = len(pixels)
    sums = tuple(sum(p[c] for p in pixels) for c in range(3))
    return min(pixels, key=lambda p: (sum((p[c] * n - sums[c]) ** 2
                                         for c in range(3)), p))


def _dominant_group(pixels: list[tuple]) -> list[tuple]:
    bins = defaultdict(list)
    for rgb in pixels:
        bins[tuple(v // 32 for v in rgb)].append(rgb)
    key = min(bins, key=lambda k: (-len(bins[k]), k))
    return bins[key]


def _anchors(pixels: list[tuple]) -> tuple[dict, dict]:
    """Find actual sample representatives; no synthetic colour in swatches."""
    total = len(pixels)
    actual, swatches = {}, {}

    def add(name, group, selection, hue_bin=None):
        if not group:
            return
        colour = _representative(group)
        actual[name] = colour
        swatches[name] = {"hex": _hex(colour), "member_count": len(group),
                          "sample_fraction": round(len(group) / total, 6),
                          "selection": selection,
                          "actual_observed_member": True}
        if hue_bin is not None:
            swatches[name]["hue_bin"] = hue_bin

    add("dominant", _dominant_group(pixels), "largest 32-step RGB bin")
    light = [p for p in pixels if sum(p) >= 3 * 172 and max(p) - min(p) <= 55]
    dark = [p for p in pixels if sum(p) <= 3 * 95 and max(p) - min(p) <= 60]
    if light:
        add("light_neutral", _dominant_group(light), "largest light near-neutral RGB bin")
    if dark:
        add("dark_neutral", _dominant_group(dark), "largest dark near-neutral RGB bin")

    hues = defaultdict(list)
    for rgb in pixels:
        high, low = max(rgb), min(rgb)
        # Exclude near-neutral paper and very dark quantisation, require
        # meaningful chroma before calling a sampled hue an art accent.
        if high - low < 24 or high < 32 or 10 * (high - low) < 3 * high:
            continue
        h, _, _ = colorsys.rgb_to_hsv(*(v / 255 for v in rgb))
        bucket = int(h * 12 + 0.5) % 12
        hues[bucket].append(rgb)
    mass = {k: sum(max(p) - min(p) for p in group) for k, group in hues.items()}
    qualified = [k for k, group in hues.items()
                 if len(group) >= max(2, (total + 99) // 100)]
    qualified.sort(key=lambda k: (-mass[k], -len(hues[k]), k))
    if qualified:
        p = qualified[0]
        add("primary_hue", hues[p], "strongest supported chromatic hue bin", p)
        for q in qualified[1:]:
            distance = min((q - p) % 12, (p - q) % 12)
            if (distance >= 2 and len(hues[q]) >= (3 * total + 99) // 100
                    and mass[q] * 100 >= mass[p] * 15):
                add("secondary_hue", hues[q],
                    "distinct chromatic bin with independent sample support", q)
                break
    return actual, swatches


def _fit(start: tuple, endpoint: tuple, backgrounds: tuple, target: float) -> tuple:
    """Find the first shade/tint that meets nominal solid-pair contrast."""
    for amount in range(101):
        candidate = _mix(start, endpoint, amount)
        if min(contrast_ratio(_hex(candidate), _hex(bg)) for bg in backgrounds) >= target:
            return candidate, amount
    raise _Unavailable("nominal_contrast_variant_unavailable")


def _ratios(palette: dict) -> dict:
    return {f"{fg}_on_{bg}": round(contrast_ratio(palette[fg], palette[bg]), 6)
            for fg, bg in _CONTRAST}


def _variant(anchors: dict, dark: bool, accent_name: str, variant_id: str) -> dict:
    light_name = "light_neutral" if "light_neutral" in anchors else "dominant"
    dark_name = "dark_neutral" if "dark_neutral" in anchors else "dominant"
    light, shade, accent = anchors[light_name], anchors[dark_name], anchors[accent_name]
    colours, provenance = {}, {}

    def set_role(role, rgb, sources, operation):
        colours[role] = rgb
        provenance[role] = {"sample_swatches": list(dict.fromkeys(sources)),
                            "derivation": operation, "observed_pixel_claim": False}

    if not dark:
        c = 55 if light_name == "light_neutral" else 88
        s = 82 if light_name == "light_neutral" else 96
        canvas, surface = _mix(light, _WHITE, c), _mix(light, _WHITE, s)
        set_role("canvas", canvas, [light_name], f"mix toward white {c}%")
        set_role("surface", surface, [light_name], f"mix toward white {s}%")
        ink, fit_ink = _fit(_mix(shade, _BLACK, 35), _BLACK, (canvas, surface), 7)
        set_role("ink", ink, [dark_name, light_name], f"shade 35%, then toward black {fit_ink}%")
        muted, fit_muted = _fit(_mix(ink, canvas, 28), _BLACK, (canvas, surface), 4.7)
        set_role("muted", muted, [dark_name, light_name],
                 f"mix ink toward canvas 28%, then toward black {fit_muted}%")
        accent_ink = surface
        accent_fill, fit_accent = _fit(accent, _BLACK, (canvas, surface, accent_ink), 4.5)
        set_role("accent", accent_fill, [accent_name, light_name],
                 f"mix art accent toward black {fit_accent}% for solid role contrast")
        set_role("accent_ink", accent_ink, [light_name], "same derived colour as surface")
        set_role("border", _mix(canvas, ink, 22), [light_name, dark_name],
                 "mix canvas toward ink 22%; decorative separator")
    else:
        c = 47 if dark_name == "dark_neutral" else 84
        canvas = _mix(shade, _BLACK, c)
        surface = _mix(canvas, light, 9)
        set_role("canvas", canvas, [dark_name], f"mix toward black {c}%")
        set_role("surface", surface, [dark_name, light_name],
                 "mix canvas toward light sample 9%")
        ink, fit_ink = _fit(_mix(light, _WHITE, 40), _WHITE, (canvas, surface), 7)
        set_role("ink", ink, [light_name, dark_name], f"tint 40%, then toward white {fit_ink}%")
        muted, fit_muted = _fit(_mix(ink, surface, 22), _WHITE, (canvas, surface), 4.7)
        set_role("muted", muted, [light_name, dark_name],
                 f"mix ink toward surface 22%, then toward white {fit_muted}%")
        accent_ink = canvas
        accent_fill, fit_accent = _fit(accent, _WHITE, (canvas, surface, accent_ink), 4.5)
        set_role("accent", accent_fill, [accent_name, dark_name, light_name],
                 f"mix art accent toward white {fit_accent}% for solid role contrast")
        set_role("accent_ink", accent_ink, [dark_name], "same derived colour as canvas")
        set_role("border", _mix(surface, ink, 23), [dark_name, light_name],
                 "mix surface toward ink 23%; decorative separator")
    palette = {role: _hex(colours[role]) for role in PALETTE_ROLES}
    if any(contrast_ratio(palette[f], palette[b]) < 4.5 for f, b in _CONTRAST):
        raise _Unavailable("nominal_contrast_variant_unavailable")
    return {"id": variant_id, "palette": palette, "role_provenance": provenance,
            "nominal_contrast": _ratios(palette)}


def _decode_sample(data: bytes, meta: dict, Image, pil_version: str) -> tuple:
    # Existing first-party static still-container/header validation precedes
    # optional pixel decode. Import on call, not at module load.
    from .cli import _raster_size
    suffix = PurePosixPath(meta["path"]).suffix.lower()
    try:
        size = _raster_size(data, suffix)
    except ContractError as exc:
        raise _Unavailable("unsupported_or_malformed_raster_header") from exc
    if size != (meta["width"], meta["height"]) or size[0] * size[1] > MAX_ART_PIXELS:
        raise _Unavailable("asset_header_dimensions_mismatch_or_cap")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(data), formats=[_FORMATS[suffix]]) as im:
                if (im.format != _FORMATS[suffix] or im.size != size
                        or getattr(im, "n_frames", 1) != 1):
                    raise _Unavailable("asset_decoded_identity_or_frame_mismatch")
                if im.mode not in {"RGB", "RGBA", "L", "LA", "P"}:
                    raise _Unavailable("unsupported_decoder_colour_mode")
                embedded_icc = bool(im.info.get("icc_profile"))
                im.load()
                with im.convert("RGBA") as rgba:
                    w, h = size
                    nx, ny = min(GRID_LIMIT, w), min(GRID_LIMIT, h)
                    pixels = []
                    for j in range(ny):
                        y = ((2 * j + 1) * h) // (2 * ny)
                        for i in range(nx):
                            x = ((2 * i + 1) * w) // (2 * nx)
                            # Near-transparent RGB channels are not evidence of
                            # an observed art colour. No invented matte.
                            r, g, b, a = rgba.getpixel((x, y))
                            if a >= _MIN_ALPHA:
                                pixels.append((r, g, b))
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombWarning,
                Image.DecompressionBombError) as exc:
            raise _Unavailable("raster_decode_unavailable") from exc
    if not pixels:
        raise _Unavailable("no_sampled_near_opaque_pixels")
    return pixels, {"method": "uniform_pixel_grid_centres_v1",
                    "columns": nx, "rows": ny, "positions": nx * ny,
                    "near_opaque_pixels": len(pixels),
                    "excluded_alpha_positions": nx * ny - len(pixels),
                    "minimum_alpha": _MIN_ALPHA, "decoded_width": w,
                    "decoded_height": h, "decoder": f"Pillow {pil_version}",
                    "embedded_icc_present": embedded_icc,
                    "icc_transform_applied": False, "exif_orientation_applied": False,
                    "colour_basis": "decoder RGB code values, not perceptual measurement"}


def suggest_palettes(brief: dict, *, asset_root: str | Path | None = None,
                     asset_id: str | None = None, expected_sha256: str | None = None,
                     theme_roles: dict | None = None) -> dict:
    """Optional two or three art-derived palettes for an explicit local asset.

    No edits, no external resources, no automatic theme choice. A complete
    explicit owner palette is returned unchanged if nominally valid; a partial
    or invalid explicit palette is not replaced. No asset, permitted decoder
    or supported safe local read means unavailable, not guessed colours.
    """
    report = {"schema": "dmh.palette-suggestions.v1", "status": "unavailable",
              "brief_id": None, "reason": None, "asset": None, "sample": None,
              "suggestions": [], "theme_applied": False,
              "actual_render_contrast": "UNOBSERVED", "human_quality": "UNOBSERVED"}

    def unavailable(reason):
        return {**report, "reason": reason}

    try:
        b = validate_brief(brief)
    except ContractError:
        return unavailable("invalid_brief")
    report["brief_id"] = b["id"]
    if theme_roles is not None:
        # Owner roles are authoritative inputs, not swatches for art-based
        # replacement. Full exact valid palette only; never fill a partial one.
        if (type(theme_roles) is not dict or set(theme_roles) != set(PALETTE_ROLES)
                or any(type(v) is not str or _HEX.fullmatch(v) is None
                       for v in theme_roles.values())):
            return unavailable("explicit_theme_invalid_or_partial")
        palette = dict(theme_roles)
        if any(contrast_ratio(palette[f], palette[g]) < 4.5 for f, g in _CONTRAST):
            return unavailable("explicit_theme_nominal_contrast_below_4_5")
        return {**report, "status": "explicit_theme", "reason": "owner_roles_unchanged",
                "suggestions": [{"id": "owner_supplied", "palette": palette,
                                 "role_provenance": {r: {"sample_swatches": [],
                                     "derivation": "owner-supplied value unchanged",
                                     "observed_pixel_claim": False}
                                     for r in PALETTE_ROLES},
                                 "nominal_contrast": _ratios(palette)}]}
    if not b["constraints"]["allow_media"] or not b["assets"]:
        return unavailable("no_permitted_media")
    if type(asset_id) is not str or asset_root is None:
        return unavailable("explicit_asset_id_and_pack_root_required")
    meta = next((a for a in b["assets"] if a["id"] == asset_id), None)
    if meta is None:
        return unavailable("asset_id_not_declared")
    if (expected_sha256 is not None
            and (type(expected_sha256) is not str or _SHA256.fullmatch(expected_sha256) is None)):
        return unavailable("invalid_expected_asset_sha256")
    if meta["width"] * meta["height"] > MAX_ART_PIXELS:
        return unavailable("declared_art_pixel_cap")
    try:
        import PIL
        from PIL import Image
    except ImportError:
        return unavailable("pillow_unavailable")
    try:
        data = _read_declared(asset_root, meta["path"])
        digest = hashlib.sha256(data).hexdigest()
        if expected_sha256 is not None and expected_sha256 != digest:
            return unavailable("expected_asset_sha256_mismatch")
        report["asset"] = {"id": meta["id"], "path": meta["path"], "sha256": digest,
                           "bytes": len(data), "declared_width": meta["width"],
                           "declared_height": meta["height"],
                           "expected_sha256_matched": True if expected_sha256 is not None else None}
        pixels, sampled = _decode_sample(data, meta, Image, PIL.__version__)
        anchors, swatches = _anchors(pixels)
        report["sample"] = {**sampled, "swatches": swatches}
        primary = "primary_hue" if "primary_hue" in anchors else "dominant"
        choices = [_variant(anchors, False, primary, "art_light"),
                   _variant(anchors, True, primary, "art_dark")]
        if "secondary_hue" in anchors:
            extra = _variant(anchors, False, "secondary_hue", "art_light_secondary")
            if all(extra["palette"] != choice["palette"] for choice in choices):
                choices.append(extra)
        return {**report, "status": "available", "reason": "sampled_art_suggestions_only",
                "suggestions": choices}
    except _Unavailable as exc:
        return unavailable(str(exc))
    except OSError:
        return unavailable("local_asset_read_unavailable")

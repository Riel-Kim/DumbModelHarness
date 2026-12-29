"""Offline identity checks for explicitly opted-in, unmodified font pairings.

Only an operator supplies the local pack root, never a recipe. Copy or use the
returned verified bytes rather than reopening their paths later. No download,
font installation, file write, browser selection or glyph rendering occurs.
"""
from __future__ import annotations

from bisect import bisect_right
from contextlib import ExitStack
from dataclasses import dataclass, field
from hashlib import sha256
import os
from pathlib import Path
import stat


@dataclass(frozen=True, slots=True)
class Asset:
    path: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Family:
    name: str
    version: str
    project: str  # As credited in the accompanying, byte-pinned OFL-1.1.
    notice: Asset


@dataclass(frozen=True, slots=True)
class Face:
    id: str
    family: Family
    weight: int | tuple[int, int]
    roles: tuple[str, ...]
    file: Asset
    style: str = "normal"


_FRAUNCES = Family("Fraunces", "1.000;[b76b70a41]",
    "https://github.com/undercasetype/Fraunces",
    Asset("fraunces/OFL.txt", 4391, "bdf4c22802eaf804f998195871c6b8938aac2ac14b2d78a8bd66a6f1eced833b"))
_DM_SANS = Family("DM Sans", "4.004;gftools[0.9.30]",
    "https://github.com/googlefonts/dm-fonts",
    Asset("dm-sans/OFL.txt", 4482, "9af36190332437f5ecd09974de43c1f7c77a310a996cdd8ceb25628b458840e1"))

# These are inspected static TrueType files, not a Google Fonts API response or
# the variable-font release. Source: installed artifacts; the upstream project
# links identify the families, not a verified upstream build of these bytes.
PACK_ID = "en_fraunces_dm"
PACK_LOCALE = "en"
LICENSE_ID = "OFL-1.1"
FACES = (
    Face("fraunces_bold", _FRAUNCES, 700, ("display",), Asset(
        "fraunces/Fraunces_700Bold.ttf", 72492, "3404710f1fb8f8c147f2eb8e79c6f61439c06f462e853f0b104a69bf9cd02d65")),
    Face("dm_sans_regular", _DM_SANS, 400, ("body",), Asset(
        "dm-sans/DMSans_400Regular.ttf", 56344, "20ccb90498d8ca511bb0be31a74eccd5f29fbe1161852ef72781b703929e98ec")),
    Face("dm_sans_bold", _DM_SANS, 700, ("emphasis", "action", "label"), Asset(
        "dm-sans/DMSans_700Bold.ttf", 56268, "3764a2ce62fa95596c3315c1a0ca379e7cf827ed397c97fc036925b9b20b74dc")),
)
_REQUIRED = (*[f.file for f in FACES], _FRAUNCES.notice, _DM_SANS.notice)

# Exact intersection of non-.notdef best-cmap scalar entries for these
# three SHA-pinned static faces (378 scalars, inspected offline). This is
# measured file coverage, NOT evidence of shaping or selected browser glyphs.
_COMMON_CMAP_RANGES = (
    (0x0020, 0x007E), (0x00A0, 0x00AC), (0x00AE, 0x0107),
    (0x010A, 0x011B), (0x011E, 0x0123), (0x0126, 0x0133),
    (0x0136, 0x0137), (0x0139, 0x0148), (0x014A, 0x015B),
    (0x015E, 0x0165), (0x0168, 0x017E), (0x018F, 0x018F),
    (0x0192, 0x0192), (0x01FC, 0x01FD), (0x0218, 0x021B),
    (0x0237, 0x0237), (0x0259, 0x0259), (0x02C6, 0x02C7),
    (0x02D8, 0x02DD), (0x0300, 0x0304), (0x0306, 0x0308),
    (0x030B, 0x030C), (0x0312, 0x0312), (0x0326, 0x0328),
    (0x1E80, 0x1E85), (0x1E9E, 0x1E9E), (0x1EBC, 0x1EBD),
    (0x1EF2, 0x1EF3), (0x1EF8, 0x1EF9), (0x2013, 0x2014),
    (0x2018, 0x201A), (0x201C, 0x201E), (0x2020, 0x2022),
    (0x2026, 0x2026), (0x2030, 0x2030), (0x2039, 0x203A),
    (0x2044, 0x2044), (0x2074, 0x2074), (0x20AC, 0x20AC),
    (0x20B9, 0x20BA), (0x20BD, 0x20BD), (0x2122, 0x2122),
    (0x2212, 0x2212), (0x2215, 0x2215), (0x2248, 0x2248),
    (0x2260, 0x2260), (0x2264, 0x2265), (0xFB01, 0xFB02),
)
_COMMON_CODEPOINTS = frozenset(
    code for first, last in _COMMON_CMAP_RANGES for code in range(first, last + 1)
)


def common_cmap_coverage(text: str) -> str:
    """Exact measured common scalar coverage; not shaping or fallback approval.

    Space is measured; layout-only tab/LF/CR do not require ink. Modern
    Hangul syllables were measured absent from all three faces. Outside the
    common scalar set and known missing Hangul range, report unmeasured
    conservatively rather than claiming per-face missing glyphs. No Unicode
    normalization, string rewriting or ligature/render guarantee occurs.
    """
    if any(0xAC00 <= ord(c) <= 0xD7A3 for c in text):
        return "known_missing"
    if all(c in "\t\n\r" or ord(c) in _COMMON_CODEPOINTS for c in text):
        return "measured_codepoints"
    return "unmeasured"


SPACE_PACK_ID = "en_space_dm"
BODONI_PACK_ID = "en_bodoni_dm"
_SPACE = Family("Space Grotesk", "2.000",
    "https://github.com/floriankarsten/space-grotesk",
    Asset("space-grotesk/OFL.txt", 4495, "564ce565c371c5e5bbf286006565a7c9aa55a9f56e7ca58d56e05d649dd61a72"))
_BODONI = Family("Bodoni Moda", "2.005",
    "https://github.com/indestructible-type/Bodoni",
    Asset("bodoni-moda/OFL.txt", 4400, "931dfe2e0cd3c9443295f5c1d754b8a8403bf060df50c1d5900267ade83d0046"))
# Exact unchanged installed static artifacts and original OFL notices.
# Project URLs credit the families, not an authenticated upstream font build.
_SPACE_FACES = (
    Face("space_grotesk_bold", _SPACE, 700, ("display",), Asset(
        "space-grotesk/SpaceGrotesk_700Bold.ttf", 86516, "8fb63865c6afd083723dc1775548306b7751f20397bebcb79646032c598c81b9")),
    *FACES[1:],
)
_BODONI_FACES = (
    Face("bodoni_moda_bold", _BODONI, 700, ("display",), Asset(
        "bodoni-moda/BodoniModa_700Bold.ttf", 58808, "f26374b280320932c130f6f2f53c36f63db926b847f061dc8b5829a60ec7b0a9")),
    *FACES[1:],
)
_SPACE_REQUIRED = (*[f.file for f in _SPACE_FACES], _SPACE.notice, _DM_SANS.notice)
_BODONI_REQUIRED = (*[f.file for f in _BODONI_FACES], _BODONI.notice, _DM_SANS.notice)

# Exact intersection of nonzero, non-.notdef best-cmap entries, measured on
# the three original static files in each pack. U+000D is a layout control,
# not a claim of glyph ink; modern precomposed Hangul was absent in all faces.
_SPACE_CMAP_RANGES = (
    (0xD, 0xD), (0x20, 0x7E), (0xA0, 0xAC), (0xAE, 0x107),
    (0x10A, 0x11B), (0x11E, 0x123), (0x126, 0x133), (0x136, 0x137),
    (0x139, 0x148), (0x14A, 0x15B), (0x15E, 0x165), (0x168, 0x17E),
    (0x18F, 0x18F), (0x192, 0x192), (0x1FC, 0x1FD), (0x218, 0x21B),
    (0x237, 0x237), (0x259, 0x259), (0x2C6, 0x2C7), (0x2D8, 0x2DD),
    (0x300, 0x304), (0x306, 0x308), (0x30A, 0x30C), (0x312, 0x312),
    (0x326, 0x328), (0x3C0, 0x3C0), (0x1E80, 0x1E85), (0x1E9E, 0x1E9E),
    (0x1EBC, 0x1EBD), (0x1EF2, 0x1EF3), (0x1EF8, 0x1EF9), (0x2013, 0x2014),
    (0x2018, 0x201A), (0x201C, 0x201E), (0x2020, 0x2022), (0x2026, 0x2026),
    (0x2030, 0x2030), (0x2039, 0x203A), (0x2044, 0x2044), (0x2074, 0x2074),
    (0x20AC, 0x20AC), (0x20B9, 0x20BA), (0x20BD, 0x20BD), (0x2113, 0x2113),
    (0x2122, 0x2122), (0x2126, 0x2126), (0x212E, 0x212E), (0x2190, 0x2199),
    (0x2202, 0x2202), (0x2206, 0x2206), (0x220F, 0x220F), (0x2211, 0x2212),
    (0x2215, 0x2215), (0x221A, 0x221A), (0x221E, 0x221E), (0x222B, 0x222B),
    (0x2248, 0x2248), (0x2260, 0x2260), (0x2264, 0x2265), (0x25CA, 0x25CA),
    (0xFB01, 0xFB02),
)
_BODONI_CMAP_RANGES = (
    (0xD, 0xD), (0x20, 0x7E), (0xA0, 0xAC), (0xAE, 0x107),
    (0x10A, 0x11B), (0x11E, 0x123), (0x126, 0x133), (0x136, 0x137),
    (0x139, 0x148), (0x14A, 0x15B), (0x15E, 0x165), (0x168, 0x17E),
    (0x192, 0x192), (0x218, 0x21B), (0x237, 0x237), (0x2C6, 0x2C7),
    (0x2D8, 0x2DD), (0x300, 0x304), (0x306, 0x308), (0x30A, 0x30C),
    (0x312, 0x312), (0x326, 0x328), (0x3C0, 0x3C0), (0x1E80, 0x1E85),
    (0x1E9E, 0x1E9E), (0x1EF2, 0x1EF3), (0x2013, 0x2014), (0x2018, 0x201A),
    (0x201C, 0x201E), (0x2020, 0x2022), (0x2026, 0x2026), (0x2030, 0x2030),
    (0x2039, 0x203A), (0x2044, 0x2044), (0x2074, 0x2074), (0x20AC, 0x20AC),
    (0x2122, 0x2122), (0x2202, 0x2202), (0x220F, 0x220F), (0x2211, 0x2212),
    (0x2215, 0x2215), (0x221A, 0x221A), (0x221E, 0x221E), (0x222B, 0x222B),
    (0x2248, 0x2248), (0x2260, 0x2260), (0x2264, 0x2265), (0x25CA, 0x25CA),
    (0xFB01, 0xFB02),
)
_SPACE_CODEPOINTS = frozenset(c for a, b in _SPACE_CMAP_RANGES for c in range(a, b + 1))
_BODONI_CODEPOINTS = frozenset(c for a, b in _BODONI_CMAP_RANGES for c in range(a, b + 1))


KO_PACK_ID = "ko_wanted_variable"
KO_PACK_LOCALE = "ko"
PACK_IDS = frozenset((PACK_ID, SPACE_PACK_ID, BODONI_PACK_ID, KO_PACK_ID))
_WANTED = Family("Wanted Sans Variable", "1.003;Glyphs 3.2 (3227)",
    "https://github.com/wanteddev/wanted-sans",
    Asset("wanted/OFL.txt", 4394, "db345ad0216d0b73ba5dd3a540507281da6695f234e0a4e70cf2e1a8f30d4331"))
KO_FACES = (
    Face("wanted_sans_variable", _WANTED, (400, 1000),
         ("display", "body", "emphasis", "action", "label"),
         Asset("wanted/WantedSansVariable.woff2", 1289292,
               "4259e7e9a172e634c2cb419d793b84148990316341e910443e5d10965b2c8f16")),
)
_KO_REQUIRED = (KO_FACES[0].file, _WANTED.notice)
_WANTED_COMMIT = "02c9b822349c188ada95f9e2d90c2ed18f853235"

# Actual selected Unicode charmap, independently observed using installed
# FreeType and Fontconfig on the exact original complete variable WOFF2.
# 12,032 nonzero-mapped scalars, compressed as 155 inclusive ranges.
# No shaping, letterform meaning or browser-selected face claim follows.
_WANTED_CMAP_RANGES = (
    (0x20, 0x7E), (0xA0, 0x113), (0x116, 0x125),
    (0x127, 0x12B), (0x12E, 0x137), (0x139, 0x13E),
    (0x141, 0x148), (0x14C, 0x14D), (0x150, 0x165),
    (0x168, 0x17E), (0x186, 0x186), (0x189, 0x189),
    (0x18E, 0x18E), (0x192, 0x192), (0x1CD, 0x1D4),
    (0x1DD, 0x1DD), (0x1E6, 0x1E9), (0x1FE, 0x1FF),
    (0x201, 0x201), (0x218, 0x21B), (0x227, 0x229),
    (0x232, 0x233), (0x237, 0x237), (0x245, 0x245),
    (0x250, 0x252), (0x254, 0x254), (0x258, 0x259),
    (0x261, 0x261), (0x268, 0x268), (0x26F, 0x26F),
    (0x279, 0x279), (0x28C, 0x28E), (0x29E, 0x29E),
    (0x2B0, 0x2B0), (0x2B2, 0x2B3), (0x2B7, 0x2B8),
    (0x2BD, 0x2BD), (0x2C6, 0x2C7), (0x2D8, 0x2DD),
    (0x2E1, 0x2E3), (0x300, 0x304), (0x306, 0x308),
    (0x30A, 0x30C), (0x30F, 0x30F), (0x312, 0x312),
    (0x314, 0x314), (0x316, 0x317), (0x323, 0x328),
    (0x32C, 0x331), (0x335, 0x335), (0x1D43, 0x1D43),
    (0x1D47, 0x1D49), (0x1D4D, 0x1D4D), (0x1D4F, 0x1D50),
    (0x1D52, 0x1D52), (0x1D56, 0x1D58), (0x1D5B, 0x1D5B),
    (0x1D62, 0x1D65), (0x1D9C, 0x1D9C), (0x1DA0, 0x1DA0),
    (0x1DBB, 0x1DBB), (0x1E04, 0x1E05), (0x1E0C, 0x1E0F),
    (0x1E12, 0x1E13), (0x1E20, 0x1E21), (0x1E24, 0x1E25),
    (0x1E2A, 0x1E2B), (0x1E34, 0x1E4B), (0x1E5C, 0x1E5F),
    (0x1E62, 0x1E63), (0x1E6C, 0x1E71), (0x1E80, 0x1E85),
    (0x1E8E, 0x1E8F), (0x1E92, 0x1E97), (0x1EA0, 0x1EA1),
    (0x1EAC, 0x1EAD), (0x1EB6, 0x1EB9), (0x1EBC, 0x1EBD),
    (0x1EC6, 0x1EC7), (0x1ECA, 0x1ECD), (0x1ED8, 0x1ED9),
    (0x1EE4, 0x1EE5), (0x1EF2, 0x1EF5), (0x1EF8, 0x1EF9),
    (0x2000, 0x200D), (0x2012, 0x2015), (0x2018, 0x201A),
    (0x201C, 0x201E), (0x2020, 0x2023), (0x2025, 0x2026),
    (0x202F, 0x2033), (0x2039, 0x203B), (0x2042, 0x2044),
    (0x204E, 0x204E), (0x2051, 0x2051), (0x2060, 0x2060),
    (0x2070, 0x2071), (0x2074, 0x2079), (0x207F, 0x2089),
    (0x2090, 0x2093), (0x2095, 0x209C), (0x20A9, 0x20A9),
    (0x20AC, 0x20AC), (0x20DD, 0x20DE), (0x2103, 0x2103),
    (0x2109, 0x2109), (0x2122, 0x2122), (0x215B, 0x215E),
    (0x2190, 0x2199), (0x2212, 0x2212), (0x2248, 0x2248),
    (0x2260, 0x2260), (0x2460, 0x2468), (0x24B6, 0x24CF),
    (0x24D2, 0x24D2), (0x24EA, 0x24EA), (0x24FF, 0x24FF),
    (0x25A0, 0x25A2), (0x25CB, 0x25CB), (0x25CF, 0x25CF),
    (0x25E6, 0x25E6), (0x2605, 0x2606), (0x2661, 0x2661),
    (0x2665, 0x2665), (0x26A0, 0x26A0), (0x2713, 0x2713),
    (0x2717, 0x2717), (0x2776, 0x277E), (0x2780, 0x2788),
    (0x278A, 0x2792), (0x2C7C, 0x2C7C), (0x2E3A, 0x2E3B),
    (0x3000, 0x3000), (0x3008, 0x3011), (0x3014, 0x3015),
    (0x3131, 0x3164), (0x321C, 0x321C), (0xAC00, 0xD7A3),
    (0xFB00, 0xFB04), (0xFEFF, 0xFEFF), (0x107A5, 0x107A5),
    (0x1F130, 0x1F149), (0x1F150, 0x1F169), (0x1F170, 0x1F189),
    (0xF0000, 0xF0003), (0x100000, 0x100001), (0x100092, 0x100093),
    (0x100128, 0x10012B), (0x10012E, 0x100131), (0x10013E, 0x10013E),
    (0x100184, 0x100185), (0x1001FE, 0x1001FF), (0x1002B4, 0x1002B5),
    (0x1002C2, 0x1002C3), (0x100479, 0x100479),
)
_WANTED_CMAP_STARTS = tuple(a for a, _ in _WANTED_CMAP_RANGES)
_ROLE_WEIGHTS = (("display", 700), ("body", 400), ("emphasis", 700),
                 ("action", 700), ("label", 700))


@dataclass(frozen=True, slots=True)
class PackManifest:
    pack_id: str
    locale: str
    license_id: str
    format: str
    faces: tuple[Face, ...]
    files: tuple[Asset, ...]
    role_weights: tuple[tuple[str, int], ...]
    coverage_ranges: tuple[tuple[int, int], ...]
    source_commit: str | None = None
    # Upstream repository paths and blob IDs, in files order, when verified.
    source_files: tuple[tuple[str, str], ...] = ()


def get_font_pack_manifest(pack_id: str) -> PackManifest | None:
    """Resolve a fixed ID to immutable data; never search paths or remote files."""
    if pack_id == PACK_ID:
        return PackManifest(PACK_ID, PACK_LOCALE, LICENSE_ID, "truetype", FACES,
                            _REQUIRED, _ROLE_WEIGHTS, _COMMON_CMAP_RANGES)
    if pack_id == SPACE_PACK_ID:
        return PackManifest(SPACE_PACK_ID, PACK_LOCALE, LICENSE_ID, "truetype", _SPACE_FACES,
                            _SPACE_REQUIRED, _ROLE_WEIGHTS, _SPACE_CMAP_RANGES)
    if pack_id == BODONI_PACK_ID:
        return PackManifest(BODONI_PACK_ID, PACK_LOCALE, LICENSE_ID, "truetype", _BODONI_FACES,
                            _BODONI_REQUIRED, _ROLE_WEIGHTS, _BODONI_CMAP_RANGES)
    if pack_id == KO_PACK_ID:
        return PackManifest(KO_PACK_ID, KO_PACK_LOCALE, LICENSE_ID, "woff2", KO_FACES,
                            _KO_REQUIRED, _ROLE_WEIGHTS, _WANTED_CMAP_RANGES, _WANTED_COMMIT,
                            (("packages/wanted-sans/fonts/webfonts/variable/complete/woff2/WantedSansVariable.woff2",
                              "edca6ec90a39ee96ba1a8927fe5e624438ce22a6"),
                             ("OFL.txt", "de64d7050da4906548292a504c8da5ac04957a79")))
    return None


def _wanted_contains(codepoint: int) -> bool:
    index = bisect_right(_WANTED_CMAP_STARTS, codepoint) - 1
    return index >= 0 and codepoint <= _WANTED_CMAP_RANGES[index][1]


def font_pack_coverage(pack_id: str, text: str) -> str:
    """Measured scalar coverage for a known manifest, never normalize input.

    Korean modern precomposed syllables are all measured. Canonical Hangul
    Jamo (U+1100–11FF), and compatibility Jamo outside U+3131–3164, were
    measured absent. Private-use entries are measured mappings, not a claim
    about visual or semantic meaning. Unmeasured text may not be substituted.
    """
    if pack_id == PACK_ID:
        return common_cmap_coverage(text)
    if pack_id in (SPACE_PACK_ID, BODONI_PACK_ID):
        if any(0xAC00 <= ord(c) <= 0xD7A3 for c in text):
            return "known_missing"
        codepoints = _SPACE_CODEPOINTS if pack_id == SPACE_PACK_ID else _BODONI_CODEPOINTS
        if all(c in "\t\n\r" or ord(c) in codepoints for c in text):
            return "measured_codepoints"
        return "unmeasured"
    if pack_id != KO_PACK_ID:
        return "unmeasured"
    if any(0x1100 <= ord(c) <= 0x11FF or 0x3165 <= ord(c) <= 0x318E for c in text):
        return "known_missing"
    if all(c in "\t\n\r" or _wanted_contains(ord(c)) for c in text):
        return "measured_codepoints"
    return "unmeasured"


@dataclass(frozen=True, slots=True)
class AssetBytes:
    asset: Asset
    data: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class PackCheck:
    status: str
    reason: str
    files: tuple[AssetBytes, ...] = ()
    browser_loaded: str = "UNOBSERVED"
    browser_glyphs: str = "UNOBSERVED"


def _supports_anchored_open() -> bool:
    return (os.name == "posix" and hasattr(os, "O_NOFOLLOW") and
            hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NONBLOCK") and
            os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd and
            os.stat in os.supports_follow_symlinks)


def _directory(stack: ExitStack, part: str, parent: int | None = None) -> int:
    fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def _read_at(root_fd: int, asset: Asset) -> bytes:
    # Manifest paths, never paths supplied by the brief/model. Anchoring and
    # NOFOLLOW apply to directories as well as to the file being hashed.
    family, filename = asset.path.split("/")
    with ExitStack() as ctx:
        parent = _directory(ctx, family, root_fd)
        mode = os.stat(filename, dir_fd=parent, follow_symlinks=False).st_mode
        if not stat.S_ISREG(mode):
            raise ValueError("not_regular")
        fd = os.open(filename, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as src:
            info = os.fstat(src.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != asset.size:
                raise ValueError("size_or_type")
            data = src.read(asset.size + 1)
    if len(data) != asset.size or sha256(data).hexdigest() != asset.sha256:
        raise ValueError("digest_or_size")
    return data


def verify_font_pack(pack_id: str, root: Path | str | None, *, locale: str) -> PackCheck:
    """Return the selected manifest's full verified bytes or none.

    Absolute local operator-selected directory. Securely anchored local file
    reads are required; hosts without them report unavailable rather than
    silently following links. An unavailable embedded role is never replaced
    here by a system font (Korean system and research roles are independent).
    """
    manifest = get_font_pack_manifest(pack_id)
    if manifest is None or locale != manifest.locale:
        return PackCheck("unavailable", "unknown_pack_or_wrong_locale")
    if root is None:
        return PackCheck("unavailable", "pack_root_not_supplied")
    if not _supports_anchored_open():
        return PackCheck("unavailable", "anchored_local_read_unsupported")
    if not isinstance(root, (Path, str)):
        return PackCheck("unavailable", "invalid_root")
    path = Path(root)
    if (path.anchor != "/" or not 1 < len(path.parts) <= 128 or
            ".." in path.parts or "\x00" in str(path)):
        return PackCheck("unavailable", "invalid_root")
    label = "pack_root"
    try:
        with ExitStack() as stack:
            fd = _directory(stack, "/")
            for part in path.parts[1:]:
                fd = _directory(stack, part, fd)
            files = []
            for item in manifest.files:
                label = item.path
                files.append(AssetBytes(item, _read_at(fd, item)))
    except FileNotFoundError:
        return PackCheck("unavailable", "missing:" + label)
    except (OSError, ValueError):
        return PackCheck("unavailable", "invalid_or_unreadable:" + label)
    reason = ("three_faces_and_two_notices" if manifest.format == "truetype"
              else "one_variable_face_and_one_notice")
    return PackCheck("verified_pack_bytes", reason, tuple(files))

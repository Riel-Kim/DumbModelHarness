"""Local static formula CLI. No project execution, external media or overwrite."""
from __future__ import annotations

import argparse
import base64
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PurePosixPath
import stat
import struct
import sys
import tempfile

from . import catalog as formula_catalog, font_pack
from .catalog import plan
from .choice import FrozenPlan, MAX_SUBMISSION_BYTES, canonical_bytes, freeze_plan, resolve_choice
from .checks import static_check
from .compiler import compile_page
from .contract import (ContractError, MAX_JSON_BYTES, MAX_PIXELS, load_brief,
                       load_recipe, validate_brief, validate_recipe)
from .evaluation import semantic_check
from .font_css import FONT_PREFIX
from .project import MAX_SOURCE_BYTES, stage_project

MAX_JSON = MAX_JSON_BYTES
MAX_PAGE = 1024 * 1024
MAX_ASSET = 8 * 1024 * 1024
MAX_ASSETS = 24 * 1024 * 1024


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       indent=2, allow_nan=False) + "\n").encode("utf-8")


def _stamp(st: os.stat_result) -> tuple:
    return (st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns)


def _ident(st: os.stat_result) -> tuple:
    return (st.st_dev, st.st_ino, stat.S_IFMT(st.st_mode))


def _exists(path: Path) -> bool:
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _local_path(raw: str | Path) -> Path:
    raw_text = str(raw)
    if not raw_text or any(ord(ch) < 32 for ch in raw_text):
        raise ContractError("empty or invalid local path")
    p = Path(raw)
    if ".." in p.parts:
        raise ContractError("parent traversal is not an allowed local path")
    return p.absolute()


def _read_regular(path: Path, maximum: int) -> bytes:
    """Read bounded, ordinary local file; never follow final symlink."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
        raise ContractError(f"not an allowed regular file or exceeds byte cap: {path.name}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or _stamp(opened) != _stamp(before):
            raise ContractError("source file changed while opening")
        data = f.read(maximum + 1)
        if len(data) > maximum or len(data) != before.st_size:
            raise ContractError("source exceeded byte cap or changed while reading")
        if _stamp(os.fstat(f.fileno())) != _stamp(before):
            raise ContractError("source file changed while reading")
    if _stamp(path.lstat()) != _stamp(before):
        raise ContractError("source file changed during read")
    return data


def _pack_root(raw: str | Path) -> Path:
    p = _local_path(raw)
    if p.is_symlink() or not p.is_dir():
        raise ContractError("asset pack must be a real local directory")
    return p.resolve(strict=True)


def _asset_path(root: Path, rel: str) -> Path:
    p = PurePosixPath(rel)
    if (p.is_absolute() or len(p.parts) < 2 or p.parts[0] != "assets"
            or str(p) != rel or "\\" in rel or ":" in rel
            or "%" in rel or any(x in {".", ".."} or x.startswith(".") for x in p.parts)):
        raise ContractError("asset path must be canonical and under assets/")
    dest = root
    for part in p.parts:
        dest = dest / part
        if dest.is_symlink():
            raise ContractError("symlink in asset path is not allowed")
        dest.lstat()
    if not dest.resolve(strict=True).is_relative_to(root):
        raise ContractError("asset escapes pack root")
    return dest


def _raster_size(data: bytes, suffix: str) -> tuple[int, int]:
    """Conservative still-container/header check, not image decode certification."""
    def invalid():
        raise ContractError("unsupported, animated, or malformed raster asset")

    if suffix == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 45:
            invalid()
        pos, size, seen_data = 8, None, False
        while pos + 12 <= len(data):
            count = struct.unpack_from(">I", data, pos)[0]
            kind = data[pos + 4:pos + 8]
            end = pos + 12 + count
            if end > len(data):
                invalid()
            if pos == 8:
                if kind != b"IHDR" or count != 13:
                    invalid()
                size = struct.unpack_from(">II", data, pos + 8)
            elif kind == b"IHDR":
                invalid()
            if kind in {b"acTL", b"fcTL", b"fdAT"}:
                invalid()
            if kind == b"IDAT":
                seen_data = True
            if kind == b"IEND":
                if count != 0 or end != len(data) or not seen_data or size is None:
                    invalid()
                return size
            pos = end
        invalid()

    if suffix in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            invalid()
        pos, size = 2, None
        sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
               0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
        while pos < len(data):
            if data[pos] != 0xFF:
                invalid()
            while pos < len(data) and data[pos] == 0xFF:
                pos += 1
            if pos >= len(data):
                invalid()
            code = data[pos]
            pos += 1
            if code == 0xDA:
                if size is None:
                    invalid()
                return size
            if code in {0, 0xD8, 0xD9, *range(0xD0, 0xD8)}:
                invalid()
            if code == 1:
                continue
            if pos + 2 > len(data):
                invalid()
            count = struct.unpack_from(">H", data, pos)[0]
            if count < 2 or pos + count > len(data):
                invalid()
            if code in sof:
                if count < 8 or size is not None:
                    invalid()
                height, width = struct.unpack_from(">HH", data, pos + 3)
                size = (width, height)
            pos += count
        invalid()

    if suffix == ".webp":
        if (len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP"
                or struct.unpack_from("<I", data, 4)[0] + 8 != len(data)):
            invalid()
        pos, canvas, picture = 12, None, None
        while pos + 8 <= len(data):
            kind = data[pos:pos + 4]
            count = struct.unpack_from("<I", data, pos + 4)[0]
            start, end = pos + 8, pos + 8 + count
            if end + (count & 1) > len(data):
                invalid()
            if kind in {b"ANIM", b"ANMF"}:
                invalid()
            if kind == b"VP8X":
                if count != 10 or canvas is not None or data[start] & 0x02:
                    invalid()
                canvas = (int.from_bytes(data[start + 4:start + 7], "little") + 1,
                          int.from_bytes(data[start + 7:start + 10], "little") + 1)
            if kind == b"VP8 ":
                if count < 10 or picture is not None or data[start] & 1 or data[start + 3:start + 6] != b"\x9d\x01\x2a":
                    invalid()
                picture = (int.from_bytes(data[start + 6:start + 8], "little") & 0x3FFF,
                           int.from_bytes(data[start + 8:start + 10], "little") & 0x3FFF)
            if kind == b"VP8L":
                if count < 5 or picture is not None or data[start] != 0x2F:
                    invalid()
                bits = int.from_bytes(data[start + 1:start + 5], "little")
                picture = ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
            pos = end + (count & 1)
        if pos != len(data) or picture is None or (canvas is not None and canvas != picture):
            invalid()
        return picture
    invalid()


class _Images(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images: list[dict[str, str | None]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            keys = [key for key, _ in attrs]
            if len(keys) != len(set(keys)):
                raise ContractError("duplicate image attributes in generated page")
            self.images.append(dict(attrs))


def _used_images(brief: dict, html: str) -> dict[str, dict]:
    parser = _Images()
    parser.feed(html)
    parser.close()
    inventory = {item["id"]: item for item in brief["assets"]}
    used: dict[str, dict] = {}
    for image in parser.images:
        asset = inventory.get(image.get("data-asset-id"))
        if asset is None or image.get("src") != asset["path"]:
            raise ContractError("generated image is not exactly an allowed brief asset")
        rel = asset["path"]
        if rel in used and used[rel] != asset:
            raise ContractError("ambiguous generated asset path")
        used[rel] = asset
    return used


def _read_assets(root: Path, used: dict[str, dict]) -> tuple[dict[str, bytes], list[dict]]:
    output: dict[str, bytes] = {}
    identities: list[dict] = []
    total = 0
    for rel, meta in sorted(used.items()):
        data = _read_regular(_asset_path(root, rel), min(MAX_ASSET, MAX_ASSETS - total))
        total += len(data)
        if total > MAX_ASSETS:
            raise ContractError("aggregate asset byte cap exceeded")
        width, height = _raster_size(data, PurePosixPath(rel).suffix.lower())
        if (not 1 <= width <= 16384 or not 1 <= height <= 16384
                or width * height > MAX_PIXELS
                or (width, height) != (meta["width"], meta["height"])):
            raise ContractError("asset header dimensions do not match approved metadata")
        output[rel] = data
        identities.append({"path": rel, "id": meta["id"], "sha256": _sha(data),
                           "bytes": len(data), "width": width, "height": height})
    return output, identities


def _font_payload(brief, root):
    """Return immutable captured files and a local byte-identity receipt, or no pack."""
    selected = brief["constraints"].get("font_pack")
    if selected is None:
        if root is not None:
            raise ContractError("--font-pack-root requires an opted-in brief")
        return {}, None
    # Select only the declared local manifest and matching locale, before
    # any root access. No font lookup or fallback. verify_font_pack requires
    # an absolute root, securely anchored reads and all pinned faces/notices.
    manifest = font_pack.get_font_pack_manifest(selected)
    if manifest is None or manifest.pack_id != selected or manifest.locale != brief["locale"]:
        raise ContractError("local font pack unavailable: unknown_pack_or_wrong_locale")
    result = font_pack.verify_font_pack(selected, root, locale=brief["locale"])
    if result.status != "verified_pack_bytes":
        raise ContractError("local font pack unavailable: " + result.reason)
    expected = manifest.files
    if (not expected or len(result.files) != len(expected)
            or tuple(item.asset for item in result.files) != expected
            or any(type(item.data) is not bytes or len(item.data) != item.asset.size
                   or _sha(item.data) != item.asset.sha256 for item in result.files)):
        raise ContractError("verified font pack did not return the exact complete manifest bytes")
    files = {FONT_PREFIX + file.asset.path: file.data for file in result.files}
    if len(files) != len(expected):
        raise ContractError("verified font pack has duplicate manifest paths")
    record = {"pack_id": manifest.pack_id, "license_id": manifest.license_id,
              "files": [{"path": FONT_PREFIX + file.asset.path,
                         "bytes": file.asset.size, "sha256": file.asset.sha256}
                        for file in result.files],
              "verified_pack_bytes": True, "coverage": "measured_codepoints",
              "browser_loaded": "UNOBSERVED", "browser_glyphs": "UNOBSERVED"}
    return files, record


def _recheck_font_payload(brief, root, captured):
    if _font_payload(brief, root) != captured:
        raise ContractError("approved font pack changed during operation")


def _output_font_root(brief, directory):
    return directory / FONT_PREFIX.rstrip("/") if "font_pack" in brief["constraints"] else None


def _load_inputs(brief_raw, recipe_raw):
    bp, rp = _local_path(brief_raw), _local_path(recipe_raw)
    bbytes, rbytes = _read_regular(bp, MAX_JSON), _read_regular(rp, MAX_JSON)
    brief = load_brief(bp)
    recipe = load_recipe(rp, brief)
    originals = (bp, rp, bbytes, rbytes)

    def verify():
        if _read_regular(bp, MAX_JSON) != bbytes or _read_regular(rp, MAX_JSON) != rbytes:
            raise ContractError("brief or recipe changed during operation")

    verify()
    return brief, recipe, originals, verify


def _canonical(brief, recipe):
    html = compile_page(brief, recipe)
    if not isinstance(html, str):
        raise ContractError("compiler did not return HTML text")
    page = html.encode("utf-8")
    if len(page) > MAX_PAGE:
        raise ContractError("generated page exceeds byte cap")
    result = static_check(brief, recipe, html)
    return html, page, result


def _output_target(raw) -> Path:
    p = _local_path(raw)
    if p.name in {"", ".", ".."} or _exists(p):
        raise ContractError("output must be a fresh nonexisting directory")
    parent = p.parent
    if not parent.is_dir() or parent.resolve(strict=True) != parent:
        raise ContractError("output parent must exist and have no symlink or alias components")
    return p


def _remove_owned(path: Path, token: tuple, directory=False) -> None:
    """Best-effort cleanup only our still-identical files or empty directories."""
    try:
        st = path.lstat()
        if directory:
            if _ident(st) == token:
                path.rmdir()
        elif _stamp(st) == token:
            path.unlink()
    except OSError:
        pass


def _write_new(path: Path, data: bytes) -> tuple:
    """Exclusive file create; never replace an existing path."""
    with path.open("xb") as f:
        try:
            f.write(data)
            f.flush()
            token = _stamp(os.fstat(f.fileno()))
        except BaseException:
            token = _stamp(os.fstat(f.fileno()))
            f.close()
            _remove_owned(path, token)
            raise
    return token


def _publish(stage: Path, out: Path, files: dict[str, bytes], receipt: bytes, verify_sources,
             verify_candidate=None) -> None:
    """Stage first, reserve final directory exclusively; receipt is last.
    Portable no-overwrite, not atomic crash recovery/concurrent-reader isolation.
    """
    owned_dirs: list[tuple[Path, tuple]] = []
    owned_files: list[tuple[Path, tuple]] = []
    out.mkdir(mode=0o700, exist_ok=False)
    owned_dirs.append((out, _ident(out.lstat())))
    try:
        ordered = sorted(files, key=lambda s: (s == "index.html", s))
        dirs = {p for rel in ordered for p in PurePosixPath(rel).parents if str(p) != "."}
        for rel in sorted(dirs, key=lambda p: (len(p.parts), str(p))):
            d = out.joinpath(*rel.parts)
            d.mkdir(mode=0o700, exist_ok=False)
            owned_dirs.append((d, _ident(d.lstat())))
        for rel in ordered:
            data = _read_regular(stage / rel, max(MAX_ASSET, MAX_PAGE))
            if data != files[rel]:
                raise ContractError("staged artifact changed before publication")
            dst = out / rel
            owned_files.append((dst, _write_new(dst, data)))
            if _read_regular(dst, max(MAX_ASSET, MAX_PAGE)) != data:
                raise ContractError("published artifact readback mismatch")
        verify_sources()
        if verify_candidate is not None:
            verify_candidate()
        if _read_regular(stage / "receipt.json", MAX_JSON) != receipt:
            raise ContractError("staged receipt changed")
        receipt_path = out / "receipt.json"
        owned_files.append((receipt_path, _write_new(receipt_path, receipt)))
        if _read_regular(receipt_path, MAX_JSON) != receipt:
            raise ContractError("published receipt readback mismatch")
    except BaseException:
        for path, token in reversed(owned_files):
            _remove_owned(path, token)
        for path, token in reversed(owned_dirs):
            _remove_owned(path, token, directory=True)
        raise


def _ordered_asset_identities(recipe, identities):
    # Distinct files, not a claim about perceptual uniqueness or ownership.
    if (recipe["adjacent"]["layout"] == "ordered_stream"
            and (len(identities) != 3 or len({a["sha256"] for a in identities}) != 3)):
        raise ContractError("ordered instructions require three distinct stage image file identities")


def _build(args):
    out = _output_target(args.out)
    brief, recipe, originals, verify_inputs = _load_inputs(args.brief, args.recipe)
    font_capture = _font_payload(brief, args.font_pack_root)
    font_files, fonts = font_capture
    html, page, check = _canonical(brief, recipe)
    if check.get("static_status") != "pass":
        return {"status": "fail", "stage": "static_check", "static": check,
                "rendered": "UNOBSERVED", "verified_delivery": False}, 1

    used = _used_images(brief, html)
    root = _pack_root(args.assets if args.assets is not None else originals[0].parent)
    files, identities = _read_assets(root, used)
    _ordered_asset_identities(recipe, identities)
    files.update(font_files)
    files["index.html"] = page

    def verify_sources():
        verify_inputs()
        again, ids = _read_assets(root, used)
        if ids != identities or any(again[rel] != files[rel] for rel in again):
            raise ContractError("approved local asset bytes changed during build")
        _recheck_font_payload(brief, args.font_pack_root, font_capture)

    def verify_candidate():
        _recheck_font_payload(brief, _output_font_root(brief, out), font_capture)

    verify_sources()
    record = {"schema": "dmh.build.receipt.v1", "brief_id": brief["id"],
              "brief_sha256": _sha(originals[2]), "recipe_sha256": _sha(originals[3]),
              "page": {"path": "index.html", "bytes": len(page), "sha256": _sha(page)},
              "assets": identities, "static_status": "pass", "rendered": "UNOBSERVED",
              "verified_delivery": False, "source_writes_performed": False,
              "source_comparison": "brief_recipe_and_referenced_assets_equal_before_receipt_publication",
              "asset_validation": "static_container_header_and_declared_dimensions_only"}
    if fonts is not None:
        record["fonts"] = fonts
        record["source_comparison"] = "brief_recipe_referenced_assets_and_fonts_equal_before_receipt_publication"
    receipt = _json_bytes(record)
    with tempfile.TemporaryDirectory(prefix=".dmh-stage-", dir=out.parent) as td:
        stage = Path(td)
        for rel, data in files.items():
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            _write_new(dst, data)
        _write_new(stage / "receipt.json", receipt)
        _publish(stage, out, files, receipt, verify_sources,
                 verify_candidate if fonts is not None else None)
    outcome = {"status": "static_pass_render_unobserved", "static": check,
               "output": str(out), "page": record["page"], "assets": identities,
               "receipt_sha256": _sha(receipt), "rendered": "UNOBSERVED",
               "verified_delivery": False}
    if fonts is not None:
        outcome["fonts"] = fonts
    return outcome, 0


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate key in output receipt")
        result[key] = value
    return result


def _receipt_status(path, brief, originals, page, assets, fonts=None):
    rp = path.parent / "receipt.json"
    if not _exists(rp):
        return {"status": "UNOBSERVED", "reason": "no build receipt; canonical-source check only"}
    raw = _read_regular(rp, MAX_JSON)
    rec = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    if not isinstance(rec, dict) or (rec.get("schema") != "dmh.build.receipt.v1"
            or rec.get("brief_id") != brief["id"] or rec.get("brief_sha256") != _sha(originals[2])
            or rec.get("recipe_sha256") != _sha(originals[3])
            or rec.get("page") != {"path": path.name, "bytes": len(page), "sha256": _sha(page)}
            or rec.get("assets") != assets or rec.get("static_status") != "pass"
            or rec.get("rendered") != "UNOBSERVED" or rec.get("verified_delivery") is not False):
        raise ContractError("build receipt does not bind this exact brief/recipe/page/used assets")
    if ((fonts is None and "fonts" in rec)
            or (fonts is not None and ("fonts" not in rec
                or _json_bytes(rec["fonts"]) != _json_bytes(fonts)))):
        raise ContractError("build receipt does not bind this exact verified font pack")
    return {"status": "PASS", "sha256": _sha(raw), "basis": "local receipt consistency, not signature"}


def _unobserved(reason):
    return {"status": "UNOBSERVED", "errors": [], "warnings": [reason],
            "observations": {}, "capability": "UNOBSERVED"}


def _check(args):
    brief, recipe, originals, verify_inputs = _load_inputs(args.brief, args.recipe)
    html, expected, expected_check = _canonical(brief, recipe)
    path = _local_path(args.page)
    actual = _read_regular(path, MAX_PAGE)
    # Do not render arbitrary HTML as if it were a v1 generated page.
    if expected_check.get("static_status") != "pass" or actual != expected:
        return {"status": "fail", "reason": "page is not the exact statically admitted canonical compiler output",
                "canonical_page_match": actual == expected, "static": expected_check,
                "rendered": "UNOBSERVED", "verified_delivery": False}, 1
    used = _used_images(brief, html)
    root = _pack_root(path.parent)
    asset_bytes, assets = _read_assets(root, used)
    _ordered_asset_identities(recipe, assets)
    font_root = _output_font_root(brief, root)
    font_capture = _font_payload(brief, font_root)
    fonts = font_capture[1]
    receipt = _receipt_status(path, brief, originals, actual, assets, fonts)

    def verify():
        verify_inputs()
        if _read_regular(path, MAX_PAGE) != actual:
            raise ContractError("candidate page changed during check")
        again, ids = _read_assets(root, used)
        if again != asset_bytes or ids != assets:
            raise ContractError("candidate assets changed during check")
        _recheck_font_payload(brief, font_root, font_capture)
        if _receipt_status(path, brief, originals, actual, assets, fonts) != receipt:
            raise ContractError("candidate receipt changed during check")

    verify()
    runtime = _unobserved("browser disabled by --browser none")
    if args.browser == "auto" and recipe["adjacent"]["layout"] == "ordered_stream":
        runtime = _unobserved("ordered stream native browser qualification is held")
    elif args.browser == "auto" and fonts is not None:
        # Do not launch the old raster-only adapter for a new font profile.
        # A later separately qualified adapter must observe natural loaded
        # aliases and role weights before browser admission can be enabled.
        runtime = _unobserved("native font browser qualification not enabled in this stage")
    elif args.browser == "auto":
        try:
            from .browser import browser_check
        except ImportError:
            runtime = _unobserved("optional supported browser adapter unavailable")
        else:
            runtime = browser_check(path, backend="auto", brief=brief, recipe=recipe)
            if not isinstance(runtime, dict) or runtime.get("status") not in {"PASS", "FAIL", "UNOBSERVED"}:
                runtime = _unobserved("browser adapter returned no qualified status")
            elif runtime.get("status") == "PASS" and (runtime.get("page_sha256") != _sha(actual)
                                                       or runtime.get("rendered") != "OBSERVED"):
                reported = runtime
                runtime = _unobserved("browser PASS lacked matching observed canonical artifact evidence")
                runtime["adapter_report"] = reported
    verify()
    state = runtime["status"]
    outcome = {"status": "static_pass_render_pass" if state == "PASS" else
               ("fail" if state == "FAIL" else "static_pass_render_unobserved"),
               "static": expected_check, "canonical_page_match": True,
               "asset_validation": "static_container_header_and_declared_dimensions_only",
               "receipt": receipt, "browser": runtime, "rendered": runtime.get("rendered", "UNOBSERVED"),
               "render_status": state,
               "human_quality": "UNOBSERVED", "verified_delivery": False}
    if fonts is not None:
        outcome["fonts"] = fonts
    return outcome, (0 if state == "PASS" else 1 if state == "FAIL" else 3)


def _catalog_profile_capture(args, requirement_path):
    """Capture one exact installed extension/base for explicit controller opt-in."""
    profile = getattr(args, "catalog_profile", None)
    if profile is None:
        return None
    if profile == formula_catalog.GALLERY_PROFILE:
        source, schema, label = (formula_catalog.GALLERY_CATALOG,
                                 "dmh.catalog.intro_gallery_rail_extension.v1", "gallery")
    elif profile == formula_catalog.ORDERED_PROFILE:
        source, schema, label = (formula_catalog.ORDERED_CATALOG,
                                 "dmh.catalog.ordered_stream_extension.v1", "ordered stream")
    else:
        raise ContractError("unsupported installed catalog profile")
    if requirement_path is None:
        raise ContractError(label + " catalog profile requires explicit --requirements")
    (raw, base), verify = _read_inputs(((source, formula_catalog.MAX_CATALOG_BYTES),
                                       (formula_catalog.DEFAULT_CATALOG, formula_catalog.MAX_CATALOG_BYTES)))
    extension = _strict_json(raw)
    if (type(extension) is not dict
            or extension.get("schema") != schema
            or extension.get("base_sha256") != _sha(base)
            or extension["base_sha256"] != formula_catalog._GALLERY_BASE_SHA256):
        raise ContractError(label + " catalog: installed extension/base identity differs")
    formula_catalog.load_catalog(source)  # fixed schema and pinned base
    verify()
    return source, _sha(raw), verify, profile


def _catalog_frame_context(frame, captured):
    profile = frame.source_plan.get("catalog_profile")
    expected = captured[3] if captured is not None else None
    if profile != expected:
        raise ContractError("repeat the exact frozen --catalog-profile")
    if captured is not None and frame.catalog_sha256 != captured[1]:
        raise ContractError("frozen catalog extension identity differs")


def _plan(args):
    requirement_path, whole_id = _requirement_paths(args)
    profile_capture = _catalog_profile_capture(args, requirement_path)
    catalog_path = (profile_capture[0] if profile_capture is not None else
                    None if args.catalog is None else _local_path(args.catalog))
    if requirement_path is None:
        path = _local_path(args.brief)
        before = _read_regular(path, MAX_JSON)
        brief = load_brief(path)
        font_capture = _font_payload(brief, args.font_pack_root)
        result = plan(brief, catalog_path=catalog_path)
        if _read_regular(path, MAX_JSON) != before:
            raise ContractError("brief changed during planning")
    else:
        (b, q), verify = _read_inputs(((args.brief, MAX_JSON), (requirement_path, MAX_JSON)))
        brief = validate_brief(_strict_json(b))
        requirements = _requirement_data(q)
        font_capture = _font_payload(brief, args.font_pack_root)
        result = plan(brief, catalog_path=catalog_path, requirements=requirements,
                      whole_hero_asset_id=whole_id)
        verify()
    _recheck_font_payload(brief, args.font_pack_root, font_capture)
    if requirement_path is not None:
        verify()
    if profile_capture is not None:
        if result.get("catalog_profile") != profile_capture[3]:
            raise ContractError("planned catalog profile differs")
        profile_capture[2]()
    elif result.get("catalog_profile") == formula_catalog.ORDERED_PROFILE:
        raise ContractError("ordered instructions require explicit installed --catalog-profile")
    return result, 0 if requirement_path is None or result["choices"] else 3


# Controller-only transport, not a signature or an artifact to send to the actor.
_FRAME_SCHEMA = "dmh.choice_frame_file.v1"
_BYTE_FIELDS = ("brief_bytes", "plan_bytes", "packet_bytes", "source_plan_bytes")
_HASH_FIELDS = ("catalog_sha256", "brief_sha256", "plan_sha256", "packet_sha256",
                "source_plan_sha256", "eligibility_sha256", "identity_sha256")
_COMPONENT_LIMIT = 256 * 1024
_FRAME_LIMIT = 2 * 1024 * 1024


def _strict_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ContractError("duplicate JSON key")
            result[key] = value
        return result

    def nonfinite(_):
        raise ContractError("nonfinite JSON value")

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite)
    except (UnicodeError, RecursionError) as exc:
        raise ContractError("invalid or excessively nested UTF-8 JSON") from exc


def _requirement_paths(args):
    """Controller opt-in only; a missing file is not implicit requirements."""
    path = getattr(args, "requirements", None)
    whole = getattr(args, "whole_hero_asset_id", None)
    if path is None and whole is not None:
        raise ContractError("whole hero requires explicit --requirements")
    return path, whole


def _requirement_data(raw):
    data = _strict_json(raw)
    if type(data) is not dict:
        raise ContractError("requirements: expected one explicit JSON object")
    return data


def _encode_frame(frame):
    fields = {key: base64.b64encode(getattr(frame, key)).decode("ascii") for key in _BYTE_FIELDS}
    fields.update({key: getattr(frame, key) for key in _HASH_FIELDS})
    return _json_bytes({"schema": _FRAME_SCHEMA, **fields, "eligibility_mode": frame.eligibility_mode,
                        "eligible_choice_ids": list(frame.eligible_choice_ids)})


def _decode_frame(raw):
    obj = _strict_json(raw)
    keys = {"schema", "eligible_choice_ids", "eligibility_mode", *_BYTE_FIELDS, *_HASH_FIELDS}
    if type(obj) is not dict or set(obj) != keys or obj["schema"] != _FRAME_SCHEMA:
        raise ContractError("invalid frozen controller frame schema or fields")
    fields = {}
    for key in _BYTE_FIELDS:
        value = obj[key]
        if type(value) is not str or len(value) > 4 * ((_COMPONENT_LIMIT + 2) // 3):
            raise ContractError("invalid frozen frame bytes")
        decoded = base64.b64decode(value, validate=True)
        if (not decoded or len(decoded) > _COMPONENT_LIMIT
                or base64.b64encode(decoded).decode("ascii") != value
                or type(_strict_json(decoded)) is not dict):
            raise ContractError("expected canonical base64 containing one UTF-8 JSON object")
        fields[key] = decoded
    for key in _HASH_FIELDS:
        value = obj[key]
        if type(value) is not str or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ContractError("invalid frozen frame SHA-256")
        fields[key] = value
    ids, mode = obj["eligible_choice_ids"], obj["eligibility_mode"]
    if (mode not in ("all", "explicit") or type(ids) is not list or len(ids) > 5
            or any(type(s) is not str or not 0 < len(s) <= 128 for s in ids)
            or len(set(ids)) != len(ids)):
        raise ContractError("invalid frozen eligible choice roster")
    return FrozenPlan(**fields, eligible_choice_ids=tuple(ids), eligibility_mode=mode)


def _read_inputs(specs):
    captured = [(_local_path(p), limit) for p, limit in specs]
    raw = [_read_regular(p, limit) for p, limit in captured]

    def verify():
        if any(_read_regular(p, limit) != data for (p, limit), data in zip(captured, raw)):
            raise ContractError("input changed during operation")

    return raw, verify


def _publish_file(raw_path, data, verify):
    """Atomically reveal one complete new file; fail if a hard link is unavailable.

    Use a caller-controlled ordinary parent. Do not overwrite a racing creator or
    fall back to a replacing rename. No cross-process authenticity/durability claim.
    """
    out = _local_path(raw_path)
    if (_exists(out) or not out.name or not out.parent.is_dir()
            or out.parent.resolve(strict=True) != out.parent):
        raise ContractError("output must be a fresh file in a real existing directory")
    fd, name = tempfile.mkstemp(prefix=".dmh-publish-", dir=out.parent)
    tmp = Path(name)
    token = None
    published = False
    try:
        with os.fdopen(fd, "wb") as handle:
            try:
                if handle.write(data) != len(data):
                    raise OSError("short output write")
                handle.flush()
            finally:
                token = _stamp(os.fstat(handle.fileno()))
        if _read_regular(tmp, len(data)) != data:
            raise ContractError("staged file readback mismatch")
        verify()
        os.link(tmp, out)
        published = True
        if _stamp(out.lstat()) != token or _read_regular(out, len(data)) != data:
            raise ContractError("published file readback mismatch")
        verify()
    except BaseException:
        if published and token is not None:
            _remove_owned(out, token)
        raise
    finally:
        if token is not None:
            _remove_owned(tmp, token)


def _palette(args):
    """Stdout-only optional report; explicit inputs, no default asset discovery."""
    from .palette import suggest_palettes

    art_args = (args.assets, args.asset_id, args.expected_sha256)
    if args.theme_roles is not None:
        if any(x is not None for x in art_args):
            raise ContractError("palette: explicit owner roles cannot be combined with art sampling options")
        (b, roles), verify = _read_inputs(((args.brief, MAX_JSON), (args.theme_roles, MAX_JSON)))
        brief = validate_brief(_strict_json(b))
        theme = _strict_json(roles)
        if type(theme) is not dict:
            raise ContractError("palette: explicit owner roles require a JSON object")
        result = suggest_palettes(brief, theme_roles=theme)
    else:
        if any(x is not None for x in art_args) and not all(x is not None for x in art_args):
            raise ContractError("palette: art sampling requires explicit --assets, --asset-id and --expected-sha256")
        (b,), verify = _read_inputs(((args.brief, MAX_JSON),))
        brief = validate_brief(_strict_json(b))
        if args.assets is None:
            # No media lookup: the pure helper reports missing selection or
            # no permitted media, rather than guessing a colour or path.
            result = suggest_palettes(brief)
        else:
            result = suggest_palettes(brief, asset_root=_local_path(args.assets),
                                      asset_id=args.asset_id, expected_sha256=args.expected_sha256)
    verify()
    # Exact canonical UTF-8 report, distinct from actor packet/delivery.
    return canonical_bytes(result), (0 if result["status"] in ("available", "explicit_theme") else 3)


def _palette_approval(brief, raw):
    """Read a controller-only report+approval receipt; rebind exact selection."""
    from .palette_selection import build_palette_selection, validate_palette_selection

    receipt = _strict_json(raw)
    if (type(receipt) is not dict or set(receipt) != {"schema", "selection", "report"}
            or receipt["schema"] != "dmh.palette_approval_input.v1"):
        raise ContractError("palette: invalid controller approval receipt schema or fields")
    selection = validate_palette_selection(brief, receipt["selection"])
    if canonical_bytes(selection) != canonical_bytes(receipt["selection"]):
        raise ContractError("palette: controller approval selection is not normalized")
    rebuilt = build_palette_selection(brief, receipt["report"], selection["ids"],
                                       default_id=selection["default_id"])
    if canonical_bytes(rebuilt) != canonical_bytes(selection):
        raise ContractError("palette: controller approval selection/report binding mismatch")
    return rebuilt


def _freeze(args):
    requirement_path, whole_id = _requirement_paths(args)
    profile_capture = _catalog_profile_capture(args, requirement_path)
    specs = [(args.brief, MAX_JSON)]
    if args.palette_selection is not None:
        specs.append((args.palette_selection, MAX_JSON))
    if requirement_path is not None:
        specs.append((requirement_path, MAX_JSON))
    raw, verify = _read_inputs(specs)
    brief = validate_brief(_strict_json(raw[0]))
    font_capture = _font_payload(brief, args.font_pack_root)
    options = {"eligible_choice_ids": args.eligible}
    if profile_capture is not None:
        options["catalog_path"] = profile_capture[0]
    if args.palette_selection is not None:
        options["palette_selection"] = _palette_approval(brief, raw[1])
    if requirement_path is not None:
        options.update(requirements=_requirement_data(raw[-1]), whole_hero_asset_id=whole_id)
    frame = freeze_plan(brief, **options)
    _catalog_frame_context(frame, profile_capture)
    if requirement_path is not None and not frame.eligible_choice_ids:
        raise ContractError("requirements: no eligible static-prequalified choices; no frame created")

    def verify_all():
        verify()
        _recheck_font_payload(brief, args.font_pack_root, font_capture)
        if profile_capture is not None:
            profile_capture[2]()
    encoded = _encode_frame(frame)
    if len(encoded) > _FRAME_LIMIT:
        raise ContractError("controller frame exceeds transport limit")
    _publish_file(args.frame_out, encoded, verify_all)
    # Exact canonical packet bytes without a platform newline; send the brief separately.
    return frame.packet_bytes, 0


def _resolve(args):
    requirement_path, whole_id = _requirement_paths(args)
    profile_capture = _catalog_profile_capture(args, requirement_path)
    specs = [(args.brief, MAX_JSON), (args.frame, _FRAME_LIMIT),
             (args.raw_response, MAX_SUBMISSION_BYTES)]
    if requirement_path is not None:
        specs.append((requirement_path, MAX_JSON))
    raw, verify = _read_inputs(specs)
    b, f, r = raw[:3]
    frame = _decode_frame(f)
    _catalog_frame_context(frame, profile_capture)
    options = ({"requirements": _requirement_data(raw[-1]), "whole_hero_asset_id": whole_id}
               if requirement_path is not None else {})
    try:
        recipe = resolve_choice(validate_brief(_strict_json(b)), frame, r, **options)
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError) as exc:
        raise ContractError("malformed controller frame structure") from exc
    def verify_all():
        verify()
        if profile_capture is not None:
            profile_capture[2]()

    candidate = _json_bytes(recipe)
    _publish_file(args.recipe_out, candidate, verify_all)
    return {"status": "recipe_resolved", "frame_identity_sha256": frame.identity_sha256,
            "response_sha256": _sha(r), "recipe_sha256": _sha(candidate),
            "verified_delivery": False}, 0


def _evaluate(args):
    (b, r, h), verify = _read_inputs(((args.brief, MAX_JSON), (args.requirements, MAX_JSON),
                                      (args.html, MAX_PAGE)))
    result = semantic_check(_strict_json(b), h.decode("utf-8"), _strict_json(r))
    verify()
    return result, {"pass": 0, "fail": 1, "UNKNOWN": 3}[result["static_status"]]


def _stage_region(args):
    (b, r, s), verify = _read_inputs(((args.brief, MAX_JSON), (args.recipe, MAX_JSON),
                                      (args.source, MAX_SOURCE_BYTES)))
    brief = validate_brief(_strict_json(b))
    recipe = validate_recipe(_strict_json(r), brief)
    if "font_pack" in brief["constraints"]:
        raise ContractError("marker staging does not support native font packs")
    staged = stage_project(s, expected_source_sha256=args.expected_source_sha256,
                           brief=brief, recipe=recipe)
    _publish_file(args.candidate_out, staged.candidate, verify)
    return {"status": "candidate_staged_not_applied", "scope": staged.receipt.to_dict(),
            "candidate_file_created": True, "assets_copied": False,
            "rendered": "UNOBSERVED", "verified_delivery": False}, 0


def _intake(args):
    """Explicit caller-supplied intake; no discovery or model-generated copy."""
    from dataclasses import asdict
    from .intake import IntakeBinding, inspect_intake

    supplied = [("partial", args.partial)]
    supplied += [(key, path) for key, path in (
        ("requirements", args.requirements), ("asset_identities", args.asset_identities),
        ("approval", args.approval)) if path is not None]
    raw, verify = _read_inputs(tuple((path, MAX_JSON) for _, path in supplied))
    inputs = {key: _strict_json(data) for (key, _), data in zip(supplied, raw)}
    for key, value in inputs.items():
        kind = list if key == "asset_identities" else dict
        if type(value) is not kind:
            raise ContractError("intake: wrong supplied JSON type for " + key)
    approval = None
    if "approval" in inputs:
        value = inputs["approval"]
        required = {"brief_sha256", "requirements_sha256", "asset_identities_sha256",
                    "context_sha256", "identity_sha256"}
        if set(value) != required:
            raise ContractError("intake: approval must be the exact approved binding object")
        for key, digest in value.items():
            if digest is None and key in {"requirements_sha256", "context_sha256"}:
                continue
            if type(digest) is not str or len(digest) != 64 or any(
                    ch not in "0123456789abcdef" for ch in digest):
                raise ContractError("intake: malformed approval digest")
        approval = IntakeBinding(**value)
    result = inspect_intake(inputs["partial"], origin=args.origin,
                            requirements=inputs.get("requirements"),
                            asset_identities=inputs.get("asset_identities"),
                            context_sha256=args.context_sha256, approval=approval)
    output_sha = None
    if result.status == "ready" and args.brief_out is not None:
        candidate = canonical_bytes(result.brief)
        if result.binding is None or _sha(candidate) != result.binding.brief_sha256:
            raise ContractError("intake: ready brief differs from its binding")
        _publish_file(args.brief_out, candidate, verify)
        output_sha = _sha(candidate)
    else:
        verify()
    receipt = asdict(result)
    receipt.update(
        origin=args.origin,
        input_sha256={key: _sha(data) for (key, _), data in zip(supplied, raw)},
        brief_file_created=output_sha is not None, brief_file_sha256=output_sha,
        approval_authenticated="UNOBSERVED", asset_files="UNOBSERVED",
        rendered="UNOBSERVED", verified_delivery=False,
    )
    return receipt, (0 if result.status == "ready" else
                     1 if result.status == "refused" else 3)


def _repair_start(args):
    from .repair_local import start_local
    return start_local(args.brief, args.frame, args.requirements, args.run_dir,
                       asset_root=args.assets, font_pack_root=args.font_pack_root,
                       mode=args.mode, max_attempts=args.max_attempts,
                       whole_hero_asset_id=getattr(args, "whole_hero_asset_id", None)), 0


def _repair_step(args):
    from .repair_local import step_local
    result = step_local(args.run, args.raw_response, run_id=args.run_id,
                        attempt=args.attempt, attempt_token=args.attempt_token,
                        whole_hero_asset_id=getattr(args, "whole_hero_asset_id", None))
    status = result["status"]
    code = 0 if status in ("STATIC_ONLY", "RENDER_PASS") else (1 if status in ("NO_CANDIDATE", "FAILED") else 3)
    return result, code


def _emit(result):
    if type(result) is bytes:  # exact UTF-8 packet; StringIO path for embedding.
        stream = getattr(sys.stdout, "buffer", None)
        if stream is None:
            sys.stdout.write(result.decode("utf-8"))
        else:
            stream.write(result)
    else:
        print(_json_bytes(result).decode("utf-8"), end="")


def _add_whole_hero_option(parser):
    parser.add_argument("--whole-hero-asset-id",
                        help="exact controller-approved whole-image hero ID, if bound by the frame")


def _add_requirements_options(parser):
    parser.add_argument("--requirements", help="exact local owner/common requirements JSON")
    _add_whole_hero_option(parser)


def _add_catalog_profile_option(parser):
    parser.add_argument("--catalog-profile", choices=(formula_catalog.GALLERY_PROFILE, formula_catalog.ORDERED_PROFILE),
                        help="explicit installed profile; requires/repeat --requirements")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m dmh",
        description="Plan, build and check bounded local static formula pages.")
    subs = parser.add_subparsers(dest="command", required=True)
    planning = subs.add_parser("plan", help="show compatible formula choices, no output writes")
    planning.add_argument("brief")
    catalog_options = planning.add_mutually_exclusive_group()
    catalog_options.add_argument("--catalog")
    _add_catalog_profile_option(catalog_options)
    planning.add_argument("--font-pack-root", help="absolute local root for the opted-in pack only")
    _add_requirements_options(planning)
    palette = subs.add_parser("palette", help="optional local art palette report; available=0, unavailable=3")
    palette.add_argument("brief")
    palette.add_argument("--assets", help="explicit local pack root for the declared art only")
    palette.add_argument("--asset-id", help="one declared brief asset ID")
    palette.add_argument("--expected-sha256", help="explicit expected raster SHA-256")
    palette.add_argument("--theme-roles", help="explicit complete local owner palette JSON; no art sampling")
    build = subs.add_parser("build", help="write a fresh static candidate; does not verify rendering")
    build.add_argument("brief")
    build.add_argument("recipe")
    build.add_argument("--out", required=True)
    build.add_argument("--assets", help="local pack root containing assets/; defaults to brief parent")
    build.add_argument("--font-pack-root", help="absolute local root for the opted-in pack only")
    check = subs.add_parser("check", help="verify canonical artifact and optional supported browser status")
    check.add_argument("brief")
    check.add_argument("recipe")
    check.add_argument("--page", required=True)
    check.add_argument("--browser", choices=("auto", "none"), default="none")
    freeze = subs.add_parser("freeze", help="save a private controller frame; stdout is only the actor packet")
    freeze.add_argument("brief", help="shared brief; supply the actor this separately")
    freeze.add_argument("--frame-out", required=True, help="fresh controller-only file (never send to actor)")
    freeze.add_argument("--eligible", nargs="+", metavar="ID", help="offer these exact plan IDs only")
    freeze.add_argument("--font-pack-root", help="absolute local root for the opted-in pack only")
    freeze.add_argument("--palette-selection", help="controller-only approved selection+report JSON receipt")
    _add_requirements_options(freeze)
    _add_catalog_profile_option(freeze)
    resolve = subs.add_parser("resolve", help="resolve one raw response against a trusted local frozen frame")
    resolve.add_argument("brief")
    resolve.add_argument("frame")
    resolve.add_argument("raw_response")
    resolve.add_argument("--recipe-out", required=True, help="fresh recipe file; no fallback or repair")
    _add_requirements_options(resolve)
    _add_catalog_profile_option(resolve)
    evaluate = subs.add_parser("evaluate", help="common static semantics only: pass=0, failed/refused=1, parse/I/O=2, unknown=3")
    evaluate.add_argument("brief")
    evaluate.add_argument("requirements")
    evaluate.add_argument("html")
    stage = subs.add_parser("stage-region", help="write a separate candidate and print scope receipt; never apply")
    stage.add_argument("brief")
    stage.add_argument("recipe")
    stage.add_argument("--source", required=True)
    stage.add_argument("--expected-source-sha256", required=True)
    stage.add_argument("--candidate-out", required=True, help="fresh candidate file; no assets copied")
    intake = subs.add_parser("intake", help="inspect supplied owner data; ready=0, refused=1, pending=3")
    intake.add_argument("partial", help="bounded local partial brief JSON")
    intake.add_argument("--origin", required=True, choices=("owner", "proposal"),
                        help="controller-declared origin; not authenticated by DMH")
    intake.add_argument("--requirements", help="explicit local common requirements JSON")
    intake.add_argument("--asset-identities", help="controller-supplied logical identity array; no file discovery")
    intake.add_argument("--context-sha256", help="controller-supplied context digest")
    intake.add_argument("--approval", help="separately approved exact binding object JSON")
    intake.add_argument("--brief-out", help="optional fresh canonical brief file, ready only")
    repair_start = subs.add_parser("repair-start", help="prequalify a fresh private local run, no model or source apply")
    repair_start.add_argument("brief")
    repair_start.add_argument("frame")
    repair_start.add_argument("requirements")
    repair_start.add_argument("--run-dir", required=True, help="fresh controller-only directory")
    repair_start.add_argument("--assets", help="explicit local pack root for offered media")
    repair_start.add_argument("--font-pack-root", help="absolute local root for the opted-in pack only")
    repair_start.add_argument("--mode", choices=("static_only", "supported_render"), default="static_only",
                              help="native observation is held in this local repair stage")
    repair_start.add_argument("--max-attempts", type=int, choices=(1, 2), default=2)
    _add_whole_hero_option(repair_start)
    repair_step = subs.add_parser("repair-step", help="consume one local response in a current private run")
    repair_step.add_argument("run")
    repair_step.add_argument("raw_response")
    repair_step.add_argument("--run-id", required=True)
    repair_step.add_argument("--attempt", required=True, type=int, choices=(1, 2))
    repair_step.add_argument("--attempt-token", required=True)
    _add_whole_hero_option(repair_step)
    args = parser.parse_args(argv)
    try:
        commands = {"plan": _plan, "palette": _palette, "build": _build, "check": _check, "freeze": _freeze,
                    "resolve": _resolve, "evaluate": _evaluate, "stage-region": _stage_region, "intake": _intake,
                    "repair-start": _repair_start, "repair-step": _repair_step}
        result, code = commands[args.command](args)
        _emit(result)
        return code
    except (ContractError, OSError, ValueError, UnicodeError) as exc:
        output = sys.stderr if args.command in ("freeze", "repair-start", "repair-step") else sys.stdout
        print(_json_bytes({"status": "fail", "error": str(exc), "rendered": "UNOBSERVED",
                           "verified_delivery": False}).decode("utf-8"), end="", file=output)
        return 2

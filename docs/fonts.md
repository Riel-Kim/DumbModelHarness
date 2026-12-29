# Optional local fonts

The default system-font recipes do not require font files, network access or font installation. A caller may explicitly opt into one original, local font pack by setting `constraints.font_pack` in the brief. The compiler requests that fixed pack’s typography-role aliases with declared fallback stacks; a model cannot change the selected pack. Actual selected face and glyph identity remain unobserved. English and Korean profiles are distinct.

| Pack | Locale | Display / body | Approved role weights | File availability |
| --- | --- | --- | --- | --- |
| `en_fraunces_dm` | `en` | Fraunces / DM Sans (static TrueType) | 700 display; 400/700 body and emphasis | Bundled |
| `en_space_dm` | `en` | Space Grotesk / DM Sans (static TrueType) | 700 display; 400/700 body and emphasis | Exact operator-supplied originals |
| `en_bodoni_dm` | `en` | Bodoni Moda / DM Sans (static TrueType) | 700 display; 400/700 body and emphasis | Exact operator-supplied originals |
| `ko_wanted_variable` | `ko` | Wanted Sans Variable (WOFF2) | 400 and 700 | Bundled |

The bundled Fraunces/DM Sans and Wanted files and their family-specific SIL OFL 1.1 notices are in `font-packs/`. They are not covered by the project's MIT code license. Space Grotesk and Bodoni Moda use separately supplied exact original static display faces and notices; the new files are not bundled. All English profiles are pinned to inspected original static font artifact bytes; the upstream project links identify the families, not a verified upstream build of those exact bytes. Wanted Sans is pinned to official commit `02c9b822349c188ada95f9e2d90c2ed18f853235`. The fixed manifest records byte counts, SHA-256 values, exact roles and measured codepoint coverage. No font files are modified, subsetted, or installed on the operating system. The repository marks these original files and notices as non-text for Git checkout purposes so newline conversion does not alter the pinned bytes.

The measured common repertoires of Fraunces/DM Sans, Space Grotesk/DM Sans and Bodoni Moda/DM Sans contain 378, 402 and 377 Unicode scalar values respectively (the latter two include a carriage-return mapping that is not visible ink). The Korean pack has 12,032 mapped scalars including all 11,172 precomposed modern Hangul syllables. This is not a claim about shaping, glyph selection or all Unicode. Canonical decomposed Hangul Jamo is not supported by this Korean pack. Static admission refuses unsupported or unmeasured supplied copy without altering it or silently choosing another profile. Runtime browser font fallback can still occur and is not proof of the requested pack. A caller may explicitly choose a new system-font brief instead.

For a brief that explicitly chooses a bundled pack, supply an **absolute** root pointing to `font-packs/` when running `plan`, `freeze` or `build`. For either additional English profile, supply an absolute operator-owned local pack root containing the same pinned DM Sans files and notice under `dm-sans/`, plus the selected display font and its exact original notice:

- Space Grotesk: `space-grotesk/SpaceGrotesk_700Bold.ttf` and `space-grotesk/OFL.txt`.
- Bodoni Moda: `bodoni-moda/BodoniModa_700Bold.ttf` and `bodoni-moda/OFL.txt`.

The fixed sizes and SHA-256 identities in `dmh/font_pack.py` must match every supplied file. The exact static display faces and their font notices are available from the [pinned Expo Google Fonts distribution](https://github.com/expo/google-fonts/tree/2b452f47b1d4766654eb45ff90c0e89960f0f039/font-packages): `@expo-google-fonts/space-grotesk@0.4.1` and `@expo-google-fonts/bodoni-moda@0.4.2`. All four pinned GitHub file payloads were verified byte-for-byte against the inspected local files. The snapshot identifies the distributor, not a verified original foundry build. The package code is MIT; the fonts and their notices are OFL-1.1. Keep each exact `LICENSE_FONT` file (renamed locally to `OFL.txt`); do not copy from the rendered text view or normalize its newlines.

Optional manual setup for these two display families, from the repository root. The example creates a separate local pack directory; retain its path for subsequent commands. Execute the download commands for either or both families. The harness itself never downloads, executes a package installer or installs fonts.

```sh
PACK_ROOT="$(mktemp -d)"
PACK_ROOT="$(cd "$PACK_ROOT" && pwd -P)"
REV=2b452f47b1d4766654eb45ff90c0e89960f0f039
BASE="https://raw.githubusercontent.com/expo/google-fonts/$REV/font-packages"
mkdir -p "$PACK_ROOT/dm-sans" "$PACK_ROOT/space-grotesk" "$PACK_ROOT/bodoni-moda"
cp font-packs/dm-sans/DMSans_400Regular.ttf "$PACK_ROOT/dm-sans/"
cp font-packs/dm-sans/DMSans_700Bold.ttf "$PACK_ROOT/dm-sans/"
cp font-packs/dm-sans/OFL.txt "$PACK_ROOT/dm-sans/"

# Optional Space Grotesk display family:
curl --fail --location --proto '=https' --proto-redir '=https' "$BASE/space-grotesk/700Bold/SpaceGrotesk_700Bold.ttf" --output "$PACK_ROOT/space-grotesk/SpaceGrotesk_700Bold.ttf"
curl --fail --location --proto '=https' --proto-redir '=https' "$BASE/space-grotesk/LICENSE_FONT" --output "$PACK_ROOT/space-grotesk/OFL.txt"

# Optional Bodoni Moda display family:
curl --fail --location --proto '=https' --proto-redir '=https' "$BASE/bodoni-moda/700Bold/BodoniModa_700Bold.ttf" --output "$PACK_ROOT/bodoni-moda/BodoniModa_700Bold.ttf"
curl --fail --location --proto '=https' --proto-redir '=https' "$BASE/bodoni-moda/LICENSE_FONT" --output "$PACK_ROOT/bodoni-moda/OFL.txt"
printf 'Pack root: %s\n' "$PACK_ROOT"
```

Alternatively, use the pinned GitHub links to download the [Space Grotesk Bold face](https://github.com/expo/google-fonts/blob/2b452f47b1d4766654eb45ff90c0e89960f0f039/font-packages/space-grotesk/700Bold/SpaceGrotesk_700Bold.ttf) and [notice](https://github.com/expo/google-fonts/blob/2b452f47b1d4766654eb45ff90c0e89960f0f039/font-packages/space-grotesk/LICENSE_FONT), or [Bodoni Moda Bold face](https://github.com/expo/google-fonts/blob/2b452f47b1d4766654eb45ff90c0e89960f0f039/font-packages/bodoni-moda/700Bold/BodoniModa_700Bold.ttf) and [notice](https://github.com/expo/google-fonts/blob/2b452f47b1d4766654eb45ff90c0e89960f0f039/font-packages/bodoni-moda/LICENSE_FONT), in raw form and save them under the exact paths above. The file payloads were checked using GitHub's contents API at the pinned commit, rather than by executing the shell download commands.

Validate the selected packs before using them. This example checks both; remove the unused pack ID from the tuple if you prepared only one. Verification is offline: it checks all expected file sizes and SHA-256 digests and fails if a file is missing or different.

```sh
python - "$PACK_ROOT" <<'PY'
import sys
from dmh.font_pack import verify_font_pack

for pack in ("en_space_dm", "en_bodoni_dm"):
    result = verify_font_pack(pack, sys.argv[1], locale="en")
    if result.status != "verified_pack_bytes":
        raise SystemExit(f"{pack}: {result.reason}")
    for file in result.files:
        if file.asset.path.endswith("OFL.txt"):
            if b"SIL OPEN FONT LICENSE Version 1.1" not in file.data:
                raise SystemExit(f"{pack}: missing OFL notice")
        print(pack, file.asset.path, file.asset.size, file.asset.sha256)
PY
```

Supply this absolute root to `plan`, `freeze` and `build` for a brief that explicitly chooses `en_space_dm` or `en_bodoni_dm`. If the exact pack is unavailable, use one of the bundled packs or a separately chosen no-pack brief instead; do not silently change font identity. The examples below use the bundled English pack:

```sh
python -m dmh plan examples/reading-guide.fonted.brief.json --font-pack-root "$(pwd)/font-packs"
python -m dmh freeze examples/reading-guide.fonted.brief.json --font-pack-root "$(pwd)/font-packs" --frame-out frame.json > actor-packet.json
python -m dmh resolve examples/reading-guide.fonted.brief.json frame.json response.json --recipe-out selected.json
python -m dmh build examples/reading-guide.fonted.brief.json selected.json --font-pack-root "$(pwd)/font-packs" --out candidate
python -m dmh check examples/reading-guide.fonted.brief.json selected.json --page candidate/index.html --browser none
```

Use new paths for the frame, recipe and candidate directory. The absolute-root example assumes a POSIX shell. The existing anchored file-reading implementation is supported only where the required POSIX operations exist; an unsupported environment refuses this opt-in rather than weakening file custody. On such a host the ordinary no-pack workflow remains independent.

The build copies only the selected exact font and license files into the new candidate's `fonts/` directory and re-verifies them. The source pack is not modified. An explicit pack is not currently supported inside marker-bounded project staging. A fonted page may pass static checks and exact pack identity while individual natural face loading, actual glyph selection and delivery remain unobserved. The current CLI intentionally does not qualify a fonted native browser run. Use actual supported render observations separately.

The explicit paired gallery rail remains limited to the previously qualified Fraunces/DM Sans and Wanted profiles; the new optional English display variants do not extend that eligibility.

A runnable sample uses the existing reading-guide copy: the examples above, followed by the controller's actor response. Alternatively, build the provided `examples/reading-guide.fonted.recipe.json` directly.

For same-task direct-versus-harness comparisons, give both arms the identical local font files, locked copy and canonical CSS declaration. The new common fonted scope is explicit: `scope.artifact = "single_static_html_with_local_rasters_and_pinned_fonts"`, `scope.shared_static_profile = "static-local-raster-font-r1"`, and `scope.font_pack = "<exact selected id>"`. Existing raster-only scope is unchanged. A static profile is not a browser security admission or font-load certificate.

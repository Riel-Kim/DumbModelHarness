# Optional local fonts

The default system-font recipes do not require font files, network access or font installation. A caller may explicitly opt into one original, local font pack by setting `constraints.font_pack` in the brief. The compiler requests that fixed pack’s typography-role aliases with declared fallback stacks; a model cannot change the selected pack. Actual selected face and glyph identity remain unobserved. English and Korean profiles are distinct.

| Pack | Locale | Display / body | Approved role weights |
| --- | --- | --- | --- |
| `en_fraunces_dm` | `en` | Fraunces / DM Sans (static TrueType) | 700 display; 400/700 body and emphasis |
| `ko_wanted_variable` | `ko` | Wanted Sans Variable (WOFF2) | 400 and 700 |

The original files and their family-specific SIL OFL 1.1 notices are in `font-packs/`. They are not covered by the project's MIT code license. The English pair is pinned to inspected original static font artifact bytes; the upstream project links identify the families, not a verified upstream build of those exact bytes. Wanted Sans is pinned to official commit `02c9b822349c188ada95f9e2d90c2ed18f853235`. The fixed manifest records byte counts, SHA-256 values, exact roles and measured codepoint coverage. No font files are modified, subsetted, or installed on the operating system. The repository marks these original files and notices as non-text for Git checkout purposes so newline conversion does not alter the pinned bytes.

The current English pack's measured common repertoire contains 378 Unicode scalar values; the Korean pack has 12,032 mapped scalars including all 11,172 precomposed modern Hangul syllables. This is not a claim about shaping, glyph selection or all Unicode. Canonical decomposed Hangul Jamo is not supported by this Korean pack. Static admission refuses unsupported or unmeasured supplied copy without altering it or silently choosing another profile. Runtime browser font fallback can still occur and is not proof of the requested pack. A caller may explicitly choose a new system-font brief instead.

For a brief that explicitly chooses a pack, supply an **absolute** root pointing to `font-packs/` when running `plan`, `freeze` or `build`:

```sh
python -m dmh plan examples/reading-guide.fonted.brief.json --font-pack-root "$(pwd)/font-packs"
python -m dmh freeze examples/reading-guide.fonted.brief.json --font-pack-root "$(pwd)/font-packs" --frame-out frame.json > actor-packet.json
python -m dmh resolve examples/reading-guide.fonted.brief.json frame.json response.json --recipe-out selected.json
python -m dmh build examples/reading-guide.fonted.brief.json selected.json --font-pack-root "$(pwd)/font-packs" --out candidate
python -m dmh check examples/reading-guide.fonted.brief.json selected.json --page candidate/index.html --browser none
```

Use new paths for the frame, recipe and candidate directory. The absolute-root example assumes a POSIX shell. The existing anchored file-reading implementation is supported only where the required POSIX operations exist; an unsupported environment refuses this opt-in rather than weakening file custody. On such a host the ordinary no-pack workflow remains independent.

The build copies only the selected exact font and license files into the new candidate's `fonts/` directory and re-verifies them. The source pack is not modified. An explicit pack is not currently supported inside marker-bounded project staging. A fonted page may pass static checks and exact pack identity while individual natural face loading, actual glyph selection and delivery remain unobserved. The current CLI intentionally does not qualify a fonted native browser run. Use actual supported render observations separately.

A runnable sample uses the existing reading-guide copy: the examples above, followed by the controller's actor response. Alternatively, build the provided `examples/reading-guide.fonted.recipe.json` directly.

For same-task direct-versus-harness comparisons, give both arms the identical local font files, locked copy and canonical CSS declaration. The new common fonted scope is explicit: `scope.artifact = "single_static_html_with_local_rasters_and_pinned_fonts"`, `scope.shared_static_profile = "static-local-raster-font-r1"`, and `scope.font_pack = "<exact selected id>"`. Existing raster-only scope is unchanged. A static profile is not a browser security admission or font-load certificate.

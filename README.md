# DumbModelHarness

A design-formula harness for smaller coding models. The aim is to help a limited model produce original, well-composed landing pages through measured design relationships, compatible choices and rendered feedback, rather than a longer style prompt.

**Status: first executable research prototype.** The current slice freezes compatible choices, resolves a bounded recipe, compiles fresh static HTML/CSS, and checks or stages the result without overwriting original source. It is not yet a validated Luna Low improvement or a full frontend agent. See [issue #177](https://github.com/Riel-Kim/DumbModelHarness/issues/177) and [the roadmap](ROADMAP.md).

## Quick start

Python 3.11 or newer. The core uses the standard library; no model API is needed to try this example.

```sh
python -m dmh plan examples/reading-guide.brief.json
python -m dmh build examples/reading-guide.brief.json examples/reading-guide.recipe.json --out example-output
python -m dmh check examples/reading-guide.brief.json examples/reading-guide.recipe.json --page example-output/index.html --browser none
python -m unittest discover -s tests -v
```

Open the generated `example-output/index.html` in your browser. Use a **new** output directory on each build. The last check intentionally exits with code 3 when static checks pass but browser observation is unavailable or disabled. It does not report delivered/verified design quality.

An optional browser adapter can be used via `--browser auto` if Playwright and its supported Chromium are already installed and usable in your environment. The adapter does not install a browser, disable its sandbox, or silently substitute another renderer. Its native launch was **not qualified** in the development environment; a successful compile or a simulated browser unit test is not a successful runtime measurement.

## How it works

- **Brief:** approved copy, actual local actions, evidence records and authorized raster assets. Optional [structured intake](docs/intake.md) identifies missing owner decisions and binds exact controller-supplied content and evidence before producing a fresh locked brief; it does not infer approval from prose.
- **Plan / freeze:** several compatible, distinct layout/role choices. With explicit `--requirements`, the planner checks compiled defaults against production and common static gates before retaining at most five choices. A controller freezes eligible choices and exposes only the actor packet. Selection does not score beauty or observe rendering.
- **Resolve:** a model selects an offered ID and can supply eligible bounded overrides. The controller validates the brief-bound response against its original frame, including any bound requirements and explicit whole-hero image ID, and rechecks requirement-aware overrides; no automatic fallback. A recipe contains the region variants, geometry knobs, palette, typography and treatments.
- **Compile:** fresh semantic HTML/CSS, scoped styles, responsive flow and local links. No model-authored JavaScript or downloaded page code.
- **Check / evaluate:** canonical output checks and an independent shared task-semantic static evaluator for direct and harness artifacts. The optional browser adapter reports actual observation or explicit unobserved status.
- **Stage region:** create a separate replacement candidate for two authorized markers in an exact source byte string. The original source and other files are not applied or copied.

The current compiler implements centered, asymmetric split and wide-raster intro-panorama heroes, with optional compiler-owned fold and weave ornaments in centered/split composition and ruled ledger, evidence grid and split adjacent layouts; it uses locale-aware system font stacks by default. Optional [original local font packs](docs/fonts.md) provide Fraunces + DM Sans for English and Wanted Sans Variable for Korean, each with the original OFL notice. [Font research](research/fonts.json) also records other free web-typeface candidates, not installed font availability. The evidence catalog tracks additional mechanisms without activating them as untested layouts. [Approved subject-aware palettes](docs/palettes.md) are an optional controller feature, using explicit sampled local art or exact supplied colors; they do not choose what is beautiful automatically.

For a controller-driven choice or a marker-bounded static source candidate, see [the local workflow](docs/workflow.md). Ornaments are opt-in decorative material geometry with no invented copy or media promises; the caller or actor chooses a supported technique only when it suits the topic. The [bounded local repair workflow](docs/repair.md) runs up to two explicitly supplied responses through fresh build and independent static checks, preserving the prior evidence and original inputs. It is not an in-place editor, arbitrary application merger, model API, or open-ended autonomous loop. The controller owns the trusted frame and explicit scope; the caller must review and apply any candidate separately.

## Evidence, not claims

We screened 209 candidate entries; 188 received appearance ratings, including partial evidence. Thirty original study pages passed bounded independent AI visual review of selected desktop hero/adjacent states and our own narrow CSS-viewport paths. We recorded 61 raw technique candidates, decomposed into reusable geometry, treatment and behavior families. These counts do not mean 61 implemented or qualified formulas.

For the first prototype, 82 local tests passed, including simulated or unavailable-browser cases. A development matrix of 448 inputs produced 1,656 contract-admitted recipes which compiled deterministically and passed static checks. Two new original development pages and a long Korean text stress case were visually inspected in a managed desktop/narrow preview; the native automated browser adapter was unobserved. These are engineering and bounded design-study observations, not human ratings, device/accessibility certification, or evidence that a model produces better designs.

The choice/panorama slice had 146 local host tests. The opt-in ornament slice added 23 tests, for 169. The palette and font implementation passed 279 local tests with the exact packs and optional decoder present; a standard-library-only run with the packs executed 272 and skipped seven optional decoder tests. The local repair controller adds 22 tests. The optional structured intake controller and CLI add 13 tests (314 local tests with exact packs and optional decoder). Requirement-aware selection and bounded repair integration add 21 tests, for 335 local tests with those same dependencies. An actual public-example control refused one out-of-roster response and admitted one replacement through static checks, without applying source or observing rendering; this was controller engineering, not a model benchmark. The English font profile and a separate Korean font proof were exercised through actual managed desktop/intermediate/narrow views; integrated Korean desktop/narrow views were also inspected. These bounded AI observations distinguish local bytes, computed typography requests and natural font-set observations from individual face/glyph identity, which remains unobserved. Native automated font rendering is intentionally not qualified by this release. Two new synthetic no-image pages use original curved weave and fold geometry; bounded managed desktop/intermediate/narrow checks assess their layout and copy separately from visual craft. Separate managed previews observed two new original wide-media pages and one synthetic marker-bounded integration, but did not qualify native browser launch or arbitrary project integration. Two exploratory same nominal Luna Low task pairs had first-attempt shared static acceptance for the harness and direct output initially required semantic review with zero hard errors, then one factual correction each; all four final artifacts passed that static gate. Direct output on one task was visually more expressive in nonblind exploratory AI review; on the other it cropped much more of the supplied media. Human preference and held-out improvement remain unestablished. These development comparisons are not a benchmark or a token-savings claim.

Reference materials, recreated study pages, and generated development images are not distributed. Public references are for observation and analysis; elements and third-party licenses retain their own rights. The MIT license covers this project's authored material; the bundled unmodified font files retain their own family-specific SIL OFL 1.1 notices.

## Contributing

Keep changes small, reproducible and evidence-backed. Start from the roadmap. Report failed or unobserved checks, preserve original inputs, and distinguish static acceptance, measured rendering, visual preference, and model performance.

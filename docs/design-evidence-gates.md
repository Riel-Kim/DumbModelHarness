# Design-formula evidence gates

This is a status audit of the first executable slice, not a claim that the
reference study, visual quality, or Luna Low uplift has been independently
verified. It implements the order in [issue #177](https://github.com/Riel-Kim/DumbModelHarness/issues/177):
**reproduce a reference -> derive transferable formulas -> compose for a new
brief -> observe the result -> compare the same small model**. Keep reference
reconstruction accuracy separate from quality of a new composition.

## What the current pipeline actually does

| Stage | Current implementation | Evidence boundary |
| --- | --- | --- |
| Reference research | `research/reference-preparation.json` reports 209 candidate keys, 30 selected original studies and 61 raw technique candidates. `catalog/formulas.json` records study IDs, selected measurements and proposed parameter intervals. | The repository does not include a per-study reference/recreation comparison, capture identity, rights decision or reviewer-verifiable measurement trail. These may exist privately; the counts alone cannot establish fidelity or the validity of every proposed interval. The reported studies cover selected desktop hero/adjacent states, not exact full-site or reference-mobile parity. |
| Formula application | `dmh/catalog.py` validates the catalog, selects up to five compatible candidate recipes, and prequalifies explicit requirements against compiled static markup. `dmh/choice.py` binds the offered packet and typed overrides; `dmh/compiler.py` emits canonical HTML/CSS. A gallery rail is an explicitly selected, fixed-ratio pair, not an arbitrary reusable cross-product. | Structural eligibility and choice diversity do not rank visual quality or prove that a formula transfers to another subject. The ordinary default theme in `dmh/catalog.py` uses two fixed light/dark role maps; sampled palette alternatives require separate approval. Catalog study IDs are labels, not links to independently inspectable evidence records. |
| Browser observation | `dmh/browser.py` has an opt-in local Chromium adapter for exact canonical static output, fixed profiles, geometry, visibility, solid-color contrast and action checks. `dmh/cli.py` returns `UNOBSERVED` when the browser is unavailable/disabled and holds the native browser path for selected font packs. | A compile or a simulated browser unit test is not a measured render. Even `PASS` on these predicates is not optical similarity, typography correctness on all devices, or aesthetic approval. No qualified automated browser observation of the complete current fonted workflow is recorded in the repository. |
| Repair and project use | `dmh/repair.py` can validate bound browser receipts and suggest typed geometry directions. `dmh/repair_local.py` actually calls `check` with `browser="none"` even in `supported_render` mode; it accepts separately supplied actor responses and preserves attempt receipts. `dmh/project.py` stages a candidate for an authorized marker pair in one static HTML file. | The runnable local loop does **not** see a render or call Luna itself. It cannot close a render-diagnose-repair loop, apply the candidate to an arbitrary frontend project, or assert verified delivery. Do not bypass the held native path or silently substitute another renderer. |
| Model comparison | The frozen four-task pilot on issue #177 reported common static acceptance of 0/4 direct and 3/4 harness after allowed replacement. | No matched pair reached the preregistered common render gate; verified delivery was 0/4 for both arms. Provider token usage was unavailable. Static admission is evidence about protocol/coverage, not evidence of visual uplift, human preference, or frontier-level quality. |

The font/asset custody, exact content and failure boundaries already built are
useful for a constrained prototype. Preserve them. The risk is **optimizing
selection and adding more layouts while the reference-to-formula and
render-to-quality links remain unmeasured**. An overly narrow compiler can
improve static pass rates by excluding interesting designs without making
outputs more beautiful.

## Next work, in dependency order

1. **Make one reference-to-formula trace reviewable.** Choose a reference with
   permission to study it and an original recreation (or a separately licensed
   substitute where exact media is unavailable). Pin source identity/date,
   permitted uses, target browser/viewport/state, local asset/font identities,
   and the independently authored reconstruction. Record reference and
   reconstruction captures with the same conditions, region-level geometry,
   typography, color-role and responsive differences, and a reviewer verdict.
   Distinguish *unreproducible media*, *unobserved state*, *failed fidelity* and
   *matched within the stated slice*. Where rights prevent publishing captures,
   keep them in a restricted review bundle with recorded access/provenance; the
   public record can carry redacted numeric observations, bounds, reviewer and
   outcome, but must say when outsiders cannot reproduce it. Do not commit
   reference HTML, screenshots, logos or assets without permission. Gate:
   another reviewer can inspect the permitted evidence and reproduce the
   measurements for the stated slice; otherwise the formula is provisional.
2. **Demonstrate transfer, not copying.** Link a formula's study IDs to the
   evidence above. State which measurements are observed and which knob ranges
   are hypotheses. Apply the formula to a new subject with different approved
   copy and assets; independently compare two supported parameter combinations
   and a theme/palette transition at desktop and narrow widths. Record
   incompatibilities and aesthetics separately from static failures. A fixed
   gallery ratio may be a valid *specialized* formula; do not claim it proves
   general recombination. Gate: the new compositions preserve the brief and
   pass actual rendered constraints, while a blind reviewer finds them useful
   and distinguishable from the reference. Failed variants remain in the
   denominator; revise or disable a proposed range when it fails.
3. **Qualify and connect actual observation to repair.** First verify the
   opt-in browser adapter against representative canonical pages, fonts,
   assets, missing-browser and clipped/overlapping controls in a supported
   environment, without weakening the sandbox. Then route the exact observed
   candidate receipt to the existing controller and map a diagnosed failure to
   a permitted knob or refusal; never infer taste from a geometry predicate.
   Gate: one observed failing candidate is corrected and re-rendered within a
   bounded attempt budget, and an unavailable or incomplete observation cannot
   become a pass. Keep `supported_render` held until that evidence exists.
4. **Only then test the product claim.** Preregister new briefs and stopping
   rules. Compare the same identified Luna Low directly, with a public design
   skill if applicable, and through the harness using identical facts, assets,
   tools and total model/time budgets. Report all attempts, protocol failures,
   refusals, unknowns, render admission, and independent blind human judgments
   of composition, relevance, originality and usability. Report reference
   reconstruction fidelity separately, plus human curation/formula-authoring
   costs and provider-attested usage (or `unknown`). A stronger model used for
   curation or judging is a separately disclosed input, not hidden Luna work.
   Gate: repeatable improvement in **rendered, usable output** on new briefs,
   not just static acceptance; otherwise diagnose the failure or stop expanding.

The first supported product scope remains a standalone static hero plus adjacent
section. The marker-bounded HTML candidate is a separate, narrower existing-page
integration. Framework migration, full-site reproduction, native browser
certification across devices, originality certification, and production delivery
are **not** implied by this plan. A future rollout must independently qualify
those scopes rather than relabeling this slice.

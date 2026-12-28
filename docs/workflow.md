# Local controller workflow

Use Python 3.11+ from the repository root. The compiler takes only approved copy, local raster metadata and a typed recipe. No model API or browser is necessary for these static steps.

1. Prepare a brief using the example schema and freeze eligible plan IDs. The controller must determine which choices respect actual required media and other owner constraints; the catalog alone does not infer requirements from prose.

   ```sh
   python -m dmh freeze examples/reading-guide.brief.json --frame-out frame.json > actor-packet.json
   ```

   Give the actor the same approved brief and the packet, **not** the controller frame. Preserve the frame locally and use a new frame path each time. The actor returns a single JSON object, for example for this brief's first offered choice:

   ```json
   {"choice_id":"p1","overrides":{}}
   ```

2. Save that exact response as `response.json` and resolve it, then build a fresh output:

   ```sh
   python -m dmh resolve examples/reading-guide.brief.json frame.json response.json --recipe-out selected.json
   python -m dmh build examples/reading-guide.brief.json selected.json --out candidate
   python -m dmh evaluate examples/reading-guide.brief.json examples/reading-guide.requirements.json candidate/index.html
   ```

   If the owner explicitly sets `constraints.allow_ornament` to true, compatible plans may offer a decorative hero (independent of raster permission). Use the packet's offered semantic ornament knobs only: form fold/weave, relief contour/layered, repeats 3–5; all artwork is compiler-owned, with no raw geometry, added claims or external assets. A text-only brief without this opt-in follows the existing choices.

   The optional overrides are limited to the packet's typed domains; all other fields are locked. A response is resolved afresh against the original choice, not cumulatively. Refusal leaves the destination uncreated. The common evaluator checks supplied semantic roles and bounded static markup without consulting the recipe. An exit code of 0 is static acceptance only (1 = failed or refused (including invalid brief/requirements), 2 = parse / I/O, 3 = unknown or review required). It is not an HTML sanitizer, a runtime execution admission, or a proof of visibility, accessibility or visual quality. Inspect an actual render separately.

3. For an existing, explicitly authorized UTF-8 static HTML file, mark a single replaceable region in the body or a simple, explicitly balanced div/section container, not inside an existing main using these exact comments:
   
   ```html
   <!-- dmh:region:start -->
   <p>Existing region.</p>
   <!-- dmh:region:end -->
   ```

   Supply the independently recorded SHA-256 of the full original bytes. For example:

   ```sh
   python -m dmh stage-region examples/reading-guide.brief.json selected.json --source original.html --expected-source-sha256 SHA256_OF_ORIGINAL --candidate-out staged.html
   ```

   The candidate is written separately, only to a fresh file; no asset files are copied, no original file is replaced, and no changes are applied. Verify the returned receipt, actual integrated render, local assets, and other requirements before a human-controlled application. The receipt distinguishes exact outside-region bytes from unobserved full-program semantics or other-file verification. Unchanged source may contain pre-existing scripts or conflicting styles; staging does not authorize its execution or attest visual preservation. This workflow is for a controlled static slot, not arbitrary framework integration or automatic deployment.

The canonical checker (`check`) is complementary to the common evaluator. Actual native browser results depend on an already available supported renderer; missing or incomplete runtime observation remains unobserved, while an observed failed predicate is a failure.

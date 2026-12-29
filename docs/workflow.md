# Local controller workflow

Use Python 3.11+ from the repository root. The compiler takes only approved copy, local raster metadata and a typed recipe. No model API or browser is necessary for these static steps.

## Host and filesystem prerequisites

- The default no-pack `plan`, `build` and `check --browser none` do not require the anchored font reader or hard-link publication. Use real local paths, existing output parents without symlink or alias components, and fresh output destinations.
- Single-file publication (`freeze`, `resolve`, `intake --brief-out`, `stage-region` and local repair metadata) requires a filesystem supporting hard links in the destination directory. If linking is unavailable, publication refuses rather than falling back to replacement.
- When saving the exact `freeze` actor packet, use byte-preserving direct stdout redirection (`>` in a POSIX shell or PowerShell 7.4 or later; do not merge stderr). Earlier PowerShell versions convert native output to text, and Windows PowerShell 5.1 writes UTF-16LE with `>`. See Microsoft's [redirection](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_redirection?view=powershell-7.4) and [encoding](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_character_encoding?view=powershell-7.4) documentation. Save actor response JSON as UTF-8 without a BOM; do not re-encode the frozen packet. The shell guidance does not establish native Windows runtime qualification.
- [Optional local font packs](fonts.md) require anchored POSIX reads and an absolute pack root without symlink components. Native Windows reports `anchored_local_read_unsupported` for an opted-in pack with a supplied root; macOS and Linux depend on the available POSIX operations. For a POSIX shell, `$(pwd -P)/font-packs` from the repository root gives the physical path. If pack verification is unsupported, explicitly choose a new no-pack brief; an opted-in brief never silently falls back.

## Controller steps

1. Prepare an approved brief (optionally with [intake](intake.md)) and explicit common requirements. Preview the requirement-aware plan and freeze the exact eligible choices.

   ```sh
   python -m dmh plan examples/reading-guide.brief.json --requirements examples/reading-guide.requirements.json
   python -m dmh freeze examples/reading-guide.brief.json --requirements examples/reading-guide.requirements.json --frame-out frame.json > actor-packet.json
   ```

   The planner checks compiled defaults against production and common static gates before the five-choice cap. No compatible choice means `plan` exits 3 and requirement-aware `freeze` refuses without creating a frame. Further restrict the offered IDs with `--eligible` if needed. Requirements are not inferred from prose; omitting `--requirements` retains the ordinary legacy plan/freeze route.

   A qualifying explicit mixed roster has at least one required adjacent image and at least one record with no allowed image. Mandatory adjacent image IDs must be distinct declared assets with meaningful alt text. The standalone `evidence_grid/mixed` variant locks the ordered `image_evidence_ids` of mandatory records; every other evidence record is text-only, even when its asset is attached or optional. All evidence titles, labels and bodies remain required as supplied. Optional-only image permission does not select the mixed extension. No source or media permission is inferred.

   If using an actor, give it the same approved brief, applicable requirement facts and the packet, **not** the controller frame. Preserve the frame locally and use a new frame path each time. A human or controller may instead select an eligible ID directly without a model call. IDs identify compatible choices, not quality rankings. Save one response object, for example for this brief's first offered choice:

   ```json
   {"choice_id":"p1","overrides":{}}
   ```

   When the approved brief contains `copy.hero_subject_label`, planning defaults to showing that literal once before H1. Its packet offers `hero.knobs.subject_label` as `show` or `omit`, for example:

   ```json
   {"choice_id":"p1","overrides":{"hero":{"knobs":{"subject_label":"omit"}}}}
   ```

   Use an actual offered ID and the same brief, requirements and frame. No new CLI flag, mutable label text or alternate placement is admitted. A direct recipe omitting this knob defaults to omit. Without the approved field, the knob is not available.

2. Save that exact response as `response.json` and resolve it, then build a fresh output:

   ```sh
   python -m dmh resolve examples/reading-guide.brief.json frame.json response.json --requirements examples/reading-guide.requirements.json --recipe-out selected.json
   python -m dmh build examples/reading-guide.brief.json selected.json --out candidate
   python -m dmh evaluate examples/reading-guide.brief.json examples/reading-guide.requirements.json candidate/index.html
   ```

   If the owner explicitly sets `constraints.allow_ornament` to true, compatible plans may offer a decorative hero (independent of raster permission). Use the packet's offered semantic ornament knobs only: form fold/weave, relief contour/layered, repeats 3–5; all artwork is compiler-owned, with no raw geometry, added claims or external assets. A text-only brief without this opt-in follows the existing choices.

   Resolve with the same canonical requirements used to freeze: changed or omitted requirements refuse a bound frame. The optional overrides are limited to the packet's typed domains; all other fields are locked.

   A choice card's `theme.palette_id` refers to the displayed palette table; it may be supplied in `overrides.theme.palette_id` only when `theme_domains.palette_id` is listed. Requirement-bound packets now include that reminder, so their packet and frame identities change. Freeze a fresh frame rather than replacing the bytes of an existing frame or attempt. Unbound packet bytes without the label opt-in are unchanged.

   Requirement-aware resolution rechecks the compiled result after overrides. A response is resolved afresh against the original choice, not cumulatively. Refusal leaves the destination uncreated. The common evaluator checks supplied semantic roles and bounded static markup without consulting the recipe. An exit code of 0 is static acceptance only (1 = failed or refused (including invalid brief/requirements), 2 = parse / I/O, 3 = unknown or review required). It is not an HTML sanitizer, a runtime execution admission, or a proof of visibility, accessibility or visual quality. The common evaluator allows zero or one separately associated approved noninteractive subject label inside the hero before H1 in either ordinary or compiled HTML. Wrong-role or duplicated label text is not accepted. The canonical checker enforces the selected show/omit mode. Inspect an actual render separately.

   When the owner separately requires one exact whole hero image, pass `--whole-hero-asset-id ID` with `--requirements` to plan/freeze and repeat it at resolve. The common requirement's `media.hero.required` must contain exactly that declared image ID with meaningful supplied alt text; optional-only media does not qualify. Only the existing image variants of axis stack, split and intro panorama can satisfy this static contain policy. Bounded overrides can vary its offered layout parameters, not the locked layout, source identity or fit policy. This does not verify actual visibility, retention or rendered quality.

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

   The candidate is written separately, only to a fresh file; no asset files are copied, no original file is replaced, and no changes are applied. For an integrated preview with relative URLs, save the candidate beside the source, or provide the same relative asset paths in a separate preview directory; staging neither copies nor rebases local links. Verify the returned receipt, actual integrated render, local assets, and other requirements before a human-controlled application. The receipt distinguishes exact outside-region bytes from unobserved full-program semantics or other-file verification. Unchanged source may contain pre-existing scripts or conflicting styles; staging does not authorize its execution or attest visual preservation. This workflow is for a controlled static slot, not arbitrary framework integration or automatic deployment. Mixed evidence is standalone-only in this slice; the marker-bounded fragment route refuses it. The optional label does not alter that or the standalone font-pack requirement.

   **Host typography:** Fragment `rem` units follow the host document root, not the generated region's 16px declaration. In a controlled host, changing the author's `html` font size from `100%` (computed 16px) to `62.5%` (computed 10px) reduced evidence body text from 16px to 10px and CTA text from 15.68px to 9.8px without a measured contrast or horizontal-overflow failure. Check actual integrated text sizes and readability at target viewports, distinguishing author styles from user font preferences and browser zoom. If unexpectedly small, leave the candidate unapplied; do not change the host root or user settings to force a pass.

## Explicit paired gallery profile

Select `--catalog-profile intro-gallery-rail` only for a standalone gallery task with these exact approved inputs:

- Nonblank H1, lead, adjacent heading and adjacent lead; one action to `#dmh-adjacent`. No hero media, separate subject label, hero fact excerpts or optional UI labels.
- Exactly three evidence records, each with a distinct declared local raster, meaningful alt text and natural width/height ratio 0.90–1.78 inclusive. Preserve their supplied order.
- `constraints.allow_media: true`, explicit `allow_ornament: false`, and the previously qualified pinned font pack for the locale (`en_fraunces_dm` or `ko_wanted_variable`) with its matching [common fonted scope](fonts.md). Other optional packs do not extend this profile.
- Common requirements: `media.hero` is `{"required":[],"optional":[],"max":0}`; each of the three evidence roles requires exactly its own asset ID, has no optional IDs and has `max: 1`. No whole-hero override.

With your approved `gallery.brief.json`, `gallery.requirements.json` and a local `gallery-pack/assets/` directory, from the repository root:

```sh
python -m dmh plan gallery.brief.json --requirements gallery.requirements.json --catalog-profile intro-gallery-rail --font-pack-root "$PWD/font-packs"
python -m dmh freeze gallery.brief.json --requirements gallery.requirements.json --catalog-profile intro-gallery-rail --font-pack-root "$PWD/font-packs" --frame-out gallery.frame.json > gallery.packet.json
# Save the actor's exact response from the offered packet as gallery.response.json.
python -m dmh resolve gallery.brief.json gallery.frame.json gallery.response.json --requirements gallery.requirements.json --catalog-profile intro-gallery-rail --recipe-out gallery.recipe.json
python -m dmh build gallery.brief.json gallery.recipe.json --assets "$PWD/gallery-pack" --font-pack-root "$PWD/font-packs" --out gallery-candidate
python -m dmh evaluate gallery.brief.json gallery.requirements.json gallery-candidate/index.html
python -m dmh check gallery.brief.json gallery.recipe.json --page gallery-candidate/index.html --browser none
```

The controller selects the profile, not the actor. At most one atomic text/gallery pair is offered alongside static-prequalified ordinary choices. Its layouts, 0.34 rail ratio, calm density, palette and font are locked; select its offered ID with empty overrides. If incompatible or statically rejected, the plan records why and offers only qualified ordinary siblings.

The gallery-only `catalog_profile` header binds the source even after narrowing the offered IDs or rejecting the pair. Repeat the profile and requirements on resolve, including for an ordinary sibling. Exact installed extension/base bytes are rechecked around publication. Regenerate private pre-header gallery frames; ordinary and mixed frames are unchanged. The rail is never enabled by default. The flag is mutually exclusive with the plan-only `--catalog` path.

The paired rail recipe is standalone-only: marker staging refuses it. Ordinary recipes retain their existing marker-staging restrictions. [Local repair](repair.md) is held for every gallery-profile frame, including an ordinary-only subset. A successful build and common static check do not establish actual source visibility or visual quality; `check --browser none` returns 3 for unobserved rendering.

The canonical checker (`check`) is complementary to the common evaluator. Actual native browser results depend on an already available supported renderer; missing or incomplete runtime observation remains unobserved, while an observed failed predicate is a failure.

## Explicit ordered instruction profile

When the owner/controller explicitly supplies `constraints.evidence_purpose: "ordered_instructions"`, the brief requires exactly three ordered labeled stages with nonblank title/body/label, each linked to its own distinct local 3:2 raster with supplied alt and rights metadata. The renderer never infers an instruction purpose or supplies numbering. Use one local action to the adjacent section, nonblank hero and adjacent heading/lead, no hero image, subject label, ornament, font pack, extra asset or optional media role. Common requirements must require each stage's exact image once and forbid hero/optional media, optional UI labels and fact excerpts. Intake locks supplied intent and declared file identities; it does not authenticate actual approval.

Pass `--catalog-profile ordered-stream` with `--requirements` at plan/freeze, and repeat both at resolve. The installed extension binds the unchanged base. Exactly one fixed axis-stack introduction and consistent copy-first ordered image composition is offered if statically eligible; use its choice ID with no overrides. If incompatible or rejected, no ordinary fallback is silently substituted. The explicit purpose and ordered recipe are required together even for direct standalone build/check; ordinary briefs, plans and outputs remain unchanged. Direct build/check structurally validate the declared intent and local file identities, not actual owner permission or independently proven instruction correctness.

Marker-region staging, repair and the native browser adapter are held for this profile. Follow the ordinary standalone build, evaluate and check --browser none sequence; inspect an actual render independently. The common evaluator remains layout-independent. Static success is not a quality, completeness or actual rendered/device claim.

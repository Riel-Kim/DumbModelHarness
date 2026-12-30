# DEVELOPMENT

**Status:** proposed pre-release architecture. Not an installed or published skill, active technique catalogue, execution environment or demonstrated model improvement. This document describes developer contracts and build decisions. It is not another set of instructions every page author must read. The portable author entry is `landing-author/SKILL.md`; `VERIFICATION.md` owns acceptance and research evidence. The README owns the user-facing entry and release status.

## 1. The product and the boundaries

The product should let a smaller model make a distinctive, useful original landing page from a topic, or accomplish an authorized design change in its current native stack. Match the user's high-quality references in craft, not expression. The author chooses the concept, visual identity, layout, type, media and sequence. Complete page means the relevant reader journey through a meaningful ending, not a mandatory header/CTA/card/section count.

- **Principles:** preserve actual required facts, scope, material, permissions and unrelated existing behavior. Ask only essential missing facts/rights or material conflicts; choose delegated aesthetics. Never invent real claims or actions.
- **Goal:** coherent original whole page or scoped edit with meaningful content, hierarchy, spacing, typography, material and deliberate topic-appropriate visual choices. Several local methods may coexist; none may fit. Technical validity and novelty alone are insufficient.
- **Proof:** actual authorized source, current relevant rendered states and behaviors, scoped preservation, then real visual review for formal quality. Static admission, preference, independent reference grade, owner approval and permission to publish are distinct. Share actual scoped private work after appropriate self-checks without a separate aesthetic sign-off; honestly label partial/source-only work when required evidence or scope is missing.

Do not build a template compiler, UI kit, fixed route selector, replacement author, supervisor model, automatic fixer or universal evaluator. The first useful layer works with the author's existing native abilities. Tool correctness is not small-model quality; actual same model/exposure/access/cost must be verified in an empirical comparison.

### What prior failures teach

Historical comparisons used an asymmetric representation: an ordinary author returned native source while the experimental side selected from preassembled choices and a compiler supplied the page. The old choice transport could produce a bounded objective pass without demonstrating the author's ability to devise a whole page or significantly vary its visual structure. Some historical selections were defaults or canned alternatives; this does not establish pixel identity across all topics. Those experiments have separate frozen conditions and incomplete visual/human evidence. Do not convert those outcomes into current-model quality or use their pages as new held-out tasks. Use any genuinely available historical artifact only as a separately labeled diagnostic/control. The replacement architecture requires native original authoring in both research arms and only the actual declared guidance as the intervention.

### Prior art: what transfers, what does not

Previously reviewed primary sources inform these decisions, not package dependencies or asset/code/data rights. Check actual permitted revision/rights before any later incorporation. None proves current project efficacy.

|Inspected precedent (pinned source or paper)|Transfer the design principle; not the product|
|---|---|
|[DTCG Format 2025.10](https://www.w3.org/community/reports/design-tokens/CG-FINAL-format-20251028/) and [Resolver](https://www.w3.org/community/reports/design-tokens/CG-FINAL-resolver-20251028/) (community final, W3C FSA, not a Recommendation); [Style Dictionary](https://github.com/style-dictionary/style-dictionary/tree/539ed7f8f28d01fede11122966646a3d6011f1fe) (Apache-2.0).|Distinguish semantic role, current type/value and exact alias resolution, including unresolved references. No token/theme compiler or inferred role from group name.|
|[Utopia Core](https://github.com/trys/utopia-core/tree/135c05142be271f1906897b61437d87465c09ec2) (ISC declaration; license grant file not verified at pin); [Open Props](https://github.com/argyleink/open-props/tree/bf862e42689b389c6ad60f1cc93331e073196fb0) (MIT).|Given two current usable widths and role sizes, derive slope, intercept and bounds; keep font size, tracking, measure and spacing distinct. Independently author native CSS and check actual font/zoom/reflow; no imported scale, fixed palette or arithmetic accessibility guarantee.|
|[Radix Primitives](https://github.com/radix-ui/primitives/tree/c86dc05ec93f24ef1a1475d551124abd7335365a) (MIT).|Real local state, selection, focus and keyboard behavior can be separated from visual styling. No mandatory tabs, library or framework.|
|[Agent Skills](https://github.com/agentskills/agentskills/tree/83021e2be457a9b6679148719c1f6074f0ad975e) (Apache-2.0 software/reference tools; CC BY 4.0 docs).|A portable entry with separately readable optional details; demonstrative validator is not prerequisite to reading. No mandatory runtime, corpus preload or assumed native host support.|
|[WebViSE paper v1](https://arxiv.org/html/2610.33929v1) (CC BY-SA 4.0 paper); [release code](https://github.com/YifeiSun-0710/WebViSE/tree/82c65aeee70c5e168c4bc10f833e5228581b0b62) (code/library license grant unverified).|Extract coherent visitor-visible mechanisms, actual roles, ordered operations and local completion/failure conditions; diagnose repeated real retrieval misses separately from authoring failure. The inspected runtime review reads structured JSON records, not demonstrated direct reads of stage-one Markdown files; reported generation uses Claude Opus 5 retrieval. Neither establishes an advantage from Markdown nor from our same-small-model independent author. No source/code/prompt/library reuse, automatic DAG/rank/top-k or hidden query expansion.|
|[Design Creativity Bench paper v1](https://arxiv.org/html/2610.11539v1); [evaluator](https://github.com/kombai-io/design-creativity-bench/tree/c6261ea1acc3530e6ab0e807f4347fbbd006156b) (MIT code/docs; paper/data/models have separate rights, not cleared by that license).|Distinguish structural variation, surface changes and factual appropriateness. Inter-model originality and same-goal cross-domain range are not independent repeat quality within one arm; public evaluator's eligible-pair handling is not our fixed denominator. No imported rank, embedding/judge or efficacy claim; actual comparison in VERIFICATION.|
|[shadcn/ui registry loader and schema](https://github.com/shadcn-ui/ui/tree/00d00f6a6c64c5854dcfa5be1351d9f00c57383c/packages/registry/src/registry) ([MIT license](https://github.com/shadcn-ui/ui/blob/00d00f6a6c64c5854dcfa5be1351d9f00c57383c/LICENSE.md), third-party items separate).|Catalog metadata can exclude detailed content; selected items load separately from dependency resolution, and reference resolution can bind source identity. Transfer only minimal exact neutral reference and optional purpose navigation. No component code, themes, flatten builder, installer, remote dependency graph or arbitrary metadata required. A registry name alone does not prove current authorized body identity.|
|[Storybook interaction testing](https://storybook.js.org/docs/10/writing-tests/interaction-testing), [visual testing](https://storybook.js.org/docs/writing-tests/visual-testing), [test-runner pinned MIT license](https://github.com/storybookjs/test-runner/blob/dfe9cdde62028d415ae4f7a9148eb858af312a69/LICENSE).|Initial rendered state, ordinary action and actual expected settled state before cleanup are distinct; image/font readiness, DOM snapshot and actual paint/proof are different. A compatible scoped baseline supports regression evidence, not an aesthetic score. No required story files/framework, snapshot baseline for new creative pages or cloud visual service.|

Architecture changes require actual user/developer need, not more prior-art components.

## 2. Small capability architecture and distribution

There are three optional logical tool responsibilities around a standalone authoring skill: **Guide** (exact authorized method/context read), **Run** (source custody and scope), **QA** (actual evidence and independent review). They may be implemented by small adapters or native manual actions where appropriate. A verified manual result can satisfy the corresponding developer evidence requirement; none is a mandatory sequence. A standalone user without these tools can author, consult an authorized local method if useful, and preview native source in their own authorized environment. Never pretend an unavailable tool exists.

Proposed core distribution surface, not a claim of current files or an install command:

```
README.md
LICENSE                   # actual approved distribution terms
landing-author/
  SKILL.md                 # one author-facing entry
  references/              # omitted entirely for a core-only release
    registry.json          # optional reviewed method manifest
    INDEX.md               # optional derived navigation, not authority
    details/<id>/r<rev>.json
DEVELOPMENT.md            # when included for contributors
VERIFICATION.md           # when included for contributors
```

Any needed third-party notices accompany the actual cleared release. No placeholder license or dangling resource path that appears required. No references directory, method count, installed renderer, runtime lock, default provider, corpus service or private source archive needed for the core-only S0. Optional data M1b adds only actual lawful reviewed records and manifest authority; a core-only distribution with zero methods is legitimate. A contributor must be able to use the approved public artifact without private credentials or old source archives. Avoid copying private review logs, historical screenshot identifiers, old implementation and candidate wrappers into release. The existing public project's license/history is separate from the actual new distribution's ownership/rights and does not authorize unapproved body content.

**Authority boundaries**

|Authority|Responsibilities|Not an authority for|
|---|---|---|
|Current user brief and confirmed constraints|Actual topic, required literal/facts/actions/material, locale, authorized scope and delegated decisions.|Rights outside owned/authorized resources, changing unrelated host, new external claims.|
|Actual rights and source identity|Current permitted source/asset use and audience, bytes and lineage; whether an actual body is available to this caller.|Truth of artistic quality, caller permission to read unrelated/private data.|
|Selected author and current native source|Original design and implementation choices, actual result and authored intent.|Independent proof or declaring a required unobserved behavior successful.|
|Method body + authorized exact reference|Local relationship mechanics and conditional checks for that selected option. Historical source observation is evidence, not a mandatory contemporary value.|User-wide design authority, new desired content, global page structure, permissions or formal quality.|
|Actual independent preview/observer and human reviewer|Measured current artifact, obligation-linked outcome, formal visual assessment scope.|Changing user requirements or automatically approving publishing/application.|

Guide reads, Run preserves source, QA observes without writing. None selects layout, repairs a page or dispatches author. SKILL is author guidance; developer contracts/fixtures are not default actor context.

## 3. Optional local methods

### 3.1 Method content and boundaries

A method describes one useful local relationship, its actual roles/applicability and enough operative mechanics, fallback, checks and limits to realize it with current content. It is not a complete page grammar or visual identity. Derive locally from current usable width, loaded text, decoded/intrinsic media, meaningful records and real state. Historical measured values illustrate, not mandate, the new result (omit uncleared/irrelevant examples). Generic helpers are not new relations.

The proposed definitive record is one complete JSON body (`recipe_id`, positive `revision`, `parent_revision` actual registered predecessor/null). Actual source and manifest byte binding are separate from creative use. Use exact canonical sorted compact UTF-8 JSON with no final newline for this proposed serialization. The following field contract is reconstructed for review, not a registration or prior byte claim:

|Field|Meaning|
|---|---|
|`recipe_id`, `revision`, `parent_revision`|Stable neutral identity and registered lineage; private r1 siblings with null parent are still unregistered alternatives.|
|`applicability`|Concrete visitor purpose/current roles, conditions and when direct is better.|
|`roles[]`|`{role_id, role_kind, meaning, required, required_if?, cardinality?:{min,max?}}`; role kinds identity/media/content/state/region/action. When asserting the selected method, required:true is unconditional and false is optional; required_if is an applicable human/task condition, not an instruction to invent the role. If cardinality is supplied, min is a nonnegative integer, max is an integer >= min or null/absent (unbounded). It applies only to the relevant local role, not a page quota.|
|`invariants[]`|`{id, role_refs[], statement, when?}`; actual selected relation and conditions.|
|`operations[]`|Concrete optional native realizations with actual variables/facts; causal ordering only where necessary.|
|`checks[]`|`{relation_ids[], instruction, evidence_kinds[]}`; what relevant actual proof would establish. Proposed local kinds: `asset`, `source`, `screenshot`, `state_capture`, `interaction_log`; select only applicable kinds. The type declares expected evidence, not actual occurrence/authenticity or sufficiency; independent actual verification is defined in VERIFICATION.|
|`fallback[]`, `known_limits[]`|Conditional `{when,action}` alternatives or unresolved required outcome; honest limitations.|
|Optional editorial/example fields|`recipe_class` family/variant/guard editorial only, no fit/filter/authority/proof role. `author_controls[]`, `authored_examples[]:{name,scope,value}`, `observed_examples[]:{kind,condition,result}` only if useful/cleared; observed example kind is a descriptive historical label, not the checks evidence-kind vocabulary. Not needed to author the operative mechanism.|

For the author, applicability and roles express local decision principles, invariants the selected outcome, and checks the necessary real evidence. Operations are optional concrete examples, not a required action trace. No minimum number of roles, operations, checks or historical examples.

Roles are real local content/behavior, not prescribed HTML sections. Applicability is author-evaluated, not executable prose. Selected applicable roles, invariants and checks hold for the asserted method, not additional mandatory user facts. A semantic user-hard effect may be directly/equivalently met; an explicitly required exact method/source cannot silently be replaced. Unavailable/inapplicable hard requirement → clarify or unresolved. Delegated choices remain free.

Native equivalent operations are valid. Real interaction describes actual valid initialization, authoritative vs derived visible state, trigger→commit→feedback, interruption/failure/exit when relevant. Static needs no fake state/control; CSS/DOM/SVG/RAF illustrate implementations, not mandatory trace or proof.

This complete illustrative body shows a local comparison, **not materialized or registered**, no historical numbers or real data, no fixed page. Pretty-printed for review; an actual serialized body has its own canonical exact bytes/hash. All references are local. The example is not an author requirement for other tasks.

```json
{
  "recipe_id": "parallel-evidence-example", "revision": 1, "parent_revision": null,
  "applicability": "When actual record evidence is more meaningful together than separately; otherwise use native direct reading.",
  "roles": [
    {"role_id":"records","role_kind":"content","meaning":"Real record identities, values and corresponding labels or media","required":true,"cardinality":{"min":2}},
    {"role_id":"area","role_kind":"region","meaning":"Readable local region for the intended comparison","required":true}
  ],
  "invariants": [
    {"id":"correspondence","role_refs":["records","area"],"statement":"Keep actual values, subject/view, labels and required simultaneity coherent; a repeated real subject view is valid when meaningful."},
    {"id":"protection","role_refs":["records","area"],"statement":"Preserve required source/content and actual readable fit."}
  ],
  "operations": [
    "Choose a current comparable arrangement and align meaningful record labels; do not pretend unrelated content is evidence.",
    "If using equal tracks, let W be usable width, g chosen gap and n actual records with n>0; track=(W-(n-1)*g)/n when positive. Use actual loaded label fit and oriented decoded media ratio r>0; full-width natural image height=track/r. Other native arrangements are valid.",
    "Where whole-source or reading is protected, verify actual visible region including parent/overlay clipping; CSS contain or an intrinsic ratio alone is not proof. Reflow or regroup only while keeping the intended comparison."
  ],
  "checks": [
    {"relation_ids":["correspondence","protection"],"instruction":"Inspect actual record identity/value/units, native reading and required source fit/current simultaneous relationship at the relevant states; not just track geometry.","evidence_kinds":["source","screenshot"]}
  ],
  "fallback": [
    {"when":"Local geometry is unsuitable for this optional arrangement","action":"Use a different truthful native comparison or direct flow; do not silently remove an explicit simultaneous, whole-source or exact method requirement. Resolve remaining hard conflict."}
  ],
  "known_limits": ["No fixed track count, ratio, CSS system, breakpoint or aesthetic grade; actual fit and creative quality must be evaluated in the new page."]
}
```

Second concrete pattern: a genuine keyed reader. Actual records have stable keys and associated native readable detail. Derive valid initial key from allowed records; on actual native trigger update authoritative key, corresponding detail and meaningful visible current state together. Use native semantics/keyboard/focus and reset/exit as relevant. Never present unsupported key, stale detail or unrelated target as proof. A native record list is a valid alternative only if interaction isn't required. Check actual initial/changed relevant state, content identity and user-visible effect, not a class name. Equivalent realization is allowed, no requirement to use a switcher for editorial content.

### 3.2 Compose, don't select a whole style

No global compatibility graph or closed layout matrix. Combine useful local relations in actual regions, or use direct native construction. Check actual shared roles, state/space and user requirements only. Shared grid/decode/focus helpers do not constitute independent methods. Different real relationships may share primitives: passive previews vs an inspectable selected item; consistent product identity across distinct foreground/context vs gallery scene change; actual independent numeric units/scale vs decorative bars. Each may serve a new page's purpose, without requiring the others. Don't make one actual source into false distinct facts by relabeling or force an optional no-match; resolve only a real hard local conflict.

Minimal conditional checks for developer admission design (do not add a global layout validator):

|Context known in this authorized scope|What must be true if relevant|What is not a universal requirement|
|---|---|---|
|Actual user requires, or the selected relationship explicitly claims, protected same-source meaning or literal.|Retain correct actual identity/role/content; verify visible required source and reading in the new result. If required source is unavailable or permission unclear, no invented substitute.|Every media element being whole-source, all images having equal shape, identical history values.|
|A selected relationship uses multiple real records together.|A material comparison/sequence must correspond to actual identities/ordering and required simultaneity; no visual duplication pretending new content. Optional equivalent local flow may preserve meaning.|All subjects distinct when genuine repeated view of one subject is intended; fixed number of columns, records or equal heights.|
|An actual native interaction/behavior is required or offered.|Real initial/current state and effect on actual relevant action; appropriate feedback/exit and accessible usage. Missing observation is unresolved; observed wrong required effect fails.|Action count, modal, animation, particular API, every theoretical event, or a prescribed interaction for static design.|
|Scoped host edit or intentionally bounded physical/media region.|Authorized change membership and evidence of relevant preserved surroundings; actual overlap/crop/fit if protected. Changes outside authorization not okay.|Fixed map of semantic section names, rendering all unrelated states, no intentional overlap when meaning/readability/rights remain sound.|

Concrete values and geometry are render observations, not claims to derive from a name/class/property alone. Human judge of craft is separate from these semantic/local checks. The table is advice for contrasting failure causes and conditional checks, not a deterministic mandatory rule for all methods.

### 3.3 Historical evidence, editorial admission and revision

Keep exact actual source/capture/occurrence/state/viewport and rights/approval trace outside public body. Distinguish authored source, actual observation, user aesthetic acceptance, extraction and proposed realization. Accepted reproduction ≠ permission to redistribute or proof of transfer by a model. Lost source proof → unavailable historical assertion; genuine available lawful source may yield a newly reviewed candidate, never invented exact bytes.

Admission: independently review concrete evidence and transfer, duplicates, editorial rights/privacy, exact proposed revision/manifest integrity, actual authorized distribution. Candidate, `reviewed_case`, release inclusion and realized/adopted-for-this-scope distinct. Exact read ≠ realization. Multiple private r1 siblings with null parent are alternatives until one exact body is actually registered; changed released body gets new rev linked to registered predecessor. A new corroborating source may update only private evidence. Materially different mechanism/condition/relationship can add a genuine variant or distinct method; altered colors/numbers/shared helper/old locator alone usually cannot. Broader applicability/efficacy requires new actual proof.

Stable neutral IDs, optional human aliases as navigation. Duplicate canonical ID/revision or duplicate same-entry alias invalid; common lexical alias may return multiple actual eligible refs without default rank/migration. Old broad group alias needn't enter public data. Retained old rev requires actual authorized exact current availability; retirement/denial/revocation remains known unavailable if safe to show, no silent absence/substitution. Intentionally nonincluded is not dangling claimed-included. Rights uncertainty can block affected use/distribution even if old bytes match. Update actual permitted body/ref/manifest and optional existing nav only; private trace separate. See C02–C04 in `VERIFICATION.md`.

## 4. Guide (optional exact local read)

Purpose: address observed relevant authorized discovery/version/read friction. Native manual exact read remains valid; no CLI prerequisite. No model call/rank/graph/remote acquisition/cache/preload/token saving from bytes. Use caller's actual authorized release view, independent expected identity/digest and requested scope. A hash matches bytes, not rights, authority or current intent.

### 4.1 Minimal reference records and paths

The proposed registry describes an authorized release view, not all private evidence: `format_version`, `release_id`, `publication_status`, `rights_declaration`, `entries[]`. Each entry uses stable `lookup_id`, kind `recipe`/`group`, title, optional reviewed aliases, `declared_availability`, lifecycle (`candidate`/`adopted_for_scope`/`retired`), exact detail ref(s) `{recipe_id,revision,relative_path,content_sha256}`. A group/alias can navigate multiple refs; not a body or rank. Lifecycle metadata doesn't create current per-use rights, proof of realization or actual scope adoption. Candidate-only status alone never authorizes release. Exact visible metadata and included/inaccessible declaration separate from actual selected read/coverage.

Expected release identity and manifest digest come from an independent authorized caller reference, not self-consistency. Read exact body bytes as stored, not a reserialized guess. Use strict JSON (no duplicate keys/nonfinite values) and consistent identity/ref closure; local exact detail relative_path resolves from the authorized skill directory containing SKILL.md (for example references/details/<id>/r<rev>.json), not the process CWD, registry directory or webpage source root. Resolve only permitted regular source within that authorized release, without arbitrary links/paths or executing data text. Optional INDEX is derived navigation, never authority. If useful, it may include a short human-reviewed purpose/when-not-to-match cue derived from the corresponding current authorized body applicability and linked to its exact reference. It guides only whether to inspect the complete relevant body; it neither grants access nor establishes availability, fit, selection or local mechanics. Ignore stale or ambiguous cues. Use actual authorized body views, not protected history or prepared-but-unread context. A virtual example is no release. No compulsory manifest for S0.

### 4.2 Minimal function/command semantics

Interface shapes are proposed logical operations, not implemented CLI flags or install instructions. Implement only needed ones in the native environment, with structured per-request outcomes and actual metadata/body access evidence, no automatic expansion of work.

|Operation|Required behavior|
|---|---|
|`verify` (explicit full authorized declared scope)|Validate trusted expected descriptor/manifest identity, entry/reference consistency, actual permitted claimed-included bodies' exact bytes/path/parser/ref closure and declared scope coverage; measure and report body byte lengths rather than requiring another ref field. Report exact coverage and missing/unavailable rather than treating unexamined corpus as verified. An intentionally nonincluded protected body is not a failed asserted body read. A proven claimed-included missing/mismatched body is integrity failure; inaccessible or unverified required coverage remains unresolved. Do not perform full-body verification implicitly before a normal exact lookup.|
|`lookup(id, revision)`|Resolve exact requested pair under current valid authorized view, check exact selected permitted path, body bytes and body identity/revision/reference consistency. Return that exact complete body when authorized and available. No nearest/latest fallback under an explicit revision. An authorized generic lookup may inspect available body without task role facts; a task-bound known local exclusion (from actual current context) can omit detail for that task without claiming underlying body unavailable. Unknown applicability does not make body absent. Never expose denied/unneeded protected detail.|
|`search(term)`|Navigate authorized current metadata/aliases; return zero, one or multiple actual refs, no forced method, no automatic body read or rank. Shared alias returns all authorized matches; permission-sensitive metadata not silently expanded. An exact absent conclusion only within a current valid sufficiently complete authorized view. Stale optional index ignored. Search candidate does not mean applicable.|
|`packet(exact ordered refs, optional byte budget)`|Explicitly ordered individually authorized selected complete canonical bodies by default, or independently reviewed complete relevant local views that preserve all necessary role/condition/operation/relation/check/limit/fallback and original exact identity plus view identity. Optional zero-selection packet valid. Add no implicit dependencies or alternate revisions. If byte limit applies, omit whole optional body/view with explicit reason, never truncate an operative record, remove hard context or quietly include a partial. User-required unavailable exact method remains unresolved.|

A truthful response can include `release_identity`, input/selected exact refs, actual body/view bytes+digest, safe outcome reason and coverage. Distinguish a successful known result (including true no-match or safely known intentionally unavailable, without body), proven malformed/mismatched authorized artifact, and inability to establish complete identity/authority/coverage. If numeric operation results are exposed: 0 = named operation resolved, including truthful known no-match/known intentionally unavailable where that operation defines a no-body result; 10 = proven current authorized artifact/evidence/required-contract contradiction; 20 = affected required resolution held, unavailable, unverified, unsupported or stale relevant host/head; 30 = proven malformed/contradictory caller operation input or changed payload under the same event ID; 40 = unexpected operation error. Unresolved actual user-hard conditions hold rather than becoming caller invalid. No false absence; retain correctly established bounded earlier facts. These operation codes do not establish a body read, visual/research/owner grade or permission to retry. No separate status machine required. An internally authorized inspection does not establish actual author-visible exposure; record the actual read/view/ordering separately when research needs it. A prepared packet, offered optional method, or successful metadata request is not proof the author read that body, selected it or realized its effect.

### 4.3 Small correctness examples (developer-only; C02, C03, C05)

- Illustrative manual read (not an actual registry or authorized method): the distributor provides the current release identity and expected registry-byte SHA-256 through an independent authorized reference. Compare actual registry bytes with that expectation, then use the selected exact detail ref and compare the permitted body bytes, digest and identity before reading its complete content. An example ref path `references/details/parallel-evidence-example/r1.json` resolves from `landing-author/`, not `references/` or the page root. With no trusted reference, an optional consumer works directly.
- An exact reviewed body A and older B share a legitimate search term. Search gives two safe refs, exact A lookup gives only authorized A; deliberately retired B gives known unavailable without read. Duplicate same-entry alias or conflicting ID/revision fails declared integrity, not a false default selection.
- Old self-consistent registry/bodies and a trusted current descriptor differ. Do not authorize old version because digest is internally correct; report unresolved or actual mismatch according to known evidence. A current valid complete view with genuinely absent ID is no-match; an unverified/incomplete view cannot assert absence.
- A valid metadata view includes A and B. Normal exact authorized A lookup can succeed from actual A evidence; explicit full-scope verify must account for B (proven dangling ref: integrity10; inaccessible/unverified: unresolved20). Declared intentionally inaccessible body did not promise inclusion; report allowed safe unavailable metadata only. Permission denial does not authorize an alternate path or old body.
- A task-bound optional comparison is genuinely unnecessary for a native editorial page; return no selected body and author freely. A generic authorized read of that accurate body remains possible. An explicitly required exact comparison can't silently be replaced with an irrelevant optional profile.
- A byte cap would split a long local operation/check. Omit the whole optional view rather than send partial misleading guidance. Mandatory common user facts/requirements precede optional context and are not dropped; if unavailable exact mandatory item, resolve or hold. A manual exact read and correct actual independent readback can satisfy the same evidence without a packet tool.

## 5. Run (optional source custody and scope)

Purpose: solve a real isolated source/host handoff, custody or scoped-preservation problem. Does not choose art direction, start a separate agent, execute arbitrary application code by default, write production, or make QA more trusted. Ordinary native authoring can isolate a draft using existing authorized tools; do not force the author through a new API. Native local work and genuine manual independent custody evidence are valid. The initial release does not implement this runtime.

### 5.1 Bind only relevant facts before acting

Keep exact actual required user copy/facts/actions/locale/media/authority and relevant host scope separate from delegated aesthetics. A topic-only fictional brief needs no invented facts or mandatory form. Ask only essential missing facts, rights or material scope/conflict. Bind actual authorized relevant input identities and baseline; don't normalize exact literal text, grant permission from path/hash, or pull unrelated host/private resources.

For an isolated new page, record the actual owned destination/draft identity, exact output bytes and its related native resources. For a scoped host edit, obtain the authorized existing editable roster and exact new paths or clearly bounded route-owned namespace and expected absence. Capture actual baseline of relevant read/write boundaries and preserved surrounding host, including preexisting dirty edits. A namespace is not permission to overwrite everything beneath it. After authoring record actual member roster and source/resource identities; freeze those for the intended candidate/proof. Before any later apply (separate approval), verify scope/current host identity and relevant preservation against the still-current host, not stale snapshot. If important current baseline changed, re-establish scope and evidence before asserting preservation. Avoid copying unrelated host corpus or private credentials; don't expand the writable/readable scope to make comparison easier.

Tie authorized native root-relative member refs to actual identity/digest (not assumed permission); no alias/out-of-scope paths. Distinguish actual permitted source vs derivative identities, orientation/dimensions and effective required fit when used. Distinguish bundled exact files and required notices, authorized existing-host resources, and environment-provided faces/dependencies; resolve them through the candidate's native entrypoint/build/serve context, not the reader root, and report unverified target support rather than claiming self-contained portability. Loaded current face/glyph and licensed use matter, not installed filename or cmap alone. No prescribed media/font pipeline.

Keep original/dirty edits, unrelated behavior and shared host unchanged. Isolated native refinements allowed; public/live apply is separate actual authority and current review. Preserve actual partial/current draft on failure and report blocker; no destructive rollback of others or automatic retry with expanded permission. Comparative first seal is only for enrolled trial. Missing helper or preview doesn't erase genuine source.

For typography choice only, retain an optional starter pool (not a theme or required font pair). Official project/distribution sources identify these freely usable OFL-1.1 families; they are candidates, not bundled fonts or proof of actual native rendering:

- Korean: [Pretendard](https://github.com/orioncactus/pretendard/blob/main/packages/pretendard/docs/en/README.md), [SUIT](https://github.com/sun-typeface/SUIT/blob/main/LICENSE), [Wanted Sans](https://github.com/wanteddev/wanted-sans/blob/main/OFL.txt), [Noto Serif KR](https://github.com/google/fonts/blob/main/ofl/notoserifkr/OFL.txt).
- Latin: [Inter](https://github.com/rsms/inter/blob/master/README.md), [Geist](https://github.com/vercel/geist-font/blob/main/readme.md), [Bricolage Grotesque](https://github.com/google/fonts/blob/main/ofl/bricolagegrotesque/OFL.txt), [Space Grotesk](https://github.com/google/fonts/blob/main/ofl/spacegrotesk/OFL.txt), [Instrument Serif](https://github.com/Instrument/instrument-serif), [Fraunces](https://github.com/google/fonts/blob/main/ofl/fraunces/OFL.txt), [Bodoni Moda](https://github.com/google/fonts/blob/main/ofl/bodonimoda/OFL.txt).

Choose by actual subject, readable role, characters and loaded fit, not the candidate list or a fixed pair. Before obtaining or distributing a face, verify the exact version/source, applicable notices and rights (including any modified-font name conditions); verify actual chosen glyphs and relevant native layout separately. Other permitted faces or existing host typography remain valid. No automatic font fetch, embedded asset, default global style or extra actor context.

### 5.2 Small native receipt facts

Proposed optional adapter returns actual refs, not a new mandatory work schema:

- User job/authorized scope, actual actor, required input rights/identities and raw brief distinct from guidance and chosen art.
- Actual candidate source/member roster and raw handoff, known error/partial, exact identity; genuine existing source is not no-candidate just because preview is unavailable.
- Actual authorized host baseline and candidate/current relation; only assert relevant preservation with observed scope. Bind proof to current candidate, not stale name/path.
- Same candidate and scope, actual permitted independent observer, viewport/action/state/extent as relevant. A source-only or stale/unbound screenshot isn't current proof.
- Scoped private result/report with actual limits, partial if needed. Formal research and owner/apply/public authority separate.

One trustworthy current receipt suffices; private exact milestone recovery checkpoint under authorized persistent storage with actual readback and one current work pointer. Lost exact bytes cannot be reconstructed as same old identity. This is maintainer custody, not actor runtime prerequisite.

### 5.3 Optional durable handoff and admission boundary

If real lifecycle need justifies support, use one actual source identity and committed head/manifest reference. Exact event identity, request/payload digest, expected previous head, actor/authority and verified original committed outcome bind a retry. Same committed event/unchanged payload with actual current authority and verified original outcome may replay **without effect**; same event different payload invalid30, new stale expected head20. Orphan/torn record isn't a committed outcome; lost acknowledgement calls for authorized actual head readback, uncertain dispatch not blind repetition. Source custody is not QA admission. Bind actual current staged member/served closure before, reuse and after observation; proven staged mismatch fails that artifact, earlier sealed facts retain original scope. Actual locked relevant host baseline/dirty/expected absence drift holds current proposal20, not arbitrary unrelated change. No default pointer/live write. Separate future supported owned application needs actual owner authority and generation/head/digest guard against change/ABA, actual safe restore evidence; absent that remain export/private proposal. These are conditional capabilities, not required local storage service or ordinary author actions (C01, C06–C09 in `VERIFICATION.md`).

## 6. QA (optional independent observation)

Native author self-checks support ordinary scoped private work. Formal independent verified grade, owner-accepted proposal and public/live are different. `VERIFICATION.md` owns exact outcome/evidence/empirical rules. No numeric taste gate, mandatory author reviewer or unknown-as-zero. Actual observer access is necessary for claims depending on it, not all source creation. No renderer/service assumed deployed.

### 6.1 Obligations and actual proof

Derive what ought to be observed from authentic user requirements plus actual offered meaningful functionality and the scope being evaluated. The author may choose not to offer an optional action, media, motion or layout. Once a meaningful behavior is required or represented as an actual usable action, it must map to its real intended subject/effect; native artifact and observed states must correspond. An independently observed real action must be tied to the intended obligation/actual offered action, not counted as an unrelated extra. Do not demand hidden actions or fail missing irrelevant optional choices. A static button, route stub, aria property, class name, screenshot or generic event listener is not by itself proof of required effect. If an optional choice isn't present, no extra obligation; an explicitly claimed offered action lacking evidence is unresolved, not successful. Actual wrong effect/missing required output proves a bounded failure; missing observer/access/state is not evidence of failure or success. An independently observed source/native mandatory violation stays a bounded fact despite unrelated unknowns when identity and authority are valid. No manufactured evidence.

Example: when the brief requires a visitor to read real comparison data, verify actual identity, required values/units and readable state at the intended current scope. If the author reasonably chooses ordinary visible records rather than a tab bar, don't request tab behaviors the artifact does not offer. If a tab is genuinely offered for changing a comparison series, check the selected actual record, current region values and meaningful action response, plus usable native semantics as appropriate. A functioning generic link somewhere else is not proof that this required action works. If fixed values differ from the user's supplied facts, this is a content failure, not a preference about charts. Shared two-column CSS or a short page is not automatic sameness/failure; assess the actual reader journey, scope, hierarchy/structure and creative intent.

Use source/static checks for actual required literals/identities/member/resource closure; render/effect evidence for complete relevant journey/ending, loaded face/glyph/readability/contrast/media fit, relevant viewport/state/action and surrounding host baseline vs candidate. Scoped edit need only affected and preservation scope, not forced reconstruction of entire host. Responsive topology may change; actual semantics/reading/fit matter. No fixed count/type of sections, image or controls. Only relevant chosen/required motion, short/reduced/static/keyboard states. Observe ordinary authorized native behavior; no forced state/programmatic bypass as user proof. Real wrong required effect vs unobserved/wrong offered evidence distinct; expected capture paths are not evidence. Missing actual observation means HOLD for relevant formal claim, not automatic aesthetic failure.

A supported observer adapter establishes actual authorized capability and binds the exact current artifact and required observations without manufacturing evidence. Follow `VERIFICATION.md` sections 2-4 (C07, C08, C10-C15) for canary, profile/fixture identity, bounded re-observation and evidence admission.

### 6.2 Small independent acceptance implementation

Manual genuinely independent recorded evidence can suffice. Later QA helper may validate actual artifact/observer reference consistency and reduce real repetitive work; no source rewriting, new host authority, auto-fix/publish or human taste substitution. Use ordinary authorized native render only with real access. Mock checks are contract tests, not actual proof. Self-declared observer identity is not independent evidence.

Implementation acceptance and applicable regressions are owned by `VERIFICATION.md` sections 3-5 (C04, C07, C08, C10-C15); implement only the supported responsibility, not another validator or aesthetic gate.

## 7. Development sequence: build useful work, earn complexity

Milestones are developer decisions, not actor instructions or deployed capability. Reorder independent work when justified while preserving actual dependencies of claimed results. Keep code and data scope small; static tests do not qualify a model or page.

|Milestone (proposed)|Smallest useful implementation/acceptance|Defer or stop|
|---|---|---|
|M0: contracts (C01/C07)|Review README/SKILL/D/V, actual rights, exact method/reference and scope/observation boundaries. Positive/negative/direct examples; release only actual authorized exact files.|No separate framework, fake rights, old compiler, active registry or efficacy. Re-review any lost/reconstructed draft.|
|M1a: standalone S0 (C04)|Approved exact skill/license/notices, independent user can invoke a native author by topic and use actual native tools. Verify actual entry/read when available without private source or Guide/Run/QA.|No install or all-host claim. If actual read/rights not established, no release.|
|M1b: optional data (C02–C04)|Only cleared independently reviewed complete neutral method bodies + authorized manifest and optional index. Exact identity/ref/rights/actual reader checks and zero selection/direct. No minimum count.|No private source, quota, composer/preload, unready body activation or registration from private review. S0 remains standalone.|
|First practical same-model native pilot (evaluation, not software; C16)|Lawful M1 actual core, authorized available method reader/corpus and genuine native author/observer/manual independent review suffice when the actual prospective trial conditions in `VERIFICATION.md` sections 5-7 are met. Optional M2a/M2b/M3a/M3b/M4 software is not a prerequisite.|Feasibility/directional pilot only; missing required matching/proof → HOLD comparison, ordinary authorized private work remains possible. No additional author or repair capability.|
|M2a: optional Guide (C02/C03/C05)|Only genuinely available applicable reviewed records repeatedly hard to discover/version/read with observed consequence. Exact authorized read/search/packet and local body evidence; valid no-match, stale/denied/old cases. Manual equivalent allowed.|No rank, cache/provider/graph, role guess. Missing required facts/rights or poor art isn't retrieval friction. Cut if no actual value.|
|M2b: optional Run (C01/C06–C09)|Actual source/custody, scoped host preservation or handoff loss justifies smallest adapter. Test exact permitted scope/membership/unchanged host, stale/denied scope, actual source retained on failure, no apply.|No forced orchestration/ordinary first seal, full host clone, expanded authority or automatic repair.|
|M3a: sole source/evidence admission (C07/C08)|If custody/QA implemented, one current artifact/committed receipt/recognized observer admission boundary; mismatched, stale and wrong-state/unknown handling tested. Manual equivalent valid.|No second receipt validator or static admission claiming behavior.|
|M3b: normal actual observer (C10–C14)|Only actual independent proof burden justifies adapter. Genuine capability, applicable artifact/viewport/roles/effects and host evidence when authorized; same evaluation for both trial arms.|No fake render, automatic taste score, stronger fixer or bypass.|
|M4: delivery and formal review (C09/C15)|Private checked result or limited draft vs actual objective pass, genuine human and another independent formal review. Current exact owner acceptance/rights for qualified proposal and actual apply/public authority separate.|No live host default, forced ordinary formality or release claim.|
|M5: current actual intervention evaluation (C16)|Follow V fixed independent native paired protocol; actual matched evidence, absolute grade, preference and unknown separately. Confirmatory only after feasibility, fixed new independent target population/analysis.|No efficacy from static/mock/pilot/old counts, favorable replacement or arbitrary new gate.|
|M6: fault-directed improvement/retire|Observe actual causal layer (core art guidance, local method, navigation, custody, observation, or artistic judgment). Smallest relevant change, independent actual review, new preregistered roster when measuring effect.|No preset/rank/validation ratchet or gratuitous infrastructure; defer/cut if no benefit.|

The initial pilot evaluates the declared combined intervention, not isolated method bodies. Separate core-only/navigation comparisons only if needed and preregistered before dispatch. Ordinary authoring refines naturally; experimental first result immutable. Developer examples are not held-out tasks, mandatory page instructions or proof of deployment. One attractive showcase or isolated bad art decision is not an architectural verdict.

### Contributor and maintenance discipline

One focused actual user problem, expected outcome and minimal reproducible acceptance per change. One authoritative owner document/record and version, short issues, evidence separate from author guidance. Add one independently distinct reviewed neutral body and permitted manifest ref; refresh existing derived nav only if used. Check actual mechanism, relevant conditions/rights/duplicates/fallback. Private pre-release corrections require new review, not fabricated registered history. Released changed body gets new rev; retained prior ref only if actual available/authorized, no automatic substitution. Unavailable/deprecated explicit. Avoid forcing old unrelated designs or direct no-match to change.

For an actual implementation PR, verify actual code/behavior/fixtures for the one changed responsibility and relevant regressions before considering release. Review exact source rights, public/private contents, read/identity and relevant host/member/evidence boundaries; if normative contract changes, synchronize only affected owner docs. Public file identity/actual source and selected author-visible bytes separate. A real observer/permission blocker cannot be resolved by changing fixture metadata. Explicitly mark unknown/unsupported cases without fake results. Use a compact actual decision and actual reproducible evidence rather than accumulating redundant schemas, wrappers or large research archives. Replace/retire a bad feature if it doesn't deliver useful measured benefit; do not increase bureaucracy just to pass its own test.

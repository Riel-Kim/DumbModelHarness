# DumbModelHarness

An authoring guide to help smaller AI models create original, well-designed landing pages in their existing web stack, rather than recoloring a preset website.

**Status: standalone core candidate.** This source contains the proposed authoring skill for direct review and use in an existing authoring agent. It is not a published release or a runnable package. No method registry, optional runtime components, supported client list, or improvement in model quality has been established.

## How to try the core

1. Give your agent a topic or brief and any required facts, constraints, and permitted materials.
2. Ask it to read [the landing-author skill](landing-author/SKILL.md) in full. No separate installation, service, or method registry is needed to read this file directly. A client must be able to read it and author in the intended web stack.
3. Have it author an original, complete page in an isolated draft, or make only the requested scoped design change. It chooses its visual direction and preserves required content, surrounding host behavior, and protected work.
4. Inspect the actual page and relevant responsive or interaction states when an authorized native preview is available. Refine within scope and report what was actually checked. If required evidence is missing, share an honestly labeled source or partial draft and name what remains.

Example: "Create a fictional independent type exhibition's landing page. Choose the visual direction, retain any supplied required text, and make the page readable across screen sizes."

The core is sufficient to give authoring guidance without a method bundle. Concrete local design techniques may later be supplied as optional, reviewed references; the agent can choose useful ones, combine them, or work without them. A user-required exact method that is unavailable or inapplicable must be clarified or left unresolved.

## Development and evidence

This core does not generate a preset page, publish a site, or alter protected host files. Optional lookup, isolated source custody, and independent QA are potential later capabilities, not prerequisites for direct authoring. Add them only when actual use demonstrates a need.

For contributors, [Development](DEVELOPMENT.md) describes the planned architecture; [Verification](VERIFICATION.md) defines acceptance and research evidence. Ordinary page authors do not need to read either document.

We have not demonstrated that the core improves the quality of a smaller model. The intended comparison uses the same model and comparable conditions on new topics, checks actual completed pages against their required content and behavior, and uses independent visual review. Self-checks do not establish a formal research grade or authorize publication.

## Contributing and license

Propose focused changes with a clear user problem and a reproducible check. Avoid duplicated instructions, fixed page generators, and infrastructure that does not address an observed need. Applicable license and notices must accompany an approved distribution; this candidate does not grant redistribution rights to private studies, third-party assets, or unapproved techniques.

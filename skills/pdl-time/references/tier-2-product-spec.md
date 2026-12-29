# Tier 2: Product Spec (`docs/pdl/02-product-spec.md`)

**Purpose:** Define *what* the product is, who it serves, how it solves their problem, how it fulfills Tier 1 Charter objectives, and establish product-level invariants and boundaries.

Template: [../templates/02-product-spec.md](../templates/02-product-spec.md)

## Preconditions

1. Read `docs/pdl/01-charter.md` completely and check `decisions/INDEX.md`.
2. Verify `01-charter.md` is `Status: approved` (if `draft`, warn the user or finish Tier 1 first).
3. Run `python3 <skill_dir>/scripts/pdl.py compile-header --root . --tier product` to generate the `Inherited Alignment` block and `Aligned-With` digest.

## Existing Repo Fast-Path

On an existing codebase, do not retroactively spec legacy modules. Inspect current entrypoints, data stores, and tests to pre-fill system boundaries and invariants, then ask only the unresolved product trade-offs.

## Interview Protocol (One Question Per Turn)

1. **Target Users & Jobs-to-be-Done:** Who uses this directly, and what painful workflow or gap does it solve?
2. **Charter Fit:** How does this product mechanics directly advance the Tier 1 objective/business model (and what *won't* we build because it doesn't serve Tier 1)?
3. **Core Capabilities & Experience:** Walk through the primary end-to-end user experience and system boundaries (inputs, outputs, persistence, interfaces).
4. **Product Invariants (Must Always Hold):** Extract implicit rules: data integrity guarantees, latency/reliability expectations, security/privacy posture, UX principles, offline/local requirements.
5. **Testing & Quality Gates:** Translate Tier 1's testing strategy to the product level:
   - *Real vs. Mocked Boundaries:* Which dependencies must stay real in tests (databases, engines, retrievers, schemas) vs. what can be stubbed.
   - *Release Criteria:* Concrete checks that must pass before shipping (e.g., eval score thresholds, sanitizer runs, golden diff checks, or smoke script).
   - *Fast Check vs. Full Suite:* Define what runs quickly during development vs. what runs before merge/release.
6. **Product Non-Goals & Anti-Scope:** Explicitly list adjacent features or user segments out of scope for this product generation.
7. **Optional Ownership:** Confirm `Owner:` and `Notify-On-Change:` for Tier 2.

## Conflict & Assumption Check

- **Charter Alignment Check:** Compare every product capability and invariant against Tier 1's Engineering Value Sliders and Non-Goals. If anything conflicts (e.g., product spec demands heavy multi-tenant infrastructure while Charter sets `solo-maintainer simplicity`), trigger the **Upper-Tier Conflict Gate** in [decisions-and-owners.md](decisions-and-owners.md).
- **Term Check:** Spot any domain terms crossing from Charter or carrying two possible meanings; pin them in `docs/pdl/glossary.md` ([glossary.md](glossary.md)) and list them in `Vocabulary:`.
- **Surfaced Assumptions:** List all inferred product/technical assumptions before asking for approval.
- **Optional Challenge Round:** Before approval, offer a brief stress-test of the spec's riskiest trade-offs (using any installed architecture/review lenses if available, or skip on user preference).

## Approval & Stamp

1. Recap Tier 2 in 5–8 bullets, explicitly showing how Tier 1 posture shaped the product boundaries.
2. On user approval: set `Status: approved`, run `pdl.py stamp docs/pdl/02-product-spec.md --root .`, and run `pdl.py check --root .`.
3. Proceed to Tier 3 ([tier-3-roadmap.md](tier-3-roadmap.md)).

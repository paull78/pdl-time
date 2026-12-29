# Tier 3: Roadmap (`03-roadmap.md`) & Feature Specs (`features/<slug>.md`)

**Purpose:** Translate the Product Spec into ordered, verifiable milestones (`M1`, `M2`…) in `03-roadmap.md`, and turn each individual feature into a detailed Product Owner specification in `docs/pdl/features/<slug>.md`.

Templates: [../templates/03-roadmap.md](../templates/03-roadmap.md) and [../templates/feature-spec.md](../templates/feature-spec.md)

## Part A — Roadmap (`docs/pdl/03-roadmap.md`)

1. **Compile Upstream Alignment:** Read Tiers 1–2 and run:
   `python3 <skill_dir>/scripts/pdl.py compile-header --root . --tier roadmap`
2. **Design Verifiable Milestones:**
   - Every milestone must represent an **end-to-end verifiable outcome** (e.g., *"M1: Core CLI workflow runs locally end-to-end with persistence"*, never *"M1: Database layer"*).
   - Each milestone explicitly specifies:
     - **Charter/Product Objective Served**
     - **Milestone Posture:** Either `inherits Tier 1` or a deliberate, justified phase posture (e.g., `M2 Posture: Tech-Debt Refactor & Regression Hardening`).
     - **Verification Criteria & Test Gate:** Concrete demo conditions and tests/evals proving the milestone works end-to-end.
     - **Features (`F-01`, `F-02`…):** Linked to `features/<slug>.md` (or `inline` only for trivial one-line chores).
3. **Confirm Assumptions & Approve:** Surface roadmap ordering assumptions (what gets deferred to M2/M3 and why), pin any boundary-crossing domain terms in `docs/pdl/glossary.md` + `Vocabulary:`, get user approval, set `Status: approved`, and run `pdl.py stamp docs/pdl/03-roadmap.md --root .`.

## Part B — Detailed Feature Spec (`docs/pdl/features/<slug>.md`)

When specifying feature `F-NN` (`<slug>`):

1. **Compile Upstream Alignment:** Run:
   `python3 <skill_dir>/scripts/pdl.py compile-header --root . --tier feature --milestone <M-id>`
   Embed the resulting `Aligned-With` digest and `Inherited Alignment` block at the top of `features/<slug>.md`.
2. **Interview One Question at a Time:**
   - **Problem & User Outcome:** What specific user problem does this feature solve, and how does it advance its Milestone?
   - **Behavior & Flows:** Step-by-step happy path, failure states, and edge cases.
   - **Scope & Non-Goals:** What is explicitly *excluded* to stay faithful to Charter/Milestone posture.
   - **Observable Acceptance Criteria (`AC-01`, `AC-02`…):** Testable, unambiguous conditions. Replace vague adjectives (*"fast"*, *"clean"*) with thresholds or concrete behaviors.
   - **Testing Strategy:** Map each `AC-xx` to how it should be checked (unit, integration, end-to-end, tolerance/invariant, golden file, eval benchmark, or manual check—including explicit skips for prototypes) and list edge cases to probe.
   - **Surfaced Assumptions:** List every assumption inferred (data migration, backwards compat, concurrency, UI/CLI conventions) and ask the user to confirm or edit.
   - **Owner & Notify:** Optional `Owner:` and `Notify-On-Change:`.
3. **Conflict & Term Check:** If the feature requires breaking a Tier 1/2/3a rule (e.g., introducing a forbidden dependency or quick hack during a stabilization milestone), halt and run the **Upper-Tier Conflict Gate** ([decisions-and-owners.md](decisions-and-owners.md)). Pin any overloaded or boundary-crossing terms in `docs/pdl/glossary.md` ([glossary.md](glossary.md)) and declare them in `Vocabulary:`.
4. **Optional Challenge Round & Approve:** Offer a brief challenge round on risky assumptions/scope if helpful, then set `Status: approved`, update `03-roadmap.md` feature status, run `pdl.py stamp docs/pdl/features/<slug>.md --root .` and `pdl.py check --root .`.

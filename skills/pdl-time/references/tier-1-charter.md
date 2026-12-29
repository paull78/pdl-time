# Tier 1: Charter (`docs/pdl/01-charter.md`)

**Purpose:** Capture *why* the project exists, the business/author goals, the business model or personal success metric, and translate that stage into concrete **Engineering Posture & Value Sliders** that govern every downstream tier.

Template: [../templates/01-charter.md](../templates/01-charter.md)

## When to Use

- `01-charter.md` is missing or `Status: draft`.
- The project pivots stage (e.g., *MVP Validation* → *Stabilization & Tech-Debt Removal* → *Scale*).

## Existing Repo Fast-Path

If the codebase already exists, inspect README, test setup, dependencies, and recent commits first. Draft `## Identity` and `## Objectives & Business Model` plus initial sliders and `Surfaced Assumptions` from what you observe, then confirm/correct trade-offs one question at a time instead of starting from blank paper.

## Interview Protocol (One Question Per Turn)

Walk these branches in order, skipping anything the user already answered clearly:

1. **Identity & Context:** Commercial product, internal tool, open-source project, or personal project? Who is the author/company?
2. **Core Objective & Business Model:** What concrete outcome defines success in the next 3–12 months (revenue/retention, internal time saved, personal utility, learning/portfolio)? How does it sustain itself or create value?
3. **Current Stage:** Pick the primary operating mode right now:
   - `validation` (speed to learn, cheap experiments, high tolerance for throwaway code)
   - `growth` (reliable feature velocity, balanced craft, scale bottlenecks matter)
   - `stabilization` (tech-debt paydown, bug elimination, structural refactoring over new features)
   - `maintenance` (minimal change surface, strict backward compatibility, low operational burden)
4. **Engineering Value Sliders (Contrastive Trade-Offs):** Present concrete trade-offs rather than asking "is quality important?":
   - *Speed vs. Structural Craft:* "If a clean architectural fix takes 3× longer than a localized patch, which wins right now?"
   - *Root-Cause Refactoring vs. Minimal Diff:* "When fixing a bug reveals messy surrounding code, should agents refactor callers cleanly or isolate the fix?"
   - *Simplicity vs. Extensibility:* "Prefer straightforward concrete code today, or invest in abstractions/plugins for future use cases?"
   - *Backward Compatibility vs. Clean Break:* "Can internal/public interfaces break cleanly, or must existing callers/data stay compatible?"
   - *Dependency Posture:* "Prefer minimal/zero dependencies, or adopt established libraries quickly?"
5. **Testing Strategy:** Derive testing rules from the project itself (no rigid one-size-fits-all template):
   - *Risk & Failure Cost:* What failures are unacceptable here (silent data/math corruption, memory errors, wrong model answers, broken APIs, or minor personal inconvenience)?
   - *How Correctness Is Checked:* What actually proves changes work (unit tests, integration with real systems, tolerances/invariants, golden reference files, eval benchmarks, or quick manual checks)?
   - *Test Speed vs. Depth:* Separate fast checks for small steps from slower full suites/evals.
   - *What to Avoid:* Explicit bad habits (e.g., *"never mock the core component under test just to pass,"* *"don't run 30-minute full builds on tiny edits,"* *"skip heavy unit mocks on throwaway prototypes"*).
6. **Non-Goals & Forbidden Shortcuts:** Explicitly name what must *never* happen (e.g., "never silently swallow errors," "no new cloud services," "no premature microservices").
7. **Optional Ownership:** Ask who owns the Charter (`Owner:` handle/name or `unassigned`) and `Notify-On-Change` (`none | warn | confirm`).

## Pre-Approval Gate

1. Present a **Surfaced Assumptions** list (everything you had to infer about constraints, budget, team size, timeline, compliance) and ask the user to confirm or correct each item.
2. **Term check:** Flag any core business/domain terms that could be ambiguous downstream; pin them in `docs/pdl/glossary.md` ([glossary.md](glossary.md)) and declare them in `Vocabulary:`.
3. Summarize the Charter in 5–8 bullets, including the **Translated Engineering Rules** derived from the sliders.
4. Wait for explicit approval, set `Status: approved`, log key strategic choices in `decisions/` if impactful, and run `pdl.py check --root .`.
5. Proceed to Tier 2 ([tier-2-product-spec.md](tier-2-product-spec.md)) if missing.

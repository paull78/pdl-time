# Tier 1: Charter

- **Tier:** charter
- **Status:** draft
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Stage:** validation
- **Updated:** YYYY-MM-DD
<!-- Optional: declare canonical terms from docs/pdl/glossary.md via `- **Vocabulary:** term-a, term-b`. -->

## Identity

- **Project / Product:** <name and one-line summary>
- **Owner / Organization:** <company, team, or solo author>

## Objectives & Business Model

- **Primary Objective (3–12 months):** <measurable outcome that defines success>
- **Business Model / Value Mechanism:** <how it creates value or sustains itself>

## Engineering Posture & Value Sliders

<!-- Concrete trade-offs governing all lower tiers. Pick a clear side and state the tie-breaker. -->

- **Speed vs. Structural Craft:** <e.g., Favor structural craft over quick patches>
- **Bugfix / Tech-Debt Rule:** <e.g., Fix root causes and refactor messy callers; no localized band-aids>
- **Simplicity vs. Extensibility:** <e.g., Prefer concrete, readable code over speculative abstractions>
- **Compatibility Policy:** <e.g., Preserve existing public CLI/config contracts>
- **Dependency Policy:** <e.g., Prefer standard library; justify any new dependency>

## Testing Strategy

- **Risk Tolerance:** <what failures are unacceptable vs. tolerable>
- **Preferred Checks:** <how correctness is proven here: unit, integration, tolerances/invariants, golden files, evals, or smoke checks>
- **What to Avoid:** <e.g., never mock the component under test; skip heavy mocks on prototypes; do not run full builds on tiny edits>

## Non-Goals & Forbidden Shortcuts

- <What this project explicitly refuses to do or tolerate>

## Surfaced Assumptions

- <Implicit constraints surfaced and confirmed by the human>

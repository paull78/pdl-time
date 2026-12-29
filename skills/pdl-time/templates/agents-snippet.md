<!-- pdl-time:start v1 -->
## Product Development Lifecycle (pdl-time)

This repository uses **pdl-time** to keep coding agents aligned with business, product, and engineering intent. State lives in `docs/pdl/`.

- **Tiers:** `01-charter.md` (Goals & Value Sliders) → `02-product-spec.md` (Product Fit & Invariants) → `03-roadmap.md` + `features/<slug>.md` (Milestones & Detailed Feature Specs) → `plans/<slug>/` (Implementation Steps with compiled Alignment Guardrails).
- **Session Start:** Check `docs/pdl/alerts.md`, scan `docs/pdl/decisions/INDEX.md`, and honor the `Inherited Alignment` / `Alignment Guardrail` and `## Vocabulary` of the artifact you are working on.
- **Terminology:** Canonical terms live in `docs/pdl/glossary.md`; declare relied-on terms in `Vocabulary:` and never silently redefine a pinned term.
- **No Silent Overrides:** Never violate an upper-tier invariant or Charter posture silently. Stop, ask the human, and log `Overrides-Upper-Tier` in `docs/pdl/decisions/`.
- **Tier Ownership:** Respect `Owner` and `Notify-On-Change` headers before modifying owned tiers.
- **Verify Alignment:** Locate `scripts/pdl.py` inside the installed skill (`.agents/skills/pdl-time`, `.claude/skills/pdl-time`, `.github/skills/pdl-time`, or `~/.agents/skills/pdl-time`); run `pdl.py status --root .` on session resume and `pdl.py check --root .` after modifying `docs/pdl/` artifacts (never run `stamp` without reconciling upstream drift first).
<!-- pdl-time:end -->

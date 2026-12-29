---
name: pdl-time
description: >-
  Align coding agents with human product and engineering intent across a top-down
  Product Development Lifecycle (Charter, Product Spec, Roadmap and Feature Specs,
  Implementation Plans) with decision tracking, upper-tier conflict gates, and
  optional tier owner alerts. Use when starting or governing a project lifecycle,
  defining business/product goals, writing specs or roadmaps, planning features
  with alignment guardrails, logging decisions, resolving ambiguous terminology,
  or checking drift in docs/pdl/.
license: MIT
metadata:
  version: "0.1.0"
  compatibility: claude-code, codex, antigravity, copilot
---

# PDL Time

Top-down Product Development Lifecycle for **human–agent alignment**, **surfacing implicit requirements**, and **eliminating term ambiguity**. State lives in `docs/pdl/`; files are the source of truth across sessions and agents.

## 1. Session Start & Routing

1. Locate this skill's `scripts/pdl.py` (relative to this `SKILL.md`).
2. If `docs/pdl/` does not exist in the target workspace, initialize it:
   `python3 <skill_dir>/scripts/pdl.py init --root .`
3. Read `docs/pdl/alerts.md` (if non-empty), `docs/pdl/decisions/INDEX.md`, and run `pdl.py status --root .` and `pdl.py check --root .`.
4. **Brownfield fast-path:** On an existing codebase whose `01-charter.md` is `draft`, inspect the repo (README, architecture, tests, recent commits) first and propose pre-filled drafts + `Surfaced Assumptions` instead of interviewing from a blank slate.
5. Route based on current state or user request, loading **only** the matching reference file:

| Target / State | Reference to Load | Artifact |
|---|---|---|
| Tier 1 missing or `draft` / Charter edit | [references/tier-1-charter.md](references/tier-1-charter.md) | `docs/pdl/01-charter.md` |
| Tier 2 missing or `draft` / Product Spec edit | [references/tier-2-product-spec.md](references/tier-2-product-spec.md) | `docs/pdl/02-product-spec.md` |
| Tier 3 Roadmap, Milestones, or Feature Spec | [references/tier-3-roadmap.md](references/tier-3-roadmap.md) | `docs/pdl/03-roadmap.md`, `features/<slug>.md` |
| Tier 4 Implementation Planning & Plan Updates | [references/tier-4-impl-plan.md](references/tier-4-impl-plan.md) | `docs/pdl/plans/<slug>/INDEX.md`, `step-NN-*.md` |
| Tier 4 Execution, Resume, Parallel & Closeout | [references/tier-4-execution.md](references/tier-4-execution.md) | `docs/pdl/plans/<slug>/` |
| Decisions, Upper-Tier Conflicts, Owners | [references/decisions-and-owners.md](references/decisions-and-owners.md) | `docs/pdl/decisions/`, `alerts.md` |
| Terminology, Glossary, or Term Ambiguity | [references/glossary.md](references/glossary.md) | `docs/pdl/glossary.md` |

## 2. Non-Negotiable Alignment Invariants

1. **Downward Constraint Compilation:** Never author Tier N without reading Tiers 1..N-1 (or running `pdl.py compile-header`) and embedding a concise `Inherited Alignment` / `Alignment Guardrail` plus any `## Vocabulary` definitions translated into concrete rules for that tier.
2. **One Contrastive Question at a Time:** During interviews, ask **one** focused question per turn. Prefer concrete trade-off pairs (e.g., *"Clean refactor vs. localized patch?"*) over abstract platitudes (*"Should code be clean?"*).
3. **Surface Implicit Assumptions:** Before marking any tier `approved`, list every inferred assumption under `Surfaced Assumptions` and get explicit user confirmation.
4. **Upper-Tier Conflict Gate:** If any choice at Tier N opposes or weakens a constraint in Tiers 1..N-1, **stop and ask the human** before proceeding. Record it via [references/decisions-and-owners.md](references/decisions-and-owners.md) with `Overrides-Upper-Tier` populated.
5. **Tier Owner Guard:** Before modifying any file whose `Owner:` is not `unassigned`:
   - If `Notify-On-Change: confirm`, stop and ask for explicit approval first.
   - If `Notify-On-Change: warn`, announce the change clearly and log an alert in `docs/pdl/alerts.md`.
6. **Subagent Handoff Boundary:** Dispatch coding subagents with `step-NN-*.md` + `Fast-Test-Command`. Subagents edit only code/tests — never `docs/pdl/` — and return changed files, verify output, `Discovered Assumptions`, and `Guardrail Conflicts` to the primary agent.
7. **No Rubber-Stamping Drift:** Never run `pdl.py stamp` just to silence `DRIFT`. Diff what changed upstream, re-run `compile-header`, reconcile affected downstream sections and pending `step-*.md` guardrails, confirm semantic changes with the user, then `stamp` and run `pdl.py check --root .`.
8. **Term Integrity:** Spot ambiguous or boundary-crossing terms during interviews; declare relied-on terms in `Vocabulary:` so they resolve to active entries in `docs/pdl/glossary.md`. Never silently reuse a term with a new meaning — narrow at the artifact level (`Specializes: <term>`) or deprecate it and record a DEC.

## 3. Quick Example (Why This Matters)

If `01-charter.md` sets **Stage: stabilization** (`Craft & Root-Cause > Speed`), then:
- `03-roadmap.md` forbids temporary shims in the stabilization milestone.
- Every `step-NN-*.md` in `plans/<slug>/` embeds: *"Alignment Guardrail: Fix root causes even if callers must be refactored; add regression tests first; no quick patches."*

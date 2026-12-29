# Tier 4a: Implementation Planning (`docs/pdl/plans/<slug>/`)

**Purpose:** Convert an approved Feature Spec into small, vertical-slice implementation steps (`step-NN-<name>.md`) where **every single step** embeds a compact **Alignment Guardrail** (and `## Vocabulary` when applicable) compiled from Tiers 1–3. For step execution, crash recovery, parallel runs, and closeout, load [tier-4-execution.md](tier-4-execution.md).

Templates: [../templates/plan-index.md](../templates/plan-index.md) and [../templates/plan-step.md](../templates/plan-step.md)

## 1. Preconditions

1. Ensure `docs/pdl/features/<slug>.md` exists and is `Status: approved`.
2. Run `python3 <skill_dir>/scripts/pdl.py check --root .` — resolve any upstream drift before planning.
3. Run `python3 <skill_dir>/scripts/pdl.py compile-header --root . --tier plan --feature <slug>` to generate `Aligned-With`, the compact **Alignment Guardrail** (target: 3–5 concrete bullets, <= 12 lines), and any uncapped `## Vocabulary` definitions.
4. Inspect existing codebase areas touched by the feature and search relevant decisions (`pdl.py decisions --query <area>`).

## 2. Planning Rules

1. **Vertical Slices:** Group steps into testable increments; avoid giant "backend only" steps with no verification.
2. **One Step = One Context Window / Commit:** If a step touches too many unrelated files or risks exceeding a single focused session, split it.
3. **Checks Matched to Project Strategy:** Honor the Feature Spec's Testing Strategy rather than forcing generic mocks. Every behavioral step defines concrete **Tests & Checks to Write First** (unit tests, integration tests, tolerance/invariant checks, golden comparisons, eval cases, or a declared `Exception: <reason>` for non-testable config/docs steps). Split `Fast-Test-Command` (per-step inner loop) from `Full-Test-Command` (feature/PR gate) in `INDEX.md`.
4. **Self-Contained Step Files (`step-NN-<name>.md`):** A fresh session or subagent reading *only* `step-NN-<name>.md` must know:
   - The **Alignment Guardrail** (plus any `## Vocabulary` definitions and active `Overrides-Upper-Tier` exceptions).
   - Exact `Files Touched`, `Needs:` dependencies (valid step IDs, acyclic), and `Covers:` (`AC-xx`).
   - Tests & checks to write first, implementation notes, and a runnable `## Verify` command.
5. **Parallel Marking (`∥ NN`):** Mark a step `∥ NN` (naming its peer step number, e.g. `∥ 02` on step `03`) in `INDEX.md` *only* when neither depends on the other (directly or transitively) and their `Files Touched` lists share nothing (including shared manifests, index files, or test files). When in doubt, keep sequential.
6. **Coverage & Gate:** Verify every `AC-xx` in `features/<slug>.md` maps to at least one step. Present the step summary, parallel groups, `Surfaced Assumptions`, and ask for approval + execution `Mode:` (`sequential` or `parallel`). On approval: set `Status: approved` and `Mode:` in `INDEX.md`, stamp both index and steps with `pdl.py stamp docs/pdl/plans/<slug>/INDEX.md docs/pdl/plans/<slug>/step-*.md --root .`, and run `pdl.py check --root .`.

## 3. Update Mode (Mid-Build Plan Changes)

When a feature spec changes or implementation surfaces a new step mid-build:

1. Set `Last-Stop: updating plan: <gist>` in `plans/<slug>/INDEX.md`.
2. Edit only `[ ]` steps. Never rewrite `[x]` done steps; add a new step (next free number) if rework is needed, or narrow a `[~]` step to what is already done and move the rest to a new step. Remove obsolete `[ ]` steps from `INDEX.md` and delete their files.
3. Re-check `Needs:`, `∥` marks, and `AC-xx` coverage, re-stamp modified files, and confirm the updated plan with the user before resuming [tier-4-execution.md](tier-4-execution.md).

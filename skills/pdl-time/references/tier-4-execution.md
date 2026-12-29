# Tier 4b: Execution, Resume & Closeout (`docs/pdl/plans/<slug>/`)

**Purpose:** Execute an approved Tier 4 plan step by step across context resets and coding subagents while preserving alignment guardrails, verifiable test evidence, and clean `docs/pdl/` state.

Planning & plan updates: [tier-4-impl-plan.md](tier-4-impl-plan.md) · Decisions & conflicts: [decisions-and-owners.md](decisions-and-owners.md)

## 1. Crash-Safe Resume Check

Before running any step (especially after a context reset or tool switch), reconcile three sources:

1. `plans/<slug>/INDEX.md` (or run `pdl.py status --root .` for next runnable & parallel-ready steps).
2. `git log --oneline -n 10` (look for `<slug> step NN:` commits).
3. `git status --porcelain` plus `pdl.py check --root .`.

| Finding | Action |
|---|---|
| All three agree and `check` is clean | Continue with the next `[ ]` step whose `Needs:` are `[x]`. |
| Step marked `[~]` in `INDEX.md` but its `<slug> step NN:` commit already exists | Reset hit between commit and index update: mark `[x]`, advance `Current:`, continue. |
| Uncommitted code changes exist | Mid-step work: read `Last-Stop:`, run `Fast-Test-Command`, and finish the step. **Never discard uncommitted work.** |
| `pdl.py check` reports `DRIFT` | **Stop.** Diff upstream changes, re-run `compile-header`, reconcile `INDEX.md` and pending `step-*.md` guardrails, confirm semantic changes with the user, then `stamp`. Never rubber-stamp drift. |
| Anything else disagrees | Stop, show the mismatch, and ask the user how to proceed. |

## 2. Per-Step Execution Loop

1. **Mark start:** Set the step to `[~]` and update `Current:` / `Last-Stop:` in `plans/<slug>/INDEX.md` before editing code.
2. **Checks first (honoring project Testing Strategy):** Write the step's listed tests/checks first and run them to confirm they fail for the expected reason (skip only when the step declares `Exception: <reason>`). If a listed test passes before any implementation, verify it can actually fail (e.g., break the targeted path briefly) so it proves real behavior.
3. **Implement & honor guardrails:** Follow the step's `Alignment Guardrail` and `## Vocabulary`. If implementation conflicts with an `AC-xx`, Product Invariant, or Charter Slider, **halt** and trigger the Upper-Tier Conflict Gate ([decisions-and-owners.md](decisions-and-owners.md)).
4. **Verify verbatim:** Run the step's `## Verify` command (and `Fast-Test-Command`) and quote the actual summary output verbatim in your response. Never report "should pass."
5. **3-hypothesis blocker rule:** If verification still fails after three distinct hypotheses, mark the step `[!]` in `INDEX.md`, record what was tried and observed under `Last-Stop:`, stop, and report instead of guessing further.
6. **Finish & commit:** Mark the step `[x]`, advance `Current:` in `INDEX.md`, and commit the step's code, tests, and `INDEX.md` together as `<slug> step NN: <name> (<AC-xx>)`. Never push or merge branches unless asked.

## 3. Subagent Handoff & Parallel Git-Worktree Dispatch

- **Dispatch contract:** Give each coding subagent only `step-NN-*.md` and `Fast-Test-Command` (plus workspace path). Do not require it to read Tiers 1–3.
- **Boundary & return:** Subagents edit only code and tests — never `docs/pdl/` — and return: `Status (done | blocked)`, `Changed Files`, `Verify Result` (verbatim output), `Discovered Assumptions`, and `Guardrail Conflicts` (if any). The primary agent updates `INDEX.md`, logs `DEC-NNN` decisions, and resolves conflicts.
- **Parallel worktree protocol** (when `Mode: parallel`, ready steps are marked `∥` with disjoint `Files Touched`, and the agent runtime supports isolated git worktrees; otherwise fall back to sequential):
  1. Mark each step in the parallel group `[~]` and set `Current: steps NN, MM (parallel)` in `INDEX.md` before dispatching.
  2. Dispatch one subagent per step in its own isolated git worktree (branched from the current HEAD, never from a stale default branch); tell each subagent which files sibling steps own so it does not touch them.
  3. After all subagents report back, merge finished branches in step order. On a non-trivial merge conflict, abort that merge, remove its worktree/branch, reset that step to `[ ]` with a `Last-Stop:` note, and run it sequentially afterwards.
  4. Run `Fast-Test-Command` (or `Full-Test-Command`) on the merged result, harvest any `Discovered Assumptions` / `Guardrail Conflicts` into `docs/pdl/`, mark finished steps `[x]` (or `[!]` if blocked), commit `INDEX.md` + `docs/pdl/` updates, and clean up merged worktrees and branches (`git worktree remove`, `git branch -d`).
  5. On resume after an interrupted parallel run (`git worktree list` shows active step worktrees), inspect each branch before marking `[x]` or discarding anything.

## 4. Feature Closeout (When All Steps Are `[x]`)

1. Run `Full-Test-Command` and `python3 <skill_dir>/scripts/pdl.py check --root . --strict`; quote both results verbatim and list any manual checks for the user.
2. **Promote durable outcomes into `docs/pdl/`:**
   - Lasting architecture or exception choices → `docs/pdl/decisions/DEC-NNN-*.md` + `pdl.py decisions --reindex`.
   - Lasting product invariants or newly pinned terms → update `02-product-spec.md` / `glossary.md` (respecting `Owner:` / `Notify-On-Change:`) and re-stamp.
3. Optionally write a short `plans/<slug>/recap.md` (what shipped, key `DEC-NNN` links, open follow-ups).
4. Set `Status: done` for the feature in `03-roadmap.md` and `Current: done` in `plans/<slug>/INDEX.md`, then archive the finished plan with `python3 <skill_dir>/scripts/pdl.py archive <slug> --root .` (moves it to `docs/pdl/archive/<YYYY-MM-DD>-<slug>/` so future Charter edits never flag drift on shipped plans).

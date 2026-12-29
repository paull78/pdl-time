<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <img alt="pdl-time" src="assets/logo-light.svg" width="280">
</picture>

Keep coding agents aligned with business goals, product rules, and specs across sessions, compactions, and subagents.

Works with Claude Code, Codex, Antigravity (`agy`), and GitHub Copilot. Requires Python 3.9+ from the standard library. `git` is optional and only needed for owner edit detection.

## Why it exists

In long projects, chat instructions vanish when a session resets, compacts, or hands off to a subagent. Pasting every strategy doc into one prompt wastes context and gets ignored. Without explicit project posture, an agent falls back on default habits, like patching a symptom during a cleanup refactor or overbuilding a throwaway prototype. Even with a spec on disk, the author and the agent can use the same domain word with two different meanings. `pdl-time` stores project intent in 4 small Markdown tiers under `docs/pdl/`, copies the governing rules and term definitions from upper tiers directly into each lower file, and records content hashes so upstream edits show up as drift on the next check.

## Quick start

Install with the Skills CLI for Claude Code, Codex, Antigravity, and GitHub Copilot:

```bash
# Project-local install
npx skills add paull78/pdl-time

# Or global install
npx skills add paull78/pdl-time -g
```

<details>
<summary>Other install methods (Claude Code plugin, Antigravity, or git clone without Node)</summary>

**Claude Code plugin / marketplace**
```text
/plugin marketplace add paull78/pdl-time
/plugin install pdl-time@pdl-time
```

**Antigravity (`agy`)**
```bash
agy plugin install https://github.com/paull78/pdl-time
```

**Manual `git clone` (no Node required)**
```bash
git clone https://github.com/paull78/pdl-time.git
cd pdl-time

# Global install (~/.agents/skills, ~/.claude/skills, ~/.copilot/skills)
./scripts/install.sh --scope global --agent all

# Or project-local install
./scripts/install.sh --scope project --target /path/to/your-repo --agent all
```

</details>

Then ask the agent to run `pdl-time`, invoke `/pdl-time`, or scaffold `docs/pdl/` directly:

```bash
# Use ~/.agents/skills/pdl-time/... if installed globally
python3 .agents/skills/pdl-time/scripts/pdl.py init --root .
```

`init` is safe on existing repos. It never overwrites files already inside `docs/pdl/`, only edits a fenced `<!-- pdl-time:start v1 --> ... <!-- pdl-time:end -->` block inside `AGENTS.md` and `.github/copilot-instructions.md`, and appends `@AGENTS.md` to `CLAUDE.md` if missing. On an existing codebase, the agent reads the repo first and proposes drafts with its inferred assumptions listed out, so you only review what is changing.

## The four tiers

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/tiers-dark.svg">
    <img alt="Four-tier alignment stack from Tier 1 Charter through Tier 2 Product Spec and Tier 3 Roadmap and Features down to Tier 4 Implementation Steps, flanked by Owners and Alerts, Decisions and Gates, and Scoped Glossary." src="assets/tiers-light.svg" width="860">
  </picture>
</p>

Each tier fixes one level of decisions, from company goals down to a single coding step. For Tiers 1 to 3, the agent asks one concrete trade-off question at a time, like root-cause refactor vs. localized patch. It lists inferred assumptions for confirmation and pins ambiguous domain words in `docs/pdl/glossary.md`.

Take a B2B SaaS team moving upmarket to enterprise accounts while stabilizing an auth API where expired tokens silently fell back to a cached user:

- Tier 1 (`01-charter.md`): enterprise reliability and security decide renewals. The stage is `stabilization`, so agents fix root causes and refactor callers over quick patches. Regression tests run with real inputs and never mock core logic just to pass.
- Tier 2 (`02-product-spec.md`): a stateless auth gateway that enforces tenant and session boundaries. Invalid credentials return deterministic `401` errors with no silent fallback. Quality gates require a real token-validator integration suite and a fast unit suite under `5s`.
- Tier 3 (`03-roadmap.md` and `features/auth-cleanup.md`): milestone `M1` covers Auth Hardening with no temporary shims. Feature `F-01` removes the legacy fallback, and `AC-01` requires expired tokens to return `401`, tested against the real token validator. `Vocabulary: token` resolves to `docs/pdl/glossary.md` as a signed JWT verified against the auth keyset.
- Tier 4 (`plans/auth-cleanup/step-01-remove-fallback.md`): `pdl.py compile-header` writes the compiled Alignment Guardrail and `token` definition into the step file. A fresh coding subagent reads that one file.

## How a feature runs

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/execution-dark.svg">
    <img alt="Four-stage feature execution flow: 1. Plan slices into step files with guardrails and parallel marks, 2. Resume reconciles INDEX and git state via pdl.py status, 3. Build step runs checks first and commits atomically sequentially or in parallel git worktrees, 4. Closeout runs full tests, promotes decisions and terms, and archives the plan. Bottom panels show mid-build plan updates on pending steps only, and safety stops after 3 failed tries or rule conflicts." src="assets/execution-light.svg" width="860">
  </picture>
</p>

Once a feature spec is approved, Tier 4 splits it into small steps and runs them across context resets and parallel worktrees:

1. Plan: split the feature into `step-NN-<name>.md` files holding the compiled guardrail, glossary terms, files touched, `Needs:` dependencies, `Covers:` acceptance criteria, tests to write first, and a runnable `## Verify` command. Independent steps that touch separate files can be marked `∥` to run in parallel.
2. Resume: run `pdl.py status` and `pdl.py check`, then reconcile `plans/<slug>/INDEX.md` with `git log` and `git status`. Keep uncommitted edits and finish the step instead of discarding them.
3. Build step: write checks first following the project testing strategy, implement the change, quote the actual `## Verify` output verbatim, and commit code, tests, and `INDEX.md` together. Parallel `∥` steps run in isolated git worktrees and merge in step order. After 3 failed tries, the agent marks the step `[!]` in `INDEX.md`, stops, and reports what it tried. If requirements change mid-build, it edits only `[ ]` pending steps and leaves `[x]` done steps alone.
4. Closeout: once every step is `[x]`, run the full test suite and `pdl.py check --strict`. Promote lasting decisions or newly pinned terms into `docs/pdl/`, mark the feature done, and run `pdl.py archive <slug>` to move the plan to `docs/pdl/archive/`.

## Drift, exceptions, and subagents

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/drift-dark.svg">
    <img alt="Upstream edits trigger pdl.py check to flag DRIFT on active downstream tiers while skipping archived plans. Lower-tier exceptions stop at the Conflict Gate and log a DEC-NNN override after human confirmation." src="assets/drift-light.svg" width="860">
  </picture>
</p>

When an upper file changes, like moving `01-charter.md` from `validation` to `stabilization`, `pdl.py check` flags every active downstream file whose hash no longer matches:

```text
ERROR: docs/pdl/02-product-spec.md: DRIFT detected against 'charter' (recorded=7a967fb7, current=e0a74b22)
ERROR: docs/pdl/03-roadmap.md: DRIFT detected against 'charter' (recorded=7a967fb7, current=e0a74b22)
ERROR: docs/pdl/features/auth-cleanup.md: DRIFT detected against 'charter' (recorded=7a967fb7, current=e0a74b22)
```

The agent diffs what changed upstream, updates affected downstream sections and pending steps, and confirms semantic changes with you before running `pdl.py stamp`. Archived plans under `docs/pdl/archive/` are skipped, so finished work does not trigger drift warnings. If a feature or step needs to bend an upper rule, the agent stops at the conflict gate and asks you. Approved exceptions are logged with `Overrides-Upper-Tier` in `docs/pdl/decisions/` so downstream guardrails carry the exact boundary.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/loop-dark.svg">
    <img alt="Multi-agent handoff loop: Primary Agent interviews, compiles headers, and writes docs/pdl; Coding Subagents read only step-NN-*.md and edit code and tests only; pdl.py check --strict validates hashes, steps, glossary, and owned tiers, escalating drift or conflicts back to the human." src="assets/loop-light.svg" width="860">
  </picture>
</p>

The primary agent is the only writer of `docs/pdl/`. Each coding subagent receives only its `step-NN-*.md` file and fast test command, edits code and tests only, and returns its diff, verbatim test output, any discovered assumptions, and any guardrail conflicts.

## Files in `docs/pdl/`

`init` wires 3 root entrypoints: `AGENTS.md` for Codex and `agy`, `CLAUDE.md` importing `@AGENTS.md` for Claude Code, and `.github/copilot-instructions.md` pointing GitHub Copilot to `AGENTS.md` and `docs/pdl/`.

| File | What it holds | What `pdl.py check` catches |
|---|---|---|
| `01-charter.md` | Company or author goals, current stage, value sliders, testing strategy, non-goals | Missing metadata; hashes strategy sections while leaving prose under `## Identity` unhashed |
| `02-product-spec.md` | Target users, charter fit, product invariants, quality gates, non-goals | Upstream charter drift and declared `Vocabulary:` term drift |
| `03-roadmap.md` | Verifiable milestones (`M1`, `M2`...), milestone postures, feature index | Charter, product spec, and `Vocabulary:` drift |
| `features/<slug>.md` | Feature behavior, acceptance criteria (`AC-xx`), testing strategy, assumptions | Upstream and `Vocabulary:` drift; approved features missing a testing strategy |
| `plans/<slug>/` | Step board (`INDEX.md`) and coding steps (`step-NN-*.md`) | Upstream and `Vocabulary:` drift (skips drift on `[x]` steps), missing or cyclic `Needs:`, uncovered `AC-xx`, empty guardrails or `Verify` blocks |
| `archive/<date>-<slug>/` | Completed plans moved out by `pdl.py archive` | Skipped by `check` and `status` |
| `decisions/` | Decision records (`DEC-NNN-*.md`), rejected options, `Overrides-Upper-Tier` exceptions, `INDEX.md` | Invalid tiers, out-of-sync `decisions/INDEX.md`, active overrides |
| `glossary.md` (optional) | Shared domain terms scoped to `project-wide` or a single tier | Invalid scopes, overlapping active definitions, unknown or deprecated `Vocabulary:` references |
| `alerts.md` | Notices when an owned tier (`Owner:` + `Notify-On-Change:`) is edited | Git edits to owned files and deduplicated alert logging (`--record-alerts`) |

## CLI reference (`pdl.py`)

Run commands from the project root. Replace `<skill_dir>` with `.agents/skills/pdl-time`, `.claude/skills/pdl-time`, `.github/skills/pdl-time`, or `~/.agents/skills/pdl-time`. Every command accepts `--root <dir>` and `--json`.

| Command | Purpose | Extra flags |
|---|---|---|
| `init` | Scaffold `docs/pdl/` and wire agent entrypoints | `--skip-agents` |
| `check` | Validate tiers, steps, `Needs:` DAG, `AC-xx` coverage, drift, decisions, glossary, and owned edits | `--strict`, `--record-alerts`, `--no-git`, `--git-ref <ref>` |
| `status` | Print session summary of tiers, alerts, active plans, and ready or `∥` parallel steps | `--no-git` |
| `archive <slug>` | Move a finished plan to `docs/pdl/archive/<YYYY-MM-DD>-<slug>/` | `--date <YYYY-MM-DD>`, `--force` |
| `compile-header` | Emit `Aligned-With`, guardrails, and uncapped `## Vocabulary` | `--tier {product,roadmap,feature,plan}`, `--milestone`, `--feature`, `--max-lines` |
| `stamp <files...>` | Update `Aligned-With` hashes on tier files and `step-*.md` files | |
| `decisions` | Search decisions or regenerate `decisions/INDEX.md` | `--query`, `--tier`, `--status`, `--overrides-only`, `--reindex` |
| `terms` | List or search glossary entries | `--query` |

```bash
# Check where a project is and which steps are ready next
python3 <skill_dir>/scripts/pdl.py status --root .

# Run as a CI gate (fail on warnings or drift)
python3 <skill_dir>/scripts/pdl.py check --root . --strict --json

# Compile guardrails and glossary terms for a feature plan
python3 <skill_dir>/scripts/pdl.py compile-header --root . --tier plan --feature auth-cleanup

# Archive a finished plan during feature closeout
python3 <skill_dir>/scripts/pdl.py archive auth-cleanup --root .
```

## When to use it

Use `pdl-time` on projects spanning multiple sessions, milestones, or agents where trade-offs like craft vs. speed, testing boundaries, and domain vocabulary need to hold from business goals down to commits. Skip it for throwaway scripts or single-session experiments where a short prompt works.

## Theory and development

[THEORETICAL_FOUNDATIONS.md](THEORETICAL_FOUNDATIONS.md) covers the formal model: Conway's Law applied to document tiers, scoped ubiquitous language, and what is enforced by code vs. protocol. [PROJECT_DESIGN.md](PROJECT_DESIGN.md) keeps the misalignment root-cause analysis, architecture rationale, and resolved design decisions.

The self-contained skill lives in `skills/pdl-time/` with `SKILL.md`, `references/`, `templates/`, and `scripts/pdl.py`. `.claude-plugin/` holds Claude Code and `agy` manifests, `assets/` holds the light and dark SVGs, and `scripts/install.sh` installs from a local clone without Node. `tests/test_pdl.py` holds the standard library tests, and `.github/workflows/ci.yml` runs them on Python 3.9, 3.11, and 3.15.3 with an installer smoke test.

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).

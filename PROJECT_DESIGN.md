# `pdl-time` — Project Design & Architecture Specification

**Status:** Implemented Architecture Rationale (`v0.1.0`)  
**Target:** Multi-agent Product Development Lifecycle skill & plugin (`Claude Code`, `Codex`, `Antigravity (agy)`, `GitHub Copilot`)

> This document captures the misalignment root-cause analysis, architecture rationale, and resolved design decisions. For current installation, `docs/pdl/` file layout, and CLI flags, see [README.md](README.md) (single source of truth). For formal justification and enforcement boundaries, see [THEORETICAL_FOUNDATIONS.md](THEORETICAL_FOUNDATIONS.md).

---

## 1. The Misalignment Problem & Mitigation Strategies

`pdl-time` treats **human–agent misalignment** as the primary failure mode of agentic software engineering, rather than a secondary documentation concern. Below are the four specific facets of misalignment and how the skill mitigates each one structurally.

### 1.1 Root Cause 1: Limited Context Window & Compaction Decay (Directive Loss)

**The problem:**  
Agents operate inside finite, sliding context windows. Directives communicated in chat vanish across sessions, context compactions, and subagent boundaries. Conversely, dumping every business, product, and architecture document into a single giant `CLAUDE.md` / `AGENTS.md` wastes token budget and degrades instruction adherence ("lost in the middle"), while linking 4–5 upstream documents without distillation causes coding subagents to either burn tokens re-reading everything or skip reading upstream context altogether.

**Mitigations in `pdl-time`:**
1. **Progressive Disclosure Skill Packaging:**  
   `SKILL.md` is kept lean (~60–100 lines) as a router and invariant rulebook. Tier-specific interview protocols and templates live in `references/` and `templates/` and are loaded *only* when authoring or updating that specific tier.
2. **Downward Constraint Compilation (`Inherited Alignment` Blocks):**  
   Rather than merely pointing downward artifacts at upper-tier files, creating a lower tier **distills and embeds** the governing constraints from above directly into the lower artifact:
   - Each Tier 3 Feature Spec embeds a compact `Inherited Alignment` block compiled from Tier 1 (Charter) + Tier 2 (Product Spec) + the parent Milestone in Tier 3a (Roadmap).
   - Each Tier 4 Implementation Step (`step-NN-*.md`) opens with a self-contained **Alignment Guardrail** (plus uncapped `## Vocabulary` definitions when applicable) so a fresh session or isolated subagent with zero prior chat history knows both *what* to implement and *how* to make micro-decisions.
3. **Two-Layer Searchable Decision Memory:**  
   Decisions are split between a scannable `decisions/INDEX.md` (one line per decision with ID, tier, tags, status, and upper-tier conflict flag) and full `DEC-NNN-*.md` records, backed by a lightweight CLI search (`pdl.py decisions --query ...`). Agents scan the index or query only relevant decisions instead of loading full rationale logs into context.

---

### 1.2 Root Cause 2: Value & Default-Prior Mismatch

**The problem:**  
When given an underspecified task, LLMs fall back on statistical training defaults—often optimizing for *plausible local completion* (a quick localized patch, silent fallback error handling, speculative abstraction, or excessive scope) rather than the human's actual strategic posture. A coding agent cannot infer from a bug report alone whether the project is in *fast startup validation mode* (favor speed and reversibility) or *stabilization & tech-debt paydown mode* (favor structural refactoring and strict regression tests).

**Mitigations in `pdl-time`:**
1. **Explicit Engineering Value Sliders in Tier 1 (Charter):**  
   Tier 1 does not stop at "business model and goals." It explicitly translates business/author stage into ranked **Engineering Posture Sliders** (with concrete tie-breakers):
   - *Delivery Speed* vs. *Structural Craft*
   - *Tech-Debt Paydown / Root-Cause Fixes* vs. *Localized Workarounds*
   - *Experimentation / Reversibility* vs. *Production Hardening*
   - *Simplicity / Minimal Dependencies* vs. *Extensibility / Abstractions*
   - *Backward Compatibility* vs. *Clean Breaking Changes*
2. **Concrete Behavioral Translation Across Tiers:**  
   Every tier translates upstream values into operational rules for its own abstraction level. For example:
   - **Charter (Tier 1):** Stage = *Stabilization & Tech-Debt Removal* (`Craft & Root-Cause > Speed`).
   - **Product Spec (Tier 2):** Product invariant = *Reliability and deterministic behavior over new feature surface*.
   - **Roadmap Milestone (Tier 3):** Milestone M1 posture = *Refactor & Harden* (forbids temporary shims).
   - **Implementation Step (Tier 4):** Guardrail = *"Eliminate root cause even if it requires refactoring callers; write a failing regression test before fixing; reject quick patches."*
3. **Milestone-Scoped Posture Overrides:**  
   Projects evolve across phases. Tier 3 (`03-roadmap.md`) allows a milestone to declare an explicit posture shift (e.g., *M1 = Validation MVP* vs. *M2 = Hardening*) with justification linked back to Tier 1, ensuring coding agents track *current* phase priorities rather than stale defaults.

---

### 1.3 Root Cause 3: Implicit Requirements Trapped in the Human's Brain

**The problem:**  
Humans carry crucial constraints mentally ("never touch the legacy billing schema," "this is a solo-maintained tool so avoid heavy infra," "a 200ms p99 regression is unacceptable") and rarely volunteer them in prose prompts. Open-ended questions like *"What are your non-functional requirements?"* yield generic platitudes (*"fast, clean, well-tested"*) rather than actionable trade-offs.

**Mitigations in `pdl-time`:**
1. **Contrastive Trade-Off Interviews:**  
   During tier authoring, `pdl-time` asks one focused, concrete trade-off question at a time—forcing choices between competing goods rather than asking abstract quality questions (e.g., *"If fixing this cleanly takes 3× longer than a localized patch, which should the agent pick right now?"*).
2. **Pre-Flight Assumption Surfacing:**  
   Before any tier is marked `approved`, the agent must present an explicit **`Surfaced Assumptions`** list containing every assumption it had to infer on its own (deployment model, tenancy, backwards compatibility, error handling, dependency policy). Humans are far better at spotting and correcting wrong assumptions than authoring exhaustive specs from a blank page.
3. **Explicit Non-Goals & Anti-Patterns ("Negative Space"):**  
   Every tier includes an explicit `Non-Goals & Forbidden Shortcuts` section so agents know what *not* to build or optimize for.

---

### 1.4 Root Cause 4: Silent Drift, Accidental Overrides, & Stakeholder Blind Spots

**The problem:**  
Even well-aligned specs decay when: (a) an implementation step quietly violates a product or business constraint for convenience, (b) an upper tier pivots while lower specs/plans remain unchanged, or (c) an agent edits a strategic tier without the responsible human owner noticing.

**Mitigations in `pdl-time`:**
1. **Mandatory Upper-Tier Conflict / Override Gate:**  
   If a decision or spec/plan choice at Tier N contradicts or weakens a rule in Tiers 1..N-1:
   - The agent **must halt** and obtain explicit human confirmation before recording it.
   - The decision record **must** set `Overrides-Upper-Tier: <Tier & Rule>` and state blast radius, justification, and whether it is a **scoped temporary exception** or an **upper-tier pivot** requiring upstream amendment.
   - Active overrides are pinned at the top of `decisions/INDEX.md` and propagated into downstream `Inherited Alignment` headers.
2. **Deterministic Drift Detection (`pdl.py check`):**  
   Each lower tier (including pending Tier 4 `step-*.md` files) records a parent alignment digest (`Aligned-With` hashes of upstream alignment sections plus `glossary:<hash>` for effective declared terms). Running `pdl.py check` detects when an upstream tier or active glossary definition changed without re-aligning downstream specs/plans/steps.
3. **Optional Tier Owners & Change Warning System:**  
   Every tier artifact supports optional metadata (`Owner`, `Notify-On-Change: none | warn | confirm`). Modifying an owned tier triggers an in-session warning/confirmation gate and records a deduplicated review task in `docs/pdl/alerts.md` via `pdl.py check --record-alerts`.

---

## 2. Consolidated Architecture Summary

To avoid documentation drift, exact directory trees, installation guides, and CLI flags live in [README.md](README.md). Below is the architectural summary of the shipped subsystems:

### 2.1 Four-Tier Product Development Lifecycle (Standalone under `docs/pdl/`)

1. **Tier 1 — Charter (`01-charter.md`):** Splits unhashed `## Identity` prose from hashed `## Objectives & Business Model`, **Engineering Value Sliders**, **Testing Strategy**, and explicit non-goals.
2. **Tier 2 — Product Spec (`02-product-spec.md`):** Target users, Charter fit, system boundaries, product invariants, quality gates, non-goals, and compiled `Inherited Alignment`.
3. **Tier 3 — Roadmap & Detailed Feature Specifications (`03-roadmap.md` + `features/<slug>.md`):** Verifiable milestones (`M1`, `M2`…) with milestone postures and per-feature Product Owner specs (`AC-xx`, per-AC Testing Strategy, `Surfaced Assumptions`, `Inherited Alignment`).
4. **Tier 4 — Implementation Plans (`plans/<slug>/INDEX.md` + `step-NN-<name>.md`):** Vertical slices sized to one context window/commit. Each step carries a compiled **Alignment Guardrail**, `Aligned-With: plan:<hash>`, files touched, tests/checks to write first, and a runnable `Verify` command, with an explicit subagent handoff and execution contract in `skills/pdl-time/references/tier-4-execution.md`.

### 2.2 Decision Tracking, Tier Ownership & Scoped Glossary

- **Decision Ledger (`decisions/DEC-NNN-*.md` + `decisions/INDEX.md`):** Captures impactful decisions across tiers with `Overrides-Upper-Tier` conflict gates; active overrides are pinned at the top of `decisions/INDEX.md` and compiled into downstream guardrails.
- **Optional Tier Owners (`Owner` + `Notify-On-Change: none | warn | confirm`):** Gates in-session edits and logs deduplicated review tasks in `docs/pdl/alerts.md` via `pdl.py check --record-alerts`.
- **Scoped, Compiled Glossary (`docs/pdl/glossary.md`, optional):** Canonical terms scoped to `project-wide | charter | product | roadmap | feature | plan` (strict uniqueness on overlapping scopes). Artifacts declare relied-on terms via `Vocabulary:`; `pdl.py compile-header` emits an uncapped `## Vocabulary` block using tier-aware scope precedence, and `pdl.py check` validates scope validity, uniqueness, deprecation warnings, and targeted `glossary:<hash>` drift.

### 2.3 Zero-Dependency CLI & Multi-Agent Packaging

- **CLI (`skills/pdl-time/scripts/pdl.py`):** Python 3.9+ stdlib-only subcommands (`init`, `check`, `status`, `archive`, `compile-header`, `stamp`, `decisions`, `terms`) — see [README.md](README.md) for full syntax and flags.
- **Portability:** Single self-contained skill under `skills/pdl-time/` with progressive `references/` and `templates/`, agent-agnostic protocols (no tool-specific primitives), plugin manifests in `.claude-plugin/`, and non-destructive wiring into `AGENTS.md`, `CLAUDE.md`, and `.github/copilot-instructions.md` with portable `pdl.py` lookup paths.

---

## 3. Pre-Implementation Design Questions (Resolved)

1. **Hash / Drift Sensitivity:** Resolved with section-scoped SHA-256 digests (`ALIGNMENT_SECTIONS` in `pdl.py`), splitting Charter `## Identity` (unhashed prose) from `## Objectives & Business Model` (hashed) and hashing `glossary:<hash>` only for terms an artifact effectively declares, plus `plan:<hash>` on pending `step-*.md` files (skipping `- [x]` completed steps).
2. **Solo vs. Team Owner Friction:** Resolved by defaulting `Owner: unassigned` and `Notify-On-Change: none` so solo repos carry zero alert overhead while teams opt in per tier.
3. **Tier 3 Split (`03-roadmap.md` + `features/<slug>.md`):** Kept split so milestones stay scannable while individual features hold detailed ACs, Testing Strategy, and `Surfaced Assumptions` (trivial chores stay inline).
4. **Copilot & Codex Skill Discovery:** Verified against GitHub Copilot docs (`.github/skills/` project, `~/.copilot/skills/` personal) and Codex/Antigravity (`.agents/skills/` / `~/.agents/skills/`), wired by `scripts/install.sh` and portable lookup paths in `templates/agents-snippet.md`.
5. **Alignment Guardrail Length:** Resolved by capping structural guardrail bullets via `--max-lines` (default 10) while emitting `## Vocabulary` in a dedicated uncapped section so canonical term definitions are never silently truncated.

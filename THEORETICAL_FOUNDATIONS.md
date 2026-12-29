# Theoretical Foundations of the PDL Structure

Companion to `PROJECT_DESIGN.md`. This document states the theory that justifies the
tier structure, the drift mechanism, and the override gate — starting from Conway's Law
and extending it to human + agent systems.

---

## 1. The problem, stated formally

Agent-assisted development fails alignment in three distinct ways:

1. **Bounded context** — the decision-maker (an agent session) cannot hold or retrieve
   the full constraint set at decision time. Constraints exist in the system but do not
   reach the decision point.
2. **Value divergence** — even with full context, the decision-maker's priorities may
   differ from the author's. Constraints reach the decision point but do not bind.
3. **Term ambiguity** — the decision-maker and the author use the same word with
   different meanings. Constraints reach the decision point and bind, but bind to the
   wrong referent. This failure is *invisible*: communication appears to succeed.

All three are *communication* failures. Alignment is therefore a property of the
**communication topology**, not of individual artifacts. The PDL tier stack is designed
as that topology.

## 2. Starting point: Conway's Law

> "Organizations which design systems … are constrained to produce designs which are
> copies of the communication structures of these organizations."
> — Melvin Conway, *How Do Committees Invent?*, 1968

Two readings matter here:

- **Descriptive**: architecture mirrors org structure. Implication: to get a different
  architecture you need a different communication structure.
- **Prescriptive (inverse Conway**, commonly attributed to Andy Cope, 2014): the
  communication structure can be deliberately designed to *produce* the desired
  architecture.

PDL's claim: in a human + agent system, the "organization" is the ensemble of humans,
agent sessions, and artifacts. Its communication structure is not an org chart — it is
the document hierarchy, the session boundaries, and the decision gates. Unlike human
orgs, this structure is **fully explicit and machine-checkable**, so inverse Conway
applies here not as a heuristic but as an engineering discipline.

## 3. The tier stack as a quotient of the decision space

Let *D* be the full decision space of the project (every technical and strategic choice).
Each tier defines a **quotient** of *D*: it fixes a subset of degrees of freedom and
leaves the rest open for the tiers below.

| Tier | Artifact | Fixes (quotient) | Leaves open |
|---|---|---|---|
| 1 | Charter | purpose, success metric, value sliders, non-goals | everything product-level |
| 2 | Product Spec | problem, users, invariants, non-goals | sequencing, capability detail |
| 3a | Roadmap | milestones, postures, order | feature behavior |
| 3b | Feature Spec | capability behavior (AC-xx), inherited alignment | implementation |
| 4 | Plan / steps | slices, guardrails | nothing (terminal tier) |

Two properties make this more than a metaphor:

- **Monotone refinement.** Tier *N+1* adds refinements of tiers ≤ *N*, never negations.
  A negation requires an `Overrides-Upper-Tier` record (§7). The constraint set therefore
  forms a partial order with a unique maximum (the charter).
- **Sufficiency.** The `Inherited Alignment` block and the per-step Alignment Guardrail
  are *compiled projections* of upstream constraints onto the tier's decision space —
  sufficient statistics for in-scope decisions, given upstream stability.

Sufficiency is the formal answer to bounded context: the hierarchy exists so that every
decision point carries its own constraint summary, rather than requiring retrieval from
a central store no session can hold. It is also the formal answer to value divergence:
the charter's **Engineering Value Sliders** are global tie-breakers, and the posture
chain (Tier 1 → 3a → 4) carries the *current* tie-breaker down to the decision point.

## 4. Terminology: a scoped, compiled ubiquitous language

The third failure mode (§1.3) is **term ambiguity**: two decision-makers use the same
word with different meanings. Conway's Law predicts exactly where this bites —
**interface boundaries between committees** — and tier boundaries are decision-space
boundaries (§3). A term crossing a tier boundary without a pinned meaning is an
unenforced interface.

Eric Evans's *Ubiquitous Language* (DDD, 2003) is the classic answer: one language,
shared by team and code, defined once. But DDD assumes a single co-located team; PDL
spans layers and sessions that cannot co-locate. The correct shape is a **layered,
scoped, compiled** language:

1. **Single source of truth, scoped.** A project-level glossary (`docs/pdl/glossary.md`)
   holds canonical entries: `term`, `definition`, `scope` (`project-wide | charter | product | roadmap | feature | plan`),
   `aliases`, `forbidden synonyms`, `status` (active | deprecated), `introduced-by`
   (DEC-NNN). Exactly one active definition per overlapping `(term, scope)` pair.
2. **Specialization, not redefinition.** Because `project-wide` overlaps every tier
   scope under strict P7 uniqueness, narrowing a `project-wide` term (`Specializes: <term>`)
   happens at the **artifact level** (inside the artifact's Alignment/Vocabulary
   section) or under a distinct canonical term name; disjoint tier scopes (e.g.,
   `roadmap` vs. `plan`) remain legal. Redefinition requires deprecating the old
   meaning and a DEC record (§7): a term's meaning change is a structural change to the
   communication topology and gets the same governance as a posture shift.
3. **Compiled into decision points.** When a lower tier is authored, `compile-header`
   projects the active definitions of its effective `Vocabulary:` terms into a
   dedicated, uncapped `## Vocabulary` block (picking target-tier scope first, then
   nearest upstream tier). This extends sufficiency (P1) to semantics: a fresh session
   resolving "what does X mean *here*?" reads the artifact, not a central store it may
   never load. The glossary is the source; artifacts carry the compiled projection.
4. **Ambiguity declared, not assumed.** Where a word legitimately carries two meanings
   ("account" vs "profile"), the glossary records both as distinct scoped terms with
   explicit disambiguation ("not to be confused with"). Overlapping scopes with
   conflicting definitions are a check *error*, not a convention.
5. **Explicit declaration over fuzzy detection.** Artifacts declare the canonical terms
   they rely on (a `Vocabulary:` metadata line). `pdl.py check` validates that declared
   terms exist and are active, that no two active definitions collide, and that
   deprecated terms are not used in new or approved content. No NLP-style term sniffing:
   false positives would train users to ignore the check.

Entries are written only when needed — when a term crosses a tier boundary, carries
more than one meaning, or has driven a wrong decision. A solo project with no ambiguity
needs no glossary; the structure degenerates gracefully (cf. §9, owners).

**Why not a glossary nobody reads?** Because an uncompiled glossary violates P3
(self-containedness): the decision point must carry the meaning, not point at a store.
**Why not enforce naming in code?** Canonical terms kebab-case to identifiers (the
ubiquitous-language-to-code direction), but machine-checking code against the glossary
is out of scope for a lightweight skill; the glossary governs *documents and decisions*,
which is where PDL's leverage is.

## 5. Why a hierarchy — and not a graph or a flat set

Conway's Law says structure follows communication; PDL additionally needs a
**deterministic conflict-resolution order**. A hierarchy gives the constraint set a
partial order in which any two constraints are comparable through the chain, and
"upstream wins" resolves every conflict without tie-breaking heuristics.

Two established results support the shape:

- **Herbert Simon (1962), *The Architecture of Complexity***: hierarchical systems that
  are *near-decomposable* — strong internal coupling, weak cross-hierarchy coupling —
  evolve faster and more stably than flat equivalents. PDL tiers are near-decomposable
  decision layers: a change inside a feature plan rarely invalidates the charter; a
  charter change invalidates everything below it (which is why drift detection is
  hierarchical, top-down).
- **David Parnas (1972), *On the Criteria To Be Used in Decomposing Systems into
  Modules***: module boundaries hide design decisions from other modules. PDL applies
  the same principle to *decisions* rather than code: each tier hides its internals from
  above and exposes a stable interface (invariants, posture) below. The Tier-4 guardrail
  inverts Parnas at the bottom: at the implementer level, hide nothing — expose every
  constraint in scope.

## 6. Drift as communication breakdown

If the tier stack *is* the communication structure, then its failure modes are the
org's failure modes, made mechanical:

| Mechanism | Org analogue | Formal reading |
|---|---|---|
| `Aligned-With` hashes | "the teams were notified" | checksum of each communication path (upstream section → downstream artifact) |
| `pdl.py check` | audit / compliance | integrity check of the topology |
| `Owner` + `Notify-On-Change` | decision rights (RACI) | change to an owned tier without sign-off is an unauthorized structure change |
| `Overrides-Upper-Tier` | documented exception process | every deviation from the topology is recorded, scoped, attributable |

**Bounded staleness.** The window between an upstream change and its downstream
detection is bounded by the check cadence (CI hook or session-start check). PDL thus
accepts *eventual consistency* between tiers and bounds the inconsistency window,
instead of pretending strong consistency (one live document, always current) is
achievable across independent sessions.

## 7. Escalation and override

A flat "upstream always wins" rule is unworkable: real implementation surfaces
constraints upstream did not anticipate. PDL's answer is that contradiction is legal
**only as a recorded override**:

- the record names the tier and rule overridden, the blast radius, the justification,
  and the scope — *scoped temporary exception* or *upper-tier pivot*;
- a temporary exception lets downstream deviate visibly — pinned in `decisions/INDEX.md`
  and compiled into downstream guardrails via `compile-header` — while upstream
  alignment hashes remain deterministic;
- a pivot requires the upstream amendment, linked from the record.

Every deviation from the communication structure is therefore visible and attributable.
This is the organizational exception process, enforced mechanically rather than
socially — which matters because the primary readers of the structure are agents,
not people.

## 8. Falsifiable claims

The structure is justified exactly when these hold. Some are **machine-enforced** by
`pdl.py` and the test suite; others are **protocol-enforced** by agent invariants and
human approval gates (because checking semantic contradiction in free prose requires
judgment, not hashes):

**Machine-enforced (`pdl.py check`, `compile-header`, `stamp`):**
- **P4 — Bounded staleness.** Drift between an upstream alignment change (including
  Charter objectives, glossary definitions of declared terms, and plan alignment into
  pending `step-*.md` files) and detection is at most one `check` interval. *(drift/hash
  and `check --strict` tests)*
- **P6 — Semantic sufficiency.** Any declared `Vocabulary:` term resolves to an active
  glossary entry, is projected uncapped into `## Vocabulary` by `compile-header` with
  tier-aware scope precedence, and is drift-hashed (`glossary:<hash>`). *(vocabulary
  compilation and glossary-drift tests)*
- **P7 — Scoped uniqueness.** Glossary scopes are restricted to canonical tier names
  plus `project-wide`, and overlapping active definitions for the same term are rejected
  by `check`. *(scope validation and collision tests)*
- **P3 (structural) — Step self-containedness.** Every `plans/*/step-*.md` file must
  carry a non-placeholder `## Alignment Guardrail`, a runnable `## Verify`, and a fresh
  `plan:<hash>` (unless completed via `- [x]` in `INDEX.md`). *(plan-step validation and
  subprocess CLI tests)*

**Protocol-enforced (agent invariants & human gates, assisted by `pdl.py`):**
- **P1 — Sufficiency.** A decision within tier *N*'s scope made from tier *N*'s artifact
  plus its compiled alignment and vocabulary does not contradict tiers 1..*N*−1 while
  upstream is stable. *(assisted by `compile-header` + drift detection)*
- **P2 — Monotonicity.** No tier artifact negates an upstream constraint without an
  `Overrides-Upper-Tier` decision record. *(enforced by the Upper-Tier Conflict Gate;
  pinned in `decisions/INDEX.md` and `compile-header` once recorded)*
- **P5 — Escalation totality.** Every contradiction is either logged as an override or
  caught before approval; structural drift and deprecated-term usage are caught
  mechanically by `check`, while semantic contradictions rely on conflict gates.
- **P8 — Monotone semantics.** Narrowing happens at the artifact level without silent
  redefinition; `check` warns on deprecated-term usages and flags edits to active
  definitions, while linking deprecation to a DEC record is protocol-enforced.

If the machine-enforced checks fail or the protocol gates are skipped, the hierarchy
degrades into theater.

## 9. Consequences: why each piece exists

- **`decisions/` ledger** — the commit log of the communication structure: searchable
  history of every structural change (decision, override, posture shift).
- **`alerts.md`** — the unread-messages queue: pending owner notifications and drift
  alerts, so nothing waits on a human to notice.
- **`glossary.md`** — the semantic ledger: canonical term definitions, the source of the
  compiled projections that artifacts carry (§4).
- **Value sliders in the charter** — global tie-breakers for undecidable downstream
  conflicts; the posture chain carries the current one to the decision point.
- **Owners optional** — layer collapse for small orgs: a solo author holds all tiers,
  and the structure degenerates gracefully instead of becoming bureaucracy.
- **`check` as a CLI, not a human process** — machine-enforced communication integrity,
  because agents are the primary readers and cannot be relied on to self-audit.

## 10. Related work

- Conway (1968), *How Do Committees Invent?* — communication structure ↔ architecture.
- Simon (1962), *The Architecture of Complexity* — hierarchies and near-decomposability.
- Parnas (1972), *On the Criteria To Be Used in Decomposing Systems into Modules* —
  information hiding; PDL hides decisions, not code.
- Evans (2003), *Domain-Driven Design* — ubiquitous language; PDL's is scoped and
  compiled rather than single-team (§4).
- Cope (2014), *Inverse Conway's Law* — designing the structure deliberately.
- Skelton & Pais (2019), *Team Topologies* — cognitive-load budgets; PDL's per-tier
  sufficiency is the artifact analogue of a team's cognitive-load limit.

## 11. Limits of the analogy

Honesty about where the mapping breaks:

- Human org communication structures **emerge**; PDL's is **designed**. The law's
  predictive power weakens here; the design's power grows.
- Human teams internalize constraints tacitly; agents do not. PDL deliberately
  over-specifies (guardrails, inherited alignment, compiled blocks) — redundancy is a
  feature, not a smell.
- Conway's Law describes *one* organization at *one* time. PDL spans humans, many
  agents, and time: sessions are colleagues who cannot speak. **Past sessions are
  colleagues that cannot speak; artifacts are their testimony.** This is the strongest
  statement of why self-containedness (P3) is the load-bearing property — the artifact
  must carry the full communication history of its scope, because no other channel
  exists.

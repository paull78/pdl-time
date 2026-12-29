# Decisions, Upper-Tier Conflict Gates & Tier Ownership

Templates: [../templates/decision.md](../templates/decision.md), [../templates/decisions-index.md](../templates/decisions-index.md), [../templates/alerts.md](../templates/alerts.md)

## 1. Decision Tracking (`docs/pdl/decisions/`)

Record a decision whenever a choice meaningfully constrains future work at any tier (business/stage pivot, product invariant, architecture choice, scope cut, or trade-off exception). Skip trivial local code formatting choices.

### Searching Existing Decisions
- Always scan `docs/pdl/decisions/INDEX.md` or query via CLI before opening individual files:
  `python3 <skill_dir>/scripts/pdl.py decisions --root . --query <keyword>`
  `python3 <skill_dir>/scripts/pdl.py decisions --root . --tier product --overrides-only`

### Writing a Decision (`DEC-NNN-<slug>.md`)
1. Pick the next sequential ID (`DEC-001`, `DEC-002`, …).
2. Fill all header fields: `ID`, `Tier` (`charter | product | roadmap | feature | plan`), `Date`, `Status` (`active | superseded | expired`), `Tags`, `Owner`, `Overrides-Upper-Tier` (`none` or `<tier: rule>`).
3. Include **Context**, **Decision**, **Why & Alternatives Rejected**, and **Blast Radius**.
4. Regenerate the index: `python3 <skill_dir>/scripts/pdl.py decisions --root . --reindex`.

---

## 2. Upper-Tier Conflict / Override Gate

If a proposed decision, feature spec, or implementation choice at Tier N **contradicts or weakens** a goal, invariant, non-goal, or value slider in Tiers 1..N-1:

1. **HALT immediately.** Never silently override an upper tier.
2. **Present the conflict explicitly** to the human:
   - What Tier N wants to do.
   - Which exact rule in Tiers 1..N-1 it violates (cite file and section/rule).
   - Two clear paths:
     - **Path A — Scoped Exception:** Keep the upper tier intact and record a bounded exception (`Overrides-Upper-Tier: <tier>: <rule>`), including expiry/conditions (e.g., *"Valid only for F-02 MVP; must be removed in M2"*).
     - **Path B — Upper-Tier Pivot:** Amend the upper tier first (respecting Tier Owner rules below), mark the old decision `superseded`, and propagate drift updates downward.
3. **Propagate:** Any active `Overrides-Upper-Tier` decision is pinned in `decisions/INDEX.md` and included in `pdl.py compile-header` output so downstream agents know the exact boundary of the exception.

---

## 3. Optional Tier Owners & Change Warnings

Every tier document (`01-charter.md`, `02-product-spec.md`, `03-roadmap.md`, `features/<slug>.md`, `plans/<slug>/INDEX.md`) supports:
- `Owner:` `@handle`, `name`, `self`, or `unassigned`
- `Notify-On-Change:` `none | warn | confirm`

### Pre-Edit Protocol
Before modifying an artifact whose `Owner` is neither empty nor `unassigned`:
- **`Notify-On-Change: confirm`:** Stop and explicitly ask the user before editing:
  *"This modifies `<file>` (Tier `<N>`), owned by `<Owner>`. Confirm you want to proceed and record an owner change alert."*
- **`Notify-On-Change: warn`:** State clearly in your response that an owned tier is being modified and log an alert.
- **`Notify-On-Change: none`:** Edit normally without alert noise.

### Recording & Reviewing Alerts (`docs/pdl/alerts.md`)
- Whenever an owned tier changes, append (or run `pdl.py check --root . --record-alerts`; git-based owner-change detection is on by default — use `--no-git` to skip it or `--git-ref <ref>` to compare against a ref) an entry to `docs/pdl/alerts.md` with:
  - Date, Tier & File, Owner, Summary of Change, Linked `DEC-NNN` (if any), and Downstream Tiers Impacted.
- Owners/humans review and mark resolved alerts `[x]` (or acknowledge via `pdl.py check` once downstream artifacts are re-aligned).

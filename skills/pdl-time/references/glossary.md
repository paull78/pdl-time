# Glossary Protocol (`docs/pdl/glossary.md`)

`docs/pdl/glossary.md` is the source of truth for canonical project terms; tier artifacts carry the compiled projection (`Vocabulary:` metadata line + `## Vocabulary` definitions embedded by `pdl.py compile-header`) so fresh sessions resolve term meanings locally.

Template: [../templates/glossary.md](../templates/glossary.md)

## When to Add an Entry

Add a term **only** when it:
1. **Crosses a tier boundary** without an obvious shared meaning.
2. **Carries more than one meaning** (record each with disjoint scopes and clear disambiguation).
3. **Has caused a wrong decision** (pin the intended meaning so it cannot recur).

The glossary is optional — `pdl.py check` skips it silently if absent.

## Entry Fields & Scope Rules

Each H2/H3 block holds: **Term**, **Definition**, **Scope**, **Aliases**, **Forbidden Synonyms**, **Status** (`active | deprecated`), **Introduced-By** (`DEC-NNN`).

- **Valid scopes:** `project-wide | charter | product | roadmap | feature | plan`.
- **Uniqueness:** At most one `active` entry per `(term, scope)` pair. Overlapping active scopes (identical scopes, or either side `project-wide`) fail `pdl.py check`. Disjoint tier scopes (e.g., `roadmap` vs. `plan`) are allowed; `compile-header` picks the target tier first, else the nearest upstream tier.

## Specialization vs. Redefinition

- **Narrowing (allowed):** Because `project-wide` collides with any tier scope for the same term, narrow a `project-wide` term at the **artifact level** (`Specializes: <term>` inside the artifact's Alignment/Vocabulary section), or introduce a distinct canonical term name.
- **Redefining (gated):** Never silently change a term's meaning. Mark the old entry `Status: deprecated`, log a `DEC-NNN` ([decisions-and-owners.md](decisions-and-owners.md)), and add the replacement. `pdl.py check` warns on any `Vocabulary:` referencing only deprecated entries; editing an active definition flags `glossary` drift on artifacts using that term.

## Authoring Artifacts

1. Declare canonical terms in `- **Vocabulary:** term-a, term-b` (checked explicitly — no fuzzy prose sniffing).
2. Run `pdl.py compile-header` to embed `## Vocabulary` definitions (uncapped by `--max-lines`) and `pdl.py stamp` to pin `glossary:<hash>`.
3. Search existing terms with `pdl.py terms --root . --query <text>`.

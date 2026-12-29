# Project Glossary

Optional single source of truth for canonical terms. Add an entry only when a term crosses a tier boundary, has multiple meanings, or caused a wrong decision. Artifacts declare terms via `- **Vocabulary:** term-a, term-b`; `pdl.py compile-header` embeds matching definitions and `pdl.py check` validates uniqueness and status.

- **Valid scopes:** `project-wide | charter | product | roadmap | feature | plan` (overlapping active scopes for the same term fail `check`).
- **Changing meaning:** narrow a `project-wide` term at the artifact level (`Specializes: <term>`), or deprecate the old entry (`Status: deprecated`) with a `DEC-NNN` record.

<!--
Entry skeleton — copy below this comment and fill in:

## <term>

- **Term:** <canonical-term>
- **Definition:** <one precise meaning>
- **Scope:** project-wide | charter | product | roadmap | feature | plan
- **Aliases:** <alternative spellings, or none>
- **Forbidden Synonyms:** <words not to use for this meaning, or none>
- **Status:** active
- **Introduced-By:** DEC-NNN

Example:
## workspace
- **Term:** workspace
- **Definition:** Top-level container owning projects, features, and plans.
- **Scope:** project-wide
- **Aliases:** Workspace
- **Forbidden Synonyms:** site, installation
- **Status:** active
- **Introduced-By:** DEC-001
-->

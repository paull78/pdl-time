#!/usr/bin/env python3
"""Zero-dependency CLI for pdl-time lifecycle validation, drift detection,
decision search, glossary search, header compilation, and tier owner change alerts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "templates"

META_LINE_RE = re.compile(
    r"^(?:-\s*)?\*{0,2}([A-Za-z][A-Za-z0-9-]*)(?::\*{0,2}|\*{0,2}:)\s*(.*?)\s*$"
)
H1_RE = re.compile(r"^#\s+(.+?)\s*$")
H2_RE = re.compile(r"^##\s+(.+?)\s*$")
H3_RE = re.compile(r"^###\s+(.+?)\s*$")
ALIGNED_PAIR_RE = re.compile(r"([a-z0-9_-]+)\s*:\s*([0-9a-f]{6,64})")

VALID_TIERS = {"charter", "product", "roadmap", "feature", "plan", "plan-step"}
VALID_DECISION_TIERS = {"charter", "product", "roadmap", "feature", "plan"}
VALID_GLOSSARY_SCOPES = {"project-wide", "charter", "product", "roadmap", "feature", "plan"}
VALID_NOTIFY = {"none", "warn", "confirm"}

ALIGNMENT_SECTIONS: dict[str, tuple[str, ...]] = {
    "charter": (
        "objectives & business model",
        "engineering posture & value sliders",
        "testing strategy",
        "non-goals & forbidden shortcuts",
    ),
    "product": (
        "inherited alignment",
        "product invariants",
        "testing & quality gates",
        "non-goals & boundaries",
    ),
    "roadmap": (
        "inherited alignment",
        "milestones",
    ),
    "feature": (
        "inherited alignment",
        "scope & non-goals",
        "acceptance criteria",
        "testing strategy",
        "surfaced assumptions",
    ),
    "plan": (
        "inherited alignment",
        "alignment guardrail",
        "vocabulary",
    ),
}

COMPLETED_STEP_LINK_RE = re.compile(r"^\s*-\s*\[[xX]\].*?\(([^)]+\.md)\)")
PLAN_INDEX_STEP_RE = re.compile(r"^\s*-\s*\[( |~|x|X|!)\]\s*(.*)$")
STEP_FILE_ID_RE = re.compile(r"^step-(\d+)\b", re.IGNORECASE)
AC_ID_RE = re.compile(r"\bAC-\d+\b")
PARALLEL_PEERS_RE = re.compile(r"(?:∥|\|\|)\s*([0-9,\s]+)")
ANGLE_PLACEHOLDER_RE = re.compile(r"<[^<>]+>")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _update_fence_state(
    line: str, fence: tuple[str, int] | None
) -> tuple[tuple[str, int] | None, bool]:
    """Update CommonMark fenced-code state. Returns (new_fence, is_fence_or_inside)."""
    if fence is None:
        m = FENCE_OPEN_RE.match(line)
        if m:
            marker, rest = m.group(1), m.group(2)
            if marker[0] == "`" and "`" in rest:
                return None, False
            return (marker[0], len(marker)), True
        return None, False

    ch, length = fence
    stripped_l = line.lstrip(" ")
    indent = len(line) - len(stripped_l)
    core = stripped_l.rstrip()
    if indent <= 3 and len(core) >= length and set(core) == {ch}:
        return None, True
    return fence, True


def pdl_dir(root: Path) -> Path:
    return root / "docs" / "pdl"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_metadata(text: str) -> dict[str, str]:
    """Parse header Key: Value metadata appearing before the first H2 section."""
    meta: dict[str, str] = {}
    fence: tuple[str, int] | None = None
    for line in text.splitlines():
        fence, in_fence = _update_fence_state(line, fence)
        if in_fence:
            continue
        if H2_RE.match(line):
            break
        m = META_LINE_RE.match(line.strip())
        if m:
            key = m.group(1).strip().lower()
            val = m.group(2).strip()
            meta[key] = val
    return meta


def parse_title(text: str) -> str:
    for line in text.splitlines():
        m = H1_RE.match(line.strip())
        if m:
            return m.group(1).strip()
    return ""


def parse_h2_sections(text: str) -> dict[str, str]:
    """Split markdown into lowercase H2 heading -> section body."""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    fence: tuple[str, int] | None = None
    for line in text.splitlines():
        fence, in_fence = _update_fence_state(line, fence)
        if in_fence:
            if current is not None:
                buf.append(line)
            continue
        m = H2_RE.match(line.strip())
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = m.group(1).strip().lower()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def parse_h3_subsections(section_body: str) -> dict[str, str]:
    """Split a section body into H3 heading -> subsection body."""
    subs: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    fence: tuple[str, int] | None = None
    for line in section_body.splitlines():
        fence, in_fence = _update_fence_state(line, fence)
        if in_fence:
            if current is not None:
                buf.append(line)
            continue
        m = H3_RE.match(line.strip())
        if m:
            if current is not None:
                subs[current] = "\n".join(buf).strip()
            current = m.group(1).strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        subs[current] = "\n".join(buf).strip()
    return subs


def normalize_for_hash(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def compute_alignment_hash(path: Path, tier: str) -> str:
    """Compute an 8-char SHA-256 over the alignment-critical sections of a tier."""
    text = read_text(path)
    meta = parse_metadata(text)
    sections = parse_h2_sections(text)

    parts: list[str] = []
    if tier == "charter" and "stage" in meta:
        parts.append(f"stage:{meta['stage'].lower()}")
    if tier == "feature" and "milestone" in meta:
        parts.append(f"milestone:{meta['milestone'].lower()}")

    target_headings = ALIGNMENT_SECTIONS.get(tier, ())
    matched = [f"## {h}\n{sections[h]}" for h in target_headings if h in sections]
    if matched:
        parts.extend(matched)
    else:
        body_lines = [
            ln
            for ln in text.splitlines()
            if not (META_LINE_RE.match(ln.strip()) and ln.strip().lower().startswith(("- **updated:", "updated:", "- **status:", "status:", "- **aligned-with:", "aligned-with:")))
        ]
        parts.append("\n".join(body_lines))

    payload = normalize_for_hash("\n".join(parts))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def parse_aligned_with(raw: str) -> dict[str, str]:
    if not raw or raw.lower() in {"pending", "none", "n/a"}:
        return {}
    return {k.lower(): v.lower() for k, v in ALIGNED_PAIR_RE.findall(raw)}


def format_aligned_with(mapping: dict[str, str]) -> str:
    if not mapping:
        return "pending"
    order = ["charter", "product", "roadmap", "feature", "plan", "glossary"]
    items = [f"{k}:{mapping[k]}" for k in order if k in mapping]
    for k, v in mapping.items():
        if k not in order:
            items.append(f"{k}:{v}")
    return ", ".join(items)


def load_template(name: str) -> str:
    return read_text(TEMPLATES_DIR / name)


GLOSSARY_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
GLOSSARY_FIELD_RE = re.compile(
    r"^(?:-\s*)?\*{0,2}([A-Za-z][A-Za-z0-9 -]*?)(?::\*{0,2}|\*{0,2}:)\s*(.*?)\s*$"
)
GLOSSARY_STRUCTURAL_HEADINGS = {"entries", "index", "overview", "terms", "glossary"}


def parse_glossary_entries(text: str) -> list[dict[str, str]]:
    """Parse glossary entries from docs/pdl/glossary.md.

    Entries are H2/H3 blocks whose body carries `**Field:** value` lines: term,
    definition, scope, aliases, forbidden synonyms, status, introduced-by.
    HTML comments — the template skeleton and worked example — are stripped
    first. Field keys are normalized to lowercase-hyphenated form
    ("Forbidden Synonyms" -> "forbidden-synonyms"). Duplicate headings are
    preserved so overlapping-scope collisions stay visible.
    """
    cleaned = GLOSSARY_COMMENT_RE.sub("", text)
    entries: list[dict[str, str]] = []
    heading: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if heading is None:
            return
        fields: dict[str, str] = {}
        for line in buf:
            m = GLOSSARY_FIELD_RE.match(line.strip())
            if m:
                key = m.group(1).strip().lower().replace(" ", "-")
                fields[key] = m.group(2).strip()
        term = fields.get("term") or heading
        if not term or term.lower() in GLOSSARY_STRUCTURAL_HEADINGS:
            return
        entries.append(
            {
                "term": term,
                "definition": fields.get("definition", ""),
                "scope": fields.get("scope", "project-wide"),
                "aliases": fields.get("aliases", ""),
                "forbidden-synonyms": fields.get("forbidden-synonyms", ""),
                "status": fields.get("status", "active").lower(),
                "introduced-by": fields.get("introduced-by", ""),
            }
        )

    fence: tuple[str, int] | None = None
    for line in cleaned.splitlines():
        fence, in_fence = _update_fence_state(line, fence)
        if in_fence:
            if heading is not None:
                buf.append(line)
            continue
        stripped = line.strip()
        m = H2_RE.match(stripped) or H3_RE.match(stripped)
        if m:
            flush()
            heading = m.group(1).strip()
            buf = []
        elif heading is not None:
            buf.append(line)
    flush()
    return entries


def glossary_entry_matches(entry: dict[str, str], term: str) -> bool:
    """True if the entry's term or aliases match `term` (case-insensitive)."""
    q = term.strip().lower()
    if not q:
        return False
    if entry.get("term", "").strip().lower() == q:
        return True
    aliases = {a.strip().lower() for a in re.split(r"[,;]", entry.get("aliases", ""))}
    return q in aliases


def glossary_scopes_overlap(scope_a: str, scope_b: str) -> bool:
    """Scopes overlap when identical, or when either side is project-wide."""
    a = scope_a.strip().lower()
    b = scope_b.strip().lower()
    if not a or not b:
        return True
    return a == b or a == "project-wide" or b == "project-wide"


def split_vocabulary(raw: str) -> list[str]:
    """Split a `Vocabulary:` declaration into unique terms (placeholders skipped)."""
    terms: list[str] = []
    for part in re.split(r"[,;]", raw):
        t = part.strip().strip("`")
        if not t or (t.startswith("<") and t.endswith(">")):
            continue
        if t.lower() not in {existing.lower() for existing in terms}:
            terms.append(t)
    return terms


GLOSSARY_SCOPE_CHAIN: dict[str, tuple[str, ...]] = {
    "charter": ("charter", "project-wide"),
    "product": ("product", "charter", "project-wide"),
    "roadmap": ("roadmap", "product", "charter", "project-wide"),
    "feature": ("feature", "roadmap", "product", "charter", "project-wide"),
    "plan": ("plan", "feature", "roadmap", "product", "charter", "project-wide"),
    "plan-step": ("plan", "feature", "roadmap", "product", "charter", "project-wide"),
}


def resolve_glossary_entry(
    entries: list[dict[str, str]],
    term: str,
    target_tier: str,
) -> dict[str, str] | None:
    """Resolve one active glossary entry for `term` using target-tier-first scope precedence."""
    active_matches = [
        e for e in entries if e["status"] == "active" and glossary_entry_matches(e, term)
    ]
    if not active_matches:
        return None
    for scope in GLOSSARY_SCOPE_CHAIN.get(target_tier, ("project-wide",)):
        for entry in active_matches:
            if entry["scope"].strip().lower() == scope:
                return entry
    return active_matches[0]


def collect_effective_vocabulary(
    root: Path,
    target_tier: str,
    feature_slug: str | None = None,
    own_terms: list[str] | None = None,
) -> list[str]:
    """Terms declared via `Vocabulary:` in upstream tiers plus the target artifact itself."""
    base = pdl_dir(root)
    order_map = {
        "charter": ["charter"],
        "product": ["charter", "product"],
        "roadmap": ["charter", "product", "roadmap"],
        "feature": ["charter", "product", "roadmap", "feature"],
        "plan": ["charter", "product", "roadmap", "feature", "plan"],
    }
    tier_paths: dict[str, Path] = {
        "charter": base / "01-charter.md",
        "product": base / "02-product-spec.md",
        "roadmap": base / "03-roadmap.md",
    }
    if feature_slug:
        tier_paths["feature"] = base / "features" / f"{feature_slug}.md"
        tier_paths["plan"] = base / "plans" / feature_slug / "INDEX.md"

    terms: list[str] = []
    seen: set[str] = set()
    for t in order_map.get(target_tier, []):
        p = tier_paths.get(t)
        if p and p.exists():
            for term in split_vocabulary(parse_metadata(read_text(p)).get("vocabulary", "")):
                low = term.lower()
                if low not in seen:
                    seen.add(low)
                    terms.append(term)
    for term in own_terms or []:
        low = term.lower()
        if low not in seen:
            seen.add(low)
            terms.append(term)
    return terms


def resolve_effective_vocabulary(
    root: Path,
    target_tier: str,
    feature_slug: str | None = None,
    own_terms: list[str] | None = None,
) -> list[dict[str, str]]:
    """Resolve active glossary definitions for all effective Vocabulary terms of a target tier."""
    glossary_path = pdl_dir(root) / "glossary.md"
    if not glossary_path.exists():
        return []
    entries = parse_glossary_entries(read_text(glossary_path))
    resolved: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str]] = set()
    for term in collect_effective_vocabulary(root, target_tier, feature_slug, own_terms):
        match = resolve_glossary_entry(entries, term, target_tier)
        if not match:
            continue
        key = (match["term"].lower(), match["scope"].lower())
        if key not in seen_keys:
            seen_keys.add(key)
            resolved.append(
                {
                    "term": match["term"],
                    "scope": match["scope"],
                    "definition": match["definition"],
                }
            )
    return resolved


def compute_glossary_hash(
    root: Path,
    target_tier: str,
    feature_slug: str | None = None,
    own_terms: list[str] | None = None,
) -> str | None:
    """Compute an 8-char SHA-256 over active definitions of effective Vocabulary terms."""
    resolved = resolve_effective_vocabulary(root, target_tier, feature_slug, own_terms)
    if not resolved:
        return None
    parts = [
        f"{e['term'].lower()}|{e['scope'].lower()}|{normalize_for_hash(e['definition'])}"
        for e in sorted(resolved, key=lambda item: (item["term"].lower(), item["scope"].lower()))
    ]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:8]


def upsert_marked_block(path: Path, block: str, start_marker: str, end_marker: str) -> str:
    """Insert or replace a marker-delimited block in path. Returns action taken."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(block.rstrip() + "\n", encoding="utf-8")
        return "created"

    existing = read_text(path)
    replacement = block.strip()
    if start_marker in existing and end_marker in existing:
        pattern = re.compile(
            re.escape(start_marker) + r".*?" + re.escape(end_marker),
            re.DOTALL,
        )
        # Replace via lambda so backslash sequences in the block (\1, \g<...>)
        # round-trip literally instead of being read as regex template escapes.
        updated = pattern.sub(lambda _: replacement, existing, count=1)
        if updated != existing:
            path.write_text(updated, encoding="utf-8")
            return "updated"
        return "unchanged"

    if start_marker in existing:
        # Corrupted file: start marker with no end marker. Repair in place by
        # replacing from the start marker through EOF, keeping what precedes it.
        head = existing.split(start_marker, 1)[0]
        sep = "\n\n" if head.strip() else ""
        path.write_text(head.rstrip() + sep + replacement + "\n", encoding="utf-8")
        return "updated"

    sep = "\n\n" if existing.strip() else ""
    path.write_text(existing.rstrip() + sep + block.rstrip() + "\n", encoding="utf-8")
    return "appended"


def wire_agent_entrypoints(root: Path) -> list[str]:
    actions: list[str] = []
    snippet = load_template("agents-snippet.md")
    start = "<!-- pdl-time:start v1 -->"
    end = "<!-- pdl-time:end -->"

    agents_md = root / "AGENTS.md"
    res = upsert_marked_block(agents_md, snippet, start, end)
    actions.append(f"AGENTS.md: {res}")

    claude_md = root / "CLAUDE.md"
    if not claude_md.exists():
        claude_md.write_text("@AGENTS.md\n", encoding="utf-8")
        actions.append("CLAUDE.md: created (@AGENTS.md)")
    else:
        c_text = read_text(claude_md)
        if "@AGENTS.md" not in c_text:
            sep = "\n\n" if c_text.strip() else ""
            claude_md.write_text(c_text.rstrip() + sep + "@AGENTS.md\n", encoding="utf-8")
            actions.append("CLAUDE.md: appended @AGENTS.md")
        else:
            actions.append("CLAUDE.md: unchanged")

    copilot_md = root / ".github" / "copilot-instructions.md"
    copilot_block = (
        f"{start}\n"
        "Follow the `pdl-time` workflow documented in `AGENTS.md` and `docs/pdl/`.\n"
        "Before editing code, read the active implementation step's `Alignment Guardrail`, "
        "`docs/pdl/decisions/INDEX.md`, and `docs/pdl/alerts.md`.\n"
        f"{end}"
    )
    c_res = upsert_marked_block(copilot_md, copilot_block, start, end)
    actions.append(f".github/copilot-instructions.md: {c_res}")
    return actions


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    base = pdl_dir(root)
    created: list[str] = []

    dirs = [base, base / "features", base / "plans", base / "decisions"]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    today = dt.date.today().isoformat()
    skeletons = {
        base / "01-charter.md": "01-charter.md",
        base / "02-product-spec.md": "02-product-spec.md",
        base / "03-roadmap.md": "03-roadmap.md",
        base / "glossary.md": "glossary.md",
        base / "decisions" / "INDEX.md": "decisions-index.md",
        base / "alerts.md": "alerts.md",
    }
    for dest, tpl_name in skeletons.items():
        if not dest.exists():
            content = load_template(tpl_name).replace("YYYY-MM-DD", today)
            dest.write_text(content, encoding="utf-8")
            created.append(str(dest.relative_to(root)))

    agent_actions: list[str] = []
    if not args.skip_agents:
        agent_actions = wire_agent_entrypoints(root)

    if args.json:
        print(json.dumps({"root": str(root), "created": created, "agents": agent_actions}, indent=2))
    else:
        print(f"Initialized pdl-time in {base}")
        if created:
            for item in created:
                print(f"  + {item}")
        else:
            print("  (docs/pdl/ files already present; none overwritten)")
        for act in agent_actions:
            print(f"  * {act}")
    return 0


def scan_decisions(root: Path) -> list[dict[str, Any]]:
    dec_dir = pdl_dir(root) / "decisions"
    if not dec_dir.exists():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(dec_dir.glob("DEC-*.md")):
        text = read_text(path)
        meta = parse_metadata(text)
        title = parse_title(text)
        # Strip leading "DEC-NNN:" prefix from display title if present
        clean_title = re.sub(r"^DEC-\d+\s*[:·-]\s*", "", title).strip() or path.stem
        # The DEC-*.md glob guarantees the stem carries at least one dash.
        stem_parts = path.stem.split("-")
        dec_id = meta.get("id") or f"{stem_parts[0]}-{stem_parts[1]}"
        override = meta.get("overrides-upper-tier", "none").strip()
        records.append(
            {
                "id": dec_id,
                "tier": meta.get("tier", "").lower(),
                "date": meta.get("date", ""),
                "status": meta.get("status", "active").lower(),
                "owner": meta.get("owner", "unassigned"),
                "tags": meta.get("tags", ""),
                "overrides_upper_tier": override,
                "is_override": override.lower() not in {"", "none", "n/a", "false"},
                "title": clean_title,
                "file": path.name,
                "path": str(path),
                "body": text,
            }
        )
    return records


def render_decisions_index(records: list[dict[str, Any]]) -> str:
    overrides = [r for r in records if r["is_override"] and r["status"] == "active"]
    lines = [
        "# Decision Ledger",
        "",
        "Compact index of impactful decisions across all PDL tiers. Scan this file or query `pdl.py decisions --query <term>` before introducing changes or opening individual `DEC-NNN-*.md` records.",
        "",
        "## Active Upper-Tier Overrides",
        "",
    ]
    if overrides:
        for r in overrides:
            lines.append(
                f"- **{r['id']}** ({r['tier']}) overrides `{r['overrides_upper_tier']}` — {r['title']} ([{r['file']}]({r['file']}))"
            )
    else:
        lines.append("- None.")

    lines.extend(
        [
            "",
            "## All Decisions",
            "",
            "| ID | Tier | Status | Overrides Upper Tier | Tags | Title | File |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for r in records:
        ov = (r["overrides_upper_tier"] if r["is_override"] else "none").replace("|", "\\|")
        # Escape pipes so overrides/titles/tags cannot break the markdown table rows.
        tags = (r["tags"] or "-").replace("|", "\\|")
        title = r["title"].replace("|", "\\|")
        lines.append(
            f"| {r['id']} | {r['tier'] or '-'} | {r['status']} | {ov} | {tags} | {title} | [{r['file']}]({r['file']}) |"
        )
    lines.append("")
    return "\n".join(lines)


def cmd_decisions(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    records = scan_decisions(root)

    if args.reindex:
        idx_path = pdl_dir(root) / "decisions" / "INDEX.md"
        idx_path.parent.mkdir(parents=True, exist_ok=True)
        idx_path.write_text(render_decisions_index(records), encoding="utf-8")
        if (
            not args.json
            and not args.query
            and not args.overrides_only
            and not args.tier
            and not args.status
        ):
            print(f"Reindexed {len(records)} decision(s) in {idx_path}")
            return 0

    filtered = records
    if args.tier:
        t = args.tier.lower()
        filtered = [r for r in filtered if r["tier"] == t]
    if args.status:
        s = args.status.lower()
        filtered = [r for r in filtered if r["status"] == s]
    if args.overrides_only:
        filtered = [r for r in filtered if r["is_override"]]
    if args.query:
        q = args.query.lower()
        filtered = [
            r
            for r in filtered
            if q in r["id"].lower()
            or q in r["title"].lower()
            or q in r["tags"].lower()
            or q in r["overrides_upper_tier"].lower()
            or q in r["body"].lower()
        ]

    if args.json:
        out = [{k: v for k, v in r.items() if k != "body"} for r in filtered]
        print(json.dumps(out, indent=2))
    else:
        if not filtered:
            print("No matching decisions found.")
        else:
            for r in filtered:
                ov_badge = f" [OVERRIDES: {r['overrides_upper_tier']}]" if r["is_override"] else ""
                print(f"{r['id']} ({r['tier']}, {r['status']}){ov_badge}: {r['title']} -> docs/pdl/decisions/{r['file']}")
    return 0


def cmd_terms(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    glossary_path = pdl_dir(root) / "glossary.md"
    entries = parse_glossary_entries(read_text(glossary_path)) if glossary_path.exists() else []

    if args.query:
        q = args.query.lower()
        entries = [
            e
            for e in entries
            if q in e["term"].lower()
            or q in e["definition"].lower()
            or q in e["aliases"].lower()
            or q in e["forbidden-synonyms"].lower()
        ]

    if args.json:
        print(json.dumps(entries, indent=2))
        return 0

    if not glossary_path.exists():
        print("No glossary at docs/pdl/glossary.md (glossary is optional; `pdl.py init` scaffolds one).")
    elif not entries:
        print("No matching glossary entries.")
    else:
        for e in entries:
            print(f"{e['term']} ({e['scope']}, {e['status']}): {e['definition']}")
    return 0


PLACEHOLDER_RE = re.compile(r"^(?:\*\*[^*]+:\*\*\s*)?<[^<>]+>$")


def extract_bullets(section_body: str, limit: int = 5) -> list[str]:
    bullets: list[str] = []
    for raw in section_body.splitlines():
        line = raw.strip()
        if line.startswith("- ") and not line.startswith("<!--"):
            item = line[2:].strip()
            if PLACEHOLDER_RE.match(item):
                continue
            bullets.append(item)
        if len(bullets) >= limit:
            break
    return bullets


def build_upstream_hashes(
    root: Path,
    target_tier: str,
    feature_slug: str | None = None,
    own_terms: list[str] | None = None,
) -> dict[str, str]:
    base = pdl_dir(root)
    hashes: dict[str, str] = {}
    need_order = {
        "product": ["charter"],
        "roadmap": ["charter", "product"],
        "feature": ["charter", "product", "roadmap"],
        "plan": ["charter", "product", "roadmap", "feature"],
    }.get(target_tier, [])

    tier_paths = {
        "charter": base / "01-charter.md",
        "product": base / "02-product-spec.md",
        "roadmap": base / "03-roadmap.md",
    }
    if feature_slug:
        tier_paths["feature"] = base / "features" / f"{feature_slug}.md"

    for t in need_order:
        p = tier_paths.get(t)
        if p and p.exists():
            hashes[t] = compute_alignment_hash(p, t)

    glossary_hash = compute_glossary_hash(root, target_tier, feature_slug, own_terms)
    if glossary_hash:
        hashes["glossary"] = glossary_hash
    return hashes


def compile_alignment_bullets(
    root: Path,
    target_tier: str,
    milestone: str | None = None,
    feature_slug: str | None = None,
) -> tuple[dict[str, str], list[str], list[dict[str, str]]]:
    base = pdl_dir(root)
    hashes = build_upstream_hashes(root, target_tier, feature_slug)
    bullets: list[str] = []

    charter_path = base / "01-charter.md"
    if charter_path.exists():
        c_text = read_text(charter_path)
        c_meta = parse_metadata(c_text)
        c_sec = parse_h2_sections(c_text)
        stage = c_meta.get("stage", "unspecified")
        bullets.append(f"**Charter Stage ({stage}):** Honor Tier 1 posture (`charter:{hashes.get('charter', '?')}`).")
    else:
        c_sec = {}

    # Surface active Upper-Tier Overrides immediately so no agent misses intentional exceptions
    active_overrides = [
        r for r in scan_decisions(root) if r["is_override"] and r["status"] == "active"
    ]
    for r in active_overrides[:2]:
        bullets.append(
            f"**Active Override ({r['id']}):** `{r['overrides_upper_tier']}` — {r['title']}"
        )

    if c_sec:
        for b in extract_bullets(c_sec.get("engineering posture & value sliders", ""), limit=2 if target_tier == "plan" else 3):
            bullets.append(b)
        for tb in extract_bullets(c_sec.get("testing strategy", ""), limit=1 if target_tier == "plan" else 2):
            bullets.append(f"**Testing Rule:** {tb}")
        for ng in extract_bullets(c_sec.get("non-goals & forbidden shortcuts", ""), limit=1 if target_tier == "plan" else 2):
            bullets.append(f"**Forbidden:** {ng}")

    if target_tier in {"roadmap", "feature", "plan"}:
        prod_path = base / "02-product-spec.md"
        if prod_path.exists():
            p_sec = parse_h2_sections(read_text(prod_path))
            for inv in extract_bullets(p_sec.get("product invariants", ""), limit=1 if target_tier == "plan" else 2):
                bullets.append(f"**Product Invariant:** {inv}")
            for gate in extract_bullets(p_sec.get("testing & quality gates", ""), limit=1):
                bullets.append(f"**Quality Gate:** {gate}")

    if target_tier in {"feature", "plan"}:
        road_path = base / "03-roadmap.md"
        resolved_milestone = milestone
        feat_path = base / "features" / f"{feature_slug}.md" if feature_slug else None
        if not resolved_milestone and feat_path and feat_path.exists():
            resolved_milestone = parse_metadata(read_text(feat_path)).get("milestone")

        if road_path.exists() and resolved_milestone:
            r_sec = parse_h2_sections(read_text(road_path))
            subs = parse_h3_subsections(r_sec.get("milestones", ""))
            for heading, body in subs.items():
                if re.match(rf"^{re.escape(resolved_milestone)}\b", heading, re.IGNORECASE):
                    for ln in body.splitlines():
                        if "milestone posture" in ln.lower():
                            bullets.append(ln.strip().lstrip("- "))
                            break
                    break

    if target_tier == "plan" and feature_slug:
        feat_path = base / "features" / f"{feature_slug}.md"
        if feat_path.exists():
            f_sec = parse_h2_sections(read_text(feat_path))
            for ac in extract_bullets(f_sec.get("acceptance criteria", ""), limit=2):
                bullets.append(f"**Feature Target:** {ac}")
            for ft in extract_bullets(f_sec.get("testing strategy", ""), limit=1):
                bullets.append(f"**Feature Testing:** {ft}")

    vocabulary = resolve_effective_vocabulary(root, target_tier, feature_slug)
    return hashes, bullets, vocabulary


def cmd_compile_header(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    feature_slug = args.feature
    hashes, bullets, vocabulary = compile_alignment_bullets(
        root,
        target_tier=args.tier,
        milestone=args.milestone,
        feature_slug=feature_slug,
    )
    aligned_str = format_aligned_with(hashes)
    max_lines = args.max_lines
    trimmed = bullets[:max_lines]
    truncated = len(bullets) > max_lines

    if args.json:
        print(
            json.dumps(
                {
                    "tier": args.tier,
                    "aligned_with": aligned_str,
                    "hashes": hashes,
                    "bullets": trimmed,
                    "truncated": truncated,
                    "vocabulary": vocabulary,
                },
                indent=2,
            )
        )
    else:
        heading = "## Alignment Guardrail" if args.tier == "plan" else "## Inherited Alignment"
        print(f"- **Aligned-With:** {aligned_str}\n")
        print(heading)
        print()
        if trimmed:
            for b in trimmed:
                print(f"- {b}")
        else:
            print("- No upper-tier constraints populated yet.")
        if truncated:
            print(f"\n<!-- Note: truncated to {max_lines} items to protect context budget -->")
        if vocabulary:
            print("\n## Vocabulary\n")
            for entry in vocabulary:
                print(f"- **{entry['term']}** (`{entry['scope']}`): {entry['definition']}")
    return 0


def infer_feature_slug_for_plan(root: Path, plan_file: Path, meta: dict[str, str]) -> str | None:
    spec_ref = meta.get("feature-spec", "").strip()
    if spec_ref:
        candidate = (plan_file.parent / spec_ref).resolve()
        if candidate.exists():
            return candidate.stem
    # Fallback: plans/<slug>/INDEX.md -> <slug>
    if plan_file.parent.parent.name == "plans":
        candidate = pdl_dir(root) / "features" / f"{plan_file.parent.name}.md"
        if candidate.exists():
            return candidate.stem
    return None


def update_aligned_with_in_file(path: Path, aligned_value: str) -> None:
    text = read_text(path)
    lines = text.splitlines()
    replaced = False
    for idx, line in enumerate(lines):
        m = META_LINE_RE.match(line.strip())
        if m and m.group(1).lower() == "aligned-with":
            prefix = "- **Aligned-With:** " if line.lstrip().startswith("-") else "Aligned-With: "
            lines[idx] = f"{prefix}{aligned_value}"
            replaced = True
            break
    if not replaced:
        insert_at = 1
        for idx, line in enumerate(lines):
            if H2_RE.match(line):
                insert_at = idx
                break
            if META_LINE_RE.match(line.strip()):
                insert_at = idx + 1
        lines.insert(insert_at, f"- **Aligned-With:** {aligned_value}")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def section_has_real_content(section_body: str) -> bool:
    """True when a markdown section has at least one non-placeholder line."""
    cleaned = GLOSSARY_COMMENT_RE.sub("", section_body)
    for raw in cleaned.splitlines():
        line = raw.strip()
        if not line:
            continue
        item = re.sub(r"^[-*]\s+", "", line).strip()
        if not item or PLACEHOLDER_RE.match(item):
            continue
        without_placeholders = ANGLE_PLACEHOLDER_RE.sub("", item)
        if re.search(r"[A-Za-z0-9]", without_placeholders):
            return True
    return False


def completed_steps_in_plan_index(index_path: Path) -> set[str]:
    """Return step filenames linked from `- [x]` / `- [X]` lines in a plan INDEX.md."""
    if not index_path.exists():
        return set()
    done: set[str] = set()
    for line in read_text(index_path).splitlines():
        m = COMPLETED_STEP_LINK_RE.match(line)
        if m:
            done.add(Path(m.group(1).strip()).name)
    return done


def step_id_from_path(path: Path) -> str | None:
    m = STEP_FILE_ID_RE.match(path.stem)
    return f"{int(m.group(1)):02d}" if m else None


def parse_step_needs(raw: str) -> list[str]:
    val = raw.strip().lower()
    if not val or val in {"none", "n/a", "-"}:
        return []
    out: list[str] = []
    for num in re.findall(r"\d+", val):
        sid = f"{int(num):02d}"
        if sid not in out:
            out.append(sid)
    return out


def find_step_cycle(deps: dict[str, list[str]]) -> list[str] | None:
    """Return a cycle path (e.g. ['01', '02', '01']) if step Needs contain a cycle."""
    state: dict[str, int] = {}  # 0/absent=unvisited, 1=visiting, 2=done
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in deps.get(node, []):
            if nxt not in deps:
                continue
            st = state.get(nxt, 0)
            if st == 1:
                idx = stack.index(nxt)
                return [*stack[idx:], nxt]
            if st == 0:
                cyc = dfs(nxt)
                if cyc:
                    return cyc
        stack.pop()
        state[node] = 2
        return None

    for sid in sorted(deps):
        if state.get(sid, 0) == 0:
            cyc = dfs(sid)
            if cyc:
                return cyc
    return None


def extract_ac_ids(text: str) -> list[str]:
    found: list[str] = []
    for ac in AC_ID_RE.findall(text):
        if ac not in found:
            found.append(ac)
    return found


def parse_plan_index_steps(index_path: Path) -> tuple[list[dict[str, Any]], dict[str, set[str]]]:
    """Parse step status lines and symmetric `∥` parallel peer sets from a plan INDEX.md."""
    steps: list[dict[str, Any]] = []
    peers: dict[str, set[str]] = {}
    if not index_path.exists():
        return steps, peers
    mark_map = {" ": "todo", "~": "in_progress", "x": "done", "X": "done", "!": "blocked"}
    link_re = re.compile(r"\(([^)]+\.md)\)")
    for line in read_text(index_path).splitlines():
        m = PLAN_INDEX_STEP_RE.match(line)
        if not m:
            continue
        mark, rest = m.group(1), m.group(2)
        lm = link_re.search(rest)
        filename = Path(lm.group(1).strip()).name if lm else ""
        sid = step_id_from_path(Path(filename)) if filename else None
        if not sid:
            num_m = re.match(r"^(?:step\s*)?(\d+)\b", rest.strip(), re.IGNORECASE)
            if num_m:
                sid = f"{int(num_m.group(1)):02d}"
        if not sid:
            continue
        steps.append(
            {
                "id": sid,
                "status": mark_map[mark],
                "file": filename,
            }
        )
        pm = PARALLEL_PEERS_RE.search(rest)
        if pm:
            for num in re.findall(r"\d+", pm.group(1)):
                peer = f"{int(num):02d}"
                if peer != sid:
                    peers.setdefault(sid, set()).add(peer)
                    peers.setdefault(peer, set()).add(sid)
    return steps, peers


def build_plan_step_hashes(
    root: Path,
    step_path: Path,
    own_terms: list[str] | None = None,
) -> tuple[dict[str, str], Path | None]:
    """Build expected upstream hashes for a Tier 4 plan-step file."""
    index_path = step_path.parent / "INDEX.md"
    if not index_path.exists():
        return {}, None
    hashes = {"plan": compute_alignment_hash(index_path, "plan")}
    if own_terms:
        idx_meta = parse_metadata(read_text(index_path))
        slug = infer_feature_slug_for_plan(root, index_path, idx_meta)
        inherited = {t.lower() for t in collect_effective_vocabulary(root, "plan", slug)}
        extra_terms = [t for t in own_terms if t.lower() not in inherited]
        if extra_terms:
            g_hash = compute_glossary_hash(root, "plan-step", feature_slug=None, own_terms=extra_terms)
            if g_hash:
                hashes["glossary"] = g_hash
    return hashes, index_path


def cmd_stamp(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    results: list[dict[str, str]] = []
    for raw_file in args.files:
        p = Path(raw_file)
        p = p.resolve() if p.is_absolute() else (root / p).resolve()
        if not p.exists():
            print(f"Error: file not found: {raw_file}", file=sys.stderr)
            return 1
        if not p.is_relative_to(root):
            print(f"Error: file must be inside the project root: {raw_file}", file=sys.stderr)
            return 1
        meta = parse_metadata(read_text(p))
        tier = meta.get("tier", "").lower()
        if tier not in {"product", "roadmap", "feature", "plan", "plan-step"}:
            print(f"Error: {raw_file} has tier '{tier}' which does not carry upstream hashes.", file=sys.stderr)
            return 1
        own_terms = split_vocabulary(meta.get("vocabulary", ""))
        if tier == "plan-step":
            hashes, index_path = build_plan_step_hashes(root, p, own_terms=own_terms)
            if index_path is None:
                print(f"Error: {raw_file} has no sibling INDEX.md in {p.parent}", file=sys.stderr)
                return 1
        else:
            slug = p.stem if tier == "feature" else infer_feature_slug_for_plan(root, p, meta)
            hashes = build_upstream_hashes(root, tier, slug, own_terms=own_terms)
        aligned_str = format_aligned_with(hashes)
        update_aligned_with_in_file(p, aligned_str)
        results.append({"file": str(p.relative_to(root)), "aligned_with": aligned_str})

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            print(f"Stamped {r['file']}: {r['aligned_with']}")
    return 0


def git_changed_pdl_files(root: Path, git_ref: str | None = None) -> list[Path]:
    """Return modified files under docs/pdl/ via git, or empty list if unavailable."""
    if not (root / ".git").exists():
        return []
    changed: set[str] = set()
    try:
        if git_ref:
            out = subprocess.check_output(
                ["git", "-C", str(root), "diff", "--name-only", git_ref, "--", "docs/pdl"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            changed.update(ln.strip() for ln in out.splitlines() if ln.strip())
        else:
            out = subprocess.check_output(
                ["git", "-C", str(root), "status", "--porcelain", "-uall", "--", "docs/pdl"],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            for ln in out.splitlines():
                if len(ln) >= 4:
                    rel = ln[3:].strip()
                    if " -> " in rel:
                        rel = rel.split(" -> ", 1)[1].strip()
                    changed.add(rel)
    except (subprocess.SubprocessError, FileNotFoundError):
        return []

    return [root / rel for rel in sorted(changed) if (root / rel).is_file()]


def read_open_alerts(alerts_path: Path) -> list[str]:
    if not alerts_path.exists():
        return []
    return [
        ln.strip()
        for ln in read_text(alerts_path).splitlines()
        if ln.strip().startswith("- [ ]")
    ]


def append_owner_alerts(
    root: Path,
    alerts_path: Path,
    owner_changes: list[dict[str, str]],
) -> int:
    if not owner_changes:
        return 0
    existing = read_text(alerts_path) if alerts_path.exists() else load_template("alerts.md")
    lines = existing.splitlines()
    # Remove placeholder "- None." if adding real alerts
    lines = [ln for ln in lines if ln.strip() != "- None."]
    today = dt.date.today().isoformat()
    added = 0
    for ch in owner_changes:
        marker = f"digest:{ch['digest']}"
        if marker in existing:
            continue
        lines.append(
            f"- [ ] {today} · `{ch['file']}` ({ch['tier']}) · Owner: `{ch['owner']}` "
            f"[{ch['notify']}] modified — review & re-align downstream tiers ({marker})"
        )
        added += 1
    if added:
        alerts_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return added


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    base = pdl_dir(root)
    if not base.exists():
        msg = f"docs/pdl/ not found under {root}. Run `pdl.py init --root {root}` first."
        if args.json:
            print(json.dumps({"ok": False, "errors": [msg]}, indent=2))
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []

    tier_files: list[tuple[str, Path]] = []
    for t_name, rel in [
        ("charter", base / "01-charter.md"),
        ("product", base / "02-product-spec.md"),
        ("roadmap", base / "03-roadmap.md"),
    ]:
        if rel.exists():
            tier_files.append((t_name, rel))
        else:
            errors.append(f"Missing required tier file: {rel.relative_to(root)}")

    for feat in sorted((base / "features").glob("*.md")) if (base / "features").exists() else []:
        tier_files.append(("feature", feat))
    for plan_idx in sorted((base / "plans").glob("*/INDEX.md")) if (base / "plans").exists() else []:
        tier_files.append(("plan", plan_idx))
    plan_step_files = (
        sorted((base / "plans").glob("*/step-*.md")) if (base / "plans").exists() else []
    )

    tier_statuses: dict[str, str] = {}
    feature_statuses: dict[str, str] = {}
    for t_name, p in tier_files:
        st = parse_metadata(read_text(p)).get("status", "draft").lower()
        if t_name == "feature":
            feature_statuses[p.stem] = st
        else:
            tier_statuses[t_name] = st

    # 1. Validate metadata & upstream drift
    for expected_tier, p in tier_files:
        rel_str = str(p.relative_to(root))
        text = read_text(p)
        meta = parse_metadata(text)

        declared_tier = meta.get("tier", "").lower()
        if declared_tier != expected_tier:
            errors.append(f"{rel_str}: expected Tier '{expected_tier}', found '{declared_tier or 'missing'}'")
        if "status" not in meta:
            errors.append(f"{rel_str}: missing Status metadata")
        status_val = meta.get("status", "draft").lower()
        if status_val == "approved":
            if expected_tier == "feature" and "testing strategy" not in parse_h2_sections(text):
                warnings.append(f"{rel_str}: approved Feature Spec is missing '## Testing Strategy'")
            if expected_tier == "plan" and not (meta.get("fast-test-command") or meta.get("test-command")):
                warnings.append(f"{rel_str}: approved Plan is missing Fast-Test-Command")
        notify = meta.get("notify-on-change", "none").lower()
        if notify not in VALID_NOTIFY:
            errors.append(f"{rel_str}: invalid Notify-On-Change '{notify}' (use none|warn|confirm)")

        if expected_tier in {"product", "roadmap", "feature", "plan"}:
            raw_aligned = meta.get("aligned-with", "")
            recorded = parse_aligned_with(raw_aligned)
            slug = p.stem if expected_tier == "feature" else infer_feature_slug_for_plan(root, p, meta)
            own_terms = split_vocabulary(meta.get("vocabulary", ""))
            expected_parents = build_upstream_hashes(root, expected_tier, slug, own_terms=own_terms)

            if not recorded:
                # Only warn if an upstream tier for this artifact is already approved
                approved_parents = []
                for k in expected_parents:
                    parent_status = (
                        feature_statuses.get(slug or "", "draft")
                        if k == "feature"
                        else tier_statuses.get(k, "draft")
                    )
                    if parent_status == "approved":
                        approved_parents.append(k)
                if approved_parents:
                    warnings.append(
                        f"{rel_str}: Aligned-With is pending while upstream tier(s) ({', '.join(approved_parents)}) are approved"
                    )
                else:
                    info.append(f"{rel_str}: Aligned-With pending (upstream tiers still draft)")
            else:
                for parent_key, current_hash in expected_parents.items():
                    rec_hash = recorded.get(parent_key)
                    if not rec_hash:
                        warnings.append(f"{rel_str}: missing upstream digest for '{parent_key}' (current={current_hash})")
                    elif rec_hash != current_hash:
                        errors.append(
                            f"{rel_str}: DRIFT detected against '{parent_key}' (recorded={rec_hash}, current={current_hash})"
                        )

    # 1b. Validate Tier 4 step files (plans/<slug>/step-*.md)
    completed_cache: dict[Path, set[str]] = {}
    for step_path in plan_step_files:
        rel_str = str(step_path.relative_to(root))
        text = read_text(step_path)
        meta = parse_metadata(text)
        sections = parse_h2_sections(text)

        declared_tier = meta.get("tier", "").lower()
        if declared_tier != "plan-step":
            errors.append(f"{rel_str}: expected Tier 'plan-step', found '{declared_tier or 'missing'}'")
        if not section_has_real_content(sections.get("alignment guardrail", "")):
            errors.append(f"{rel_str}: missing or placeholder '## Alignment Guardrail'")
        if not section_has_real_content(sections.get("verify", "")):
            errors.append(f"{rel_str}: missing or placeholder '## Verify'")
        notify = meta.get("notify-on-change", "none").lower()
        if notify not in VALID_NOTIFY:
            errors.append(f"{rel_str}: invalid Notify-On-Change '{notify}' (use none|warn|confirm)")

        own_terms = split_vocabulary(meta.get("vocabulary", ""))
        expected_hashes, index_path = build_plan_step_hashes(root, step_path, own_terms=own_terms)
        if index_path is None:
            errors.append(f"{rel_str}: missing sibling plan INDEX.md")
            continue

        if index_path not in completed_cache:
            completed_cache[index_path] = completed_steps_in_plan_index(index_path)
        if step_path.name in completed_cache[index_path]:
            continue

        recorded = parse_aligned_with(meta.get("aligned-with", ""))
        if not recorded:
            idx_status = parse_metadata(read_text(index_path)).get("status", "draft").lower()
            if idx_status == "approved":
                warnings.append(
                    f"{rel_str}: Aligned-With is pending while parent plan INDEX.md is approved"
                )
            else:
                info.append(f"{rel_str}: Aligned-With pending (parent plan INDEX.md still draft)")
        else:
            for parent_key, current_hash in expected_hashes.items():
                rec_hash = recorded.get(parent_key)
                if not rec_hash:
                    warnings.append(
                        f"{rel_str}: missing upstream digest for '{parent_key}' (current={current_hash})"
                    )
                elif rec_hash != current_hash:
                    errors.append(
                        f"{rel_str}: DRIFT detected against '{parent_key}' (recorded={rec_hash}, current={current_hash})"
                    )

    # 1c. Validate Tier 4 step Needs DAG (unknown deps & cycles) and Feature AC coverage
    plan_steps_by_dir: dict[Path, list[Path]] = {}
    for sp in plan_step_files:
        plan_steps_by_dir.setdefault(sp.parent, []).append(sp)

    for plan_dir, steps in sorted(plan_steps_by_dir.items()):
        deps: dict[str, list[str]] = {}
        step_paths_by_id: dict[str, Path] = {}
        for sp in steps:
            sid = step_id_from_path(sp)
            if sid:
                step_paths_by_id[sid] = sp
                deps[sid] = parse_step_needs(parse_metadata(read_text(sp)).get("needs", ""))

        for sid, needed in sorted(deps.items()):
            rel_sp = str(step_paths_by_id[sid].relative_to(root))
            for dep in needed:
                if dep not in deps:
                    errors.append(f"{rel_sp}: Needs unknown step '{dep}'")

        cycle = find_step_cycle(deps)
        if cycle:
            rel_dir = str(plan_dir.relative_to(root))
            errors.append(f"{rel_dir}: dependency cycle detected in step Needs ({' -> '.join(cycle)})")

        index_path = plan_dir / "INDEX.md"
        if index_path.exists():
            idx_text = read_text(index_path)
            idx_meta = parse_metadata(idx_text)
            if idx_meta.get("status", "draft").lower() == "approved":
                slug = infer_feature_slug_for_plan(root, index_path, idx_meta)
                feat_path = base / "features" / f"{slug}.md" if slug else None
                if feat_path and feat_path.exists():
                    feat_acs = extract_ac_ids(parse_h2_sections(read_text(feat_path)).get("acceptance criteria", ""))
                    if feat_acs:
                        covered: set[str] = set()
                        for sp in steps:
                            covered.update(extract_ac_ids(parse_metadata(read_text(sp)).get("covers", "")))
                        idx_secs = parse_h2_sections(idx_text)
                        covered.update(extract_ac_ids(idx_secs.get("ac coverage", "")))
                        missing = [ac for ac in feat_acs if ac not in covered]
                        if missing:
                            warnings.append(
                                f"{index_path.relative_to(root)}: approved Plan does not cover feature acceptance criteria: {', '.join(missing)}"
                            )

    # 2. Validate decisions & index sync
    decisions = scan_decisions(root)
    idx_path = base / "decisions" / "INDEX.md"
    idx_text = read_text(idx_path) if idx_path.exists() else ""
    for d in decisions:
        if d["tier"] not in VALID_DECISION_TIERS:
            errors.append(f"docs/pdl/decisions/{d['file']}: invalid Tier '{d['tier']}'")
        if d["is_override"] and d["status"] == "active":
            info.append(
                f"Active Upper-Tier Override {d['id']} ({d['tier']}): overrides `{d['overrides_upper_tier']}`"
            )
    expected_idx = render_decisions_index(decisions)
    if (idx_path.exists() or decisions) and idx_text.strip() != expected_idx.strip():
        warnings.append("docs/pdl/decisions/INDEX.md: out of sync with decision records (run `pdl.py decisions --reindex`)")

    # 3. Validate Vocabulary declarations against the glossary (optional).
    #    Glossary absent -> silently skipped (the glossary is optional by design).
    glossary_path = base / "glossary.md"
    if glossary_path.exists():
        glossary_entries = parse_glossary_entries(read_text(glossary_path))

        for entry in glossary_entries:
            scope_val = entry["scope"].strip().lower()
            if scope_val not in VALID_GLOSSARY_SCOPES:
                valid_list = ", ".join(sorted(VALID_GLOSSARY_SCOPES))
                errors.append(
                    f"docs/pdl/glossary.md: entry '{entry['term']}' has invalid Scope '{entry['scope']}' "
                    f"(use one of: {valid_list})"
                )

        # Scoped uniqueness: at most one active definition per overlapping (term, scope).
        for i in range(len(glossary_entries)):
            for j in range(i + 1, len(glossary_entries)):
                a, b = glossary_entries[i], glossary_entries[j]
                if a["status"] != "active" or b["status"] != "active":
                    continue
                if a["term"].lower() != b["term"].lower():
                    continue
                if not glossary_scopes_overlap(a["scope"], b["scope"]):
                    continue
                errors.append(
                    f"docs/pdl/glossary.md: scope collision — two active entries for '{a['term']}' "
                    f"with overlapping scopes ('{a['scope']}' vs '{b['scope']}')"
                )

        # Declared terms must resolve to at least one active glossary entry.
        vocab_files = [*tier_files, *[("plan-step", sp) for sp in plan_step_files]]
        for t_name, p in vocab_files:
            rel_str = str(p.relative_to(root))
            for term in split_vocabulary(parse_metadata(read_text(p)).get("vocabulary", "")):
                matches = [e for e in glossary_entries if glossary_entry_matches(e, term)]
                if not matches:
                    errors.append(
                        f"{rel_str}: Vocabulary term '{term}' has no entry in docs/pdl/glossary.md"
                    )
                elif not any(e["status"] == "active" for e in matches):
                    warnings.append(
                        f"{rel_str}: Vocabulary term '{term}' has only deprecated glossary entries "
                        f"(update the reference or introduce a replacement via a DEC record)"
                    )

    # 4. Check owned tier edits via git + open alerts
    owner_changes: list[dict[str, str]] = []
    if not args.no_git:
        archive_dir = base / "archive"
        for changed_path in git_changed_pdl_files(root, args.git_ref):
            if (
                changed_path.name == "alerts.md"
                or (changed_path.name == "INDEX.md" and changed_path.parent.name == "decisions")
                or changed_path.is_relative_to(archive_dir)
            ):
                continue
            c_text = read_text(changed_path)
            c_meta = parse_metadata(c_text)
            owner = c_meta.get("owner", "unassigned").strip()
            notify = c_meta.get("notify-on-change", "none").strip().lower()
            if owner and owner.lower() != "unassigned" and notify != "none":
                digest = hashlib.sha256(c_text.encode("utf-8")).hexdigest()[:8]
                rel_changed = str(changed_path.relative_to(root))
                owner_changes.append(
                    {
                        "file": rel_changed,
                        "tier": c_meta.get("tier", "unknown"),
                        "owner": owner,
                        "notify": notify,
                        "digest": digest,
                    }
                )
                warnings.append(
                    f"Owner notification ({notify}): `{rel_changed}` modified; notify owner `{owner}`"
                )

    alerts_path = base / "alerts.md"
    recorded_count = 0
    if args.record_alerts and owner_changes:
        recorded_count = append_owner_alerts(root, alerts_path, owner_changes)

    open_alerts = read_open_alerts(alerts_path)
    for al in open_alerts:
        info.append(f"Open alert: {al}")

    ok = len(errors) == 0 and (not args.strict or len(warnings) == 0)

    if args.json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "errors": errors,
                    "warnings": warnings,
                    "info": info,
                    "owner_changes": owner_changes,
                    "recorded_alerts": recorded_count,
                },
                indent=2,
            )
        )
    else:
        for e in errors:
            print(f"ERROR: {e}")
        for w in warnings:
            print(f"WARN:  {w}")
        for i in info:
            print(f"INFO:  {i}")
        if recorded_count:
            print(f"Recorded {recorded_count} new alert(s) to docs/pdl/alerts.md")
        if ok and not warnings and not info:
            print("OK: All PDL tiers, alignment digests, decisions, and alerts are clean.")
        elif ok:
            print("OK: No alignment errors found.")

    return 0 if ok else 1


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    base = pdl_dir(root)
    if not base.exists():
        msg = f"docs/pdl/ not found under {root}. Run `pdl.py init --root {root}` first."
        if args.json:
            print(json.dumps({"ok": False, "error": msg}, indent=2))
        else:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1

    # Gather tier statuses
    tiers_info: dict[str, Any] = {}
    for key, rel in [
        ("charter", base / "01-charter.md"),
        ("product", base / "02-product-spec.md"),
        ("roadmap", base / "03-roadmap.md"),
    ]:
        if rel.exists():
            m = parse_metadata(read_text(rel))
            entry: dict[str, Any] = {"status": m.get("status", "draft").lower()}
            if key == "charter":
                entry["stage"] = m.get("stage", "unspecified").lower()
            tiers_info[key] = entry
        else:
            tiers_info[key] = {"status": "missing"}

    features_info = []
    if (base / "features").exists():
        for fp in sorted((base / "features").glob("*.md")):
            fm = parse_metadata(read_text(fp))
            features_info.append({"slug": fp.stem, "status": fm.get("status", "draft").lower()})
    tiers_info["features"] = features_info

    glossary_path = base / "glossary.md"
    if glossary_path.exists():
        active_terms = [e for e in parse_glossary_entries(read_text(glossary_path)) if e["status"] == "active"]
        glossary_info: dict[str, Any] = {"present": True, "active_terms": len(active_terms)}
    else:
        glossary_info = {"present": False, "active_terms": 0}

    # Summarize plans & compute runnable / parallel-ready steps
    plans_info: list[dict[str, Any]] = []
    if (base / "plans").exists():
        for idx_path in sorted((base / "plans").glob("*/INDEX.md")):
            pdir = idx_path.parent
            pmeta = parse_metadata(read_text(idx_path))
            idx_steps, parallel_peers = parse_plan_index_steps(idx_path)
            step_needs: dict[str, list[str]] = {}
            step_files: dict[str, str] = {}
            for sp in sorted(pdir.glob("step-*.md")):
                sid = step_id_from_path(sp)
                if sid:
                    step_files[sid] = sp.name
                    step_needs[sid] = parse_step_needs(parse_metadata(read_text(sp)).get("needs", ""))

            status_by_id: dict[str, str] = {}
            counts = {"todo": 0, "in_progress": 0, "done": 0, "blocked": 0}
            for st in idx_steps:
                status_by_id[st["id"]] = st["status"]
                counts[st["status"]] += 1
            for sid in sorted(step_files):
                if sid not in status_by_id:
                    status_by_id[sid] = "todo"
                    counts["todo"] += 1

            next_runnable: list[str] = []
            for sid in sorted(status_by_id):
                if status_by_id[sid] != "todo":
                    continue
                if all(status_by_id.get(dep) == "done" for dep in step_needs.get(sid, [])):
                    next_runnable.append(sid)

            runnable_set = set(next_runnable)
            parallel_ready = [
                sid for sid in next_runnable if parallel_peers.get(sid, set()) & runnable_set
            ]

            plans_info.append(
                {
                    "slug": pdir.name,
                    "status": pmeta.get("status", "draft").lower(),
                    "mode": pmeta.get("mode", "sequential").lower(),
                    "current": pmeta.get("current", "unspecified"),
                    "last_stop": pmeta.get("last-stop", "none"),
                    "counts": counts,
                    "next_runnable": next_runnable,
                    "parallel_ready": parallel_ready,
                    "step_files": step_files,
                }
            )

    decisions = scan_decisions(root)
    active_overrides = [
        {"id": d["id"], "tier": d["tier"], "overrides_upper_tier": d["overrides_upper_tier"]}
        for d in decisions
        if d["is_override"] and d["status"] == "active"
    ]
    open_alerts = read_open_alerts(base / "alerts.md")

    payload = {
        "root": str(root),
        "tiers": tiers_info,
        "glossary": glossary_info,
        "active_overrides": active_overrides,
        "open_alerts": len(open_alerts),
        "plans": plans_info,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    c_info = tiers_info["charter"]
    c_stage = f" ({c_info['stage']})" if "stage" in c_info else ""
    g_str = f"{glossary_info['active_terms']} active" if glossary_info["present"] else "absent"
    print(f"PDL Status ({root})")
    print(
        f"  Tiers: charter={c_info['status']}{c_stage} · product={tiers_info['product']['status']} "
        f"· roadmap={tiers_info['roadmap']['status']} · features={len(features_info)} · glossary={g_str}"
    )
    print(f"  Governance: {len(active_overrides)} active override(s) · {len(open_alerts)} open alert(s)")
    if not plans_info:
        print("  Plans: none")
    else:
        for pl in plans_info:
            total = sum(pl["counts"].values())
            print(
                f"  Plan {pl['slug']} [{pl['status']}, mode={pl['mode']}] · "
                f"{pl['counts']['done']}/{total} done · {pl['counts']['blocked']} blocked · "
                f"Current: {pl['current']} (Last-Stop: {pl['last_stop']})"
            )
            if pl["next_runnable"]:
                items = [
                    f"{sid} ({pl['step_files'][sid]})" if sid in pl["step_files"] else sid
                    for sid in pl["next_runnable"]
                ]
                par_note = f" [parallel-ready: {', '.join(pl['parallel_ready'])}]" if pl["parallel_ready"] else ""
                print(f"    Next runnable: {', '.join(items)}{par_note}")
    return 0


def cmd_archive(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    base = pdl_dir(root)
    slug = args.slug.strip()
    if not slug or "/" in slug or "\\" in slug or slug in {".", ".."}:
        print(f"Error: invalid plan slug '{args.slug}'", file=sys.stderr)
        return 1

    src = base / "plans" / slug
    if not src.is_dir():
        print(f"Error: plan directory not found: {src.relative_to(root)}", file=sys.stderr)
        return 1

    idx_path = src / "INDEX.md"
    if not args.force:
        idx_steps, _ = parse_plan_index_steps(idx_path)
        status_by_id = {st["id"]: st["status"] for st in idx_steps}
        for sp in sorted(src.glob("step-*.md")):
            sid = step_id_from_path(sp)
            if sid and sid not in status_by_id:
                status_by_id[sid] = "todo"
        unfinished = [sid for sid, st in sorted(status_by_id.items()) if st != "done"]
        if unfinished:
            print(
                f"Error: cannot archive '{slug}' with unfinished step(s): {', '.join(unfinished)} (pass --force to override)",
                file=sys.stderr,
            )
            return 1

    stamp_date = args.date or dt.date.today().isoformat()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp_date):
        print(f"Error: invalid --date '{stamp_date}' (use YYYY-MM-DD)", file=sys.stderr)
        return 1

    dest = base / "archive" / f"{stamp_date}-{slug}"
    if dest.exists():
        print(f"Error: archive destination already exists: {dest.relative_to(root)}", file=sys.stderr)
        return 1

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))

    rel_from = str(src.relative_to(root))
    rel_to = str(dest.relative_to(root))
    if args.json:
        print(json.dumps({"slug": slug, "from": rel_from, "to": rel_to}, indent=2))
    else:
        print(f"Archived {rel_from} -> {rel_to}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdl.py",
        description="pdl-time deterministic alignment, drift, decision, and ownership helper.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize docs/pdl/ and agent entrypoints in a workspace.")
    p_init.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_init.add_argument("--skip-agents", action="store_true", help="Do not touch AGENTS.md/CLAUDE.md/copilot-instructions.md")
    p_init.add_argument("--json", action="store_true", help="Output JSON")
    p_init.set_defaults(func=cmd_init)

    p_check = sub.add_parser("check", help="Validate tiers, upstream drift, decision index, and owner edits.")
    p_check.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_check.add_argument("--git-ref", default=None, help="Compare against a specific git ref instead of working tree")
    p_check.add_argument("--no-git", action="store_true", help="Skip git-based owner change detection")
    p_check.add_argument("--record-alerts", action="store_true", help="Append owner change notices to docs/pdl/alerts.md")
    p_check.add_argument("--strict", action="store_true", help="Treat warnings as failures (exit code 1)")
    p_check.add_argument("--json", action="store_true", help="Output JSON")
    p_check.set_defaults(func=cmd_check)

    p_dec = sub.add_parser("decisions", help="Search decisions or reindex docs/pdl/decisions/INDEX.md.")
    p_dec.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_dec.add_argument("--query", default=None, help="Substring query across ID, title, tags, and body")
    p_dec.add_argument("--tier", choices=sorted(VALID_DECISION_TIERS), default=None, help="Filter by tier")
    p_dec.add_argument("--status", choices=["active", "superseded", "expired"], default=None, help="Filter by status")
    p_dec.add_argument("--overrides-only", action="store_true", help="Only show Upper-Tier Override decisions")
    p_dec.add_argument("--reindex", action="store_true", help="Regenerate docs/pdl/decisions/INDEX.md")
    p_dec.add_argument("--json", action="store_true", help="Output JSON")
    p_dec.set_defaults(func=cmd_decisions)

    p_terms = sub.add_parser("terms", help="List or search glossary entries (docs/pdl/glossary.md).")
    p_terms.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_terms.add_argument("--query", default=None, help="Substring query across term, definition, aliases, and forbidden synonyms")
    p_terms.add_argument("--json", action="store_true", help="Output JSON")
    p_terms.set_defaults(func=cmd_terms)

    p_comp = sub.add_parser("compile-header", help="Compile Inherited Alignment / Guardrail from upper tiers.")
    p_comp.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_comp.add_argument("--tier", required=True, choices=["product", "roadmap", "feature", "plan"], help="Target tier")
    p_comp.add_argument("--milestone", default=None, help="Milestone ID (e.g., M1) for feature/plan context")
    p_comp.add_argument("--feature", default=None, help="Feature slug (e.g., auth) for feature/plan context")
    p_comp.add_argument("--max-lines", type=int, default=10, help="Max alignment bullets to emit (default: 10)")
    p_comp.add_argument("--json", action="store_true", help="Output JSON")
    p_comp.set_defaults(func=cmd_compile_header)

    p_stamp = sub.add_parser("stamp", help="Update Aligned-With digests on one or more PDL files.")
    p_stamp.add_argument("files", nargs="+", help="Files to stamp")
    p_stamp.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_stamp.add_argument("--json", action="store_true", help="Output JSON")
    p_stamp.set_defaults(func=cmd_stamp)

    p_status = sub.add_parser("status", help="Show session-resume summary of tiers, plans, and runnable steps.")
    p_status.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_status.add_argument("--no-git", action="store_true", help="Accepted for parity with check")
    p_status.add_argument("--json", action="store_true", help="Output JSON")
    p_status.set_defaults(func=cmd_status)

    p_arch = sub.add_parser("archive", help="Archive a finished plan from docs/pdl/plans/<slug> to docs/pdl/archive/.")
    p_arch.add_argument("slug", help="Feature plan slug under docs/pdl/plans/")
    p_arch.add_argument("--root", default=".", help="Target repository root (default: .)")
    p_arch.add_argument("--date", default=None, help="Archive date prefix YYYY-MM-DD (default: today)")
    p_arch.add_argument("--force", action="store_true", help="Archive even if some steps are not marked [x]")
    p_arch.add_argument("--json", action="store_true", help="Output JSON")
    p_arch.set_defaults(func=cmd_archive)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

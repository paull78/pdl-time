import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "pdl-time"
PDL_SCRIPT = SKILL_DIR / "scripts" / "pdl.py"

sys.path.insert(0, str(PDL_SCRIPT.parent))
import pdl  # noqa: E402


class SkillPackageTests(unittest.TestCase):
    def test_skill_frontmatter_and_length(self) -> None:
        skill_md = SKILL_DIR / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(len(lines), 100, "SKILL.md should stay concise (<= 100 lines)")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: pdl-time", text)
        self.assertIn("Use when", text)

    def test_internal_markdown_links_resolve_within_skill(self) -> None:
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        for md in SKILL_DIR.rglob("*.md"):
            if "templates" in md.parts:
                continue
            text = md.read_text(encoding="utf-8")
            for target in link_re.findall(text):
                if target.startswith(("http://", "https://", "#")):
                    continue
                resolved = (md.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken link in {md.relative_to(REPO_ROOT)}: {target}",
                )
                self.assertIn(
                    SKILL_DIR.resolve(),
                    [resolved, *resolved.parents],
                    f"Link escapes skill directory in {md}: {target}",
                )

    def test_claude_plugin_manifests_valid_json(self) -> None:
        plugin_json = json.loads((REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market_json = json.loads((REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin_json["name"], "pdl-time")
        self.assertEqual(market_json["plugins"][0]["name"], "pdl-time")
        self.assertEqual(market_json["plugins"][0]["source"], "./")

    def test_glossary_doc_and_template_line_budgets(self) -> None:
        ref_lines = (SKILL_DIR / "references" / "glossary.md").read_text(encoding="utf-8").splitlines()
        tpl_lines = (SKILL_DIR / "templates" / "glossary.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(ref_lines), 55, f"references/glossary.md too long ({len(ref_lines)} lines)")
        self.assertLessEqual(len(tpl_lines), 30, f"templates/glossary.md too long ({len(tpl_lines)} lines)")

    def test_no_internal_theory_or_claim_leaks_in_skill_package(self) -> None:
        claim_re = re.compile(r"\bP[678]\b")
        for path in sorted(SKILL_DIR.rglob("*")):
            if not path.is_file() or path.suffix not in {".md", ".py"}:
                continue
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO_ROOT)
            self.assertNotIn("THEORETICAL_FOUNDATIONS.md", text, f"Internal doc leak in {rel}")
            self.assertIsNone(claim_re.search(text), f"Internal claim label leak in {rel}")

    def test_tier_templates_include_vocabulary_and_step_aligned_with(self) -> None:
        for name in (
            "01-charter.md",
            "02-product-spec.md",
            "03-roadmap.md",
            "feature-spec.md",
            "plan-index.md",
            "plan-step.md",
        ):
            text = (SKILL_DIR / "templates" / name).read_text(encoding="utf-8")
            self.assertIn("Vocabulary:", text, f"templates/{name} missing Vocabulary guidance")
        step_tpl = (SKILL_DIR / "templates" / "plan-step.md").read_text(encoding="utf-8")
        self.assertIn("- **Aligned-With:** pending", step_tpl)

    def test_tier4_execution_reference_and_plan_index_template(self) -> None:
        exec_ref = SKILL_DIR / "references" / "tier-4-execution.md"
        self.assertTrue(exec_ref.exists(), "Missing references/tier-4-execution.md")
        exec_text = exec_ref.read_text(encoding="utf-8")
        self.assertLessEqual(len(exec_text.splitlines()), 90, "tier-4-execution.md should stay concise")
        for needle in ("Resume", "Verify", "[!]", "Closeout", "worktree"):
            self.assertIn(needle, exec_text)

        plan_tpl = (SKILL_DIR / "templates" / "plan-index.md").read_text(encoding="utf-8")
        for needle in ("- **Mode:**", "- **Current:**", "- **Last-Stop:**", "[!]"):
            self.assertIn(needle, plan_tpl)

        skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("references/tier-4-execution.md", skill_text)


class PdlCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PDL_SCRIPT), *args, "--root", str(self.root)],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_init_is_idempotent_and_wires_existing_agent_files(self) -> None:
        (self.root / "AGENTS.md").write_text("# Existing Repo Rules\nKeep it simple.\n", encoding="utf-8")
        (self.root / "CLAUDE.md").write_text("# Claude Notes\n", encoding="utf-8")

        res = self.run_cli("init")
        self.assertEqual(res.returncode, 0, res.stderr)

        for expected in [
            "docs/pdl/01-charter.md",
            "docs/pdl/02-product-spec.md",
            "docs/pdl/03-roadmap.md",
            "docs/pdl/decisions/INDEX.md",
            "docs/pdl/alerts.md",
            ".github/copilot-instructions.md",
        ]:
            self.assertTrue((self.root / expected).exists(), f"Missing {expected}")

        agents_text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Existing Repo Rules", agents_text)
        self.assertIn("<!-- pdl-time:start v1 -->", agents_text)
        self.assertIn("@AGENTS.md", (self.root / "CLAUDE.md").read_text(encoding="utf-8"))

        # Re-running init should not duplicate blocks or fail check
        res2 = self.run_cli("init")
        self.assertEqual(res2.returncode, 0)
        self.assertEqual(
            (self.root / "AGENTS.md").read_text(encoding="utf-8").count("<!-- pdl-time:start v1 -->"),
            1,
        )
        chk = self.run_cli("check")
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_section_scoped_drift_detection_and_stamp(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        charter = self.root / "docs/pdl/01-charter.md"
        product = self.root / "docs/pdl/02-product-spec.md"
        roadmap = self.root / "docs/pdl/03-roadmap.md"

        charter.write_text(
            charter.read_text(encoding="utf-8")
            .replace("- **Status:** draft", "- **Status:** approved")
            .replace("- **Stage:** validation", "- **Stage:** stabilization"),
            encoding="utf-8",
        )
        product.write_text(
            product.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"),
            encoding="utf-8",
        )
        roadmap.write_text(
            roadmap.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"),
            encoding="utf-8",
        )

        self.assertEqual(self.run_cli("stamp", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md").returncode, 0)
        self.assertEqual(self.run_cli("check").returncode, 0)

        # Editing non-alignment prose in Identity & Goals must NOT cause drift
        charter_text = charter.read_text(encoding="utf-8")
        charter.write_text(
            charter_text.replace("<name and one-line summary>", "MyApp — typo fixed"),
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("check").returncode, 0)

        # Editing Engineering Posture / Stage MUST trigger drift error
        charter.write_text(
            charter.read_text(encoding="utf-8").replace(
                "- **Speed vs. Structural Craft:** <e.g., Favor structural craft over quick patches>",
                "- **Speed vs. Structural Craft:** Favor structural craft strictly",
            ),
            encoding="utf-8",
        )
        drift_res = self.run_cli("check", "--json")
        self.assertEqual(drift_res.returncode, 1)
        payload = json.loads(drift_res.stdout)
        self.assertTrue(any("DRIFT detected" in err for err in payload["errors"]))

        # Re-stamping clears drift
        self.assertEqual(self.run_cli("stamp", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md").returncode, 0)
        self.assertEqual(self.run_cli("check").returncode, 0)

    def test_stamp_rejects_files_outside_root(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write("# External Doc\n\n- **Tier:** product\n- **Status:** draft\n")
            outside_file = Path(f.name)
        self.addCleanup(outside_file.unlink)

        proc = self.run_cli("stamp", str(outside_file))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Error", proc.stderr)
        self.assertIn("inside the project root", proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_decisions_search_reindex_and_compile_header_with_override(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        dec_dir = self.root / "docs/pdl/decisions"
        (dec_dir / "DEC-001-no-shims.md").write_text(
            """# DEC-001: Ban temporary shims in core engine

- **ID:** DEC-001
- **Tier:** product
- **Date:** 2026-12-18
- **Status:** active
- **Owner:** @paolo
- **Tags:** refactor, quality
- **Overrides-Upper-Tier:** none

## Decision
Remove legacy compatibility shims cleanly.
""",
            encoding="utf-8",
        )
        (dec_dir / "DEC-002-hotfix-exception.md").write_text(
            """# DEC-002: Allow temporary retry wrapper in webhook import

- **ID:** DEC-002
- **Tier:** feature
- **Date:** 2026-12-18
- **Status:** active
- **Owner:** @paolo
- **Tags:** webhooks, exception
- **Overrides-Upper-Tier:** charter: No localized band-aids

## Decision
Bounded 7-day exception while upstream API stabilizes.
""",
            encoding="utf-8",
        )

        self.assertEqual(self.run_cli("decisions", "--reindex").returncode, 0)
        idx_text = (dec_dir / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("**DEC-002** (feature) overrides `charter: No localized band-aids`", idx_text)

        ov_res = self.run_cli("decisions", "--overrides-only", "--json")
        self.assertEqual(ov_res.returncode, 0)
        ov_items = json.loads(ov_res.stdout)
        self.assertEqual(len(ov_items), 1)
        self.assertEqual(ov_items[0]["id"], "DEC-002")

        q_res = self.run_cli("decisions", "--query", "webhook", "--json")
        self.assertEqual(len(json.loads(q_res.stdout)), 1)

        # Create a feature spec and compile plan header
        feat = self.root / "docs/pdl/features/webhooks.md"
        feat.write_text(
            """# Feature Spec: Webhooks

- **Tier:** feature
- **Feature-ID:** F-01
- **Milestone:** M1
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending

## Inherited Alignment
- Honor stabilization posture.

## Scope & Non-Goals
- **In Scope:** Retry queue.

## Acceptance Criteria
- `AC-01`: Retries failed webhooks with exponential backoff.

## Surfaced Assumptions
- Single worker queue.
""",
            encoding="utf-8",
        )
        comp = self.run_cli("compile-header", "--tier", "plan", "--feature", "webhooks", "--json")
        self.assertEqual(comp.returncode, 0)
        comp_data = json.loads(comp.stdout)
        self.assertIn("feature:", comp_data["aligned_with"])
        self.assertTrue(any("Active Override (DEC-002)" in b for b in comp_data["bullets"]))

    def test_owner_change_warning_and_deduplicated_alerts(self) -> None:
        subprocess.run(["git", "init", str(self.root)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Tester"], check=True)

        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        prod = self.root / "docs/pdl/02-product-spec.md"
        prod.write_text(
            prod.read_text(encoding="utf-8")
            .replace("- **Owner:** unassigned", "- **Owner:** @alice")
            .replace("- **Notify-On-Change:** none", "- **Notify-On-Change:** confirm"),
            encoding="utf-8",
        )
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "baseline"], check=True, capture_output=True)

        # Modify owned tier
        prod.write_text(
            prod.read_text(encoding="utf-8").replace("<Invariant 1", "Strict API stability"),
            encoding="utf-8",
        )

        chk1 = self.run_cli("check", "--record-alerts", "--json")
        self.assertEqual(chk1.returncode, 0)
        data1 = json.loads(chk1.stdout)
        self.assertEqual(len(data1["owner_changes"]), 1)
        self.assertEqual(data1["owner_changes"][0]["owner"], "@alice")
        self.assertEqual(data1["recorded_alerts"], 1)

        # Running check --record-alerts again must not duplicate the alert
        chk2 = self.run_cli("check", "--record-alerts", "--json")
        data2 = json.loads(chk2.stdout)
        self.assertEqual(data2["recorded_alerts"], 0)
        alerts_text = (self.root / "docs/pdl/alerts.md").read_text(encoding="utf-8")
        self.assertEqual(alerts_text.count("@alice"), 1)

    def test_full_four_tier_chain_milestone_posture_and_plan_stamp(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        for rel in [
            "docs/pdl/01-charter.md",
            "docs/pdl/02-product-spec.md",
            "docs/pdl/03-roadmap.md",
        ]:
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")

        roadmap = self.root / "docs/pdl/03-roadmap.md"
        roadmap.write_text(
            roadmap.read_text(encoding="utf-8").replace(
                "## Surfaced Assumptions",
                "### M2 · Hardening\n\n- **Status:** planned\n- **Milestone Posture:** Refactor root causes strictly; zero temporary workarounds\n\n## Surfaced Assumptions",
            ),
            encoding="utf-8",
        )

        feat = self.root / "docs/pdl/features/auth-cleanup.md"
        feat.write_text(
            """# Feature Spec: Auth Cleanup

- **Tier:** feature
- **Feature-ID:** F-02
- **Milestone:** M2
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending

## Inherited Alignment
- Pending.

## Scope & Non-Goals
- **In Scope:** Remove token fallback hack.

## Acceptance Criteria
- `AC-01`: Expired tokens always return 401 without fallback.

## Surfaced Assumptions
- No legacy v1 clients remain.
""",
            encoding="utf-8",
        )

        plan_dir = self.root / "docs/pdl/plans/auth-cleanup"
        plan_dir.mkdir(parents=True, exist_ok=True)
        plan_idx = plan_dir / "INDEX.md"
        plan_idx.write_text(
            """# Implementation Plan: Auth Cleanup

- **Tier:** plan
- **Feature-ID:** F-02
- **Feature-Spec:** ../../features/auth-cleanup.md
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending

## Inherited Alignment
- Pending.
""",
            encoding="utf-8",
        )

        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth-cleanup.md",
                "docs/pdl/plans/auth-cleanup/INDEX.md",
            ).returncode,
            0,
        )
        self.assertEqual(self.run_cli("check").returncode, 0)

        comp = self.run_cli("compile-header", "--tier", "plan", "--feature", "auth-cleanup", "--json")
        self.assertEqual(comp.returncode, 0)
        bullets = json.loads(comp.stdout)["bullets"]
        self.assertTrue(any("Refactor root causes strictly" in b for b in bullets))
        self.assertTrue(any("Expired tokens always return 401" in b for b in bullets))

    def test_testing_strategy_compilation_drift_and_strict_checks(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        charter = self.root / "docs/pdl/01-charter.md"
        charter.write_text(
            charter.read_text(encoding="utf-8")
            .replace("- **Status:** draft", "- **Status:** approved")
            .replace(
                "- **Preferred Checks:** <how correctness is proven here: unit, integration, tolerances/invariants, golden files, evals, or smoke checks>",
                "- **Preferred Checks:** Numerical tolerance <= 1e-6 and ASan builds",
            ),
            encoding="utf-8",
        )
        prod = self.root / "docs/pdl/02-product-spec.md"
        prod.write_text(
            prod.read_text(encoding="utf-8")
            .replace("- **Status:** draft", "- **Status:** approved")
            .replace(
                "- **Release Criteria:** <what must pass before release (e.g., suite, eval threshold, sanitizers, smoke run)>",
                "- **Release Criteria:** Golden mesh comparison + ASan clean",
            ),
            encoding="utf-8",
        )
        road = self.root / "docs/pdl/03-roadmap.md"
        road.write_text(
            road.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"),
            encoding="utf-8",
        )

        # Approved feature missing '## Testing Strategy' and approved plan missing Fast-Test-Command trigger strict warnings
        feat = self.root / "docs/pdl/features/mesh-fix.md"
        feat.write_text(
            """# Feature Spec: Mesh Fix

- **Tier:** feature
- **Feature-ID:** F-03
- **Milestone:** M1
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending

## Acceptance Criteria
- `AC-01`: Mesh export is watertight.
""",
            encoding="utf-8",
        )
        plan_dir = self.root / "docs/pdl/plans/mesh-fix"
        plan_dir.mkdir(parents=True, exist_ok=True)
        plan_idx = plan_dir / "INDEX.md"
        plan_idx.write_text(
            """# Implementation Plan: Mesh Fix

- **Tier:** plan
- **Feature-ID:** F-03
- **Feature-Spec:** ../../features/mesh-fix.md
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )

        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/mesh-fix.md",
                "docs/pdl/plans/mesh-fix/INDEX.md",
            ).returncode,
            0,
        )

        strict_res = self.run_cli("check", "--strict", "--json")
        self.assertEqual(strict_res.returncode, 1)
        warnings = json.loads(strict_res.stdout)["warnings"]
        self.assertTrue(any("missing '## Testing Strategy'" in w for w in warnings))
        self.assertTrue(any("missing Fast-Test-Command" in w for w in warnings))

        # Add Testing Strategy and Fast-Test-Command, re-stamp, verify clean
        feat.write_text(
            feat.read_text(encoding="utf-8")
            + "\n## Testing Strategy\n- `AC-01` -> **invariant:** Watertight Euler check\n",
            encoding="utf-8",
        )
        plan_idx.write_text(
            plan_idx.read_text(encoding="utf-8").replace(
                "- **Aligned-With:**",
                "- **Fast-Test-Command:** `ctest -R MeshTest`\n- **Aligned-With:**",
            ),
            encoding="utf-8",
        )
        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/features/mesh-fix.md",
                "docs/pdl/plans/mesh-fix/INDEX.md",
            ).returncode,
            0,
        )
        self.assertEqual(self.run_cli("check", "--strict").returncode, 0)

        comp = self.run_cli("compile-header", "--tier", "plan", "--feature", "mesh-fix", "--json")
        bullets = json.loads(comp.stdout)["bullets"]
        self.assertTrue(any("Numerical tolerance <= 1e-6" in b for b in bullets))
        self.assertTrue(any("Watertight Euler check" in b for b in bullets))

        # Changing Charter's Testing Strategy MUST trigger drift error on downstream tiers
        charter.write_text(
            charter.read_text(encoding="utf-8").replace("Numerical tolerance <= 1e-6", "Numerical tolerance <= 1e-9"),
            encoding="utf-8",
        )
        drift = self.run_cli("check", "--json")
        self.assertEqual(drift.returncode, 1)
        self.assertTrue(any("DRIFT detected" in e for e in json.loads(drift.stdout)["errors"]))

    def test_pending_aligned_with_uses_actual_parent_statuses(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)

        feat = self.root / "docs/pdl/features/foo.md"
        feat.write_text(
            """# Feature Spec: Foo

- **Tier:** feature
- **Status:** draft
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )
        plan_dir = self.root / "docs/pdl/plans/foo"
        plan_dir.mkdir(parents=True, exist_ok=True)
        plan_idx = plan_dir / "INDEX.md"
        plan_idx.write_text(
            """# Implementation Plan: Foo

- **Tier:** plan
- **Feature-Spec:** ../../features/foo.md
- **Status:** draft
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )

        # All-draft chain: a pending Aligned-With must be INFO, not a false WARN
        # even though the plan's parent set includes the (draft) feature tier.
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertFalse(
            any("plans/foo/INDEX.md" in w for w in data["warnings"]),
            data["warnings"],
        )
        self.assertTrue(
            any("plans/foo/INDEX.md" in i and "still draft" in i for i in data["info"]),
            data["info"],
        )

        # Flip the feature to approved: the legitimate pending-with-approved-parent
        # WARN must still fire for the plan referencing it.
        feat.write_text(
            feat.read_text(encoding="utf-8").replace(
                "- **Status:** draft", "- **Status:** approved"
            ),
            encoding="utf-8",
        )
        res2 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        data2 = json.loads(res2.stdout)
        self.assertTrue(
            any(
                "plans/foo/INDEX.md" in w and "approved" in w
                for w in data2["warnings"]
            ),
            data2["warnings"],
        )

    def test_init_creates_glossary(self) -> None:
        res = self.run_cli("init", "--skip-agents", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        glos = self.root / "docs/pdl/glossary.md"
        self.assertTrue(glos.exists())
        self.assertIn("docs/pdl/glossary.md", json.loads(res.stdout)["created"])
        self.assertIn("Project Glossary", glos.read_text(encoding="utf-8"))

        # Idempotent: an existing glossary is never overwritten
        glos.write_text("# Project Glossary\n\n## custom\n- **Term:** custom\n", encoding="utf-8")
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        self.assertEqual(
            glos.read_text(encoding="utf-8"),
            "# Project Glossary\n\n## custom\n- **Term:** custom\n",
        )

    def test_terms_query_and_json(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## workspace

- **Term:** workspace
- **Definition:** The top-level container that owns projects, features, and plans.
- **Scope:** project-wide
- **Aliases:** Workspace
- **Forbidden Synonyms:** site, installation
- **Status:** active
- **Introduced-By:** DEC-001

## session

- **Term:** session
- **Definition:** One agent's bounded context for a single task.
- **Scope:** plan
- **Aliases:** agent-session
- **Forbidden Synonyms:** none
- **Status:** active
- **Introduced-By:** DEC-002
""",
            encoding="utf-8",
        )

        all_res = self.run_cli("terms", "--json")
        self.assertEqual(all_res.returncode, 0, all_res.stderr)
        all_entries = json.loads(all_res.stdout)
        self.assertEqual([e["term"] for e in all_entries], ["workspace", "session"])
        self.assertEqual(all_entries[0]["scope"], "project-wide")
        self.assertEqual(all_entries[0]["status"], "active")
        self.assertEqual(all_entries[1]["forbidden-synonyms"], "none")

        # Substring match on the definition text
        q_res = self.run_cli("terms", "--query", "bound", "--json")
        self.assertEqual(q_res.returncode, 0)
        self.assertEqual([e["term"] for e in json.loads(q_res.stdout)], ["session"])

        # Substring match on the term itself
        t_res = self.run_cli("terms", "--query", "workspace", "--json")
        self.assertEqual([e["term"] for e in json.loads(t_res.stdout)], ["workspace"])

        txt = self.run_cli("terms")
        self.assertEqual(txt.returncode, 0)
        self.assertIn("workspace (project-wide, active)", txt.stdout)

    def test_check_flags_unknown_vocabulary_term(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        feat = self.root / "docs/pdl/features/payments.md"
        feat.write_text(
            """# Feature Spec: Payments

- **Tier:** feature
- **Status:** draft
- **Vocabulary:** workspace, ledger-run
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )
        # Fresh glossary has no entries: both declared terms are unknown -> errors
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(
            any("Vocabulary term 'workspace' has no entry" in e for e in errors), errors
        )
        self.assertTrue(any("Vocabulary term 'ledger-run' has no entry" in e for e in errors), errors)

    def test_check_rejects_colliding_definitions(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## widget

- **Term:** widget
- **Definition:** First meaning of widget.
- **Scope:** project-wide
- **Status:** active
- **Introduced-By:** DEC-001

## widget

- **Term:** widget
- **Definition:** Second meaning of widget.
- **Scope:** project-wide
- **Status:** active
- **Introduced-By:** DEC-002

## gadget

- **Term:** gadget
- **Definition:** Project-wide gadget meaning.
- **Scope:** project-wide
- **Status:** active
- **Introduced-By:** DEC-003

## gadget

- **Term:** gadget
- **Definition:** Product-scoped gadget meaning.
- **Scope:** product
- **Status:** active
- **Introduced-By:** DEC-004

## gizmo

- **Term:** gizmo
- **Definition:** Roadmap gizmo meaning.
- **Scope:** roadmap
- **Status:** active
- **Introduced-By:** DEC-005

## gizmo

- **Term:** gizmo
- **Definition:** Feature gizmo meaning.
- **Scope:** feature
- **Status:** active
- **Introduced-By:** DEC-006
""",
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        # widget (same scope) and gadget (project-wide overlaps tier-2) collide;
        # gizmo (disjoint tier scopes) must NOT.
        collisions = [e for e in errors if "scope collision" in e]
        self.assertEqual(len(collisions), 2, errors)
        self.assertTrue(any("'widget'" in e for e in collisions))
        self.assertTrue(any("'gadget'" in e for e in collisions))
        self.assertFalse(any("'gizmo'" in e for e in errors), errors)

    def test_check_warns_deprecated_vocabulary_term(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## account

- **Term:** account
- **Definition:** Legacy billing account meaning.
- **Scope:** project-wide
- **Status:** deprecated
- **Introduced-By:** DEC-001
""",
            encoding="utf-8",
        )
        feat = self.root / "docs/pdl/features/billing.md"
        feat.write_text(
            """# Feature Spec: Billing

- **Tier:** feature
- **Status:** draft
- **Vocabulary:** account
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        warnings = json.loads(res.stdout)["warnings"]
        self.assertTrue(
            any("account" in w and "deprecated" in w for w in warnings), warnings
        )

        # --strict promotes the P8 warning to a failure
        strict = self.run_cli("check", "--no-git", "--strict", "--json")
        self.assertEqual(strict.returncode, 1)

    def test_compile_header_embeds_vocabulary_definitions(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## workspace

- **Term:** workspace
- **Definition:** The top-level container that owns projects, features, and plans.
- **Scope:** project-wide
- **Status:** active
- **Introduced-By:** DEC-001

## session

- **Term:** session
- **Definition:** One agent's bounded context for a single task.
- **Scope:** plan
- **Status:** active
- **Introduced-By:** DEC-002
""",
            encoding="utf-8",
        )
        feat = self.root / "docs/pdl/features/imports.md"
        feat.write_text(
            """# Feature Spec: Imports

- **Tier:** feature
- **Feature-ID:** F-09
- **Milestone:** M1
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending
- **Vocabulary:** workspace, session

## Scope & Non-Goals

- **In Scope:** CSV import.

## Acceptance Criteria

- `AC-01`: Imports parse within a session.
""",
            encoding="utf-8",
        )
        comp = self.run_cli(
            "compile-header", "--tier", "plan", "--feature", "imports", "--json"
        )
        self.assertEqual(comp.returncode, 0, comp.stderr)
        vocab = json.loads(comp.stdout)["vocabulary"]
        self.assertTrue(
            any(v["term"] == "workspace" and "top-level container" in v["definition"] for v in vocab),
            vocab,
        )
        self.assertTrue(
            any(v["term"] == "session" and "bounded context" in v["definition"] for v in vocab),
            vocab,
        )

    def test_init_repairs_marker_block_with_missing_end_marker(self) -> None:
        start = "<!-- pdl-time:start v1 -->"
        end = "<!-- pdl-time:end -->"
        # Corrupted AGENTS.md: start marker present, end marker lost to junk.
        (self.root / "AGENTS.md").write_text(
            f"# Repo Rules\nKeep it simple.\n\n{start}\nleftover garbage\nwith no closing marker\n",
            encoding="utf-8",
        )

        res = self.run_cli("init", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertIn("AGENTS.md: updated", data["agents"])

        agents_text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(agents_text.count(start), 1, agents_text)
        self.assertEqual(agents_text.count(end), 1, agents_text)
        # Whatever preceded the start marker is kept; the junk tail is gone.
        self.assertIn("# Repo Rules", agents_text)
        self.assertIn("Keep it simple.", agents_text)
        self.assertNotIn("leftover garbage", agents_text)

        # Repaired file is stable: a second init must not append a second block.
        res2 = self.run_cli("init", "--json")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertIn("AGENTS.md: unchanged", json.loads(res2.stdout)["agents"])
        self.assertEqual(
            (self.root / "AGENTS.md").read_text(encoding="utf-8").count(start), 1
        )

    def test_upsert_marked_block_round_trips_backslash_sequences(self) -> None:
        # The CLI's block content comes from a clean template, so escape-like
        # content cannot be injected through any command; exercise the upsert
        # function directly with a block full of regex replacement-template
        # sequences that must round-trip literally.
        path = self.root / "AGENTS.md"
        start = "<!-- pdl-time:start v1 -->"
        end = "<!-- pdl-time:end -->"
        path.write_text(
            f"# Rules\n\n{start}\nold block\n{end}\n\n## After\n",
            encoding="utf-8",
        )
        evil_block = (
            f"{start}\n"
            "Rule mentioning \\g<0>, \\1, \\g<name> and \\n stay literal.\n"
            f"{end}"
        )
        action = pdl.upsert_marked_block(path, evil_block, start, end)
        self.assertEqual(action, "updated")
        text = path.read_text(encoding="utf-8")
        self.assertIn(
            "Rule mentioning \\g<0>, \\1, \\g<name> and \\n stay literal.", text
        )
        self.assertNotIn("old block", text)
        # Content outside the block survives the replacement.
        self.assertIn("# Rules", text)
        self.assertIn("## After", text)

    def test_decisions_index_escapes_pipes_in_titles_and_tags(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        dec_dir = self.root / "docs/pdl/decisions"
        (dec_dir / "DEC-010-pipe-heavy.md").write_text(
            """# DEC-010: Choose Redis | Valkey | keyspace split

- **Tier:** product
- **Date:** 2026-12-18
- **Status:** active
- **Owner:** @paolo
- **Tags:** cache | infra | a/b
- **Overrides-Upper-Tier:** none

## Decision
Pick one store; no dual-write shims.
""",
            encoding="utf-8",
        )

        self.assertEqual(self.run_cli("decisions", "--reindex").returncode, 0)
        idx_text = (dec_dir / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("Choose Redis \\| Valkey \\| keyspace split", idx_text)
        self.assertIn("cache \\| infra \\| a/b", idx_text)

        # The data row keeps exactly 7 cells when split on unescaped pipes.
        row = next(
            ln for ln in idx_text.splitlines() if ln.startswith("| DEC-010")
        )
        cells = re.split(r"(?<!\\)\|", row)
        self.assertEqual(len(cells), 9, row)  # empty ends + 7 cells

    def test_decision_id_falls_back_to_filename_stem(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        dec_dir = self.root / "docs/pdl/decisions"
        # No **ID:** metadata line: id must derive from the DEC-*.md stem.
        (dec_dir / "DEC-007-no-id-meta.md").write_text(
            """# DEC-007: Record without explicit ID metadata

- **Tier:** roadmap
- **Date:** 2026-12-18
- **Status:** active

## Decision
Body.
""",
            encoding="utf-8",
        )
        # Explicit ID metadata wins even when it disagrees with the filename.
        (dec_dir / "DEC-008-with-meta.md").write_text(
            """# DEC-008: Record with explicit ID metadata

- **ID:** DEC-099
- **Tier:** roadmap
- **Date:** 2026-12-18
- **Status:** active

## Decision
Body.
""",
            encoding="utf-8",
        )

        res = self.run_cli("decisions", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        items = json.loads(res.stdout)
        self.assertEqual([r["id"] for r in items], ["DEC-007", "DEC-099"])

    def test_check_tracks_feature_status_per_slug(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for slug, status in [("alpha", "approved"), ("beta", "draft")]:
            (self.root / f"docs/pdl/features/{slug}.md").write_text(
                f"# Feature Spec: {slug}\n\n- **Tier:** feature\n- **Status:** {status}\n- **Aligned-With:** pending\n",
                encoding="utf-8",
            )
            pdir = self.root / f"docs/pdl/plans/{slug}"
            pdir.mkdir(parents=True, exist_ok=True)
            (pdir / "INDEX.md").write_text(
                f"# Plan: {slug}\n\n- **Tier:** plan\n- **Feature-Spec:** ../../features/{slug}.md\n- **Status:** draft\n- **Aligned-With:** pending\n",
                encoding="utf-8",
            )

        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(
            any("plans/alpha/INDEX.md" in w and "approved" in w for w in data["warnings"]),
            data["warnings"],
        )
        self.assertFalse(
            any("plans/beta/INDEX.md" in w for w in data["warnings"]),
            data["warnings"],
        )

        # Reverse statuses to prove alphabetical order never leaks across features
        (self.root / "docs/pdl/features/alpha.md").write_text(
            "# Feature Spec: alpha\n\n- **Tier:** feature\n- **Status:** draft\n- **Aligned-With:** pending\n",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/features/beta.md").write_text(
            "# Feature Spec: beta\n\n- **Tier:** feature\n- **Status:** approved\n- **Aligned-With:** pending\n",
            encoding="utf-8",
        )
        res2 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        data2 = json.loads(res2.stdout)
        self.assertFalse(
            any("plans/alpha/INDEX.md" in w for w in data2["warnings"]),
            data2["warnings"],
        )
        self.assertTrue(
            any("plans/beta/INDEX.md" in w and "approved" in w for w in data2["warnings"]),
            data2["warnings"],
        )

    def test_check_warns_when_decisions_index_content_drifts(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        dec_path = self.root / "docs/pdl/decisions/DEC-001-cache.md"
        dec_path.write_text(
            """# DEC-001: Use Redis cache

- **ID:** DEC-001
- **Tier:** product
- **Date:** 2026-12-20
- **Status:** active
- **Owner:** unassigned
- **Tags:** cache
- **Overrides-Upper-Tier:** none

## Decision
Use Redis.
""",
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("decisions", "--reindex").returncode, 0)
        clean = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertFalse(any("decisions/INDEX.md" in w for w in clean["warnings"]), clean["warnings"])

        # Edit status without reindexing -> must warn even though filename stays in INDEX.md
        dec_path.write_text(
            dec_path.read_text(encoding="utf-8").replace("- **Status:** active", "- **Status:** superseded"),
            encoding="utf-8",
        )
        edited = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertTrue(any("decisions/INDEX.md" in w for w in edited["warnings"]), edited["warnings"])

        # Reindex clears warning, then deleting decision without reindexing warns again
        self.assertEqual(self.run_cli("decisions", "--reindex").returncode, 0)
        dec_path.unlink()
        removed = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertTrue(any("decisions/INDEX.md" in w for w in removed["warnings"]), removed["warnings"])

    def test_decisions_index_escapes_pipes_in_overrides_upper_tier(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/decisions/DEC-011-pipe-override.md").write_text(
            """# DEC-011: Override with pipe

- **ID:** DEC-011
- **Tier:** feature
- **Date:** 2026-12-20
- **Status:** active
- **Owner:** unassigned
- **Tags:** perf
- **Overrides-Upper-Tier:** charter: Speed | Craft

## Decision
Bounded exception.
""",
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("decisions", "--reindex").returncode, 0)
        idx_text = (self.root / "docs/pdl/decisions/INDEX.md").read_text(encoding="utf-8")
        row = next(ln for ln in idx_text.splitlines() if ln.startswith("| DEC-011"))
        cells = re.split(r"(?<!\\)\|", row)
        self.assertEqual(len(cells), 9, row)
        self.assertIn("charter: Speed \\| Craft", row)

    def test_compile_header_milestone_uses_word_boundary(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        roadmap = self.root / "docs/pdl/03-roadmap.md"
        roadmap.write_text(
            """# Tier 3: Roadmap

- **Tier:** roadmap
- **Status:** approved
- **Owner:** unassigned
- **Notify-On-Change:** none
- **Aligned-With:** pending

## Milestones

### M10 · Scale

- **Status:** planned
- **Milestone Posture:** Optimize throughput at all costs

### M1 · Core

- **Status:** planned
- **Milestone Posture:** Clean minimal core with strict tests
""",
            encoding="utf-8",
        )
        res = self.run_cli("compile-header", "--tier", "feature", "--milestone", "M1", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        bullets = json.loads(res.stdout)["bullets"]
        self.assertTrue(any("Clean minimal core" in b for b in bullets), bullets)
        self.assertFalse(any("Optimize throughput" in b for b in bullets), bullets)

    def test_check_rejects_invalid_glossary_scope(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## valid-all
- **Term:** valid-all
- **Definition:** Canonical project-wide term.
- **Scope:** project-wide
- **Status:** active

## valid-charter
- **Term:** valid-charter
- **Definition:** Canonical charter term.
- **Scope:** charter
- **Status:** active

## valid-product
- **Term:** valid-product
- **Definition:** Canonical product term.
- **Scope:** product
- **Status:** active

## valid-roadmap
- **Term:** valid-roadmap
- **Definition:** Canonical roadmap term.
- **Scope:** roadmap
- **Status:** active

## valid-feature
- **Term:** valid-feature
- **Definition:** Canonical feature term.
- **Scope:** feature
- **Status:** active

## valid-plan
- **Term:** valid-plan
- **Definition:** Canonical plan term.
- **Scope:** plan
- **Status:** active

## legacy-scope
- **Term:** legacy-scope
- **Definition:** Uses dropped tier-2 syntax.
- **Scope:** tier-2
- **Status:** active

## bogus-scope
- **Term:** bogus-scope
- **Definition:** Unknown scope string.
- **Scope:** bogus
- **Status:** active
""",
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(any("legacy-scope" in e and "tier-2" in e for e in errors), errors)
        self.assertTrue(any("bogus-scope" in e and "bogus" in e for e in errors), errors)
        self.assertFalse(any("valid-" in e for e in errors), errors)

    def test_charter_objectives_drift_but_identity_prose_does_not(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        charter = self.root / "docs/pdl/01-charter.md"
        product = self.root / "docs/pdl/02-product-spec.md"
        roadmap = self.root / "docs/pdl/03-roadmap.md"

        charter_text = charter.read_text(encoding="utf-8")
        self.assertIn("## Identity", charter_text)
        self.assertIn("## Objectives & Business Model", charter_text)

        for p in (charter, product, roadmap):
            p.write_text(
                p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"),
                encoding="utf-8",
            )
        self.assertEqual(self.run_cli("stamp", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md").returncode, 0)
        self.assertEqual(self.run_cli("check", "--no-git").returncode, 0)

        # Editing ## Identity prose must NOT trigger drift
        charter.write_text(
            charter.read_text(encoding="utf-8").replace("<name and one-line summary>", "MyApp — polished summary"),
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("check", "--no-git").returncode, 0)

        # Editing Primary Objective in ## Objectives & Business Model MUST trigger drift
        charter.write_text(
            charter.read_text(encoding="utf-8").replace(
                "<measurable outcome that defines success>",
                "Reach 500 weekly active teams",
            ),
            encoding="utf-8",
        )
        drift1 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(drift1.returncode, 1)
        self.assertTrue(any("DRIFT detected against 'charter'" in e for e in json.loads(drift1.stdout)["errors"]))

        # Re-stamp, then edit Business Model -> MUST also trigger drift
        self.assertEqual(self.run_cli("stamp", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md").returncode, 0)
        charter.write_text(
            charter.read_text(encoding="utf-8").replace(
                "<how it creates value or sustains itself>",
                "Usage-based SaaS seats",
            ),
            encoding="utf-8",
        )
        drift2 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(drift2.returncode, 1)
        self.assertTrue(any("DRIFT detected against 'charter'" in e for e in json.loads(drift2.stdout)["errors"]))

    def test_compile_header_vocabulary_not_truncated_at_default_max_lines(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/01-charter.md").write_text(
            """# Tier 1: Charter

- **Tier:** charter
- **Status:** approved
- **Stage:** stabilization

## Engineering Posture & Value Sliders
- **Speed vs. Structural Craft:** Favor structural craft strictly.
- **Bugfix / Tech-Debt Rule:** Eliminate root causes; no shims.
- **Simplicity:** Keep dependencies minimal.

## Testing Strategy
- **Preferred Checks:** Real integration checks against SQLite.

## Non-Goals & Forbidden Shortcuts
- Never silence errors.
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/02-product-spec.md").write_text(
            """# Tier 2: Product Spec

- **Tier:** product
- **Status:** approved
- **Aligned-With:** pending

## Product Invariants
- Deterministic JSON output across platforms.

## Testing & Quality Gates
- **Release Criteria:** Full unit and integration suite passes.
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/03-roadmap.md").write_text(
            """# Tier 3: Roadmap

- **Tier:** roadmap
- **Status:** approved
- **Aligned-With:** pending

## Milestones

### M1 · Core
- **Milestone Posture:** Harden core paths with zero workarounds
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/decisions/DEC-001-override.md").write_text(
            """# DEC-001: Temporary fallback for v1 export

- **ID:** DEC-001
- **Tier:** feature
- **Date:** 2026-12-20
- **Status:** active
- **Overrides-Upper-Tier:** charter: No shims

## Decision
Keep export shim for M1 only.
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/decisions/DEC-002-override.md").write_text(
            """# DEC-002: Allow legacy auth header

- **ID:** DEC-002
- **Tier:** feature
- **Date:** 2026-12-20
- **Status:** active
- **Overrides-Upper-Tier:** charter: Clean break

## Decision
Accept X-Legacy-Auth during migration.
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## workspace
- **Term:** workspace
- **Definition:** Top-level container owning projects and plans.
- **Scope:** project-wide
- **Status:** active

## session
- **Term:** session
- **Definition:** Single bounded agent execution window.
- **Scope:** plan
- **Status:** active
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/features/imports.md").write_text(
            """# Feature Spec: Imports

- **Tier:** feature
- **Milestone:** M1
- **Status:** approved
- **Vocabulary:** workspace, session
- **Aligned-With:** pending

## Acceptance Criteria
- `AC-01`: Import validates schema before writing.
- `AC-02`: Import reports line-level errors.

## Testing Strategy
- `AC-01` -> **integration:** Test with real SQLite file.
""",
            encoding="utf-8",
        )

        # Default --max-lines (10) MUST NOT truncate vocabulary!
        comp_json = self.run_cli("compile-header", "--tier", "plan", "--feature", "imports", "--json")
        self.assertEqual(comp_json.returncode, 0, comp_json.stderr)
        data = json.loads(comp_json.stdout)
        self.assertEqual(len(data["bullets"]), 10)
        self.assertTrue(data["truncated"])
        vocab_terms = [v["term"] for v in data["vocabulary"]]
        self.assertEqual(vocab_terms, ["workspace", "session"])

        comp_txt = self.run_cli("compile-header", "--tier", "plan", "--feature", "imports")
        self.assertEqual(comp_txt.returncode, 0, comp_txt.stderr)
        self.assertIn("## Vocabulary", comp_txt.stdout)
        self.assertIn("Top-level container owning projects and plans.", comp_txt.stdout)
        self.assertIn("Single bounded agent execution window.", comp_txt.stdout)

    def test_compile_header_resolves_disjoint_scopes_by_target_tier(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        (self.root / "docs/pdl/glossary.md").write_text(
            """# Project Glossary

## session
- **Term:** session
- **Definition:** Roadmap planning cycle.
- **Scope:** roadmap
- **Status:** active

## session
- **Term:** session
- **Definition:** Coding agent execution window.
- **Scope:** plan
- **Status:** active

## tenant
- **Term:** tenant
- **Definition:** Isolated customer organization.
- **Scope:** product
- **Status:** active
""",
            encoding="utf-8",
        )
        (self.root / "docs/pdl/features/sync.md").write_text(
            """# Feature Spec: Sync

- **Tier:** feature
- **Milestone:** M1
- **Status:** approved
- **Vocabulary:** session, tenant
- **Aligned-With:** pending
""",
            encoding="utf-8",
        )

        # Compiling for plan picks plan's `session` (NOT roadmap's) + inherited product `tenant`
        plan_comp = self.run_cli("compile-header", "--tier", "plan", "--feature", "sync", "--json")
        self.assertEqual(plan_comp.returncode, 0, plan_comp.stderr)
        plan_vocab = json.loads(plan_comp.stdout)["vocabulary"]
        self.assertEqual(len(plan_vocab), 2, plan_vocab)
        session_entry = next(v for v in plan_vocab if v["term"] == "session")
        self.assertEqual(session_entry["scope"], "plan")
        self.assertIn("Coding agent execution window", session_entry["definition"])
        tenant_entry = next(v for v in plan_vocab if v["term"] == "tenant")
        self.assertEqual(tenant_entry["scope"], "product")

        # Compiling for feature --feature sync includes feature's own Vocabulary and picks roadmap `session`
        feat_comp = self.run_cli("compile-header", "--tier", "feature", "--feature", "sync", "--json")
        self.assertEqual(feat_comp.returncode, 0, feat_comp.stderr)
        feat_vocab = json.loads(feat_comp.stdout)["vocabulary"]
        feat_session = next(v for v in feat_vocab if v["term"] == "session")
        self.assertEqual(feat_session["scope"], "roadmap")
        self.assertTrue(any(v["term"] == "tenant" for v in feat_vocab), feat_vocab)

    def test_glossary_definition_edit_drifts_only_affected_artifacts(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        glossary = self.root / "docs/pdl/glossary.md"
        glossary.write_text(
            """# Project Glossary

## workspace
- **Term:** workspace
- **Definition:** Top-level project container.
- **Scope:** project-wide
- **Status:** active

## invoice
- **Term:** invoice
- **Definition:** Monthly billing statement.
- **Scope:** project-wide
- **Status:** active
""",
            encoding="utf-8",
        )
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")

        for slug, vocab_line in [
            ("auth", "- **Vocabulary:** workspace\n"),
            ("billing", "- **Vocabulary:** invoice\n"),
            ("misc", ""),
        ]:
            (self.root / f"docs/pdl/features/{slug}.md").write_text(
                f"# Feature Spec: {slug}\n\n- **Tier:** feature\n- **Milestone:** M1\n- **Status:** approved\n{vocab_line}- **Aligned-With:** pending\n\n## Testing Strategy\n- `AC-01` -> **unit:** check\n",
                encoding="utf-8",
            )

        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth.md",
                "docs/pdl/features/billing.md",
                "docs/pdl/features/misc.md",
            ).returncode,
            0,
        )
        self.assertIn("glossary:", (self.root / "docs/pdl/features/auth.md").read_text(encoding="utf-8"))
        self.assertIn("glossary:", (self.root / "docs/pdl/features/billing.md").read_text(encoding="utf-8"))
        self.assertNotIn("glossary:", (self.root / "docs/pdl/features/misc.md").read_text(encoding="utf-8"))
        self.assertEqual(self.run_cli("check", "--no-git").returncode, 0)

        # Edit only `workspace` definition -> ONLY features/auth.md must drift!
        glossary.write_text(
            glossary.read_text(encoding="utf-8").replace(
                "Top-level project container.",
                "Multi-tenant project container with billing boundary.",
            ),
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(
            any("features/auth.md" in e and "DRIFT detected against 'glossary'" in e for e in errors),
            errors,
        )
        self.assertFalse(any("features/billing.md" in e for e in errors), errors)
        self.assertFalse(any("features/misc.md" in e for e in errors), errors)

    def test_check_validates_plan_step_structure_and_vocabulary(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        plan_dir = self.root / "docs/pdl/plans/auth"
        plan_dir.mkdir(parents=True, exist_ok=True)
        (plan_dir / "INDEX.md").write_text(
            """# Implementation Plan: Auth

- **Tier:** plan
- **Status:** draft
- **Aligned-With:** pending

## Inherited Alignment
- Fix root causes strictly.
""",
            encoding="utf-8",
        )
        step = plan_dir / "step-01-bad.md"
        step.write_text(
            """# Step 01: Bad Step

- **Tier:** wrong-tier
- **Aligned-With:** pending
- **Vocabulary:** unknown-term

## Alignment Guardrail
- <e.g., Favor structural refactoring over quick patches.>

## Verify
`<command>` → <expected result>
""",
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(any("step-01-bad.md" in e and "expected Tier 'plan-step'" in e for e in errors), errors)
        self.assertTrue(any("step-01-bad.md" in e and "Alignment Guardrail" in e for e in errors), errors)
        self.assertTrue(any("step-01-bad.md" in e and "Verify" in e for e in errors), errors)
        self.assertTrue(any("step-01-bad.md" in e and "unknown-term" in e for e in errors), errors)

        # Fix all four violations -> errors clear (pending on draft INDEX is INFO, not WARN)
        step.write_text(
            """# Step 01: Good Step

- **Tier:** plan-step
- **Aligned-With:** pending

## Alignment Guardrail
- Fix root causes strictly; no localized shims.

## Verify
`python3 -m unittest tests/test_auth.py` → all tests pass
""",
            encoding="utf-8",
        )
        res2 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        data2 = json.loads(res2.stdout)
        self.assertEqual(data2["errors"], [])
        self.assertFalse(any("step-01-bad.md" in w for w in data2["warnings"]), data2["warnings"])
        self.assertTrue(any("step-01-bad.md" in i and "still draft" in i for i in data2["info"]), data2["info"])

    def test_plan_step_stamp_drift_and_completed_skip(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")
        (self.root / "docs/pdl/features/auth.md").write_text(
            "# Feature Spec: Auth\n\n- **Tier:** feature\n- **Milestone:** M1\n- **Status:** approved\n- **Aligned-With:** pending\n\n## Testing Strategy\n- `AC-01` -> **unit:** check\n",
            encoding="utf-8",
        )
        plan_dir = self.root / "docs/pdl/plans/auth"
        plan_dir.mkdir(parents=True, exist_ok=True)
        plan_idx = plan_dir / "INDEX.md"
        plan_idx.write_text(
            """# Implementation Plan: Auth

- **Tier:** plan
- **Feature-Spec:** ../../features/auth.md
- **Status:** approved
- **Fast-Test-Command:** `pytest -q`
- **Aligned-With:** pending

## Inherited Alignment
- Fix root causes strictly.

## Steps
- [ ] 01 done step — [step-01-done.md](step-01-done.md)
- [ ] 02 todo step — [step-02-todo.md](step-02-todo.md)
""",
            encoding="utf-8",
        )
        step1 = plan_dir / "step-01-done.md"
        step2 = plan_dir / "step-02-todo.md"
        for s in (step1, step2):
            s.write_text(
                """# Step

- **Tier:** plan-step
- **Aligned-With:** pending

## Alignment Guardrail
- Fix root causes strictly.

## Verify
`pytest -q` → passes
""",
                encoding="utf-8",
            )

        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth.md",
                "docs/pdl/plans/auth/INDEX.md",
            ).returncode,
            0,
        )
        # Pending steps under an approved INDEX must warn
        pending = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertTrue(any("step-01-done.md" in w and "approved" in w for w in pending["warnings"]), pending["warnings"])

        # Stamp both steps -> Aligned-With: plan:<hash>, check --strict passes
        st = self.run_cli("stamp", "docs/pdl/plans/auth/step-01-done.md", "docs/pdl/plans/auth/step-02-todo.md")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertIn("plan:", step1.read_text(encoding="utf-8"))
        self.assertEqual(self.run_cli("check", "--no-git", "--strict").returncode, 0)

        # Mark step-01 completed via `- [x]` link, edit INDEX alignment -> ONLY step-02 drifts!
        plan_idx.write_text(
            plan_idx.read_text(encoding="utf-8")
            .replace("- [ ] 01 done step", "- [x] 01 done step")
            .replace("- Fix root causes strictly.", "- Fix root causes strictly; enforce strict 401."),
            encoding="utf-8",
        )
        drift = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(drift.returncode, 1)
        errors = json.loads(drift.stdout)["errors"]
        self.assertTrue(
            any("step-02-todo.md" in e and "DRIFT detected against 'plan'" in e for e in errors),
            errors,
        )
        self.assertFalse(any("step-01-done.md" in e for e in errors), errors)

    def test_plan_step_extra_vocabulary_adds_glossary_hash(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        glossary = self.root / "docs/pdl/glossary.md"
        glossary.write_text(
            """# Project Glossary

## token
- **Term:** token
- **Definition:** Signed JWT bearer credential.
- **Scope:** project-wide
- **Status:** active
""",
            encoding="utf-8",
        )
        plan_dir = self.root / "docs/pdl/plans/auth"
        plan_dir.mkdir(parents=True, exist_ok=True)
        (plan_dir / "INDEX.md").write_text(
            """# Implementation Plan: Auth

- **Tier:** plan
- **Status:** draft
- **Aligned-With:** pending

## Inherited Alignment
- Keep auth strict.
""",
            encoding="utf-8",
        )
        step = plan_dir / "step-01-tokens.md"
        step.write_text(
            """# Step 01: Tokens

- **Tier:** plan-step
- **Vocabulary:** token
- **Aligned-With:** pending

## Alignment Guardrail
- Keep auth strict.

## Verify
`pytest -q` → passes
""",
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("stamp", "docs/pdl/plans/auth/step-01-tokens.md").returncode, 0)
        step_text = step.read_text(encoding="utf-8")
        self.assertIn("plan:", step_text)
        self.assertIn("glossary:", step_text)
        self.assertEqual(self.run_cli("check", "--no-git").returncode, 0)

        # Edit token definition -> step drifts on glossary
        glossary.write_text(
            glossary.read_text(encoding="utf-8").replace(
                "Signed JWT bearer credential.",
                "Opaque session key stored in Redis.",
            ),
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(
            any("step-01-tokens.md" in e and "DRIFT detected against 'glossary'" in e for e in errors),
            errors,
        )

    def test_init_agents_snippet_mentions_glossary_and_portable_pdl_paths(self) -> None:
        res = self.run_cli("init")
        self.assertEqual(res.returncode, 0, res.stderr)
        agents_text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("docs/pdl/glossary.md", agents_text)
        self.assertIn(".agents/skills/pdl-time", agents_text)
        self.assertIn(".claude/skills/pdl-time", agents_text)
        self.assertIn(".github/skills/pdl-time", agents_text)

    def test_check_detects_missing_step_needs_and_cycles(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        pdir = self.root / "docs/pdl/plans/auth"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "INDEX.md").write_text(
            "# Plan: Auth\n\n- **Tier:** plan\n- **Status:** draft\n- **Aligned-With:** pending\n\n## Inherited Alignment\n- Keep auth strict.\n",
            encoding="utf-8",
        )
        # Missing dependency (step 99 does not exist) + 2-node cycle (01 <-> 02)
        (pdir / "step-01-a.md").write_text(
            "# Step 01: A\n\n- **Tier:** plan-step\n- **Needs:** 02, 99\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict auth.\n\n## Verify\n`pytest` -> ok\n",
            encoding="utf-8",
        )
        (pdir / "step-02-b.md").write_text(
            "# Step 02: B\n\n- **Tier:** plan-step\n- **Needs:** 01\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict auth.\n\n## Verify\n`pytest` -> ok\n",
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res.returncode, 1)
        errors = json.loads(res.stdout)["errors"]
        self.assertTrue(any("unknown step '99'" in e for e in errors), errors)
        self.assertTrue(any("dependency cycle" in e for e in errors), errors)

        # Fix dependencies into a clean DAG (01 -> none, 02 -> 01) -> errors clear
        (pdir / "step-01-a.md").write_text(
            "# Step 01: A\n\n- **Tier:** plan-step\n- **Needs:** none\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict auth.\n\n## Verify\n`pytest` -> ok\n",
            encoding="utf-8",
        )
        res2 = self.run_cli("check", "--no-git", "--json")
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        self.assertEqual(json.loads(res2.stdout)["errors"], [])

    def test_check_warns_uncovered_feature_ac_in_approved_plan(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")
        (self.root / "docs/pdl/features/auth.md").write_text(
            """# Feature Spec: Auth

- **Tier:** feature
- **Milestone:** M1
- **Status:** approved
- **Aligned-With:** pending

## Acceptance Criteria
- `AC-01`: Expired tokens return 401.
- `AC-02`: Invalid signatures return 401.

## Testing Strategy
- `AC-01` -> **unit:** token test
""",
            encoding="utf-8",
        )
        pdir = self.root / "docs/pdl/plans/auth"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "INDEX.md").write_text(
            """# Plan: Auth

- **Tier:** plan
- **Feature-Spec:** ../../features/auth.md
- **Status:** approved
- **Fast-Test-Command:** `pytest -q`
- **Aligned-With:** pending

## Inherited Alignment
- Keep auth strict.

## Steps
- [ ] 01 expire — [step-01-expire.md](step-01-expire.md)
""",
            encoding="utf-8",
        )
        step = pdir / "step-01-expire.md"
        step.write_text(
            "# Step 01: Expire\n\n- **Tier:** plan-step\n- **Needs:** none\n- **Covers:** AC-01\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Keep auth strict.\n\n## Verify\n`pytest -q` -> ok\n",
            encoding="utf-8",
        )
        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth.md",
                "docs/pdl/plans/auth/INDEX.md",
                "docs/pdl/plans/auth/step-01-expire.md",
            ).returncode,
            0,
        )
        res = self.run_cli("check", "--no-git", "--strict", "--json")
        self.assertEqual(res.returncode, 1)
        warnings = json.loads(res.stdout)["warnings"]
        self.assertTrue(any("AC-02" in w and "does not cover" in w for w in warnings), warnings)

        # Cover AC-02 in step-01 -> strict check passes cleanly
        step.write_text(
            step.read_text(encoding="utf-8").replace("- **Covers:** AC-01", "- **Covers:** AC-01, AC-02"),
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("check", "--no-git", "--strict").returncode, 0)

    def test_status_reports_tiers_health_and_runnable_parallel_steps(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        charter = self.root / "docs/pdl/01-charter.md"
        charter.write_text(
            charter.read_text(encoding="utf-8")
            .replace("- **Status:** draft", "- **Status:** approved")
            .replace("- **Stage:** validation", "- **Stage:** stabilization"),
            encoding="utf-8",
        )
        pdir = self.root / "docs/pdl/plans/auth"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "INDEX.md").write_text(
            """# Plan: Auth

- **Tier:** plan
- **Status:** approved
- **Mode:** parallel
- **Current:** step 02 (not started)
- **Last-Stop:** step 01 done
- **Fast-Test-Command:** `pytest -q`
- **Aligned-With:** pending

## Inherited Alignment
- Keep auth strict.

## Steps
- [x] 01 core — [step-01-core.md](step-01-core.md)
- [ ] 02 validator — [step-02-validator.md](step-02-validator.md) (needs: 01)
- [ ] 03 docs — [step-03-docs.md](step-03-docs.md) (needs: 01) ∥ 02
- [ ] 04 final — [step-04-final.md](step-04-final.md) (needs: 02, 03)
""",
            encoding="utf-8",
        )
        for num, name, needs in [
            ("01", "core", "none"),
            ("02", "validator", "01"),
            ("03", "docs", "01"),
            ("04", "final", "02, 03"),
        ]:
            (pdir / f"step-{num}-{name}.md").write_text(
                f"# Step {num}\n\n- **Tier:** plan-step\n- **Needs:** {needs}\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict auth.\n\n## Verify\n`pytest` -> ok\n",
                encoding="utf-8",
            )

        res = self.run_cli("status", "--no-git", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["tiers"]["charter"]["stage"], "stabilization")
        self.assertEqual(len(data["plans"]), 1)
        plan = data["plans"][0]
        self.assertEqual(plan["slug"], "auth")
        self.assertEqual(plan["mode"], "parallel")
        self.assertEqual(plan["counts"], {"todo": 3, "in_progress": 0, "done": 1, "blocked": 0})
        self.assertEqual(plan["next_runnable"], ["02", "03"])
        self.assertEqual(plan["parallel_ready"], ["02", "03"])

        txt = self.run_cli("status", "--no-git")
        self.assertEqual(txt.returncode, 0, txt.stderr)
        self.assertIn("Plan auth", txt.stdout)
        self.assertIn("parallel-ready", txt.stdout)

    def test_archive_moves_completed_plan_and_prevents_future_drift(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")
        (self.root / "docs/pdl/features/auth.md").write_text(
            "# Feature Spec: Auth\n\n- **Tier:** feature\n- **Milestone:** M1\n- **Status:** approved\n- **Aligned-With:** pending\n\n## Testing Strategy\n- `AC-01` -> **unit:** ok\n",
            encoding="utf-8",
        )
        pdir = self.root / "docs/pdl/plans/auth"
        pdir.mkdir(parents=True, exist_ok=True)
        idx = pdir / "INDEX.md"
        idx.write_text(
            "# Plan: Auth\n\n- **Tier:** plan\n- **Feature-Spec:** ../../features/auth.md\n- **Status:** approved\n- **Fast-Test-Command:** `pytest`\n- **Aligned-With:** pending\n\n## Inherited Alignment\n- Strict auth.\n\n## Steps\n- [ ] 01 core — [step-01-core.md](step-01-core.md)\n",
            encoding="utf-8",
        )
        (pdir / "step-01-core.md").write_text(
            "# Step 01: Core\n\n- **Tier:** plan-step\n- **Needs:** none\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict auth.\n\n## Verify\n`pytest` -> ok\n",
            encoding="utf-8",
        )
        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth.md",
                "docs/pdl/plans/auth/INDEX.md",
                "docs/pdl/plans/auth/step-01-core.md",
            ).returncode,
            0,
        )

        # Archiving while step 01 is still [ ] must fail without --force
        fail = self.run_cli("archive", "auth", "--date", "2026-12-21")
        self.assertEqual(fail.returncode, 1)
        self.assertIn("unfinished", fail.stderr.lower())

        # Mark step 01 [x] -> archive succeeds
        idx.write_text(idx.read_text(encoding="utf-8").replace("- [ ] 01 core", "- [x] 01 core"), encoding="utf-8")
        ok = self.run_cli("archive", "auth", "--date", "2026-12-21", "--json")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertEqual(payload["to"], "docs/pdl/archive/2026-12-21-auth")
        self.assertFalse(pdir.exists())
        self.assertTrue((self.root / "docs/pdl/archive/2026-12-21-auth/INDEX.md").exists())

        # Status shows no active plans
        st = json.loads(self.run_cli("status", "--no-git", "--json").stdout)
        self.assertEqual(st["plans"], [])

        # Editing Charter later must NOT trigger drift on the archived plan
        charter = self.root / "docs/pdl/01-charter.md"
        charter.write_text(charter.read_text(encoding="utf-8").replace("- **Stage:** validation", "- **Stage:** growth"), encoding="utf-8")
        chk = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertFalse(any("2026-12-21-auth" in e or "plans/auth" in e for e in chk["errors"]), chk["errors"])

    def test_plan_alignment_guardrail_heading_prevents_false_step_drift(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")
        (self.root / "docs/pdl/features/auth.md").write_text(
            "# Feature Spec: Auth\n\n- **Tier:** feature\n- **Milestone:** M1\n- **Status:** approved\n- **Aligned-With:** pending\n\n## Testing Strategy\n- `AC-01` -> **unit:** ok\n",
            encoding="utf-8",
        )
        pdir = self.root / "docs/pdl/plans/auth"
        pdir.mkdir(parents=True, exist_ok=True)
        idx = pdir / "INDEX.md"
        idx.write_text(
            "# Plan: Auth\n\n- **Tier:** plan\n- **Feature-Spec:** ../../features/auth.md\n- **Status:** approved\n- **Current:** step 01\n- **Last-Stop:** none\n- **Fast-Test-Command:** `pytest`\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Keep auth strict.\n\n## Steps\n- [ ] 01 core — [step-01-core.md](step-01-core.md)\n- [ ] 02 edge — [step-02-edge.md](step-02-edge.md) (needs: 01)\n",
            encoding="utf-8",
        )
        for num, name, needs in (("01", "core", "none"), ("02", "edge", "01")):
            (pdir / f"step-{num}-{name}.md").write_text(
                f"# Step {num}: {name}\n\n- **Tier:** plan-step\n- **Needs:** {needs}\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Keep auth strict.\n\n## Verify\n`pytest` -> ok\n",
                encoding="utf-8",
            )
        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/auth.md",
                "docs/pdl/plans/auth/INDEX.md",
                "docs/pdl/plans/auth/step-01-core.md",
                "docs/pdl/plans/auth/step-02-edge.md",
            ).returncode,
            0,
        )
        self.assertEqual(self.run_cli("check", "--no-git", "--strict").returncode, 0)

        # Marking step 01 done & advancing Current/Last-Stop must NOT trigger false plan drift
        idx.write_text(
            idx.read_text(encoding="utf-8")
            .replace("- **Current:** step 01", "- **Current:** step 02")
            .replace("- **Last-Stop:** none", "- **Last-Stop:** step 01 done")
            .replace("- [ ] 01 core", "- [x] 01 core"),
            encoding="utf-8",
        )
        res = self.run_cli("check", "--no-git", "--strict")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

        # Editing the guardrail bullet MUST trigger plan drift on pending step-02 only
        idx.write_text(
            idx.read_text(encoding="utf-8").replace("- Keep auth strict.", "- Require strict MFA."),
            encoding="utf-8",
        )
        chk = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertTrue(
            any("step-02-edge.md" in e and "DRIFT detected against 'plan'" in e for e in chk["errors"]),
            chk["errors"],
        )
        self.assertFalse(any("step-01-core.md" in e for e in chk["errors"]), chk["errors"])

    def test_stamp_resolves_symlinked_absolute_paths_and_rejects_traversal(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        charter = self.root / "docs/pdl/01-charter.md"
        charter.write_text(charter.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")

        with tempfile.TemporaryDirectory() as link_parent, tempfile.TemporaryDirectory() as ext_dir:
            link_root = Path(link_parent) / "sym-proj"
            link_root.symlink_to(self.root)
            target_abs = link_root / "docs" / "pdl" / "02-product-spec.md"
            ok = subprocess.run(
                [sys.executable, str(PDL_SCRIPT), "stamp", str(target_abs), "--root", str(link_root)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)

            ext_file = Path(ext_dir) / "outside.md"
            ext_file.write_text("# Outside\n\n- **Tier:** product\n", encoding="utf-8")
            rel_escape = os.path.relpath(ext_file, start=self.root.resolve() / "docs" / "pdl")
            traversal_abs = f"{link_root}/docs/pdl/{rel_escape}"
            bad = subprocess.run(
                [sys.executable, str(PDL_SCRIPT), "stamp", traversal_abs, "--root", str(link_root)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 1)
            self.assertIn("must be inside the project root", bad.stderr)

    def test_archive_owned_plan_does_not_trigger_owner_alert_in_git_check(self) -> None:
        git_env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"}
        subprocess.run(["git", "init", str(self.root)], check=True, capture_output=True, env=git_env)
        subprocess.run(["git", "-C", str(self.root), "config", "user.email", "test@example.com"], check=True, env=git_env)
        subprocess.run(["git", "-C", str(self.root), "config", "user.name", "Tester"], check=True, env=git_env)

        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        for rel in ("docs/pdl/01-charter.md", "docs/pdl/02-product-spec.md", "docs/pdl/03-roadmap.md"):
            p = self.root / rel
            p.write_text(p.read_text(encoding="utf-8").replace("- **Status:** draft", "- **Status:** approved"), encoding="utf-8")
        (self.root / "docs/pdl/features/owned-feat.md").write_text(
            "# Feature Spec: Owned\n\n- **Tier:** feature\n- **Milestone:** M1\n- **Status:** approved\n- **Aligned-With:** pending\n\n## Testing Strategy\n- `AC-01` -> **unit:** ok\n",
            encoding="utf-8",
        )
        pdir = self.root / "docs/pdl/plans/owned-feat"
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "INDEX.md").write_text(
            "# Plan: Owned\n\n- **Tier:** plan\n- **Feature-Spec:** ../../features/owned-feat.md\n- **Status:** approved\n- **Owner:** @alice\n- **Notify-On-Change:** warn\n- **Fast-Test-Command:** `pytest`\n- **Aligned-With:** pending\n\n## Inherited Alignment\n- Strict.\n\n## Steps\n- [x] 01 core — [step-01-core.md](step-01-core.md)\n",
            encoding="utf-8",
        )
        (pdir / "step-01-core.md").write_text(
            "# Step 01: Core\n\n- **Tier:** plan-step\n- **Needs:** none\n- **Aligned-With:** pending\n\n## Alignment Guardrail\n- Strict.\n\n## Verify\n`pytest` -> ok\n",
            encoding="utf-8",
        )
        self.assertEqual(
            self.run_cli(
                "stamp",
                "docs/pdl/02-product-spec.md",
                "docs/pdl/03-roadmap.md",
                "docs/pdl/features/owned-feat.md",
                "docs/pdl/plans/owned-feat/INDEX.md",
                "docs/pdl/plans/owned-feat/step-01-core.md",
            ).returncode,
            0,
        )
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True, env=git_env)
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "commit.gpgsign=false", "commit", "-m", "baseline"],
            check=True,
            capture_output=True,
            env=git_env,
        )

        arch = self.run_cli("archive", "owned-feat", "--date", "2026-12-27")
        self.assertEqual(arch.returncode, 0, arch.stderr)

        chk = subprocess.run(
            [sys.executable, str(PDL_SCRIPT), "check", "--root", str(self.root), "--strict", "--json"],
            text=True,
            capture_output=True,
            check=False,
            env=git_env,
        )
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)
        data = json.loads(chk.stdout)
        self.assertEqual(data["warnings"], [])

    def test_markdown_parser_ignores_headings_inside_fenced_code_blocks(self) -> None:
        sample = (
            "## Alpha\n"
            "Before\n"
            "```bash\n"
            "## fake h2\n"
            "### fake h3\n"
            "```\n"
            "```not-a-fence```\n"
            "~~~\n"
            "## another fake h2\n"
            "~~~\n"
            "After\n"
            "### Real Sub\n"
            "```md\n"
            "### fake inner h3\n"
            "```\n"
            "Sub tail\n"
            "## Beta\n"
            "End\n"
        )
        sections = pdl.parse_h2_sections(sample)
        self.assertEqual(set(sections.keys()), {"alpha", "beta"})
        self.assertIn("After", sections["alpha"])
        self.assertIn("## fake h2", sections["alpha"])
        self.assertIn("## another fake h2", sections["alpha"])

        subs = pdl.parse_h3_subsections(sections["alpha"])
        self.assertEqual(list(subs.keys()), ["Real Sub"])
        self.assertIn("Sub tail", subs["Real Sub"])

        # End-to-end drift test: editing a rule after a fenced `## comment` must trigger drift
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        charter = self.root / "docs/pdl/01-charter.md"
        charter_text = (
            charter.read_text(encoding="utf-8")
            .replace("- **Status:** draft", "- **Status:** approved")
            .replace(
                "## Testing Strategy\n",
                "## Testing Strategy\n```bash\n## comment\n```\n- **Real Rule:** keep X\n",
            )
        )
        charter.write_text(charter_text, encoding="utf-8")
        self.assertEqual(self.run_cli("stamp", "docs/pdl/02-product-spec.md").returncode, 0)
        self.assertEqual(self.run_cli("check", "--no-git").returncode, 0)

        charter.write_text(charter.read_text(encoding="utf-8").replace("keep X", "keep Y"), encoding="utf-8")
        chk = json.loads(self.run_cli("check", "--no-git", "--json").stdout)
        self.assertTrue(
            any("02-product-spec.md" in e and "DRIFT detected against 'charter'" in e for e in chk["errors"]),
            chk["errors"],
        )

    def test_decisions_reindex_respects_status_filter(self) -> None:
        self.assertEqual(self.run_cli("init", "--skip-agents").returncode, 0)
        dec_dir = self.root / "docs/pdl/decisions"
        (dec_dir / "DEC-001-first.md").write_text(
            "# DEC-001: First\n\n- **ID:** DEC-001\n- **Tier:** product\n- **Date:** 2026-12-27\n- **Status:** active\n- **Owner:** unassigned\n- **Tags:** core\n- **Overrides-Upper-Tier:** none\n",
            encoding="utf-8",
        )
        (dec_dir / "DEC-002-second.md").write_text(
            "# DEC-002: Second\n\n- **ID:** DEC-002\n- **Tier:** product\n- **Date:** 2026-12-27\n- **Status:** superseded\n- **Owner:** unassigned\n- **Tags:** core\n- **Overrides-Upper-Tier:** none\n",
            encoding="utf-8",
        )
        res = self.run_cli("decisions", "--reindex", "--status", "active")
        self.assertEqual(res.returncode, 0, res.stderr)
        idx_text = (dec_dir / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("DEC-001", idx_text)
        self.assertIn("DEC-002", idx_text)
        self.assertIn("DEC-001", res.stdout)
        self.assertNotIn("DEC-002", res.stdout)

    def test_install_script_copy_excludes_pycache_and_requires_option_values(self) -> None:
        install_sh = REPO_ROOT / "scripts" / "install.sh"
        with tempfile.TemporaryDirectory() as target_dir:
            res = subprocess.run(
                ["bash", str(install_sh), "--scope", "project", "--target", target_dir, "--agent", "codex", "--copy"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            installed = Path(target_dir) / ".agents" / "skills" / "pdl-time"
            self.assertTrue((installed / "SKILL.md").exists())
            self.assertEqual(list(installed.rglob("__pycache__")), [])
            self.assertEqual(list(installed.rglob("*.pyc")), [])

        missing = subprocess.run(
            ["bash", str(install_sh), "--scope"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("requires a value", missing.stderr)


if __name__ == "__main__":
    unittest.main()

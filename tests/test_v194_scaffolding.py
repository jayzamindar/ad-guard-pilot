"""Unit tests for v1.9.4 governance modules, Tier-1 line budgets, and scaffold templates."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_tier1_line_budgets_and_routing() -> None:
    """Tier-1 kernel files stay within line budgets and route new v1.9.4 modules."""
    gemini_lines = (REPO_ROOT / "GEMINI.md").read_text(encoding="utf-8").splitlines()
    blueprint_lines = (REPO_ROOT / "Enterprise_Blueprint.md").read_text(encoding="utf-8").splitlines()
    pmap_lines = (REPO_ROOT / "PROJECT_MAP.md").read_text(encoding="utf-8").splitlines()

    assert len(gemini_lines) <= 240
    assert len(blueprint_lines) <= 260
    assert len(pmap_lines) < 60

    gemini_text = "\n".join(gemini_lines)
    pmap_text = "\n".join(pmap_lines)
    for mod in ("governance/modules/gcp_adk_and_connectors.md", "governance/modules/terraform_gitops.md"):
        assert (REPO_ROOT / mod).exists()
        assert mod in gemini_text
        assert mod in pmap_text


def test_v194_scaffold_templates_exist_and_valid() -> None:
    """Verify ADRs, Deviation Log, baseline_metrics.json, Terraform workflows, and Vertex config."""
    assert (REPO_ROOT / "docs" / "adr" / "ADR-0001-architecture-baseline.md").exists()
    assert (REPO_ROOT / "docs" / "DEVIATION_LOG.md").exists()
    assert (REPO_ROOT / "deploy" / "vertex-agent-engine.yaml").exists()

    for wf in ("terraform-plan.yml", "terraform-apply.yml", "terraform-drift.yml"):
        wf_path = REPO_ROOT / ".github" / "workflows" / wf
        assert wf_path.exists()
        wf_text = wf_path.read_text(encoding="utf-8")
        assert "3d3c42e5aac5ba805825da76410c181273ba90b1" in wf_text

    baseline = json.loads((REPO_ROOT / "evals" / "baseline_metrics.json").read_text(encoding="utf-8"))
    assert baseline["min_repeated_trials"] >= 3
    assert baseline["retrieval_thresholds"]["max_acl_leakage_rate"] == 0.0


def test_init_project_vertex_agent_engine_scaffolding(tmp_path: Path) -> None:
    """init_project.py scaffolds v1.9.4 artifacts with --deploy-target vertex-agent-engine."""
    target = tmp_path / "vertex-pilot"
    res = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "init_project.py"),
            "--project-id",
            "vertex-pilot",
            "--target-dir",
            str(target),
            "--deploy-target",
            "vertex-agent-engine",
            "--scaffold-dirs",
            "--domain-brief",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert (target / "docs" / "adr" / "ADR-0001-architecture-baseline.md").exists()
    assert (target / "docs" / "DEVIATION_LOG.md").exists()
    assert (target / "evals" / "baseline_metrics.json").exists()
    assert (target / "deploy" / "vertex-agent-engine.yaml").exists()
    assert (target / ".github" / "workflows" / "terraform-plan.yml").exists()

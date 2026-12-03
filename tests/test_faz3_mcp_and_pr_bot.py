"""Faz 3 tests: Live MCP bridge adapters, script security guards, PR comment bot, and SHA pinning."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from architect_master.ci import PR_COMMENT_MARKER, render_pr_comment
from architect_master.cli import main
from architect_master.engines import ChiefArchitectEngine
from architect_master.mcp_bridge import (
    MCPDispatchPlan,
    MCPTarget,
    build_mcp_dispatch_plan,
    verify_blender_script_safety,
    verify_maxscript_safety,
)
from architect_master.validation import SecurityError

if TYPE_CHECKING:
    from architect_master.models import ProjectInput

_SHA_PIN_RE = re.compile(r"uses:\s+[\w.-]+/[\w.-]+@[0-9a-f]{40}\b")
_USES_RE = re.compile(r"uses:\s+\S+")


@pytest.mark.unit
def test_mcp_script_security_guards_block_dangerous_primitives() -> None:
    verify_maxscript_safety('local cam = CoronaCam name:"SafeCam"\n')
    with pytest.raises(SecurityError, match="Unsafe MaxScript"):
        verify_maxscript_safety('dosCommand "calc.exe"')

    verify_blender_script_safety("import bpy\nscene = bpy.context.scene\n")
    with pytest.raises(SecurityError, match="Forbidden module"):
        verify_blender_script_safety("import subprocess\nsubprocess.run(['ls'])\n")
    with pytest.raises(SecurityError, match="Forbidden module"):
        verify_blender_script_safety("from shutil import rmtree\n")
    with pytest.raises(SecurityError, match="Forbidden call"):
        verify_blender_script_safety("eval('1+1')\n")
    with pytest.raises(SecurityError, match="Forbidden method"):
        verify_blender_script_safety("import os\nos.system('whoami')\n")
    with pytest.raises(ValueError, match="AST verification"):
        verify_blender_script_safety("def broken(:\n")


@pytest.mark.integration
def test_mcp_dispatch_plan_all_targets_and_cli(
    sample_project: ProjectInput,
    kb_dir: Path,
    tmp_path: Path,
) -> None:
    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(sample_project)

    plan_all = build_mcp_dispatch_plan(report, target=MCPTarget.ALL)
    assert len(plan_all.calls) == 7
    servers = {call.server for call in plan_all.calls}
    assert servers == {"3dsmax-mcp", "blender", "arch-render-studio_arch-render"}
    assert all(len(call.sha256_payload) == 64 for call in plan_all.calls)

    plan_blender = build_mcp_dispatch_plan(report, target=MCPTarget.BLENDER)
    assert [c.tool for c in plan_blender.calls] == [
        "get_scene_info",
        "execute_blender_code",
        "look",
    ]

    audit_path = tmp_path / "audit.json"
    audit_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    plan_out = tmp_path / "mcp_plan.json"
    assert (
        main(
            [
                "mcp-plan",
                str(audit_path),
                "--target",
                "all",
                "--output",
                str(plan_out),
            ]
        )
        == 0
    )
    reloaded = MCPDispatchPlan.model_validate_json(plan_out.read_text(encoding="utf-8"))
    assert reloaded.project_id == sample_project.project_id
    assert len(reloaded.calls) == 7


@pytest.mark.ci_tools
def test_pr_comment_renderer_and_cli_roundtrip(
    sample_project: ProjectInput,
    kb_dir: Path,
    tmp_path: Path,
) -> None:
    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(sample_project)
    verdict = {
        "passed": True,
        "checks": [
            {
                "check_id": "QG-COV-LINE",
                "label": "Line Coverage",
                "passed": True,
                "observed": "94.20%",
                "threshold": ">= 85.00%",
            },
            {
                "check_id": "QG-COV-BRANCH",
                "label": "Branch Coverage",
                "passed": True,
                "observed": "84.10%",
                "threshold": ">= 75.00%",
            },
            {
                "check_id": "QG-TEST-COUNT",
                "label": "Tests",
                "passed": True,
                "observed": "43",
                "threshold": ">= 20",
            },
            {
                "check_id": "QG-TEST-FAIL",
                "label": "Failures",
                "passed": True,
                "observed": "0",
                "threshold": "<= 0",
            },
            {
                "check_id": "QG-TEST-ERR",
                "label": "Errors",
                "passed": True,
                "observed": "0",
                "threshold": "<= 0",
            },
        ],
    }

    md = render_pr_comment(verdict, report, base_line_coverage_pct=92.0)
    assert md.startswith(PR_COMMENT_MARKER)
    assert "+2.20%" in md
    assert report.project_name in md
    assert "PASS" in md

    verdict_path = tmp_path / "verdict.json"
    verdict_path.write_text(json.dumps(verdict), encoding="utf-8")
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(report.model_dump_json(), encoding="utf-8")
    out_md = tmp_path / "pr_comment.md"
    assert (
        main(
            [
                "pr-comment",
                "--verdict",
                str(verdict_path),
                "--audit-report",
                str(audit_path),
                "--base-coverage",
                "92.0",
                "--output",
                str(out_md),
            ]
        )
        == 0
    )
    assert PR_COMMENT_MARKER in out_md.read_text(encoding="utf-8")


@pytest.mark.ci_tools
def test_all_github_actions_uses_are_pinned_to_commit_sha() -> None:
    workflows_dir = Path(__file__).resolve().parent.parent / ".github" / "workflows"
    workflow_files = sorted(workflows_dir.glob("*.yml"))
    assert len(workflow_files) == 3

    for wf in workflow_files:
        text = wf.read_text(encoding="utf-8")
        all_uses = _USES_RE.findall(text)
        assert all_uses, f"No actions found in {wf.name}"
        for line in all_uses:
            assert _SHA_PIN_RE.search(line), f"Unpinned GitHub Action in {wf.name}: {line}"

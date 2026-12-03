"""End-to-end CLI tests covering all Architect-Master subcommands."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from architect_master.cli import main
from architect_master.models import CoronaPhysicalMaterial

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.integration
def test_cli_full_workflow(kb_dir: Path, tmp_path: Path) -> None:
    schemas_out = tmp_path / "schemas"
    assert main(["generate-schemas", "--out-dir", str(schemas_out)]) == 0
    assert main(["generate-schemas", "--out-dir", str(schemas_out), "--check"]) == 0
    assert main(["validate-kb", "--kb-dir", str(kb_dir), "--schemas-dir", str(schemas_out)]) == 0

    # Convert material JSON roundtrip via CLI
    mat_in = tmp_path / "mat_corona.json"
    mat_cyc = tmp_path / "mat_cycles.json"
    mat_back = tmp_path / "mat_back.json"
    mat_in.write_text(
        CoronaPhysicalMaterial(name="CLI_Stone", roughness=0.45).model_dump_json(),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "convert-material",
                "--from",
                "corona",
                "--input",
                str(mat_in),
                "--output",
                str(mat_cyc),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "convert-material",
                "--from",
                "cycles",
                "--input",
                str(mat_cyc),
                "--output",
                str(mat_back),
            ]
        )
        == 0
    )
    assert json.loads(mat_back.read_text(encoding="utf-8"))["roughness"] == pytest.approx(0.45)

    # Analyze example project via CLI
    example_yaml = kb_dir.parent / "examples" / "oval_avlu_evi_project.yaml"
    audit_out = tmp_path / "audit_out"
    assert (
        main(
            [
                "analyze",
                str(example_yaml),
                "--kb-dir",
                str(kb_dir),
                "--schemas-dir",
                str(schemas_out),
                "--out-dir",
                str(audit_out),
            ]
        )
        == 0
    )
    audit_json = audit_out / "oval_avlu_evi_v1_audit_report.json"
    assert audit_json.exists()

    # Merge coverage + merge junit + run quality-gate via CLI
    cov1 = tmp_path / "c1.xml"
    cov1.write_text(
        '<coverage lines-valid="2" lines-covered="2" line-rate="1.0" '
        'branches-valid="2" branches-covered="2" branch-rate="1.0">'
        "<sources><source>src</source></sources>"
        '<packages><package name="p"><classes><class name="a.py" filename="a.py">'
        '<lines><line number="1" hits="1"/><line number="2" hits="1" branch="true" '
        'condition-coverage="100% (2/2)"/></lines></class></classes></package></packages></coverage>',
        encoding="utf-8",
    )
    merged_cov = tmp_path / "merged_cov.xml"
    assert main(["merge-coverage", str(cov1), "--output", str(merged_cov)]) == 0

    j1 = tmp_path / "j1.xml"
    j1.write_text(
        '<testsuite name="t" tests="25" failures="0" errors="0" skipped="0" time="0.5"/>',
        encoding="utf-8",
    )
    merged_j = tmp_path / "merged_j.xml"
    assert main(["merge-junit", str(j1), "--output", str(merged_j)]) == 0

    summary_md = tmp_path / "summary.md"
    verdict_json = tmp_path / "verdict.json"
    assert (
        main(
            [
                "quality-gate",
                "--policy",
                str(kb_dir / "quality_gate_policy.yaml"),
                "--coverage",
                str(merged_cov),
                "--junit",
                str(merged_j),
                "--kb-dir",
                str(kb_dir),
                "--schemas-dir",
                str(schemas_out),
                "--audit-report",
                str(audit_json),
                "--summary-md",
                str(summary_md),
                "--report-json",
                str(verdict_json),
            ]
        )
        == 0
    )
    assert "PASS" in summary_md.read_text(encoding="utf-8")
    assert json.loads(verdict_json.read_text(encoding="utf-8"))["passed"] is True

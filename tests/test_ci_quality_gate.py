"""Tests for CI/CD & Architectural Quality Gate evaluator."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from architect_master.ci import evaluate_quality_gate
from architect_master.engines import ChiefArchitectEngine
from architect_master.models import ProjectInput, QualityGatePolicy

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.ci_tools
def test_quality_gate_passes_when_all_thresholds_met(
    sample_project: ProjectInput,
    kb_dir: Path,
    tmp_path: Path,
) -> None:
    cov = tmp_path / "cov.xml"
    cov.write_text(
        '<coverage lines-valid="100" lines-covered="92" line-rate="0.92" '
        'branches-valid="40" branches-covered="34" branch-rate="0.85"/>',
        encoding="utf-8",
    )
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuites><testsuite name="all" tests="25" failures="0" errors="0" skipped="0" time="1.2"/></testsuites>',
        encoding="utf-8",
    )

    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(sample_project)
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(report.model_dump_json(), encoding="utf-8")

    policy = QualityGatePolicy(
        schema_version="1.0.0",
        min_line_coverage_pct=85.0,
        min_branch_coverage_pct=75.0,
        min_total_tests=20,
    )
    result = evaluate_quality_gate(
        policy=policy,
        coverage_xml=cov,
        junit_xml=junit,
        kb_dir=kb_dir,
        audit_report_json=audit_path,
    )
    assert result.passed is True
    assert "PASS" in result.to_markdown_summary()
    assert '"passed": true' in result.to_json()


@pytest.mark.ci_tools
def test_quality_gate_fails_on_low_coverage_and_test_failures(tmp_path: Path) -> None:
    cov = tmp_path / "cov_low.xml"
    cov.write_text(
        '<coverage lines-valid="100" lines-covered="50" line-rate="0.50" '
        'branches-valid="20" branches-covered="8" branch-rate="0.40"/>',
        encoding="utf-8",
    )
    junit = tmp_path / "junit_fail.xml"
    junit.write_text(
        '<testsuite name="s" tests="5" failures="2" errors="1" skipped="1" time="0.2"/>',
        encoding="utf-8",
    )
    policy = QualityGatePolicy(schema_version="1.0.0", min_total_tests=10)
    result = evaluate_quality_gate(policy=policy, coverage_xml=cov, junit_xml=junit)
    assert result.passed is False
    failed_ids = {c.check_id for c in result.checks if not c.passed}
    assert {
        "QG-COV-LINE",
        "QG-COV-BRANCH",
        "QG-TEST-FAIL",
        "QG-TEST-ERR",
        "QG-TEST-COUNT",
        "QG-TEST-SKIP",
    }.issubset(failed_ids)

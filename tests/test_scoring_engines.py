"""Unit tests for Architecture, Interior, and Composite scoring engines."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from architect_master.models import (
    Discipline,
    Finding,
    ProjectInput,
    ScoringWeightsKB,
    Severity,
)
from architect_master.scoring import (
    evaluate_architecture_score,
    evaluate_composite_score,
    evaluate_interior_score,
)
from architect_master.validation import load_and_validate_yaml

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.unit
def test_architecture_and_interior_scores_high_for_compliant_project(
    sample_project: ProjectInput,
    kb_dir: Path,
) -> None:
    weights_kb = load_and_validate_yaml(kb_dir / "scoring_weights.yaml", ScoringWeightsKB)
    arch = evaluate_architecture_score(sample_project, [], weights_kb=weights_kb)
    interior = evaluate_interior_score(sample_project, [], weights_kb=weights_kb)

    assert arch.final_score >= 88.0
    assert interior.final_score >= 88.0
    assert arch.penalty_points == 0.0
    assert len(arch.criteria) == 7
    assert len(interior.criteria) == 7


@pytest.mark.unit
def test_scores_drop_and_block_on_flawed_project_with_critical_findings(
    flawed_project: ProjectInput,
    kb_dir: Path,
) -> None:
    weights_kb = load_and_validate_yaml(kb_dir / "scoring_weights.yaml", ScoringWeightsKB)
    findings = [
        Finding(
            rule_id="ARC-005",
            discipline=Discipline.TECHNICAL,
            severity=Severity.CRITICAL,
            title="Egress exceeded",
            description="Travel distance exceeds limit.",
            recommendation="Add protected exit stair.",
        ),
        Finding(
            rule_id="INT-002",
            discipline=Discipline.INTERIOR,
            severity=Severity.HIGH,
            title="Clearance too narrow",
            description="Circulation below 90 cm.",
            recommendation="Widen passage to 110 cm.",
        ),
    ]
    composite = evaluate_composite_score(flawed_project, findings, [], weights_kb=weights_kb)
    assert composite.readiness_status == "blocked"
    assert composite.architecture_score.final_score < 65.0
    assert composite.interior_score.final_score < 65.0
    assert composite.architecture_score.critical_findings_count == 1

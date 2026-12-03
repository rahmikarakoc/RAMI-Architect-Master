"""Unit tests for models, JSON Schema generation, YAML validator, security, and domain checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from architect_master.models import (
    Discipline,
    ProjectInput,
    RuleDefinition,
    ScoringWeightsKB,
    Severity,
)
from architect_master.validation import (
    SecurityError,
    escape_html_text,
    escape_maxscript_string,
    generate_all_schemas,
    load_yaml_safely,
    parse_xml_safely,
    resolve_safe_path,
    validate_knowledge_base,
    validate_project_domain,
    verify_schemas_in_sync,
)


@pytest.mark.unit
def test_net_area_cannot_exceed_gross_area(sample_project: ProjectInput) -> None:
    data = sample_project.model_dump()
    data["net_area_sqm"] = data["gross_area_sqm"] + 10.0
    with pytest.raises(ValidationError, match="net_area_sqm"):
        ProjectInput.model_validate(data)


@pytest.mark.unit
def test_scoring_weights_must_sum_to_one() -> None:
    with pytest.raises(ValidationError, match=r"must sum to 1\.0"):
        ScoringWeightsKB(
            schema_version="1.0.0",
            architecture_weights={"a": 0.6, "b": 0.6},
            interior_weights={"a": 1.0},
            composite_weights={"a": 1.0},
            severity_penalties={Severity.CRITICAL: 10.0},
        )


@pytest.mark.unit
def test_rule_between_operator_validation() -> None:
    with pytest.raises(ValidationError, match="threshold_max"):
        RuleDefinition(
            rule_id="TST-001",
            discipline=Discipline.TECHNICAL,
            title="Range check",
            severity=Severity.LOW,
            metric="wwr",
            operator="between",
            threshold=0.5,
            threshold_max=0.3,
            description="Invalid inverted range.",
            recommendation="Fix threshold bounds.",
        )


@pytest.mark.unit
def test_schema_generation_and_sync_check(tmp_path: Path) -> None:
    written = generate_all_schemas(tmp_path)
    assert len(written) == 9
    assert verify_schemas_in_sync(tmp_path) == []

    # Introduce drift and verify detection
    first = next(iter(written.values()))
    first.write_text('{"drifted": true}\n', encoding="utf-8")
    drift_errors = verify_schemas_in_sync(tmp_path)
    assert len(drift_errors) == 1
    assert "drift" in drift_errors[0].lower()


@pytest.mark.unit
def test_knowledge_base_validation_passes_on_repo_kb(kb_dir: Path, tmp_path: Path) -> None:
    generate_all_schemas(tmp_path)
    result = validate_knowledge_base(kb_dir, schemas_dir=tmp_path)
    assert result.valid is True, f"KB errors: {result.errors}"
    assert len(result.checked_files) == 8


@pytest.mark.unit
def test_knowledge_base_detects_missing_and_duplicate_rules(tmp_path: Path) -> None:
    dup_yaml = tmp_path / "architecture_rules.yaml"
    dup_yaml.write_text(
        """
schema_version: "1.0.0"
domain: "test"
description: "Duplicate ID test ruleset"
rules:
  - rule_id: "DUP-001"
    discipline: "technical"
    title: "Rule One"
    severity: "high"
    metric: "wall_u_value"
    operator: "<="
    threshold: 0.4
    description: "First duplicate rule"
    recommendation: "Fix wall U value"
  - rule_id: "DUP-001"
    discipline: "technical"
    title: "Rule Two"
    severity: "low"
    metric: "roof_u_value"
    operator: "<="
    threshold: 0.3
    description: "Second duplicate rule"
    recommendation: "Fix roof U value"
""",
        encoding="utf-8",
    )
    res = validate_knowledge_base(tmp_path)
    assert res.valid is False
    assert any("Duplicate rule_id 'DUP-001'" in e for e in res.errors)
    assert any("missing" in e.lower() for e in res.errors)


@pytest.mark.unit
def test_security_guards_xxe_traversal_and_escaping(tmp_path: Path) -> None:
    with pytest.raises(SecurityError, match="DOCTYPE/ENTITY"):
        parse_xml_safely(b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><a/>')

    with pytest.raises(SecurityError, match="Path traversal"):
        resolve_safe_path(Path("../outside.txt"), tmp_path)

    inside = tmp_path / "safe.yaml"
    inside.write_text("key: value\n", encoding="utf-8")
    assert resolve_safe_path(Path("safe.yaml"), tmp_path) == inside.resolve()
    assert load_yaml_safely(inside) == {"key": "value"}

    assert '"' not in escape_maxscript_string('Evil"; dosCommand "calc"')
    assert "<script>" not in escape_html_text("<script>alert(1)</script>")


@pytest.mark.unit
def test_domain_validator_flags_flawed_project(
    sample_project: ProjectInput,
    flawed_project: ProjectInput,
) -> None:
    assert validate_project_domain(sample_project) == []
    findings = validate_project_domain(flawed_project)
    rule_ids = {f.rule_id for f in findings}
    assert {"DOM-001", "DOM-002", "DOM-003", "DOM-004"}.issubset(rule_ids)


@pytest.mark.unit
def test_domain_validator_allows_double_height_atrium(
    sample_project: ProjectInput,
) -> None:
    atrium_room = sample_project.rooms[0].model_copy(
        update={"ceiling_height_m": 6.4, "is_double_height": True}
    )
    proj = sample_project.model_copy(update={"rooms": [atrium_room, sample_project.rooms[1]]})
    assert validate_project_domain(proj) == []

"""Integration tests for all 8 directors and ChiefArchitectEngine end-to-end."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from architect_master.engines import ChiefArchitectEngine
from architect_master.models import Discipline, MasterAuditReport, ProjectInput

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.integration
def test_chief_architect_engine_full_pipeline_and_deliverables(
    sample_project: ProjectInput,
    kb_dir: Path,
    tmp_path: Path,
) -> None:
    ifc_file = tmp_path / "model.ifc"
    ifc_file.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
        "#1=IFCBUILDINGSTOREY('1',$,'GF',$,$,$,$,$,$,0.0);\n"
        "#2=IFCSPACE('2',$,'Living',$,$,$,$,$,$,$,$);\n"
        "ENDSEC;\nEND-ISO-10303-21;\n",
        encoding="utf-8",
    )
    proj = sample_project.model_copy(update={"asset_paths": ["model.ifc"]})

    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(proj, asset_base_dir=tmp_path)

    assert len(report.ingested_assets) == 1
    assert report.ingested_assets[0].valid is True
    assert set(report.director_reports.keys()) == set(Discipline)
    assert report.composite_score.readiness_status == "production_ready"
    assert len(report.shot_plan) >= 4
    assert "CoronaPhysicalMtl" in report.corona_strategy.generated_script
    assert "Principled BSDF" in report.cycles_strategy.generated_script
    assert "<!DOCTYPE html>" in report.presentation.html_board

    out_dir = tmp_path / "deliverables"
    written = engine.write_deliverables(report, out_dir)
    assert set(written.keys()) == {
        "audit_json",
        "markdown_report",
        "html_board",
        "corona_script",
        "cycles_script",
    }
    for path in written.values():
        assert path.exists()
        assert path.stat().st_size > 50

    reloaded = MasterAuditReport.model_validate_json(
        written["audit_json"].read_text(encoding="utf-8")
    )
    assert reloaded.project_id == sample_project.project_id


@pytest.mark.integration
def test_chief_architect_engine_flags_flawed_project_across_directors(
    flawed_project: ProjectInput,
    kb_dir: Path,
) -> None:
    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(flawed_project)

    assert report.composite_score.readiness_status == "blocked"
    assert len(report.director_reports[Discipline.INTERIOR].findings) >= 4
    assert len(report.director_reports[Discipline.TECHNICAL].findings) >= 5
    assert len(report.director_reports[Discipline.CONSTRUCTION].findings) >= 4
    assert len(report.prioritized_roadmap) >= 5

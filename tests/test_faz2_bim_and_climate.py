"""Faz 2 tests: Deep BIM/CAD/PDF extraction, TS 825 climate zones, and typology weights."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from architect_master.cli import main
from architect_master.engines import ChiefArchitectEngine
from architect_master.ingestion import (
    build_project_from_assets,
    classify_iso_sheet_format,
    detect_available_bim_backends,
    extract_dxf_metrics,
    extract_ifc_metrics,
    extract_pdf_metrics,
    polygon_area_shoelace,
)
from architect_master.models import (
    BuildingTypology,
    ClimateZonesKB,
    ProjectInput,
    ScoringWeightsKB,
    TypologyWeightOverride,
)
from architect_master.scoring import evaluate_architecture_score, evaluate_interior_score
from architect_master.validation import load_and_validate_yaml

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.unit
def test_polygon_area_shoelace_and_iso_sheet_classification() -> None:
    rect = [(0.0, 0.0), (10.0, 0.0), (10.0, 6.5), (0.0, 6.5)]
    assert polygon_area_shoelace(rect) == pytest.approx(65.0)
    assert polygon_area_shoelace([(0.0, 0.0), (1.0, 1.0)]) == 0.0

    assert classify_iso_sheet_format(841.0, 594.0) == "A1"
    assert classify_iso_sheet_format(420.0, 297.0) == "A3"
    assert classify_iso_sheet_format(0.0, 0.0) == "UNKNOWN"
    assert classify_iso_sheet_format(900.0, 700.0).startswith("CUSTOM")
    backends = detect_available_bim_backends()
    assert set(backends.keys()) == {"ifcopenshell", "ezdxf", "fitz", "pypdf"}


@pytest.mark.unit
def test_extract_ifc_dxf_pdf_deep_metrics(tmp_path: Path) -> None:
    ifc_path = tmp_path / "tower.ifc"
    ifc_path.write_text(
        """ISO-10303-21;
HEADER;
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('1',$,'Golgenin Bahcesi',$,$,$,$,$,$);
#2=IFCBUILDINGSTOREY('2',$,'Zemin Kat',$,$,$,$,$,$,0.0);
#3=IFCBUILDINGSTOREY('3',$,'1. Kat',$,$,$,$,$,$,3.6);
#4=IFCSPACE('4',$,'S1','Ana Sergi Salonu',$,$,$,$,$,$,$);
#5=IFCSPACE('5',$,'S2','Kutuphane',$,$,$,$,$,$,$);
#6=IFCQUANTITYAREA('NetFloorArea',$,$,115.5,$);
#7=IFCQUANTITYAREA('NetFloorArea',$,$,64.0,$);
#8=IFCQUANTITYLENGTH('Height',$,$,3.3,$);
#9=IFCQUANTITYLENGTH('Height',$,$,3.1,$);
#10=IFCWALL('10',$,'W1',$,$,$,$,$);
#11=IFCWALL('11',$,'W2',$,$,$,$,$);
#12=IFCWALL('12',$,'W3',$,$,$,$,$);
#13=IFCWINDOW('13',$,'Win1',$,$,$,$,$);
#14=IFCWINDOW('14',$,'Win2',$,$,$,$,$);
#15=IFCDOOR('15',$,'D1',$,$,$,$,$);
ENDSEC;
END-ISO-10303-21;
""",
        encoding="utf-8",
    )
    bim = extract_ifc_metrics(ifc_path)
    assert bim.project_title == "Golgenin Bahcesi"
    assert len(bim.storey_names) == 2
    assert bim.estimated_floor_height_m == pytest.approx(3.6)
    assert len(bim.rooms) == 2
    assert bim.rooms[0].name == "Ana Sergi Salonu"
    assert bim.rooms[0].area_sqm == pytest.approx(115.5)
    assert bim.wall_count == 3
    assert bim.window_count == 2
    assert 0.12 <= bim.estimated_wwr <= 0.70

    # DXF with closed LWPOLYLINE room (8m x 5m = 40 m²) and discipline layers
    dxf_path = tmp_path / "plan.dxf"
    dxf_path.write_text(
        "\n".join(
            [
                "0",
                "SECTION",
                "2",
                "ENTITIES",
                "0",
                "LWPOLYLINE",
                "8",
                "A-ROOM",
                "70",
                "1",
                "10",
                "0.0",
                "20",
                "0.0",
                "10",
                "8.0",
                "20",
                "0.0",
                "10",
                "8.0",
                "20",
                "5.0",
                "10",
                "0.0",
                "20",
                "5.0",
                "0",
                "TEXT",
                "8",
                "I-FURN",
                "1",
                "Giris Holu",
                "0",
                "LINE",
                "8",
                "S-COLS",
                "10",
                "0.0",
                "20",
                "0.0",
                "11",
                "22.0",
                "21",
                "12.0",
                "0",
                "LINE",
                "8",
                "M-HVAC",
                "10",
                "1.0",
                "20",
                "1.0",
                "11",
                "5.0",
                "21",
                "5.0",
                "0",
                "ENDSEC",
                "0",
                "EOF",
            ]
        ),
        encoding="utf-8",
    )
    cad = extract_dxf_metrics(dxf_path)
    assert cad.closed_polygon_count == 1
    assert cad.footprint_width_m == pytest.approx(22.0)
    assert cad.footprint_length_m == pytest.approx(12.0)
    assert set(cad.detected_disciplines) == {"architecture", "interior", "structure", "mep"}
    assert len(cad.rooms) == 1
    assert cad.rooms[0].area_sqm == pytest.approx(40.0)
    assert cad.rooms[0].name == "Giris Holu"

    pdf_path = tmp_path / "sheet.pdf"
    pdf_path.write_bytes(
        b"%PDF-1.7\n1 0 obj\n<< /Type /Page /MediaBox [0 0 2383.94 1683.78] >>\n"
        b"(ZEMIN KAT PLAN 1/50 KESIT 1:100)\nendobj\n%%EOF\n"
    )
    pdf = extract_pdf_metrics(pdf_path)
    assert pdf.sheet_format == "A1"
    assert "1/50" in pdf.detected_scales
    assert "1/100" in pdf.detected_scales
    assert "PLAN" in pdf.extracted_keywords


@pytest.mark.unit
def test_ts825_climate_zones_differentiate_zone1_vs_zone4(
    sample_project: ProjectInput,
    kb_dir: Path,
) -> None:
    climate_kb = load_and_validate_yaml(kb_dir / "climate_zones.yaml", ClimateZonesKB)
    z1 = climate_kb.resolve_zone("mediterranean_warm")
    z4 = climate_kb.resolve_zone("ts825_bolge_4")
    assert z1 is not None
    assert z4 is not None
    assert z1.ts825_region == 1
    assert z4.ts825_region == 4
    assert z4.wall_u_max < z1.wall_u_max

    # Project with wall U = 0.45 passes TS 825 Zone 1 (<=0.66) but triggers CLIM-001 in Zone 4 (<=0.36)
    mid_u_zone1 = sample_project.model_copy(
        deep=True,
        update={
            "climate_zone": "ts825_bolge_1",
            "envelope": sample_project.envelope.model_copy(
                update={"wall_u_value": 0.45, "roof_u_value": 0.30, "glazing_u_value": 1.50}
            ),
        },
    )
    mid_u_zone4 = mid_u_zone1.model_copy(update={"climate_zone": "ts825_bolge_4"})

    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    rep1 = engine.run_audit(mid_u_zone1)
    rep4 = engine.run_audit(mid_u_zone4)

    clim_ids_1 = {
        f.rule_id
        for rep in rep1.director_reports.values()
        for f in rep.findings
        if f.rule_id.startswith("CLIM-")
    }
    clim_ids_4 = {
        f.rule_id
        for rep in rep4.director_reports.values()
        for f in rep.findings
        if f.rule_id.startswith("CLIM-")
    }
    assert clim_ids_1 == set()
    assert {"CLIM-001", "CLIM-002", "CLIM-003"}.issubset(clim_ids_4)
    for rep in rep4.director_reports.values():
        for finding in rep.findings:
            assert "TS 825 TS 825" not in finding.title


@pytest.mark.unit
def test_typology_weight_overrides_apply_and_validate(
    sample_project: ProjectInput,
    kb_dir: Path,
) -> None:
    weights_kb = load_and_validate_yaml(kb_dir / "scoring_weights.yaml", ScoringWeightsKB)
    villa_arch = evaluate_architecture_score(sample_project, [], weights_kb=weights_kb)
    hosp_project = sample_project.model_copy(update={"typology": BuildingTypology.HOSPITALITY})
    hosp_arch = evaluate_architecture_score(hosp_project, [], weights_kb=weights_kb)
    hosp_int = evaluate_interior_score(hosp_project, [], weights_kb=weights_kb)

    villa_w = {c.criterion_id: c.weight for c in villa_arch.criteria}
    hosp_w = {c.criterion_id: c.weight for c in hosp_arch.criteria}
    assert villa_w["daylight_orientation"] == pytest.approx(0.20)
    assert hosp_w["life_safety_egress"] == pytest.approx(0.20)
    assert sum(c.weight for c in hosp_int.criteria) == pytest.approx(1.0)

    with pytest.raises(ValidationError, match=r"must sum to 1\.0"):
        TypologyWeightOverride(architecture_weights={"a": 0.5, "b": 0.2})


@pytest.mark.integration
def test_build_project_from_assets_and_cli_extract_project(
    kb_dir: Path,
    tmp_path: Path,
) -> None:
    ifc_path = tmp_path / "sample.ifc"
    ifc_path.write_text(
        "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
        "#1=IFCBUILDINGSTOREY('1',$,'GF',$,$,$,$,$,$,0.0);\n"
        "#2=IFCBUILDINGSTOREY('2',$,'L1',$,$,$,$,$,$,3.4);\n"
        "#3=IFCSPACE('3',$,'Living','Salon',$,$,$,$,$,$,$);\n"
        "#4=IFCQUANTITYAREA('NetFloorArea',$,$,75.0,$);\n"
        "ENDSEC;\nEND-ISO-10303-21;\n",
        encoding="utf-8",
    )

    project = build_project_from_assets(
        [ifc_path],
        project_id="extracted_01",
        name="BIM Extracted Villa",
        location="Ankara, Türkiye",
        climate_zone="ts825_bolge_3",
        base_dir=tmp_path,
    )
    assert project.floors == 2
    assert project.net_area_sqm == pytest.approx(75.0)

    out_yaml = tmp_path / "extracted.yaml"
    assert (
        main(
            [
                "extract-project",
                str(ifc_path),
                "--project-id",
                "cli_extracted_01",
                "--name",
                "CLI BIM Villa",
                "--climate-zone",
                "ts825_bolge_3",
                "--typology",
                "cultural",
                "--output",
                str(out_yaml),
            ]
        )
        == 0
    )
    assert out_yaml.exists()

    # Audit the extracted YAML directly via ChiefArchitectEngine
    reloaded = load_and_validate_yaml(out_yaml, ProjectInput)
    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    report = engine.run_audit(reloaded, asset_base_dir=out_yaml.parent)
    comp = report.composite_score
    # IFC gives storeys, floor height, WWR and room areas; structure, envelope U-values,
    # MEP, safety etc. are assumptions and must lower confidence and readiness.
    assert "floors" not in reloaded.estimated_fields
    assert "rooms.area_sqm" not in reloaded.estimated_fields
    assert "structure" in reloaded.estimated_fields
    assert 0.0 < comp.data_confidence < 1.0
    assert comp.readiness_status != "production_ready"
    assert comp.estimated_fields == reloaded.estimated_fields


def _write_min_png(path: Path, width: int = 64, height: int = 32) -> None:
    import struct
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(tag + data))
        return struct.pack(">I", len(data)) + tag + data + crc

    raw = b"".join(b"\x00" + b"\x80\x80\x80" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.mark.integration
def test_extract_project_paths_are_relative_to_output_yaml(
    kb_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_dir = tmp_path / "proje"
    (project_dir / "refs").mkdir(parents=True)
    _write_min_png(project_dir / "refs" / "ref.png")
    monkeypatch.chdir(tmp_path)  # shell cwd differs from the YAML folder

    out_yaml = project_dir / "project.yaml"
    args = ["extract-project", "proje/refs/ref.png", "--project-id", "rel_01", "--name", "Rel"]
    assert main([*args, "--output", str(out_yaml)]) == 0
    reloaded = load_and_validate_yaml(out_yaml, ProjectInput)
    assert reloaded.asset_paths == ["refs/ref.png"]
    # An image is not analysed yet, so nothing in the project counts as measured.
    from architect_master.models import TRACKED_INPUT_FIELDS

    assert reloaded.estimated_fields == list(TRACKED_INPUT_FIELDS)

    out_dir = tmp_path / "out"
    assert main(["analyze", str(out_yaml), "--out-dir", str(out_dir), "--kb-dir", str(kb_dir)]) == 0

    # An output folder that cannot reach the asset is rejected up front.
    elsewhere = tmp_path / "baska" / "project.yaml"
    assert main([*args, "--output", str(elsewhere)]) == 2
    assert not elsewhere.exists()


@pytest.mark.unit
def test_data_confidence_scales_score_and_caps_readiness(
    sample_project: ProjectInput,
    kb_dir: Path,
) -> None:
    from architect_master.models import TRACKED_INPUT_FIELDS

    engine = ChiefArchitectEngine(kb_dir=kb_dir)
    full = engine.run_audit(sample_project).composite_score
    assert full.data_confidence == 1.0
    assert full.estimated_fields == []

    assumed = sample_project.model_copy(update={"estimated_fields": list(TRACKED_INPUT_FIELDS)})
    blind = engine.run_audit(assumed).composite_score
    assert blind.data_confidence == 0.0
    assert blind.overall_score == pytest.approx(full.overall_score / 2, abs=0.05)
    assert blind.readiness_status in {"revision_required", "blocked"}

    one_guess = sample_project.model_copy(update={"estimated_fields": ["mep"]})
    near = engine.run_audit(one_guess).composite_score
    assert near.readiness_status != "production_ready"

    with pytest.raises(ValidationError, match="Unknown estimated_fields"):
        ProjectInput.model_validate(
            {**sample_project.model_dump(), "estimated_fields": ["not_a_field"]}
        )

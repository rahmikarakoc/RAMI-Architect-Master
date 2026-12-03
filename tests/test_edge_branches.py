"""Targeted branch-coverage tests for edge cases across parsers, converters, rules, and CLI."""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING

import pytest

from architect_master.ci import evaluate_quality_gate
from architect_master.cli import main
from architect_master.converters import convert_camera, convert_light, convert_tone_mapping
from architect_master.directors.base import check_rule_passes
from architect_master.ingestion import ingest_asset
from architect_master.models import (
    CameraSpec,
    Discipline,
    LightSpec,
    QualityGatePolicy,
    RenderEngine,
    RuleDefinition,
    ScoreGrade,
    Severity,
    ToneMappingSpec,
)
from architect_master.validation import load_yaml_safely, parse_xml_safely, verify_schemas_in_sync

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.unit
def test_score_grade_thresholds_all_tiers() -> None:
    assert ScoreGrade.from_score(96.0) == ScoreGrade.A_PLUS
    assert ScoreGrade.from_score(90.0) == ScoreGrade.A
    assert ScoreGrade.from_score(82.0) == ScoreGrade.B_PLUS
    assert ScoreGrade.from_score(72.0) == ScoreGrade.B
    assert ScoreGrade.from_score(62.0) == ScoreGrade.C
    assert ScoreGrade.from_score(52.0) == ScoreGrade.D
    assert ScoreGrade.from_score(40.0) == ScoreGrade.F


@pytest.mark.unit
def test_rule_operator_branches() -> None:
    def _mk(op: str, thr: float | bool | str, thr_max: float | None = None) -> RuleDefinition:
        return RuleDefinition(
            rule_id="TST-100",
            discipline=Discipline.TECHNICAL,
            title="Op check",
            severity=Severity.LOW,
            metric="metric_val",
            operator=op,
            threshold=thr,
            threshold_max=thr_max,
            description="Operator test rule.",
            recommendation="Adjust value.",
        )

    assert check_rule_passes(_mk(">=", 10.0), 10.0) is True
    assert check_rule_passes(_mk("<=", 10.0), 11.0) is False
    assert check_rule_passes(_mk(">", 5.0), 6.0) is True
    assert check_rule_passes(_mk("<", 5.0), 4.0) is True
    assert check_rule_passes(_mk("==", 5.0), 5.0) is True
    assert check_rule_passes(_mk("!=", 5.0), 6.0) is True
    assert check_rule_passes(_mk("between", 1.0, 5.0), 3.0) is True
    assert check_rule_passes(_mk("==", True), True) is True
    assert check_rule_passes(_mk("!=", True), False) is True
    assert check_rule_passes(_mk(">=", True), True) is False
    assert check_rule_passes(_mk("==", "low"), "low") is True
    assert check_rule_passes(_mk("!=", "high"), "low") is True
    assert check_rule_passes(_mk(">=", "low"), "low") is False


@pytest.mark.unit
def test_parser_invalid_and_alternate_image_formats(tmp_path: Path) -> None:
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"NOTAPDF")
    assert ingest_asset(bad_pdf).valid is False

    bad_dxf = tmp_path / "bad.dxf"
    bad_dxf.write_text("garbage", encoding="utf-8")
    assert ingest_asset(bad_dxf).valid is False

    bad_dwg = tmp_path / "bad.dwg"
    bad_dwg.write_bytes(b"XXXXXX")
    assert ingest_asset(bad_dwg).valid is False

    bad_ifc = tmp_path / "bad.ifc"
    bad_ifc.write_text("not-step", encoding="utf-8")
    assert ingest_asset(bad_ifc).valid is False

    bmp_path = tmp_path / "lowres.bmp"
    bmp_header = b"BM" + b"\x00" * 16 + struct.pack("<ii", 640, 480) + b"\x00" * 10
    bmp_path.write_bytes(bmp_header)
    bmp = ingest_asset(bmp_path)
    assert bmp.valid is True
    assert bmp.metadata["format"] == "BMP"
    assert len(bmp.warnings) == 1

    jpg_path = tmp_path / "photo.jpg"
    jpg_bytes = b"\xff\xd8\xff\xc0" + struct.pack(">HBHH", 11, 8, 1080, 1920) + b"\x00" * 6
    jpg_path.write_bytes(jpg_bytes)
    jpg = ingest_asset(jpg_path)
    assert jpg.valid is True
    assert jpg.metadata["width_px"] == 1920

    webp_path = tmp_path / "render.webp"
    w_minus = (1600 - 1).to_bytes(3, "little")
    h_minus = (900 - 1).to_bytes(3, "little")
    webp_path.write_bytes(b"RIFF\x20\x00\x00\x00WEBPVP8X" + b"\x00" * 8 + w_minus + h_minus)
    webp = ingest_asset(webp_path)
    assert webp.valid is True
    assert webp.metadata["width_px"] == 1600

    bad_img = tmp_path / "broken.png"
    bad_img.write_bytes(b"broken")
    assert ingest_asset(bad_img).valid is False

    with pytest.raises(FileNotFoundError):
        ingest_asset(tmp_path / "missing.pdf")


@pytest.mark.unit
def test_converter_same_engine_and_all_light_units() -> None:
    hdri = LightSpec(
        name="Env",
        light_type="hdri",
        engine=RenderEngine.CORONA,
        intensity=1.0,
        unit="multiplier",
    )
    assert convert_light(hdri, RenderEngine.CORONA).intensity == 1.0
    assert convert_light(hdri, RenderEngine.CYCLES).unit == "multiplier"
    assert (
        convert_light(convert_light(hdri, RenderEngine.CYCLES), RenderEngine.CORONA).unit
        == "multiplier"
    )

    area_w = LightSpec(
        name="Panel",
        light_type="area",
        engine=RenderEngine.CORONA,
        intensity=10.0,
        unit="w_per_sqm",
        size_x_m=2.0,
        size_y_m=1.5,
    )
    assert convert_light(area_w, RenderEngine.CYCLES).intensity == pytest.approx(30.0)

    sun_cyc = LightSpec(
        name="Sun",
        light_type="sun",
        engine=RenderEngine.CYCLES,
        intensity=4.5,
        unit="w_per_sqm",
    )
    assert convert_light(sun_cyc, RenderEngine.CORONA).intensity == pytest.approx(1.0)

    cam = CameraSpec(name="C", engine=RenderEngine.CYCLES, ev_compensation=-2.0)
    assert convert_camera(cam, RenderEngine.CYCLES).engine == RenderEngine.CYCLES
    assert convert_camera(cam, RenderEngine.CORONA).engine == RenderEngine.CORONA

    tm = ToneMappingSpec(engine=RenderEngine.CYCLES, color_transform="AgX")
    assert convert_tone_mapping(tm, RenderEngine.CYCLES).color_transform == "AgX"


@pytest.mark.ci_tools
def test_quality_gate_no_inputs_and_cli_error_codes(tmp_path: Path) -> None:
    res = evaluate_quality_gate(policy=QualityGatePolicy(schema_version="1.0.0"))
    assert res.passed is False
    assert res.checks[0].check_id == "QG-INPUT"

    assert verify_schemas_in_sync(tmp_path)  # missing files reported
    assert main(["generate-schemas", "--out-dir", str(tmp_path), "--check"]) == 1
    assert main(["validate-kb", "--kb-dir", str(tmp_path)]) == 1
    assert main(["analyze", str(tmp_path / "nonexistent.yaml")]) == 2

    bad_yaml = tmp_path / "list.yaml"
    bad_yaml.write_text("- item1\n- item2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping/object"):
        load_yaml_safely(bad_yaml)

    with pytest.raises(ValueError, match="Malformed XML"):
        parse_xml_safely(b"<broken><xml>")

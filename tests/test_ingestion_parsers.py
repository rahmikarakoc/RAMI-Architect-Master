"""Unit tests for PDF, DXF, DWG, IFC, and Image ingestion parsers."""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING

import pytest

from architect_master.ingestion import ingest_asset
from architect_master.models import AssetKind

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.unit
def test_ingest_pdf_asset(tmp_path: Path) -> None:
    pdf_path = tmp_path / "plan.pdf"
    pdf_path.write_bytes(
        b"%PDF-1.7\n1 0 obj\n<< /Type /Page /MediaBox [0 0 2383.94 1683.78] >>\nendobj\n%%EOF\n"
    )
    asset = ingest_asset(pdf_path, base_dir=tmp_path)
    assert asset.valid is True
    assert asset.kind == AssetKind.PDF
    assert asset.metadata["page_count"] == 1
    sheet_w = asset.metadata["sheet_width_mm"]
    assert isinstance(sheet_w, float)
    assert sheet_w > 800.0


@pytest.mark.unit
def test_ingest_dxf_and_dwg_assets(tmp_path: Path) -> None:
    dxf_path = tmp_path / "floorplan.dxf"
    dxf_path.write_text(
        "\n".join(
            [
                "0",
                "SECTION",
                "2",
                "HEADER",
                "9",
                "$ACADVER",
                "1",
                "AC1027",
                "0",
                "ENDSEC",
                "0",
                "SECTION",
                "2",
                "ENTITIES",
                "0",
                "LINE",
                "8",
                "A-WALL",
                "0",
                "LWPOLYLINE",
                "8",
                "A-DOOR",
                "0",
                "ENDSEC",
                "0",
                "EOF",
            ]
        ),
        encoding="utf-8",
    )
    dxf = ingest_asset(dxf_path, base_dir=tmp_path)
    assert dxf.valid is True
    assert dxf.kind == AssetKind.DXF
    assert dxf.metadata["entity_count"] == 2
    assert dxf.metadata["layer_count"] == 2

    dwg_path = tmp_path / "site.dwg"
    dwg_path.write_bytes(b"AC1032\x00\x00\x00\x00binarypayload")
    dwg = ingest_asset(dwg_path, base_dir=tmp_path)
    assert dwg.valid is True
    assert dwg.kind == AssetKind.DWG
    assert dwg.metadata["dwg_version"] == "AutoCAD 2018+"


@pytest.mark.unit
def test_ingest_ifc_asset(tmp_path: Path) -> None:
    ifc_path = tmp_path / "villa.ifc"
    ifc_path.write_text(
        """ISO-10303-21;
HEADER;
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('1',$,'Oval Avlu',$,$,$,$,$,$);
#2=IFCBUILDINGSTOREY('2',$,'Zemin Kat',$,$,$,$,$,$,0.0);
#3=IFCSPACE('3',$,'Salon',$,$,$,$,$,$,$,$);
#4=IFCWALL('4',$,'Duvar-1',$,$,$,$,$);
#5=IFCWALLSTANDARDCASE('5',$,'Duvar-2',$,$,$,$,$);
#6=IFCWINDOW('6',$,'Pencere-1',$,$,$,$,$);
#7=IFCDOOR('7',$,'Kapi-1',$,$,$,$,$);
#8=IFCSLAB('8',$,'Doseme-1',$,$,$,$,$);
ENDSEC;
END-ISO-10303-21;
""",
        encoding="utf-8",
    )
    ifc = ingest_asset(ifc_path, base_dir=tmp_path)
    assert ifc.valid is True
    assert ifc.kind == AssetKind.IFC
    assert ifc.metadata["ifc_schema"] == "IFC4"
    assert ifc.metadata["walls"] == 2
    assert ifc.metadata["spaces"] == 1
    assert ifc.metadata["storeys"] == 1


@pytest.mark.unit
def test_ingest_png_image_and_invalid_extension(tmp_path: Path) -> None:
    png_path = tmp_path / "render_preview.png"
    ihdr = struct.pack(">II", 2560, 1440) + b"\x08\x02\x00\x00\x00"
    png_bytes = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"
    png_path.write_bytes(png_bytes)

    img = ingest_asset(png_path, base_dir=tmp_path)
    assert img.valid is True
    assert img.kind == AssetKind.IMAGE
    assert img.metadata["width_px"] == 2560
    assert img.metadata["height_px"] == 1440

    bad = tmp_path / "notes.txt"
    bad.write_text("unsupported", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported architectural asset extension"):
        ingest_asset(bad, base_dir=tmp_path)

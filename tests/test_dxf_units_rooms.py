"""DXF extraction: $INSUNITS, room labels inside polygons, footprint layer, room function."""

from pathlib import Path

import pytest

from architect_master.ingestion.extractors import extract_dxf_metrics


def _poly(layer: str, pts: list[tuple[float, float]]) -> list[str]:
    out = ["0", "LWPOLYLINE", "8", layer, "70", "1"]
    for x, y in pts:
        out += ["10", str(x), "20", str(y)]
    return out


def _text(layer: str, s: str, x: float, y: float) -> list[str]:
    return ["0", "TEXT", "8", layer, "10", str(x), "20", str(y), "1", s]


def test_cm_drawing_with_room_and_footprint_layers(tmp_path: Path) -> None:
    rows = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "5", "0", "ENDSEC",
            "0", "SECTION", "2", "ENTITIES"]
    rows += _poly("AYAK_IZI", [(-40, 60), (440, 60), (440, -900), (-40, -900)])
    rows += _poly("MAHAL", [(0, 0), (390, 0), (390, -900), (0, -900)])
    rows += _poly("DUVAR", [(-40, 0), (0, 0), (0, -900), (-40, -900)])  # wall: not a room
    rows += _text("YAZI", "Petek", 250, -20)
    rows += _text("MAHAL", "MUTFAK-YEMEK", 150, -590)
    # a section drawn 2000 cm to the right on the same sheet must not stretch the footprint
    rows += ["0", "LINE", "8", "KESIT", "10", "2000", "20", "0", "11", "3100", "21", "400"]
    rows += ["0", "ENDSEC", "0", "EOF"]
    path = tmp_path / "room_cm.dxf"
    path.write_text("\n".join(rows), encoding="utf-8")

    cad = extract_dxf_metrics(path)
    assert cad.footprint_width_m == pytest.approx(4.8)
    assert cad.footprint_length_m == pytest.approx(9.6)
    assert len(cad.rooms) == 1
    assert cad.rooms[0].name == "MUTFAK-YEMEK"
    assert cad.rooms[0].area_sqm == pytest.approx(35.1)


def test_room_function_from_label() -> None:
    from architect_master.ingestion.extractors import _room_function

    assert _room_function("MUTFAK-YEMEK 35 m2", 0) == "kitchen_dining"
    assert _room_function("Yatak Odası", 1) == "bedroom"
    assert _room_function("Banyo", 2) == "bathroom"
    assert _room_function("DXF_Mahal_3 (A-ROOM)", 0) == "living"
    assert _room_function("DXF_Mahal_3 (A-ROOM)", 2) == "general_space"

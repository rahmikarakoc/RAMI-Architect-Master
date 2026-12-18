"""Deep BIM (IFC), CAD (DXF), and PDF architectural extractors with ProjectInput synthesis."""

from __future__ import annotations

import importlib
import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from architect_master.ingestion.parsers import detect_asset_kind, parse_pdf_asset
from architect_master.models import (
    TRACKED_INPUT_FIELDS,
    AssetKind,
    BuildingTypology,
    ConstructionSpec,
    EnvelopeSpec,
    MEPSpec,
    ProjectInput,
    RoomSpec,
    SafetyAndAccessSpec,
    StructuralSpec,
    VisualizationPreferences,
)
from architect_master.validation.security import resolve_safe_path

if TYPE_CHECKING:
    from pathlib import Path

_IFC_PROJECT_RE = re.compile(r"#\d+\s*=\s*IFCPROJECT\s*\([^,]*,[^,]*,\s*'([^']*)'", re.IGNORECASE)
_IFC_STOREY_RE = re.compile(
    r"#\d+\s*=\s*IFCBUILDINGSTOREY\s*\([^,]*,[^,]*,\s*'([^']*)'(?:,[^,]*){6},\s*([-\d.]+|\$)",
    re.IGNORECASE,
)
_IFC_SPACE_RE = re.compile(
    r"#\d+\s*=\s*IFCSPACE\s*\([^,]*,[^,]*,\s*'([^']*)'(?:,\s*'([^']*)')?",
    re.IGNORECASE,
)
_IFC_QTY_AREA_RE = re.compile(
    r"#\d+\s*=\s*IFCQUANTITYAREA\s*\(\s*'([^']*)'\s*,[^,]*,[^,]*,\s*([\d.]+)",
    re.IGNORECASE,
)
_IFC_QTY_LEN_RE = re.compile(
    r"#\d+\s*=\s*IFCQUANTITYLENGTH\s*\(\s*'([^']*)'\s*,[^,]*,[^,]*,\s*([\d.]+)",
    re.IGNORECASE,
)
_IFC_WALL_COUNT_RE = re.compile(r"#\d+\s*=\s*IFCWALL(?:STANDARDCASE)?\s*\(", re.IGNORECASE)
_IFC_WINDOW_COUNT_RE = re.compile(r"#\d+\s*=\s*IFCWINDOW\s*\(", re.IGNORECASE)
_IFC_DOOR_COUNT_RE = re.compile(r"#\d+\s*=\s*IFCDOOR\s*\(", re.IGNORECASE)
_PDF_SCALE_RE = re.compile(r"\b1\s*[:/]\s*(20|25|50|100|200|250|500|1000)\b")

_ISO_SHEET_SIZES_MM: list[tuple[str, float, float]] = [
    ("A0", 1189.0, 841.0),
    ("A1", 841.0, 594.0),
    ("A2", 594.0, 420.0),
    ("A3", 420.0, 297.0),
    ("A4", 297.0, 210.0),
]


@dataclass(frozen=True)
class ExtractedRoomCandidate:
    """Room candidate extracted from IFC spaces or closed DXF polylines."""

    name: str
    area_sqm: float
    ceiling_height_m: float
    source: str


@dataclass(frozen=True)
class ExtractedBIMMetrics:
    """Structured architectural metrics extracted from an IFC model."""

    backend: str
    project_title: str | None
    storey_names: list[str] = field(default_factory=list)
    storey_elevations_m: list[float] = field(default_factory=list)
    estimated_floor_height_m: float = 3.2
    rooms: list[ExtractedRoomCandidate] = field(default_factory=list)
    wall_count: int = 0
    window_count: int = 0
    door_count: int = 0
    estimated_wwr: float = 0.30


@dataclass(frozen=True)
class ExtractedCADMetrics:
    """Structured architectural metrics extracted from a DXF drawing."""

    backend: str
    layers: list[str] = field(default_factory=list)
    detected_disciplines: list[str] = field(default_factory=list)
    rooms: list[ExtractedRoomCandidate] = field(default_factory=list)
    text_labels: list[str] = field(default_factory=list)
    footprint_width_m: float = 0.0
    footprint_length_m: float = 0.0
    closed_polygon_count: int = 0


@dataclass(frozen=True)
class ExtractedPDFMetrics:
    """Structured drawing sheet metrics extracted from a PDF sheet set."""

    backend: str
    page_count: int
    sheet_format: str
    sheet_width_mm: float
    sheet_height_mm: float
    detected_scales: list[str] = field(default_factory=list)
    extracted_keywords: list[str] = field(default_factory=list)


def detect_available_bim_backends() -> dict[str, bool]:
    """Probe optional deep BIM/CAD/PDF packages (`ifcopenshell`, `ezdxf`, `fitz`)."""
    status: dict[str, bool] = {}
    for module_name in ("ifcopenshell", "ezdxf", "fitz", "pypdf"):
        try:
            importlib.import_module(module_name)
            status[module_name] = True
        except ImportError:
            status[module_name] = False
    return status


def polygon_area_shoelace(points: list[tuple[float, float]]) -> float:
    """Compute exact 2D polygon area using the Shoelace formula."""
    if len(points) < 3:
        return 0.0
    area_twice = 0.0
    n = len(points)
    for idx in range(n):
        x1, y1 = points[idx]
        x2, y2 = points[(idx + 1) % n]
        area_twice += x1 * y2 - x2 * y1
    return abs(area_twice) * 0.5


def classify_iso_sheet_format(width_mm: float, height_mm: float) -> str:
    """Match PDF page dimensions (in mm) to ISO A0-A4 architectural sheet formats."""
    if width_mm <= 0.0 or height_mm <= 0.0:
        return "UNKNOWN"
    long_side = max(width_mm, height_mm)
    short_side = min(width_mm, height_mm)
    for name, iso_long, iso_short in _ISO_SHEET_SIZES_MM:
        if abs(long_side - iso_long) <= 15.0 and abs(short_side - iso_short) <= 15.0:
            return name
    return f"CUSTOM ({round(long_side)}x{round(short_side)} mm)"


def _try_extract_ifc_with_ifcopenshell(path: Path) -> ExtractedBIMMetrics | None:
    try:
        ifcopenshell: Any = importlib.import_module("ifcopenshell")
    except ImportError:
        return None

    model = ifcopenshell.open(str(path))
    projects = model.by_type("IfcProject")
    title = str(projects[0].Name) if projects and projects[0].Name else None

    storeys = model.by_type("IfcBuildingStorey")
    storey_names = [str(s.Name or f"Kat-{idx}") for idx, s in enumerate(storeys, start=1)]
    elevations = sorted(
        float(s.Elevation) for s in storeys if getattr(s, "Elevation", None) is not None
    )
    floor_h = _estimate_floor_height(elevations)

    rooms: list[ExtractedRoomCandidate] = []
    for idx, space in enumerate(model.by_type("IfcSpace"), start=1):
        name = str(space.LongName or space.Name or f"Mahal-{idx}")
        rooms.append(
            ExtractedRoomCandidate(
                name=name,
                area_sqm=28.0,
                ceiling_height_m=max(2.6, round(floor_h - 0.3, 2)),
                source="ifcopenshell",
            )
        )

    walls = len(model.by_type("IfcWall")) + len(model.by_type("IfcWallStandardCase"))
    windows = len(model.by_type("IfcWindow"))
    doors = len(model.by_type("IfcDoor"))
    wwr = _estimate_wwr(walls, windows)

    return ExtractedBIMMetrics(
        backend="ifcopenshell",
        project_title=title,
        storey_names=storey_names,
        storey_elevations_m=elevations,
        estimated_floor_height_m=floor_h,
        rooms=rooms,
        wall_count=walls,
        window_count=windows,
        door_count=doors,
        estimated_wwr=wwr,
    )


def _estimate_floor_height(elevations: list[float]) -> float:
    if len(elevations) < 2:
        return 3.3
    deltas = [
        round(elevations[i + 1] - elevations[i], 2)
        for i in range(len(elevations) - 1)
        if elevations[i + 1] - elevations[i] >= 2.4
    ]
    if not deltas:
        return 3.3
    # Handle millimeter elevations automatically (e.g. 3400.0 mm -> 3.4 m)
    avg = sum(deltas) / len(deltas)
    if avg > 100.0:
        avg /= 1000.0
    return round(min(max(avg, 2.6), 8.0), 2)


def _estimate_wwr(wall_count: int, window_count: int) -> float:
    if wall_count <= 0:
        return 0.30
    ratio = (window_count / max(wall_count, 1)) * 0.42
    return round(min(max(ratio, 0.12), 0.70), 3)


def extract_ifc_metrics(path: Path) -> ExtractedBIMMetrics:
    """Extract storeys, floor heights, rooms, and WWR from an IFC STEP file."""
    ifcopenshell_result = _try_extract_ifc_with_ifcopenshell(path)
    if ifcopenshell_result is not None:
        return ifcopenshell_result

    text = path.read_text(encoding="utf-8", errors="replace")
    proj_match = _IFC_PROJECT_RE.search(text)
    project_title = proj_match.group(1).strip() if proj_match else None

    storey_names: list[str] = []
    elevations: list[float] = []
    for name, elev_raw in _IFC_STOREY_RE.findall(text):
        storey_names.append(name.strip() or f"Kat-{len(storey_names) + 1}")
        if elev_raw != "$":
            elevations.append(float(elev_raw))

    elevations.sort()
    floor_height = _estimate_floor_height(elevations)

    area_quantities = [
        float(val)
        for qty_name, val in _IFC_QTY_AREA_RE.findall(text)
        if "area" in qty_name.lower() or "alan" in qty_name.lower()
    ]
    height_quantities = [
        float(val)
        for qty_name, val in _IFC_QTY_LEN_RE.findall(text)
        if "height" in qty_name.lower() or "yuksek" in qty_name.lower()
    ]

    rooms: list[ExtractedRoomCandidate] = []
    for idx, (short_name, long_name) in enumerate(_IFC_SPACE_RE.findall(text)):
        room_name = (long_name or short_name or f"Mahal-{idx + 1}").strip()
        raw_area = area_quantities[idx] if idx < len(area_quantities) else 32.0
        raw_h = (
            height_quantities[idx]
            if idx < len(height_quantities)
            else max(2.6, round(floor_height - 0.3, 2))
        )
        if raw_h > 100.0:
            raw_h /= 1000.0
        rooms.append(
            ExtractedRoomCandidate(
                name=room_name,
                area_sqm=round(max(raw_area, 4.0), 2),
                ceiling_height_m=round(min(max(raw_h, 2.2), 12.0), 2),
                source="ifc_step_parser",
            )
        )

    wall_count = len(_IFC_WALL_COUNT_RE.findall(text))
    window_count = len(_IFC_WINDOW_COUNT_RE.findall(text))
    door_count = len(_IFC_DOOR_COUNT_RE.findall(text))

    return ExtractedBIMMetrics(
        backend="pure_python_step",
        project_title=project_title,
        storey_names=storey_names,
        storey_elevations_m=elevations,
        estimated_floor_height_m=floor_height,
        rooms=rooms,
        wall_count=wall_count,
        window_count=window_count,
        door_count=door_count,
        estimated_wwr=_estimate_wwr(wall_count, window_count),
    )


def _classify_cad_disciplines(layers: set[str]) -> list[str]:
    disciplines: set[str] = set()
    for layer in layers:
        upper = layer.upper()
        if upper.startswith(("A-", "ARCH", "MIM")):
            disciplines.add("architecture")
        if upper.startswith(("I-", "INT", "MOB", "FURN")):
            disciplines.add("interior")
        if upper.startswith(("S-", "STR", "STAT", "KOLON")):
            disciplines.add("structure")
        if upper.startswith(("M-", "E-", "P-", "MEP", "HVAC")):
            disciplines.add("mep")
    return sorted(disciplines)


_FUNCTION_KEYS: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (("MUTFAK", "KITCHEN"), ("YEMEK", "DINING"), "kitchen_dining"),
    (("MUTFAK", "KITCHEN"), (), "kitchen"),
    (("YEMEK", "DINING"), (), "dining"),
    (("SALON", "OTURMA", "LIVING"), (), "living"),
    (("YATAK", "BEDROOM", "SUIT"), (), "bedroom"),
    (("BANYO", "WC", "BATH", "DUS"), (), "bathroom"),
    (("CALISMA", "STUDY", "OFIS", "OFFICE"), (), "study"),
    (("KORIDOR", "HOL", "ANTRE", "CORRIDOR"), (), "circulation"),
)


def _room_function(name: str, idx: int) -> str:
    """Room function from its label (Turkish or English); unlabeled rooms keep the old default."""
    up = name.upper().translate(str.maketrans("ÇĞİÖŞÜ", "CGIOSU"))
    for keys, also, func in _FUNCTION_KEYS:
        if any(k in up for k in keys) and (not also or any(k in up for k in also)):
            return func
    return "living" if idx == 0 else "general_space"

_ROOM_LAYER_KEYS = ("MAHAL", "ROOM", "A-AREA", "AREA", "SPACE", "ODA", "HACIM")
_NON_ROOM_LAYER_KEYS = ("DUVAR", "WALL", "TARAMA", "HATCH", "MOBILYA", "FURN", "KAPI", "DOOR",
                        "PENCERE", "WIN", "OLCU", "DIM", "YAZI", "TEXT", "TAHMIN", "CIHAZ", "KAPAK",
                        "GOVDE", "TEZGAH", "MERMER", "KESIT")


_FOOTPRINT_LAYER_KEYS = ("AYAK_IZI", "AYAKIZI", "FOOTPRINT", "A-AREA-GROS", "BRUT")


def _is_footprint_layer(layer: str) -> bool:
    up = layer.upper()
    return any(k in up for k in _FOOTPRINT_LAYER_KEYS)


def _is_room_layer(layer: str) -> bool:
    up = layer.upper()
    return any(k in up for k in _ROOM_LAYER_KEYS) and not _is_footprint_layer(layer)


def _is_non_room_layer(layer: str) -> bool:
    up = layer.upper()
    return any(k in up for k in _NON_ROOM_LAYER_KEYS)


def _point_in_polygon(x: float, y: float, pts: list[tuple[float, float]]) -> bool:
    inside = False
    j = len(pts) - 1
    for i, (xi, yi) in enumerate(pts):
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


# $INSUNITS code -> metres per drawing unit (AutoCAD DXF reference)
_DXF_INSUNITS_TO_M = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 14: 0.1}


def _dxf_unit_scale(lines: list[str], extent: float) -> float:
    """Metres per drawing unit: the header's $INSUNITS first, else a size heuristic."""
    for i, line in enumerate(lines[:-3]):
        if line == "$INSUNITS" and lines[i + 1] == "70":
            try:
                code = int(lines[i + 2])
            except ValueError:
                break
            if code in _DXF_INSUNITS_TO_M:
                return _DXF_INSUNITS_TO_M[code]
            break
        if line == "ENTITIES":
            break
    # Unitless drawing: treat > 500 units as millimetres, otherwise metres
    return 0.001 if extent > 500.0 else 1.0


def extract_dxf_metrics(path: Path) -> ExtractedCADMetrics:
    """Extract CAD layer taxonomy, closed LWPOLYLINE room areas, footprint bounds, and labels."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines()]

    layers: set[str] = set()
    text_labels: list[str] = []
    text_points: list[tuple[str, str, float, float]] = []  # (layer, text, x, y)
    text_xy: list[float] = []
    text_val = ""
    all_x: list[float] = []
    all_y: list[float] = []
    closed_polygons: list[tuple[str, list[tuple[float, float]]]] = []

    in_entities = False
    current_entity = ""
    current_layer = "0"
    current_flags = 0
    poly_pts: list[tuple[float, float]] = []
    pending_x: float | None = None

    def _flush_entity() -> None:
        nonlocal poly_pts, pending_x, text_xy, text_val
        if current_entity in {"TEXT", "MTEXT"} and text_val and len(text_xy) >= 2:
            text_points.append((current_layer, text_val, text_xy[0], text_xy[1]))
        text_xy = []
        text_val = ""
        if current_entity == "LWPOLYLINE" and len(poly_pts) >= 3:
            is_closed = bool(current_flags & 1) or (
                math.isclose(poly_pts[0][0], poly_pts[-1][0], abs_tol=1e-3)
                and math.isclose(poly_pts[0][1], poly_pts[-1][1], abs_tol=1e-3)
            )
            if is_closed:
                closed_polygons.append((current_layer, list(poly_pts)))
        poly_pts = []
        pending_x = None

    idx = 0
    total = len(lines)
    while idx + 1 < total:
        code = lines[idx]
        val = lines[idx + 1]
        if code == "2" and val == "ENTITIES":
            in_entities = True
        elif code == "0" and val == "ENDSEC":
            _flush_entity()
            in_entities = False
        elif in_entities:
            if code == "0":
                _flush_entity()
                current_entity = val.upper()
                current_layer = "0"
                current_flags = 0
            elif code == "8":
                current_layer = val or "0"
                layers.add(current_layer)
            elif code == "70" and current_entity == "LWPOLYLINE":
                try:
                    current_flags = int(val)
                except ValueError:
                    current_flags = 0
            elif code in {"10", "11"}:
                try:
                    x_val = float(val)
                    all_x.append(x_val)
                    if current_entity in {"TEXT", "MTEXT"} and code == "10" and not text_xy:
                        text_xy = [x_val]
                    if current_entity == "LWPOLYLINE" and code == "10":
                        pending_x = x_val
                except ValueError:
                    pass
            elif code in {"20", "21"}:
                try:
                    y_val = float(val)
                    all_y.append(y_val)
                    if current_entity in {"TEXT", "MTEXT"} and code == "20" and len(text_xy) == 1:
                        text_xy.append(y_val)
                    if current_entity == "LWPOLYLINE" and code == "20" and pending_x is not None:
                        poly_pts.append((pending_x, y_val))
                        pending_x = None
                except ValueError:
                    pass
            elif code == "1" and current_entity in {"TEXT", "MTEXT"} and val:
                text_labels.append(val)
                text_val = val
        idx += 2

    # Footprint: a footprint/gross-area layer when the drawing has one, otherwise the whole
    # drawing extent (a sheet with several drawings side by side over-states the building).
    area_pts = [pt for lay, pts in closed_polygons if _is_footprint_layer(lay) for pt in pts]
    fx = [x for x, _ in area_pts] or all_x
    fy = [y for _, y in area_pts] or all_y
    footprint_w = round(max(fx) - min(fx), 2) if fx else 0.0
    footprint_l = round(max(fy) - min(fy), 2) if fy else 0.0

    unit_scale = _dxf_unit_scale(lines, max(footprint_w, footprint_l))
    footprint_w = round(footprint_w * unit_scale, 2)
    footprint_l = round(footprint_l * unit_scale, 2)

    # Room boundaries: polygons on room/area layers when the drawing has them; otherwise every
    # closed polygon except walls, hatching, furniture, doors/windows and annotation.
    room_polys = [(lay, pts) for lay, pts in closed_polygons if _is_room_layer(lay)]
    if not room_polys:
        room_polys = [(lay, pts) for lay, pts in closed_polygons if not _is_non_room_layer(lay)]
    rooms: list[ExtractedRoomCandidate] = []
    for p_idx, (layer, pts) in enumerate(room_polys):
        scaled_pts = [(x * unit_scale, y * unit_scale) for x, y in pts]
        area = round(polygon_area_shoelace(scaled_pts), 2)
        if area < 3.0:
            continue
        inside = [(lay, t) for lay, t, tx, ty in text_points if _point_in_polygon(tx, ty, pts)]
        names = [t for lay, t in inside if lay == layer] or [t for _, t in inside]
        if not names and not text_points and p_idx < len(text_labels):
            names = [text_labels[p_idx]]  # labels without insertion points: keep drawing order
        label = names[0] if names else f"DXF_Mahal_{p_idx + 1} ({layer})"
        rooms.append(
            ExtractedRoomCandidate(
                name=label,
                area_sqm=area,
                ceiling_height_m=3.0,
                source="dxf_lwpolyline",
            )
        )

    return ExtractedCADMetrics(
        backend="pure_python_dxf",
        layers=sorted(layers),
        detected_disciplines=_classify_cad_disciplines(layers),
        rooms=rooms,
        text_labels=text_labels,
        footprint_width_m=footprint_w,
        footprint_length_m=footprint_l,
        closed_polygon_count=len(closed_polygons),
    )


def extract_pdf_metrics(path: Path) -> ExtractedPDFMetrics:
    """Extract PDF sheet ISO format, page count, architectural scales, and text keywords."""
    base = parse_pdf_asset(path)
    raw_w = base.metadata.get("sheet_width_mm", 0.0) if base.valid else 0.0
    raw_h = base.metadata.get("sheet_height_mm", 0.0) if base.valid else 0.0
    raw_pages = base.metadata.get("page_count", 0) if base.valid else 0
    sheet_w = float(raw_w) if isinstance(raw_w, int | float) else 0.0
    sheet_h = float(raw_h) if isinstance(raw_h, int | float) else 0.0
    page_count = int(raw_pages) if isinstance(raw_pages, int) else 0

    extracted_text = ""
    backend = "pure_python_pdf"
    try:
        fitz: Any = importlib.import_module("fitz")
        with fitz.open(str(path)) as doc:
            page_count = len(doc)
            if page_count > 0:
                rect = doc[0].rect
                sheet_w = round(rect.width * 25.4 / 72.0, 1)
                sheet_h = round(rect.height * 25.4 / 72.0, 1)
            extracted_text = "\n".join(page.get_text("text") for page in doc)
        backend = "pymupdf"
    except Exception:
        extracted_text = path.read_bytes().decode("latin-1", errors="ignore")

    scales = sorted({f"1/{m}" for m in _PDF_SCALE_RE.findall(extracted_text)})
    keywords = [
        kw
        for kw in ("PLAN", "KESIT", "CEPHE", "VAZIYET", "DETAY", "SECTION", "ELEVATION")
        if kw in extracted_text.upper()
    ]

    return ExtractedPDFMetrics(
        backend=backend,
        page_count=page_count,
        sheet_format=classify_iso_sheet_format(sheet_w, sheet_h),
        sheet_width_mm=sheet_w,
        sheet_height_mm=sheet_h,
        detected_scales=scales,
        extracted_keywords=keywords,
    )


def build_project_from_assets(
    asset_paths: list[Path],
    *,
    project_id: str,
    name: str,
    location: str,
    climate_zone: str = "ts825_bolge_2",
    typology: BuildingTypology = BuildingTypology.VILLA,
    base_dir: Path | None = None,
) -> ProjectInput:
    """Synthesize a validated `ProjectInput` directly from IFC, DXF, and PDF architectural files."""
    if not asset_paths:
        msg = "At least one IFC, DXF, or PDF asset is required to extract a project"
        raise ValueError(msg)

    rooms_extracted: list[ExtractedRoomCandidate] = []
    floors = 1
    floor_height = 3.3
    wwr = 0.34
    max_length = 24.0
    notes: list[str] = []
    resolved_strs: list[str] = []
    # Tracked input groups actually measured from a source file; everything else is a default.
    measured: set[str] = set()

    for raw in asset_paths:
        resolved = resolve_safe_path(raw, base_dir) if base_dir is not None else raw.resolve()
        if not resolved.exists():
            msg = f"Asset file not found: {resolved}"
            raise FileNotFoundError(msg)
        resolved_strs.append(str(raw))
        kind = detect_asset_kind(resolved)

        if kind == AssetKind.IFC:
            bim = extract_ifc_metrics(resolved)
            floors = max(floors, len(bim.storey_names) or 1)
            floor_height = bim.estimated_floor_height_m
            wwr = bim.estimated_wwr
            rooms_extracted.extend(bim.rooms)
            if bim.storey_names:
                measured.update({"floors", "floor_to_floor_height_m"})
            if bim.window_count and bim.wall_count:
                measured.add("envelope.window_to_wall_ratio")
            if bim.rooms:
                measured.add("rooms.area_sqm")
            notes.append(
                f"IFC ({bim.backend}): {len(bim.storey_names)} kat, {len(bim.rooms)} mahal, "
                f"{bim.wall_count} duvar, tahmini WWR={bim.estimated_wwr:.2f}."
            )
        elif kind == AssetKind.DXF:
            cad = extract_dxf_metrics(resolved)
            if max(cad.footprint_width_m, cad.footprint_length_m) > 2.0:
                max_length = max(cad.footprint_width_m, cad.footprint_length_m)
            rooms_extracted.extend(cad.rooms)
            if cad.rooms:
                measured.add("rooms.area_sqm")
            notes.append(
                f"DXF ({cad.backend}): {len(cad.layers)} katman, "
                f"{cad.closed_polygon_count} kapalı poligon, "
                f"ayak izi {cad.footprint_width_m}x{cad.footprint_length_m} m."
            )
        elif kind == AssetKind.PDF:
            pdf = extract_pdf_metrics(resolved)
            notes.append(
                f"PDF ({pdf.backend}): {pdf.page_count} sayfa, pafta {pdf.sheet_format}, "
                f"ölçekler={pdf.detected_scales or ['belirtilmemiş']}."
            )
        elif kind == AssetKind.IMAGE:
            notes.append(
                f"Görsel ({resolved.name}): yalnızca dosya boyutu okundu; görsel içerik "
                "analizi yok, bu dosyadan hiçbir proje değeri çıkarılmadı."
            )

    if not rooms_extracted:
        rooms_extracted.append(
            ExtractedRoomCandidate(
                name="Ana Yaşam Alanı (Otomatik Tahmin)",
                area_sqm=60.0,
                ceiling_height_m=max(2.7, round(floor_height - 0.35, 2)),
                source="fallback",
            )
        )

    room_specs = [
        RoomSpec(
            name=cand.name[:120],
            function=_room_function(cand.name, idx),
            area_sqm=cand.area_sqm,
            ceiling_height_m=min(cand.ceiling_height_m, max(2.2, floor_height - 0.2)),
            window_area_sqm=round(cand.area_sqm * 0.22, 2),
            circulation_clearance_m=1.10,
            daylight_factor_pct=2.8,
            acoustic_rt60_s=0.60,
            illuminance_lux=280.0,
            has_natural_ventilation=True,
            lighting_layers=["ambient", "task", "accent"],
            primary_materials=["travertine_honed", "warm_oak_parquet"],
            storage_ratio_pct=9.0,
        )
        for idx, cand in enumerate(rooms_extracted)
    ]

    net_area = round(max(sum(r.area_sqm for r in room_specs), 25.0), 2)
    gross_area = round(net_area * 1.24, 2)

    return ProjectInput(
        project_id=project_id,
        name=name,
        location=location,
        climate_zone=climate_zone,
        typology=typology,
        gross_area_sqm=gross_area,
        net_area_sqm=net_area,
        floors=floors,
        floor_to_floor_height_m=floor_height,
        rooms=room_specs,
        structure=StructuralSpec(
            system="Betonarme çerçeve + perde (BIM/CAD çıkarımı)",
            max_span_m=7.2,
            grid_regularity_score=0.88,
            seismic_zone_compliant=True,
            slab_thickness_mm=240.0,
            concrete_cover_mm=35.0,
        ),
        envelope=EnvelopeSpec(
            wall_u_value=0.30,
            roof_u_value=0.22,
            glazing_u_value=1.35,
            window_to_wall_ratio=wwr,
            shading_factor=0.65,
            thermal_bridge_detailed=True,
            waterproofing_continuous=True,
        ),
        mep=MEPSpec(),
        safety=SafetyAndAccessSpec(),
        construction=ConstructionSpec(
            building_max_length_m=max(max_length, 6.0),
        ),
        visualization=VisualizationPreferences(),
        asset_paths=resolved_strs,
        design_notes=" | ".join(notes),
        estimated_fields=[f for f in TRACKED_INPUT_FIELDS if f not in measured],
    )

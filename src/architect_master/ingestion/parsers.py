"""Real file ingestion parsers for PDF, DXF/DWG, IFC (STEP SPF), and architectural images."""

from __future__ import annotations

import re
import struct
from collections import Counter
from typing import TYPE_CHECKING

from architect_master.models import AssetKind, IngestedAsset
from architect_master.validation.security import resolve_safe_path

if TYPE_CHECKING:
    from pathlib import Path

_DWG_VERSIONS: dict[str, str] = {
    "AC1015": "AutoCAD 2000",
    "AC1018": "AutoCAD 2004",
    "AC1021": "AutoCAD 2007",
    "AC1024": "AutoCAD 2010",
    "AC1027": "AutoCAD 2013",
    "AC1032": "AutoCAD 2018+",
}

_IFC_ENTITY_RE = re.compile(r"^#\d+\s*=\s*(IFC[A-Z0-9_]+)\s*\(", re.MULTILINE)
_IFC_SCHEMA_RE = re.compile(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", re.IGNORECASE)
_PDF_PAGE_RE = re.compile(rb"/Type\s*/Page\b")
_PDF_MEDIABOX_RE = re.compile(
    rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]"
)


def detect_asset_kind(path: Path) -> AssetKind:
    """Determine supported architectural asset kind from file extension."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return AssetKind.PDF
    if suffix == ".dxf":
        return AssetKind.DXF
    if suffix == ".dwg":
        return AssetKind.DWG
    if suffix == ".ifc":
        return AssetKind.IFC
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return AssetKind.IMAGE
    msg = f"Unsupported architectural asset extension: '{suffix}' ({path.name})"
    raise ValueError(msg)


def parse_pdf_asset(path: Path) -> IngestedAsset:
    """Inspect a PDF drawing/sheet file for version, page count, and sheet dimensions."""
    raw = path.read_bytes()
    warnings: list[str] = []
    if not raw.startswith(b"%PDF-"):
        return IngestedAsset(
            path=str(path),
            kind=AssetKind.PDF,
            file_size_bytes=len(raw),
            valid=False,
            summary="Geçersiz PDF başlığı (%PDF- bulunamadı).",
            warnings=["PDF dosyası bozuk veya desteklenmeyen formatta."],
        )

    version_line = raw[:16].split(b"\n", 1)[0].decode("ascii", errors="ignore").strip()
    page_count = len(_PDF_PAGE_RE.findall(raw))
    mediaboxes = _PDF_MEDIABOX_RE.findall(raw)
    width_mm = 0.0
    height_mm = 0.0
    if mediaboxes:
        x0, y0, x1, y1 = (float(v) for v in mediaboxes[0])
        width_mm = round(abs(x1 - x0) * 25.4 / 72.0, 1)
        height_mm = round(abs(y1 - y0) * 25.4 / 72.0, 1)
    else:
        warnings.append("PDF MediaBox ölçüsü okunamadı; vektörel ölçek manuel kontrol edilmeli.")

    if page_count == 0:
        page_count = 1
        warnings.append("PDF sayfa objesi sıkıştırılmış akışta olabilir; 1 sayfa varsayıldı.")

    return IngestedAsset(
        path=str(path),
        kind=AssetKind.PDF,
        file_size_bytes=len(raw),
        valid=True,
        summary=(
            f"PDF pafta ({version_line}), {page_count} sayfa, ölçü {width_mm}x{height_mm} mm."
        ),
        metadata={
            "pdf_version": version_line,
            "page_count": page_count,
            "sheet_width_mm": width_mm,
            "sheet_height_mm": height_mm,
        },
        warnings=warnings,
    )


def parse_dxf_asset(path: Path) -> IngestedAsset:
    """Parse an ASCII DXF file to extract layers, entity counts, and version."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines()]
    warnings: list[str] = []

    if "SECTION" not in lines or "EOF" not in lines:
        return IngestedAsset(
            path=str(path),
            kind=AssetKind.DXF,
            file_size_bytes=path.stat().st_size,
            valid=False,
            summary="Geçersiz ASCII DXF yapısı (SECTION/EOF bulunamadı).",
            warnings=["DXF dosyası eksik veya ikili formatta."],
        )

    layers: set[str] = set()
    entities: Counter[str] = Counter()
    in_entities = False
    acad_ver = "UNKNOWN"

    idx = 0
    total = len(lines)
    while idx + 1 < total:
        code = lines[idx]
        value = lines[idx + 1]
        if code == "9" and value == "$ACADVER" and idx + 3 < total:
            acad_ver = lines[idx + 3]
        elif code == "2" and value == "ENTITIES":
            in_entities = True
        elif code == "0" and value == "ENDSEC":
            in_entities = False
        elif in_entities and code == "0":
            entities[value] += 1
        elif in_entities and code == "8" and value:
            layers.add(value)
        idx += 2

    if not layers:
        warnings.append("DXF katman bilgisi bulunamadı; tüm çizimler '0' katmanında olabilir.")

    top_layers = sorted(layers)[:20]
    entity_total = sum(entities.values())
    return IngestedAsset(
        path=str(path),
        kind=AssetKind.DXF,
        file_size_bytes=path.stat().st_size,
        valid=True,
        summary=(
            f"DXF çizimi ({acad_ver}), {entity_total} obje, {len(layers)} katman tespit edildi."
        ),
        metadata={
            "acad_version": acad_ver,
            "entity_count": entity_total,
            "layer_count": len(layers),
            "layers": top_layers,
        },
        warnings=warnings,
    )


def parse_dwg_asset(path: Path) -> IngestedAsset:
    """Inspect a binary AutoCAD DWG header and identify schema revision."""
    raw = path.read_bytes()
    header = raw[:6].decode("ascii", errors="ignore")
    version_name = _DWG_VERSIONS.get(header)
    if version_name is None:
        return IngestedAsset(
            path=str(path),
            kind=AssetKind.DWG,
            file_size_bytes=len(raw),
            valid=False,
            summary=f"Tanınmayan DWG başlığı: '{header}'.",
            warnings=["DWG dosyası geçerli bir AutoCAD AC10xx başlığı içermiyor."],
        )

    return IngestedAsset(
        path=str(path),
        kind=AssetKind.DWG,
        file_size_bytes=len(raw),
        valid=True,
        summary=f"DWG ikili çizim dosyası ({header} / {version_name}).",
        metadata={
            "dwg_code": header,
            "dwg_version": version_name,
        },
        warnings=[
            "İkili DWG katman/geometri tam ayrıştırması için ODA File Converter ile "
            "DXF ihracı önerilir."
        ],
    )


def parse_ifc_asset(path: Path) -> IngestedAsset:
    """Parse an IFC STEP Physical File (ISO-10303-21) for schema and BIM element counts."""
    text = path.read_text(encoding="utf-8", errors="replace")
    warnings: list[str] = []
    if "ISO-10303-21;" not in text:
        return IngestedAsset(
            path=str(path),
            kind=AssetKind.IFC,
            file_size_bytes=path.stat().st_size,
            valid=False,
            summary="Geçersiz IFC STEP dosyası (ISO-10303-21 başlığı yok).",
            warnings=["IFC dosyası standart STEP SPF formatında değil."],
        )

    schema_match = _IFC_SCHEMA_RE.search(text)
    ifc_schema = schema_match.group(1) if schema_match else "UNKNOWN"
    counts = Counter(_IFC_ENTITY_RE.findall(text))

    walls = counts.get("IFCWALL", 0) + counts.get("IFCWALLSTANDARDCASE", 0)
    spaces = counts.get("IFCSPACE", 0)
    storeys = counts.get("IFCBUILDINGSTOREY", 0)
    windows = counts.get("IFCWINDOW", 0)
    doors = counts.get("IFCDOOR", 0)
    slabs = counts.get("IFCSLAB", 0)

    if spaces == 0:
        warnings.append("IFC modelinde IFCSPACE (mahal) objesi bulunamadı; alan analizi eksik.")
    if storeys == 0:
        warnings.append("IFCBUILDINGSTOREY kat hiyerarşisi tanımlı değil.")

    return IngestedAsset(
        path=str(path),
        kind=AssetKind.IFC,
        file_size_bytes=path.stat().st_size,
        valid=True,
        summary=(
            f"BIM IFC modeli ({ifc_schema}): {storeys} kat, {spaces} mahal, "
            f"{walls} duvar, {slabs} döşeme, {windows} pencere, {doors} kapı."
        ),
        metadata={
            "ifc_schema": ifc_schema,
            "storeys": storeys,
            "spaces": spaces,
            "walls": walls,
            "slabs": slabs,
            "windows": windows,
            "doors": doors,
            "total_entities": sum(counts.values()),
        },
        warnings=warnings,
    )


def _extract_image_dimensions(raw: bytes) -> tuple[str, int, int]:
    """Read image format and (width, height) from PNG, JPEG, BMP, or WebP headers."""
    if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", raw[16:24])
        return "PNG", width, height
    if len(raw) >= 26 and raw[:2] == b"BM":
        width, height = struct.unpack("<ii", raw[18:26])
        return "BMP", abs(width), abs(height)
    if len(raw) >= 30 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        chunk_header = raw[12:16]
        if chunk_header == b"VP8X" and len(raw) >= 30:
            w = 1 + int.from_bytes(raw[24:27], "little")
            h = 1 + int.from_bytes(raw[27:30], "little")
            return "WEBP", w, h
        return "WEBP", 0, 0
    if len(raw) >= 4 and raw[:2] == b"\xff\xd8":
        idx = 2
        while idx + 9 < len(raw):
            if raw[idx] != 0xFF:
                idx += 1
                continue
            marker = raw[idx + 1]
            if marker in {0xC0, 0xC1, 0xC2}:
                height, width = struct.unpack(">HH", raw[idx + 5 : idx + 9])
                return "JPEG", width, height
            if marker in {0xD8, 0xD9, 0x01}:
                idx += 2
                continue
            seg_len = struct.unpack(">H", raw[idx + 2 : idx + 4])[0]
            if seg_len < 2:
                break
            idx += 2 + seg_len
        return "JPEG", 0, 0
    msg = "Unsupported or corrupted image binary header"
    raise ValueError(msg)


def parse_image_asset(path: Path) -> IngestedAsset:
    """Inspect a PNG/JPEG/BMP/WebP architectural render or reference image."""
    raw = path.read_bytes()
    warnings: list[str] = []
    try:
        fmt, width, height = _extract_image_dimensions(raw)
    except ValueError as exc:
        return IngestedAsset(
            path=str(path),
            kind=AssetKind.IMAGE,
            file_size_bytes=len(raw),
            valid=False,
            summary=f"Geçersiz görsel dosyası: {exc}",
            warnings=[str(exc)],
        )

    megapixels = round((width * height) / 1_000_000.0, 2) if width and height else 0.0
    aspect = round(width / height, 3) if height > 0 else 0.0
    if width > 0 and width < 1280:
        warnings.append(f"Görsel çözünürlüğü ({width}x{height}) sunum/baskı standardı için düşük.")

    return IngestedAsset(
        path=str(path),
        kind=AssetKind.IMAGE,
        file_size_bytes=len(raw),
        valid=True,
        summary=f"{fmt} görseli ({width}x{height} px, {megapixels} MP, oran {aspect}).",
        metadata={
            "format": fmt,
            "width_px": width,
            "height_px": height,
            "megapixels": megapixels,
            "aspect_ratio": aspect,
        },
        warnings=warnings,
    )


def ingest_asset(path: Path, *, base_dir: Path | None = None) -> IngestedAsset:
    """Safely ingest and parse a single PDF, DXF, DWG, IFC, or Image file."""
    resolved = resolve_safe_path(path, base_dir) if base_dir is not None else path.resolve()
    if not resolved.exists() or not resolved.is_file():
        msg = f"Asset file does not exist: {resolved}"
        raise FileNotFoundError(msg)

    kind = detect_asset_kind(resolved)
    match kind:
        case AssetKind.PDF:
            return parse_pdf_asset(resolved)
        case AssetKind.DXF:
            return parse_dxf_asset(resolved)
        case AssetKind.DWG:
            return parse_dwg_asset(resolved)
        case AssetKind.IFC:
            return parse_ifc_asset(resolved)
        case AssetKind.IMAGE:
            return parse_image_asset(resolved)

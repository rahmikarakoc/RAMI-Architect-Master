"""Security utilities: safe XML parsing, path containment, and script escaping."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

MAX_YAML_BYTES = 2 * 1024 * 1024  # 2 MiB hard guard against YAML bombs
MAX_XML_BYTES = 25 * 1024 * 1024  # 25 MiB hard guard for large CI XML reports

_FORBIDDEN_XML_PATTERNS = (
    re.compile(rb"<!\s*DOCTYPE\b", re.IGNORECASE),
    re.compile(rb"<!\s*ENTITY\b", re.IGNORECASE),
)

_MAXSCRIPT_SAFE_CHARS = re.compile(r"[^a-zA-Z0-9_\- .()]")


class SecurityError(ValueError):
    """Raised when an input violates a security boundary."""


def resolve_safe_path(target: Path, base_dir: Path) -> Path:
    """Resolve `target` and verify it stays strictly within `base_dir`."""
    resolved_base = base_dir.resolve()
    resolved_target = (
        target.resolve() if target.is_absolute() else (resolved_base / target).resolve()
    )
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        msg = f"Path traversal blocked: '{target}' escapes base directory '{resolved_base}'"
        raise SecurityError(msg) from exc
    return resolved_target


def parse_xml_safely(xml_bytes: bytes, *, source_name: str = "<memory>") -> ET.Element:
    """Parse XML bytes while rejecting DOCTYPE/ENTITY declarations (XXE/billion-laughs guard)."""
    if len(xml_bytes) > MAX_XML_BYTES:
        msg = f"XML payload '{source_name}' exceeds maximum allowed size ({MAX_XML_BYTES} bytes)"
        raise SecurityError(msg)
    for pattern in _FORBIDDEN_XML_PATTERNS:
        if pattern.search(xml_bytes):
            msg = f"Forbidden XML construct (DOCTYPE/ENTITY) detected in '{source_name}'"
            raise SecurityError(msg)
    try:
        return ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        msg = f"Malformed XML in '{source_name}': {exc}"
        raise ValueError(msg) from exc


def parse_xml_file_safely(path: Path) -> ET.Element:
    """Read and safely parse an XML file from disk."""
    raw = path.read_bytes()
    return parse_xml_safely(raw, source_name=str(path))


def escape_maxscript_string(value: str) -> str:
    """Escape a string literal safely for embedding inside MaxScript double quotes."""
    cleaned = _MAXSCRIPT_SAFE_CHARS.sub("_", value)
    return cleaned.replace("\\", "\\\\").replace('"', '\\"')


def escape_python_string(value: str) -> str:
    """Return a safely quoted Python string literal (prevents code injection in bpy scripts)."""
    return repr(value)


def escape_html_text(value: str) -> str:
    """Escape text for safe HTML rendering in presentation boards."""
    return html.escape(value, quote=True)

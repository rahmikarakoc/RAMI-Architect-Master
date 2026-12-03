"""Production Cobertura XML coverage merger for parallel CI shards."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from architect_master.validation.security import parse_xml_file_safely

if TYPE_CHECKING:
    from pathlib import Path

_BRANCH_COV_RE = re.compile(r"\((\d+)/(\d+)\)")


@dataclass
class LineRecord:
    """Merged coverage counters for a single source line."""

    number: int
    hits: int = 0
    is_branch: bool = False
    branches_total: int = 0
    branches_covered: int = 0
    missing_branches: set[str] | None = None

    def merge_from(
        self,
        *,
        hits: int,
        is_branch: bool,
        branches_total: int,
        branches_covered: int,
        missing_branches: set[str] | None,
    ) -> None:
        """Accumulate hit and branch metrics from another CI shard."""
        self.hits += hits
        if not is_branch:
            return
        self.is_branch = True
        self.branches_total = max(self.branches_total, branches_total)
        if self.missing_branches is not None and missing_branches is not None:
            # A branch is missing in the merged run only if missing in ALL shards.
            self.missing_branches &= missing_branches
            self.branches_covered = max(0, self.branches_total - len(self.missing_branches))
        elif missing_branches is not None and self.branches_covered == 0:
            self.missing_branches = set(missing_branches)
            self.branches_covered = max(0, self.branches_total - len(self.missing_branches))
        else:
            self.missing_branches = None
            self.branches_covered = min(
                self.branches_total,
                max(self.branches_covered, branches_covered),
            )


@dataclass
class ClassRecord:
    """Merged coverage record for a normalized source file/class."""

    package_name: str
    class_name: str
    filename: str
    lines: dict[int, LineRecord] = field(default_factory=dict)


@dataclass(frozen=True)
class CoverageSummary:
    """Aggregate coverage metrics computed from a Cobertura XML report."""

    lines_valid: int
    lines_covered: int
    line_rate: float
    branches_valid: int
    branches_covered: int
    branch_rate: float
    files_merged: int
    input_reports: int

    @property
    def line_coverage_pct(self) -> float:
        """Line coverage expressed as 0-100 percentage."""
        return round(self.line_rate * 100.0, 2)

    @property
    def branch_coverage_pct(self) -> float:
        """Branch coverage expressed as 0-100 percentage."""
        return round(self.branch_rate * 100.0, 2)


def normalize_source_path(raw_path: str) -> str:
    """Normalize Windows and POSIX coverage paths to a canonical POSIX relative key."""
    normalized = raw_path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _parse_condition_coverage(value: str | None) -> tuple[int, int]:
    if not value:
        return 0, 0
    match = _BRANCH_COV_RE.search(value)
    if not match:
        return 0, 0
    return int(match.group(1)), int(match.group(2))


def _safe_int(value: str | None, default: int = 0) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _safe_float(value: str | None, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def read_cobertura_summary(path: Path) -> CoverageSummary:
    """Read summary line and branch coverage rates from a Cobertura XML file."""
    root = parse_xml_file_safely(path)
    if root.tag != "coverage":
        msg = f"Expected <coverage> root element in '{path}', got <{root.tag}>"
        raise ValueError(msg)

    lines_valid = _safe_int(root.attrib.get("lines-valid"))
    lines_covered = _safe_int(root.attrib.get("lines-covered"))
    branches_valid = _safe_int(root.attrib.get("branches-valid"))
    branches_covered = _safe_int(root.attrib.get("branches-covered"))

    if lines_valid > 0:
        line_rate = lines_covered / lines_valid
    else:
        line_rate = _safe_float(root.attrib.get("line-rate"), 0.0)

    if branches_valid > 0:
        branch_rate = branches_covered / branches_valid
    else:
        branch_rate = _safe_float(root.attrib.get("branch-rate"), 1.0 if lines_valid > 0 else 0.0)

    class_count = len(root.findall(".//class"))
    return CoverageSummary(
        lines_valid=lines_valid,
        lines_covered=lines_covered,
        line_rate=round(line_rate, 6),
        branches_valid=branches_valid,
        branches_covered=branches_covered,
        branch_rate=round(branch_rate, 6),
        files_merged=class_count,
        input_reports=1,
    )


def merge_cobertura_files(
    input_paths: list[Path],
    output_path: Path,
) -> CoverageSummary:
    """Merge multiple Cobertura XML files into one normalized, accurately aggregated XML."""
    if not input_paths:
        msg = "At least one Cobertura XML input file is required for coverage merge"
        raise ValueError(msg)

    sources: set[str] = set()
    classes_by_key: dict[tuple[str, str], ClassRecord] = {}

    for path in input_paths:
        root = parse_xml_file_safely(path)
        if root.tag != "coverage":
            msg = f"Invalid Cobertura file '{path}': root element is <{root.tag}>"
            raise ValueError(msg)

        for src_elem in root.findall("./sources/source"):
            if src_elem.text and src_elem.text.strip():
                sources.add(normalize_source_path(src_elem.text))

        for pkg_elem in root.findall("./packages/package"):
            pkg_name = pkg_elem.attrib.get("name", ".")
            for cls_elem in pkg_elem.findall("./classes/class"):
                raw_filename = cls_elem.attrib.get("filename", "")
                norm_filename = normalize_source_path(raw_filename)
                cls_name = cls_elem.attrib.get("name", norm_filename)
                key = (pkg_name, norm_filename)

                record = classes_by_key.get(key)
                if record is None:
                    record = ClassRecord(
                        package_name=pkg_name,
                        class_name=cls_name,
                        filename=norm_filename,
                    )
                    classes_by_key[key] = record

                for line_elem in cls_elem.findall("./lines/line"):
                    line_num = _safe_int(line_elem.attrib.get("number"), -1)
                    if line_num < 0:
                        continue
                    hits = _safe_int(line_elem.attrib.get("hits"), 0)
                    is_branch = line_elem.attrib.get("branch", "false").lower() == "true"
                    br_cov, br_tot = _parse_condition_coverage(
                        line_elem.attrib.get("condition-coverage")
                    )
                    raw_missing = line_elem.attrib.get("missing-branches")
                    missing_set: set[str] | None = None
                    if raw_missing is not None:
                        missing_set = {
                            token.strip() for token in raw_missing.split(",") if token.strip()
                        }

                    line_rec = record.lines.get(line_num)
                    if line_rec is None:
                        line_rec = LineRecord(number=line_num)
                        record.lines[line_num] = line_rec

                    line_rec.merge_from(
                        hits=hits,
                        is_branch=is_branch,
                        branches_total=br_tot,
                        branches_covered=br_cov,
                        missing_branches=missing_set,
                    )

    packages_grouped: dict[str, list[ClassRecord]] = {}
    for record in classes_by_key.values():
        packages_grouped.setdefault(record.package_name, []).append(record)

    total_lines_valid = 0
    total_lines_covered = 0
    total_branches_valid = 0
    total_branches_covered = 0

    cov_root = ET.Element(
        "coverage",
        attrib={
            "version": "7.6.0",
            "timestamp": str(int(time.time() * 1000)),
        },
    )

    sources_el = ET.SubElement(cov_root, "sources")
    for src in sorted(sources) or ["src"]:
        s_el = ET.SubElement(sources_el, "source")
        s_el.text = src

    packages_el = ET.SubElement(cov_root, "packages")

    for pkg_name in sorted(packages_grouped):
        pkg_classes = sorted(packages_grouped[pkg_name], key=lambda c: c.filename)
        pkg_lv = 0
        pkg_lc = 0
        pkg_bv = 0
        pkg_bc = 0

        pkg_el = ET.SubElement(packages_el, "package", attrib={"name": pkg_name})
        classes_el = ET.SubElement(pkg_el, "classes")

        for cls_rec in pkg_classes:
            cls_lv = len(cls_rec.lines)
            cls_lc = sum(1 for ln in cls_rec.lines.values() if ln.hits > 0)
            cls_bv = sum(ln.branches_total for ln in cls_rec.lines.values() if ln.is_branch)
            cls_bc = sum(ln.branches_covered for ln in cls_rec.lines.values() if ln.is_branch)

            cls_lr = (cls_lc / cls_lv) if cls_lv > 0 else 1.0
            cls_br = (cls_bc / cls_bv) if cls_bv > 0 else 1.0

            cls_el = ET.SubElement(
                classes_el,
                "class",
                attrib={
                    "name": cls_rec.class_name,
                    "filename": cls_rec.filename,
                    "complexity": "0",
                    "line-rate": f"{cls_lr:.6f}",
                    "branch-rate": f"{cls_br:.6f}",
                },
            )
            ET.SubElement(cls_el, "methods")
            lines_el = ET.SubElement(cls_el, "lines")

            for line_num in sorted(cls_rec.lines):
                ln = cls_rec.lines[line_num]
                attrib: dict[str, str] = {
                    "number": str(ln.number),
                    "hits": str(ln.hits),
                }
                if ln.is_branch and ln.branches_total > 0:
                    pct = round((ln.branches_covered / ln.branches_total) * 100.0)
                    attrib["branch"] = "true"
                    attrib["condition-coverage"] = (
                        f"{pct}% ({ln.branches_covered}/{ln.branches_total})"
                    )
                    if ln.missing_branches:
                        attrib["missing-branches"] = ",".join(sorted(ln.missing_branches))
                ET.SubElement(lines_el, "line", attrib=attrib)

            pkg_lv += cls_lv
            pkg_lc += cls_lc
            pkg_bv += cls_bv
            pkg_bc += cls_bc

        pkg_lr = (pkg_lc / pkg_lv) if pkg_lv > 0 else 1.0
        pkg_br = (pkg_bc / pkg_bv) if pkg_bv > 0 else 1.0
        pkg_el.attrib["line-rate"] = f"{pkg_lr:.6f}"
        pkg_el.attrib["branch-rate"] = f"{pkg_br:.6f}"
        pkg_el.attrib["complexity"] = "0"

        total_lines_valid += pkg_lv
        total_lines_covered += pkg_lc
        total_branches_valid += pkg_bv
        total_branches_covered += pkg_bc

    overall_lr = (total_lines_covered / total_lines_valid) if total_lines_valid > 0 else 0.0
    overall_br = (
        (total_branches_covered / total_branches_valid)
        if total_branches_valid > 0
        else (1.0 if total_lines_valid > 0 else 0.0)
    )

    cov_root.attrib["lines-valid"] = str(total_lines_valid)
    cov_root.attrib["lines-covered"] = str(total_lines_covered)
    cov_root.attrib["line-rate"] = f"{overall_lr:.6f}"
    cov_root.attrib["branches-valid"] = str(total_branches_valid)
    cov_root.attrib["branches-covered"] = str(total_branches_covered)
    cov_root.attrib["branch-rate"] = f"{overall_br:.6f}"
    cov_root.attrib["complexity"] = "0"

    ET.indent(cov_root, space="  ")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    xml_text = '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(
        cov_root,
        encoding="unicode",
    )
    output_path.write_text(xml_text + "\n", encoding="utf-8")

    return CoverageSummary(
        lines_valid=total_lines_valid,
        lines_covered=total_lines_covered,
        line_rate=round(overall_lr, 6),
        branches_valid=total_branches_valid,
        branches_covered=total_branches_covered,
        branch_rate=round(overall_br, 6),
        files_merged=len(classes_by_key),
        input_reports=len(input_paths),
    )

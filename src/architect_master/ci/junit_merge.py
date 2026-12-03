"""Production JUnit XML test report merger for parallel pytest CI shards."""

from __future__ import annotations

import copy
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TYPE_CHECKING

from architect_master.validation.security import parse_xml_file_safely

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class JUnitSummary:
    """Aggregated test execution counts from one or more JUnit XML files."""

    tests: int
    failures: int
    errors: int
    skipped: int
    time_seconds: float
    suites_merged: int
    input_reports: int

    @property
    def passed(self) -> int:
        """Number of passing test cases."""
        return max(0, self.tests - self.failures - self.errors - self.skipped)

    @property
    def skipped_ratio_pct(self) -> float:
        """Percentage of tests that were skipped."""
        if self.tests <= 0:
            return 0.0
        return round((self.skipped / self.tests) * 100.0, 2)


def _safe_int(value: str | None) -> int:
    if value is None:
        return 0
    try:
        return int(value)
    except ValueError:
        return 0


def _safe_float(value: str | None) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _extract_testsuites(root: ET.Element, source_name: str) -> list[ET.Element]:
    """Handle both <testsuites> containers and standalone <testsuite> root elements."""
    if root.tag == "testsuite":
        return [root]
    if root.tag == "testsuites":
        return list(root.findall("./testsuite"))
    msg = f"Invalid JUnit XML root <{root.tag}> in '{source_name}'"
    raise ValueError(msg)


def _recompute_suite_counts(suite: ET.Element) -> tuple[int, int, int, int, float]:
    """Recompute exact counts from <testcase> nodes (falling back to attributes if empty)."""
    cases = list(suite.findall("./testcase"))
    if not cases:
        return (
            _safe_int(suite.attrib.get("tests")),
            _safe_int(suite.attrib.get("failures")),
            _safe_int(suite.attrib.get("errors")),
            _safe_int(suite.attrib.get("skipped")),
            _safe_float(suite.attrib.get("time")),
        )

    tests = len(cases)
    failures = sum(1 for c in cases if c.find("failure") is not None)
    errors = sum(1 for c in cases if c.find("error") is not None)
    skipped = sum(1 for c in cases if c.find("skipped") is not None)
    duration = sum(_safe_float(c.attrib.get("time")) for c in cases)
    if duration == 0.0:
        duration = _safe_float(suite.attrib.get("time"))
    return tests, failures, errors, skipped, duration


def read_junit_summary(path: Path) -> JUnitSummary:
    """Parse a JUnit XML file and return exact aggregated test counts."""
    root = parse_xml_file_safely(path)
    suites = _extract_testsuites(root, str(path))

    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    total_time = 0.0

    for suite in suites:
        t, f, e, s, d = _recompute_suite_counts(suite)
        total_tests += t
        total_failures += f
        total_errors += e
        total_skipped += s
        total_time += d

    return JUnitSummary(
        tests=total_tests,
        failures=total_failures,
        errors=total_errors,
        skipped=total_skipped,
        time_seconds=round(total_time, 4),
        suites_merged=len(suites),
        input_reports=1,
    )


def merge_junit_files(
    input_paths: list[Path],
    output_path: Path,
    *,
    namespace_shards: bool = True,
) -> JUnitSummary:
    """Merge multiple JUnit XML files into one valid unified <testsuites> XML."""
    if not input_paths:
        msg = "At least one JUnit XML input file is required for junit merge"
        raise ValueError(msg)

    merged_root = ET.Element("testsuites", attrib={"name": "architect-master-merged"})

    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    total_time = 0.0
    suites_count = 0

    for path in input_paths:
        root = parse_xml_file_safely(path)
        suites = _extract_testsuites(root, str(path))
        shard_prefix = path.stem

        for suite in suites:
            cloned = copy.deepcopy(suite)
            orig_name = cloned.attrib.get("name", "pytest")
            if namespace_shards and not orig_name.startswith(f"{shard_prefix}:"):
                cloned.attrib["name"] = f"{shard_prefix}:{orig_name}"

            t, f, e, s, d = _recompute_suite_counts(cloned)
            cloned.attrib["tests"] = str(t)
            cloned.attrib["failures"] = str(f)
            cloned.attrib["errors"] = str(e)
            cloned.attrib["skipped"] = str(s)
            cloned.attrib["time"] = f"{d:.4f}"

            merged_root.append(cloned)
            total_tests += t
            total_failures += f
            total_errors += e
            total_skipped += s
            total_time += d
            suites_count += 1

    merged_root.attrib["tests"] = str(total_tests)
    merged_root.attrib["failures"] = str(total_failures)
    merged_root.attrib["errors"] = str(total_errors)
    merged_root.attrib["skipped"] = str(total_skipped)
    merged_root.attrib["time"] = f"{total_time:.4f}"

    ET.indent(merged_root, space="  ")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    xml_text = '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(
        merged_root,
        encoding="unicode",
    )
    output_path.write_text(xml_text + "\n", encoding="utf-8")

    return JUnitSummary(
        tests=total_tests,
        failures=total_failures,
        errors=total_errors,
        skipped=total_skipped,
        time_seconds=round(total_time, 4),
        suites_merged=suites_count,
        input_reports=len(input_paths),
    )

"""Tests for JUnit XML Merge utility."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from architect_master.ci import merge_junit_files, read_junit_summary

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.ci_tools
def test_merge_junit_handles_testsuite_and_testsuites_roots(tmp_path: Path) -> None:
    shard_a = tmp_path / "junit-unit.xml"
    shard_a.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuite name="pytest" tests="2" errors="0" failures="0" skipped="0" time="0.45">
  <testcase classname="tests.test_a" name="test_one" time="0.20"/>
  <testcase classname="tests.test_a" name="test_two" time="0.25"/>
</testsuite>
""",
        encoding="utf-8",
    )

    shard_b = tmp_path / "junit-integration.xml"
    shard_b.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="integration" tests="3" errors="1" failures="1" skipped="1" time="1.10">
    <testcase classname="tests.test_b" name="test_fail" time="0.50">
      <failure message="boom">AssertionError</failure>
    </testcase>
    <testcase classname="tests.test_b" name="test_err" time="0.40">
      <error message="crash">RuntimeError</error>
    </testcase>
    <testcase classname="tests.test_b" name="test_skip" time="0.20">
      <skipped message="not applicable"/>
    </testcase>
  </testsuite>
</testsuites>
""",
        encoding="utf-8",
    )

    out_xml = tmp_path / "merged-junit.xml"
    summary = merge_junit_files([shard_a, shard_b], out_xml)
    assert summary.tests == 5
    assert summary.failures == 1
    assert summary.errors == 1
    assert summary.skipped == 1
    assert summary.passed == 2
    assert summary.suites_merged == 2
    assert summary.skipped_ratio_pct == 20.0

    re_read = read_junit_summary(out_xml)
    assert re_read.tests == 5
    assert re_read.failures == 1
    assert re_read.errors == 1
    assert "junit-unit:pytest" in out_xml.read_text(encoding="utf-8")


@pytest.mark.ci_tools
def test_merge_junit_rejects_empty_and_invalid_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="At least one"):
        merge_junit_files([], tmp_path / "out.xml")

    bad = tmp_path / "bad.xml"
    bad.write_text("<notjunit/>", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JUnit XML root"):
        merge_junit_files([bad], tmp_path / "out.xml")

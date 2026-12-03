"""Tests for Cobertura XML Coverage Merge utility."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from architect_master.ci import (
    merge_cobertura_files,
    normalize_source_path,
    read_cobertura_summary,
)
from architect_master.validation import SecurityError

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.ci_tools
def test_normalize_source_path_handles_windows_and_posix() -> None:
    assert normalize_source_path(r".\src\architect_master\cli.py") == "src/architect_master/cli.py"
    assert normalize_source_path("./src/architect_master/cli.py") == "src/architect_master/cli.py"


@pytest.mark.ci_tools
def test_merge_cobertura_combines_hits_and_branches_across_os(tmp_path: Path) -> None:
    shard_win = tmp_path / "cov-win.xml"
    shard_win.write_text(
        """<?xml version="1.0" ?>
<coverage version="7.6" lines-valid="3" lines-covered="2" line-rate="0.6667" branches-valid="2" branches-covered="1" branch-rate="0.5">
  <sources><source>src</source></sources>
  <packages>
    <package name="architect_master" line-rate="0.6667" branch-rate="0.5">
      <classes>
        <class name="mod.py" filename="architect_master\\mod.py" line-rate="0.6667" branch-rate="0.5">
          <lines>
            <line number="1" hits="2"/>
            <line number="2" hits="1" branch="true" condition-coverage="50% (1/2)" missing-branches="5"/>
            <line number="3" hits="0"/>
          </lines>
        </class>
      </classes>
    </package>
  </packages>
</coverage>
""",
        encoding="utf-8",
    )

    shard_linux = tmp_path / "cov-linux.xml"
    shard_linux.write_text(
        """<?xml version="1.0" ?>
<coverage version="7.6" lines-valid="3" lines-covered="2" line-rate="0.6667" branches-valid="2" branches-covered="1" branch-rate="0.5">
  <sources><source>src</source></sources>
  <packages>
    <package name="architect_master" line-rate="0.6667" branch-rate="0.5">
      <classes>
        <class name="mod.py" filename="./architect_master/mod.py" line-rate="0.6667" branch-rate="0.5">
          <lines>
            <line number="1" hits="3"/>
            <line number="2" hits="1" branch="true" condition-coverage="50% (1/2)" missing-branches="4"/>
            <line number="3" hits="4"/>
          </lines>
        </class>
      </classes>
    </package>
  </packages>
</coverage>
""",
        encoding="utf-8",
    )

    merged_out = tmp_path / "merged" / "coverage.xml"
    summary = merge_cobertura_files([shard_win, shard_linux], merged_out)
    assert summary.files_merged == 1
    assert summary.lines_valid == 3
    assert summary.lines_covered == 3
    assert summary.line_coverage_pct == 100.0
    # Missing branches {5} & {4} == empty -> both branches covered (2/2 = 100%)!
    assert summary.branches_valid == 2
    assert summary.branches_covered == 2
    assert summary.branch_coverage_pct == 100.0

    re_read = read_cobertura_summary(merged_out)
    assert re_read.line_coverage_pct == 100.0
    assert re_read.branch_coverage_pct == 100.0


@pytest.mark.ci_tools
def test_merge_cobertura_rejects_empty_and_xxe(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="At least one"):
        merge_cobertura_files([], tmp_path / "out.xml")

    xxe_file = tmp_path / "evil.xml"
    xxe_file.write_text('<!DOCTYPE x [<!ENTITY a "b">]><coverage/>', encoding="utf-8")
    with pytest.raises(SecurityError, match="DOCTYPE/ENTITY"):
        merge_cobertura_files([xxe_file], tmp_path / "out.xml")

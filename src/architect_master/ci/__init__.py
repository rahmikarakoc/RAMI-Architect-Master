"""CI/CD utility exports."""

from __future__ import annotations

from architect_master.ci.coverage_merge import (
    CoverageSummary,
    merge_cobertura_files,
    normalize_source_path,
    read_cobertura_summary,
)
from architect_master.ci.junit_merge import (
    JUnitSummary,
    merge_junit_files,
    read_junit_summary,
)
from architect_master.ci.pr_comment import PR_COMMENT_MARKER, render_pr_comment
from architect_master.ci.quality_gate import (
    GateCheckResult,
    QualityGateResult,
    evaluate_quality_gate,
)

__all__ = [
    "PR_COMMENT_MARKER",
    "CoverageSummary",
    "GateCheckResult",
    "JUnitSummary",
    "QualityGateResult",
    "evaluate_quality_gate",
    "merge_cobertura_files",
    "merge_junit_files",
    "normalize_source_path",
    "read_cobertura_summary",
    "read_junit_summary",
    "render_pr_comment",
]

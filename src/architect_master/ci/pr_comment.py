"""Automated GitHub Pull Request Quality Gate & Architectural Score comment renderer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from architect_master.models import MasterAuditReport

PR_COMMENT_MARKER = "<!-- architect-master-quality-gate -->"


def _extract_metric(checks: list[dict[str, Any]], check_id: str) -> str:
    for item in checks:
        if item.get("check_id") == check_id:
            return str(item.get("observed", "—"))
    return "—"


def render_pr_comment(
    verdict_data: dict[str, Any],
    audit_report: MasterAuditReport | None = None,
    *,
    base_line_coverage_pct: float | None = None,
) -> str:
    """Render an idempotent Markdown PR comment summarizing Quality Gate & Architectural Scores."""
    passed = bool(verdict_data.get("passed", False))
    status_label = "PASS" if passed else "FAIL"
    checks: list[dict[str, Any]] = list(verdict_data.get("checks", []))

    line_cov_str = _extract_metric(checks, "QG-COV-LINE")
    delta_note = ""
    if base_line_coverage_pct is not None and line_cov_str.endswith("%"):
        try:
            current_cov = float(line_cov_str.rstrip("%"))
            delta = current_cov - base_line_coverage_pct
            sign = "+" if delta >= 0 else ""
            delta_note = f" (`{sign}{delta:.2f}%` vs base)"
        except ValueError:
            delta_note = ""

    lines: list[str] = [
        PR_COMMENT_MARKER,
        f"## Architect-Master Quality Gate: **{status_label}**",
        "",
        (
            f"- **Line Coverage:** `{line_cov_str}`{delta_note} | "
            f"**Branch Coverage:** `{_extract_metric(checks, 'QG-COV-BRANCH')}` | "
            f"**Tests:** `{_extract_metric(checks, 'QG-TEST-COUNT')}` "
            f"(Failures: `{_extract_metric(checks, 'QG-TEST-FAIL')}`, "
            f"Errors: `{_extract_metric(checks, 'QG-TEST-ERR')}`)"
        ),
        "",
        "| Check | Durum | Ölçülen | Eşik |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for chk in checks:
        chk_status = "PASS" if chk.get("passed") else "FAIL"
        lines.append(
            f"| `{chk.get('check_id', '')}` {chk.get('label', '')} | "
            f"**{chk_status}** | `{chk.get('observed', '')}` | `{chk.get('threshold', '')}` |"
        )

    if audit_report is not None:
        comp = audit_report.composite_score
        lines.extend(
            [
                "",
                f"### Mimari Denetim Özeti — {audit_report.project_name}",
                "",
                "| Disiplin | Nihai Skor | Not | Kritik Bulgu |",
                "| :--- | :---: | :---: | :---: |",
                (
                    f"| Mimari | **{comp.architecture_score.final_score:.1f}** | "
                    f"{comp.architecture_score.grade.value} | "
                    f"{comp.architecture_score.critical_findings_count} |"
                ),
                (
                    f"| İç Mimarlık | **{comp.interior_score.final_score:.1f}** | "
                    f"{comp.interior_score.grade.value} | "
                    f"{comp.interior_score.critical_findings_count} |"
                ),
                (
                    f"| Teknik & MEP | **{comp.technical_score.final_score:.1f}** | "
                    f"{comp.technical_score.grade.value} | "
                    f"{comp.technical_score.critical_findings_count} |"
                ),
                (
                    f"| Uygulama | **{comp.construction_score.final_score:.1f}** | "
                    f"{comp.construction_score.grade.value} | "
                    f"{comp.construction_score.critical_findings_count} |"
                ),
                (
                    f"| **Genel Bileşik Skor** | **{comp.overall_score:.1f}** | "
                    f"**{comp.grade.value}** | `{comp.readiness_status}` |"
                ),
            ]
        )

    lines.append("")
    return "\n".join(lines)

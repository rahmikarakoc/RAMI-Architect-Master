"""Production CI/CD Quality Gate evaluator with GitHub Step Summary reporting."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING

from architect_master.ci.coverage_merge import read_cobertura_summary
from architect_master.ci.junit_merge import read_junit_summary
from architect_master.models import MasterAuditReport, QualityGatePolicy, Severity
from architect_master.validation import validate_knowledge_base

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class GateCheckResult:
    """Single pass/fail check inside the Quality Gate evaluation."""

    check_id: str
    label: str
    passed: bool
    observed: str
    threshold: str
    message: str


@dataclass(frozen=True)
class QualityGateResult:
    """Overall Quality Gate verdict and detailed check table."""

    passed: bool
    checks: list[GateCheckResult] = field(default_factory=list)

    def to_json(self) -> str:
        """Serialize Quality Gate result to formatted JSON."""
        return json.dumps(
            {
                "passed": self.passed,
                "failed_count": sum(1 for c in self.checks if not c.passed),
                "total_checks": len(self.checks),
                "checks": [asdict(c) for c in self.checks],
            },
            indent=2,
            ensure_ascii=False,
        )

    def to_markdown_summary(self) -> str:
        """Render a GitHub Actions Step Summary Markdown report."""
        verdict = "PASS" if self.passed else "FAIL"
        lines = [
            f"## Architect-Master Quality Gate: **{verdict}**",
            "",
            "| Check | Durum | Ölçülen | Eşik | Açıklama |",
            "| :--- | :---: | :---: | :---: | :--- |",
        ]
        for chk in self.checks:
            status = "PASS" if chk.passed else "FAIL"
            lines.append(
                f"| `{chk.check_id}` {chk.label} | **{status}** | "
                f"`{chk.observed}` | `{chk.threshold}` | {chk.message} |"
            )
        return "\n".join(lines) + "\n"


def evaluate_quality_gate(
    *,
    policy: QualityGatePolicy,
    coverage_xml: Path | None = None,
    junit_xml: Path | None = None,
    kb_dir: Path | None = None,
    schemas_dir: Path | None = None,
    audit_report_json: Path | None = None,
) -> QualityGateResult:
    """Evaluate all configured CI/CD & architectural quality gate policies."""
    checks: list[GateCheckResult] = []

    if coverage_xml is not None:
        cov = read_cobertura_summary(coverage_xml)
        line_ok = cov.line_coverage_pct >= policy.min_line_coverage_pct
        checks.append(
            GateCheckResult(
                check_id="QG-COV-LINE",
                label="Satır Kapsama (Line Coverage)",
                passed=line_ok,
                observed=f"{cov.line_coverage_pct:.2f}%",
                threshold=f">= {policy.min_line_coverage_pct:.2f}%",
                message=(
                    f"{cov.lines_covered}/{cov.lines_valid} satır kapsandı."
                    if line_ok
                    else "Satır kapsaması minimum eşiğin altında."
                ),
            )
        )
        branch_ok = cov.branch_coverage_pct >= policy.min_branch_coverage_pct
        checks.append(
            GateCheckResult(
                check_id="QG-COV-BRANCH",
                label="Dal Kapsama (Branch Coverage)",
                passed=branch_ok,
                observed=f"{cov.branch_coverage_pct:.2f}%",
                threshold=f">= {policy.min_branch_coverage_pct:.2f}%",
                message=(
                    f"{cov.branches_covered}/{cov.branches_valid} dal kapsandı."
                    if branch_ok
                    else "Dal kapsaması minimum eşiğin altında."
                ),
            )
        )

    if junit_xml is not None:
        junit = read_junit_summary(junit_xml)
        fail_ok = junit.failures <= policy.max_test_failures
        checks.append(
            GateCheckResult(
                check_id="QG-TEST-FAIL",
                label="Test Başarısızlıkları",
                passed=fail_ok,
                observed=str(junit.failures),
                threshold=f"<= {policy.max_test_failures}",
                message="Tüm testler başarılı." if fail_ok else f"{junit.failures} test başarısız.",
            )
        )
        err_ok = junit.errors <= policy.max_test_errors
        checks.append(
            GateCheckResult(
                check_id="QG-TEST-ERR",
                label="Test Hataları (Errors)",
                passed=err_ok,
                observed=str(junit.errors),
                threshold=f"<= {policy.max_test_errors}",
                message="Test çalışma hatası yok." if err_ok else f"{junit.errors} çalışma hatası.",
            )
        )
        min_ok = junit.tests >= policy.min_total_tests
        checks.append(
            GateCheckResult(
                check_id="QG-TEST-COUNT",
                label="Minimum Test Sayısı",
                passed=min_ok,
                observed=str(junit.tests),
                threshold=f">= {policy.min_total_tests}",
                message=f"Toplam {junit.tests} test çalıştırıldı.",
            )
        )
        skip_ok = junit.skipped_ratio_pct <= policy.max_skipped_ratio_pct
        checks.append(
            GateCheckResult(
                check_id="QG-TEST-SKIP",
                label="Atlanan Test Oranı",
                passed=skip_ok,
                observed=f"{junit.skipped_ratio_pct:.2f}%",
                threshold=f"<= {policy.max_skipped_ratio_pct:.2f}%",
                message=f"{junit.skipped}/{junit.tests} test atlandı.",
            )
        )

    if policy.require_kb_valid and kb_dir is not None:
        kb_res = validate_knowledge_base(kb_dir, schemas_dir=schemas_dir)
        checks.append(
            GateCheckResult(
                check_id="QG-YAML-KB",
                label="YAML Knowledge Base Doğrulaması",
                passed=kb_res.valid,
                observed=f"{len(kb_res.errors)} hata",
                threshold="0 hata",
                message=(
                    f"{len(kb_res.checked_files)} YAML dosyası şemaya uygun."
                    if kb_res.valid
                    else "; ".join(kb_res.errors[:3])
                ),
            )
        )

    if audit_report_json is not None:
        report = MasterAuditReport.model_validate_json(
            audit_report_json.read_text(encoding="utf-8")
        )
        arch_s = report.composite_score.architecture_score.final_score
        arch_ok = arch_s >= policy.min_architecture_score
        checks.append(
            GateCheckResult(
                check_id="QG-ARCH-SCORE",
                label="Mimari Skor Eşiği",
                passed=arch_ok,
                observed=f"{arch_s:.1f}",
                threshold=f">= {policy.min_architecture_score:.1f}",
                message=f"Mimari not: {report.composite_score.architecture_score.grade.value}",
            )
        )

        int_s = report.composite_score.interior_score.final_score
        int_ok = int_s >= policy.min_interior_score
        checks.append(
            GateCheckResult(
                check_id="QG-INT-SCORE",
                label="İç Mimarlık Skor Eşiği",
                passed=int_ok,
                observed=f"{int_s:.1f}",
                threshold=f">= {policy.min_interior_score:.1f}",
                message=f"İç mimarlık not: {report.composite_score.interior_score.grade.value}",
            )
        )

        critical_count = sum(
            1
            for rep in report.director_reports.values()
            for f in rep.findings
            if f.severity == Severity.CRITICAL
        )
        crit_ok = critical_count <= policy.max_critical_findings
        checks.append(
            GateCheckResult(
                check_id="QG-CRIT-FINDINGS",
                label="Kritik Mimari Bulgu Limiti",
                passed=crit_ok,
                observed=str(critical_count),
                threshold=f"<= {policy.max_critical_findings}",
                message=(
                    "Kritik mimari engelleyici yok."
                    if crit_ok
                    else f"{critical_count} adet kritik bulgu çözülmeden yayınlanamaz."
                ),
            )
        )

    if not checks:
        checks.append(
            GateCheckResult(
                check_id="QG-INPUT",
                label="Quality Gate Girdi Kontrolü",
                passed=False,
                observed="0 kaynak",
                threshold=">= 1 kaynak",
                message="En az bir coverage, junit, kb veya audit raporu verilmelidir.",
            )
        )

    return QualityGateResult(
        passed=all(chk.passed for chk in checks),
        checks=checks,
    )

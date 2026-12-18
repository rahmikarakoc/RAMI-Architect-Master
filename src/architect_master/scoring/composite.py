"""Composite multi-discipline scoring engine."""

from __future__ import annotations

from typing import TYPE_CHECKING

from architect_master.converters.corona_cycles import clamp
from architect_master.models import (
    TRACKED_INPUT_FIELDS,
    CompositeScore,
    CriterionScore,
    Discipline,
    DisciplineScore,
    Finding,
    ProjectInput,
    ScoreGrade,
    Severity,
)
from architect_master.scoring.architecture_scorer import (
    DEFAULT_PENALTIES,
    evaluate_architecture_score,
)
from architect_master.scoring.interior_scorer import evaluate_interior_score

if TYPE_CHECKING:
    from architect_master.models import ActionItem, ClimateZoneProfile, ScoringWeightsKB

DEFAULT_COMPOSITE_WEIGHTS: dict[str, float] = {
    "architecture": 0.30,
    "interior": 0.25,
    "technical": 0.20,
    "construction": 0.15,
    "visualization": 0.10,
}


def _score_discipline_from_findings(
    discipline: Discipline,
    base_score: float,
    label: str,
    findings: list[Finding],
    penalties: dict[Severity, float],
) -> DisciplineScore:
    relevant = [f for f in findings if f.discipline == discipline]
    penalty = round(min(50.0, sum(penalties.get(f.severity, 0.0) for f in relevant)), 2)
    final = round(clamp(base_score - penalty, 0.0, 100.0), 2)
    return DisciplineScore(
        discipline=discipline,
        raw_weighted_total=round(base_score, 2),
        penalty_points=penalty,
        final_score=final,
        grade=ScoreGrade.from_score(final),
        criteria=[
            CriterionScore(
                criterion_id=f"{discipline.value}_audit",
                label=label,
                weight=1.0,
                raw_score=round(base_score, 2),
                weighted_score=round(base_score, 2),
                rationale=f"{len(relevant)} adet bulgu değerlendirildi (ceza: -{penalty:.1f}).",
            )
        ],
        critical_findings_count=sum(1 for f in relevant if f.severity == Severity.CRITICAL),
        high_findings_count=sum(1 for f in relevant if f.severity == Severity.HIGH),
    )


# Below this confidence a project cannot be more than "revision_required"; at full confidence
# readiness is decided by score and findings alone.
CONDITIONAL_PASS_MIN_CONFIDENCE = 0.75


def compute_data_confidence(project: ProjectInput) -> float:
    """Share of tracked input groups that were measured or supplied rather than assumed."""
    estimated = set(project.estimated_fields) & set(TRACKED_INPUT_FIELDS)
    return round(1.0 - len(estimated) / len(TRACKED_INPUT_FIELDS), 4)


def evaluate_composite_score(
    project: ProjectInput,
    all_findings: list[Finding],
    improvements: list[ActionItem],
    weights_kb: ScoringWeightsKB | None = None,
    climate_profile: ClimateZoneProfile | None = None,
) -> CompositeScore:
    """Compute unified multi-discipline project readiness score."""
    weights = (
        weights_kb.get_composite_weights(project.typology)
        if weights_kb
        else DEFAULT_COMPOSITE_WEIGHTS
    )
    penalties = weights_kb.severity_penalties if weights_kb else DEFAULT_PENALTIES

    arch_score = evaluate_architecture_score(
        project,
        all_findings,
        weights_kb=weights_kb,
        climate_profile=climate_profile,
    )
    int_score = evaluate_interior_score(project, all_findings, weights_kb=weights_kb)

    mep_bonus = 0.0 if project.mep.clash_count > 0 else 4.0
    tech_base = clamp(92.0 + mep_bonus - min(30.0, project.mep.clash_count * 3.0), 40.0, 100.0)
    tech_score = _score_discipline_from_findings(
        Discipline.TECHNICAL,
        tech_base,
        "Teknik & MEP Koordinasyon Skoru",
        all_findings,
        penalties,
    )

    const_base = clamp(
        0.5 * project.construction.detail_completeness_pct
        + (25.0 if project.construction.wet_zone_membrane_layers >= 2 else 10.0)
        + (25.0 if project.construction.site_logistics_planned else 12.0),
        35.0,
        100.0,
    )
    const_score = _score_discipline_from_findings(
        Discipline.CONSTRUCTION,
        const_base,
        "Uygulama & Şantiye Hazırlık Skoru",
        all_findings,
        penalties,
    )

    viz_base = clamp(
        75.0
        + min(15.0, len(project.visualization.target_moods) * 5.0)
        + min(10.0, len(project.visualization.materials_in_scene) * 2.0),
        50.0,
        100.0,
    )
    viz_score = _score_discipline_from_findings(
        Discipline.VISUALIZATION,
        viz_base,
        "Görselleştirme & Sunum Hazırlığı",
        all_findings,
        penalties,
    )

    confidence = compute_data_confidence(project)
    weighted = clamp(
        arch_score.final_score * weights.get("architecture", 0.30)
        + int_score.final_score * weights.get("interior", 0.25)
        + tech_score.final_score * weights.get("technical", 0.20)
        + const_score.final_score * weights.get("construction", 0.15)
        + viz_score.final_score * weights.get("visualization", 0.10),
        0.0,
        100.0,
    )
    # Assumed inputs make every discipline score look better than the evidence supports,
    # so the composite is scaled by data confidence: fully assumed input halves it.
    overall = round(weighted * (0.5 + 0.5 * confidence), 2)

    total_critical = sum(1 for f in all_findings if f.severity == Severity.CRITICAL)
    if total_critical > 0 or overall < 55.0:
        readiness = "blocked"
    elif overall < 72.0:
        readiness = "revision_required"
    elif overall < 85.0:
        readiness = "conditional_pass"
    else:
        readiness = "production_ready"

    if confidence < 1.0 and readiness == "production_ready":
        readiness = "conditional_pass"
    if confidence < CONDITIONAL_PASS_MIN_CONFIDENCE and readiness == "conditional_pass":
        readiness = "revision_required"

    est_gain = sum(item.estimated_score_impact for item in improvements[:5])
    projected = round(clamp(overall + min(est_gain, 100.0 - overall), 0.0, 99.0), 2)

    return CompositeScore(
        overall_score=overall,
        grade=ScoreGrade.from_score(overall),
        readiness_status=readiness,
        architecture_score=arch_score,
        interior_score=int_score,
        technical_score=tech_score,
        construction_score=const_score,
        visualization_score=viz_score,
        projected_score_after_improvements=projected,
        data_confidence=confidence,
        estimated_fields=list(project.estimated_fields),
    )

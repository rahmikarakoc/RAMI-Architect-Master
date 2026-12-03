"""Architecture Score Engine: deterministic weighted architectural quality evaluator."""

from __future__ import annotations

from statistics import mean
from typing import TYPE_CHECKING

from architect_master.converters.corona_cycles import clamp
from architect_master.models import (
    CriterionScore,
    Discipline,
    DisciplineScore,
    Finding,
    ProjectInput,
    ScoreGrade,
    Severity,
)

if TYPE_CHECKING:
    from architect_master.models import ClimateZoneProfile, ScoringWeightsKB


DEFAULT_ARCHITECTURE_WEIGHTS: dict[str, float] = {
    "spatial_efficiency": 0.16,
    "daylight_orientation": 0.16,
    "structural_rationality": 0.16,
    "thermal_envelope": 0.16,
    "life_safety_egress": 0.14,
    "universal_accessibility": 0.10,
    "buildability_detailing": 0.12,
}

DEFAULT_PENALTIES: dict[Severity, float] = {
    Severity.CRITICAL: 12.0,
    Severity.HIGH: 5.0,
    Severity.MEDIUM: 2.0,
    Severity.LOW: 0.5,
    Severity.INFO: 0.0,
}


def _score_spatial_efficiency(project: ProjectInput) -> tuple[float, str]:
    ratio = project.net_area_sqm / project.gross_area_sqm
    if ratio >= 0.80:
        score = 96.0
    elif ratio >= 0.72:
        score = 84.0 + ((ratio - 0.72) / 0.08) * 12.0
    elif ratio >= 0.62:
        score = 65.0 + ((ratio - 0.62) / 0.10) * 19.0
    else:
        score = max(25.0, ratio * 100.0)
    return round(score, 2), f"Net/brüt alan verimliliği {ratio:.1%} düzeyinde."


def _score_daylight_orientation(project: ProjectInput) -> tuple[float, str]:
    avg_df = mean(r.daylight_factor_pct for r in project.rooms)
    vent_ratio = sum(1 for r in project.rooms if r.has_natural_ventilation) / len(project.rooms)
    wwr = project.envelope.window_to_wall_ratio
    wwr_score = 100.0 if 0.22 <= wwr <= 0.45 else max(45.0, 100.0 - abs(wwr - 0.34) * 150.0)
    df_score = clamp((avg_df / 3.0) * 100.0, 20.0, 100.0)
    vent_score = vent_ratio * 100.0
    total = 0.45 * df_score + 0.35 * wwr_score + 0.20 * vent_score
    return (
        round(total, 2),
        f"Ortalama gün ışığı faktörü %{avg_df:.2f}, WWR %{wwr * 100:.0f}, "
        f"doğal havalandırma %{vent_ratio * 100:.0f}.",
    )


def _score_structural_rationality(project: ProjectInput) -> tuple[float, str]:
    grid_score = project.structure.grid_regularity_score * 100.0
    span_ratio = (project.structure.max_span_m * 1000.0) / project.structure.slab_thickness_mm
    span_score = 98.0 if span_ratio <= 28.0 else max(35.0, 98.0 - (span_ratio - 28.0) * 4.0)
    seismic_score = 100.0 if project.structure.seismic_zone_compliant else 20.0
    cover_score = 100.0 if project.structure.concrete_cover_mm >= 30.0 else 60.0
    total = 0.35 * grid_score + 0.30 * span_score + 0.25 * seismic_score + 0.10 * cover_score
    seismic_txt = "evet" if project.structure.seismic_zone_compliant else "hayır"
    return (
        round(total, 2),
        f"Aks düzenliliği {project.structure.grid_regularity_score:.2f}, "
        f"L/d={span_ratio:.1f}, deprem uyumu={seismic_txt}.",
    )


def _score_thermal_envelope(
    project: ProjectInput,
    climate_profile: ClimateZoneProfile | None = None,
) -> tuple[float, str]:
    wall_target = climate_profile.wall_u_max * 0.78 if climate_profile else 0.28
    roof_target = climate_profile.roof_u_max * 0.78 if climate_profile else 0.20
    glaz_target = climate_profile.glazing_u_max * 0.85 if climate_profile else 1.40
    wall_s = clamp(
        100.0 - max(0.0, project.envelope.wall_u_value - wall_target) * 110.0, 25.0, 100.0
    )
    roof_s = clamp(
        100.0 - max(0.0, project.envelope.roof_u_value - roof_target) * 120.0, 25.0, 100.0
    )
    glaz_s = clamp(
        100.0 - max(0.0, project.envelope.glazing_u_value - glaz_target) * 40.0, 25.0, 100.0
    )
    bridge_s = 100.0 if project.envelope.thermal_bridge_detailed else 50.0
    wp_s = 100.0 if project.envelope.waterproofing_continuous else 35.0
    total = 0.25 * wall_s + 0.25 * roof_s + 0.20 * glaz_s + 0.15 * bridge_s + 0.15 * wp_s
    zone_note = f" ({climate_profile.label})" if climate_profile else ""
    return (
        round(total, 2),
        f"Duvar U={project.envelope.wall_u_value:.2f}, Çatı U={project.envelope.roof_u_value:.2f}, "
        f"Cam U={project.envelope.glazing_u_value:.2f} W/m²K{zone_note}.",
    )


def _score_life_safety(project: ProjectInput) -> tuple[float, str]:
    egress_s = clamp(
        100.0 - max(0.0, project.safety.max_egress_distance_m - 25.0) * 4.5, 20.0, 100.0
    )
    corridor_s = 100.0 if project.safety.corridor_clear_width_m >= 1.2 else 60.0
    stair_s = 100.0 if project.safety.stair_clear_width_m >= 1.2 else 55.0
    firestop_s = 100.0 if project.safety.fire_stopping_detailed else 45.0
    total = 0.35 * egress_s + 0.25 * corridor_s + 0.20 * stair_s + 0.20 * firestop_s
    return (
        round(total, 2),
        f"Kaçış mesafesi {project.safety.max_egress_distance_m:.1f} m, "
        f"koridor {project.safety.corridor_clear_width_m:.2f} m, "
        f"merdiven {project.safety.stair_clear_width_m:.2f} m.",
    )


def _score_accessibility(project: ProjectInput) -> tuple[float, str]:
    ramp_s = (
        100.0
        if project.safety.ramp_slope_pct <= 8.0
        else max(30.0, 100.0 - (project.safety.ramp_slope_pct - 8.0) * 10.0)
    )
    door_s = 100.0 if project.safety.door_clear_width_m >= 0.90 else 55.0
    turn_s = 100.0 if project.safety.wheelchair_turning_diameter_m >= 1.50 else 50.0
    total = 0.40 * ramp_s + 0.30 * door_s + 0.30 * turn_s
    return (
        round(total, 2),
        f"Rampa eğimi %{project.safety.ramp_slope_pct:.1f}, "
        f"kapı net genişliği {project.safety.door_clear_width_m:.2f} m, "
        f"dönüş çapı {project.safety.wheelchair_turning_diameter_m:.2f} m.",
    )


def _score_buildability(project: ProjectInput) -> tuple[float, str]:
    detail_s = project.construction.detail_completeness_pct
    membrane_s = 100.0 if project.construction.wet_zone_membrane_layers >= 2 else 55.0
    slope_s = 100.0 if project.construction.drainage_slope_pct >= 1.5 else 60.0
    logistics_s = 100.0 if project.construction.site_logistics_planned else 55.0
    total = 0.45 * detail_s + 0.20 * membrane_s + 0.15 * slope_s + 0.20 * logistics_s
    layers = project.construction.wet_zone_membrane_layers
    return (
        round(total, 2),
        f"Detay tamlığı %{detail_s:.0f}, membran kat sayısı {layers}, "
        f"drenaj eğimi %{project.construction.drainage_slope_pct:.1f}.",
    )


def evaluate_architecture_score(
    project: ProjectInput,
    findings: list[Finding],
    weights_kb: ScoringWeightsKB | None = None,
    climate_profile: ClimateZoneProfile | None = None,
) -> DisciplineScore:
    """Compute the deterministic Architecture Score (0-100) with critical finding penalties."""
    weights = (
        weights_kb.get_architecture_weights(project.typology)
        if weights_kb
        else DEFAULT_ARCHITECTURE_WEIGHTS
    )
    penalties = weights_kb.severity_penalties if weights_kb else DEFAULT_PENALTIES

    evaluators: dict[str, tuple[str, tuple[float, str]]] = {
        "spatial_efficiency": ("Mekânsal Verimlilik", _score_spatial_efficiency(project)),
        "daylight_orientation": ("Gün Işığı & Yönlenme", _score_daylight_orientation(project)),
        "structural_rationality": (
            "Taşıyıcı Sistem Rasyonalitesi",
            _score_structural_rationality(project),
        ),
        "thermal_envelope": (
            "Isı Kabuğu & Yalıtım",
            _score_thermal_envelope(project, climate_profile=climate_profile),
        ),
        "life_safety_egress": ("Yangın & Kaçış Güvenliği", _score_life_safety(project)),
        "universal_accessibility": ("Evrensel Erişilebilirlik", _score_accessibility(project)),
        "buildability_detailing": (
            "Uygulanabilirlik & Detay Kalitesi",
            _score_buildability(project),
        ),
    }

    criteria: list[CriterionScore] = []
    raw_total = 0.0
    for key, (label, (raw_score, rationale)) in evaluators.items():
        w = weights.get(key, DEFAULT_ARCHITECTURE_WEIGHTS[key])
        weighted = round(raw_score * w, 3)
        raw_total += weighted
        criteria.append(
            CriterionScore(
                criterion_id=key,
                label=label,
                weight=w,
                raw_score=raw_score,
                weighted_score=weighted,
                rationale=rationale,
            )
        )

    arch_disciplines = {
        Discipline.CHIEF_ARCHITECT,
        Discipline.TECHNICAL,
        Discipline.CONSTRUCTION,
    }
    relevant = [f for f in findings if f.discipline in arch_disciplines]
    penalty_points = round(
        min(45.0, sum(penalties.get(f.severity, 0.0) for f in relevant)),
        2,
    )
    final_score = round(clamp(raw_total - penalty_points, 0.0, 100.0), 2)

    return DisciplineScore(
        discipline=Discipline.CHIEF_ARCHITECT,
        raw_weighted_total=round(clamp(raw_total, 0.0, 100.0), 2),
        penalty_points=penalty_points,
        final_score=final_score,
        grade=ScoreGrade.from_score(final_score),
        criteria=criteria,
        critical_findings_count=sum(1 for f in relevant if f.severity == Severity.CRITICAL),
        high_findings_count=sum(1 for f in relevant if f.severity == Severity.HIGH),
    )

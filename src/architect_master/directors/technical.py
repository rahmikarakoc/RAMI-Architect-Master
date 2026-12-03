"""Technical Director: structural grid, MEP coordination, envelope U-values, fire & access."""

from __future__ import annotations

from architect_master.directors.base import (
    BaseDirector,
    evaluate_ruleset,
    findings_to_action_items,
)
from architect_master.models import (
    DirectorReport,
    Discipline,
    Finding,
    ProjectInput,
    RuleDefinition,
    Severity,
)


class TechnicalDirector(BaseDirector):
    """Audits structural rationality, MEP clash status, thermal envelope, egress & access."""

    discipline = Discipline.TECHNICAL

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Evaluate technical architecture, building physics, MEP, and code compliance."""
        metrics: dict[str, float | bool | str] = {
            "max_span_m": project.structure.max_span_m,
            "grid_regularity_score": project.structure.grid_regularity_score,
            "seismic_zone_compliant": project.structure.seismic_zone_compliant,
            "slab_thickness_mm": project.structure.slab_thickness_mm,
            "concrete_cover_mm": project.structure.concrete_cover_mm,
            "wall_u_value": project.envelope.wall_u_value,
            "roof_u_value": project.envelope.roof_u_value,
            "glazing_u_value": project.envelope.glazing_u_value,
            "window_to_wall_ratio": project.envelope.window_to_wall_ratio,
            "thermal_bridge_detailed": project.envelope.thermal_bridge_detailed,
            "ceiling_plenum_mm": project.mep.ceiling_plenum_mm,
            "wet_areas_stacked": project.mep.wet_areas_stacked,
            "shaft_coordination_verified": project.mep.shaft_coordination_verified,
            "clash_count": float(project.mep.clash_count),
            "max_egress_distance_m": project.safety.max_egress_distance_m,
            "corridor_clear_width_m": project.safety.corridor_clear_width_m,
            "stair_clear_width_m": project.safety.stair_clear_width_m,
            "door_clear_width_m": project.safety.door_clear_width_m,
            "ramp_slope_pct": project.safety.ramp_slope_pct,
            "wheelchair_turning_diameter_m": project.safety.wheelchair_turning_diameter_m,
            "fire_stopping_detailed": project.safety.fire_stopping_detailed,
        }

        active_rules = [
            r
            for r in (rules or [])
            if r.discipline in {Discipline.TECHNICAL, Discipline.CHIEF_ARCHITECT}
        ]
        findings: list[Finding] = evaluate_ruleset(active_rules, metrics, project)

        if project.mep.clash_count > 0:
            findings.append(
                Finding(
                    rule_id="TECH-901",
                    discipline=Discipline.TECHNICAL,
                    severity=Severity.CRITICAL if project.mep.clash_count >= 5 else Severity.HIGH,
                    title=f"BIM/MEP çakışması mevcut ({project.mep.clash_count} adet)",
                    description=(
                        f"Taşıyıcı sistem ve mekanik/elektrik tesisat arasında "
                        f"{project.mep.clash_count} adet çözülmemiş çakışma tespit edildi."
                    ),
                    recommendation=(
                        "Navisworks/Solibri veya IFC çakışma matrisi ile kanal, boru ve kiriş "
                        "geçişlerini şantiye öncesi sıfır çakışmaya (0 clash) indirin."
                    ),
                    metric_name="clash_count",
                    observed_value=project.mep.clash_count,
                    expected_value="== 0",
                )
            )

        if not project.structure.seismic_zone_compliant:
            findings.append(
                Finding(
                    rule_id="TECH-902",
                    discipline=Discipline.TECHNICAL,
                    severity=Severity.CRITICAL,
                    title="Deprem yönetmeliği (TBDY 2018) uyumu doğrulanmadı",
                    description=(
                        "Taşıyıcı sistemin güncel deprem yönetmeliğine uyumu işaretlenmemiş."
                    ),
                    recommendation=(
                        "TBDY 2018 uyarınca perde/çerçeve süneklik düzeyi, yumuşak kat ve "
                        "burulma düzensizliği kontrollerini statik mühendisle onaylatın."
                    ),
                    metric_name="seismic_zone_compliant",
                    observed_value="False",
                    expected_value="True",
                )
            )

        summary = (
            f"Teknik Direktör değerlendirmesi tamamlandı: maks açıklık "
            f"{project.structure.max_span_m:.1f} m, duvar "
            f"U={project.envelope.wall_u_value:.2f} W/m²K, MEP "
            f"çakışma={project.mep.clash_count}, toplam {len(findings)} teknik bulgu."
        )
        return DirectorReport(
            discipline=Discipline.TECHNICAL,
            executive_summary=summary,
            findings=findings,
            improvements=findings_to_action_items(findings),
            metrics={
                "max_span_m": project.structure.max_span_m,
                "wall_u_value": project.envelope.wall_u_value,
                "roof_u_value": project.envelope.roof_u_value,
                "mep_clash_count": project.mep.clash_count,
                "max_egress_distance_m": project.safety.max_egress_distance_m,
            },
        )

"""Construction Director: buildability, waterproofing, joints, sequencing & site risk."""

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


class ConstructionDirector(BaseDirector):
    """Reviews construction detailing, waterproofing, joints, tolerances, and site readiness."""

    discipline = Discipline.CONSTRUCTION

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Audit buildability, waterproofing continuity, expansion joints, and site logistics."""
        needs_expansion_joint = (
            project.construction.building_max_length_m
            > project.construction.expansion_joint_spacing_m
        )
        metrics: dict[str, float | bool | str] = {
            "detail_completeness_pct": project.construction.detail_completeness_pct,
            "wet_zone_membrane_layers": float(project.construction.wet_zone_membrane_layers),
            "drainage_slope_pct": project.construction.drainage_slope_pct,
            "waterproofing_continuous": project.envelope.waterproofing_continuous,
            "thermal_bridge_detailed": project.envelope.thermal_bridge_detailed,
            "site_logistics_planned": project.construction.site_logistics_planned,
            "concrete_cover_mm": project.structure.concrete_cover_mm,
            "expansion_joint_spacing_m": project.construction.expansion_joint_spacing_m,
            "material_lead_time_risk": project.construction.material_lead_time_risk,
        }

        active_rules = [r for r in (rules or []) if r.discipline == Discipline.CONSTRUCTION]
        findings: list[Finding] = evaluate_ruleset(active_rules, metrics, project)

        if needs_expansion_joint:
            findings.append(
                Finding(
                    rule_id="CON-901",
                    discipline=Discipline.CONSTRUCTION,
                    severity=Severity.HIGH,
                    title="Yapı boyu dilatasyon derzi sınırını aşıyor",
                    description=(
                        f"Yapı maksimum boyu ({project.construction.building_max_length_m:.1f} m), "
                        f"tanımlanan dilatasyon aralığını "
                        f"({project.construction.expansion_joint_spacing_m:.1f} m) aşıyor."
                    ),
                    recommendation=(
                        "Çift kolonlu taşıyıcı dilatasyon derzi ve su tutucu bant + cephe "
                        "genleşme profili detayını uygulama paftalarına ekleyin."
                    ),
                    metric_name="building_max_length_m",
                    observed_value=project.construction.building_max_length_m,
                    expected_value=f"<= {project.construction.expansion_joint_spacing_m}",
                )
            )

        if project.construction.material_lead_time_risk == "high":
            findings.append(
                Finding(
                    rule_id="CON-902",
                    discipline=Discipline.CONSTRUCTION,
                    severity=Severity.MEDIUM,
                    title="Yüksek malzeme tedarik süresi riski",
                    description=(
                        "İthal cephe doğraması, özel taş veya mekanik ekipman tedarik süresi "
                        "kritik yol (critical path) iş programını tehdit ediyor."
                    ),
                    recommendation=(
                        "Uzun terminli kalemler için erken sipariş (early procurement) paketi "
                        "ve yerli muadil teknik şartnamesi oluşturun."
                    ),
                    metric_name="material_lead_time_risk",
                    observed_value="high",
                    expected_value="low|medium",
                )
            )

        summary = (
            f"Uygulama & Şantiye Direktörü incelemesi: detay tamlığı "
            f"%{project.construction.detail_completeness_pct:.0f}, membran "
            f"{project.construction.wet_zone_membrane_layers} kat, drenaj eğimi "
            f"%{project.construction.drainage_slope_pct:.1f}, {len(findings)} bulgu."
        )
        return DirectorReport(
            discipline=Discipline.CONSTRUCTION,
            executive_summary=summary,
            findings=findings,
            improvements=findings_to_action_items(findings),
            metrics={
                "detail_completeness_pct": project.construction.detail_completeness_pct,
                "wet_zone_membrane_layers": project.construction.wet_zone_membrane_layers,
                "drainage_slope_pct": project.construction.drainage_slope_pct,
                "prefabrication_ratio_pct": project.construction.prefabrication_ratio_pct,
                "needs_expansion_joint": needs_expansion_joint,
            },
        )

"""Technical Director: structural grid, MEP coordination, envelope U-values, fire & access."""

from __future__ import annotations

from architect_master.directors.base import (
    BaseDirector,
    evaluate_ruleset,
    findings_to_action_items,
)
from architect_master.models import (
    ClimateZoneProfile,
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
        climate_profile: ClimateZoneProfile | None = None,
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

        if climate_profile is not None:
            if project.envelope.wall_u_value > climate_profile.wall_u_max:
                findings.append(
                    Finding(
                        rule_id="CLIM-001",
                        discipline=Discipline.TECHNICAL,
                        severity=Severity.HIGH,
                        title=(
                            f"TS 825 {climate_profile.label}: "
                            "Dış duvar U değeri bölgesel sınırı aşıyor"
                        ),
                        description=(
                            f"{climate_profile.label} için maksimum duvar U değeri "
                            f"{climate_profile.wall_u_max:.2f} W/m²K iken projede "
                            f"{project.envelope.wall_u_value:.2f} W/m²K tanımlanmış."
                        ),
                        recommendation=(
                            f"{climate_profile.label} koşullarına uygun dış cephe ısı "
                            f"yalıtım kalınlığını artırarak U <= "
                            f"{climate_profile.wall_u_max:.2f} W/m²K değerine inin."
                        ),
                        metric_name="climate_wall_u_value",
                        observed_value=project.envelope.wall_u_value,
                        expected_value=f"<= {climate_profile.wall_u_max:.2f}",
                    )
                )
            if project.envelope.roof_u_value > climate_profile.roof_u_max:
                findings.append(
                    Finding(
                        rule_id="CLIM-002",
                        discipline=Discipline.TECHNICAL,
                        severity=Severity.HIGH,
                        title=(
                            f"TS 825 {climate_profile.label}: Çatı U değeri bölgesel sınırı aşıyor"
                        ),
                        description=(
                            f"{climate_profile.label} için çatı U sınırı "
                            f"{climate_profile.roof_u_max:.2f} W/m²K; mevcut değer "
                            f"{project.envelope.roof_u_value:.2f} W/m²K."
                        ),
                        recommendation=(
                            "Çatı ısı yalıtım kesitini bölgesel TS 825 hedefine göre kalınlaştırın."
                        ),
                        metric_name="climate_roof_u_value",
                        observed_value=project.envelope.roof_u_value,
                        expected_value=f"<= {climate_profile.roof_u_max:.2f}",
                    )
                )
            if project.envelope.glazing_u_value > climate_profile.glazing_u_max:
                findings.append(
                    Finding(
                        rule_id="CLIM-003",
                        discipline=Discipline.TECHNICAL,
                        severity=Severity.MEDIUM,
                        title=(
                            f"TS 825 {climate_profile.label}: "
                            "Cam U değeri bölgesel hedefin üzerinde"
                        ),
                        description=(
                            f"Bölgesel cam U hedefi {climate_profile.glazing_u_max:.2f} W/m²K; "
                            f"mevcut değer {project.envelope.glazing_u_value:.2f} W/m²K."
                        ),
                        recommendation=(
                            "Low-E kaplamalı argon dolgulu çift/üçlü cam sistemine geçin."
                        ),
                        metric_name="climate_glazing_u_value",
                        observed_value=project.envelope.glazing_u_value,
                        expected_value=f"<= {climate_profile.glazing_u_max:.2f}",
                    )
                )
            if project.envelope.shading_factor < climate_profile.min_shading_factor:
                findings.append(
                    Finding(
                        rule_id="CLIM-004",
                        discipline=Discipline.TECHNICAL,
                        severity=Severity.MEDIUM,
                        title=(
                            f"TS 825 {climate_profile.label}: "
                            "Güneş kırıcı / gölgeleme katsayısı yetersiz"
                        ),
                        description=(
                            f"Gölgeleme faktörü {project.envelope.shading_factor:.2f}, "
                            f"bölge minimumu {climate_profile.min_shading_factor:.2f} altında."
                        ),
                        recommendation=(
                            "Güney/batı cephelerinde hareketli güneş kırıcı, derin saçak "
                            "veya düşük g-değerli güneş kontrol camı uygulayın."
                        ),
                        metric_name="climate_shading_factor",
                        observed_value=project.envelope.shading_factor,
                        expected_value=f">= {climate_profile.min_shading_factor:.2f}",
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

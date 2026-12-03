"""Interior Director: ergonomics, spatial flow, daylight, lighting layers, acoustics, materials."""

from __future__ import annotations

from statistics import mean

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


class InteriorDirector(BaseDirector):
    """Evaluates interior architecture quality across all rooms and interior spaces."""

    discipline = Discipline.INTERIOR

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Audit interior ergonomics, lighting hierarchy, acoustics, and materiality."""
        findings: list[Finding] = []
        active_rules = [r for r in (rules or []) if r.discipline == Discipline.INTERIOR]

        for room in project.rooms:
            room_metrics: dict[str, float | bool | str] = {
                "ceiling_height_m": room.ceiling_height_m,
                "circulation_clearance_m": room.circulation_clearance_m,
                "daylight_factor_pct": room.daylight_factor_pct,
                "acoustic_rt60_s": room.acoustic_rt60_s,
                "illuminance_lux": room.illuminance_lux,
                "storage_ratio_pct": room.storage_ratio_pct,
                "has_natural_ventilation": room.has_natural_ventilation,
                "lighting_layer_count": float(len(set(room.lighting_layers))),
            }
            if active_rules:
                findings.extend(
                    evaluate_ruleset(active_rules, room_metrics, project, location=room.name)
                )

            if len(set(room.lighting_layers)) < 2:
                findings.append(
                    Finding(
                        rule_id="INT-901",
                        discipline=Discipline.INTERIOR,
                        severity=Severity.MEDIUM,
                        title=f"'{room.name}' tek katmanlı aydınlatma kullanıyor",
                        description=(
                            f"'{room.name}' mahalinde yalnızca {len(room.lighting_layers)} "
                            "aydınlatma katmanı tanımlı; mekânsal derinlik ve görev ışığı zayıf."
                        ),
                        recommendation=(
                            "Genel (ambient), görev (task) ve vurgu (accent) olmak üzere "
                            "en az 3 katmanlı dimlenebilir 2700K-3000K aydınlatma kurgulayın."
                        ),
                        metric_name="lighting_layer_count",
                        observed_value=len(room.lighting_layers),
                        expected_value=">= 2",
                        location=room.name,
                    )
                )

            if room.window_area_sqm > 0.0:
                glazing_floor_ratio = room.window_area_sqm / room.area_sqm
                if glazing_floor_ratio < 0.10:
                    findings.append(
                        Finding(
                            rule_id="INT-902",
                            discipline=Discipline.INTERIOR,
                            severity=Severity.MEDIUM,
                            title=f"'{room.name}' pencere/döşeme oranı düşük",
                            description=(
                                f"Pencere/döşeme alanı oranı %{glazing_floor_ratio * 100:.1f}; "
                                "doğal gün ışığı derinliği yetersiz kalabilir."
                            ),
                            recommendation=(
                                "Doğrama açıklığını artırın veya açık renk yüksek LRV (%75+) "
                                "tavan/duvar yüzeyleriyle ışığı içeri yansıtın."
                            ),
                            metric_name="window_to_floor_ratio",
                            observed_value=round(glazing_floor_ratio, 3),
                            expected_value=">= 0.10",
                            location=room.name,
                        )
                    )

        avg_clearance = round(mean(r.circulation_clearance_m for r in project.rooms), 2)
        avg_rt60 = round(mean(r.acoustic_rt60_s for r in project.rooms), 2)
        avg_df = round(mean(r.daylight_factor_pct for r in project.rooms), 2)
        avg_lux = round(mean(r.illuminance_lux for r in project.rooms), 1)

        summary = (
            f"İç Mimarlık Direktörü {len(project.rooms)} mahali inceledi: "
            f"ortalama dolaşım açıklığı {avg_clearance:.2f} m, RT60 {avg_rt60:.2f} s, "
            f"gün ışığı faktörü %{avg_df:.2f}, {len(findings)} bulgu tespit edildi."
        )
        return DirectorReport(
            discipline=Discipline.INTERIOR,
            executive_summary=summary,
            findings=findings,
            improvements=findings_to_action_items(findings),
            metrics={
                "room_count": len(project.rooms),
                "avg_circulation_clearance_m": avg_clearance,
                "avg_acoustic_rt60_s": avg_rt60,
                "avg_daylight_factor_pct": avg_df,
                "avg_illuminance_lux": avg_lux,
            },
        )

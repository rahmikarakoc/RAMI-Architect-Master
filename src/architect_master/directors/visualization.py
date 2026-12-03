"""Visualization Director: camera choreography, architectural framing, and mood boards."""

from __future__ import annotations

from architect_master.directors.base import BaseDirector
from architect_master.models import (
    DirectorReport,
    Discipline,
    LightingMood,
    ProjectInput,
    RuleDefinition,
    ShotPlan,
)


class VisualizationDirector(BaseDirector):
    """Plans hero architectural cameras, lenses, lighting moods, and visual narrative."""

    discipline = Discipline.VISUALIZATION

    def build_shot_plan(self, project: ProjectInput) -> list[ShotPlan]:
        """Generate a prioritized architectural photography & render shot list."""
        shots: list[ShotPlan] = [
            ShotPlan(
                shot_id="CAM_01",
                title=f"{project.name} — Ana Cephe Hero Perspektif",
                mood=LightingMood.EXTERIOR_GOLDEN_HOUR,
                camera_lens_mm=28.0,
                framing_notes=(
                    "İki noktalı dikey düzeltmeli (auto vertical tilt) göz hizası 1.55 m kadraj; "
                    "yan güneşle hacim gölgelerini ve malzeme rölyefini vurgula."
                ),
                target_space="Ana Cephe & Giriş Yaklaşımı",
                priority=1,
            ),
            ShotPlan(
                shot_id="CAM_02",
                title=f"{project.name} — Alacakaranlık (Blue Hour) Atmosfer",
                mood=LightingMood.EXTERIOR_BLUE_HOUR,
                camera_lens_mm=32.0,
                framing_notes=(
                    "İç mekân 2700K sıcak ışıkları ile 9000K kobalt gökyüzü dengesi; "
                    "saydamlık ve peyzaj vurgu aydınlatmasını öne çıkar."
                ),
                target_space="Avlu / Bahçe & Cam Cephe",
                priority=1,
            ),
        ]

        sorted_rooms = sorted(project.rooms, key=lambda r: r.area_sqm, reverse=True)
        for idx, room in enumerate(sorted_rooms[:3], start=3):
            shots.append(
                ShotPlan(
                    shot_id=f"CAM_{idx:02d}",
                    title=f"İç Mekân — {room.name} ({room.function})",
                    mood=LightingMood.INTERIOR_DAYLIGHT
                    if idx % 2 == 1
                    else LightingMood.INTERIOR_DUSK,
                    camera_lens_mm=24.0 if room.area_sqm < 30.0 else 35.0,
                    framing_notes=(
                        f"{room.name} ({room.area_sqm:.1f} m², h={room.ceiling_height_m:.2f} m) "
                        "için üçte bir kuralı, ön-orta-arka plan katmanlaması ve doğal ışık aksı."
                    ),
                    target_space=room.name,
                    priority=2,
                )
            )

        shots.append(
            ShotPlan(
                shot_id=f"CAM_{len(shots) + 1:02d}",
                title=f"{project.name} — Kuş Bakışı Vaziyet & Kütle Diyagramı",
                mood=LightingMood.AERIAL_MASTERPLAN,
                camera_lens_mm=50.0,
                framing_notes=(
                    "45° izometrik yaklaşım ile çatı kurgusu, yönlenme ve çevre bağlam ilişkisi."
                ),
                target_space="Vaziyet Planı & Çatı",
                priority=3,
            )
        )
        return shots

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Audit visualization readiness and return shot planning summary."""
        _ = rules
        shots = self.build_shot_plan(project)
        return DirectorReport(
            discipline=Discipline.VISUALIZATION,
            executive_summary=(
                f"Görselleştirme Direktörü {len(shots)} kameralık ana çekim listesi, "
                f"{len(project.visualization.target_moods)} ışık senaryosu ve "
                f"{project.visualization.primary_engine.value.upper()} / "
                f"{project.visualization.secondary_engine.value.upper()} çapraz akışını planladı."
            ),
            findings=[],
            improvements=[],
            metrics={
                "planned_shots": len(shots),
                "primary_engine": project.visualization.primary_engine.value,
                "secondary_engine": project.visualization.secondary_engine.value,
            },
        )

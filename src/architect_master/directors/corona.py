"""Corona Director: 3ds Max + Chaos Corona strategy, LightMix, and MaxScript generation."""

from __future__ import annotations

from architect_master.directors.base import BaseDirector
from architect_master.models import (
    ActionItem,
    CoronaPhysicalMaterial,
    DirectorReport,
    Discipline,
    MaterialPresetsKB,
    ProjectInput,
    RenderEngine,
    RenderRecipesKB,
    RenderStrategy,
    RuleDefinition,
)
from architect_master.recipes import (
    compile_corona_maxscript,
    resolve_recipes_for_engine,
    resolve_scene_materials,
)


class CoronaDirector(BaseDirector):
    """Generates Chaos Corona render strategy, LightMix plan, and executable MaxScript."""

    discipline = Discipline.CORONA

    def build_strategy(
        self,
        project: ProjectInput,
        recipes_kb: RenderRecipesKB,
        materials_kb: MaterialPresetsKB,
    ) -> RenderStrategy:
        """Resolve Corona recipes, calibrate CoronaPhysicalMtl assets, and emit MaxScript."""
        recipes = resolve_recipes_for_engine(
            recipes_kb,
            RenderEngine.CORONA,
            project.visualization.target_moods,
            resolution_preset=project.visualization.resolution_preset,
        )
        raw_materials = resolve_scene_materials(
            materials_kb,
            project.visualization.materials_in_scene,
            RenderEngine.CORONA,
        )
        corona_materials = [m for m in raw_materials if isinstance(m, CoronaPhysicalMaterial)]

        primary_recipe = recipes[0] if recipes else recipes_kb.recipes[0]
        script = compile_corona_maxscript(project.name, primary_recipe, corona_materials)

        checklist = [
            "3ds Max sistem birimini milimetre (mm) ve ekran birimini metre (m) doğrulayın.",
            "Tüm standart/V-Ray malzemeleri CoronaPhysicalMtl PBR akışına dönüştürün.",
            (
                "CoronaCamera üzerinde 'Auto Vertical Tilt' ile iki noktalı mimari "
                "perspektif kilitleyin."
            ),
            "LightMix için Sun, Sky/HDRI, Interior Warm (2700K) ve Accent katmanlarını ayırın.",
            (
                "Corona High Quality Denoiser (%0.65 blend) + ACES OT + "
                "Highlight Compression 2.0 kullanın."
            ),
            "Albedo render elementinde 0.85 üstü aşırı beyaz yüzeyleri kontrol edip kısın.",
        ]
        return RenderStrategy(
            engine=RenderEngine.CORONA,
            recipes=recipes,
            materials_converted=list(corona_materials),
            script_language="maxscript",
            script_filename=f"{project.project_id}_corona_setup.ms",
            generated_script=script,
            optimization_checklist=checklist,
        )

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Produce the Corona Director audit report summary."""
        _ = rules
        mood_list = ", ".join(m.value for m in project.visualization.target_moods)
        improvements = [
            ActionItem(
                priority=2,
                discipline=Discipline.CORONA,
                title="Corona LightMix & ACES OT standardizasyonu",
                action=(
                    "Gündüz/alacakaranlık varyasyonlarını tek render üzerinden üretmek için "
                    "Corona LightMix katmanlarını ve ACES OT ton eşlemesini kilitleyin."
                ),
                estimated_score_impact=3.0,
                related_rule_ids=["COR-001"],
            )
        ]
        return DirectorReport(
            discipline=Discipline.CORONA,
            executive_summary=(
                f"Corona Direktörü {len(project.visualization.target_moods)} atmosfer "
                f"({mood_list}) ve {len(project.visualization.materials_in_scene)} kalibreli "
                "CoronaPhysicalMtl malzeme için 3ds Max üretim stratejisini oluşturdu."
            ),
            findings=[],
            improvements=improvements,
            metrics={
                "target_mood_count": len(project.visualization.target_moods),
                "material_preset_count": len(project.visualization.materials_in_scene),
                "resolution_preset": project.visualization.resolution_preset,
            },
        )

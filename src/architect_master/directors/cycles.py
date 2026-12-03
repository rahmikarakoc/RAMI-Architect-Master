"""Cycles Director: Blender 4.x + Cycles strategy, AgX color pipeline, and bpy generation."""

from __future__ import annotations

from architect_master.directors.base import BaseDirector
from architect_master.models import (
    ActionItem,
    CyclesPrincipledMaterial,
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
    compile_cycles_blender_script,
    resolve_recipes_for_engine,
    resolve_scene_materials,
)


class CyclesDirector(BaseDirector):
    """Generates Blender 4.x Cycles render strategy, AgX settings, and executable bpy script."""

    discipline = Discipline.CYCLES

    def build_strategy(
        self,
        project: ProjectInput,
        recipes_kb: RenderRecipesKB,
        materials_kb: MaterialPresetsKB,
    ) -> RenderStrategy:
        """Resolve Cycles recipes, convert PBR materials, and compile Blender Python script."""
        recipes = resolve_recipes_for_engine(
            recipes_kb,
            RenderEngine.CYCLES,
            project.visualization.target_moods,
            resolution_preset=project.visualization.resolution_preset,
        )
        raw_materials = resolve_scene_materials(
            materials_kb,
            project.visualization.materials_in_scene,
            RenderEngine.CYCLES,
        )
        cycles_materials = [m for m in raw_materials if isinstance(m, CyclesPrincipledMaterial)]

        primary_recipe = recipes[0] if recipes else recipes_kb.recipes[0]
        script = compile_cycles_blender_script(project.name, primary_recipe, cycles_materials)

        checklist = [
            (
                "Blender Color Management altında View Transform='AgX' ve "
                "Look='AgX - Medium High Contrast' seçin."
            ),
            (
                "Cycles Adaptive Sampling (threshold 0.015-0.025) + "
                "OpenImageDenoise (Albedo + Normal) açın."
            ),
            (
                "İç mekân pencere açıklıklarına Light Portal yerleştirerek "
                "dolaylı ışık gürültüsünü azaltın."
            ),
            (
                "Light Tree özelliğini aktif tutun ve cam malzemelerde "
                "Thin Walled / Architectural Glass kullanın."
            ),
            (
                "Mimari düşeyleri korumak için kamera X rotasyonunu 90° kilitleyip "
                "Shift Y ile kadraj ayarlayın."
            ),
            (
                "Compositor üzerinden Cryptomatte (Object/Material) + Mist + "
                "Ambient Occlusion pasları alın."
            ),
        ]
        return RenderStrategy(
            engine=RenderEngine.CYCLES,
            recipes=recipes,
            materials_converted=list(cycles_materials),
            script_language="blender_python",
            script_filename=f"{project.project_id}_cycles_setup.py",
            generated_script=script,
            optimization_checklist=checklist,
        )

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Produce the Cycles Director audit report summary."""
        _ = rules
        mood_list = ", ".join(m.value for m in project.visualization.target_moods)
        improvements = [
            ActionItem(
                priority=2,
                discipline=Discipline.CYCLES,
                title="Blender AgX + OIDN + Light Portal optimizasyonu",
                action=(
                    "Cycles sahnesinde AgX renk yönetimi, OpenImageDenoise (Albedo+Normal) "
                    "ve pencere Light Portal yerleşimi ile render süresini %35 azaltın."
                ),
                estimated_score_impact=3.0,
                related_rule_ids=["CYC-001"],
            )
        ]
        return DirectorReport(
            discipline=Discipline.CYCLES,
            executive_summary=(
                f"Cycles Direktörü {len(project.visualization.target_moods)} sahne modu "
                f"({mood_list}) ve {len(project.visualization.materials_in_scene)} "
                "Principled BSDF v2 malzeme için Blender 4.x üretim betiğini derledi."
            ),
            findings=[],
            improvements=improvements,
            metrics={
                "target_mood_count": len(project.visualization.target_moods),
                "material_preset_count": len(project.visualization.materials_in_scene),
                "resolution_preset": project.visualization.resolution_preset,
            },
        )

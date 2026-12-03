"""Render recipe resolver and executable MaxScript (.ms) / Blender Cycles (.py) compilers."""

from __future__ import annotations

from architect_master.converters import (
    convert_camera,
    convert_light,
    convert_tone_mapping,
    corona_to_cycles_material,
)
from architect_master.models import (
    CoronaPhysicalMaterial,
    CyclesPrincipledMaterial,
    LightingMood,
    MaterialPresetsKB,
    RenderEngine,
    RenderRecipe,
    RenderRecipesKB,
)
from architect_master.validation.security import escape_maxscript_string, escape_python_string

RESOLUTION_PRESETS: dict[str, tuple[int, int]] = {
    "preview": (1280, 720),
    "client": (2560, 1440),
    "print_4k": (3840, 2160),
}


def resolve_recipes_for_engine(
    recipes_kb: RenderRecipesKB,
    target_engine: RenderEngine,
    moods: list[LightingMood],
    resolution_preset: str = "client",
) -> list[RenderRecipe]:
    """Select recipes for `moods`, converting from the sibling engine if needed."""
    width, height = RESOLUTION_PRESETS.get(resolution_preset, (2560, 1440))
    by_key: dict[tuple[RenderEngine, LightingMood], RenderRecipe] = {
        (r.engine, r.mood): r for r in recipes_kb.recipes
    }

    resolved: list[RenderRecipe] = []
    for mood in moods:
        direct = by_key.get((target_engine, mood))
        if direct is not None:
            resolved.append(
                direct.model_copy(update={"resolution_width": width, "resolution_height": height})
            )
            continue

        sibling_engine = (
            RenderEngine.CYCLES if target_engine == RenderEngine.CORONA else RenderEngine.CORONA
        )
        sibling = by_key.get((sibling_engine, mood))
        if sibling is None:
            continue

        converted = sibling.model_copy(
            update={
                "recipe_id": f"{sibling.recipe_id}_converted_{target_engine.value}",
                "engine": target_engine,
                "resolution_width": width,
                "resolution_height": height,
                "denoiser": (
                    "Corona High Quality"
                    if target_engine == RenderEngine.CORONA
                    else "OpenImageDenoise"
                ),
                "gi_primary": "Path Tracing",
                "gi_secondary": (
                    "UHD Cache" if target_engine == RenderEngine.CORONA else "Light Tree"
                ),
                "tone_mapping": convert_tone_mapping(sibling.tone_mapping, target_engine),
                "lights": [convert_light(light, target_engine) for light in sibling.lights],
                "camera": convert_camera(sibling.camera, target_engine),
            }
        )
        resolved.append(converted)

    return resolved


def resolve_scene_materials(
    material_kb: MaterialPresetsKB,
    material_ids: list[str],
    target_engine: RenderEngine,
) -> list[CoronaPhysicalMaterial | CyclesPrincipledMaterial]:
    """Resolve requested material IDs from KB and convert to target engine."""
    catalog = {entry.material_id: entry.corona for entry in material_kb.materials}
    results: list[CoronaPhysicalMaterial | CyclesPrincipledMaterial] = []
    for mat_id in material_ids:
        corona_mat = catalog.get(mat_id)
        if corona_mat is None:
            continue
        if target_engine == RenderEngine.CORONA:
            results.append(corona_mat.model_copy(deep=True))
        else:
            results.append(corona_to_cycles_material(corona_mat))
    return results


def compile_corona_maxscript(
    project_name: str,
    recipe: RenderRecipe,
    materials: list[CoronaPhysicalMaterial],
) -> str:
    """Generate a production-safe 3ds Max / Chaos Corona MaxScript (.ms) setup file."""
    safe_project = escape_maxscript_string(project_name)
    safe_cam = escape_maxscript_string(recipe.camera.name)
    lines: list[str] = [
        f"-- Architect-Master v1 | Chaos Corona Setup Script ({safe_project})",
        f"-- Recipe: {recipe.recipe_id} | Mood: {recipe.mood.value}",
        "(",
        "    if classOf renderers.current != Corona then (",
        "        renderers.current = Corona()",
        "    )",
        "    local cr = renderers.current",
        f"    renderWidth = {recipe.resolution_width}",
        f"    renderHeight = {recipe.resolution_height}",
        f"    cr.adaptivity_targetError = {recipe.noise_limit_pct:.2f}",
        f"    cr.progressive_passLimit = {recipe.max_samples}",
        f"    cr.gi_primarySolver = 0 -- {escape_maxscript_string(recipe.gi_primary)}",
        f"    cr.gi_secondarySolver = 4 -- {escape_maxscript_string(recipe.gi_secondary)}",
        "    cr.denoise_filterType = 2 -- Corona High Quality Denoiser",
        f"    cr.colorMap_simpleExposure = {recipe.tone_mapping.exposure_ev:.3f}",
        f"    cr.colorMap_highlightCompression = {recipe.tone_mapping.highlight_compression:.2f}",
        f"    cr.colorMap_contrast = {recipe.tone_mapping.contrast:.2f}",
        f"    cr.colorMap_colorTemp = {recipe.tone_mapping.white_balance_kelvin:.1f}",
        "",
        "    -- Physical Camera (Two-Point Vertical Tilt Shift)",
        f'    local cam = CoronaCam name:"{safe_cam}"',
        f"    cam.focalLength = {recipe.camera.focal_length_mm:.2f}",
        f"    cam.filmWidth = {recipe.camera.sensor_width_mm:.2f}",
        f"    cam.fStop = {recipe.camera.f_stop:.2f}",
        f"    cam.shutterSpeed = {1.0 / recipe.camera.shutter_speed_s:.2f}",
        f"    cam.iso = {recipe.camera.iso}",
        f"    cam.autoVerticalTilt = {str(recipe.camera.vertical_tilt_correction).lower()}",
        f"    cam.enableDof = {str(recipe.camera.dof_enabled).lower()}",
        f"    cam.pos = [0, -12000, {recipe.camera.eye_height_m * 1000.0:.1f}]",
        "",
        "    -- Calibrated CoronaPhysicalMtl Library",
    ]

    for idx, mat in enumerate(materials, start=1):
        safe_mat = escape_maxscript_string(mat.name)
        r_255 = round(mat.base_color[0] * 255)
        g_255 = round(mat.base_color[1] * 255)
        b_255 = round(mat.base_color[2] * 255)
        metal_mode = 1 if mat.metalness >= 0.5 else 0
        lines.extend(
            [
                f'    local mat_{idx} = CoronaPhysicalMtl name:"{safe_mat}"',
                f"    mat_{idx}.baseColor = color {r_255} {g_255} {b_255}",
                f"    mat_{idx}.baseLevel = {mat.base_level:.3f}",
                f"    mat_{idx}.metalnessMode = {metal_mode}",
                f"    mat_{idx}.baseRoughness = {mat.roughness:.3f}",
                f"    mat_{idx}.baseIor = {mat.ior:.3f}",
                f"    mat_{idx}.clearcoatAmount = {mat.clearcoat_amount:.3f}",
                f"    mat_{idx}.refractionAmount = {mat.refraction_amount:.3f}",
                f"    mat_{idx}.thinShell = {str(mat.thin_shell).lower()}",
            ]
        )

    lines.extend(
        [
            "",
            "    -- Render Elements & LightMix Setup",
            "    local re = maxOps.GetCurRenderElementMgr()",
            "    re.RemoveAllRenderElements()",
        ]
    )
    for element in recipe.render_elements:
        safe_el = escape_maxscript_string(element)
        lines.append(f'    -- Required Render Element: "{safe_el}"')

    lines.extend(
        [
            f'    format "Architect-Master Corona setup completed for {safe_project}\\n"',
            ")",
        ]
    )
    return "\n".join(lines) + "\n"


def compile_cycles_blender_script(
    project_name: str,
    recipe: RenderRecipe,
    materials: list[CyclesPrincipledMaterial],
) -> str:
    """Generate a production-safe Blender 4.x Cycles Python (`bpy`) setup script."""
    lines: list[str] = [
        '"""Architect-Master v1 | Blender 4.x Cycles Scene Setup Script."""',
        "",
        "from __future__ import annotations",
        "",
        "import math",
        "import bpy",
        "",
        "",
        "def configure_scene() -> None:",
        f"    project_title = {escape_python_string(project_name)}",
        "    scene = bpy.context.scene",
        "    scene.render.engine = 'CYCLES'",
        "    scene.cycles.device = 'GPU'",
        f"    scene.cycles.samples = {recipe.max_samples}",
        "    scene.cycles.use_adaptive_sampling = True",
        f"    scene.cycles.adaptive_threshold = {recipe.noise_limit_pct / 100.0:.4f}",
        "    scene.cycles.use_denoising = True",
        "    scene.cycles.denoiser = 'OPENIMAGEDENOISE'",
        f"    scene.cycles.max_bounces = {recipe.max_bounces}",
        "    scene.cycles.diffuse_bounces = 6",
        "    scene.cycles.glossy_bounces = 6",
        "    scene.cycles.transmission_bounces = 8",
        "    scene.cycles.transparent_max_bounces = 8",
        f"    scene.render.resolution_x = {recipe.resolution_width}",
        f"    scene.render.resolution_y = {recipe.resolution_height}",
        "    scene.render.resolution_percentage = 100",
        "",
        "    # Color Management (AgX)",
        f"    scene.view_settings.view_transform = {escape_python_string(recipe.tone_mapping.color_transform)}",
        f"    scene.view_settings.look = {escape_python_string(recipe.tone_mapping.look)}",
        f"    scene.view_settings.exposure = {recipe.tone_mapping.exposure_ev:.3f}",
        "",
        "    # Camera Setup",
        f"    cam_data = bpy.data.cameras.new(name={escape_python_string(recipe.camera.name)})",
        f"    cam_data.lens = {recipe.camera.focal_length_mm:.2f}",
        f"    cam_data.sensor_width = {recipe.camera.sensor_width_mm:.2f}",
        f"    cam_data.dof.use_dof = {recipe.camera.dof_enabled!r}",
        f"    cam_data.dof.aperture_fstop = {recipe.camera.f_stop:.2f}",
        f"    cam_data.dof.focus_distance = {recipe.camera.focus_distance_m:.2f}",
        "    cam_obj = bpy.data.objects.new(cam_data.name, cam_data)",
        "    scene.collection.objects.link(cam_obj)",
        f"    cam_obj.location = (0.0, -12.0, {recipe.camera.eye_height_m:.2f})",
        "    cam_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)",
        "    scene.camera = cam_obj",
        "",
        "    # Calibrated Principled BSDF v2 Materials",
    ]

    for idx, mat in enumerate(materials, start=1):
        r, g, b = mat.base_color
        er, eg, eb = mat.emission_color
        lines.extend(
            [
                f"    mat_{idx} = bpy.data.materials.new(name={escape_python_string(mat.name)})",
                f"    mat_{idx}.use_nodes = True",
                f"    bsdf_{idx} = mat_{idx}.node_tree.nodes.get('Principled BSDF')",
                f"    if bsdf_{idx} is not None:",
                f"        bsdf_{idx}.inputs['Base Color'].default_value = ({r:.4f}, {g:.4f}, {b:.4f}, 1.0)",
                f"        bsdf_{idx}.inputs['Metallic'].default_value = {mat.metallic:.4f}",
                f"        bsdf_{idx}.inputs['Roughness'].default_value = {mat.roughness:.4f}",
                f"        bsdf_{idx}.inputs['IOR'].default_value = {mat.ior:.4f}",
                f"        bsdf_{idx}.inputs['Coat Weight'].default_value = {mat.coat_weight:.4f}",
                f"        bsdf_{idx}.inputs['Coat Roughness'].default_value = {mat.coat_roughness:.4f}",
                f"        bsdf_{idx}.inputs['Sheen Weight'].default_value = {mat.sheen_weight:.4f}",
                f"        bsdf_{idx}.inputs['Transmission Weight'].default_value = {mat.transmission_weight:.4f}",
                f"        bsdf_{idx}.inputs['Alpha'].default_value = {mat.alpha:.4f}",
                f"        bsdf_{idx}.inputs['Emission Color'].default_value = ({er:.4f}, {eg:.4f}, {eb:.4f}, 1.0)",
                f"        bsdf_{idx}.inputs['Emission Strength'].default_value = {mat.emission_strength:.4f}",
            ]
        )

    lines.extend(
        [
            "",
            '    print(f"Architect-Master Cycles setup completed for {project_title}")',
            "",
            "",
            'if __name__ == "__main__":',
            "    configure_scene()",
        ]
    )
    return "\n".join(lines) + "\n"

"""Unit tests for render recipe resolution and MaxScript / Blender Python compilers."""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

import pytest

from architect_master.models import (
    CoronaPhysicalMaterial,
    CyclesPrincipledMaterial,
    LightingMood,
    MaterialPresetsKB,
    RenderEngine,
    RenderRecipesKB,
)
from architect_master.recipes import (
    compile_corona_maxscript,
    compile_cycles_blender_script,
    resolve_recipes_for_engine,
    resolve_scene_materials,
)
from architect_master.validation import load_and_validate_yaml

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.unit
def test_recipe_resolution_and_cross_engine_fallback(kb_dir: Path) -> None:
    recipes_kb = load_and_validate_yaml(kb_dir / "render_recipes.yaml", RenderRecipesKB)

    # INTERIOR_DUSK is defined for Cycles; requesting it for Corona must auto-convert!
    corona_recipes = resolve_recipes_for_engine(
        recipes_kb,
        RenderEngine.CORONA,
        [LightingMood.EXTERIOR_GOLDEN_HOUR, LightingMood.INTERIOR_DUSK],
        resolution_preset="print_4k",
    )
    assert len(corona_recipes) == 2
    assert all(r.engine == RenderEngine.CORONA for r in corona_recipes)
    assert all(r.resolution_width == 3840 for r in corona_recipes)

    # EXTERIOR_BLUE_HOUR is defined for Corona; requesting it for Cycles must auto-convert!
    cycles_recipes = resolve_recipes_for_engine(
        recipes_kb,
        RenderEngine.CYCLES,
        [LightingMood.EXTERIOR_BLUE_HOUR],
        resolution_preset="preview",
    )
    assert len(cycles_recipes) == 1
    assert cycles_recipes[0].engine == RenderEngine.CYCLES
    assert cycles_recipes[0].tone_mapping.color_transform == "AgX"


@pytest.mark.unit
def test_compile_corona_and_cycles_scripts_are_valid_and_safe(kb_dir: Path) -> None:
    recipes_kb = load_and_validate_yaml(kb_dir / "render_recipes.yaml", RenderRecipesKB)
    materials_kb = load_and_validate_yaml(kb_dir / "material_presets.yaml", MaterialPresetsKB)

    corona_mats = [
        m
        for m in resolve_scene_materials(
            materials_kb, ["travertine_honed", "brushed_brass"], RenderEngine.CORONA
        )
        if isinstance(m, CoronaPhysicalMaterial)
    ]
    cycles_mats = [
        m
        for m in resolve_scene_materials(
            materials_kb, ["travertine_honed", "brushed_brass"], RenderEngine.CYCLES
        )
        if isinstance(m, CyclesPrincipledMaterial)
    ]

    ms_script = compile_corona_maxscript(
        'Villa "Test"; inject',
        recipes_kb.recipes[0],
        corona_mats,
    )
    assert "CoronaPhysicalMtl" in ms_script
    assert "dosCommand" not in ms_script

    py_script = compile_cycles_blender_script(
        'Villa "Test"\nimport os',
        resolve_recipes_for_engine(
            recipes_kb, RenderEngine.CYCLES, [LightingMood.INTERIOR_DAYLIGHT]
        )[0],
        cycles_mats,
    )
    # Must parse as strictly valid Python AST (proving safe string escaping too!)
    ast.parse(py_script)
    assert "OPENIMAGEDENOISE" in py_script
    assert "Principled BSDF" in py_script


@pytest.mark.unit
def test_corona_maxscript_targets_corona_14_api(kb_dir: Path) -> None:
    """Property names were checked live against Corona 14 / 3ds Max 2025 via 3dsmax-mcp."""
    recipes_kb = load_and_validate_yaml(kb_dir / "render_recipes.yaml", RenderRecipesKB)
    materials_kb = load_and_validate_yaml(kb_dir / "material_presets.yaml", MaterialPresetsKB)
    recipe = recipes_kb.recipes[0]
    mats = [
        m
        for m in resolve_scene_materials(
            materials_kb, ["travertine_honed", "low_iron_glass"], RenderEngine.CORONA
        )
        if isinstance(m, CoronaPhysicalMaterial)
    ]
    script = compile_corona_maxscript("Villa", recipe, mats)

    # Pre-Corona-10 / invented names that fail on a live Corona 14 renderer.
    for stale in (
        "gi_primarySolver",
        "gi_secondarySolver",
        "colorMap_simpleExposure",
        "colorMap_highlightCompression",
        "colorMap_contrast",
        "colorMap_colorTemp",
        "filmWidth",
        "thinShell",
        "RemoveAllRenderElements",
    ):
        assert stale not in script, stale

    assert "cr.shading_primarySolver = 1" in script
    assert "cr.shading_secondarySolver = 2" in script
    assert "cr.colorMap_pipeline" in script
    assert "colorMappingOperator_nextOperator" in script
    assert "cam.sensorWidth" in script
    assert "useThinMode = true" in script  # low-iron glass is thin-shell
    assert "meditMaterials[1] = mat_1" in script
    assert "re.AddRenderElement" in script
    assert script.rstrip().endswith(")")
    assert "    summary as string" in script


@pytest.mark.unit
def test_corona_maxscript_rejects_unsafe_render_element_names(kb_dir: Path) -> None:
    recipes_kb = load_and_validate_yaml(kb_dir / "render_recipes.yaml", RenderRecipesKB)
    recipe = recipes_kb.recipes[0]
    bad = recipe.model_copy(update={"render_elements": ['CShading_Albedo"; deleteFile "x']})
    with pytest.raises(ValueError, match="not a valid MaxScript class name"):
        compile_corona_maxscript("Villa", bad, [])

    odd_solver = recipe.model_copy(update={"gi_secondary": "Irradiance Cache"})
    script = compile_corona_maxscript("Villa", odd_solver, [])
    assert "shading_secondarySolver: unknown solver" in script
    assert "cr.shading_secondarySolver =" not in script


@pytest.mark.unit
def test_cycles_script_runs_under_blender_mcp_execute_code(kb_dir: Path) -> None:
    """blender-mcp executes code with __name__ == 'builtins'; a __main__ guard skips setup."""
    recipes_kb = load_and_validate_yaml(kb_dir / "render_recipes.yaml", RenderRecipesKB)
    recipe = resolve_recipes_for_engine(
        recipes_kb, RenderEngine.CYCLES, [LightingMood.INTERIOR_DAYLIGHT]
    )[0]
    script = compile_cycles_blender_script("Villa", recipe, [])

    tree = ast.parse(script)
    assert not any(
        isinstance(node, ast.If) and "__name__" in ast.unparse(node.test) for node in tree.body
    )
    last = tree.body[-1]
    assert isinstance(last, ast.Expr)
    assert ast.unparse(last) == "configure_scene()"

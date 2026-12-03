"""Shared pytest fixtures for Architect-Master v1 test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from architect_master.models import (
    BuildingTypology,
    ConstructionSpec,
    EnvelopeSpec,
    LightingMood,
    MEPSpec,
    ProjectInput,
    RenderEngine,
    RoomSpec,
    SafetyAndAccessSpec,
    StructuralSpec,
    VisualizationPreferences,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def kb_dir() -> Path:
    """Return path to repository YAML knowledge base directory."""
    return REPO_ROOT / "knowledge_base"


@pytest.fixture
def schemas_dir() -> Path:
    """Return path to repository generated JSON schemas directory."""
    return REPO_ROOT / "schemas"


@pytest.fixture
def sample_project() -> ProjectInput:
    """Return a clean, compliant architectural villa ProjectInput."""
    return ProjectInput(
        project_id="villa_test_01",
        name="Test Akdeniz Villası",
        location="Bodrum, Türkiye",
        climate_zone="mediterranean_warm",
        typology=BuildingTypology.VILLA,
        gross_area_sqm=360.0,
        net_area_sqm=295.0,
        floors=2,
        floor_to_floor_height_m=3.5,
        orientation_deg=180.0,
        rooms=[
            RoomSpec(
                name="Ana Salon",
                function="living",
                area_sqm=72.0,
                ceiling_height_m=3.2,
                window_area_sqm=22.0,
                circulation_clearance_m=1.25,
                daylight_factor_pct=3.5,
                acoustic_rt60_s=0.58,
                illuminance_lux=280.0,
                has_natural_ventilation=True,
                lighting_layers=["ambient", "task", "accent"],
                primary_materials=["travertine_honed", "warm_oak_parquet"],
                storage_ratio_pct=10.0,
            ),
            RoomSpec(
                name="Ebeveyn Odası",
                function="bedroom",
                area_sqm=38.0,
                ceiling_height_m=3.0,
                window_area_sqm=10.0,
                circulation_clearance_m=1.05,
                daylight_factor_pct=2.8,
                acoustic_rt60_s=0.50,
                illuminance_lux=240.0,
                has_natural_ventilation=True,
                lighting_layers=["ambient", "task", "accent"],
                primary_materials=["warm_oak_parquet", "boucle_fabric_ivory"],
                storage_ratio_pct=12.0,
            ),
        ],
        structure=StructuralSpec(
            system="Betonarme çerçeve + perde",
            max_span_m=7.0,
            grid_regularity_score=0.92,
            seismic_zone_compliant=True,
            slab_thickness_mm=240.0,
            concrete_cover_mm=40.0,
        ),
        envelope=EnvelopeSpec(
            wall_u_value=0.26,
            roof_u_value=0.19,
            glazing_u_value=1.20,
            window_to_wall_ratio=0.35,
            shading_factor=0.70,
            thermal_bridge_detailed=True,
            waterproofing_continuous=True,
        ),
        mep=MEPSpec(
            ceiling_plenum_mm=340.0,
            wet_areas_stacked=True,
            shaft_coordination_verified=True,
            hvac_system="VRF + HRV",
            clash_count=0,
        ),
        safety=SafetyAndAccessSpec(
            max_egress_distance_m=19.0,
            corridor_clear_width_m=1.35,
            stair_clear_width_m=1.25,
            door_clear_width_m=0.95,
            ramp_slope_pct=6.0,
            wheelchair_turning_diameter_m=1.55,
            fire_stopping_detailed=True,
        ),
        construction=ConstructionSpec(
            expansion_joint_spacing_m=32.0,
            building_max_length_m=26.0,
            detail_completeness_pct=90.0,
            wet_zone_membrane_layers=2,
            drainage_slope_pct=2.0,
            prefabrication_ratio_pct=25.0,
            site_logistics_planned=True,
            material_lead_time_risk="low",
        ),
        visualization=VisualizationPreferences(
            primary_engine=RenderEngine.CORONA,
            secondary_engine=RenderEngine.CYCLES,
            target_moods=[
                LightingMood.EXTERIOR_GOLDEN_HOUR,
                LightingMood.INTERIOR_DAYLIGHT,
                LightingMood.EXTERIOR_BLUE_HOUR,
            ],
            resolution_preset="client",
            language="tr",
            materials_in_scene=[
                "travertine_honed",
                "warm_oak_parquet",
                "low_iron_glass",
                "brushed_brass",
            ],
        ),
    )


@pytest.fixture
def flawed_project(sample_project: ProjectInput) -> ProjectInput:
    """Return a project with intentional critical/high architectural & interior defects."""
    return sample_project.model_copy(
        deep=True,
        update={
            "project_id": "villa_flawed_01",
            "net_area_sqm": 200.0,
            "rooms": [
                RoomSpec(
                    name="Dar Salon",
                    function="living",
                    area_sqm=230.0,
                    ceiling_height_m=3.45,
                    window_area_sqm=12.0,
                    circulation_clearance_m=0.68,
                    daylight_factor_pct=0.9,
                    acoustic_rt60_s=1.25,
                    illuminance_lux=95.0,
                    has_natural_ventilation=False,
                    lighting_layers=["ambient"],
                    primary_materials=["concrete"],
                    storage_ratio_pct=3.0,
                )
            ],
            "structure": StructuralSpec(
                system="Düzensiz çerçeve",
                max_span_m=11.0,
                grid_regularity_score=0.45,
                seismic_zone_compliant=False,
                slab_thickness_mm=160.0,
                concrete_cover_mm=20.0,
            ),
            "envelope": EnvelopeSpec(
                wall_u_value=0.68,
                roof_u_value=0.52,
                glazing_u_value=2.40,
                window_to_wall_ratio=0.72,
                shading_factor=0.15,
                thermal_bridge_detailed=False,
                waterproofing_continuous=False,
            ),
            "mep": MEPSpec(
                ceiling_plenum_mm=140.0,
                wet_areas_stacked=False,
                shaft_coordination_verified=False,
                clash_count=7,
            ),
            "safety": SafetyAndAccessSpec(
                max_egress_distance_m=42.0,
                corridor_clear_width_m=0.95,
                stair_clear_width_m=0.95,
                door_clear_width_m=0.78,
                ramp_slope_pct=12.5,
                wheelchair_turning_diameter_m=1.15,
                fire_stopping_detailed=False,
            ),
            "construction": ConstructionSpec(
                expansion_joint_spacing_m=28.0,
                building_max_length_m=44.0,
                detail_completeness_pct=45.0,
                wet_zone_membrane_layers=1,
                drainage_slope_pct=0.5,
                prefabrication_ratio_pct=5.0,
                site_logistics_planned=False,
                material_lead_time_risk="high",
            ),
        },
    )

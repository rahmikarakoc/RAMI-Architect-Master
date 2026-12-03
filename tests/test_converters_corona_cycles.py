"""Unit tests for Corona <-> Cycles bidirectional PBR, light, camera, and tone converters."""

from __future__ import annotations

import pytest

from architect_master.converters import (
    compute_ev100,
    convert_camera,
    convert_light,
    convert_tone_mapping,
    corona_to_cycles_material,
    cycles_to_corona_material,
    glossiness_to_roughness,
    kelvin_to_linear_rgb,
    roughness_to_glossiness,
)
from architect_master.models import (
    CameraSpec,
    CoronaPhysicalMaterial,
    LightSpec,
    RenderEngine,
    ToneMappingSpec,
)


@pytest.mark.unit
def test_kelvin_to_rgb_warm_vs_cool() -> None:
    warm = kelvin_to_linear_rgb(2700.0)
    cool = kelvin_to_linear_rgb(10000.0)
    assert warm[0] > warm[2]
    assert cool[2] >= cool[0]


@pytest.mark.unit
def test_glossiness_roughness_invertibility() -> None:
    assert glossiness_to_roughness(0.75) == pytest.approx(0.25)
    assert roughness_to_glossiness(0.25) == pytest.approx(0.75)


@pytest.mark.unit
def test_material_bidirectional_roundtrip() -> None:
    corona_mat = CoronaPhysicalMaterial(
        name="MAT_Test_Brass",
        base_color=(0.8, 0.6, 0.3),
        base_level=1.0,
        metalness=1.0,
        roughness=0.25,
        ior=1.52,
        anisotropy=-0.4,
        clearcoat_amount=0.15,
        clearcoat_roughness=0.1,
        sheen_amount=0.05,
        refraction_amount=0.0,
        thin_shell=False,
        sss_fraction=0.1,
        sss_radius_mm=12.0,
        bump_strength=0.3,
        displacement_mm=5.0,
        emission_level=2.0,
        emission_kelvin=3000.0,
    )
    cycles_mat = corona_to_cycles_material(corona_mat)
    assert cycles_mat.metallic == pytest.approx(1.0)
    assert cycles_mat.anisotropic == pytest.approx(0.4)
    assert cycles_mat.anisotropic_rotation == pytest.approx(0.25)
    assert cycles_mat.subsurface_scale_m == pytest.approx(0.012)
    assert cycles_mat.displacement_scale_m == pytest.approx(0.005)
    assert cycles_mat.emission_color[0] > cycles_mat.emission_color[2]

    back_to_corona = cycles_to_corona_material(cycles_mat)
    assert back_to_corona.metalness == pytest.approx(corona_mat.metalness)
    assert back_to_corona.roughness == pytest.approx(corona_mat.roughness)
    assert back_to_corona.anisotropy == pytest.approx(corona_mat.anisotropy)
    assert back_to_corona.displacement_mm == pytest.approx(corona_mat.displacement_mm)


@pytest.mark.unit
def test_light_camera_and_tone_mapping_conversion() -> None:
    sun_corona = LightSpec(
        name="Sun_Key",
        light_type="sun",
        engine=RenderEngine.CORONA,
        intensity=1.0,
        unit="multiplier",
        color_kelvin=4500.0,
    )
    sun_cycles = convert_light(sun_corona, RenderEngine.CYCLES)
    assert sun_cycles.engine == RenderEngine.CYCLES
    assert sun_cycles.unit == "w_per_sqm"
    assert sun_cycles.intensity == pytest.approx(4.5)

    area_corona = LightSpec(
        name="Warm_LED",
        light_type="area",
        engine=RenderEngine.CORONA,
        intensity=956.2,
        unit="lumens",
        color_kelvin=2700.0,
    )
    area_cycles = convert_light(area_corona, RenderEngine.CYCLES)
    assert area_cycles.unit == "watts"
    assert 9.0 <= area_cycles.intensity <= 11.0
    area_back = convert_light(area_cycles, RenderEngine.CORONA)
    assert area_back.unit == "lumens"
    assert area_back.intensity == pytest.approx(956.2, rel=0.02)

    cam_c = CameraSpec(
        name="HeroCam",
        engine=RenderEngine.CORONA,
        f_stop=8.0,
        shutter_speed_s=1.0 / 125.0,
        iso=100,
    )
    assert compute_ev100(8.0, 1.0 / 125.0, 100) == pytest.approx(12.966, abs=0.01)
    cam_cyc = convert_camera(cam_c, RenderEngine.CYCLES)
    assert cam_cyc.engine == RenderEngine.CYCLES
    assert cam_cyc.ev_compensation < 0.0

    tm_corona = ToneMappingSpec(engine=RenderEngine.CORONA, color_transform="ACES OT")
    tm_cycles = convert_tone_mapping(tm_corona, RenderEngine.CYCLES)
    assert tm_cycles.color_transform == "AgX"
    tm_back = convert_tone_mapping(tm_cycles, RenderEngine.CORONA)
    assert tm_back.color_transform == "ACES OT"

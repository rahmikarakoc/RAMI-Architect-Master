"""Bidirectional physically-based converter between Chaos Corona and Blender Cycles."""

from __future__ import annotations

import math

from architect_master.models import (
    CameraSpec,
    CoronaPhysicalMaterial,
    CyclesPrincipledMaterial,
    LightSpec,
    RenderEngine,
    RGBColor,
    ToneMappingSpec,
)

# Radiometric luminous efficacy approximation (lm/W) for architectural LED / tungsten / sky rigs
_DEFAULT_LUMINOUS_EFFICACY_LM_PER_W = 683.0 * 0.14  # ~95.6 lm/W architectural broadband LED
_CORONA_SUN_TO_CYCLES_SUN_STRENGTH = 4.5  # Corona Sun multiplier 1.0 ≈ Cycles Sun 4.5 W/m²


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a floating-point number strictly into [low, high]."""
    return max(low, min(high, value))


def kelvin_to_linear_rgb(kelvin: float) -> RGBColor:
    """Convert blackbody color temperature (1000K-20000K) to normalized linear RGB."""
    temp = clamp(kelvin, 1000.0, 20000.0) / 100.0

    if temp <= 66.0:
        r_srgb = 255.0
        g_srgb = 99.4708025861 * math.log(max(temp, 1.0)) - 161.1195681661
        b_srgb = 0.0 if temp <= 19.0 else 138.5177312231 * math.log(temp - 10.0) - 305.0447927307
    else:
        r_srgb = 329.698727446 * ((temp - 60.0) ** -0.1332047592)
        g_srgb = 288.1221695283 * ((temp - 60.0) ** -0.0755148492)
        b_srgb = 255.0

    def _srgb_to_linear(channel_255: float) -> float:
        c = clamp(channel_255 / 255.0, 0.0, 1.0)
        if c <= 0.04045:
            return round(c / 12.92, 4)
        linear_val: float = float(((c + 0.055) / 1.055) ** 2.4)
        return round(linear_val, 4)

    return (_srgb_to_linear(r_srgb), _srgb_to_linear(g_srgb), _srgb_to_linear(b_srgb))


def glossiness_to_roughness(glossiness: float) -> float:
    """Convert legacy Corona glossiness [0..1] to physically-based roughness [0..1]."""
    return round(clamp(1.0 - glossiness, 0.0, 1.0), 4)


def roughness_to_glossiness(roughness: float) -> float:
    """Convert roughness [0..1] to legacy Corona glossiness [0..1]."""
    return round(clamp(1.0 - roughness, 0.0, 1.0), 4)


def corona_to_cycles_material(material: CoronaPhysicalMaterial) -> CyclesPrincipledMaterial:
    """Convert a Chaos Corona Physical Material to Blender 4.x Cycles Principled BSDF v2."""
    scaled_color: RGBColor = (
        round(clamp(material.base_color[0] * material.base_level, 0.0, 1.0), 4),
        round(clamp(material.base_color[1] * material.base_level, 0.0, 1.0), 4),
        round(clamp(material.base_color[2] * material.base_level, 0.0, 1.0), 4),
    )

    aniso_mag = round(abs(material.anisotropy), 4)
    aniso_rot = 0.25 if material.anisotropy < 0.0 else 0.0

    emission_rgb = (
        kelvin_to_linear_rgb(material.emission_kelvin)
        if material.emission_kelvin is not None
        else material.emission_color
    )

    return CyclesPrincipledMaterial(
        name=material.name,
        base_color=scaled_color,
        metallic=round(material.metalness, 4),
        roughness=round(material.roughness, 4),
        ior=round(material.ior, 4),
        anisotropic=aniso_mag,
        anisotropic_rotation=aniso_rot,
        coat_weight=round(material.clearcoat_amount, 4),
        coat_roughness=round(material.clearcoat_roughness, 4),
        coat_ior=round(material.clearcoat_ior, 4),
        sheen_weight=round(material.sheen_amount, 4),
        sheen_roughness=round(material.sheen_roughness, 4),
        transmission_weight=round(material.refraction_amount, 4),
        thin_walled=material.thin_shell,
        subsurface_weight=round(material.sss_fraction, 4),
        subsurface_scale_m=round(clamp(material.sss_radius_mm / 1000.0, 0.0, 1.0), 5),
        alpha=round(material.opacity, 4),
        normal_strength=round(clamp(material.bump_strength, 0.0, 2.0), 4),
        displacement_scale_m=round(clamp(material.displacement_mm / 1000.0, 0.0, 0.2), 5),
        emission_strength=round(material.emission_level, 4),
        emission_color=emission_rgb,
    )


def cycles_to_corona_material(material: CyclesPrincipledMaterial) -> CoronaPhysicalMaterial:
    """Convert Blender 4.x Cycles Principled BSDF v2 material to Corona Physical Material."""
    aniso_signed = (
        -material.anisotropic
        if 0.2 <= material.anisotropic_rotation <= 0.3
        else material.anisotropic
    )
    return CoronaPhysicalMaterial(
        name=material.name,
        base_color=material.base_color,
        base_level=1.0,
        metalness=round(material.metallic, 4),
        roughness=round(material.roughness, 4),
        ior=round(material.ior, 4),
        anisotropy=round(clamp(aniso_signed, -1.0, 1.0), 4),
        clearcoat_amount=round(material.coat_weight, 4),
        clearcoat_roughness=round(material.coat_roughness, 4),
        clearcoat_ior=round(material.coat_ior, 4),
        sheen_amount=round(material.sheen_weight, 4),
        sheen_roughness=round(material.sheen_roughness, 4),
        refraction_amount=round(material.transmission_weight, 4),
        thin_shell=material.thin_walled,
        sss_fraction=round(material.subsurface_weight, 4),
        sss_radius_mm=round(clamp(material.subsurface_scale_m * 1000.0, 0.0, 1000.0), 3),
        opacity=round(material.alpha, 4),
        bump_strength=round(material.normal_strength, 4),
        displacement_mm=round(clamp(material.displacement_scale_m * 1000.0, 0.0, 200.0), 3),
        emission_level=round(material.emission_strength, 4),
        emission_kelvin=None,
        emission_color=material.emission_color,
    )


def convert_light(light: LightSpec, target_engine: RenderEngine) -> LightSpec:
    """Convert a light rig node between Corona and Cycles preserving radiometric flux."""
    if light.engine == target_engine:
        return light.model_copy(deep=True)

    rgb = kelvin_to_linear_rgb(light.color_kelvin)
    area_sqm = max(light.size_x_m * light.size_y_m, 0.01)

    if target_engine == RenderEngine.CYCLES:
        if light.light_type == "sun":
            new_intensity = round(light.intensity * _CORONA_SUN_TO_CYCLES_SUN_STRENGTH, 3)
            new_unit = "w_per_sqm"
        elif light.light_type == "hdri":
            new_intensity = round(light.intensity, 3)
            new_unit = "multiplier"
        elif light.unit == "lumens":
            new_intensity = round(light.intensity / _DEFAULT_LUMINOUS_EFFICACY_LM_PER_W, 3)
            new_unit = "watts"
        elif light.unit == "w_per_sqm":
            new_intensity = round(light.intensity * area_sqm, 3)
            new_unit = "watts"
        else:
            new_intensity = round(light.intensity, 3)
            new_unit = "watts"
    else:
        if light.light_type == "sun":
            new_intensity = round(light.intensity / _CORONA_SUN_TO_CYCLES_SUN_STRENGTH, 3)
            new_unit = "multiplier"
        elif light.light_type == "hdri":
            new_intensity = round(light.intensity, 3)
            new_unit = "multiplier"
        elif light.unit == "watts":
            new_intensity = round(light.intensity * _DEFAULT_LUMINOUS_EFFICACY_LM_PER_W, 2)
            new_unit = "lumens"
        else:
            new_intensity = round(light.intensity, 3)
            new_unit = light.unit

    return light.model_copy(
        update={
            "engine": target_engine,
            "intensity": new_intensity,
            "unit": new_unit,
            "color_rgb": rgb,
        }
    )


def compute_ev100(f_stop: float, shutter_speed_s: float, iso: int) -> float:
    """Compute photographic Exposure Value at ISO 100 (EV100)."""
    return round(
        math.log2((f_stop * f_stop) / shutter_speed_s) - math.log2(iso / 100.0),
        3,
    )


def convert_camera(camera: CameraSpec, target_engine: RenderEngine) -> CameraSpec:
    """Convert camera exposure and tilt-shift parameters between Corona and Cycles."""
    if camera.engine == target_engine:
        return camera.model_copy(deep=True)

    ev100 = compute_ev100(camera.f_stop, camera.shutter_speed_s, camera.iso)
    # Cycles uses scene Color Management exposure EV relative to reference EV=9.5 (daylight)
    if target_engine == RenderEngine.CYCLES:
        cycles_ev = round(clamp(9.5 - ev100 + camera.ev_compensation, -10.0, 10.0), 3)
        return camera.model_copy(
            update={"engine": RenderEngine.CYCLES, "ev_compensation": cycles_ev}
        )

    corona_ev = round(clamp(camera.ev_compensation - (9.5 - ev100), -10.0, 10.0), 3)
    return camera.model_copy(update={"engine": RenderEngine.CORONA, "ev_compensation": corona_ev})


def convert_tone_mapping(
    tone: ToneMappingSpec,
    target_engine: RenderEngine,
) -> ToneMappingSpec:
    """Map tone-mapping transforms cleanly between Corona VFB and Blender AgX."""
    if tone.engine == target_engine:
        return tone.model_copy(deep=True)

    if target_engine == RenderEngine.CYCLES:
        look_map = {
            "ACES OT": "AgX - Medium High Contrast",
            "AgX": "AgX - Punchy",
            "Filmic": "AgX - Base Contrast",
        }
        return tone.model_copy(
            update={
                "engine": RenderEngine.CYCLES,
                "color_transform": "AgX",
                "look": look_map.get(tone.color_transform, "AgX - Medium High Contrast"),
            }
        )

    return tone.model_copy(
        update={
            "engine": RenderEngine.CORONA,
            "color_transform": "ACES OT",
            "look": "ArchViz Neutral",
        }
    )

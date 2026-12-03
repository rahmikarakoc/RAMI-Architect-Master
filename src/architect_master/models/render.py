"""Rendering, material, lighting, camera, and recipe models for Corona and Cycles."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from architect_master.models.common import LightingMood, RenderEngine

RGBColor = tuple[float, float, float]


class CoronaPhysicalMaterial(BaseModel):
    """Physically-based Chaos Corona Physical Material parameter model."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    base_color: RGBColor = (0.75, 0.72, 0.68)
    base_level: float = Field(default=1.0, ge=0.0, le=1.0)
    metalness: float = Field(default=0.0, ge=0.0, le=1.0)
    roughness: float = Field(default=0.35, ge=0.0, le=1.0)
    ior: float = Field(default=1.52, ge=1.0, le=3.5)
    anisotropy: float = Field(default=0.0, ge=-1.0, le=1.0)
    clearcoat_amount: float = Field(default=0.0, ge=0.0, le=1.0)
    clearcoat_roughness: float = Field(default=0.1, ge=0.0, le=1.0)
    clearcoat_ior: float = Field(default=1.5, ge=1.0, le=2.5)
    sheen_amount: float = Field(default=0.0, ge=0.0, le=1.0)
    sheen_roughness: float = Field(default=0.5, ge=0.0, le=1.0)
    refraction_amount: float = Field(default=0.0, ge=0.0, le=1.0)
    thin_shell: bool = False
    sss_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    sss_radius_mm: float = Field(default=10.0, ge=0.0, le=1000.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    bump_strength: float = Field(default=0.2, ge=0.0, le=2.0)
    displacement_mm: float = Field(default=0.0, ge=0.0, le=200.0)
    emission_level: float = Field(default=0.0, ge=0.0, le=1000.0)
    emission_kelvin: float | None = Field(default=None, ge=1000.0, le=20000.0)
    emission_color: RGBColor = (1.0, 0.95, 0.88)


class CyclesPrincipledMaterial(BaseModel):
    """Blender 4.x Cycles Principled BSDF v2 parameter model."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    base_color: RGBColor = (0.75, 0.72, 0.68)
    metallic: float = Field(default=0.0, ge=0.0, le=1.0)
    roughness: float = Field(default=0.35, ge=0.0, le=1.0)
    ior: float = Field(default=1.52, ge=1.0, le=3.5)
    anisotropic: float = Field(default=0.0, ge=0.0, le=1.0)
    anisotropic_rotation: float = Field(default=0.0, ge=0.0, le=1.0)
    coat_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    coat_roughness: float = Field(default=0.1, ge=0.0, le=1.0)
    coat_ior: float = Field(default=1.5, ge=1.0, le=2.5)
    sheen_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    sheen_roughness: float = Field(default=0.5, ge=0.0, le=1.0)
    transmission_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    thin_walled: bool = False
    subsurface_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    subsurface_scale_m: float = Field(default=0.01, ge=0.0, le=1.0)
    alpha: float = Field(default=1.0, ge=0.0, le=1.0)
    normal_strength: float = Field(default=0.2, ge=0.0, le=2.0)
    displacement_scale_m: float = Field(default=0.0, ge=0.0, le=0.2)
    emission_strength: float = Field(default=0.0, ge=0.0, le=1000.0)
    emission_color: RGBColor = (1.0, 0.95, 0.88)


class LightSpec(BaseModel):
    """Engine-agnostic and convertible architectural light rig node."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    light_type: str = Field(..., pattern=r"^(sun|area|point|spot|hdri|portal)$")
    engine: RenderEngine
    intensity: float = Field(..., ge=0.0, le=1_000_000.0)
    unit: str = Field(default="watts", pattern=r"^(watts|lumens|w_per_sqm|ev|multiplier)$")
    color_kelvin: float = Field(default=5500.0, ge=1500.0, le=20000.0)
    color_rgb: RGBColor = (1.0, 0.98, 0.95)
    size_x_m: float = Field(default=1.0, gt=0.0, le=500.0)
    size_y_m: float = Field(default=1.0, gt=0.0, le=500.0)
    spread_deg: float = Field(default=120.0, gt=1.0, le=180.0)
    elevation_deg: float = Field(default=35.0, ge=-10.0, le=90.0)
    azimuth_deg: float = Field(default=135.0, ge=0.0, le=360.0)
    is_portal: bool = False
    lightmix_group: str = Field(default="Key", min_length=1, max_length=60)


class CameraSpec(BaseModel):
    """Architectural camera specification supporting two-point tilt shift."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    engine: RenderEngine
    focal_length_mm: float = Field(default=28.0, ge=12.0, le=200.0)
    sensor_width_mm: float = Field(default=36.0, ge=16.0, le=70.0)
    f_stop: float = Field(default=8.0, ge=1.0, le=32.0)
    shutter_speed_s: float = Field(default=1.0 / 125.0, gt=0.0001, le=30.0)
    iso: int = Field(default=100, ge=50, le=12800)
    ev_compensation: float = Field(default=0.0, ge=-10.0, le=10.0)
    vertical_tilt_correction: bool = True
    dof_enabled: bool = False
    focus_distance_m: float = Field(default=5.0, gt=0.1, le=500.0)
    eye_height_m: float = Field(default=1.55, ge=0.2, le=200.0)


class ToneMappingSpec(BaseModel):
    """Color management and tone-mapping pipeline settings."""

    model_config = ConfigDict(extra="forbid")

    engine: RenderEngine
    color_transform: str = Field(..., min_length=2, max_length=80)
    look: str = Field(default="None", min_length=1, max_length=80)
    exposure_ev: float = Field(default=0.0, ge=-10.0, le=10.0)
    highlight_compression: float = Field(default=2.0, ge=1.0, le=20.0)
    contrast: float = Field(default=1.5, ge=-10.0, le=10.0)
    white_balance_kelvin: float = Field(default=6500.0, ge=2000.0, le=12000.0)
    saturation: float = Field(default=0.0, ge=-1.0, le=1.0)


class RenderRecipe(BaseModel):
    """Complete engine-specific render recipe loaded from YAML KB."""

    model_config = ConfigDict(extra="forbid")

    recipe_id: str = Field(..., min_length=3, max_length=80, pattern=r"^[a-z0-9_-]+$")
    title: str = Field(..., min_length=3, max_length=160)
    mood: LightingMood
    engine: RenderEngine
    resolution_width: int = Field(..., ge=320, le=16384)
    resolution_height: int = Field(..., ge=240, le=16384)
    noise_limit_pct: float = Field(..., gt=0.1, le=25.0)
    max_samples: int = Field(..., ge=16, le=32768)
    denoiser: str = Field(..., min_length=2, max_length=80)
    gi_primary: str = Field(..., min_length=2, max_length=80)
    gi_secondary: str = Field(..., min_length=2, max_length=80)
    max_bounces: int = Field(default=12, ge=2, le=64)
    tone_mapping: ToneMappingSpec
    lights: list[LightSpec] = Field(..., min_length=1)
    camera: CameraSpec
    render_elements: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=1000)


class ShotPlan(BaseModel):
    """Visualization director shot definition."""

    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(..., min_length=2, max_length=40)
    title: str = Field(..., min_length=3, max_length=160)
    mood: LightingMood
    camera_lens_mm: float = Field(..., ge=14.0, le=135.0)
    framing_notes: str = Field(..., min_length=5, max_length=600)
    target_space: str = Field(..., min_length=2, max_length=120)
    priority: int = Field(..., ge=1, le=5)


class RenderStrategy(BaseModel):
    """Compiled render strategy and executable script for a target engine."""

    model_config = ConfigDict(extra="forbid")

    engine: RenderEngine
    recipes: list[RenderRecipe]
    materials_converted: list[CoronaPhysicalMaterial | CyclesPrincipledMaterial]
    script_language: str = Field(..., pattern=r"^(maxscript|blender_python)$")
    script_filename: str = Field(..., min_length=3, max_length=120)
    generated_script: str = Field(..., min_length=20)
    optimization_checklist: list[str] = Field(default_factory=list)

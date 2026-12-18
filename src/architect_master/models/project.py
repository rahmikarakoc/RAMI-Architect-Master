"""Architectural project input, room, technical, construction, and asset models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from architect_master.models.common import AssetKind, BuildingTypology, LightingMood, RenderEngine

# Input groups whose provenance is tracked. Each one that was filled with a default instead
# of a measured/supplied value lowers the audit's data confidence (see scoring.composite).
TRACKED_INPUT_FIELDS: tuple[str, ...] = (
    "floors",
    "floor_to_floor_height_m",
    "gross_area_sqm",
    "rooms.area_sqm",
    "rooms.window_area_sqm",
    "rooms.daylight_factor_pct",
    "rooms.acoustic_rt60_s",
    "rooms.illuminance_lux",
    "rooms.primary_materials",
    "structure",
    "envelope.u_values",
    "envelope.window_to_wall_ratio",
    "envelope.detailing",
    "mep",
    "safety",
    "construction",
)


class IngestedAsset(BaseModel):
    """Metadata extracted from an ingested PDF, DXF/DWG, IFC, or image file."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1)
    kind: AssetKind
    file_size_bytes: int = Field(..., ge=0)
    valid: bool = True
    summary: str = Field(..., min_length=1)
    metadata: dict[str, str | int | float | bool | list[str]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class RoomSpec(BaseModel):
    """Single interior space specification for architectural and interior analysis."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    function: str = Field(..., min_length=1, max_length=80)
    area_sqm: float = Field(..., gt=0.0, le=50_000.0)
    ceiling_height_m: float = Field(..., ge=2.0, le=30.0)
    window_area_sqm: float = Field(default=0.0, ge=0.0, le=10_000.0)
    circulation_clearance_m: float = Field(default=1.0, ge=0.3, le=20.0)
    daylight_factor_pct: float = Field(default=2.5, ge=0.0, le=100.0)
    acoustic_rt60_s: float = Field(default=0.6, gt=0.05, le=10.0)
    illuminance_lux: float = Field(default=250.0, ge=0.0, le=10_000.0)
    has_natural_ventilation: bool = True
    is_double_height: bool = False
    lighting_layers: list[str] = Field(default_factory=lambda: ["ambient", "task"])
    primary_materials: list[str] = Field(default_factory=list)
    storage_ratio_pct: float = Field(default=8.0, ge=0.0, le=60.0)


class StructuralSpec(BaseModel):
    """Structural grid, spans, and framing specification."""

    model_config = ConfigDict(extra="forbid")

    system: str = Field(..., min_length=2, max_length=120)
    max_span_m: float = Field(..., gt=0.5, le=120.0)
    grid_regularity_score: float = Field(default=0.85, ge=0.0, le=1.0)
    seismic_zone_compliant: bool = True
    slab_thickness_mm: float = Field(default=200.0, ge=80.0, le=1500.0)
    concrete_cover_mm: float = Field(default=35.0, ge=10.0, le=120.0)


class EnvelopeSpec(BaseModel):
    """Building thermal envelope, glazing, and waterproofing parameters."""

    model_config = ConfigDict(extra="forbid")

    wall_u_value: float = Field(..., gt=0.05, le=5.0)
    roof_u_value: float = Field(..., gt=0.05, le=5.0)
    glazing_u_value: float = Field(..., gt=0.3, le=6.0)
    window_to_wall_ratio: float = Field(..., ge=0.0, le=1.0)
    shading_factor: float = Field(default=0.6, ge=0.0, le=1.0)
    thermal_bridge_detailed: bool = True
    waterproofing_continuous: bool = True


class MEPSpec(BaseModel):
    """Mechanical, electrical, and plumbing coordination metrics."""

    model_config = ConfigDict(extra="forbid")

    ceiling_plenum_mm: float = Field(default=350.0, ge=0.0, le=3000.0)
    wet_areas_stacked: bool = True
    shaft_coordination_verified: bool = True
    hvac_system: str = Field(default="VRF + HRV", min_length=2, max_length=120)
    clash_count: int = Field(default=0, ge=0, le=10_000)


class SafetyAndAccessSpec(BaseModel):
    """Life safety, fire egress, and universal accessibility metrics."""

    model_config = ConfigDict(extra="forbid")

    max_egress_distance_m: float = Field(default=22.0, gt=0.0, le=200.0)
    corridor_clear_width_m: float = Field(default=1.25, gt=0.4, le=20.0)
    stair_clear_width_m: float = Field(default=1.2, gt=0.5, le=10.0)
    door_clear_width_m: float = Field(default=0.9, gt=0.5, le=5.0)
    ramp_slope_pct: float = Field(default=6.0, ge=0.0, le=30.0)
    wheelchair_turning_diameter_m: float = Field(default=1.5, ge=0.8, le=5.0)
    fire_stopping_detailed: bool = True


class ConstructionSpec(BaseModel):
    """Construction detailing, joints, buildability, and site execution parameters."""

    model_config = ConfigDict(extra="forbid")

    expansion_joint_spacing_m: float = Field(default=30.0, gt=5.0, le=150.0)
    building_max_length_m: float = Field(default=28.0, gt=2.0, le=500.0)
    detail_completeness_pct: float = Field(default=85.0, ge=0.0, le=100.0)
    wet_zone_membrane_layers: int = Field(default=2, ge=0, le=5)
    drainage_slope_pct: float = Field(default=1.5, ge=0.0, le=15.0)
    prefabrication_ratio_pct: float = Field(default=20.0, ge=0.0, le=100.0)
    site_logistics_planned: bool = True
    material_lead_time_risk: str = Field(default="low", pattern=r"^(low|medium|high)$")


class VisualizationPreferences(BaseModel):
    """Visualization and presentation target preferences."""

    model_config = ConfigDict(extra="forbid")

    primary_engine: RenderEngine = RenderEngine.CORONA
    secondary_engine: RenderEngine = RenderEngine.CYCLES
    target_moods: list[LightingMood] = Field(
        default_factory=lambda: [
            LightingMood.EXTERIOR_GOLDEN_HOUR,
            LightingMood.INTERIOR_DAYLIGHT,
            LightingMood.EXTERIOR_BLUE_HOUR,
        ]
    )
    resolution_preset: str = Field(default="client", pattern=r"^(preview|client|print_4k)$")
    language: str = Field(default="tr", pattern=r"^(tr|en)$")
    materials_in_scene: list[str] = Field(
        default_factory=lambda: [
            "travertine_honed",
            "warm_oak_parquet",
            "architectural_concrete",
            "low_iron_glass",
            "brushed_brass",
        ]
    )


class ProjectInput(BaseModel):
    """Canonical input specification for Architect-Master analysis."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=160)
    location: str = Field(..., min_length=2, max_length=160)
    climate_zone: str = Field(default="temperate_mediterranean", min_length=2, max_length=80)
    typology: BuildingTypology = BuildingTypology.VILLA
    gross_area_sqm: float = Field(..., gt=10.0, le=1_000_000.0)
    net_area_sqm: float = Field(..., gt=5.0, le=1_000_000.0)
    floors: int = Field(..., ge=1, le=200)
    floor_to_floor_height_m: float = Field(..., ge=2.4, le=15.0)
    orientation_deg: float = Field(default=180.0, ge=0.0, lt=360.0)
    rooms: list[RoomSpec] = Field(..., min_length=1)
    structure: StructuralSpec
    envelope: EnvelopeSpec
    mep: MEPSpec = Field(default_factory=MEPSpec)
    safety: SafetyAndAccessSpec = Field(default_factory=SafetyAndAccessSpec)
    construction: ConstructionSpec = Field(default_factory=ConstructionSpec)
    visualization: VisualizationPreferences = Field(default_factory=VisualizationPreferences)
    asset_paths: list[str] = Field(default_factory=list)
    design_notes: str = Field(default="", max_length=4000)
    estimated_fields: list[str] = Field(
        default_factory=list,
        max_length=len(TRACKED_INPUT_FIELDS),
        description=(
            "Input groups whose values were NOT measured from source assets but filled "
            "with defaults/assumptions. Empty means every value was supplied or measured."
        ),
    )

    @field_validator("estimated_fields")
    @classmethod
    def validate_estimated_fields(cls, value: list[str]) -> list[str]:
        """Only accept known tracked input groups, de-duplicated in canonical order."""
        unknown = sorted(set(value) - set(TRACKED_INPUT_FIELDS))
        if unknown:
            msg = f"Unknown estimated_fields entries: {unknown}"
            raise ValueError(msg)
        return [f for f in TRACKED_INPUT_FIELDS if f in set(value)]

    @model_validator(mode="after")
    def validate_area_consistency(self) -> ProjectInput:
        """Ensure net area never exceeds gross area."""
        if self.net_area_sqm > self.gross_area_sqm:
            msg = (
                f"net_area_sqm ({self.net_area_sqm}) cannot exceed "
                f"gross_area_sqm ({self.gross_area_sqm})"
            )
            raise ValueError(msg)
        return self

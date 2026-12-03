"""Knowledge base YAML schema models and CI quality gate policy models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from architect_master.models.common import BuildingTypology, Discipline, Severity
from architect_master.models.render import CoronaPhysicalMaterial, RenderRecipe


class RuleDefinition(BaseModel):
    """Single declarative architectural/interior/construction rule in YAML KB."""

    model_config = ConfigDict(extra="forbid")

    rule_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Z]+-[0-9]{3}$")
    discipline: Discipline
    title: str = Field(..., min_length=3, max_length=160)
    severity: Severity
    metric: str = Field(..., min_length=2, max_length=80)
    operator: str = Field(..., pattern=r"^(>=|<=|>|<|==|!=|between)$")
    threshold: float | bool | str
    threshold_max: float | None = None
    unit: str = Field(default="", max_length=32)
    description: str = Field(..., min_length=5, max_length=1000)
    recommendation: str = Field(..., min_length=5, max_length=1000)
    standard_ref: str = Field(default="", max_length=160)
    applicable_typologies: list[BuildingTypology] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_between_operator(self) -> RuleDefinition:
        """Validate range thresholds when operator is 'between'."""
        if self.operator == "between":
            if not isinstance(self.threshold, int | float) or self.threshold_max is None:
                msg = "operator 'between' requires numeric threshold and threshold_max"
                raise ValueError(msg)
            if self.threshold_max <= float(self.threshold):
                msg = "threshold_max must be strictly greater than threshold"
                raise ValueError(msg)
        return self


class RulesetKB(BaseModel):
    """YAML Knowledge Base document containing domain review rules."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    domain: str = Field(..., min_length=2, max_length=80)
    description: str = Field(..., min_length=5, max_length=600)
    rules: list[RuleDefinition] = Field(..., min_length=1)


class RenderRecipesKB(BaseModel):
    """YAML Knowledge Base document containing Corona and Cycles render recipes."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    description: str = Field(..., min_length=5, max_length=600)
    recipes: list[RenderRecipe] = Field(..., min_length=1)


class MaterialPresetEntry(BaseModel):
    """Calibrated architectural PBR material preset entry."""

    model_config = ConfigDict(extra="forbid")

    material_id: str = Field(..., min_length=2, max_length=80, pattern=r"^[a-z0-9_-]+$")
    category: str = Field(..., min_length=2, max_length=60)
    description: str = Field(..., min_length=5, max_length=500)
    corona: CoronaPhysicalMaterial


class MaterialPresetsKB(BaseModel):
    """YAML Knowledge Base document containing calibrated architectural materials."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    description: str = Field(..., min_length=5, max_length=600)
    materials: list[MaterialPresetEntry] = Field(..., min_length=1)


class TypologyWeightOverride(BaseModel):
    """Optional typology-specific scoring weight profile."""

    model_config = ConfigDict(extra="forbid")

    architecture_weights: dict[str, float] | None = None
    interior_weights: dict[str, float] | None = None
    composite_weights: dict[str, float] | None = None

    @model_validator(mode="after")
    def validate_override_sums(self) -> TypologyWeightOverride:
        """Ensure any provided override weight dictionary sums to 1.0."""
        for name, mapping in (
            ("architecture_weights", self.architecture_weights),
            ("interior_weights", self.interior_weights),
            ("composite_weights", self.composite_weights),
        ):
            if mapping is not None:
                total = sum(mapping.values())
                if abs(total - 1.0) > 1e-4:
                    msg = f"override {name} must sum to 1.0, got {total:.6f}"
                    raise ValueError(msg)
        return self


class ScoringWeightsKB(BaseModel):
    """YAML Knowledge Base document defining default and typology-specific scoring weights."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    architecture_weights: dict[str, float] = Field(..., min_length=1)
    interior_weights: dict[str, float] = Field(..., min_length=1)
    composite_weights: dict[str, float] = Field(..., min_length=1)
    severity_penalties: dict[Severity, float] = Field(..., min_length=1)
    typology_overrides: dict[BuildingTypology, TypologyWeightOverride] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_weight_sums(self) -> ScoringWeightsKB:
        """Ensure each weight dictionary sums to 1.0 within floating-point tolerance."""
        for name, mapping in (
            ("architecture_weights", self.architecture_weights),
            ("interior_weights", self.interior_weights),
            ("composite_weights", self.composite_weights),
        ):
            total = sum(mapping.values())
            if abs(total - 1.0) > 1e-4:
                msg = f"{name} must sum to 1.0, got {total:.6f}"
                raise ValueError(msg)
        return self

    def get_architecture_weights(self, typology: BuildingTypology) -> dict[str, float]:
        """Return architecture weights resolved for `typology`."""
        override = self.typology_overrides.get(typology)
        if override is not None and override.architecture_weights is not None:
            return override.architecture_weights
        return self.architecture_weights

    def get_interior_weights(self, typology: BuildingTypology) -> dict[str, float]:
        """Return interior weights resolved for `typology`."""
        override = self.typology_overrides.get(typology)
        if override is not None and override.interior_weights is not None:
            return override.interior_weights
        return self.interior_weights

    def get_composite_weights(self, typology: BuildingTypology) -> dict[str, float]:
        """Return composite weights resolved for `typology`."""
        override = self.typology_overrides.get(typology)
        if override is not None and override.composite_weights is not None:
            return override.composite_weights
        return self.composite_weights


class ClimateZoneProfile(BaseModel):
    """TS 825 thermal envelope and solar shading target profile for one climate zone."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-z0-9_]+$")
    label: str = Field(..., min_length=3, max_length=120)
    ts825_region: int = Field(..., ge=1, le=5)
    aliases: list[str] = Field(default_factory=list)
    representative_cities: list[str] = Field(default_factory=list)
    wall_u_max: float = Field(..., gt=0.05, le=2.0)
    roof_u_max: float = Field(..., gt=0.05, le=2.0)
    glazing_u_max: float = Field(..., gt=0.4, le=4.0)
    recommended_wwr_min: float = Field(..., ge=0.05, le=0.8)
    recommended_wwr_max: float = Field(..., ge=0.1, le=0.95)
    min_shading_factor: float = Field(..., ge=0.0, le=1.0)
    design_notes: str = Field(default="", max_length=500)


class ClimateZonesKB(BaseModel):
    """YAML Knowledge Base document for TS 825 regional thermal/climate profiles."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    standard_ref: str = Field(..., min_length=3, max_length=120)
    description: str = Field(..., min_length=5, max_length=600)
    zones: list[ClimateZoneProfile] = Field(..., min_length=1)

    def resolve_zone(self, climate_zone_key: str) -> ClimateZoneProfile | None:
        """Resolve a zone by canonical `zone_id` or case-insensitive alias."""
        needle = climate_zone_key.strip().lower()
        for zone in self.zones:
            if zone.zone_id.lower() == needle or needle in {a.lower() for a in zone.aliases}:
                return zone
        return None


class QualityGatePolicy(BaseModel):
    """CI/CD Quality Gate threshold policy."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    min_line_coverage_pct: float = Field(default=85.0, ge=0.0, le=100.0)
    min_branch_coverage_pct: float = Field(default=75.0, ge=0.0, le=100.0)
    max_test_failures: int = Field(default=0, ge=0)
    max_test_errors: int = Field(default=0, ge=0)
    min_total_tests: int = Field(default=1, ge=0)
    max_skipped_ratio_pct: float = Field(default=10.0, ge=0.0, le=100.0)
    require_kb_valid: bool = True
    min_architecture_score: float = Field(default=70.0, ge=0.0, le=100.0)
    min_interior_score: float = Field(default=70.0, ge=0.0, le=100.0)
    max_critical_findings: int = Field(default=0, ge=0)

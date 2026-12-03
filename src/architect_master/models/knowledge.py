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


class ScoringWeightsKB(BaseModel):
    """YAML Knowledge Base document defining scoring criterion weights."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    architecture_weights: dict[str, float] = Field(..., min_length=1)
    interior_weights: dict[str, float] = Field(..., min_length=1)
    composite_weights: dict[str, float] = Field(..., min_length=1)
    severity_penalties: dict[Severity, float] = Field(..., min_length=1)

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

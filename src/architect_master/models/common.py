"""Common enumerations, findings, and action item models."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    """Severity level of an architectural, technical, or CI finding."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Discipline(StrEnum):
    """Specialist director discipline within Architect-Master."""

    CHIEF_ARCHITECT = "chief_architect"
    INTERIOR = "interior"
    TECHNICAL = "technical"
    CONSTRUCTION = "construction"
    CORONA = "corona"
    CYCLES = "cycles"
    VISUALIZATION = "visualization"
    PRESENTATION = "presentation"


class BuildingTypology(StrEnum):
    """Supported architectural building typologies."""

    RESIDENTIAL = "residential"
    VILLA = "villa"
    HOSPITALITY = "hospitality"
    COMMERCIAL = "commercial"
    CULTURAL = "cultural"
    MIXED_USE = "mixed_use"


class RenderEngine(StrEnum):
    """Supported physically-based architectural rendering engines."""

    CORONA = "corona"
    CYCLES = "cycles"


class LightingMood(StrEnum):
    """Architectural lighting mood presets."""

    INTERIOR_DAYLIGHT = "interior_daylight"
    INTERIOR_DUSK = "interior_dusk"
    EXTERIOR_GOLDEN_HOUR = "exterior_golden_hour"
    EXTERIOR_BLUE_HOUR = "exterior_blue_hour"
    AERIAL_MASTERPLAN = "aerial_masterplan"
    CLAY_CONCEPT = "clay_concept"
    TECHNICAL_SECTION = "technical_section"


class ScoreGrade(StrEnum):
    """Letter grade mapped from normalized 0-100 scores."""

    A_PLUS = "A+"
    A = "A"
    B_PLUS = "B+"
    B = "B"
    C = "C"
    D = "D"
    F = "F"

    @classmethod
    def from_score(cls, score: float) -> ScoreGrade:
        """Convert a 0-100 numeric score to a standardized letter grade."""
        if score >= 95.0:
            return cls.A_PLUS
        if score >= 88.0:
            return cls.A
        if score >= 80.0:
            return cls.B_PLUS
        if score >= 70.0:
            return cls.B
        if score >= 60.0:
            return cls.C
        if score >= 50.0:
            return cls.D
        return cls.F


class AssetKind(StrEnum):
    """Supported architectural input artifact formats."""

    PDF = "pdf"
    DXF = "dxf"
    DWG = "dwg"
    IFC = "ifc"
    IMAGE = "image"


class Finding(BaseModel):
    """Single structured audit finding emitted by a director or validator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str = Field(..., min_length=3, max_length=64)
    discipline: Discipline
    severity: Severity
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=2000)
    recommendation: str = Field(..., min_length=5, max_length=2000)
    metric_name: str | None = Field(default=None, max_length=120)
    observed_value: float | str | None = None
    expected_value: float | str | None = None
    location: str | None = Field(default=None, max_length=200)


class ActionItem(BaseModel):
    """Concrete prioritized improvement action derived from findings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    priority: int = Field(..., ge=1, le=5)
    discipline: Discipline
    title: str = Field(..., min_length=3, max_length=200)
    action: str = Field(..., min_length=5, max_length=2000)
    estimated_score_impact: float = Field(..., ge=0.0, le=25.0)
    related_rule_ids: list[str] = Field(default_factory=list)

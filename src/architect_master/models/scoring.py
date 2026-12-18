"""Scoring models for Architecture, Interior, and Composite scoring engines."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from architect_master.models.common import Discipline, ScoreGrade


class CriterionScore(BaseModel):
    """Single weighted criterion score inside a discipline evaluation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    criterion_id: str = Field(..., min_length=2, max_length=80)
    label: str = Field(..., min_length=2, max_length=140)
    weight: float = Field(..., gt=0.0, le=1.0)
    raw_score: float = Field(..., ge=0.0, le=100.0)
    weighted_score: float = Field(..., ge=0.0, le=100.0)
    rationale: str = Field(..., min_length=3, max_length=600)


class DisciplineScore(BaseModel):
    """Complete weighted score breakdown for one discipline."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    discipline: Discipline
    raw_weighted_total: float = Field(..., ge=0.0, le=100.0)
    penalty_points: float = Field(..., ge=0.0, le=100.0)
    final_score: float = Field(..., ge=0.0, le=100.0)
    grade: ScoreGrade
    criteria: list[CriterionScore] = Field(..., min_length=1)
    critical_findings_count: int = Field(default=0, ge=0)
    high_findings_count: int = Field(default=0, ge=0)


class CompositeScore(BaseModel):
    """Aggregated multi-discipline project score and readiness classification."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    overall_score: float = Field(..., ge=0.0, le=100.0)
    grade: ScoreGrade
    readiness_status: str = Field(
        ...,
        pattern=r"^(production_ready|conditional_pass|revision_required|blocked)$",
    )
    architecture_score: DisciplineScore
    interior_score: DisciplineScore
    technical_score: DisciplineScore
    construction_score: DisciplineScore
    visualization_score: DisciplineScore
    projected_score_after_improvements: float = Field(..., ge=0.0, le=100.0)
    data_confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Share of tracked input groups that were measured/supplied, not assumed.",
    )
    estimated_fields: list[str] = Field(default_factory=list)

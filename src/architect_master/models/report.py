"""Director report, master audit report, and presentation package models."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from architect_master.models.common import ActionItem, Discipline, Finding
from architect_master.models.project import IngestedAsset
from architect_master.models.render import RenderStrategy, ShotPlan
from architect_master.models.scoring import CompositeScore


class DirectorReport(BaseModel):
    """Output emitted by a single specialist director."""

    model_config = ConfigDict(extra="forbid")

    discipline: Discipline
    executive_summary: str = Field(..., min_length=5, max_length=2000)
    findings: list[Finding] = Field(default_factory=list)
    improvements: list[ActionItem] = Field(default_factory=list)
    metrics: dict[str, float | int | str | bool] = Field(default_factory=dict)


class PresentationPackage(BaseModel):
    """Generated presentation deliverables produced by the Presentation Director."""

    model_config = ConfigDict(extra="forbid")

    markdown_report: str = Field(..., min_length=20)
    html_board: str = Field(..., min_length=20)
    executive_bullets: list[str] = Field(default_factory=list)
    deliverable_files: list[str] = Field(default_factory=list)


class MasterAuditReport(BaseModel):
    """Top-level unified architectural audit, scoring, render, and presentation report."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))
    project_id: str = Field(..., min_length=2, max_length=80)
    project_name: str = Field(..., min_length=2, max_length=160)
    ingested_assets: list[IngestedAsset] = Field(default_factory=list)
    domain_validation_findings: list[Finding] = Field(default_factory=list)
    director_reports: dict[Discipline, DirectorReport] = Field(default_factory=dict)
    composite_score: CompositeScore
    prioritized_roadmap: list[ActionItem] = Field(default_factory=list)
    shot_plan: list[ShotPlan] = Field(default_factory=list)
    corona_strategy: RenderStrategy
    cycles_strategy: RenderStrategy
    presentation: PresentationPackage

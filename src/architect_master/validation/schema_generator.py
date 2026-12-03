"""Draft 2020-12 JSON Schema generator and drift verifier for Architect-Master models."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from architect_master.mcp_bridge import MCPDispatchPlan
from architect_master.models import (
    ClimateZonesKB,
    MasterAuditReport,
    MaterialPresetsKB,
    ProjectInput,
    QualityGatePolicy,
    RenderRecipesKB,
    RulesetKB,
    ScoringWeightsKB,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import BaseModel

JSON_SCHEMA_DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"

SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {
    "project_input.schema.json": ProjectInput,
    "ruleset_kb.schema.json": RulesetKB,
    "render_recipes_kb.schema.json": RenderRecipesKB,
    "material_presets_kb.schema.json": MaterialPresetsKB,
    "scoring_weights_kb.schema.json": ScoringWeightsKB,
    "climate_zones_kb.schema.json": ClimateZonesKB,
    "quality_gate_policy.schema.json": QualityGatePolicy,
    "audit_report.schema.json": MasterAuditReport,
    "mcp_dispatch_plan.schema.json": MCPDispatchPlan,
}


def build_json_schema(model_cls: type[BaseModel], schema_filename: str) -> dict[str, Any]:
    """Generate a canonical Draft 2020-12 JSON Schema dict from a Pydantic model."""
    raw_schema = model_cls.model_json_schema(mode="validation")
    schema: dict[str, Any] = {
        "$schema": JSON_SCHEMA_DRAFT_2020_12,
        "$id": f"https://architect-master.local/schemas/{schema_filename}",
        **raw_schema,
    }
    return schema


def generate_all_schemas(output_dir: Path) -> dict[str, Path]:
    """Generate and write all registered JSON Schema files into `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for filename, model_cls in SCHEMA_REGISTRY.items():
        schema_dict = build_json_schema(model_cls, filename)
        target = output_dir / filename
        target.write_text(
            json.dumps(schema_dict, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written[filename] = target
    return written


def verify_schemas_in_sync(schemas_dir: Path) -> list[str]:
    """Return a list of schema drift or missing-file errors compared to live models."""
    errors: list[str] = []
    for filename, model_cls in SCHEMA_REGISTRY.items():
        target = schemas_dir / filename
        if not target.exists():
            errors.append(f"Missing schema file: {target}")
            continue
        expected = build_json_schema(model_cls, filename)
        try:
            actual = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid JSON in {target}: {exc}")
            continue
        if actual != expected:
            errors.append(
                f"Schema drift detected in {filename}; regenerate via "
                "'architect-master generate-schemas'"
            )
    return errors

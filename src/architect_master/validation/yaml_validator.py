"""Safe YAML loader, JSON Schema validator, and semantic KB integrity checker."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel, ValidationError

from architect_master.models import (
    ClimateZonesKB,
    MaterialPresetsKB,
    QualityGatePolicy,
    RenderRecipesKB,
    RulesetKB,
    ScoringWeightsKB,
)
from architect_master.validation.schema_generator import build_json_schema
from architect_master.validation.security import MAX_YAML_BYTES, SecurityError

if TYPE_CHECKING:
    from pathlib import Path

ModelT = TypeVar("ModelT", bound=BaseModel)


@dataclass(frozen=True)
class YAMLValidationResult:
    """Structured result of validating one YAML file or an entire Knowledge Base directory."""

    valid: bool
    checked_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


KB_FILE_SPECS: dict[str, tuple[type[BaseModel], str]] = {
    "architecture_rules.yaml": (RulesetKB, "ruleset_kb.schema.json"),
    "interior_rules.yaml": (RulesetKB, "ruleset_kb.schema.json"),
    "construction_rules.yaml": (RulesetKB, "ruleset_kb.schema.json"),
    "render_recipes.yaml": (RenderRecipesKB, "render_recipes_kb.schema.json"),
    "material_presets.yaml": (MaterialPresetsKB, "material_presets_kb.schema.json"),
    "scoring_weights.yaml": (ScoringWeightsKB, "scoring_weights_kb.schema.json"),
    "climate_zones.yaml": (ClimateZonesKB, "climate_zones_kb.schema.json"),
    "quality_gate_policy.yaml": (QualityGatePolicy, "quality_gate_policy.schema.json"),
}


def load_yaml_safely(path: Path) -> dict[str, Any]:
    """Load a YAML mapping safely using yaml.safe_load with a strict file-size cap."""
    if not path.exists():
        msg = f"YAML file not found: {path}"
        raise FileNotFoundError(msg)
    size = path.stat().st_size
    if size > MAX_YAML_BYTES:
        msg = f"YAML file '{path}' exceeds safety limit ({size} > {MAX_YAML_BYTES} bytes)"
        raise SecurityError(msg)
    raw_text = path.read_text(encoding="utf-8")
    try:
        loaded: Any = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        msg = f"YAML parse error in '{path}': {exc}"
        raise ValueError(msg) from exc
    if not isinstance(loaded, dict):
        msg = f"YAML root in '{path}' must be a mapping/object, got {type(loaded).__name__}"
        raise ValueError(msg)
    return loaded


def validate_data_against_schema(
    data: dict[str, Any],
    schema: dict[str, Any],
    *,
    source_label: str,
) -> list[str]:
    """Validate a Python dict against a Draft 2020-12 JSON Schema."""
    validator = Draft202012Validator(schema)
    errors: list[str] = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        json_path = ".".join(str(part) for part in err.path) or "<root>"
        errors.append(f"{source_label} [{json_path}]: {err.message}")
    return errors


def load_and_validate_yaml(
    path: Path,
    model_cls: type[ModelT],
    *,
    schema_path: Path | None = None,
) -> ModelT:
    """Safely load a YAML file, validate against JSON Schema and Pydantic model."""
    data = load_yaml_safely(path)
    if schema_path is not None and schema_path.exists():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    else:
        schema = build_json_schema(model_cls, f"{model_cls.__name__.lower()}.schema.json")
    schema_errors = validate_data_against_schema(data, schema, source_label=path.name)
    if schema_errors:
        raise ValueError("; ".join(schema_errors))
    try:
        return model_cls.model_validate(data)
    except ValidationError as exc:
        msg = f"Pydantic validation failed for '{path}': {exc}"
        raise ValueError(msg) from exc


def validate_knowledge_base(
    kb_dir: Path,
    schemas_dir: Path | None = None,
) -> YAMLValidationResult:
    """Validate all YAML Knowledge Base files for syntax, schema, and cross-file uniqueness."""
    checked_files: list[str] = []
    errors: list[str] = []
    warnings: list[str] = []

    seen_rule_ids: set[str] = set()
    seen_recipe_ids: set[str] = set()
    seen_material_ids: set[str] = set()
    seen_zone_ids: set[str] = set()

    for filename, (model_cls, schema_filename) in KB_FILE_SPECS.items():
        file_path = kb_dir / filename
        checked_files.append(filename)
        if not file_path.exists():
            errors.append(f"Required knowledge base file missing: {filename}")
            continue
        schema_path = (schemas_dir / schema_filename) if schemas_dir is not None else None
        try:
            parsed = load_and_validate_yaml(file_path, model_cls, schema_path=schema_path)
        except (ValueError, SecurityError, OSError) as exc:
            errors.append(str(exc))
            continue

        if isinstance(parsed, RulesetKB):
            for rule in parsed.rules:
                if rule.rule_id in seen_rule_ids:
                    errors.append(f"Duplicate rule_id '{rule.rule_id}' found in {filename}")
                seen_rule_ids.add(rule.rule_id)
        elif isinstance(parsed, RenderRecipesKB):
            for recipe in parsed.recipes:
                if recipe.recipe_id in seen_recipe_ids:
                    errors.append(f"Duplicate recipe_id '{recipe.recipe_id}' found in {filename}")
                seen_recipe_ids.add(recipe.recipe_id)
        elif isinstance(parsed, MaterialPresetsKB):
            for mat in parsed.materials:
                if mat.material_id in seen_material_ids:
                    errors.append(f"Duplicate material_id '{mat.material_id}' found in {filename}")
                seen_material_ids.add(mat.material_id)
        elif isinstance(parsed, ClimateZonesKB):
            for zone in parsed.zones:
                if zone.zone_id in seen_zone_ids:
                    errors.append(f"Duplicate zone_id '{zone.zone_id}' found in {filename}")
                seen_zone_ids.add(zone.zone_id)

    unknown_yaml = sorted(p.name for p in kb_dir.glob("*.yaml") if p.name not in KB_FILE_SPECS)
    for extra in unknown_yaml:
        warnings.append(f"Unregistered YAML file present in knowledge_base/: {extra}")

    return YAMLValidationResult(
        valid=len(errors) == 0,
        checked_files=checked_files,
        errors=errors,
        warnings=warnings,
    )

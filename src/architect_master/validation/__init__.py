"""Validation layer exports."""

from __future__ import annotations

from architect_master.validation.domain_validator import validate_project_domain
from architect_master.validation.schema_generator import (
    JSON_SCHEMA_DRAFT_2020_12,
    SCHEMA_REGISTRY,
    build_json_schema,
    generate_all_schemas,
    verify_schemas_in_sync,
)
from architect_master.validation.security import (
    SecurityError,
    escape_html_text,
    escape_maxscript_string,
    escape_python_string,
    parse_xml_file_safely,
    parse_xml_safely,
    resolve_safe_path,
)
from architect_master.validation.yaml_validator import (
    KB_FILE_SPECS,
    YAMLValidationResult,
    load_and_validate_yaml,
    load_yaml_safely,
    validate_data_against_schema,
    validate_knowledge_base,
)

__all__ = [
    "JSON_SCHEMA_DRAFT_2020_12",
    "KB_FILE_SPECS",
    "SCHEMA_REGISTRY",
    "SecurityError",
    "YAMLValidationResult",
    "build_json_schema",
    "escape_html_text",
    "escape_maxscript_string",
    "escape_python_string",
    "generate_all_schemas",
    "load_and_validate_yaml",
    "load_yaml_safely",
    "parse_xml_file_safely",
    "parse_xml_safely",
    "resolve_safe_path",
    "validate_data_against_schema",
    "validate_knowledge_base",
    "validate_project_domain",
    "verify_schemas_in_sync",
]

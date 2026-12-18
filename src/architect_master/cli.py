"""Command-line interface for Architect-Master v1."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from architect_master.ci import (
    evaluate_quality_gate,
    merge_cobertura_files,
    merge_junit_files,
    render_pr_comment,
)
from architect_master.converters import corona_to_cycles_material, cycles_to_corona_material
from architect_master.engines import ChiefArchitectEngine
from architect_master.ingestion import build_project_from_assets
from architect_master.mcp_bridge import MCPTarget, build_mcp_dispatch_plan
from architect_master.models import (
    BuildingTypology,
    CoronaPhysicalMaterial,
    CyclesPrincipledMaterial,
    MasterAuditReport,
    ProjectInput,
    QualityGatePolicy,
)
from architect_master.validation import (
    generate_all_schemas,
    load_and_validate_yaml,
    validate_knowledge_base,
    verify_schemas_in_sync,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


def _cmd_generate_schemas(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    if args.check:
        errors = verify_schemas_in_sync(out_dir)
        if errors:
            for err in errors:
                print(f"[ERROR] {err}", file=sys.stderr)
            return 1
        print(f"[OK] All JSON Schemas in '{out_dir}' are in sync.")
        return 0
    written = generate_all_schemas(out_dir)
    print(f"[OK] Generated {len(written)} JSON Schema files in '{out_dir}'.")
    return 0


def _cmd_validate_kb(args: argparse.Namespace) -> int:
    kb_dir = Path(args.kb_dir)
    schemas_dir = Path(args.schemas_dir) if args.schemas_dir else None
    result = validate_knowledge_base(kb_dir, schemas_dir=schemas_dir)
    for warn in result.warnings:
        print(f"[WARN] {warn}", file=sys.stderr)
    if not result.valid:
        for err in result.errors:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1
    print(f"[OK] Validated {len(result.checked_files)} YAML KB files cleanly.")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    kb_dir = Path(args.kb_dir)
    schemas_dir = Path(args.schemas_dir) if args.schemas_dir else None
    project_path = Path(args.project)
    out_dir = Path(args.out_dir)

    project = load_and_validate_yaml(
        project_path,
        ProjectInput,
        schema_path=(schemas_dir / "project_input.schema.json") if schemas_dir else None,
    )
    engine = ChiefArchitectEngine(kb_dir=kb_dir, schemas_dir=schemas_dir)
    report = engine.run_audit(project, asset_base_dir=project_path.parent)
    written = engine.write_deliverables(report, out_dir)

    print(
        f"[OK] Project '{report.project_name}' audited: "
        f"Overall={report.composite_score.overall_score:.1f} "
        f"({report.composite_score.grade.value}, {report.composite_score.readiness_status}, "
        f"data_confidence={report.composite_score.data_confidence:.0%})"
    )
    for key, path in written.items():
        print(f"  - {key}: {path}")
    return 0


def _cmd_extract_project(args: argparse.Namespace) -> int:
    asset_paths = [Path(p) for p in args.assets]
    project = build_project_from_assets(
        asset_paths,
        project_id=args.project_id,
        name=args.name,
        location=args.location,
        climate_zone=args.climate_zone,
        typology=BuildingTypology(args.typology),
    )
    out_path = Path(args.output)
    # `analyze` resolves asset_paths relative to the YAML's own folder (and refuses paths
    # that escape it), so store them relative to the output file, not the shell's cwd.
    out_dir = out_path.parent.resolve()
    portable_assets: list[str] = []
    for asset in asset_paths:
        try:
            portable_assets.append(asset.resolve().relative_to(out_dir).as_posix())
        except ValueError:
            msg = (
                f"Asset '{asset}' is outside the output folder '{out_dir}'; "
                "'analyze' could not open it. Write the project YAML into the assets' "
                "folder or one of its parent folders."
            )
            raise ValueError(msg) from None
    project = project.model_copy(update={"asset_paths": portable_assets})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.safe_dump(project.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    print(
        f"[OK] Extracted ProjectInput '{project.project_id}' "
        f"({len(project.rooms)} rooms, {project.floors} floors, "
        f"net={project.net_area_sqm:.1f} m²) -> {out_path}"
    )
    return 0


def _cmd_convert_material(args: argparse.Namespace) -> int:
    src_path = Path(args.input)
    dst_path = Path(args.output)
    raw = json.loads(src_path.read_text(encoding="utf-8"))

    if args.source_engine == "corona":
        src_mat = CoronaPhysicalMaterial.model_validate(raw)
        converted = corona_to_cycles_material(src_mat).model_dump()
    else:
        src_mat_c = CyclesPrincipledMaterial.model_validate(raw)
        converted = cycles_to_corona_material(src_mat_c).model_dump()

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text(json.dumps(converted, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Converted material '{src_path}' -> '{dst_path}'.")
    return 0


def _cmd_merge_coverage(args: argparse.Namespace) -> int:
    inputs = [Path(p) for p in args.inputs]
    output = Path(args.output)
    summary = merge_cobertura_files(inputs, output)
    print(
        f"[OK] Merged {summary.input_reports} coverage files ({summary.files_merged} modules): "
        f"line={summary.line_coverage_pct:.2f}%, "
        f"branch={summary.branch_coverage_pct:.2f}% -> {output}"
    )
    return 0


def _cmd_merge_junit(args: argparse.Namespace) -> int:
    inputs = [Path(p) for p in args.inputs]
    output = Path(args.output)
    summary = merge_junit_files(inputs, output, namespace_shards=not args.no_namespace)
    print(
        f"[OK] Merged {summary.input_reports} JUnit files ({summary.suites_merged} suites): "
        f"tests={summary.tests}, failures={summary.failures}, errors={summary.errors}, "
        f"skipped={summary.skipped} -> {output}"
    )
    return 0


def _cmd_quality_gate(args: argparse.Namespace) -> int:
    policy = load_and_validate_yaml(Path(args.policy), QualityGatePolicy)
    result = evaluate_quality_gate(
        policy=policy,
        coverage_xml=Path(args.coverage) if args.coverage else None,
        junit_xml=Path(args.junit) if args.junit else None,
        kb_dir=Path(args.kb_dir) if args.kb_dir else None,
        schemas_dir=Path(args.schemas_dir) if args.schemas_dir else None,
        audit_report_json=Path(args.audit_report) if args.audit_report else None,
    )
    markdown = result.to_markdown_summary()
    if args.summary_md:
        summary_path = Path(args.summary_md)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        with summary_path.open("a", encoding="utf-8") as handle:
            handle.write("\n" + markdown)
    if args.report_json:
        json_path = Path(args.report_json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(result.to_json() + "\n", encoding="utf-8")

    print(markdown)
    return 0 if result.passed else 1


def _cmd_mcp_plan(args: argparse.Namespace) -> int:
    report = MasterAuditReport.model_validate_json(
        Path(args.audit_report).read_text(encoding="utf-8")
    )
    plan = build_mcp_dispatch_plan(
        report, target=MCPTarget(args.target), allow_blocked=args.allow_blocked
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(plan.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] Compiled MCP dispatch plan ({len(plan.calls)} calls, target={plan.target.value}) "
        f"-> {out_path}"
    )
    return 0


def _cmd_pr_comment(args: argparse.Namespace) -> int:
    verdict = json.loads(Path(args.verdict).read_text(encoding="utf-8"))
    report = (
        MasterAuditReport.model_validate_json(Path(args.audit_report).read_text(encoding="utf-8"))
        if args.audit_report
        else None
    )
    body = render_pr_comment(
        verdict,
        report,
        base_line_coverage_pct=args.base_coverage,
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(body, encoding="utf-8")
    print(f"[OK] Rendered PR comment Markdown -> {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="architect-master",
        description=(
            "Architect-Master v1: Architectural Review, Scoring, Render & CI Quality Gate CLI"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate-schemas", help="Generate or verify Draft 2020-12 JSON Schemas")
    p_gen.add_argument("--out-dir", default="schemas", help="Target directory for JSON schemas")
    p_gen.add_argument("--check", action="store_true", help="Fail if schemas are out of sync")
    p_gen.set_defaults(func=_cmd_generate_schemas)

    p_kb = sub.add_parser("validate-kb", help="Validate YAML Knowledge Base against JSON Schemas")
    p_kb.add_argument("--kb-dir", default="knowledge_base", help="Knowledge base directory")
    p_kb.add_argument("--schemas-dir", default="schemas", help="JSON Schemas directory")
    p_kb.set_defaults(func=_cmd_validate_kb)

    p_an = sub.add_parser(
        "analyze", help="Run full Chief Architect audit and generate deliverables"
    )
    p_an.add_argument("project", help="Path to project input YAML file")
    p_an.add_argument("--kb-dir", default="knowledge_base", help="Knowledge base directory")
    p_an.add_argument("--schemas-dir", default="schemas", help="JSON Schemas directory")
    p_an.add_argument("--out-dir", default="out", help="Output directory for generated assets")
    p_an.set_defaults(func=_cmd_analyze)

    p_ext = sub.add_parser(
        "extract-project",
        help="Extract a ProjectInput YAML directly from IFC/DXF/PDF files",
    )
    p_ext.add_argument("assets", nargs="+", help="Input IFC, DXF, or PDF files")
    p_ext.add_argument("--project-id", required=True, help="Canonical project identifier")
    p_ext.add_argument("--name", required=True, help="Human-readable project name")
    p_ext.add_argument("--location", default="İstanbul, Türkiye", help="Project city/region")
    p_ext.add_argument("--climate-zone", default="ts825_bolge_2", help="TS 825 climate zone ID")
    p_ext.add_argument(
        "--typology",
        default="villa",
        choices=[t.value for t in BuildingTypology],
        help="Building typology",
    )
    p_ext.add_argument("--output", required=True, help="Output project YAML path")
    p_ext.set_defaults(func=_cmd_extract_project)

    p_conv = sub.add_parser(
        "convert-material", help="Convert PBR material JSON between Corona and Cycles"
    )
    p_conv.add_argument("--from", dest="source_engine", choices=["corona", "cycles"], required=True)
    p_conv.add_argument("--input", required=True, help="Input material JSON file")
    p_conv.add_argument("--output", required=True, help="Output converted material JSON file")
    p_conv.set_defaults(func=_cmd_convert_material)

    p_cov = sub.add_parser("merge-coverage", help="Merge multiple Cobertura XML coverage files")
    p_cov.add_argument("inputs", nargs="+", help="Input Cobertura XML files")
    p_cov.add_argument("--output", required=True, help="Merged Cobertura XML output path")
    p_cov.set_defaults(func=_cmd_merge_coverage)

    p_junit = sub.add_parser("merge-junit", help="Merge multiple JUnit XML test reports")
    p_junit.add_argument("inputs", nargs="+", help="Input JUnit XML files")
    p_junit.add_argument("--output", required=True, help="Merged JUnit XML output path")
    p_junit.add_argument("--no-namespace", action="store_true", help="Keep original suite names")
    p_junit.set_defaults(func=_cmd_merge_junit)

    p_qg = sub.add_parser("quality-gate", help="Evaluate CI/CD and Architectural Quality Gate")
    p_qg.add_argument("--policy", default="knowledge_base/quality_gate_policy.yaml")
    p_qg.add_argument("--coverage", default=None, help="Merged Cobertura XML path")
    p_qg.add_argument("--junit", default=None, help="Merged JUnit XML path")
    p_qg.add_argument("--kb-dir", default="knowledge_base", help="Knowledge Base directory")
    p_qg.add_argument("--schemas-dir", default="schemas", help="JSON Schemas directory")
    p_qg.add_argument("--audit-report", default=None, help="Optional MasterAuditReport JSON path")
    p_qg.add_argument("--summary-md", default=None, help="Append Markdown summary to this file")
    p_qg.add_argument("--report-json", default=None, help="Write JSON verdict to this file")
    p_qg.set_defaults(func=_cmd_quality_gate)

    p_mcp = sub.add_parser(
        "mcp-plan",
        help="Compile live 3ds Max / Blender / Arch-Render MCP dispatch plan from an audit report",
    )
    p_mcp.add_argument("audit_report", help="Path to MasterAuditReport JSON file")
    p_mcp.add_argument(
        "--target",
        default="all",
        choices=[t.value for t in MCPTarget],
        help="Target MCP server group",
    )
    p_mcp.add_argument("--output", required=True, help="Output MCP dispatch JSON file")
    p_mcp.add_argument(
        "--allow-blocked",
        action="store_true",
        help="Compile a plan even when the audit readiness is 'blocked'",
    )
    p_mcp.set_defaults(func=_cmd_mcp_plan)

    p_pr = sub.add_parser(
        "pr-comment",
        help="Render an idempotent GitHub Pull Request Quality Gate & Score Markdown comment",
    )
    p_pr.add_argument("--verdict", required=True, help="Quality Gate verdict JSON path")
    p_pr.add_argument("--audit-report", default=None, help="Optional MasterAuditReport JSON path")
    p_pr.add_argument("--base-coverage", type=float, default=None, help="Optional base line cov %%")
    p_pr.add_argument("--output", required=True, help="Output Markdown comment path")
    p_pr.set_defaults(func=_cmd_pr_comment)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning POSIX exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        exit_code: int = args.func(args)
        return exit_code
    except Exception as exc:
        print(f"[FATAL] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

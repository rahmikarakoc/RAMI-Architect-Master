"""Chief Architect Engine: end-to-end orchestrator for Architect-Master v1."""

from __future__ import annotations

from pathlib import Path

from architect_master.directors import (
    ConstructionDirector,
    CoronaDirector,
    CyclesDirector,
    InteriorDirector,
    PresentationDirector,
    TechnicalDirector,
    VisualizationDirector,
)
from architect_master.directors.base import findings_to_action_items
from architect_master.ingestion import ingest_asset
from architect_master.models import (
    ActionItem,
    ClimateZonesKB,
    DirectorReport,
    Discipline,
    Finding,
    IngestedAsset,
    MasterAuditReport,
    MaterialPresetsKB,
    ProjectInput,
    RenderRecipesKB,
    RuleDefinition,
    RulesetKB,
    ScoringWeightsKB,
)
from architect_master.scoring import evaluate_composite_score
from architect_master.validation import (
    load_and_validate_yaml,
    validate_knowledge_base,
    validate_project_domain,
)


class ChiefArchitectEngine:
    """Orchestrates ingestion, validation, 8-director review, scoring, render & presentation."""

    def __init__(
        self,
        kb_dir: Path,
        schemas_dir: Path | None = None,
    ) -> None:
        """Load and strictly validate the YAML Knowledge Base at initialization."""
        self.kb_dir = kb_dir
        self.schemas_dir = schemas_dir

        kb_validation = validate_knowledge_base(kb_dir, schemas_dir=schemas_dir)
        if not kb_validation.valid:
            msg = "Knowledge Base validation failed: " + "; ".join(kb_validation.errors)
            raise ValueError(msg)

        self.architecture_kb = load_and_validate_yaml(
            kb_dir / "architecture_rules.yaml",
            RulesetKB,
            schema_path=(schemas_dir / "ruleset_kb.schema.json") if schemas_dir else None,
        )
        self.interior_kb = load_and_validate_yaml(
            kb_dir / "interior_rules.yaml",
            RulesetKB,
            schema_path=(schemas_dir / "ruleset_kb.schema.json") if schemas_dir else None,
        )
        self.construction_kb = load_and_validate_yaml(
            kb_dir / "construction_rules.yaml",
            RulesetKB,
            schema_path=(schemas_dir / "ruleset_kb.schema.json") if schemas_dir else None,
        )
        self.render_recipes_kb = load_and_validate_yaml(
            kb_dir / "render_recipes.yaml",
            RenderRecipesKB,
            schema_path=(schemas_dir / "render_recipes_kb.schema.json") if schemas_dir else None,
        )
        self.material_presets_kb = load_and_validate_yaml(
            kb_dir / "material_presets.yaml",
            MaterialPresetsKB,
            schema_path=(schemas_dir / "material_presets_kb.schema.json") if schemas_dir else None,
        )
        self.scoring_weights_kb = load_and_validate_yaml(
            kb_dir / "scoring_weights.yaml",
            ScoringWeightsKB,
            schema_path=(schemas_dir / "scoring_weights_kb.schema.json") if schemas_dir else None,
        )
        self.climate_zones_kb = load_and_validate_yaml(
            kb_dir / "climate_zones.yaml",
            ClimateZonesKB,
            schema_path=(schemas_dir / "climate_zones_kb.schema.json") if schemas_dir else None,
        )

        self.interior_director = InteriorDirector()
        self.technical_director = TechnicalDirector()
        self.construction_director = ConstructionDirector()
        self.corona_director = CoronaDirector()
        self.cycles_director = CyclesDirector()
        self.visualization_director = VisualizationDirector()
        self.presentation_director = PresentationDirector()

    @property
    def all_rules(self) -> list[RuleDefinition]:
        """Return all declarative domain rules loaded across KB files."""
        return [
            *self.architecture_kb.rules,
            *self.interior_kb.rules,
            *self.construction_kb.rules,
        ]

    def run_audit(
        self,
        project: ProjectInput,
        *,
        asset_base_dir: Path | None = None,
    ) -> MasterAuditReport:
        """Execute full pipeline: Ingest -> Validate -> Review -> Score -> Render -> Present."""
        ingested: list[IngestedAsset] = []
        for raw_path in project.asset_paths:
            asset_path = Path(raw_path)
            ingested.append(ingest_asset(asset_path, base_dir=asset_base_dir))

        domain_findings = validate_project_domain(project)

        rules = self.all_rules
        climate_profile = self.climate_zones_kb.resolve_zone(project.climate_zone)
        interior_report = self.interior_director.review(project, rules=rules)
        technical_report = self.technical_director.review(
            project,
            rules=rules,
            climate_profile=climate_profile,
        )
        construction_report = self.construction_director.review(project, rules=rules)
        corona_report = self.corona_director.review(project, rules=rules)
        cycles_report = self.cycles_director.review(project, rules=rules)
        viz_report = self.visualization_director.review(project, rules=rules)
        pres_report = self.presentation_director.review(project, rules=rules)

        chief_report = DirectorReport(
            discipline=Discipline.CHIEF_ARCHITECT,
            executive_summary=(
                f"Baş Mimar Motoru '{project.name}' için {len(ingested)} harici dosya ve "
                "7 uzman direktör raporunu sentezledi."
            ),
            findings=domain_findings,
            improvements=findings_to_action_items(domain_findings),
            metrics={
                "ingested_asset_count": len(ingested),
                "domain_finding_count": len(domain_findings),
                "gross_area_sqm": project.gross_area_sqm,
                "net_area_sqm": project.net_area_sqm,
            },
        )

        director_reports: dict[Discipline, DirectorReport] = {
            Discipline.CHIEF_ARCHITECT: chief_report,
            Discipline.INTERIOR: interior_report,
            Discipline.TECHNICAL: technical_report,
            Discipline.CONSTRUCTION: construction_report,
            Discipline.CORONA: corona_report,
            Discipline.CYCLES: cycles_report,
            Discipline.VISUALIZATION: viz_report,
            Discipline.PRESENTATION: pres_report,
        }

        all_findings: list[Finding] = [
            finding for report in director_reports.values() for finding in report.findings
        ]

        roadmap: list[ActionItem] = sorted(
            [item for report in director_reports.values() for item in report.improvements],
            key=lambda a: (a.priority, -a.estimated_score_impact),
        )

        composite_score = evaluate_composite_score(
            project,
            all_findings,
            roadmap,
            weights_kb=self.scoring_weights_kb,
            climate_profile=climate_profile,
        )

        shot_plan = self.visualization_director.build_shot_plan(project)
        corona_strategy = self.corona_director.build_strategy(
            project,
            self.render_recipes_kb,
            self.material_presets_kb,
        )
        cycles_strategy = self.cycles_director.build_strategy(
            project,
            self.render_recipes_kb,
            self.material_presets_kb,
        )

        presentation = self.presentation_director.compile_presentation(
            project=project,
            ingested_assets=ingested,
            director_reports=director_reports,
            composite_score=composite_score,
            roadmap=roadmap,
            shots=shot_plan,
            corona_strategy=corona_strategy,
            cycles_strategy=cycles_strategy,
        )

        return MasterAuditReport(
            project_id=project.project_id,
            project_name=project.name,
            ingested_assets=ingested,
            domain_validation_findings=domain_findings,
            director_reports=director_reports,
            composite_score=composite_score,
            prioritized_roadmap=roadmap,
            shot_plan=shot_plan,
            corona_strategy=corona_strategy,
            cycles_strategy=cycles_strategy,
            presentation=presentation,
        )

    def write_deliverables(self, report: MasterAuditReport, output_dir: Path) -> dict[str, Path]:
        """Write JSON audit, Markdown report, HTML board, Corona .ms, and Cycles .py to disk."""
        output_dir.mkdir(parents=True, exist_ok=True)
        written: dict[str, Path] = {}

        json_path = output_dir / f"{report.project_id}_audit_report.json"
        json_path.write_text(
            report.model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
        written["audit_json"] = json_path

        md_path = output_dir / f"{report.project_id}_report.md"
        md_path.write_text(report.presentation.markdown_report, encoding="utf-8")
        written["markdown_report"] = md_path

        html_path = output_dir / f"{report.project_id}_presentation_board.html"
        html_path.write_text(report.presentation.html_board, encoding="utf-8")
        written["html_board"] = html_path

        corona_path = output_dir / report.corona_strategy.script_filename
        corona_path.write_text(report.corona_strategy.generated_script, encoding="utf-8")
        written["corona_script"] = corona_path

        cycles_path = output_dir / report.cycles_strategy.script_filename
        cycles_path.write_text(report.cycles_strategy.generated_script, encoding="utf-8")
        written["cycles_script"] = cycles_path

        return written

"""Presentation Director: generates Turkish Markdown reports and responsive HTML boards."""

from __future__ import annotations

from typing import TYPE_CHECKING

from architect_master.directors.base import BaseDirector
from architect_master.models import (
    ActionItem,
    CompositeScore,
    DirectorReport,
    Discipline,
    Finding,
    IngestedAsset,
    PresentationPackage,
    ProjectInput,
    RenderStrategy,
    RuleDefinition,
    ShotPlan,
)
from architect_master.validation.security import escape_html_text

if TYPE_CHECKING:
    from collections.abc import Mapping


class PresentationDirector(BaseDirector):
    """Compiles executive Markdown reports and standalone responsive HTML presentation boards."""

    discipline = Discipline.PRESENTATION

    def compile_presentation(
        self,
        project: ProjectInput,
        ingested_assets: list[IngestedAsset],
        director_reports: Mapping[Discipline, DirectorReport],
        composite_score: CompositeScore,
        roadmap: list[ActionItem],
        shots: list[ShotPlan],
        corona_strategy: RenderStrategy,
        cycles_strategy: RenderStrategy,
    ) -> PresentationPackage:
        """Build complete Markdown report and XSS-safe standalone HTML architectural board."""
        all_findings: list[Finding] = [
            finding for report in director_reports.values() for finding in report.findings
        ]

        executive_bullets = [
            (
                f"Genel Proje Skoru: {composite_score.overall_score:.1f}/100 "
                f"({composite_score.grade.value}) — Durum: {composite_score.readiness_status}"
            ),
            (
                f"Veri Güveni: %{composite_score.data_confidence * 100:.0f} — "
                + (
                    "Tahmini (ölçülmemiş) girdi grupları: "
                    + ", ".join(composite_score.estimated_fields)
                    if composite_score.estimated_fields
                    else "tüm izlenen girdiler sağlanmış/ölçülmüş"
                )
            ),
            (
                f"Mimari Skor: {composite_score.architecture_score.final_score:.1f} | "
                f"İç Mimarlık Skoru: {composite_score.interior_score.final_score:.1f} | "
                f"Teknik: {composite_score.technical_score.final_score:.1f} | "
                f"Uygulama: {composite_score.construction_score.final_score:.1f}"
            ),
            (
                f"İyileştirme Sonrası Öngörülen Skor: "
                f"{composite_score.projected_score_after_improvements:.1f}/100"
            ),
            (
                f"Üretilen Render Stratejileri: Corona ({corona_strategy.script_filename}) & "
                f"Cycles ({cycles_strategy.script_filename}), {len(shots)} kamera açısı."
            ),
        ]

        md_lines: list[str] = [
            f"# Architect-Master v1 — Mimari Denetim & Sunum Raporu: {project.name}",
            "",
            f"- **Proje ID:** `{project.project_id}`",
            f"- **Konum / İklim:** {project.location} ({project.climate_zone})",
            f"- **Tipoloji:** {project.typology.value}",
            (
                f"- **Alanlar:** Brüt {project.gross_area_sqm:.1f} m² / "
                f"Net {project.net_area_sqm:.1f} m² ({project.floors} kat)"
            ),
            "",
            "## 1. Yönetici Özeti & Skor Kartı",
            "",
            "| Disiplin | Ham Skor | Ceza | Nihai Skor | Not | Kritik Bulgu |",
            "| :--- | :---: | :---: | :---: | :---: | :---: |",
            (
                f"| Mimari (Baş Mimar) | {composite_score.architecture_score.raw_weighted_total:.1f} | "
                f"-{composite_score.architecture_score.penalty_points:.1f} | "
                f"**{composite_score.architecture_score.final_score:.1f}** | "
                f"{composite_score.architecture_score.grade.value} | "
                f"{composite_score.architecture_score.critical_findings_count} |"
            ),
            (
                f"| İç Mimarlık | {composite_score.interior_score.raw_weighted_total:.1f} | "
                f"-{composite_score.interior_score.penalty_points:.1f} | "
                f"**{composite_score.interior_score.final_score:.1f}** | "
                f"{composite_score.interior_score.grade.value} | "
                f"{composite_score.interior_score.critical_findings_count} |"
            ),
            (
                f"| Teknik & MEP | {composite_score.technical_score.raw_weighted_total:.1f} | "
                f"-{composite_score.technical_score.penalty_points:.1f} | "
                f"**{composite_score.technical_score.final_score:.1f}** | "
                f"{composite_score.technical_score.grade.value} | "
                f"{composite_score.technical_score.critical_findings_count} |"
            ),
            (
                f"| Uygulama & Şantiye | {composite_score.construction_score.raw_weighted_total:.1f} | "
                f"-{composite_score.construction_score.penalty_points:.1f} | "
                f"**{composite_score.construction_score.final_score:.1f}** | "
                f"{composite_score.construction_score.grade.value} | "
                f"{composite_score.construction_score.critical_findings_count} |"
            ),
            (
                f"| Görselleştirme | {composite_score.visualization_score.raw_weighted_total:.1f} | "
                f"-{composite_score.visualization_score.penalty_points:.1f} | "
                f"**{composite_score.visualization_score.final_score:.1f}** | "
                f"{composite_score.visualization_score.grade.value} | "
                f"{composite_score.visualization_score.critical_findings_count} |"
            ),
            (
                f"| **GENEL BİLEŞİK SKOR** | — | — | "
                f"**{composite_score.overall_score:.1f}** | "
                f"**{composite_score.grade.value}** | "
                f"`{composite_score.readiness_status}` |"
            ),
            "",
            (
                f"**Veri Güveni:** %{composite_score.data_confidence * 100:.0f} — "
                + (
                    "genel skor, ölçülmemiş/varsayılan girdiler nedeniyle düşürüldü. "
                    "Tahmini girdi grupları: "
                    + ", ".join(f"`{f}`" for f in composite_score.estimated_fields)
                    if composite_score.estimated_fields
                    else "tüm izlenen girdiler sağlanmış/ölçülmüş."
                )
            ),
            "",
            "## 2. Alınan Dosya & Model Envanteri (PDF / DWG / DXF / IFC / Görsel)",
            "",
        ]

        if ingested_assets:
            for asset in ingested_assets:
                status = "OK" if asset.valid else "HATALI"
                md_lines.append(
                    f"- **[{asset.kind.value.upper()} | {status}]** `{asset.path}` — {asset.summary}"
                )
        else:
            md_lines.append(
                "- Harici dosya eklenmedi; yapısal proje YAML spesifikasyonu analiz edildi."
            )

        md_lines.extend(["", "## 3. Direktör Bulguları", ""])
        if all_findings:
            for finding in all_findings:
                loc = f" ({finding.location})" if finding.location else ""
                md_lines.append(
                    f"- **[{finding.severity.value.upper()}] `{finding.rule_id}`** "
                    f"{finding.title}{loc}: {finding.description} "
                    f"→ *Öneri:* {finding.recommendation}"
                )
        else:
            md_lines.append("- Kritik veya yüksek öncelikli kural ihlali tespit edilmedi.")

        md_lines.extend(["", "## 4. Önceliklendirilmiş İyileştirme Yol Haritası", ""])
        for item in roadmap:
            md_lines.append(
                f"{item.priority}. **[{item.discipline.value}] {item.title}** "
                f"(+{item.estimated_score_impact:.1f} puan): {item.action}"
            )

        md_lines.extend(
            [
                "",
                "## 5. Kamera & Görselleştirme Planı (Corona & Cycles)",
                "",
                "| Kamera | Başlık | Atmosfer | Lens | Hedef Mekân |",
                "| :--- | :--- | :--- | :---: | :--- |",
            ]
        )
        for shot in shots:
            md_lines.append(
                f"| `{shot.shot_id}` | {shot.title} | `{shot.mood.value}` | "
                f"{shot.camera_lens_mm:.0f} mm | {shot.target_space} |"
            )

        markdown_report = "\n".join(md_lines) + "\n"
        html_board = self._render_html_board(
            project=project,
            composite_score=composite_score,
            findings=all_findings,
            shots=shots,
            corona_strategy=corona_strategy,
            cycles_strategy=cycles_strategy,
        )

        return PresentationPackage(
            markdown_report=markdown_report,
            html_board=html_board,
            executive_bullets=executive_bullets,
            deliverable_files=[
                f"{project.project_id}_audit_report.json",
                f"{project.project_id}_report.md",
                f"{project.project_id}_presentation_board.html",
                corona_strategy.script_filename,
                cycles_strategy.script_filename,
            ],
        )

    def _render_html_board(
        self,
        *,
        project: ProjectInput,
        composite_score: CompositeScore,
        findings: list[Finding],
        shots: list[ShotPlan],
        corona_strategy: RenderStrategy,
        cycles_strategy: RenderStrategy,
    ) -> str:
        safe_name = escape_html_text(project.name)
        safe_loc = escape_html_text(project.location)
        safe_status = escape_html_text(composite_score.readiness_status)

        finding_rows = (
            "\n".join(
                "<tr>"
                f"<td><code>{escape_html_text(f.rule_id)}</code></td>"
                f"<td><span class='badge {escape_html_text(f.severity.value)}'>"
                f"{escape_html_text(f.severity.value.upper())}</span></td>"
                f"<td>{escape_html_text(f.title)}</td>"
                f"<td>{escape_html_text(f.recommendation)}</td>"
                "</tr>"
                for f in findings
            )
            or "<tr><td colspan='4'>Kritik bulgu tespit edilmedi.</td></tr>"
        )

        shot_cards = "\n".join(
            "<div class='card'>"
            f"<h3>{escape_html_text(s.shot_id)} · {escape_html_text(s.title)}</h3>"
            f"<p><strong>Atmosfer:</strong> {escape_html_text(s.mood.value)} | "
            f"<strong>Lens:</strong> {s.camera_lens_mm:.0f} mm</p>"
            f"<p>{escape_html_text(s.framing_notes)}</p>"
            "</div>"
            for s in shots
        )

        return f"""<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Architect-Master Sunum Paftası — {safe_name}</title>
  <style>
    :root {{ --bg: #0f1115; --panel: #181c23; --text: #edf2f7; --muted: #9aa5b1; --accent: #d4a373; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }}
    header {{ padding: 2.5rem 3rem; border-bottom: 1px solid #2a3140; background: linear-gradient(135deg, #161b24, #0f1115); }}
    h1 {{ margin: 0 0 0.4rem; font-size: 2rem; letter-spacing: 0.02em; }}
    .subtitle {{ color: var(--muted); margin: 0; }}
    main {{ max-width: 1200px; margin: 0 auto; padding: 2rem 3rem 4rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
    .kpi {{ background: var(--panel); border: 1px solid #2a3140; border-radius: 10px; padding: 1.25rem; }}
    .kpi .val {{ font-size: 1.9rem; font-weight: 700; color: var(--accent); }}
    .kpi .lbl {{ font-size: 0.85rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--panel); border-radius: 8px; overflow: hidden; margin-bottom: 2rem; }}
    th, td {{ padding: 0.8rem 1rem; border-bottom: 1px solid #262d3b; text-align: left; font-size: 0.92rem; }}
    th {{ background: #1e2430; color: var(--accent); }}
    .badge {{ padding: 0.2rem 0.5rem; border-radius: 4px; font-size: 0.75rem; font-weight: 700; }}
    .badge.critical {{ background: #7f1d1d; color: #fecaca; }}
    .badge.high {{ background: #7c2d12; color: #fed7aa; }}
    .badge.medium {{ background: #713f12; color: #fef08a; }}
    .badge.low {{ background: #1e3a5f; color: #bfdbfe; }}
    .card {{ background: var(--panel); border: 1px solid #2a3140; border-radius: 10px; padding: 1rem 1.25rem; }}
    .card h3 {{ margin-top: 0; color: var(--accent); font-size: 1rem; }}
  </style>
</head>
<body>
  <header>
    <h1>{safe_name} — Architect-Master v1 Sunum Paftası</h1>
    <p class="subtitle">{safe_loc} · Brüt {project.gross_area_sqm:.1f} m² / Net {project.net_area_sqm:.1f} m² · Durum: {safe_status}</p>
  </header>
  <main>
    <section class="grid">
      <div class="kpi"><div class="lbl">Genel Skor</div><div class="val">{composite_score.overall_score:.1f} ({escape_html_text(composite_score.grade.value)})</div></div>
      <div class="kpi"><div class="lbl">Mimari Skor</div><div class="val">{composite_score.architecture_score.final_score:.1f}</div></div>
      <div class="kpi"><div class="lbl">İç Mimarlık</div><div class="val">{composite_score.interior_score.final_score:.1f}</div></div>
      <div class="kpi"><div class="lbl">Teknik &amp; MEP</div><div class="val">{composite_score.technical_score.final_score:.1f}</div></div>
      <div class="kpi"><div class="lbl">Uygulama</div><div class="val">{composite_score.construction_score.final_score:.1f}</div></div>
    </section>

    <h2>Denetim Bulguları</h2>
    <table>
      <thead><tr><th>Kural</th><th>Önem</th><th>Başlık</th><th>Öneri</th></tr></thead>
      <tbody>{finding_rows}</tbody>
    </table>

    <h2>Görselleştirme &amp; Kamera Planı</h2>
    <p>Corona Betiği: <code>{escape_html_text(corona_strategy.script_filename)}</code> · Cycles Betiği: <code>{escape_html_text(cycles_strategy.script_filename)}</code></p>
    <section class="grid">{shot_cards}</section>
  </main>
</body>
</html>
"""

    def review(
        self,
        project: ProjectInput,
        rules: list[RuleDefinition] | None = None,
    ) -> DirectorReport:
        """Emit Presentation Director summary metadata."""
        _ = rules
        return DirectorReport(
            discipline=Discipline.PRESENTATION,
            executive_summary=(
                f"Sunum Direktörü '{project.name}' için Türkçe yönetici raporu, "
                "JSON denetim paketi ve duyarlı HTML sunum paftasını derlemeye hazır."
            ),
            findings=[],
            improvements=[],
            metrics={"language": project.visualization.language},
        )

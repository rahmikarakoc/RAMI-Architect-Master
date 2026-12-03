"""Interior Score Engine: deterministic weighted interior architecture evaluator."""

from __future__ import annotations

from statistics import mean
from typing import TYPE_CHECKING

from architect_master.converters.corona_cycles import clamp
from architect_master.models import (
    CriterionScore,
    Discipline,
    DisciplineScore,
    Finding,
    ProjectInput,
    ScoreGrade,
    Severity,
)
from architect_master.scoring.architecture_scorer import DEFAULT_PENALTIES

if TYPE_CHECKING:
    from architect_master.models import ScoringWeightsKB

DEFAULT_INTERIOR_WEIGHTS: dict[str, float] = {
    "ergonomics_clearances": 0.20,
    "spatial_proportion_ceiling": 0.14,
    "daylight_glare_comfort": 0.16,
    "lighting_layer_hierarchy": 0.16,
    "acoustic_comfort": 0.14,
    "material_tactile_harmony": 0.10,
    "storage_functionality": 0.10,
}


def _score_ergonomics(project: ProjectInput) -> tuple[float, str]:
    clearances = [r.circulation_clearance_m for r in project.rooms]
    min_clr = min(clearances)
    avg_clr = mean(clearances)
    min_score = 100.0 if min_clr >= 0.90 else max(25.0, (min_clr / 0.90) * 90.0)
    avg_score = clamp((avg_clr / 1.15) * 100.0, 40.0, 100.0)
    total = 0.60 * min_score + 0.40 * avg_score
    return (
        round(total, 2),
        f"Minimum dolaşım açıklığı {min_clr:.2f} m, ortalama {avg_clr:.2f} m (Neufert >= 0.90 m).",
    )


def _score_proportion_ceiling(project: ProjectInput) -> tuple[float, str]:
    heights = [r.ceiling_height_m for r in project.rooms]
    min_h = min(heights)
    avg_h = mean(heights)
    if min_h < 2.40:
        h_score = 45.0
    elif min_h < 2.70:
        h_score = 72.0 + ((min_h - 2.40) / 0.30) * 15.0
    else:
        h_score = min(100.0, 88.0 + (avg_h - 2.70) * 18.0)
    return (
        round(h_score, 2),
        f"Net tavan yüksekliği min {min_h:.2f} m, ortalama {avg_h:.2f} m.",
    )


def _score_daylight_comfort(project: ProjectInput) -> tuple[float, str]:
    dfs = [r.daylight_factor_pct for r in project.rooms]
    avg_df = mean(dfs)
    min_df = min(dfs)
    avg_s = clamp((avg_df / 2.8) * 100.0, 20.0, 100.0)
    min_s = 100.0 if min_df >= 1.5 else clamp((min_df / 1.5) * 85.0, 20.0, 100.0)
    total = 0.65 * avg_s + 0.35 * min_s
    return (
        round(total, 2),
        f"İç mekân gün ışığı faktörü ort %{avg_df:.2f}, min %{min_df:.2f}.",
    )


def _score_lighting_layers(project: ProjectInput) -> tuple[float, str]:
    layer_scores: list[float] = []
    lux_scores: list[float] = []
    for room in project.rooms:
        unique_layers = {layer.lower() for layer in room.lighting_layers}
        if {"ambient", "task", "accent"}.issubset(unique_layers):
            layer_scores.append(100.0)
        elif len(unique_layers) >= 2:
            layer_scores.append(80.0)
        elif len(unique_layers) == 1:
            layer_scores.append(55.0)
        else:
            layer_scores.append(20.0)

        lux_scores.append(100.0 if 150.0 <= room.illuminance_lux <= 600.0 else 70.0)

    total = 0.65 * mean(layer_scores) + 0.35 * mean(lux_scores)
    return (
        round(total, 2),
        f"Aydınlatma katman skoru {mean(layer_scores):.1f}, ortalama aydınlık düzeyi "
        f"{mean(r.illuminance_lux for r in project.rooms):.0f} lux.",
    )


def _score_acoustics(project: ProjectInput) -> tuple[float, str]:
    rt_values = [r.acoustic_rt60_s for r in project.rooms]
    avg_rt = mean(rt_values)
    max_rt = max(rt_values)
    if max_rt <= 0.65:
        score = 96.0
    elif max_rt <= 0.85:
        score = 80.0 + ((0.85 - max_rt) / 0.20) * 14.0
    else:
        score = max(30.0, 80.0 - (max_rt - 0.85) * 60.0)
    return (
        round(score, 2),
        f"Akustik çınlama süresi (RT60) ort {avg_rt:.2f} s, maks {max_rt:.2f} s (hedef <= 0.65 s).",
    )


def _score_material_harmony(project: ProjectInput) -> tuple[float, str]:
    defined_rooms = sum(1 for r in project.rooms if len(r.primary_materials) >= 2)
    coverage = defined_rooms / len(project.rooms)
    palette_size = len(
        {mat.lower() for r in project.rooms for mat in r.primary_materials}
        | {m.lower() for m in project.visualization.materials_in_scene}
    )
    cohesion = 96.0 if 3 <= palette_size <= 9 else 76.0 if palette_size > 0 else 40.0
    total = 0.55 * (coverage * 100.0) + 0.45 * cohesion
    return (
        round(total, 2),
        f"Malzeme tanımlı mahal oranı %{coverage * 100:.0f}, toplam palet {palette_size} malzeme.",
    )


def _score_storage_functionality(project: ProjectInput) -> tuple[float, str]:
    avg_storage = mean(r.storage_ratio_pct for r in project.rooms)
    if avg_storage >= 10.0:
        score = 95.0
    elif avg_storage >= 7.0:
        score = 78.0 + ((avg_storage - 7.0) / 3.0) * 17.0
    else:
        score = max(35.0, (avg_storage / 7.0) * 75.0)
    return (
        round(score, 2),
        f"Ortalama depolama oranı %{avg_storage:.1f} (hedef >= %8-10).",
    )


def evaluate_interior_score(
    project: ProjectInput,
    findings: list[Finding],
    weights_kb: ScoringWeightsKB | None = None,
) -> DisciplineScore:
    """Compute the deterministic Interior Architecture Score (0-100)."""
    weights = (
        weights_kb.get_interior_weights(project.typology)
        if weights_kb
        else DEFAULT_INTERIOR_WEIGHTS
    )
    penalties = weights_kb.severity_penalties if weights_kb else DEFAULT_PENALTIES

    evaluators: dict[str, tuple[str, tuple[float, str]]] = {
        "ergonomics_clearances": ("Ergonomi & Dolaşım Açıklıkları", _score_ergonomics(project)),
        "spatial_proportion_ceiling": (
            "Mekân Oranı & Tavan Yüksekliği",
            _score_proportion_ceiling(project),
        ),
        "daylight_glare_comfort": ("Gün Işığı & Kamaşma Konforu", _score_daylight_comfort(project)),
        "lighting_layer_hierarchy": (
            "Aydınlatma Katman Hiyerarşisi",
            _score_lighting_layers(project),
        ),
        "acoustic_comfort": ("Akustik Konfor (RT60)", _score_acoustics(project)),
        "material_tactile_harmony": (
            "Malzeme & Dokusal Bütünlük",
            _score_material_harmony(project),
        ),
        "storage_functionality": (
            "Depolama & Fonksiyonellik",
            _score_storage_functionality(project),
        ),
    }

    criteria: list[CriterionScore] = []
    raw_total = 0.0
    for key, (label, (raw_score, rationale)) in evaluators.items():
        w = weights.get(key, DEFAULT_INTERIOR_WEIGHTS[key])
        weighted = round(raw_score * w, 3)
        raw_total += weighted
        criteria.append(
            CriterionScore(
                criterion_id=key,
                label=label,
                weight=w,
                raw_score=raw_score,
                weighted_score=weighted,
                rationale=rationale,
            )
        )

    relevant = [f for f in findings if f.discipline == Discipline.INTERIOR]
    penalty_points = round(
        min(45.0, sum(penalties.get(f.severity, 0.0) for f in relevant)),
        2,
    )
    final_score = round(clamp(raw_total - penalty_points, 0.0, 100.0), 2)

    return DisciplineScore(
        discipline=Discipline.INTERIOR,
        raw_weighted_total=round(clamp(raw_total, 0.0, 100.0), 2),
        penalty_points=penalty_points,
        final_score=final_score,
        grade=ScoreGrade.from_score(final_score),
        criteria=criteria,
        critical_findings_count=sum(1 for f in relevant if f.severity == Severity.CRITICAL),
        high_findings_count=sum(1 for f in relevant if f.severity == Severity.HIGH),
    )

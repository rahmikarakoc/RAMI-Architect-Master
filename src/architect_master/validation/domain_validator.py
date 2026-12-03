"""Domain-level architectural and physical consistency validator."""

from __future__ import annotations

from typing import TYPE_CHECKING

from architect_master.models import Discipline, Finding, Severity

if TYPE_CHECKING:
    from architect_master.models import ProjectInput


def validate_project_domain(project: ProjectInput) -> list[Finding]:
    """Run cross-field architectural, geometric, and physical consistency checks."""
    findings: list[Finding] = []

    total_room_area = sum(r.area_sqm for r in project.rooms)
    if total_room_area > project.net_area_sqm * 1.05:
        findings.append(
            Finding(
                rule_id="DOM-001",
                discipline=Discipline.CHIEF_ARCHITECT,
                severity=Severity.HIGH,
                title="Mahal alan toplamı net alanı aşıyor",
                description=(
                    f"Tanımlanan mahal alanları toplamı ({total_room_area:.1f} m²), "
                    f"proje net alanından ({project.net_area_sqm:.1f} m²) %5'ten fazla yüksek."
                ),
                recommendation=(
                    "Mahal listesi metrekarelerini ve net/brüt alan tablosunu mimari plan "
                    "üzerinden yeniden doğrulayın."
                ),
                metric_name="room_area_vs_net_area_ratio",
                observed_value=round(total_room_area / project.net_area_sqm, 3),
                expected_value="<= 1.05",
            )
        )

    efficiency_ratio = project.net_area_sqm / project.gross_area_sqm
    if efficiency_ratio < 0.62:
        findings.append(
            Finding(
                rule_id="DOM-002",
                discipline=Discipline.CHIEF_ARCHITECT,
                severity=Severity.MEDIUM,
                title="Düşük net/brüt alan verimliliği",
                description=(
                    f"Net/brüt oranı {efficiency_ratio:.2%} düzeyinde; sirkülasyon ve çekirdek "
                    "kayıpları optimum mimari verimliliğin altında."
                ),
                recommendation=(
                    "Koridor uzunluklarını, ıslak hacim şaftlarını ve duvar kalınlığı kayıplarını "
                    "optimize ederek net/brüt oranını en az %72 seviyesine yaklaştırın."
                ),
                metric_name="net_to_gross_ratio",
                observed_value=round(efficiency_ratio, 3),
                expected_value=">= 0.72",
            )
        )

    for room in project.rooms:
        slab_m = project.structure.slab_thickness_mm / 1000.0
        span_floors = 2 if (room.is_double_height and project.floors >= 2) else 1
        max_clear_height = (project.floor_to_floor_height_m * span_floors) - slab_m
        if room.ceiling_height_m > max_clear_height + 0.01 and project.floors > 1:
            findings.append(
                Finding(
                    rule_id="DOM-003",
                    discipline=Discipline.TECHNICAL,
                    severity=Severity.CRITICAL,
                    title=f"'{room.name}' tavan yüksekliği kat yüksekliğiyle çakışıyor",
                    description=(
                        f"'{room.name}' için tanımlanan net tavan yüksekliği "
                        f"({room.ceiling_height_m:.2f} m), döşeme kalınlığı düşüldüğünde "
                        f"kalan yapısal boşluğu ({max_clear_height:.2f} m) aşıyor."
                    ),
                    recommendation=(
                        "Kat-kat yüksekliğini artırın veya asma tavan / MEP plenum kotunu "
                        "yapısal döşeme kalınlığıyla uyumlu hale getirin."
                    ),
                    metric_name="ceiling_vs_structural_clearance",
                    observed_value=round(room.ceiling_height_m, 2),
                    expected_value=f"<= {max_clear_height:.2f} m",
                    location=room.name,
                )
            )

    min_slab_for_span_mm = (project.structure.max_span_m * 1000.0) / 32.0
    if project.structure.slab_thickness_mm < min_slab_for_span_mm:
        findings.append(
            Finding(
                rule_id="DOM-004",
                discipline=Discipline.TECHNICAL,
                severity=Severity.HIGH,
                title="Açıklık / döşeme kalınlığı oranı sehim riski taşıyor",
                description=(
                    f"{project.structure.max_span_m:.1f} m maksimum açıklık için "
                    f"{project.structure.slab_thickness_mm:.0f} mm döşeme kalınlığı "
                    f"(L/32 = {min_slab_for_span_mm:.0f} mm) sınırının altında."
                ),
                recommendation=(
                    "Statik mühendislik hesabıyla döşeme kalınlığını artırın, kirişli/kaset "
                    "sisteme geçin veya ard-germe çözümü değerlendirin."
                ),
                metric_name="span_to_slab_ratio",
                observed_value=round(
                    (project.structure.max_span_m * 1000.0) / project.structure.slab_thickness_mm,
                    1,
                ),
                expected_value="<= 32.0",
            )
        )

    if (
        project.construction.building_max_length_m > project.construction.expansion_joint_spacing_m
        and project.construction.expansion_joint_spacing_m < 10.0
    ):
        findings.append(
            Finding(
                rule_id="DOM-005",
                discipline=Discipline.CONSTRUCTION,
                severity=Severity.MEDIUM,
                title="Dilatasyon derzi aralığı yapı geometrisiyle uyumsuz",
                description="Dilatasyon derzi aralığı olağandışı derecede sık tanımlanmış.",
                recommendation="Dilatasyon konumlarını taşıyıcı sistem akslarıyla hizalayın.",
            )
        )

    return findings

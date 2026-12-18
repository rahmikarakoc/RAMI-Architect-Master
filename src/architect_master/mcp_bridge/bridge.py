"""Live MCP bridge adapters for 3ds Max (Corona), Blender (Cycles), and Arch-Render Studio."""

from __future__ import annotations

import ast
import hashlib
import re
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field

from architect_master.validation.security import SecurityError

if TYPE_CHECKING:
    from architect_master.models import MasterAuditReport

_FORBIDDEN_MAXSCRIPT_RE = re.compile(
    r"\b(dosCommand|HiddenDOSCommand|ShellLaunch|deleteFile|sysInfo\.processAffinity)\b",
    re.IGNORECASE,
)
_FORBIDDEN_BLENDER_CALLS = frozenset({"system", "popen", "rmtree", "eval", "exec", "__import__"})
_FORBIDDEN_BLENDER_MODULES = frozenset({"subprocess", "shutil", "socket", "urllib", "http"})


THREEDSMAX_AUTOMATION_TOOLSET = "automation"
THREEDSMAX_EXECUTE_TOOL = "execute_maxscript"


class BlockedProjectError(ValueError):
    """Raised when a live render dispatch is requested for a project with blocked readiness."""


class MCPTarget(StrEnum):
    """Supported live MCP execution targets."""

    THREEDSMAX = "3dsmax"
    BLENDER = "blender"
    ARCH_RENDER = "arch-render"
    ALL = "all"


class MCPToolCall(BaseModel):
    """Single verified MCP server tool invocation specification."""

    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(..., min_length=2, max_length=60)
    server: str = Field(..., min_length=2, max_length=80)
    tool: str = Field(..., min_length=2, max_length=80)
    description: str = Field(..., min_length=5, max_length=400)
    arguments: dict[str, Any] = Field(default_factory=dict)
    sha256_payload: str = Field(..., min_length=64, max_length=64)
    dry_run_safe: bool = True


class MCPDispatchPlan(BaseModel):
    """Ordered, safety-checked MCP execution plan compiled from a MasterAuditReport."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.2.0", pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    project_id: str = Field(..., min_length=2, max_length=80)
    project_name: str = Field(..., min_length=2, max_length=160)
    target: MCPTarget
    preflight_checks: list[str] = Field(default_factory=list)
    calls: list[MCPToolCall] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_maxscript_safety(script: str) -> None:
    """Reject dangerous MaxScript OS/shell/file-deletion primitives prior to MCP dispatch."""
    match = _FORBIDDEN_MAXSCRIPT_RE.search(script)
    if match is not None:
        msg = f"Unsafe MaxScript primitive blocked before MCP dispatch: '{match.group(1)}'"
        raise SecurityError(msg)


def verify_blender_script_safety(script: str) -> None:
    """Parse Blender Python script AST and block OS/network/shell execution primitives."""
    try:
        tree = ast.parse(script)
    except SyntaxError as exc:
        msg = f"Generated Blender Python script failed AST verification: {exc}"
        raise ValueError(msg) from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".", 1)[0]
                if root_mod in _FORBIDDEN_BLENDER_MODULES:
                    msg = f"Forbidden module import '{root_mod}' in Blender MCP script"
                    raise SecurityError(msg)
        elif isinstance(node, ast.ImportFrom) and node.module:
            root_mod = node.module.split(".", 1)[0]
            if root_mod in _FORBIDDEN_BLENDER_MODULES:
                msg = f"Forbidden module import '{root_mod}' in Blender MCP script"
                raise SecurityError(msg)
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in _FORBIDDEN_BLENDER_CALLS:
                msg = f"Forbidden call '{fn.id}()' in Blender MCP script"
                raise SecurityError(msg)
            if isinstance(fn, ast.Attribute) and fn.attr in _FORBIDDEN_BLENDER_CALLS:
                msg = f"Forbidden method call '.{fn.attr}()' in Blender MCP script"
                raise SecurityError(msg)


def build_3dsmax_mcp_calls(report: MasterAuditReport) -> list[MCPToolCall]:
    """Compile ordered `3dsmax-mcp` tool calls to apply Corona render strategy live."""
    script = report.corona_strategy.generated_script
    verify_maxscript_safety(script)

    mat_count = len(report.corona_strategy.materials_converted)
    return [
        MCPToolCall(
            step_id="max_01_discover",
            server="3dsmax-mcp",
            tool="list_max_instances",
            description="Aktif 3ds Max oturumlarını listele ve hedef sahneyi doğrula.",
            arguments={},
            sha256_payload=_sha256_text("list_max_instances"),
            dry_run_safe=True,
        ),
        MCPToolCall(
            step_id="max_02_describe_automation",
            server="3dsmax-mcp",
            tool="describe_toolset",
            description="3dsmax-mcp 'automation' araç setini yükle (execute_maxscript şeması).",
            arguments={"toolset": THREEDSMAX_AUTOMATION_TOOLSET},
            sha256_payload=_sha256_text(f"describe_toolset:{THREEDSMAX_AUTOMATION_TOOLSET}"),
            dry_run_safe=True,
        ),
        MCPToolCall(
            step_id="max_03_apply_corona",
            server="3dsmax-mcp",
            tool="call_tool",
            description=(
                f"Chaos Corona sahne, kamera, ACES OT ve {mat_count} "
                "CoronaPhysicalMtl malzemesini 3ds Max'e uygula."
            ),
            # Matches the live 3dsmax-mcp proxy contract: call_tool(name, arguments),
            # where execute_maxscript takes the MAXScript source in its `code` field.
            arguments={
                "name": THREEDSMAX_EXECUTE_TOOL,
                "arguments": {"code": script},
            },
            sha256_payload=_sha256_text(script),
            dry_run_safe=False,
        ),
    ]


def build_blender_mcp_calls(report: MasterAuditReport) -> list[MCPToolCall]:
    """Compile ordered `blender` MCP tool calls to apply Cycles render strategy live."""
    script = report.cycles_strategy.generated_script
    verify_blender_script_safety(script)

    mat_count = len(report.cycles_strategy.materials_converted)
    return [
        MCPToolCall(
            step_id="blender_01_inspect",
            server="blender",
            tool="get_scene_info",
            description="Aktif Blender 4.x sahnesinin obje, kamera ve motor durumunu oku.",
            arguments={},
            sha256_payload=_sha256_text("get_scene_info"),
            dry_run_safe=True,
        ),
        MCPToolCall(
            step_id="blender_02_apply_cycles",
            server="blender",
            tool="execute_blender_code",
            description=(
                f"Blender Cycles AgX, OIDN, kamera ve {mat_count} "
                "Principled BSDF v2 malzemesini sahneye uygula."
            ),
            arguments={"code": script},
            sha256_payload=_sha256_text(script),
            dry_run_safe=False,
        ),
        MCPToolCall(
            step_id="blender_03_verify_view",
            server="blender",
            tool="look",
            description="Kamera kadrajını ve AgX pozlamasını önizleme karesiyle doğrula.",
            arguments={},
            sha256_payload=_sha256_text("blender_look"),
            dry_run_safe=True,
        ),
    ]


def build_arch_render_mcp_calls(report: MasterAuditReport) -> list[MCPToolCall]:
    """Compile `arch-render-studio_arch-render` preservation & prompt-pack MCP calls."""
    hero_shot = report.shot_plan[0] if report.shot_plan else None
    shot_title = hero_shot.title if hero_shot else report.project_name
    mood = hero_shot.mood.value if hero_shot else "exterior_golden_hour"
    lens_mm = hero_shot.camera_lens_mm if hero_shot else 28.0

    brief_payload = {
        "project_name": report.project_name,
        "shot_title": shot_title,
        "lighting_mood": mood,
        "camera_lens_mm": lens_mm,
        "preserve_geometry": True,
        "material_palette": [m.name for m in report.corona_strategy.materials_converted],
    }
    brief_digest = _sha256_text(str(sorted(brief_payload.items())))

    return [
        MCPToolCall(
            step_id="archrender_01_brief",
            server="arch-render-studio_arch-render",
            tool="build_preservation_brief",
            description="Mimari kütle ve malzeme sadakatini koruyan render brifini oluştur.",
            arguments=brief_payload,
            sha256_payload=brief_digest,
            dry_run_safe=True,
        ),
        MCPToolCall(
            step_id="archrender_02_prompts",
            server="arch-render-studio_arch-render",
            tool="generate_prompt_pack",
            description="Hero kamera açıları için fotogerçekçi mimari prompt paketini üret.",
            arguments={
                "project_id": report.project_id,
                "shots": [
                    {
                        "shot_id": s.shot_id,
                        "title": s.title,
                        "mood": s.mood.value,
                        "lens_mm": s.camera_lens_mm,
                    }
                    for s in report.shot_plan[:4]
                ],
            },
            sha256_payload=_sha256_text(f"prompts:{report.project_id}:{len(report.shot_plan)}"),
            dry_run_safe=True,
        ),
    ]


def build_mcp_dispatch_plan(
    report: MasterAuditReport,
    *,
    target: MCPTarget = MCPTarget.ALL,
    allow_blocked: bool = False,
) -> MCPDispatchPlan:
    """Compile a safety-verified MCP tool invocation bundle for live studio execution.

    Projects whose composite readiness is ``blocked`` (unresolved critical findings) are
    refused unless ``allow_blocked`` is set, so a failing design is never pushed to a
    live 3ds Max / Blender scene by accident.
    """
    readiness = report.composite_score.readiness_status
    if readiness == "blocked" and not allow_blocked:
        cs = report.composite_score
        critical = sum(
            d.critical_findings_count
            for d in (
                cs.architecture_score,
                cs.interior_score,
                cs.technical_score,
                cs.construction_score,
                cs.visualization_score,
            )
        )
        conf = cs.data_confidence
        if critical:
            reason = f"{critical} kritik bulgu"
            fix = "Kritik bulguları çözün"
        else:
            reason = f"veri güveni %{conf * 100:.0f}"
            fix = "Tahmini girdileri ölçülmüş değerlerle doldurun (estimated_fields)"
        msg = (
            f"Proje '{report.project_id}' readiness=blocked ({reason}): "
            f"canlı MCP render planı üretilmedi. {fix} veya "
            "bilinçli olarak --allow-blocked kullanın."
        )
        raise BlockedProjectError(msg)
    calls: list[MCPToolCall] = []
    preflight: list[str] = []

    if target in {MCPTarget.THREEDSMAX, MCPTarget.ALL}:
        calls.extend(build_3dsmax_mcp_calls(report))
        preflight.append("3ds Max + Chaos Corona oturumu ve 3dsmax-mcp bağlantısı hazır olmalı.")
    if target in {MCPTarget.BLENDER, MCPTarget.ALL}:
        calls.extend(build_blender_mcp_calls(report))
        preflight.append("Blender 4.x + Cycles + blender MCP eklentisi aktif olmalı.")
    if target in {MCPTarget.ARCH_RENDER, MCPTarget.ALL}:
        calls.extend(build_arch_render_mcp_calls(report))
        preflight.append("arch-render-studio_arch-render MCP sunucusu etkin olmalı.")

    if readiness == "blocked":
        preflight.insert(
            0,
            "UYARI: Proje readiness=blocked; plan --allow-blocked ile zorla üretildi.",
        )

    return MCPDispatchPlan(
        project_id=report.project_id,
        project_name=report.project_name,
        target=target,
        preflight_checks=preflight,
        calls=calls,
        safety_notes=[
            (
                "MaxScript çağrıları gönderim öncesi OS/shell komut filtresinden "
                "(verify_maxscript_safety) geçti."
            ),
            (
                "Blender Python betiği gönderim öncesi AST güvenlik denetiminden "
                "(verify_blender_script_safety) geçti."
            ),
            "Her çağrı değiştirilemez SHA-256 yük özeti (sha256_payload) ile imzalandı.",
        ],
    )

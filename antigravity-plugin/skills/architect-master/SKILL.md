---
name: architect-master
description: Run the Architect-Master v1 multi-director architectural pipeline (Chief Architect, Interior, Technical, Construction, Corona, Cycles, Visualization, Presentation) on PDF/DWG/DXF/IFC/Image inputs and project specs.
---

# Architect-Master v1 Skill

## Pipeline
`PDF / DWG / DXF / IFC / Images -> Analyze -> Review -> Improve -> Generate Reports -> Generate Render Strategies -> Generate Presentation Assets`

## Commands
- `architect-master analyze <project.yaml> --kb-dir knowledge_base --schemas-dir schemas --out-dir out`
- `architect-master validate-kb --kb-dir knowledge_base --schemas-dir schemas`
- `architect-master generate-schemas --out-dir schemas --check`
- `architect-master convert-material --from corona --input mat.json --output mat_cycles.json`
- `architect-master merge-coverage cov-*.xml --output merged/coverage.xml`
- `architect-master merge-junit junit-*.xml --output merged/junit.xml`
- `architect-master quality-gate --policy knowledge_base/quality_gate_policy.yaml --coverage merged/coverage.xml --junit merged/junit.xml`

## MCP Integrations
- **3ds Max / Corona**: Execute generated `*_corona_setup.ms` via `3dsmax-mcp` when a 3ds Max instance is active.
- **Blender / Cycles**: Execute generated `*_cycles_setup.py` via `blender` MCP (`execute_blender_code`).
- **Photorealistic Visual Review**: Pair shot plans with `arch-render-studio_arch-render` preservation briefs.

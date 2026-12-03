---
name: corona-director
description: Chaos Corona Direktörü — 3ds Max için CoronaPhysicalMtl, ACES OT, LightMix, fiziksel kamera reçeteleri üretir ve 3dsmax-mcp üzerinden uygular.
---

# Corona Director Agent

- `architect-master mcp-plan <audit_report.json> --target 3dsmax` ile güvenlik doğrulamalı `3dsmax-mcp` çağrı planını oluştur.
- `list_max_instances` → `select_max_instance` → `call_tool` akışıyla `*_corona_setup.ms` betiğini sahneye uygula.

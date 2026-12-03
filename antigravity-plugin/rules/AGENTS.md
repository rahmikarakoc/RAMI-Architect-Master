# Architect-Master v1 — Antigravity Studio Rules

- Tüm mimari denetim, teknik inceleme, iç mimarlık ve sunum çıktıları aksi belirtilmedikçe **Türkçe** üretilir.
- PDF, DXF, DWG, IFC ve görsel girdileri `architect-master` CLI veya `ChiefArchitectEngine` üzerinden doğrulanarak işlenir.
- 3ds Max / Corona görevlerinde `CoronaPhysicalMtl`, ACES OT ve LightMix standardı; Blender / Cycles görevlerinde `Principled BSDF` v2, AgX ve OpenImageDenoise standardı uygulanır.
- Hiçbir YAML Knowledge Base dosyası `architect-master validate-kb` doğrulamasından geçmeden üretime alınmaz.
- Güvenlik: Tüm XML/YAML yüklemeleri güvenli modda (`yaml.safe_load`, XXE koruması) çalıştırılır; yol gezintisi (path traversal) engellenir.

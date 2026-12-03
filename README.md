# Architect-Master v1.2

**Architect-Master v1.2**, mimari ve iç mimari projeleri **PDF / DWG / DXF / IFC / Görsel** girdileriyle analiz eden, derin BIM/CAD çıkarımıyla doğrudan `ProjectInput` YAML üreten, **TS 825 (1.–4. İklim Bölgeleri)** ve tipoloji bazlı ağırlık profilleriyle 8 uzman direktör bakış açısıyla denetleyen, **Chaos Corona (3ds Max)** ve **Blender 4.x Cycles** için çift yönlü dönüşüm, çalışabilir betik (`.ms` / `.py`) ve güvenlik doğrulamalı **Canlı MCP Köprü Planları (`3dsmax-mcp`, `blender`, `arch-render`)** üreten, **SHA-Sabitli GitHub Actions + Otomatik PR Skor/Coverage Botu + Quality Gate** altyapısına sahip production-ready Python 3.11+ sistemidir.

## Hızlı Başlangıç

```bash
cd architect-master
python -m pip install -e ".[dev]"
# Opsiyonel derin BIM/CAD paketleri:
# python -m pip install -e ".[bim]"

# 1. JSON Schema üretimi ve senkron kontrolü
architect-master generate-schemas --out-dir schemas
architect-master generate-schemas --out-dir schemas --check

# 2. YAML Knowledge Base doğrulaması (8 YAML KB dosyası, TS 825 dahil)
architect-master validate-kb --kb-dir knowledge_base --schemas-dir schemas

# 3. IFC / DXF / PDF dosyalarından otomatik ProjectInput YAML üretimi
architect-master extract-project model.ifc plan.dxf --project-id yeni_proje --name "Yeni Proje" --climate-zone ts825_bolge_3 --output project.yaml

# 4. Örnek proje analizi (Oval Avlu Evi & Gölgenin Bahçesi)
architect-master analyze examples/oval_avlu_evi_project.yaml --out-dir out/oval_avlu
architect-master analyze examples/golgenin_bahcesi_project.yaml --out-dir out/golgenin_bahcesi

# 4. Test, Lint, Typecheck & Coverage
ruff check src tests
mypy src tests
pytest --cov=architect_master --cov-branch --cov-report=xml:coverage.xml --junitxml=junit.xml
```

## Bileşen Mimarisi

| Katman | Modül | Sorumluluk |
| :--- | :--- | :--- |
| **Chief Architect Engine** | `engines/chief_architect.py` | Uçtan uca orkestrasyon ve teslimat üretimi |
| **8 Uzman Direktör** | `directors/*.py` | Interior, Technical, Construction, Corona, Cycles, Visualization, Presentation |
| **Validation Layer** | `validation/*.py` | Draft 2020-12 JSON Schema, Safe YAML Validator, Domain Validator, XXE/Path Security |
| **Scoring Engines** | `scoring/*.py` | Architecture Score, Interior Score, Composite Readiness Score |
| **Corona ↔ Cycles** | `converters/corona_cycles.py` | Çift yönlü PBR malzeme, ışık (lm/W), kamera (EV100), ACES↔AgX dönüşümü |
| **Render Recipes** | `recipes/render_recipes.py` | YAML reçete çözümleme + MaxScript (`.ms`) & Blender (`bpy`) derleyici |
| **File Ingestion** | `ingestion/parsers.py` | PDF, DXF, DWG, IFC (STEP SPF), PNG/JPEG/BMP/WebP ayrıştırıcıları |
| **CI/CD Tools** | `ci/*.py` | Cobertura Coverage Merge, JUnit Merge, Quality Gate + GitHub Step Summary |

# Motion — System Map Object

## Descrição
Elementos de motion (22 geradores papel: folha rasgada, etiqueta, carimbo, fita, risco, on2), catálogo interlúdios v2, sprite sheet, style pack `advanced-papel` (28 elementos, 3 camadas, 18 beats, A/B split-cards). Futuro: delegar para remocn components.

## Contratos/Schemas Envolvidos
- `motion/1` — elementos motion
- `interludes/1` — interlúdios v2 (5 tipos: stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler)
- `visual_plan/1` — planejamento visual

## Arquivos de Código
- `app/factories/edit/motion/elements.py`
- `app/factories/edit/motion/catalog/`
- `app/factories/edit/motion/styles.py`
- `app/factories/edit/motion/interludes.py`
- `app/factories/edit/recipes/podcasts/advanced-papel/`
- `docs/planejamento/05_interludios/tipos/*.md`
- `docs/planejamento/07_avancado/plano-avancado-clipe.md`
- `docs/planejamento/07_avancado/plano-avancado-clipe.beats.json`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/mining-coverage-variety | create/modify | Mining motion elements, coverage/variety, sinais virais (7 commits) |
| feat/paths-yaml-config | refactor | motion/styles.py, catalog/_papel.py, elements.py, interludes.py (124 arquivos) |
| feat/llm-prepare-batch-min | refactor | motion/styles.py, catalog/_papel.py, elements.py, interludes.py, camera.py (139 arquivos) |

## Dependências
- **Depende de**: Schemas (motion/1, interludes/1, visual_plan/1), Recipes, Adapters (futuro remocn)
- **Dependem deste**: Recipes (advanced-papel, split-cards), Swarm (visual_planner), Preflight (interlúdio params)

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa (C23 advanced-papel)
- [ ] schema validation passa (motion/1, interludes/1)
# Schemas — System Map Object

## Descrição
Contratos versionados (cache por sha1) para todos os formatos de dados: transcrição, momentos, clips, receitas, scores, erros, interlúdios, motion, visual plan, swarm, routing, overlay. `moments_v1.md` sha1 congelado.

## Contratos/Schemas Envolvidos
- `units/1` — transcrição com palavras e timestamps
- `moments/1` — momentos selecionados (IDs, não segundos)
- `clip/1` — spec do clipe (pivô JSON)
- `recipe/1` — receita de edição (engine, stages, params, interludes)
- `clipscore/1` — métricas de score (clip-score)
- `errors/1` — códigos de erro padronizados
- `split_cards/1` — cards split
- `interludes/1` — interlúdios v2 (5 tipos)
- `fit/1` — fit/crop (9:16, crop/cover)
- `creator/1` — creator swarm
- `swarm/1` — fases swarm (episode_map, pool, nota, moments)
- `routing/1` — roteador modelos OpenRouter :free
- `visual_plan/1` — planejamento visual
- `motion/1` — elementos motion
- `overlay/1` — overlays

## Arquivos de Código
- `app/core/contracts.py` (schemas centralizados)
- `app/factories/edit/recipes/*/recipe.json`
- `app/factories/agents/swarm/factory.json`
- `app/factories/moments/factory.json`
- `app/factories/edit/factory.json`
- `docs/planejamento/05_interludios/tipos/*.md` (contratos interludes/1)

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/c2-naming-compliance-schemas | create/refactor | contracts.py, recipe.json engine field, factory.json schemas (10 arquivos, 24 ins, 1126 del) |
| feat/llm-prepare-batch-min | create/modify | contracts.py, swarm factory.json, recipe.json para LLM batch (139 arquivos, 526 ins, 7560 del) |
| feat/mining-coverage-variety | create/modify | mining schemas, moments factory.json (7 commits, mining por frase, beat, cobertura, dedupe, novidade, SEO) |

## Dependências
- **Depende de**: Naming, Paths, Settings
- **Dependem deste**: TODOS — Recipes, Swarm, Motion, Compliance, CampaignPolicy, Mining, Clip, Score

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa
- [ ] schema validation passa (todos versionados)
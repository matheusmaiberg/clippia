# Recipes — System Map Object

## Descrição
Receitas de edição com schema `recipe/1`: `split`, `standard`, `split-cards`, `split-video`, `standard-interludes`, `standard-cards`, `advanced-papel`, `gaming/split-uefn`, `gaming/split-uefn-emiru`. Campo `engine` por etapa: `ffmpeg-skill` | `remocn` | `hyperframes` | `internal`. Receitas em `app/factories/edit/recipes/*/recipe.json`.

## Contratos/Schemas Envolvidos
- `recipe/1` — versão atual com campo `engine`
- `engine` field: `ffmpeg-skill` | `remocn` | `hyperframes` | `internal`

## Arquivos de Código
- `app/factories/edit/recipes/*/recipe.json` (11 receitas)
- `app/factories/edit/adapters/` (ffmpeg_skill.py, remocn/, hyperframes.py)
- `app/factories/edit/factory.json`
- `app/factories/edit/cli.py`
- `docs/planejamento/08_ferramentas/CONTEXT.md`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/c2-naming-compliance-schemas | create/modify | recipe.json engine field, factory.json, cli.py, seo.py (10 arquivos, 24 ins, 1126 del) |
| feat/llm-prepare-batch-min | create/modify | recipe.json para LLM, novas receitas gaming (split-uefn, split-uefn-emiru), cli.py, render.py (139 arquivos) |
| feat/paths-yaml-config | refactor | Todas as recipe.json, cli.py, render.py, scorecard.py, preflight.py (124 arquivos) |

## Dependências
- **Depende de**: Schemas (recipe/1), Motion (interludes), Adapters (engine), Naming (nomes), Paths (output)
- **Dependem deste**: Clip rendering, Swarm (make phase), Preflight, Scorecard, CI smoke test

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa (C14 split-cards, C23 advanced-papel, C02 gaming/split-uefn)
- [ ] schema validation passa (recipe/1)
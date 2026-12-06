# Adapters — System Map Object

## Descrição
Wrappers para skills instaladas (elimina código próprio duplicado). `ffmpeg-skill` adapter: cut, caption, overlay, loudness, audio, fit, render, export, sync, seams. `remocn` adapter: 7 componentes (Typography, Numbers, Logo Stings, Transitions, Media & Collage, Social, Product Scenes). `hyperframes` adapter: hf render/check/preview + registry blocks (450+). `recipe.json` referencia `engine` por etapa.

## Contratos/Schemas Envolvidos
- `adapter/1` — interface comum
- `recipe/1` → `engine` field

## Arquivos de Código
- `app/factories/edit/adapters/ffmpeg_skill.py` (a criar)
- `app/factories/edit/adapters/remocn/` (a criar)
- `app/factories/edit/adapters/hyperframes.py` (a criar)
- `~/.claude/skills/ffmpeg-skill/scripts/`
- `~/.claude/skills/remocn/scripts/`
- `~/.claude/skills/hyperframes-cli/scripts/`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/llm-prepare-batch-min | create | Novas factories (doctor, runs, status, vision, transcribe) que usarão adapters (139 arquivos) |
| feat/paths-yaml-config | refactor | Prepara groundwork para adapters via factory.json, cli.py (124 arquivos) |
| (futuras ADPT-1, ADPT-2, ADPT-3) | create | Implementação completa dos 3 adapters |

## Dependências
- **Depende de**: Recipes (engine field), Schemas (adapter/1), Skills externas (ffmpeg-skill, remocn, hyperframes-cli)
- **Dependem deste**: Clip rendering, Motion (interludes), Swarm (visual_planner), Advanced-papel

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa (paridade SSIM 1.0 vs golden C14)
- [ ] schema validation passa (adapter/1)
# Swarm — System Map Object

## Descrição
Swarm v4 com contratos `swarm/1` por fase: `episode_map` → `pool` → `nota` → `moments` (`documentos/moments.md`); por clipe: `swarm make --ids` (simple-plus + `broll.md`), `post`, `visual-plan`, `interludes`, `visual`. Roteador modelos OpenRouter :free. Configuração por campanha via `.clippia/campanha.json` → `swarm`.

## Contratos/Schemas Envolvidos
- `swarm/1` — contratos das 4 fases do grafo
- `routing/1` — roteador por capacidade (NVIDIA direto; OpenRouter só :free)
- `visual_plan/1` — planejamento visual (visual_planner phase)

## Arquivos de Código
- `app/factories/agents/swarm/` (cli.py, make.py, runner.py, postpack.py, replay.py)
- `app/factories/agents/swarm/agentes/` (common.py, creator.py (validadores), episode_map.py, evidence.py, fit.py, hook.py, pool.py, nota.py, moments_md.py, pregate.py, retention.py, seo.py, speakers.py, metrics.py, visual_check.py, visual_planner.py, interlude_designer.py)
- `app/factories/agents/models/factory.json`
- `app/factories/agents/models/cli.py`
- `docs/planejamento/06_swarm/plano-openrouter-multifase.md`
- `docs/planejamento/06_swarm/benchmark-swarm.md` (histórico)
- `docs/planejamento/06_swarm/openrouter-modelos-free.md`
- `.clippia/campanha.json` → `swarm`

## Branches que Modificam
| Branch | Tipo de Mudança | Arquivos Tocado |
|---|---|---|
| feat/llm-prepare-batch-min | create/refactor | LLM batch preparation, swarm 10 fases, roteador modelos, recipe.json para LLM (139 arquivos, 526 ins, 7560 del — adiciona doctor, runs, status, vision, transcribe factories) |
| feat/mining-coverage-variety | create/modify | Mining coverage/variety, sinais virais (7 commits: feat(mining), feat(c1), fix(bugreport), feat(c1), fix(f1)) |
| feat/paths-yaml-config | refactor | swarm agents, factory.json, cli.py, make.py, runner.py, postpack.py (124 arquivos) |
| feat/c2-naming-compliance-schemas | modify | swarm config via campanha.json (10 arquivos) |

## Dependências
- **Depende de**: Schemas (swarm/1, routing/1, creator/1, visual_plan/1), CampaignPolicy (swarm config), Motion (visual_planner), Compliance (visual_check)
- **Dependem deste**: Recipes (engine field), Clip rendering, Post-packaging

## Merge Gate Requerido
- [ ] clippia test passa
- [ ] graphify update . passa
- [ ] preflight smoke passa
- [ ] schema validation passa (swarm/1, routing/1)
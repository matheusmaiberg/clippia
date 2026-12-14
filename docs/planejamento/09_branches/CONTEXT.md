# CONTEXT.md — System Map Branches (09_branches)

## Inputs
- `git diff main..feat/paths-yaml-config --name-only` — arquivos tocados pela branch
- `git diff main..feat/c2-naming-compliance-schemas --name-only`
- `git diff main..feat/llm-prepare-batch-min --name-only`
- `git diff main..feat/mining-coverage-variety --name-only`
- `../arquitetura/README.md` — lar canônico da arquitetura do `app/` (22 docs NN por tema; contratos vivos em `../arquitetura/06-principios-e-portas.md`; mapa em `../00_contexto/mapa-arquitetura.md`)
- `settings/*.yaml` — paths, naming, campaigns (fontes únicas travadas)

## Processo
1. **Objects (nouns)**: um `.md` por objeto tocado pelas branches (10 objetos):
   - `CampaignPolicy.md` — política centralizada (F2 PRD)
   - `Naming.md` — `core.naming` + `settings/naming.yaml`
   - `Paths.md` — `core.paths` + `settings/paths.yaml`
   - `Schemas.md` — `units/1`, `moments/1`, `clip/1`, `recipe/1`, `clipscore/1`, `errors/1`, `split_cards/1`, `interludes/1`, `fit/1`, `creator/1`, `swarm/1`, `routing/1`, `visual_plan/1`, `motion/1`, `overlay/1`
   - `Compliance.md` — `core.compliance` + `marcas_bloqueadas.json` + `checklist` campanha
   - `Motion.md` — `motion/elements.py`, `catalog/`, `advanced-papel` style pack
   - `Swarm.md` — Swarm v4 (nota → `moments.md`), contratos `swarm/1`, roteador por capacidade
   - `Recipes.md` — `app/factories/edit/recipes/*/recipe.json`, engine field
   - `Adapters.md` — `app/factories/edit/adapters/` (ffmpeg-skill, remocn, hyperframes)
   - `Settings.md` — `settings/*.yaml`, `Campaign.find`, alias/sufixo

2. **Verbs**: um `.md` por verbo de integração (6 verbos):
   - `merge.md` — PR + checks obrigatórios (clippia test, graphify update, preflight smoke)
   - `rebase.md` — rebase em main pós-ICM; resolver conflitos em adapters/CONTEXT.md
   - `test.md` — `clippia test` (202+), `graphify update .`, `clippia render --preflight-only` smoke
   - `preflight.md` — `/clip-preflight` 7 perguntas + validações código (compliance, interlúdio)
   - `deploy.md` — tag release `vX.Y.Z-clippia` trava versão produção
   - `release.md` — hotfix branch direto de main, merge rápido

3. **Impact Index**: matriz 4 branches × objetos/contratos/schemas tocados
   - Gerado a partir de `git diff main..branch --name-only` + `--stat` + análise de contratos afetados
   - Legenda: M (modifica), C (cria), R (refatora), D (deleta), ⚠️ (toca indiretamente), — (não toca)

4. **Merge Gate (CI)**: GitHub Actions workflow roda em PR:
   - `clippia test` (202+ testes)
   - `graphify update .` (AST-only, no API cost)
   - `clippia render --preflight-only` em clipe smoke (C14 split-cards)
   - Schema validation: `factory/1`, `settings/*.yaml`, `recipe/1`
   - Falha = block merge

## Outputs
- `docs/planejamento/09_branches/objects/*.md` — 10 arquivos, um por objeto
- `docs/planejamento/09_branches/verbs/*.md` — 6 arquivos, um por verbo
- `docs/planejamento/09_branches/impact-index.md` — matriz 4 branches × 10 objetos
- CI workflow (`.github/workflows/icm-merge-gate.yml`) — merge gate automatizado

## Check
- [x] `impact-index.md` tem 4 linhas (uma por branch atual) × 10 objetos = 40 células mapeadas
- [x] Cada `objects/*.md` lista: contratos afetados, schemas alterados, arquivos tocados, branch(es) dona(s)
- [x] Cada `verbs/*.md` define: gatilho, pré-condições, passos, pós-condições, rollback, automação CI
- [x] `python docs/planejamento/_tools/links.py --graph` → links válidos entre System Map e stages 00-10
- [x] `AGENTS.md` raiz referencia `09_branches/impact-index.md` para "integrar branch feature"
- [x] CI workflow sintaxe YAML válida (`.github/workflows/icm-merge-gate.yml`)

## Objetos Listados (10)
1. CampaignPolicy
2. Naming
3. Paths
4. Schemas
5. Compliance
6. Motion
7. Swarm
8. Recipes
9. Adapters
10. Settings

## Verbs Listados (6)
1. merge
2. rebase
3. test
4. preflight
5. deploy
6. release

## Merge Gate Definido
- **Workflow**: `.github/workflows/icm-merge-gate.yml`
- **Triggers**: `pull_request` para `main`
- **Jobs obrigatórios**: test, graphify, preflight-smoke, schema-validate
- **Timeout**: 10 min por job
- **Cache**: `~/.cache/clippia` e `graphify-out/`
- **Clipe smoke**: C14 split-cards (golden clip existente no repo)

## Próximas Stages
- **Workflow**: [10_workflow](../10_workflow/CONTEXT.md) — main protegido, worktree isolado, tags release
- **Contexto**: [00_contexto](../00_contexto/CONTEXT.md) — pipeline geral, roteamento para stages
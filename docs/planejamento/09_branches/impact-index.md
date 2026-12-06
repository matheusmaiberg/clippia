# Impact Index — Matriz Branch × Objetos

Gerado a partir de `git diff main..branch --name-only` + `--stat` + análise de contratos afetados.

**Legenda:**
- **M** = Modifica diretamente (owner da mudança)
- **C** = Cria novo (arquivos/contratos novos)
- **R** = Refatora (reestrutura significativa)
- **D** = Deleta (remove arquivos/código)
- **⚠️** = Toca indiretamente / configuração / arquivos compartilhados
- **—** = Não toca

| Objeto | feat/paths-yaml-config | feat/c2-naming-compliance-schemas | feat/llm-prepare-batch-min | feat/mining-coverage-variety |
|---|---|---|---|---|
| **CampaignPolicy** | ⚠️ (settings/campaigns.yaml) | **M C R** (centralização F2, policy.py, compliance) | ⚠️ (swarm config via campanha.json) | ⚠️ (sinais mining via campanha.json) |
| **Naming** | ⚠️ (settings/naming.yaml) | **M C R** (core.naming, naming.yaml, recipe.json engine) | — | — |
| **Paths** | **M C R** (core.paths, paths.yaml, settings.py, sources.py) | ⚠️ (naming.yaml) | **M R** (paths.yaml, settings.py, sources.py) | — |
| **Schemas** | — | **M C R** (contracts.py, recipe/1, factory.json schemas) | **M C R** (swarm/1, routing/1, creator/1, recipe.json LLM) | **M C** (mining schemas, moments/1 factory.json) |
| **Compliance** | ⚠️ (marcas_bloqueadas.json) | **M C R** (core.compliance, compliance.py, preflight.py, marcas_bloqueadas) | — | — |
| **Motion** | **R** (styles.py, catalog/, elements.py, interludes.py) | — | **R** (styles.py, catalog/, elements.py, interludes.py, camera.py) | **M C** (mining motion elements, coverage/variety, sinais virais) |
| **Swarm** | **R** (agents/, factory.json, cli.py, make.py, runner.py) | ⚠️ (swarm config) | **M C R** (10 fases, roteador modelos, doctor/runs/status/vision/transcribe factories) | **M C** (coverage/variety, finder/critic phases) |
| **Recipes** | **R** (todas recipe.json, cli.py, render.py, scorecard.py) | **M C** (engine field, factory.json, cli.py, seo.py) | **M C** (recipe.json LLM, novas gaming/split-uefn*) | — |
| **Adapters** | — | — | **C** (groundwork: novas factories usarão adapters) | — |
| **Settings** | **M C R** (paths.yaml, naming.yaml, campaigns.yaml, settings.py) | **M** (naming.yaml, campaigns.yaml) | **M R** (paths.yaml, campaigns.yaml, settings.py, paths.py) | — |

---

## Resumo Quantitativo (git diff --stat)

| Branch | Arquivos | Inserções | Deleções | Descrição |
|---|---|---|---|---|
| **feat/paths-yaml-config** | 124 | 467 | 5,986 | **HEAD mais novo que main** — Reestruturação massiva: core.paths, settings, sources, CLI, todas factories, recipes, tests, docs. Deleta CODE_STRUCTURE.md, raw/, logs, research_notes. |
| **feat/c2-naming-compliance-schemas** | 10 | 24 | 1,126 | Centralização C2: naming, compliance, schemas, recipe engine field. Deleta seo.py, mining.py refatorado. |
| **feat/llm-prepare-batch-min** | 139 | 526 | 7,560 | LLM batch + swarm 10 fases + novas factories (doctor, runs, status, vision, transcribe) + gaming recipes. |
| **feat/mining-coverage-variety** | 7 commits | — | — | Mining por frase: beat, cobertura, dedupe, novidade, SEO por clipe. (já em main via merge b879673) |

---

## Branches Atuais (4)

1. **feat/paths-yaml-config** — `ea1aabc` (HEAD mais novo que main `b879673`). Base para paths/names. **Merge primeiro**.
2. **feat/c2-naming-compliance-schemas** — Centralização C2 naming + compliance + schemas. Depende de paths.
3. **feat/llm-prepare-batch-min** — LLM batch, swarm 10 fases, roteador modelos, novas factories. Depende de naming/schemas.
4. **feat/mining-coverage-variety** — **Já mergeado em main** (b879673 = merge commit). Mining por frase com cobertura, variedade, fronteira de frase, SEO.

---

## Ordem de Merge Sugerida (para branches não mergeadas)

1. `feat/paths-yaml-config` (base — HEAD mais novo, 124 arquivos)
2. `feat/c2-naming-compliance-schemas` (depende de paths.yaml, naming.yaml)
3. `feat/llm-prepare-batch-min` (depende de naming, schemas, paths)

> **Nota:** `feat/mining-coverage-variety` já está em `main` (commit `b879673` é merge dessa branch).
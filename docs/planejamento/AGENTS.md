# AGENTS.md — Roteamento ICM docs/planejamento/

> **Como usar:** Agente frio lê este arquivo → sabe em ≤2 reads onde ir para qualquer tarefa.
> Máx 60 linhas. Sem conteúdo, só ponteiros.

## Por Tarefa (onde vou para X)

| Tarefa | Pasta / Arquivo | O que tem |
|---|---|---|
| Entender pipeline geral | `00_contexto/CONTEXT.md` | Inputs, processo macro, outputs, checks transversais |
| Extrair cuts de episódio | `01_extracao/CONTEXT.md` | Transcrição 1×, sinais, LLM top-30 IDs, snap/padding, C## |
| Exportar para LosslessCut/DaVinci/CapCut | `02_exportacao/CONTEXT.md` | Pivô JSON → CSV/.llc/OTIO/FCPXML/SRT/draft_content.json |
| Definir/atualizar estilo da campanha | `03_estilo/CONTEXT.md` | Estudo referência → guia-de-estilo.md (medianas + qualitativo) |
| Editar clipe (preflight → render → audit → score) | `04_edicao/CONTEXT.md` | 4 passos, recipe.json, preflight.md, clip-audit, clip-score |
| Usar/criar interlúdio reutilizável | `05_interludios/catalogo.md` | 5 tipos + `tipos/*.md` (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler) |
| Rodar/entender swarm (10 fases) | `06_swarm/CONTEXT.md` | episode_map → finder → critic → fit → creator → rules_review → visual_check → visual_planner → make → post |
| Advanced-papel (N3, C23+) | `07_avancado/CONTEXT.md` | Style pack papel-meio-tom, 3 camadas, 28 elementos, 18 beats, A/B split-cards |
| Usar ffmpeg-skill / remocn / hyperframes-cli | `08_ferramentas/CONTEXT.md` | Adapters, recipe.json engine, paridade SSIM, fallback internal |
| Integrar branch feature | `09_branches/impact-index.md` | Matriz branch × arquivos/contratos; `objects/`, `verbs/` |
| Workflow dev+use (CI, worktree, release) | `10_workflow/CONTEXT.md` | Main protegido, feature=stages, worktree isolado, tags release |
| Validar links / grafo / índice | `_tools/links.py --graph`, `_tools/viz.py`, `_tools/index.py` | 0 broken links, grafo navegável, índice por papel/tags |

## Por Papel ICM (onde estão os arquivos)

| Papel | Onde procurar |
|---|---|
| **Contract** (inputs/processo/outputs/check obrigatórios) | `00_contexto/`, `01_extracao/`, `02_exportacao/`, `04_edicao/`, `07_avancado/`, `09_branches/`, `10_workflow/` |
| **Factory** (receitas, padrões, heurísticas, planos estáveis) | `01_extracao/`, `04_edicao/`, `05_interludios/`, `06_swarm/`, `07_avancado/`, `08_ferramentas/` |
| **Product** (snapshots execução, benchmarks, catálogos gerados) | `05_interludios/`, `06_swarm/`, `07_avancado/` |
| **Catalog** (roteamento, índices) | `AGENTS.md` (este), `00_contexto/CONTEXT.md`, `_tools/index.py` |

## Referência Rápida — Arquivos-chave por Stage

| Stage | Contract (CONTEXT.md) | Factories Principais | Products |
|---|---|---|---|
| 00 Contexto | `00_contexto/CONTEXT.md` | `elicitacao-fluxo-video.md`, `elicitacao-campanha-emiru.md` | `unified-reformulation-prd.md`, `mvr-reach-emiru.md` |
| 01 Extração | `01_extracao/CONTEXT.md` | `selecao-heuristica-ia.md`, `padroes-retencao.md`, `elicitacao-selecao-cards.md` | `auditoria-erros-selecao.md` |
| 02 Exportação | `02_exportacao/CONTEXT.md` | — | `02-exportacao-editores.md` |
| 03 Estilo | `03_estilo/CONTEXT.md` | `metas.json`, `marcas_bloqueadas.json`, `guia-de-estilo.md` | — |
| 04 Edição | `04_edicao/CONTEXT.md` | `fluxo-edicao-assistida.md`, `processo-replicavel-A.md`, `processo-replicavel-B.md`, `plano-editor-factory-estilos.md` | — |
| 05 Interlúdios | `05_interludios/CONTEXT.md` | `catalogo.md` + `tipos/*.md`, `plano-interludios-motion-c14.md` | `interludios-swarm-C24.md` |
| 06 Swarm | `06_swarm/CONTEXT.md` | `plano-openrouter-multifase.md`, `elicitacao-swarm-utilidade.md`, `selecao-heuristica-ia.md` | `openrouter-modelos-free.md`, `benchmark-swarm.md` |
| 07 Avançado | `07_avancado/CONTEXT.md` | `plano-avancado-clipe.md`, `camera-facetracking-webcam.md` | `plano-avancado-C24.md` |
| 08 Ferramentas | `08_ferramentas/CONTEXT.md` | `ffmpeg-skill.md`, `remocn.md`, `hyperframes-cli.md` | — |
| 09 Branches | `09_branches/CONTEXT.md` | `objects/*.md`, `verbs/*.md` | `impact-index.md` |
| 10 Workflow | `10_workflow/CONTEXT.md` | — | — |
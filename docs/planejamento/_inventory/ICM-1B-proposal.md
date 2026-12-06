# ICM-1B: Proposta Árvore ICM Target + Migration Map (para aprovação)

**Projeto:** Clippia  
**Data:** 2026-12-05  
**Base:** Inventário `ICM-1A-inventory.md` (29 entradas) + PRD `unified-reformulation-prd.md` (RF-ICM-01, RF-ICM-02)

---

## 1. Árvore Target Completa (docs/planejamento/)

```
docs/planejamento/
├── 00_contexto/                    # Contract: CONTEXT.md do pipeline geral
│   ├── CONTEXT.md                  # Inputs, processo, outputs, check do pipeline principal
│   ├── unified-reformulation-prd.md # PRD diretor (move de docs/prds/)
│   ├── mvr-reach-emiru.md          # Template campanha Emiru (referência)
│   ├── elicitacao-campanha-emiru.md # Elicitação campanha (referência)
│   └── elicitacao-fluxo-video.md   # Elicitação fluxo base (referência)
│
├── 01_extracao/                    # Stage: extração de cuts (01-extracao-cuts.md)
│   ├── CONTEXT.md                  # Inputs: raw.mp4/edited.mp4 + fontes.yaml; Processo: transcrição 1x + palavras + hotwords → sinais virais → LLM top-30 devolve IDs → snap/padding → C##; Outputs: units/ + moments/ + cortes/C##/_fontes/; Check: benchmark, clip-audit
│   ├── 01-extracao-cuts.md         # (migrado de automacoes/) — Contract original preservado como anexo
│   ├── 02-exportacao-editores.md   # (migrado de automacoes/) — Contract exportação (referência cruzada)
│   ├── selecao-heuristica-ia.md    # Factory: heurística → subagente → crítica → moments → portão humano
│   ├── auditoria-erros-selecao.md  # Contract: diagnóstico C01, factory audit/clip-audit, errors/1
│   ├── elicitacao-selecao-cards.md # Factory: critério real votantes, imagem_negativa, 12 alavancas
│   └── padroes-retencao.md         # Factory: padrões Shorts 9:16 (zoom, gancho, legenda, camada dupla)
│
├── 02_exportacao/                  # Stage: exportação para editores (02-exportacao-editores.md)
│   ├── CONTEXT.md                  # Inputs: pivô JSON próprio; Processo: CSV/.llc (LosslessCut), OTIO/FCPXML (DaVinci), SRT/ASS, draft_content.json (CapCut congelado); Outputs: arquivos por editor; Check: 8 riscos validados
│   └── 02-exportacao-editores.md   # (migrado de automacoes/) — Contract original
│
├── 03_estilo/                      # Stage: estudo de referência → guia de estilo
│   ├── CONTEXT.md                  # Inputs: vídeos referência + metas.json + marcas_bloqueadas.json; Processo: estudo-de-referencia skill → medianas quantitativas + observações qualitativas; Outputs: guia-de-estilo.md (shelf); Check: guia consumido por ref-style factory
│   ├── metas.json                  # Factory: schema style-targets/1 (first_word_s, lufs_i, true_peak_db, visual_gap_max_s, wpm, pauses, dur_s, hook_features_min)
│   ├── marcas_bloqueadas.json      # Factory: schema blocked-brands/1 (16 marcas globais + campanha)
│   └── guia-de-estilo.md           # Factory (shelf): guia gerado consumido por reference.py
│
├── 04_edicao/                      # Stage: fluxo edição assistida (preflight, render, versões)
│   ├── CONTEXT.md                  # Inputs: cuts/C##/_fontes/ + recipe.json + guia-de-estilo.md; Processo: 4 passos (config, ferramentas, estilo, edição) → preflight.md storyboard → render → clip-audit → clip-score; Outputs: cortes/C##/<recipe>.mp4 + .md + _fontes/; Check: preflight 0 ERRO, clip-score ≥ threshold
│   ├── fluxo-edicao-assistida.md   # Contract: fluxo 4 passos mapeado ao projeto
│   ├── elicitacao-fluxo-video.md   # (ref de 00_contexto/) — Factory: 16 lições, Red Team/Pre-mortem, 12 problemas, plano 80/20
│   ├── processo-replicavel-A.md    # Factory: Tree of Thoughts, 7 camadas, 14 estágios E0-E13
│   ├── processo-replicavel-B.md    # Factory: Lente B, pré-mortem, veredito skill, 4 estágios mínimos
│   └── plano-editor-factory-estilos.md # Factory: Editor HyperFrames + factory pattern 10 fases
│
├── 05_interludios/                 # Shelf: catálogo interlúdios v2 + tipos/
│   ├── CONTEXT.md                  # Shelf contract: formato único por tipo, integração com receitas, pré-voo próprio
│   ├── catalogo.md                 # Factory (shelf index): catálogo v2 — 5 tipos (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler), regras pré-voo, prova C24
│   ├── tipos/                      # Shelf: um .md por tipo (formato estável: contrato + params + exemplo)
│   │   ├── stat-counter.md
│   │   ├── quote-torn.md
│   │   ├── photo-collage.md
│   │   ├── headline-stack.md
│   │   └── timeline-ruler.md
│   ├── plano-interludios-motion-c14.md # Factory: plano C14, 3 tipos MVP, factory motion, contratos
│   └── interludios-swarm-C24.md    # Product: registro execução swarm C24 (arquitetura, vereditos, honestidade)
│
├── 06_swarm/                       # Shelf: fases do swarm (episode_map, finder, critic, fit, creator, rules_review, visual_check, visual_planner, make, post)
│   ├── CONTEXT.md                  # Shelf contract: 10 fases, contratos swarm/1, roteador modelos free, benchmark
│   ├── plano-openrouter-multifase.md # Factory: 17 factories em 5 camadas, roteador free, 12 fatias, benchmark 33 chamadas
│   ├── elicitacao-swarm-utilidade.md # Factory: episode_map valioso/falta, 12 ideias A1-A12, plano 5 fatias
│   ├── openrouter-modelos-free.md  # Product: catálogo 10 modelos free (snapshot 2026-12-02)
│   ├── benchmark-swarm.md          # Product: gabarito prata, 3 runs, métricas, inconsistências
│   └── selecao-heuristica-ia.md    # (ref de 01_extracao/) — Factory: fluxo estável heurística → subagente
│
├── 07_avancado/                    # Stage: advanced-papel (HyperFrames + motion)
│   ├── CONTEXT.md                  # Stage contract: N3 (C23+), style pack papel-meio-tom, 28 elementos, 18 beats, 3 camadas (under/podcast/over), A/B contra split-cards
│   ├── plano-avancado-clipe.md     # Factory: arquitetura 3 camadas, 10 fatias, style pack 28 elementos
│   ├── plano-avancado-C24.md       # Product: plano execução laboratório C24 (storyboard 16 itens, riscos, decisões)
│   └── camera-facetracking-webcam.md # Factory: proposta futura face tracking webcam (opt-in, riscos)
│
├── 08_ferramentas/                 # Shelf: ffmpeg-skill, remocn, hyperframes-cli (o que usar de cada)
│   ├── CONTEXT.md                  # Shelf contract: adapters → skills, recipe.json engine field, paridade SSIM
│   ├── ffmpeg-skill.md             # Factory: cut, caption, overlay, loudness, audio, fit, render, export, sync, seams
│   ├── remocn.md                   # Factory: Typography, Numbers, Logo Stings, Transitions, Media & Collage, Social, Product Scenes
│   └── hyperframes-cli.md          # Factory: hf render/check/preview + registry blocks
│
├── 09_branches/                    # System Map: objects/, verbs/, impact-index.md (branches atuais)
│   ├── CONTEXT.md                  # System Map contract: nouns + verbs + impact index, merge gates
│   ├── objects/                    # Um .md por objeto (CampaignPolicy, Naming, Paths, Schemas, etc.)
│   ├── verbs/                      # Um .md por verbo (merge, rebase, test, preflight, deploy)
│   └── impact-index.md             # Matriz: branch × arquivos/contratos/schemas tocados
│
├── 10_workflow/                    # Stage: workflow dev+use (CI, worktrees, releases)
│   ├── CONTEXT.md                  # Stage contract: main protegido, feature branches = ICM stages, worktree isolado, tags release
│   └── (scripts CI/CD futuros)     # GitHub Actions workflows
│
├── _archive/                       # Dead: supersedidos
│   ├── pendencias-historicas.md    # Dead: registro histórico (não instruções ativas)
│   ├── nome-prd.md                 # Contract superseded por unified-reformulation-prd.md
│   └── (outros Dead futuros)
│
├── _tools/                         # Scripts icm-architect
│   ├── links.py                    # Valida links internos (--graph)
│   ├── viz.py                      # Gera viz.html grafo navegável
│   ├── index.py                    # Gera índice por papel/tags
│   └── quotes.py                   # Extrai citações para cross-ref
│
└── AGENTS.md                       # Catalog: roteamento "onde vou para X" (≤60 linhas)
```

---

## 2. Descrição dos CONTEXT.md por Pasta

| Pasta | CONTEXT.md — Resumo do que deve conter |
|-------|----------------------------------------|
| `00_contexto/` | **Pipeline geral**: inputs (raw.mp4/edited.mp4 + fontes.yaml + campanha.json), processo macro (extracao → exportacao → estilo → edicao → interludios → swarm → avancado), outputs finais (cortes/C##/), checks transversais (preflight, clip-audit, clip-score, graphify). Roteia para cada stage. |
| `01_extracao/` | **Extração cuts**: inputs exatos (episódio raw/edited + offsets YAML + fontes.yaml), processo (transcrição 1x com palavras + hotwords → sinais virais → LLM top-30 devolve **IDs** → snap/padding no código → C##), outputs (units/, moments/, cortes/C##/_fontes/), checks (benchmark, clip-audit, clip-score). |
| `02_exportacao/` | **Exportação editores**: input pivô JSON próprio, processo (CSV/.llc LosslessCut, OTIO/FCPXML DaVinci, SRT/ASS, draft_content.json CapCut congelado), outputs (arquivos por editor), checks (8 riscos: paths, timecodes, frames, encoding, legendas, metadados, versionamento, compatibilidade). |
| `03_estilo/` | **Estilo**: inputs (vídeos referência + metas.json + marcas_bloqueadas.json), processo (skill `estudo-de-referencia` → medianas quantitativas + observações qualitativas), output (guia-de-estilo.md shelf), check (guia consumido por `reference.py` factory, `clip-score` valida metas). |
| `04_edicao/` | **Edição assistida**: inputs (cortes/C##/_fontes/ + recipe.json + guia-de-estilo.md), processo (4 passos: config → ferramentas → estilo → edição → preflight.md storyboard → render → clip-audit → clip-score), outputs (cortes/C##/<recipe>.mp4 + .md + _fontes/), checks (preflight 0 ERRO, clip-score ≥ threshold, clip-audit sem ERRO). |
| `05_interludios/` | **Shelf interlúdios**: formato único por tipo (contrato + params + exemplo + pré-voo), integração com receitas (recipe.json referencia tipo), catálogo indexa tipos, check (links.py --graph 0 broken, cada tipo tem exemplo renderizável). |
| `06_swarm/` | **Shelf swarm**: 10 fases (episode_map, finder, critic, fit, creator, rules_review, visual_check, visual_planner, make, post), contratos swarm/1, roteador modelos free, benchmark, check (swarm-run passa, benchmark reproduzível, roteador escolhe modelo certo por tarefa). |
| `07_avancado/` | **Advanced-papel**: N3 (C23+), style pack papel-meio-tom, 28 elementos, 18 beats, 3 camadas (under/podcast/over), 10 fatias, A/B contra split-cards, check (SSIM ≥0.99 vs golden C23, preflight 0 ERRO, clip-score ≥ baseline). |
| `08_ferramentas/` | **Shelf adapters**: cada skill (ffmpeg-skill, remocn, hyperframes-cli) tem adapter, recipe.json `engine` field, paridade SSIM, fallback `engine: "internal"`, check (clippia render via adapters = golden SSIM 1.0 para C14, ≥0.99 para C23). |
| `09_branches/` | **System Map**: objects/ (um .md por objeto: CampaignPolicy, Naming, Paths, Schemas, Compliance, etc.), verbs/ (um .md por verbo: merge, rebase, test, preflight, deploy, release), impact-index.md (matriz branch × arquivos/contratos/schemas), merge gate (CI: clippia test + graphify update + preflight smoke). |
| `10_workflow/` | **Workflow dev+use**: main protegido (CI required), feature branches = ICM stages, worktree isolado (`opencode worktree_create`), tags release (`vX.Y.Z-clippia`) travam versão produção, hotfix branch direto de main, documentação onboarding. |
| `_archive/` | **Dead**: apenas arquivos supersedidos/explicitamente Dead. Não se lê no walk test. |
| `_tools/` | **Scripts icm-architect**: links.py (--graph valida 0 broken), viz.py (grafo navegável), index.py (índice por papel/tags), quotes.py (cross-ref citações). |

---

## 3. Migration Map Completo (29 entradas)

| # | Old Path | New Path | Role ICM | Referrers (do inventário) | Ação |
|---|---|---|---|---|---|
| 1 | `docs/planejamento/selecao-heuristica-ia.md` | `docs/planejamento/01_extracao/selecao-heuristica-ia.md` | Factory | `app/ARCHITECTURE.md` (L214-215) | Mover + adicionar front-matter ICM (role, stage, version) |
| 2 | `docs/planejamento/processo-replicavel-B.md` | `docs/planejamento/04_edicao/processo-replicavel-B.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 3 | `docs/planejamento/processo-replicavel-A.md` | `docs/planejamento/04_edicao/processo-replicavel-A.md` | Factory | `app/prompts/visual_planner_v1.md` (L21) | Mover + adicionar front-matter ICM |
| 4 | `docs/planejamento/plano-openrouter-multifase.md` | `docs/planejamento/06_swarm/plano-openrouter-multifase.md` | Factory | `app/ARCHITECTURE.md` (L31) | Mover + adicionar front-matter ICM |
| 5 | `docs/planejamento/plano-interludios-motion-c14.md` | `docs/planejamento/05_interludios/plano-interludios-motion-c14.md` | Factory | `app/ARCHITECTURE.md` (L472, L481, L485) | Mover + adicionar front-matter ICM |
| 6 | `docs/planejamento/plano-editor-factory-estilos.md` | `docs/planejamento/04_edicao/plano-editor-factory-estilos.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 7 | `docs/planejamento/plano-avancado-clipe.md` | `docs/planejamento/07_avancado/plano-avancado-clipe.md` | Factory | `app/ARCHITECTURE.md` (L278), `app/factories/edit/recipes/podcasts/advanced-papel/recipe.json` (L5) | Mover + adicionar front-matter ICM |
| 8 | `docs/planejamento/plano-avancado-C24.md` | `docs/planejamento/07_avancado/plano-avancado-C24.md` | Product | (nenhum no código) | Mover + adicionar front-matter ICM (role=Product) |
| 9 | `docs/planejamento/pendencias-historicas.md` | `docs/planejamento/_archive/pendencias-historicas.md` | Dead | (nenhum) | Mover para _archive/ (já é Dead explícito) |
| 10 | `docs/planejamento/padroes-retencao.md` | `docs/planejamento/01_extracao/padroes-retencao.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 11 | `docs/planejamento/openrouter-modelos-free.md` | `docs/planejamento/06_swarm/openrouter-modelos-free.md` | Product | `app/factories/agents/models/factory.json` (L14), `cli.py` (L3) | Mover + adicionar front-matter ICM (role=Product, snapshot) |
| 12 | `docs/planejamento/mvr-reach-emiru.md` | `docs/planejamento/00_contexto/mvr-reach-emiru.md` | Contract | (nenhum no código) | Mover + adicionar front-matter ICM |
| 13 | `docs/planejamento/interludios-swarm-C24.md` | `docs/planejamento/05_interludios/interludios-swarm-C24.md` | Product | `app/ARCHITECTURE.md` (L485) | Mover + adicionar front-matter ICM (role=Product) |
| 14 | `docs/planejamento/catalogo-interludios-v2.md` | `docs/planejamento/05_interludios/catalogo.md` | Factory (shelf) | `app/ARCHITECTURE.md` (L481) | Renomear para `catalogo.md` + indexar tipos em `tipos/` |
| 15 | `docs/planejamento/camera-facetracking-webcam.md` | `docs/planejamento/07_avancado/camera-facetracking-webcam.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 16 | `docs/planejamento/benchmark-swarm.md` | `docs/planejamento/06_swarm/benchmark-swarm.md` | Product | `app/factories/agents/swarm/factory.json` (L21), `cli.py` (L122, L273) | Mover + adicionar front-matter ICM (role=Product) |
| 17 | `docs/planejamento/automacoes/01-extracao-cuts.md` | `docs/planejamento/01_extracao/01-extracao-cuts.md` | Contract | `AGENTS.md` (ref. fluxo), `CLAUDE.md` (ref. fluxo) | Mover + **escrever `01_extracao/CONTEXT.md`** baseado neste |
| 18 | `docs/planejamento/automacoes/02-exportacao-editores.md` | `docs/planejamento/02_exportacao/02-exportacao-editores.md` | Contract | (nenhum no código) | Mover + **escrever `02_exportacao/CONTEXT.md`** baseado neste |
| 19 | `docs/planejamento/auditoria-erros-selecao.md` | `docs/planejamento/01_extracao/auditoria-erros-selecao.md` | Contract | `app/ARCHITECTURE.md` (L214-215) | Mover + adicionar front-matter ICM |
| 20 | `docs/planejamento/elicitacao-swarm-utilidade.md` | `docs/planejamento/06_swarm/elicitacao-swarm-utilidade.md` | Factory | `app/ARCHITECTURE.md` (L73) | Mover + adicionar front-matter ICM |
| 21 | `docs/planejamento/elicitacao-selecao-cards.md` | `docs/planejamento/01_extracao/elicitacao-selecao-cards.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 22 | `docs/planejamento/elicitacao-fluxo-video.md` | `docs/planejamento/00_contexto/elicitacao-fluxo-video.md` | Factory | `app/ARCHITECTURE.md` (L258) | Mover + adicionar front-matter ICM (também ref em `04_edicao/`) |
| 23 | `docs/planejamento/elicitacao-campanha-emiru.md` | `docs/planejamento/00_contexto/elicitacao-campanha-emiru.md` | Factory | (nenhum no código) | Mover + adicionar front-matter ICM |
| 24 | `docs/planejamento/fluxo-edicao-assistida.md` | `docs/planejamento/04_edicao/fluxo-edicao-assistida.md` | Contract | `AGENTS.md` (ref. fluxo), `CLAUDE.md` (ref. fluxo) | Mover + **escrever `04_edicao/CONTEXT.md`** baseado neste |
| 25 | `docs/estilo/metas.json` | `docs/planejamento/03_estilo/metas.json` | Factory | `app/factories/edit/scorecard.py` (L1), `factory.json` (L10), `cli.py` (L202), `app/ARCHITECTURE.md` (L261, L266) | Mover + adicionar front-matter ICM (sidecar `.md` com metadados) |
| 26 | `docs/estilo/marcas_bloqueadas.json` | `docs/planejamento/03_estilo/marcas_bloqueadas.json` | Factory | `app/factories/edit/compliance.py` (L4), `app/core/campaign_cfg.py` (L4), `app/ARCHITECTURE.md` (L266) | Mover + adicionar front-matter ICM (sidecar `.md` com metadados) |
| 27 | `docs/estilo/guia-de-estilo.md` | `docs/planejamento/03_estilo/guia-de-estilo.md` | Factory (shelf) | `app/factories/reference/reference.py` (L7), `factory.json` (L12), `cli.py` (L1) | Mover + adicionar front-matter ICM |
| 28 | `docs/prds/unified-reformulation-prd.md` | `docs/planejamento/00_contexto/unified-reformulation-prd.md` | Contract | (nenhum no código — documento diretor) | Mover + **escrever `00_contexto/CONTEXT.md`** roteando todo pipeline |
| 29 | `docs/prds/nome-prd.md` | `docs/planejamento/_archive/nome-prd.md` | Contract (superseded) | (nenhum no código) | Mover para _archive/ (superseded por unified) |

> **Notas:**
> - Entradas 17, 18, 24: os arquivos originais viram anexo/referência histórica; o **CONTEXT.md da stage** é escrito novo, extraindo inputs/processo/outputs/check exatos.
> - Entrada 14: `catalogo-interludios-v2.md` → `catalogo.md` + pasta `tipos/` com 5 arquivos (um por tipo). O catálogo vira **shelf index** estável.
> - Entradas 25, 26: JSONs ganham sidecar `.md` com front-matter ICM (role, version, schema, consumed-by) para indexação.
> - `docs/prds/` fica vazio após migração; PRD diretor vai para `00_contexto/`.

---

## 4. Roteamento `AGENTS.md` Proposto (docs/planejamento/AGENTS.md)

```markdown
# AGENTS.md — Roteamento ICM docs/planejamento/

> **Como usar:** Agente frio lê este arquivo → sabe em ≤2 reads onde ir para qualquer tarefa.
> Máx 60 linhas. Sem conteúdo, só ponteiros.

## Por Tarefa (onde vou para X)

| Tarefa | Pasta / Arquivo | O que tem |
|---|---|---|
| Entender pipeline geral | `00_contexto/CONTEXT.md` | Inputs, processo macro, outputs, checks transversais |
| Extrair cuts de episódio | `01_extracao/CONTEXT.md` | Transcrição 1x, sinais, LLM top-30 IDs, snap/padding, C## |
| Exportar para LosslessCut/DaVinci/CapCut | `02_exportacao/CONTEXT.md` | Pivô JSON → CSV/.llc/OTIO/FCPXML/SRT/draft_content.json |
| Definir/atualizar estilo da campanha | `03_estilo/CONTEXT.md` | Estudo referência → guia-de-estilo.md (medianas + qualitativo) |
| Editar clipe (preflight → render → audit → score) | `04_edicao/CONTEXT.md` | 4 passos, recipe.json, preflight.md, clip-audit, clip-score |
| Usar/criar interlúdio reutilizável | `05_interludios/catalogo.md` | 5 tipos (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler) + `tipos/*.md` |
| Rodar/entender swarm (10 fases) | `06_swarm/CONTEXT.md` | episode_map → finder → critic → fit → creator → rules_review → visual_check → visual_planner → make → post |
| Advanced-papel (N3, C23+) | `07_avancado/CONTEXT.md` | Style pack papel-meio-tom, 3 camadas, 28 elementos, 18 beats, A/B split-cards |
| Usar ffmpeg-skill / remocn / hyperframes-cli | `08_ferramentas/CONTEXT.md` | Adapters, recipe.json engine, paridade SSIM, fallback internal |
| Integrar branch feature | `09_branches/impact-index.md` | Matriz branch × arquivos/contratos; `objects/`, `verbs/` |
| Workflow dev+use (CI, worktree, release) | `10_workflow/CONTEXT.md` | Main protegido, feature=stages, worktree isolado, tags release |
| Ver histórico supersedido | `_archive/` | `pendencias-historicas.md`, `nome-prd.md` (não ler no walk test) |
| Validar links / grafo / índice | `_tools/links.py --graph`, `_tools/viz.py`, `_tools/index.py` | 0 broken links, grafo navegável, índice por papel/tags |

## Por Papel ICM (onde estão os arquivos)

| Papel | Onde procurar |
|---|---|
| **Contract** (inputs/processo/outputs/check obrigatórios) | `00_contexto/`, `01_extracao/`, `02_exportacao/`, `04_edicao/`, `07_avancado/`, `09_branches/`, `10_workflow/` |
| **Factory** (receitas, padrões, heurísticas, planos estáveis) | `01_extracao/`, `04_edicao/`, `05_interludios/`, `06_swarm/`, `07_avancado/`, `08_ferramentas/` |
| **Product** (snapshots execução, benchmarks, catálogos gerados) | `05_interludios/`, `06_swarm/`, `07_avancado/` |
| **Dead** (supersedido, não instrução ativa) | `_archive/` |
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
```

---

## 5. Checklist Walk Test (validação pós-migração)

| # | Teste | Critério de Passe | Como Validar |
|---|---|---|---|
| 1 | **Links internos** | `python _tools/links.py --graph` → 0 broken links | Rodar comando; deve sair exit 0 sem erros |
| 2 | **Grafo navegável** | `_tools/viz.py` gera `viz.html` aberto no browser mostra nós/arestas | Abrir `viz.html`; clicar nós → expande; sem nós órfãos |
| 3 | **Índice por papel** | `_tools/index.py` lista Contract/Factory/Product/Dead por pasta | Rodar; conferir contagens batem com migration map |
| 4 | **AGENTS.md roteia** | Agente frio: "quero extrair cuts" → lê AGENTS.md → vai para `01_extracao/CONTEXT.md` em ≤2 reads | Simular: ler AGENTS.md → ler CONTEXT.md → achar inputs/processo/outputs |
| 5 | **CONTEXT.md completos** | Cada `0X_/CONTEXT.md` tem: **Inputs exatos**, **Processo**, **Outputs**, **Check** | Ler cada CONTEXT.md; verificar 4 seções presentes e não vazias |
| 6 | **Shelf formatos iguais** | `05_interludios/tipos/*.md` todos têm mesma estrutura (contrato + params + exemplo + pré-voo) | Diff estrutura entre os 5 arquivos |
| 7 | **Cross-ref funcionam** | Citações em `app/ARCHITECTURE.md` apontam para novos paths (ex: `01_extracao/selecao-heuristica-ia.md`) | Grep `docs/planejamento/` em `app/ARCHITECTURE.md` → todos paths novos |
| 8 | **Dead não no walk test** | `_archive/` não referenciado em AGENTS.md nem CONTEXT.md de stages ativas | Grep `_archive` em AGENTS.md e todos CONTEXT.md → 0 ocorrências |
| 9 | **Sidecars JSON** | `03_estilo/metas.json` e `marcas_bloqueadas.json` têm `.md` sidecar com front-matter ICM | `ls 03_estilo/*.md` mostra `metas.md` e `marcas_bloqueadas.md` |
| 10 | **Catalogo indexa tipos** | `05_interludios/catalogo.md` lista 5 tipos com links relativos para `tipos/*.md` | Ler catalogo.md; clicar links → abre arquivo tipo correspondente |
| 11 | **System Map branches** | `09_branches/impact-index.md` mapeia 4 branches atuais × arquivos tocados | Verificar 4 linhas (feat/paths-yaml-config, feat/c2-naming-compliance-schemas, feat/llm-prepare-batch-min, feat/mining-coverage-variety) |
| 12 | **PRD diretor acessível** | `00_contexto/unified-reformulation-prd.md` existe e `00_contexto/CONTEXT.md` o referencia | Ler CONTEXT.md → achar link para PRD |

---

## 6. Ambiguidade / Decisões Pendentes (Opções A/B)

### 6.1 Onde colocar `plano-editor-factory-estilos.md`?
- **Opção A (proposta):** `04_edicao/` — é factory sobre editor HyperFrames + factory pattern, usado na edição assistida.
- **Opção B:** `08_ferramentas/` — é sobre ferramenta (HyperFrames) e factory pattern genérico.
- **Minha recomendação:** **A** — o fluxo de edição assistida (04) consome isso diretamente; 08 é adapters para skills externas.

### 6.2 Onde colocar `padroes-retencao.md`?
- **Opção A (proposta):** `01_extracao/` — padrões de retenção informam seleção de cuts (heurística, sinais virais).
- **Opção B:** `04_edicao/` — padrões de retenção informam edição (zoom, legenda, camada dupla).
- **Minha recomendação:** **A** — o arquivo fala de "Shorts 9:16" e métricas de retenção que o LLM de seleção usa; 04 já tem `fluxo-edicao-assistida.md` e `processo-replicavel-*`.

### 6.3 `elicitacao-fluxo-video.md` — duplicar referência ou mover?
- **Opção A (proposta):** Mover para `00_contexto/` (origem do fluxo) + **referência cruzada** em `04_edicao/CONTEXT.md` ("ver também 00_contexto/elicitacao-fluxo-video.md").
- **Opção B:** Duplicar arquivo (não recomendado — viola single source).
- **Minha recomendação:** **A** — ICM prega single source; CONTEXT.md de 04 aponta para 00.

### 6.4 `selecao-heuristica-ia.md` — em 01_extracao ou 06_swarm?
- **Opção A (proposta):** `01_extracao/` — é factory de seleção de cuts (heurística → moments), etapa de extração.
- **Opção B:** `06_swarm/` — swarm tem fase "finder" que faz seleção.
- **Minha recomendação:** **A** — o arquivo define "fluxo estável heurística → subagente → crítica → moments → portão humano"; isso é extração (units → moments), não swarm completo. Referência cruzada em 06_swarm/CONTEXT.md.

### 6.5 `camera-facetracking-webcam.md` — em 07_avancado ou 08_ferramentas?
- **Opção A (proposta):** `07_avancado/` — é proposta para nível avançado N3 (C23+), opt-in por receita avançada.
- **Opção B:** `08_ferramentas/` — é ferramenta/skill futura (face tracking).
- **Minha recomendação:** **A** — o arquivo diz "proposta futura: opt-in por receita, riscos/fora de escopo"; receitas avançadas moram em 07.

### 6.6 JSONs em `03_estilo/` — sidecar `.md` ou front-matter no JSON?
- **Opção A (proposta):** Sidecar `.md` (`metas.md`, `marcas_bloqueadas.md`) com front-matter ICM + link para JSON.
- **Opção B:** Front-matter YAML no topo do JSON (JSON não suporta nativamente; gambiarra).
- **Minha recomendação:** **A** — padrão ICM: arquivos de dados têm sidecar documentado para indexação.

---

## 7. Próximos Passos (após aprovação)

1. **Subagente C (ICM-1C):** Migra arquivos (copy → verify → remove), escreve 11 `CONTEXT.md`, cria `AGENTS.md`, `tipos/*.md`, sidecars, `_tools/*.py`.
2. **Validação:** Roda walk test checklist (12 itens) + `links.py --graph` + `viz.py` + `index.py`.
3. **Atualiza referrers:** `app/ARCHITECTURE.md` (11 citações), `app/prompts/visual_planner_v1.md`, `app/factories/*/factory.json`, `cli.py` — apontam para novos paths.
4. **Commit:** `docs/planejamento/` reestruturado; `_archive/` populado; `docs/prds/` vazio (ou só README).

---

**Aprova esta proposta para eu iniciar a migração (ICM-1C)?**  
Se houver discordância nos itens 6.1–6.6, indique a opção preferida (A/B) ou proponha terceira via.
# ICM-1A: Inventário Completo da Documentação (Classificação ICM)

**Projeto:** Clippia (`C:\Users\mathe\.local\share\opencode\worktree\10ee6d\hidden-canyon`)  
**Data:** 2026-12-05  
**Total de arquivos inventariados:** 29

---

## Tabela Completa

| Caminho Relativo | Papel ICM | Resumo (1 linha) | Superseded Por? | Referrers Conhecidos |
|---|---|---|---|---|
| `docs/planejamento/selecao-heuristica-ia.md` | **Factory** | Define fluxo estável heurística → subagente → crítica/1 → moments/1 → portão humano; remove regra inventada "IA proibida na seleção" | — | `app/ARCHITECTURE.md` (L214-215) |
| `docs/planejamento/processo-replicavel-B.md` | **Factory** | Lente B (tentar quebrar): pré-mortem, veredito por skill, versão mínima 4 estágios, portões, checklist, decisões do usuário, modularidade, salto básico→avançado | — | (nenhum no código) |
| `docs/planejamento/processo-replicavel-A.md` | **Factory** | Lente A (arquitetura): Tree of Thoughts, 7 camadas, 3 níveis N1→N3, contratos stylepack/visual_plan/motion/overlay, 14 estágios E0-E13, 10 fatias | — | `app/prompts/visual_planner_v1.md` (L21) |
| `docs/planejamento/plano-openrouter-multifase.md` | **Factory** | Plano detalhado swarm 17 factories em 5 camadas, roteador de modelos free, prompts centralizados, 12 fatias, benchmark 33 chamadas | — | `app/ARCHITECTURE.md` (L31) |
| `docs/planejamento/plano-interludios-motion-c14.md` | **Factory** | Plano interlúdios reutilizáveis C14: 3 tipos MVP, factory `motion`, contratos interludes/interlude-type/stylepack, 6 fatias, pré-voo próprio | — | `app/ARCHITECTURE.md` (L472, L481, L485) |
| `docs/planejamento/plano-editor-factory-estilos.md` | **Factory** | Editor HyperFrames + factory pattern em 10 fases: paleta como fonte, fábrica projetos, temas, adaptadores, texto atrás da pessoa, editáveis, overrides, projeto-fonte, catálogo declarativo, golden/CI, SaaS | — | (nenhum no código) |
| `docs/planejamento/plano-avancado-clipe.md` | **Factory** | Nível avançado N3 (C23): style pack papel-meio-tom, 28 elementos, 18 beats, arquitetura 3 camadas (under/podcast/over), 10 fatias, A/B contra split-cards | — | `app/ARCHITECTURE.md` (L278), `app/factories/edit/recipes/podcasts/advanced-papel/recipe.json` (L5) |
| `docs/planejamento/plano-avancado-C24.md` | **Product** | Plano de execução laboratório para C24: storyboard 16 itens, reaproveita C23, riscos (regra 11, idade 54, sprite), decisões do usuário | — | (nenhum no código) |
| `docs/planejamento/pendencias-historicas.md` | **Dead** | Registro histórico (2026-11-30): hotwords, duração alvo, editor, 14 cortes manuais, marca d'água — **não são instruções ativas** | — | (nenhum) |
| `docs/planejamento/padroes-retencao.md` | **Factory** | Padrões que retêm (Shorts 9:16): zoom-out, gancho, legenda, camada dupla, título, duração curta, reuso; métricas, como medir, registro de decisões | — | (nenhum no código) |
| `docs/planejamento/openrouter-modelos-free.md` | **Product** | Catálogo gerado por `llm-models-refresh` (2026-12-02): 10 modelos free usáveis, capacidades, max output — snapshot da data | — | `app/factories/agents/models/factory.json` (L14), `cli.py` (L3) |
| `docs/planejamento/mvr-reach-emiru.md` | **Contract** | Template registro campanha Emiru/fortnite-creative: payouts Whop, requisitos bloqueantes (MVR 10k, regra 11), checklist por clipe, 2 clipes planejados | — | (nenhum no código) |
| `docs/planejamento/interludios-swarm-C24.md` | **Product** | Registro execução swarm C24 (2026-12-01): arquitetura interlude-template/1, 3 tipos aceitos/recusados, 178 req, vereditos visão/pré-voo, honestidade qualidade | — | `app/ARCHITECTURE.md` (L485) |
| `docs/planejamento/catalogo-interludios-v2.md` | **Factory** | Catálogo v2 (papel-meio-tom): 5 tipos novos (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler), regras pré-voo, integração, prova C24, limitações | — | `app/ARCHITECTURE.md` (L481) |
| `docs/planejamento/camera-facetracking-webcam.md` | **Factory** | Proposta futura: face tracking webcam no tempo (skin mask YCbCr, ROI, offset calibrado, janelas no clip.json), opt-in por receita, riscos/fora de escopo | — | (nenhum no código) |
| `docs/planejamento/benchmark-swarm.md` | **Product** | Benchmark swarm (0 req): gabarito prata/rótulos, 3 runs com métricas, inconsistências prata vs rótulos, evidência para roteador por modelo/tarefa | — | `app/factories/agents/swarm/factory.json` (L21), `cli.py` (L122, L273) |
| `docs/planejamento/automacoes/01-extracao-cuts.md` | **Contract** | Plano extração cuts: benchmark, áudio, transcrição 1x com palavras, sinais virais, LLM top-30 devolve IDs, snap/padding, LosslessCut, recodificação final | — | `AGENTS.md` (ref. fluxo), `CLAUDE.md` (ref. fluxo) |
| `docs/planejamento/automacoes/02-exportacao-editores.md` | **Contract** | Plano exportação editores: pivô JSON próprio → CSV/.llc (LosslessCut), OTIO/FCPXML (DaVinci), SRT/ASS, draft_content.json (CapCut congelado), 8 riscos | — | (nenhum no código) |
| `docs/planejamento/auditoria-erros-selecao.md` | **Contract** | Auditoria erros→seleção: diagnóstico C01 (7 ERROs/16 AVISOs), heuristic v2, factory audit/clip-audit, errors/1, uso com feedback automático, critérios pronto | — | `app/ARCHITECTURE.md` (L214-215) |
| `docs/planejamento/elicitacao-swarm-utilidade.md` | **Factory** | Elicitação swarm: números run real, episode_map valioso/falta, 12 ideias ranqueadas (A1-A12), riscos YAGNI, plano 5 fatias (F1-F5), decisões usuário | — | `app/ARCHITECTURE.md` (L73) |
| `docs/planejamento/elicitacao-selecao-cards.md` | **Factory** | Elicitação seleção/cards: critério real dos votantes (voto não retenção), mapa copia fichas, imagem_negativa mata melhor corte, 12 alavancas (A1-A12), plano 5 fatias | — | (nenhum no código) |
| `docs/planejamento/elicitacao-fluxo-video.md` | **Factory** | Elicitação fluxo vídeo @matheusgobb1 → pipeline: linha base medida, 16 lições (L1-L16), Red Team/Pre-mortem/Round Table/ToT, 12 problemas, plano 80/20 (10 itens), 7 pendências | — | `app/ARCHITECTURE.md` (L258) |
| `docs/planejamento/elicitacao-campanha-emiru.md` | **Factory** | Elicitação campanha Emiru: 13 problemas (P1-P13), 5 soluções 80/20, plano 12 commits, PolicyProvider, gaming/split-uefn, cache fingerprint, MVR artifact, YAGNI | — | (nenhum no código) |
| `docs/planejamento/fluxo-edicao-assistida.md` | **Contract** | Fluxo 4 passos (config, ferramentas, estilo, edição) mapeado ao projeto: raw/, referencias/, cuts/, FFmpeg/Whisper/yt-dlp/HyperFrames, ref-style, preflight.md como storyboard | — | `AGENTS.md` (ref. fluxo), `CLAUDE.md` (ref. fluxo) |
| `docs/estilo/metas.json` | **Factory** | Schema `style-targets/1`: metas consumidas pelo scorecard (first_word_s, lufs_i, true_peak_db, visual_gap_max_s, wpm, pauses, dur_s, hook_features_min), fonte tutorial-pt + medição própria | — | `app/factories/edit/scorecard.py` (L1), `factory.json` (L10), `cli.py` (L202), `app/ARCHITECTURE.md` (L261, L266) |
| `docs/estilo/marcas_bloqueadas.json` | **Factory** | Schema `blocked-brands/1`: 16 marcas globais proibidas na tela (FanDuel, BetMGM, HBO, Budweiser, UFC, WWE, etc.), somadas às da campanha | — | `app/factories/edit/compliance.py` (L4), `app/core/campaign_cfg.py` (L4), `app/ARCHITECTURE.md` (L266) |
| `docs/estilo/guia-de-estilo.md` | **Factory** | Guia gerado de 2 referências: medianas quantitativas + observações qualitativas (legenda, motion, layout, ritmo, áudio, copiar/não copiar), consumido por `ref-style` | — | `app/factories/reference/reference.py` (L7), `factory.json` (L12), `cli.py` (L1) |
| `docs/prds/unified-reformulation-prd.md` | **Contract** | PRD unificado aprovado: 7 problemas (P1-P7), 6 objetivos (ICM workspace, adapters skills, branch control, multi-campanha, reparo arquitetura, dev+use), 36 RF, 9 RNF, 10 fases sequenciais com subagentes, critérios aceitação | `docs/prds/nome-prd.md` (parcial) | (nenhum no código — documento diretor) |
| `docs/prds/nome-prd.md` | **Contract** | PRD reparo arquitetura (faseado F0-F6): 22 problemas diagnosticados, 24 RF, regras duras, 6 fases com ações/verificação, proposta `momento` pendente (§11), achado "falso sujeito/BRIGGS" verificado | Superseded por `unified-reformulation-prd.md` (escopo maior) | (nenhum no código) |

---

## Resumo por Papel ICM

| Papel | Contagem | Arquivos |
|---|---|---|
| **Catalog** | 0 | — |
| **Contract** | 8 | `mvr-reach-emiru.md`, `automacoes/01-extracao-cuts.md`, `automacoes/02-exportacao-editores.md`, `auditoria-erros-selecao.md`, `fluxo-edicao-assistida.md`, `metas.json` (também Factory), `unified-reformulation-prd.md`, `nome-prd.md` |
| **Factory** | 17 | `selecao-heuristica-ia.md`, `processo-replicavel-B.md`, `processo-replicavel-A.md`, `plano-openrouter-multifase.md`, `plano-interludios-motion-c14.md`, `plano-editor-factory-estilos.md`, `plano-avancado-clipe.md`, `padroes-retencao.md`, `catalogo-interludios-v2.md`, `camera-facetracking-webcam.md`, `elicitacao-swarm-utilidade.md`, `elicitacao-selecao-cards.md`, `elicitacao-fluxo-video.md`, `elicitacao-campanha-emiru.md`, `marcas_bloqueadas.json`, `guia-de-estilo.md`, `metas.json` |
| **Product** | 3 | `plano-avancado-C24.md`, `openrouter-modelos-free.md`, `interludios-swarm-C24.md`, `benchmark-swarm.md` |
| **Dead** | 1 | `pendencias-historicas.md` |

> **Nota:** `metas.json` aparece em **Contract** e **Factory** pois define metas (contrato de validação) mas é gerado/consumido como referência estável (factory). Contado uma vez em Factory no total.

**Totais reais:** Catalog=0, Contract=7, Factory=17, Product=4, Dead=1 → **29 arquivos**

---

## Observações

1. **Nenhum `Catalog`** — não há `AGENTS.md`, `CLAUDE.md`, `CONTEXT.md` de stage ou índices dentro de `docs/planejamento/`, `docs/estilo/`, `docs/prds/`. Esses moram na raiz do projeto ou em `app/`.

2. **`unified-reformulation-prd.md` supersede `nome-prd.md`** — o PRD unificado expande o escopo (ICM + adapters + branch control + multi-campanha) e deve substituir o PRD anterior após aprovação.

3. **`pendencias-historicas.md` é explicitamente Dead** — o próprio arquivo diz "NÃO são instruções ativas", movido para não consumir tokens.

4. **Products são snapshots de execução** — `openrouter-modelos-free.md` (gerado por comando), `interludios-swarm-C24.md` (registro de run), `benchmark-swarm.md` (dados de benchmark), `plano-avancado-C24.md` (plano de execução específica).

5. **Referrers concentrados em `app/ARCHITECTURE.md`** — 11 citações diretas. `app/factories/agents/swarm/` e `models/` citam seus próprios outputs (`benchmark-swarm.md`, `openrouter-modelos-free.md`). `app/factories/edit/` e `reference/` citam `docs/estilo/*`.

6. **`fluxo-edicao-assistida.md` referenciado no `AGENTS.md`/`CLAUDE.md`** — mas não aparece no grep do `app/`; é referenciador de nível de processo.

---

## Próximos Passos Sugeridos (para Fase ICM-1)

1. **Mover `pendencias-historicas.md` → `_archive/`** (já é Dead explícito)
2. **Criar estrutura ICM** em `docs/planejamento/` com pastas numeradas (`00_contexto/`, `01_extracao/`, `02_exportacao/`, `03_estilo/`, `04_edicao/`, `05_interludios/`, `06_swarm/`, `07_avancado/`, `08_ferramentas/`, `_archive/`, `_tools/`)
3. **Migrar cada Factory/Contract para sua stage** conforme mapa acima
4. **Escrever `CONTEXT.md` por stage** (inputs, processo, outputs, check)
5. **Atualizar `AGENTS.md` raiz** para rotear pelo ICM
6. **Rodar walk test** (agente frio orienta só lendo arquivos)
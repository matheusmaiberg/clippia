# PRD — Revisão do algoritmo do Clippia (ordem do processo e funções)

**Arquivo:** `docs/prds/clippia-algorithm-review/prd.md`
**Status:** implementado — branch `feat/clippia-algorithm-review`, fases F0–F6 (Tasks 1–5 revisadas e limpas; Task 6 = fechamento docs/suíte, sem mudança de comportamento). PR/merge pendentes com o controlador após a revisão final da branch (instrução do usuário de 2026-12-24). Evidências em `gates.md`/`progresso.md` (mesma pasta).
**Data:** 2026-12-23
**Relação com PRDs anteriores:** Substitui o *tema* do PRD do episódio em `docs/prds/garyvee-lutnick-concat/prd.md` (que **não** é alterado por este documento). Aquele PRD tratava de momentos/timelines de GaryVee × Lutnick; este trata da **ordem de execução do sistema** e de quais funções a executam. O episódio só aparece como exemplo de rastro.
**Coautoria:** discutido na conversa Gemini `dc5779776252104e` (mesma conversa, sem conversa nova): crítica inicial do Gemini + réplica aceita em 3 pontos (curto-circuito captions/transcribe, medidas/align, gatilhos-approve ≠ seleção de ids). **Revisão crítica da v1 incorporada:** align-por-janela movido para depois da seleção; `promote`/`episode_map` explicitados; invalidação Concat corrigida para 3–9; consumidor de `transcript_source` definido (pré-voo de roteiro). O typo `pregnate.py` era só da mensagem colada no chat — o arquivo já estava `pregate.py`.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

O Clippia funciona de ponta a ponta, mas a **ordem** em que as etapas rodam carrega acoplamentos históricos: dois caminhos de montagem (legado recipes/`clip`/`render` e Concat fases 1–9) convivem sem dono declarado; o pré-voo editorial roda tarde (depois de B-roll baixado); a fonte da transcrição que venceu (plataforma × Whisper) não é registrada; e o `workflow` esconde produtores reais de candidatos (`find`/`signals` fora do `fases.json`, heurística dentro do pool). Este PRD propõe uma nova ordem função a função, sem apagar estado já gravado.

### 1.1 Algoritmo atual ordenado [V]

| # | Etapa | Comando `clippia …` | Função dona (`arquivo:linha`) | Entrada | Saída / artefato | Estado |
|---|---|---|---|---|---|---|
| 1 | Descoberta/projeção | `scraper project` | `cmd_project()` `app/factories/scraper/cli.py:246` → writers `app/scraper/writers/__init__.py:1` | snapshot da campanha | `campanha.yaml`, `index.yaml` (projeção) | canônico em `data/campaigns/<uuid>/atual.json` (`.clippia/scraper/atual.json`, leitura em `app/scraper/shelf.py:418-438`) |
| 2 | Descoberta contínua | `scraper tick` | `cmd_tick()` `cli.py:812` → `run_tick()` `app/scraper/tick.py:752` → `ContentRewardsCollector.collect()` `app/scraper/sources/contentrewards.py:242` | prateleira | snapshot imutável + `atual.json` atualizado | `data/campaigns/<uuid>/` |
| 3 | Providers | (dentro de tick/collect) | Playwright dedicado `PlaywrightBrowserProvider` `app/scraper/sources/browser_playwright.py:129` (preferido, `_construir_provider_live()` `cli.py:761`); fallback Edge CDP 9222 `app/scraper/browser_edge.py:35`, `EdgeBrowserProvider:325` (`_construir_provider_edge()` `cli.py:747`) | — | sessão de browser | `browse` (`BrowseExtensionProvider` `browser_browse.py:89`) **não** é consultado por tick/collect |
| 4 | Coleta pontual/org | `scraper collect` / `collect-org` | `cmd_collect()` `cli.py:902` → `run_collect_url()` `tick.py:792`; `cmd_collect_org()` `cli.py:995` → `run_collect_orgs()` `tick.py:871` | URL/slug explícito do humano | pasta da campanha + índice regenerado | idem #2 |
| 5 | Decisões de prateleira | `scraper download/credentials/metrics/promote/submit/decide` | `cmd_download():496`, `cmd_credentials_check():593`, `cmd_metrics():648`, `cmd_promote():1443`, `cmd_submit():1112`, `cmd_decide():1350` (todos em `app/factories/scraper/cli.py`) | snapshot/`atual.json` | manifesto/jornal, decisão gravada | `.clippia/scraper/` |
| 6 | Ingestão da campanha | `download-episode` | `cmd_download_episode()` `app/factories/download/cli.py:6` | `documentos/fontes.yaml` | vídeo em `bruto/` | `bruto/` **somente leitura**; fase manual em `app/factories/workflow/fases.json:5` |
| 7 | Transcrição de plataforma | `captions` | `cmd_captions()` `app/factories/stages/cli.py:28` | URL em `fontes.yaml` | `transcricao/<ep>.yt.json` (ou `.tw/.drive.json`) | `transcricao/` |
| 8 | Transcrição Whisper | `transcribe` | `cmd_transcribe()` `app/factories/transcribe/cli.py:56` → `run()` `app/factories/transcribe/transcribe.py:120` | WAV em `transcricao/audio/<ep>.wav` | `transcricao/<ep>.json` | `transcricao/`; fases 7–8 têm o **mesmo** `gera` em grupo QUALQUER (`fases.json:6-7`) |
| 9 | Unidades | `units` | `cmd_units()` `stages/cli.py:9` → `units_for()` `app/core/units_index.py:33` → `platform_transcript_path():19` (prefere `.yt/.drive/.tw`; Whisper é reserva) → `build_units` `app/factories/stages/units.py:56` | transcrição vencedora | `cache/units/*.json` (`units/1`) | `.clippia/cache/units/` (cache por sha1) |
| 10 | Alinhamento/palavras | `align`, `words` | `cmd_align()` `stages/cli.py:18` (wav2vec2, WAV inteiro, `--limit` por segmentos) → `<ep>.aligned.json`; `cmd_words()` `app/factories/inspecao/cli.py:10` lê intervalo do já-alinhado | WAV + transcrição | palavras com tempo | `transcricao/` + cache |
| 11 | Sinais/busca sem LLM | `signals`, `find --method heuristic` | `cmd_signals()` `app/factories/moments/cli.py:492`; `cmd_find():152` → heurística `:214` | units | candidatos/sinais de áudio | **fora** do `fases.json` (workflow não os enxerga) |
| 12 | Swarm: mapa+pool | `swarm run --until pool` | `cmd_run()` `app/factories/agents/swarm/cli.py:142` → `run_graph()` `runner.py:289`; grafo `swarm.json:46`: `episode_map:48` → `pool:57` | `cache/units` | `runs/*_swarm/episode_map.*.json`, `pool.*.json` | `.clippia/runs/<run>/` |
| 13 | Swarm: heurística interna, pregate, gate | (dentro do pool) | `heuristic.find_moments` em `pool.py:1263`; `viewer_promise()` `pool.py:775` → `gate()` `app/core/viewer_promise.py:394`; pregate `Gate` `agentes/pregate.py:35`, `.process():282` | units + episode_map | candidatos com contrato de promessa (1s) | idem #12 |
| 14 | Swarm: medidas (loop) | `swarm run --until medidas` | fase `medidas` `swarm.json:65` (só código, 0 requisição; nota `:3` diz que removê-la devolve nota/moments idênticos) | pool | `medidas.*.json` (informativo) | idem #12 |
| 15 | Swarm: nota | `swarm run --until nota` | `run()` `agentes/nota.py:197`; `nota_viral` validado `:128`; `_gate_reserva():150` (lote × reserva) | episode_map+pool+medidas | `nota.*.json` | idem #12 |
| 16 | Swarm: moments | `swarm run` | `render()` `agentes/moments_md.py:157`, `_ordem():102`, `mmss():251` | pool+nota+medidas | `documentos/moments.md` + `runs/<run>/moments.json` | `documentos/` (humano) + `.clippia/runs/` (máquina) |
| 17 | Montagem legada | `clip` / `render` | `cmd_clip()` `app/factories/edit/cli.py:73` (spec → `_fontes/<v>/clip.json` → pré-voo `:109` → `render()` `app/factories/edit/render.py:901`); `cmd_render():132` | id de `moments.md` ou `clip.json` | `<receita>.mp4` em `cortes/C##/` | `_fontes/<v>/` |
| 18 | Montagem Concat | (MCP Concat, fases 1–9) | `gerador_legenda.py gerar():407`, `validar_plano():363` (`.claude/skills/clipper/concat/scripts/`); fases em `references/fases.md:9-19` | brief aprovado + mapa de palavras | projeto Concat salvo/exportado; MP4 manual em `cortes/00# titulo/` | projeto Concat (freeze por fase, `fases.md:51-56`; invalidação `:60-65`) |
| 19 | Legenda Concat | `captions_add` 1× + `clip_update` | técnica em `references/legendas.md:16-18`: `content+words+wordLooks` juntos por bloco | plano validado do gerador | legenda que acende | lane de legenda do projeto |
| 20 | Portões | pré-voo / proibições | `preflight()` `app/factories/agents/swarm/make.py:117` (chamado por `make_one():226`, antes de renderizar); `validate()` interlúdios `app/factories/motion/interludes.py:129`; `BLOQUEADOS` `app/factories/workflow/cli.py:6` | spec/roteiro | `preflight.md`; ERRO bloqueia (exit code **não** é veredito — ler o `.md`) | `cortes/<id>/_fontes/` |
| 21 | B-roll | `download-asset` | `cmd_download_asset()` `app/factories/download/cli.py:18` | URL/trecho | original + manifesto `.metadata/manifests/<campanha>-<ep>.json` (help `:39`) | fora de `assets/` direto é proibido |
| 22 | Pós | `post-build` → `post-check` → `post-send`/`post-upload` | `cmd_post_build()` `edit/cli.py:651` → `cmd_post_check():796` (só leitura) → `cmd_post_send()` `app/factories/campaign/postsend.py:1205` (dry-run sem `--confirm` `:1234`) / `cmd_post_upload():1670` (Fase 1 para; Fase 2 `--confirm` envia + coleta `releaseURL`) | MP4 + spec | `_fontes/post.yaml` (`post/1`) + `post.md` | `_fontes/` |
| 23 | Orquestração | `workflow status/run/phase/make` | `_fases()` `workflow/cli.py:8` lê `fases.json`; `_pronta():25` (glob + mtime; `gera` vazio = nunca pronta `:28-29`); `cmd_status():79` (próximo não-pronto `:87`); `cmd_run():90` para na 1ª manual `:97-99`; `cmd_make():124` | estado em disco | próximo comando exato | `.clippia/` + pastas da campanha |

### 1.2 Achados priorizados

| # | Pri | Achado | Evidência [V] |
|---|---|---|---|
| A1 | **P0** | Pré-voo editorial roda **tarde**: só antes de renderizar, depois de B-roll baixado e timeline montada. Momento reprovado por referente/imagem-negativa desperdiça download-asset e montagem. | `preflight()` `make.py:117` chamado em `make_one():226`; `fases.json:15-18` (clip_json→broll→preflight→render, mesma argv `swarm make --ids`) |
| A2 | **P0** | Fonte da transcrição vencedora **não registrada**: `units` prefere plataforma, mas nada no artefato diz se venceu `.yt` (drift) ou Whisper — a legenda Concat precisa de tempo por palavra preciso. | `platform_transcript_path()` `units_index.py:19`; `fases.json:6-7` |
| A3 | **P1** | Dois caminhos de montagem sem dono: legado (`clip`/`render`, modelado no `fases.json:15-18`) × Concat fases 1–9 (principal na prática). | `cmd_clip():73`/`cmd_render():132` × `fases.md:9-19` |
| A4 | **P1** | Produtores reais escondidos: `find`/`signals` fora do workflow; heurística roda dentro do pool sem aparecer no mapa. | `cmd_find():152`, `cmd_signals():492` × `pool.py:1263` |
| A5 | **P1** | `medidas` no caminho crítico sem alterar decisão (loop informativo entre pool e nota). | `swarm.json:3,65,79,89` |
| A6 | **P1** | Tempos perdem precisão na fronteira humano/máquina: `moments.md` formata `mm:ss`; consumidor de código deve ler `runs/<run>/moments.json` em segundos float. | `mmss()` `moments_md.py:251` |
| A7 | **P2** | Estado espalhado em 5 raízes (`.clippia/`, `_fontes/`, `documentos/`, `settings/`, `data/campaigns/`) sem tabela de dono único. | `shelf.py:418-438`, `fases.json:3` |
| A8 | **P2** | Fases irmãs `clip_json`/`broll`/`preflight` compartilham a mesma argv com `gera` distintos — qualquer portão novo sem artefato novo vira “não detectável = nunca pronta”. | `fases.json:15-17` + `_pronta()` `workflow/cli.py:28-29` |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Pré-voo de roteiro **antes** de gastar B-roll/montagem | ERRO de roteiro bloqueia antes de `download-asset` |
| O2 | Rastrear qual transcrição venceu (plataforma × Whisper) | campo de origem no artefacto de units |
| O3 | Declarar um caminho principal de montagem (Concat) e isolar o legado | `fases.json` com ramo explícito |
| O4 | Expor produtores reais (`find`/`signals`/heurística) no mapa do workflow | fases ou subetapas nomeadas |
| O5 | Tirar `medidas` do caminho crítico sem mudar nota/moments | grafo sem bloquear pool→nota |
| O6 | Zero migração destrutiva de estado gravado | runs/caches existentes continuam válidos |

## 3. Não-objetivos

- Apagar/mover pastas de estado (`.clippia/`, `_fontes/`, `documentos/`, `settings/`, `data/campaigns/`) — quebraria `_pronta()` por glob/mtime.
- Reescolher momentos de qualquer episódio (isso é o PRD anterior, tema errado aqui).
- Implementar qualquer mudança neste PRD (ele só ordena a revisão).
- Criar testes novos (ver §8: só testes existentes).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário (editor) | aprovar roteiro antes de gastar B-roll; saber a fonte da transcrição | — |
| Agente/IA | ordem única e explícita; nunca rodar `clip-review`/`gatilhos-approve` | rodar portões humanos |
| Sistema (workflow) | detectar “pronta” só por artefato existente | depender de marcador sem arquivo |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Dividir o pré-voo em **roteiro** (antes do B-roll) e **render** (antes do export), reusando `preflight()` `make.py:117` |
| RF2 | Registrar `transcript_source` no artefato produzido por `units_for()` `units_index.py:33` |
| RF3 | Declarar Concat como caminho principal e legado sob demanda explícita |
| RF4 | Tornar `find`/`signals` subetapas nomeadas do pool (debug manual mantido) |
| RF5 | Remover `medidas` dos inputs bloqueantes de nota/moments no grafo `swarm.json` |
| RF6 | Formalizar tabela de dono por raiz de estado (sem mover nada) |

### 5.2 Não funcionais

- Compatível com `_pronta()` por glob/mtime (`workflow/cli.py:25`) e cache por fase do runner (`runner.py:235`).
- Nenhuma flag de CLI muda diretório de saída (regra do projeto).
- Escrita atômica e caminhos em `settings/*.yaml` (inalterados).

## 6. Alternativas e escolha

| Alternativa | Vantagem | Custo | Decisão |
|---|---|---|---|
| A. Reordenar mantendo artefatos (esta proposta) | zero migração; runs antigos válidos | portão de roteiro precisa de artefato ou regra interna ao `swarm make` | **escolhida** |
| B. Reescrever pipeline (pastas/contratos novos) | ordem limpa | quebra `_pronta()`, caches e runs gravados | descartada |
| C. Não mexer na ordem, só documentar | custo zero | P0/P1 continuam | descartada |

## 7. Nova ordem proposta (numerada)

1. **Descoberta/prateleira [MANTÉM]** — `cmd_tick()` `cli.py:812` → `run_tick()` `tick.py:752` → `collect()` `contentrewards.py:242` (Playwright dedicado preferido; Edge CDP 9222 fallback; `browse` fora). Projeção por `cmd_project()` `cli.py:246`; canônico `atual.json`.
2. **Promote (ponte descoberta→ingestão) [EXPLICITA]** — `cmd_promote()` `app/factories/scraper/cli.py:1443` → `plan_promotion()` `app/scraper/writers/promote.py:243` / `apply_promotion():367` / `rollback_promotion():536`: é ele que leva a campanha da prateleira (`atual.json`) para `documentos/fontes.yaml`. Sem explicitar, o salto 1→3 fica sem dono.
3. **Ingestão [MANTÉM]** — `cmd_download_episode()` `download/cli.py:6` → `bruto/` (manual, somente leitura).
4. **Transcrição [MANTÉM a execução; MUDA o registro]** — curto-circuito **já existe** via `gera` QUALQUER (`fases.json:6-7` + `_pronta()` `cli.py:25-33`): se `captions` gera `.yt.json`, `transcribe` nasce pronta e é pulada. A mudança real é RF2 (`transcript_source` em `units_for()`, valores propostos `plataforma|whisper`), **não** fundir fases. Consumidor do campo: o pré-voo de roteiro (etapa 12, após a seleção) lê a origem e emite AVISO quando `plataforma` (drift conhecido); o align por janela (etapa 13) é o único que pode ser disparado por esse aviso.
5. **Unidades [MANTÉM]** — `cmd_units()` → `units_for()` `units_index.py:33`.
6. **Episode map [EXPLICITA — estava sumido da proposta]** — fase `episode_map` `swarm.json:48`, entre units e pool.
7. **Mapa+pool [MANTÉM + EXPLICITA]** — `swarm.json:46` `episode_map→pool`, com `heuristic.find_moments` `pool.py:1263` nomeada como subetapa; `cmd_find`/`cmd_signals` viram debug manual declarado.
8. **Gates de candidato [MANTÉM]** — `viewer_promise()` `pool.py:775`/`gate()` `viewer_promise.py:394` e pregate `pregate.py:35` antes da nota (economiza LLM); expor banda da campanha × banda interna no cabeçalho do `moments.md` (via `render()` `moments_md.py:157`).
9. **Medidas [MOVE para fora do caminho crítico — mudança de código]** — exige alterar grafo (`swarm.json:79,89`) e fingerprint de cache (`runner.py:235`); não é só flag. `run_graph()` `runner.py:289` é sequencial por grafo.
10. **Nota+moments [MANTÉM]** — `nota.py:197` (`nota_viral:128`, `_gate_reserva():150`) → `moments_md.py:157`; `moments.json` (segundos float) é a fonte de máquina, `moments.md` é vista humana.
11. **Portões humanos, na ordem do `fases.json` [MANTÉM separados]** — primeiro `gatilhos-approve` (`fases.json:14`, `documentos/gatilhos.yaml`), depois a escolha de ids no passo manual `clip_json` (`fases.json:15`). São portões **distintos**, nenhum substitui o outro. `BLOQUEADOS` `workflow/cli.py:6` intocado. *(Rodada 2: invertido com a etapa 12 — a seleção precede o pré-voo dentro do `swarm make`.)*
12. **Pré-voo de roteiro [DIVIDE de `preflight()`; regra interna ao `swarm make` — Q1 fechada nesta proposta]** — só roda **depois** que o draft/spec existe: `cmd_make()` `swarm/cli.py:526-530` exige `--ids` selecionados e `make_one()` `make.py:188` recebe o item já resolvido (`:190-191`) antes de chamar `preflight()` em `make.py:226` (retorna `reprovado_no_preflight` em `:230-232`, antes de renderizar em `:240-261`). A checagem textual (referentes, gancho, regras do brief; lê `transcript_source` da etapa 4) entra **nesse** ponto, antes de B-roll/render, mantendo o artefato único `preflight.md` — sem fase nova no `fases.json`, logo sem quebrar `_pronta()` (A8/R1). Nota: são **dois** pré-voos hoje — o `_preflight` interno de `cmd_clip()` `edit/cli.py:109` e o `preflight()` `make.py:117`; a divisão vale para o segundo, que exige `spec: Path` (`make.py:117`). **Pré-voo sobre `moments.json` puro, antes da seleção, seria função nova** — fora da divisão de `preflight()`.
13. **Alinhamento fino por janela [CRIA — função nova, DEPOIS da seleção]** — só existe “janela” depois de `moments.json` + seleção (etapas 10/11): `cmd_align()` `stages/cli.py:18-24` roda o WAV inteiro (`--limit` por segmentos); “align só na janela aprovada” **não existe** e deve constar como item a criar, com custo wav2vec2 por janela, disparado pelo aviso de `transcript_source=plataforma` (etapa 4, via pré-voo da etapa 12) e consumido na fase 2 do Concat. `cmd_words()` `inspecao/cli.py:10` continua só-leitura do já-alinhado.
14. **Montagem principal: Concat fases 1–9 [MANTÉM + DECLARA principal]** — 1 brief → 2 cortes+`gerar():407` (consome o align da etapa 13 quando houver) → 3 B-roll (`download-asset`, manifesto) → 4 música → 5 câmera (`videoEffects`+keyframe, só crus visíveis) → 6 look → 7 elementos → 8 legendas (`captions_add` 1× + `clip_update` com `content+words+wordLooks`) → **pré-voo de render** → 9 loudnorm/QA/export serializado.
15. **Legado recipes [ISOLA, não apaga]** — `cmd_clip():73`/`cmd_render():132` sob demanda explícita (`--legacy` ou ramo nomeado no `fases.json`); continua alimentando `post-build` e validação de `clip.json`.
16. **Pós [MANTÉM]** — `cmd_post_build():651` → `cmd_post_check():796` → `cmd_post_send():1205` (dry-run sem `--confirm`) → `cmd_post_upload():1670`.

### 7.1 Mudanças por função (sem implementar)

| Função | Mover | Fundir | Dividir | Remover/morrer do caminho crítico |
|---|---|---|---|---|
| `preflight()` `make.py:117` | checagem de roteiro p/ antes do B-roll | — | roteiro × render | — |
| `units_for()` `units_index.py:33` | — | — | — | registrar origem (aditivo) |
| `cmd_find`/`cmd_signals` | p/ debug manual declarado | subetapa nomeada do pool | — | — |
| fase `medidas` `swarm.json:65` | p/ fora do caminho crítico | — | — | sai dos inputs de nota/moments |
| `cmd_clip`/`cmd_render` | p/ ramo legado explícito | — | — | saem da rota padrão |
| `cmd_align()` | — | — | — | **criar** variante por janela (item novo) |
| `gatilhos-approve` × seleção de ids | — | **não fundir** (portões distintos) | — | — |

### 7.2 Migração e invalidação de estado

- **Nenhuma pasta/artefato é renomeado ou movido**: `_pronta()` continua por glob/mtime.
- RF2 é campo **aditivo** no artefato de units; artefatos antigos sem o campo = origem desconhecida (não inválidos).
- RF5 invalida cache das fases nota/moments uma vez (fingerprint `runner.py:235`) — reexecução gera os mesmos `nota`/`moments` pela nota de `swarm.json:3`.
- Pré-voo de roteiro: sem artefato novo na proposta inicial (regra interna ao `swarm make`); artefato dedicado exigiria tratar A8 explicitamente.
- Concat: mudança de cortes (fase 2) invalida **3–9** nos trechos tocados (`fases.md:60-65` — fase N invalida N+1 em diante, incluindo loudnorm/QA/export da fase 9); legenda (fase 8) é folha e não invalida upstream.

## 8. Critérios de aceite e testes existentes

Aceite: (a) roteiro reprovado no pré-voo não chega a `download-asset`; (b) artefato de units declara a fonte; (c) `workflow status` mostra o ramo principal (Concat) e o legado como explícito; (d) nota/moments idênticos sem `medidas` no caminho crítico; (e) nenhum run/cache antigo invalidado além do §7.2.

Testes **existentes** a rodar (não inventar teste novo — escopo deste PRD): `clippia test` (suíte registrada em `app/cli/main.py:26,63`), com atenção a `test_workflow.py`, `test_swarm_*.py` (nota/pool/moments_md/viewer_promise), `test_scraper_tick.py`/`test_scraper_collect.py`, `test_preflight_viewer_promise.py` e `test_gerador_legenda.py` (script Concat). Cobertura por mudança, só com testes existentes: RF2 → testes de units/index; RF5 → `test_swarm_*` (fingerprint `runner.py:235`); RF1 → `test_preflight_viewer_promise.py`. *(Revisão do Gemini sugeriu 1 teste novo por contrato; fica como follow-up do implementador, fora do escopo “não inventar teste novo” desta tarefa.)*

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Portão novo sem artefato trava o workflow (“nunca pronta”) | 4 | 4 | 16 | regra interna ao comando, ou artefato dedicado assumido como feature | [V] A8 |
| R2 | Tira `medidas` e muda nota/moments silenciosamente | 3 | 2 | 6 | nota de `swarm.json:3` + testes existentes de nota/moments | [V] |
| R3 | Align por janela custa mais que o benefício | 2 | 3 | 6 | medir custo wav2vec2/janela antes de adotar | [H] |
| R4 | Legado isolado quebra `post-build` | 3 | 2 | 6 | manter ramo explícito, não apagar | [V] |

## 10. Decisões e alternativas descartadas

- Curto-circuito captions→transcribe: **não** é mudança — já existe via `gera` QUALQUER. Decisão delegada da discussão com Gemini, aceita após réplica.
- `gatilhos-approve` ≠ seleção de ids: mantidos separados (correção aceita pelo Gemini).
- “Sem migração” vale para artefatos; RF5 tem invalidação de cache pontual (§7.2).

## 11. Perguntas em aberto

1. ~~Pré-voo de roteiro: regra interna ao `swarm make` (sem artefato novo) ou artefato dedicado `preflight_script.md` como feature assumida?~~ **Resolvida (R-Q1 do plano): regra interna ao `swarm make`** — sem artefato novo, sem fase nova no `fases.json` (§12). Implementado na Task 3 (`d89d5c9` + fix `fa79d68`): escopo `roteiro` roda antes de `broll_plan`/`visual_plan`, mantendo o artefato único `preflight.md`.
2. ~~Limiar de drift plataforma × Whisper que dispara o align por janela (a criar) — e quem aprova o custo?~~ **Resolvida (R-Q2 do plano): align por janela fora deste plano** — follow-up separado, com custo wav2vec2/janela medido antes de ser adotado (risco R3). Este plano entrega só o registro `transcript_source` (Task 1) + AVISO `transcript_source_plataforma` (Task 3) que um dia disparará a etapa 13.
3. ~~O ramo legado sai da rota padrão do `workflow run` ou só do `workflow make`?~~ **Resolvida (R-Q3/R-RF3 do plano): legado só declarado, sem fase executável nova** — Concat declarado principal por texto (`fases.json` + help do `workflow make`) e `clip_json`→`render` marcados LEGADO sob demanda explícita; `clip`/`render`/`swarm make` continuam funcionando sob demanda explícita. Implementado na Task 5 (`bfd82f0`).
4. ~~A tabela de dono único por raiz de estado (§RF6) fica só neste PRD ou vira doc de arquitetura?~~ **Resolvida (R-Q4): os dois** — tabela declarada neste PRD (RF6, §7.2) e formalizada como doc de arquitetura em `docs/planejamento/arquitetura/06-principios-e-portas.md` (subseção "Dono por raiz de estado", Task 5 `bfd82f0`), sem mover/apagar nenhuma raiz (aceite (e)).

## 12. Rodada 2 — pós-revisão do usuário

Última resposta do Gemini antes desta rodada: *“O PRD está aprovado para seguir — todas as correções da revisão crítica da v1 foram incorporadas corretamente, sem contradições com o mapa real do repositório”*, com 2 checagens finais.

| Ponto do Gemini | Minha resposta (Rodada 2) | Decisão |
|---|---|---|
| §7 etapa 11 (pré-voo lê `transcript_source`) está antes da 12 (seleção), mas o `swarm make --ids` só roda após selecionar — inverter 11↔12 [V: `make.py:226`, `cli.py:526-530`] | Aceito com ajuste: a inconsistência é de numeração no §7 (o §7.2 nem cita `transcript_source`), então “aprovado sem contradições” vira “aprovado com emenda”; e `preflight()` exige `spec: Path` (`make.py:117`), logo pré-voo sobre `moments.json` puro pré-seleção é função nova, não divisão | **Incorporado:** etapas 11↔12 invertidas no §7; nota explícita da função nova |
| §8/§9 (testes existentes + follow-up, riscos R1–R4) estão bem demarcados/calibrados | Aceito o aval; ponto fechado sem mudança | **Mantido como estava** |
| Priorizar Q1 e Q3 da §11 antes de implementar | Aceito com ajuste: Q1 proposta = regra interna (resolve R1/A8 via `_pronta()` `workflow/cli.py:28-29`); Q3 proposta = legado fora primeiro só do `make` (`cmd_make` `workflow/cli.py:124`), no `run` ele já para nas manuais (`:97-99`); ressalva de que Q2 é decisória p/ a existência da etapa 13 e Q4 é a única adiável | **Incorporado:** Q1 marcada resolvida na proposta; Q2 marcada decisória; Q3 com proposta registrada (ambas aguardam OK do usuário) |

Resposta final do Gemini a esta rodada: *(a) inverter 11↔12 — sim; (b) pré-voo pré-seleção sobre `moments.json` é função nova — sim; (c) Q1 = regra interna resolve R1/A8 sem artefato novo — sim.* Sem pontos novos rejeitados nesta rodada.

## 13. Emenda 2026-12-24 — RF7/RF8: emoção (debate Gemini pós-merge)

Contexto: após o merge do ciclo F0–F6 (PR #83), o teste old×new na Howard Lutnick (ep5) e um debate de 6 rodadas com o Gemini sobre como gerar moments mais emocionantes produziram evidência mecânica nova (não mais preferência):

- **Caso controlado m540:** timestamps, duração, retention (0,592 e componentes), viewer_promise e pregate **idênticos** entre OLD e NEW; nota 7,0 → 3,0. A única diferença de entrada da nota foi o resumo `loop=0` no prompt (RF5 do §12) + variância do rerun. O critic está ancorando em score de código.
- **Deserto de 421s:** no NEW, nenhum candidato entre 3010s–3431s (banda de 600s final zerada; OLD tinha 6 moments e gap máximo de 70s), com `lacunas=0` e `capitulos_cobertos=7/7` — a lacuna por capítulo não enxerga cauda descoberta dentro de capítulo coberto.
- **Componentes mortos/miscalibrados:** `pauses=1,0` em todos (transcrição de plataforma não traz pausas); `pace=0,0` para 170 wpm (m357); `payoff=0,0` nos dramáticos do OLD. Sinais de áudio estavam **desligados** nos dois runs (`ativado:false`).

**RF7 — Nota cega.** `candidate_text` não mostra mais scores/medidas de código ao critic: saem a linha `medidas:` (loop), retenção+componentes, heat, ritmo WPM/pausa e a frase-âncora de medidas no prompt (`MEDIDAS=` vazio); ficam id, duração, hook, texto de tela, título, `contexto que falta` da ficha, ações/anotações do pregate (fatos, não scores), contexto anterior e roteiro com tags. As medidas **seguem computadas** (`medidas.json`, coluna no moments.md, desempate interno da ordenação) — só não entram no prompt. Aceite: suítes de nota/medidas verdes com as asserções atualizadas para ausência; nenhuma mudança de ordenação, schema ou fingerprint de pool.

**RF8 — Cobertura temporal no pool.** (a) *Lacuna temporal:* trecho descoberto (união dos intervalos dos kept) com ≥180s de fala e zero candidates vira lacuna de LLM, além das lacunas por capítulo existentes (sem duplicar sobreposição). (b) *Resgate heurístico por faixa:* `find_moments(band_s=600)` (opt-in; default desligado preserva o golden) — faixa de 600s sem pick recebe a melhor janela não-sobreposta da faixa, mesmo além do top global; o pool passa `band_s=600`. Aceite: Howard ep5 refeito (cache de estágios refeito se o fingerprint reusar pool/nota antigos) sem gap ≥180s e sem banda de 600s zerada; suítes de pool/lacunas/heurístico verdes.

**Fora de escopo desta emenda (congelado como hipótese até existir ground truth):** decomposição da nota em emo/hook/payoff + âncoras calibradas, retention_v2 (matar pauses, recalibrar pace, léxico de risco), trilhas beat/arco 60–120s e agrupamento em cadeia, sinais de áudio first-class. Motivo: o tracking atual só registra views/earnings (0 nos agendamentos) e não há ingestão de retenção (AVD/swipe) no sistema — sem rótulo, tunar pesos é ajustar ao gosto do editor. Instrumentação mínima registrada como follow-up: `averageViewPercentage` dos 7 primeiros dias no YouTube (views ≥500) via Analytics API, gravada no tracking junto das features congeladas do moment_id; com 30–50 posts, correlação de Spearman separa sinal de palpite.

## 14. Emenda 2026-12-24 (2) — RF9/RF10 planejados: trilhas, split, nota decomposta e reordenação

Registrado por decisão do usuário; **nada implementado nesta emenda**. Nasce das duas brigas com o Gemini pós-RF8 (relatórios em `.superpowers/sdd/plano-implementacao/gemini-briga-rf8.md` e `gemini-briga-hook-reordenacao.md`), com os fatos conferidos em código/artefatos:

- **Resgate contíguo sem caminho de beat:** `fit.fit_parts` retorna `nao_aplicavel` para momento sem `parts` (`fit.py:283-284`); o bloco de 92,3s da lacuna temporal (`m200`, origem `lacuna_llm`, `parts=None`, `flags.fit=None`) entra sinalizado (`duracao_fora`) mas sem split — "nunca remove" por desenho.
- **Heurístico zerou a faixa do clímax:** banda 3000–3600s sem nenhum heurístico pickado (global ou resgate `band_s`); `m200.variantes=[]` e `m527` [2951–3010] adjacente intacto descartam a fusão gulosa — morreu na **pontuação** (pace 0, payoff 0, score léxico no limite), não na fusão.
- **Reordenação (peça apontada pelo usuário):** mover payoff/pico para a abertura muda o vídeo, mas hoje é bloqueada por três mecanismos: `_eh_spoiler` (`pool.py:147-156`) veta gancho dentro da faixa do payoff ou integralmente contido nela (sem distinguir **peak** × **resolution**); a montagem válida exige ranges ordenados sem sobreposição com payoff estreito no fim (`pool.py:71-99`) — forma cronológica; e o `fit_hook` transforma a unidade puxada para t=0 em `drop` nas outras partes (`hook.py:65-77`), arrancando a frase mais forte do payoff em vez de duplicá-la (teasing).
- **Definição operacional de bom hook (consenso, sem calibração em dado):** `unit_tension(u) = stakes(u) + sensory_scene(u)` por unidade (stakes 0–2: risco/perda/choque/mudança irreversível; sensorial 0–2: imagem/som/ação concreta visualizável) e `hook_tension(hook, payoff) = unit_tension(hook) × 1[não entrega a resolução no payoff]` — "não entregar a resposta" é propriedade do **par**, não da unidade. Léxico de stakes é feature fraca (morre na gíria: "killed it at work"), nunca gate de peak≠resolution.

**RF9 — trilhas + split no resgate (determinístico, primeiro).** (a) Separar a saída em `shorts_26_60` (exige contexto mínimo) e `arc_60_120` (setup longo permitido), sem disputarem a mesma ordenação — hoje o fora-da-banda é só penalizado na fila única. (b) Split/beat curto para bloco contíguo >60s oriundo de lacuna/resgate: recortar a melhor janela de 26–59,5s (ou rotear o bloco à trilha de arco, sinalizado). Aceite futuro: região 9/11 do Howard com beat curto publicável vindo do resgate, sem bloco de 92,3s/148,1s disputando a fila de Shorts.

**RF10 — nota decomposta + cold-open como variante (depois do RF9).** (a) Nota em eixos separados lidos no **par** (hook, payoff): `emo_intensity`, `unit_tension` (stakes+sensorial), `payoff_completeness` e check binário `entrega_a_resolução`; agregação no código por objetivo de campanha (sem tunar peso antes de ground truth). "Entregou a resposta cedo" sai do `hook_tension` e mora no eixo/contexto próprio. (b) Cold-open (pico/payoff puxado para t=0) **somente como variante opcional para o editor**, alimentada pelo check binário da rubrica — falso-positivo zero no automático (o `_eh_spoiler` não é relaxado por léxico); exige opção keep/replay no payoff em vez do `drop` forçado do `fit_hook`, e representação de parts fora de ordem. (c) Recalibração do `hook_score`/`find_moments` (features de stakes/sensorial; zerar a punição −2 de continuação quando há léxico de stakes) por último, calibrada pela correlação com a % assistida real. **Ordem obrigatória:** RF9 → RF10(a) → RF10(b) → RF10(c); decompor a nota antes das trilhas empurra arco longo para o topo da fila de Shorts.

**Status RF9 (implementado):** (a) `trilha` derivada (`shorts` dentro da banda, `arco` acima, `curto` abaixo) entra no candidate do pool + `metrics.por_trilha` e viaja em `flags.trilha` até o `moments.md` (linha-resumo no cabeçalho); (b) `_split_contiguo` no `_ingest_gap`: bloco contíguo do resgate acima da banda vira beats dentro da banda por partição exata (DP) só em fronteira de frase — sem partição viável, o bloco segue inteiro sinalizado. **Não feito de propósito:** separar a ordenação por trilha (a fila continua única gate > `duracao_fora` > nota — `arco` já perde por `duracao_fora`); nota decomposta e cold-open seguem no RF10.

## 15. Emenda 2026-12-25 (3) — teoria de retenção a partir de clipes reais (Dulude)

**De onde tiramos (proveniência):** das transcrições baixadas dos melhores clipes do Dr. Guillaume Dulude em `C:\Users\mathe\Desktop\Concat\Guillaume Dulude 001\.metadata\transcricoes\youtube\` (7 arquivos `.txt` com título/timestamps, ranks 1–7 dados pelo usuário), lidas na elicitação de 25/12/2026 com 3 lentes independentes (Round Table do espectador, Red/Blue do editor, Pre-mortem + Tree of Thoughts) e cruzadas com o código atual (`nota_v5`, `nota.py`, `pool.py`). **Limites do corpus [verificado]:** são só **3 trechos-fonte** (Tyson ×4 arquivos rank 1/3/4/6, "estão te ouvindo" ×2 rank 2/5, Tom Cruise ×1 rank 7; Jaccard até 0,81), sem views/AVD — logo tudo abaixo sobre retenção é **hipótese estrutural**, não prova causal; rank ≠ retenção (o mesmo trecho em rank 1 e 6 mostra confundimento por thumbnail/hora/empurrão).

**A teoria (padrão verificável nos textos):** não há motor único; a estrutura sustentada é **promessa específica em 0–2s → resposta parcial imediata → mecanismo nomeável → auto-teste em 2ª pessoa**. Emoção é subproduto (rótulo frio: "anxiety", "piercing look"), não causa. "Uma grande pessoa pensando" = **autoridade citada em 1ª pessoa encenando o raciocínio** ("I stare... I know I beat him" — quem pensa é o Tyson; o expert só traduz depois: "It's called avoidance"); ser só *assunto* de nome famoso (Cruise, rank 7) não basta. Identificação aqui é **diagnóstico aplicável ao próprio corpo** ("no blinking for more than 10 seconds", "when you feel anxiety coming up"), não empatia narrativa. Micro-sinal quantificado ("one tenth of a second", ">10 seconds") e **payoff em camadas** (Tyson paga aos ~5s, repete e nomeia aos ~21s; listening retém o veredito até a última linha) sustentam o meio; o ramo compartilhar/salvar **não é alimentado por nenhum dos 7 textos**.

**Lacunas do sistema que a teoria expõe [verificado]:** (a) `entrega_a_resolucao`/`viewer_effect`/`payoff_proof` são coletados e **descartados na ordenação** (média só dos 3 eixos); (b) título que o corpo não paga não é cobrado (rank 3 exagera, rank 7 "Isn't What You Think" sem payoff); (c) sem eixo de redundância, 4 cópias do mesmo trecho ocupam o top-7 (julgamento "independente e absoluto" sem custo de repetição percebida).

**Plano 80/20 registrado (nada implementado nesta emenda):** P0 medir antes de tunar — codar features cegas ao outcome (`regra_testável`, `payoff_posicao`/truncamento, citação em 1ª pessoa) e correlacionar com `stayed_to_watch`/`hold_3s` (schema `retencao/1` em `app/core/viewer_feedback.py`; ≥100 amostras, estratificado por duração e clusterizado por fonte); P0 cobrar título no texto via `entrega_a_resolucao` como sinalização de embalagem (sem teto automático); P1 `regra_testável`/`payoff_posicao` como observações tolerantes (padrão `lore_dep`, sem eixo novo); P2 dedup por fonte no pool. **Fora:** 4º eixo clareza/identificação (viés do m006), qualquer peso na média antes do P0, "emoção" como motor.

**As duas perguntas que esta emenda precisa responder (formuladas pelo usuário, 25/12/2026):**

**Q1 — Qual trecho faz a pessoa PARAR o doomscroll?** [Hipótese sustentada pelo corpus] Não é o gancho genérico: é a **primeira frase com nome próprio + promessa específica e verificável em segundos** — "Mike Tyson... the instant his eyes go off, I know I beat him" ou, sem celebridade, a pergunta utilitária direta ("How to know if someone is actually listening to you") com o teste já anunciado ("blinking like that"). O dedo para porque há algo **concreto e conferível** nos 0–3s: uma autoridade encenando a própria regra em 1ª pessoa, ou um sinal do próprio corpo que o espectador pode testar na hora. Contraexemplo do corpus: o maior gap título×texto (rank 7, Cruise) até para o dedo no título, mas o corpo não sustenta — parar ≠ ficar. *O que falta medir:* `hold_3s` real por variante (título constante, só o trecho muda) para separar o que para de verdade.

**Q2 — Qual é o mecanismo que faz a pessoa assistir DUAS vezes (loop/replay)?** [Hipótese; o corpus não prova replay] Três candidatos sustentados pelos textos: (a) **fechamento retido até a última linha** — o veredito ("split attention" / "doesn't care at all") só chega no fim, e o loop re-surpreende quem já sabe o mecanismo do Tyson ("avoidance" nomeado aos ~21s só faz sentido na segunda volta, quando o espectador re-vê o micro-sinal com o nome na cabeça); (b) **brevidade com custo baixo** — 12–16s das variantes curtas (rank 2/3) loopam quase de graça, ao contrário dos 31–32s (rank 1/4), que terminam cortados ("tick-tock. But" / "and so") e podem inflar % assistida por replay automático, não por atenção; (c) **utilidade reutilizável** — regra de 10s aplicável a qualquer conversa futura convida re-assistir para memorizar, não para se emocionar. *O que falta medir:* replay/loop separado de conclusão (AVD por segundo + contagem de plays repetidos), senão "90%" mistura atenção com autoplay. **Implicação para o sistema:** nenhum eixo atual mede Q2 — `entrega_a_resolucao`/`payoff_proof` são coletados e descartados; é o P0 acima que transforma Q1/Q2 em feature antes de virar peso.

**Placar assinado com o Gemini (25/12/2026, 7ª sessão do chat "Algoritmo Clippia: Emoção"; relatório completo em `.superpowers/sdd/plano-rf92/gemini-teoria-retencao.md`):** depois de ataque mútuo com evidência do corpus e do código, ficou assinado que (i) a nota de texto do RF10a só mede **continuar e terminar depois que a pessoa já começou** — ela **não** promete parar o dedo no doomscroll (parada é multimodal em 0–3s: imagem, voz e legenda ao mesmo tempo no autoplay) nem faz a pessoa assistir duas vezes (loop); o exagero está verificado no código em `app/prompts/nota_v5.md:21-23` ("para o dedo nos 3 primeiros segundos" julgando só pelo roteiro) e a correção dessa frase fica registrada para quando o prompt for revisado; (ii) em Q2, as 4 explicações possíveis — final retido, vídeo curto/autoplay, utilidade para usar depois, e final que emenda no começo — são **hipóteses concorrentes, nenhuma provada** (corpus de só 3 trechos, sem nenhum número real de assistência, e as transcrições terminam no meio da frase); o caso Tyson rank 1 × rank 6 é só uma possibilidade de confusão por título/thumbnail, **não prova** (são cortes diferentes, 31s × 24s); (iii) as observações `payoff_posicao`/truncamento, `citacao_1p` e `regra_testavel` ficam registradas com **peso zero** na nota até existir % assistida real — proibido dar ponto, tirar ponto, bloquear ou apagar variante a partir dessa teoria antes desse dado.

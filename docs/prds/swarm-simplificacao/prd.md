# PRD — Swarm enxuto que só dá nota: todos os momentos num `moments.md`, render em `simple-plus` com plano de B-roll

**Arquivo:** `docs/prds/swarm-simplificacao/prd.md`
**Status:** em execução: F0-F9 feitas (2026-12-10); F10 (medição real, autorizada na Q7) pendente (rev. 5: Q1-Q9 respondidas; Q4 revista: `interludes` removido; rev. 6: `episode_map` em dois estágios + dimensionamento central; rev. 7: medidas desacopladas (`loop`) + correções da G10 real)
**Data:** 2026-12-09
**Documentos irmãos:** `plano-implementacao.md` (fases F0-F10, arquivos, testes) · `gates.md` (critério de passa/falha por fase).
**Relação com PRDs anteriores:**
- **Continua e corrige** `docs/prds/swarm-candidatos-v3/` (2026-12-07). De lá ficam no código: replay, `metrics`, `run.json`/`--fresh`, `transcript_health`, controle de raciocínio. A Fase 2 de lá (`candidate_pool`) entrou com defeito (§1.2 P1) e é substituída. A Fase 4 de lá (creator e rules_reviewer no grafo) sai.
- **Usa** `docs/prds/broll-momentos-prd.md`: `edit/broll_slots.py` (slots determinísticos), a trava de B-roll do pré-voo e `download-asset` + sidecar continuam sendo o mecanismo. Este PRD acrescenta o **plano de B-roll por clipe** em arquivo e a cadência de 5 s de fala entre B-rolls para `simple-plus` (§7.6).
- **Encosta em** `post-json/prd.md`: `swarm post` continua existindo (Q4) e será migrado por aquele PRD; aqui ele só é mantido funcionando.
- **Muda regras do projeto** (lista em §12 "Docs a ajustar"; os docs de regra **não** são editados por este PRD, só na fase F9): sai a regra "todo clipe sai em `split`" (Q1), o provedor padrão passa a ser NVIDIA direto (Q6), e o swarm passa a escrever em `documentos/` (rev. 2).

Legenda: **[V]** verificado no repositório (arquivo:linha, comando ou artefato em `.clippia/`) · **[E]** estimativa (premissa dita) · **[H]** hipótese a confirmar.
Campanha de evidência: Double Coverage × David Benavidez, episódio `benavidez` (24,7 min). Runs em `C:\Users\mathe\Videos\Cortes\podcast\double-coverage\david-benavidez\.clippia\runs\`. A análise foi só leitura: 0 requisição de LLM, 0 render.

### Mudanças das revisões
| Rev. | Pergunta / diretriz | Resposta do usuário | Onde entrou |
|---|---|---|---|
| 2 | Descarte | O swarm só dá **nota**; nada de veto, quórum ou votação que elimine momento ou episódio | O1, RF4-RF7, §7.1, D3, D5 |
| 2 | Receita | Render dos momentos **só em `simple-plus`** | O7, RF9, §7.5 |
| 2 | Saída | Saída única `<campanha>/documentos/moments.md`, todos os momentos, nota desc | O2, RF8, §7.3 |
| 3 | Q1 regra `split` | A regra "todo clipe sai em `split`" **sai do projeto** | §12 Docs a ajustar; F9 |
| 3 | Q2 B-roll | `simple-plus` **continua exigindo B-roll**. Entra um **plano de B-roll por clipe**: um a cada ~5 s, pontos decididos pelo swarm, gravado em `.md` na pasta do clipe | RF12-RF15, §7.6, F6-F7 |
| 3 | Q3 formato | Sem resposta: **padrão assumido, revisável** = um `moments.md` por campanha, todos os episódios, sem teto | RF8, §7.3 |
| 3 | Q4 comandos (rev. 5: **`interludes` removido por decisão do usuário em 2026-12-10**, com as capacidades `interlude_plan`/`interlude_design`/`interlude_critic`, os 3 prompts e o agente `interlude_designer`; `make --recipes` ficou só com `standard`) | **Não apagar** `swarm post`, `visual-plan`, `visual` e `make --recipes`. Pode enxugar por dentro sem mudar o contrato; consertar só o que quebrar. O resto do swarm pode ser cortado à vontade | §7.1, O6, F8 |
| 3 | Q5 episódios | Sem resposta: **padrão assumido, revisável** = `--episode all` explícito, nunca padrão | §7.2 |
| 3 | Q6 provedor | **NVIDIA direto** | §12 Docs a ajustar; P11 resolvido |
| 3 | Q7 medição | **Autorizado** 1 run `--new --fresh` no david-benavidez, ~8 requisições, depois da implementação | F10, G10 |
| 4 | Q8 cadência de B-roll | **5 s de FALA entre um B-roll e o próximo** (fim de um até o início do seguinte), não 5 s entre inícios. Além disso: melhorar engine/manifest de B-roll para casar com os clipes da biblioteca e **reaproveitá-los** (um arquivo serve a vários clipes/momentos, com `src_start` diferente quando fizer sentido) | RF13, RF15, §7.6, R4, F6 |
| 4 | Q9 provedor | **NVIDIA direto, qualquer modelo NVIDIA** (`AGENTS.md` §2 já editado pelo usuário) | §12; F9 |
| 4 | Q1 (execução) | A regra do `split` **já foi removida** dos docs de regra | F9 (feito) |

---

## Rev. 7 (2026-12-10): medidas desacopladas (`loop`) e correções achadas na G10 real

- **Medidas:** fase `medidas` só de código entre `pool` e `nota` (`agentes/medidas/`, registro nome -> função, sem classes nem plugins), `medidas.json` por id de momento, `dimensionamento.medidas` (padrão `["loop"]`, `--set medidas=nenhuma`). Primeira medida: `loop` (abrir/fechar tensão no clipe montado: `abre_s`, `fecha_s`, `vao_s`, `aninhado`, `spoiler`, `final_aberto`, `tipo`). A nota vê uma linha `medidas:` por momento e uma frase na âncora (`{MEDIDAS}`); o `moments.md` ganha uma coluna por medida. **Não filtra nem reordena**; sem a fase tudo sai idêntico (teste byte a byte). Limites `loop_abre_max_s` 5 / `loop_vao_min_s` 8 / `loop_vao_max_s` 40 são **hipóteses** a calibrar (Rev. 7 não mede retenção; só instrumenta).
- **G10 real (Benavidez, 160 s, 17 req, 25 momentos) achou 3 bugs, corrigidos:** (1) `moments.md` vazio: o wrapper da fase `moments` sobrescrevia `moments.json` (doc `moments/1`); wrappers agora em `moments_fase.json`/`medidas_fase.json` (`runner.ARQUIVO_FASE`; colisão de `_files` vira erro) e há teste fim a fim com o runner real; (2) lacunas descartavam momento por validação (unidade repetida entre partes, gancho > 4,1 s, fora da faixa): agora conserta por código (`drop`, aparar, contíguo) ou anota risco; só "sem unidade válida" fica sem momento; (3) log LLM só saía no 1º thread: `core.log.submit` leva o contexto às threads e há um evento `llm_call` por chamada (modelo, prompt, tokens separados, latência, cache, tentativa, erro/timeout) + resumo por fase/modelo no `FIM`.
- **Risco:** o fingerprint das fases inclui o `dimensionamento` inteiro: mudar um limite do `loop` refaz as fases (o cache LLM por sha1 evita requisições, exceto a `nota`, cujo prompt muda com as medidas).

## Rev. 6 (2026-12-10): `episode_map` em dois estágios e dimensionamento central

**Motivo (G10 falhou 2x, `progresso.md`):** a chamada única pedia mapa + 14-20 fichas ricas (saída 6-9 mil tokens + raciocínio 4096, `max_tokens` 12000) sem streaming; um ping de 59 tokens leva 1 s, mas o modelo não terminava antes do read timeout de 120 s (`HTTP 0: The read operation timed out`). **Decisão do usuário:** não mexer no cliente (sem prazo total/timeout/streaming), modelo padrão segue `nemotron-3.5-super-vl-120b-a12b`; encolher a saída de cada chamada.
- **Estágio 1 (mapa):** 1 chamada, episódio inteiro, saída só `chapters/people/brands/tone` (`episode_map_v4`, `max_tokens` 2000, raciocínio desligado). **Entrada medida offline no Benavidez (399 unidades, 24,7 min): ~10,5 mil tokens** (~4 caracteres/token; `swarm run --estimar`).
- **Estágio 2 (fichas):** 1 chamada por janela de capítulos (4-6 min, 30 s de sobreposição; capítulos curtos agrupados, longos partidos), 3 em paralelo, 2 a 4 fichas (`fichas_v1`, `max_tokens` 1500, raciocínio 256) com o mapa como brief. Capacidade nova `episode_fichas`.
- **Fusão por código:** junta, remove sobreposição >= 50 % entre janelas (fica a maior), reordena, renumera `sNN`; validação/`cap_story`/`trim_blocked`/ganchos e o schema `episode_map/3` ficam (consumidores do `brief` não mudam). Janela sem resposta = sem fichas dali, `fichas_sem_ia[]`, status `parcial`, o pool por código cobre; falha total do mapa = erro claro (F1). Orçamento conferido antes da rede.
- **Dimensionamento central:** bloco `params.dimensionamento` do `swarm.json` + `swarm run --set chave=valor` + `swarm run --estimar` (zero rede); ver `app/ARCHITECTURE.md`. Efeitos medidos no replay: Benavidez = 1 mapa + 6 janelas + 2 lacunas + 3 lotes de nota = 12 chamadas; `--session-limit` mínimo recomendado para o episódio: 20.
- **Risco:** o ganho de tempo por chamada não foi medido na rede (G10 repete depois); se uma janela ainda estourar o timeout, reduza `janela_max_s` ou `fichas_max` por `--set` em vez de mexer em código.

## 1. Problema

O usuário quer que o swarm leia o episódio, ache **todos** os momentos com potencial, dê uma nota a cada um e entregue a lista ordenada. Quem escolhe o que renderizar é ele. Os momentos escolhidos saem em `simple-plus`, com B-roll a cada ~5 s. Hoje o swarm ficou atrás do resto do projeto, acumulou fases que vetam, votam e reescrevem, leva de 20 a 45 min por episódio de 25 min e **joga fora quase tudo**: o último run levou **2 momentos** ao fim, num episódio de 24,7 min com 17 histórias mapeadas, depois de o episódio inteiro ter sido bloqueado pela saúde da transcrição.

### 1.1 Estado atual

| Peça | Onde | Evidência |
|---|---|---|
| Grafo padrão | `episode_map → candidate_pool → critic [PORTÃO] → moments`; pós-portão `fit → compliance_check → creator → rules_reviewer`; opcionais `moment_finder`, `visual_check`, `interludes` | [V] `swarm.json:33-156` |
| Tamanho | 7 361 linhas em `agents/swarm/` (27 módulos), 415 em `core/llm_client.py`, 485 em `routing.json` | [V] contagem |
| Comandos | `swarm run/status/approve/visual/replay/metrics/migrate-paths/benchmark/visual-plan/interludes/make/post/doctor` + 13 apelidos `swarm-*` deprecados | [V] `swarm/cli.py:633-790` |
| Dependências dos comandos mantidos | `swarm post` usa `agentes/creator.py` (limpeza de pacote, capacidade `creator`) e `agentes/seo.py`; `make` usa `visual_check`; `visual-plan` usa `visual_planner.py`; (`interludes`/`interlude_designer.py` removidos na rev. 5) | [V] `postpack.py:19-20,117`; `make.py:235` |
| Saída | `.clippia/runs/<run>/moments.json` + `critic.gate.md`; nada em `documentos/` (hoje só `fontes.yaml`, `REGRAS.md`, `tracking.md`) | [V] `ls documentos/` |
| `simple-plus` | `recipes/podcasts/simple/plus/recipe.json`, apelido em `core/naming.py:20`; `broll.enabled: true`, face tracking, marcada LAB | [V] |
| B-roll hoje | `clip.json` `broll[]` = `{file, start, end, src_start}` (+ `termo`, `t_palavra` opcionais); pré-voo trava com `BROLL_CADA_S = 15` e `BROLL_MAX_S = 2`; slots por `broll_slots.plan` (`spacing_s 4`, `density_cap_s 7`, `gap_max_s 15`); efeito `video.broll.fullscreen@1` com `max_per_min 8`, `min_gap_s 4` | [V] `preflight.py:443-502`; `broll_slots.py:16`; `helpers.py:82-89`; `render.py:606-629`; `effects/lib/video/broll/fullscreen/effect.json:42` |
| Plano de B-roll em arquivo | não existe; a docstring de `broll_slots.py:3` cita uma fase `broll_planner` do swarm que não existe | [V] grep = 0 |

### 1.2 Defeitos

**A. Descarte**

| # | Defeito | Evidência |
|---|---|---|
| P1 | **`candidate_pool` trata todo capítulo como o episódio inteiro.** Ele lê `ch.get("start", 0.0)`/`ch.get("end", 1e9)`, mas os capítulos do mapa só têm `u_start`/`u_end`. Os 10 capítulos viram 330 janelas, a 1ª passada cai em 2 faixas repetidas 10× e o resultado é **9 brutos → 2**. O teste só confere o `schema`. | [V] `candidate_pool.py:119-120,146-148`; `run 20261207-034338/candidate_pool.json`; `tests/test_candidate_pool.py:45-66` |
| P2 | **Falha vira "0 candidatos" em silêncio.** Janela que falha devolve `[]` e a fase termina como sucesso. No run 032325, 318/330 janelas pararam em `orçamento de sessão estourado (30/30)`. | [V] `candidate_pool.py:188-189`; `run 20261207-032325` |
| P3 | **Heurístico e fichas fora do caminho padrão.** `heuristic: None` e `pregate: "limpo"` fixos; `moment_finder` opcional. O heurístico achou C01/C02; as 17 fichas do mapa não viram candidato. | [V] `candidate_pool.py:257-260`; `swarm.json:43-54` |
| P4 | **Filtros e tetos escondidos**: momento que não cabe inteiro na janela de 60 s some; `ingest(top=5)` por janela; o critic corta em 28. | [V] `candidate_pool.py:178-186`; `critic.py:163` |
| P5 | **A saúde da transcrição descarta o episódio inteiro** (`fala_perdida ≥ 5 %` para o run). | [V] `runner.py:424-434`; `run.json.health.override = true` |
| P6 | **Vetos empilhados**: veredito + `aggravate` + `objective_failure` no critic; `bloqueia_render` no `rules_reviewer` (11/13 bloqueados no run B); teto `drafts: 3` no creator. | [V] `critic.py:73-80,136-147,226-235`; `rules_reviewer.py:134`; `creator.py:744-749` |

**B. Desatualizado**

| # | Defeito | Evidência |
|---|---|---|
| P7 | **Creator quebrado**: `ex.submit(criar_um, ctx, cand)` com função de 1 argumento (`TypeError`); dossiê em `system=` com `user=""` (o prompt `creator_v3` nunca chega ao modelo); contorna `ctx.ask`. | [V] `creator.py:707,711-715,723` |
| P8 | Rascunho em `interlude`; o alvo agora é `simple-plus`. | [V] `creator.py:37` |
| P9 | O B-roll de `simple-plus` é decidido à mão, slot a slot, a partir da mensagem de erro do pré-voo; não há plano por clipe nem cadência de ~5 s (o pré-voo aceita 15 s sem B-roll). | [V] `preflight.py:443,457-462` |
| P10 | Creator planeja cards e interlúdios que `simple-plus` não usa. | [V] `creator.py` (`clean_cards`/`clean_interludes`) |
| P11 | `AGENTS.md` diz "só `:free` (OpenRouter)"; o código usa NVIDIA direto. Resolvido pela Q6: vale o código; o doc muda (§12). | [V] `cli.py:627` |
| P12 | Docs descrevem outro sistema (`06_swarm/CONTEXT.md`: 10 fases, qwen/llama/deepseek; ARCHITECTURE "passo 3"). Runs do shannon-briggs de 12-06 morreram com caminho do layout antigo e o log gravou `"swarm-run: ok"`. | [V] `06_swarm/CONTEXT.md:16,30-33`; `ARCHITECTURE.md:91`; log `swarm-run-shannon-briggs-ep1.jsonl` |
| P13 | A saída mora em `.clippia/runs/` (estado interno), espalhada em 3 arquivos. | [V] |

**C. Overengineering**

| # | Defeito | Evidência |
|---|---|---|
| P14 | Quatro geradores de candidatos; só um no caminho padrão, e é o defeituoso. Os 3 votantes são todos Nemotron. | [V] `swarm.json`; EVIDENCIAS v3 E2.1, E6 |
| P15 | O árbitro não muda o resultado: só roda em `rejeitado`, que o código converte em `ajustar` em seguida; 18/18 de concordância no run B. | [V] `critic.py:194-220,230-232` |
| P16 | Riscos calculados em 4 lugares (`code_risks`, `pregate`, `compliance_check`, `rules_reviewer`) + o pré-voo. | [V] |
| P17 | 12 de 26 capacidades do `routing.json` sem referência no código. | [V] grep = 0 |
| P18 | Resiliência empilhada: 3 modelos × (1 + 3 retries) × 3 escalonamentos × 2 reparos + passada `temperature=0`, timeout 300 s, circuit breaker persistido. | [V] `llm_client.py:127,138,177-208,335-390`; `llm_setup.py:16` |
| P19 | Toda chamada carrega o `REGRAS.md` inteiro. | [V] `common.py:59-63` |
| P20 | 3 gerações de prompt em paralelo (`*_v1`, `_v2`, `_v3`, `moment_finder_v4`). | [V] `app/prompts/` |

**D. Tempo**

| Fase | Parede medida | Chamadas | Evidência |
|---|---|---|---|
| `episode_map` | **601,7 s** (fresh, raciocínio com orçamento de 4 096) | 1 / 3 req | [V] run 030509 |
| `candidate_pool` | **476–600 s** | 25 | [V] runs 032325, 033206 |
| `critic` | 57 s com 2 candidatos · 789,5 s com 18 (antes) | ⌈N/10⌉ | [V] |
| **Até o portão** | **≈ 19–21 min** para 2 momentos | ≈ 27 | [V] soma |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Nenhum momento e nenhum episódio removido | `metrics.removidos = 0`; `listados == gerados − fundidos` |
| O2 | Saída única: `<campanha>/documentos/moments.md`, todos os momentos, nota desc | G5 |
| O3 | Muitos momentos | ≥ 1 por minuto de fala útil (≥ 20 no Benavidez); ≥ 85 % dos capítulos com fala cobertos |
| O4 | Rápido | ≤ 10 min de parede por episódio de 25 min, da transcrição ao `moments.md` (G10) |
| O5 | Poucas chamadas | ≤ 8 chamadas lógicas por episódio de 25 min no `swarm run` |
| O6 | Menos código, contratos dos comandos mantidos intactos | `agents/swarm/` ≤ 5 800 linhas (hoje 7 361); 0 capacidade órfã; `swarm post`, `visual-plan`, `visual`, `make --recipes` com a mesma CLI e a mesma saída |
| O7 | Render só em `simple-plus` | `swarm make --ids` só aceita `podcasts/simple/plus` |
| O8 | Todo clipe do swarm tem plano de B-roll | `_fontes/<v>/broll.md` com ≥ ⌈(dur − gancho)/5⌉ pontos; pré-voo trava sem material |

## 3. Não-objetivos

- **Não vetar, votar nem aprovar** na seleção. O usuário lê o `moments.md` e escolhe.
- **Não gerar** texto de postagem, cards, interlúdios nem plano visual **no `swarm run`**. Os comandos que já fazem isso (`post`, `visual-plan`, `make --recipes`; `interludes` saiu na rev. 5) continuam, sob demanda.
- **Não baixar B-roll automaticamente.** O swarm decide onde e o que mostrar e sugere a busca; o download continua por `download-asset` com URL e sidecar revisado (regra "sem IA", fonte conferida).
- **Não reescrever do zero.** `fit`, `pregate` (consertos), `hook`, `retention`, cache L1, replay, `run.json`, `broll_slots` e a trava de B-roll ficam.
- **Não aumentar votantes nem trocar de modelo.**
- **Não renderizar dentro do `swarm run`.**
- **Não editar agora** `AGENTS.md`, `CLAUDE.md`, `ARCHITECTURE.md` e a skill `clippia`: as mudanças de regra estão listadas em §12 e entram na F9.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário | Abrir `documentos/moments.md`, escolher ids, receber clipe `simple-plus` com o plano de B-roll pronto para preencher | Perder momento/episódio por filtro invisível; ver B-roll gerado por IA |
| IA executora (Sonnet) | Fases pequenas, replay a 0 requisição, formato fixo do `broll.md` | Rodar fresh fora da F10; mudar diretório por flag |
| Campanha nova | Rodar sem configurar 26 capacidades | Herdar regra de outra campanha |

## 5. Requisitos

### 5.1 Funcionais — seleção (`swarm run`)

| ID | Requisito |
|---|---|
| RF1 | **Pool por código (0 requisição)**: fichas `stories[]` do mapa (gancho de `hook_options`, payoff de `payoff_uid`, `fit`, consertos do `pregate`) + heurístico top-K (K = ⌈minutos de fala útil⌉). Sobreposição ≥ 50 % funde; os outros vão para `variantes[]`. |
| RF2 | **LLM só para lacunas**: capítulo com fala e sem momento recebe 1 chamada com o texto do capítulo (`moment_finder_v4`, raciocínio desligado). Faixa do capítulo resolvida por `u_start`/`u_end` (ou `start`/`end`, se houver). Sem janelas, sem 2ª passada. |
| RF3 | **Plano de requisições antes da rede**: se o total previsto passar do `--session-limit`, a fase para antes da 1ª chamada, com a conta. |
| RF4 | **Falha = anotação**: lacuna sem resposta → seção "Lacunas" do `moments.md`; lote de nota que falha → `nota —` + `sem_nota_ia`, no fim da lista; falha do mapa → pool só com heurístico + capítulos do YouTube. |
| RF5 | **Uma rodada de nota, sem veredito**: lotes de 10, 4 workers; o modelo devolve `nota_viral` (0–10), `motivo` (≤ 140 car.) e `riscos[]`. Sem árbitro, sem `top_candidates`, sem portão. |
| RF6 | **Nota final pelo código**: `nota_viral`, desempate por `retention.score` e calor do YouTube; pesos em `swarm.json` e no cabeçalho do `moments.md`. Risco não entra na nota. |
| RF7 | **Falha objetiva e transcrição ruim viram anotação**: duração fora de 25–60 s, faixa excluída, antes do `t_min` → risco `nao_renderizavel: <motivo>`; `fala_perdida` anotada; AVISO com `transcribe --repair-gaps` no cabeçalho. Nunca bloqueia. |
| RF8 | **Saída `documentos/moments.md`** (§7.3), regerada inteira e de forma atômica a cada `swarm run`, juntando o último run de cada episódio. Caminho em `settings/naming.yaml` (`documentos.moments: "moments.md"`). Arquivo existente sem o cabeçalho do swarm não é sobrescrito. *Padrão assumido, revisável (Q3): um arquivo por campanha, sem teto.* |
| RF10 | **IDs estáveis** `m###` pelo hash das unidades tocadas. |
| RF11 | **Métricas**: por origem, gerados, fundidos, listados, removidos (meta 0), sem nota, capítulos cobertos, requisições, parede. |

### 5.2 Funcionais — render e B-roll (`swarm make --ids`)

| ID | Requisito |
|---|---|
| RF9 | `clippia swarm make --campaign C --ids m003,m007 [--render]` monta por código o `clip.json` com `recipe: podcasts/simple/plus` na pasta do clipe (`cortes/<NNN Título>/_fontes/<v>/`), grava o `broll.md` (RF12), roda `render --preflight-only` e, com `--render`, render + `clip-score` **só se o pré-voo não tiver ERRO**. Outra receita = erro. |
| RF12 | **Plano de B-roll por clipe** em `cortes/<NNN Título>/_fontes/<v>/broll.md` (ao lado do `clip.json` da versão: o plano depende da linha do tempo final dessa versão; a raiz do clipe fica sem `.md` extra, como pede o PRD post-json). Formato fixo em §7.6. |
| RF13 | **Pontos decididos pelo swarm**: o código (`broll_slots.plan` com a cadência da receita) fixa o tempo de cada ponto em tempo FINAL: 5 s de fala entre um B-roll e o próximo (fim de um → início do seguinte), ≤ 2 s cada, fora do gancho, das emendas e do último 1 s, ancorado numa palavra concreta. 1 chamada de LLM por clipe (raciocínio desligado) escreve **o que mostrar** e a **busca** de cada ponto, a partir das palavras tocadas em volta. Pessoa/evento já reconhecido por `broll_slots` mantém a consulta do código. Se a chamada falha, cada ponto fica com a busca do código (ou as palavras-âncora) e a anotação `sem_ia`. |
| RF14 | **Consumo**: o pré-voo e o render leem o `broll.md` da versão. Linhas com `status ok` e `arquivo` existente viram itens `broll[]` (`file`, `start`, `end`, `src_start`, `termo`, `t_palavra`) **em memória**, quando o `clip.json` não traz `broll` próprio (o `clip.json` manual continua mandando). O `clip.json` não é reescrito. |
| RF15 | **Trava quando falta material**: cadência da receita (`broll.cada_s`, `simple-plus` = 5,0; padrão 15,0 para as outras) define `broll_lacuna`. Linha `pendente` (sem arquivo) dá ERRO `broll_pendente` com a busca sugerida; linha `sem_material` não conta como cobertura, e a lacuna resultante dá ERRO `broll_lacuna`. Só `--ignore-broll` libera (regra existente). `broll.md` ilegível = ERRO `broll_plano_invalido` com a linha. |

### 5.3 Não funcionais

- Camadas `cli → factories → core`; `edit/broll_plan.py` (novo, puro) é usado por `edit/helpers.py`/`render.py` e pelo `swarm make`; nenhum agente importa outro agente além dos helpers existentes.
- Um `ThreadPoolExecutor(4)` por fase com LLM; 20 req/min do `Budget`.
- Cliente LLM: timeout 120 s com raciocínio desligado, cadeia ≤ 2 modelos, 2 retries, 1 reparo; sai a passada `temperature=0`.
- `REGRAS.md` só na rodada de nota.
- Fingerprint inclui versão do agente e dos helpers.
- Escrita atômica; caminhos de `settings/*.yaml`; `bruto/` intocado.
- Provedor padrão NVIDIA direto (Q6), modelos de `routing.json`; `--provider openrouter` continua disponível.

## 6. Alternativas e escolha

| Critério (peso) | A. Corrigir P1/P7 e manter o grafo | B. **Pool por código + LLM nas lacunas + 1 rodada de nota + `broll.md` (escolhida)** | C. Voltar ao `moment_finder` de 3 votantes |
|---|---|---|---|
| Momentos listados (3) | médio | alto | médio (teto de 30) |
| Parede (3) | ~15 min [E] | ≤ 10 min [E] | ~20 min |
| Cumpre "só nota" (3) | não | sim | não (votação) |
| Robustez a falha (2) | baixa | alta | baixa |
| Código removido (2) | ~0 | ~1 600 linhas | ~800 |
| **Total (máx. 65)** | 23 | **63** | 24 |

Para o B-roll: **plano em `.md` legível e editável** (escolhido, pedido do usuário) contra **plano dentro do `clip.json`**, que caiu porque o usuário precisa ler e preencher arquivo por arquivo, e contra **plano em JSON + `.md` derivado**, que caiu por ser um arquivo a mais para o mesmo dado.

## 7. Solução escolhida

### 7.1 Grafo novo e o que fica

```
swarm run (por episódio):  episode_map (1) ─► pool (código + 0..k lacunas) ─► nota (⌈N/10⌉, paralelo) ─► moments_md ─► documentos/moments.md
swarm make --ids m003:     clip.json simple/plus ─► broll.md (código + 1 chamada) ─► pré-voo ─► [--render] render ─► clip-score
```

| Peça | Destino |
|---|---|
| `episode_map` | fica (raciocínio `{"budget": 2048}` ou `off`, decidido no replay) |
| `candidate_pool` | reescrito como `pool` |
| `moment_finder` + prompts v1-v3 | sai |
| `critic` rodada 1 | vira `nota` (sem veredito) |
| árbitro, `arbiter_*`, `swarm_arbiter`, `aggravate`, rejeição por `objective_failure` | saem |
| portão `critic`, `swarm approve`, `critic.gate.md`, `soft_gate` | saem (`approve` responde "portão removido: use documentos/moments.md + swarm make --ids") |
| `moments` (assemble) | vira `moments_md` (e mantém `moments.json` interno para `clip --run`) |
| `fit`, `compliance_check`, `rules_reviewer` como fases | saem do grafo; `fit` e `code_risks` viram funções |
| `creator` como fase | sai do grafo; o módulo fica **só** com o que `swarm post` e `make --recipes` usam (Q4) |
| `swarm benchmark`, apelidos `swarm-*`, `migrate-paths` | saem (`metrics` absorve o benchmark; apelidos após 1 ciclo com aviso) |
| **`swarm post`, `visual-plan`, `visual`, `make --recipes`** (`interludes` removido na rev. 5) | **ficam** com a mesma CLI e saída (Q4); enxugar por dentro só se o teste de contrato provar a mesma saída |
| `routing.json` | ficam só as capacidades usadas: `episode_map`, `moments_window` (lacunas), `critic_cold_viewer` (nota), `broll_plan` (novo, 1 chamada por clipe), `creator` (post), `visual_plan`, `vision_check`, `ping`/`smoke` |

### 7.2 Episódios (padrão assumido, revisável — Q5)
`--episode X` roda um episódio (regra dura com 2+ lives). `--episode all` (explícito, nunca padrão) roda todos os ids de `documentos/fontes.yaml` em sequência; episódio que falha vai para o cabeçalho do `moments.md` com o motivo e os outros seguem.

### 7.3 Formato do `documentos/moments.md` (padrão assumido, revisável — Q3)

```markdown
# Momentos — david-benavidez
Gerado: 2026-12-09 21:14 · swarm v4 · episódios: benavidez (run 20261209-210201_swarm)
Nota = nota_viral da IA (0-10; nvidia/nemotron-3.5-super-vl) · desempate: retenção do código, calor do YouTube. Risco não altera a nota.
Total: 31 momentos · 0 removidos · 2 sem nota da IA · 1 lacuna sem IA
AVISO transcrição benavidez: 190,5 s de fala perdida (334-379, 394-437, 441-456, 528-557 s). Corrigir: `clippia transcribe --campaign david-benavidez --episode benavidez --repair-gaps`
Renderizar: `clippia swarm make --campaign david-benavidez --ids m003,m007 --render` (receita simple-plus; o plano de B-roll sai em _fontes/<v>/broll.md)

| # | id | nota | episódio | início | fim | dur | título/gancho | motivo | riscos (anotação) | origem |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | m007 | 9 | benavidez | 05:56 | 06:37 | 41 s | "He wants fifty million." | Briga de dinheiro com Canelo, gancho direto, payoff fecha | fala_perdida (05:56-06:19) | ficha |
| 2 | m003 | 8 | benavidez | 02:49 | 03:24 | 35 s | "I sparred Cejudo at eleven." | História de infância com nome famoso (+2 variantes) | — | heuristico |
| 31 | m028 | 2 | benavidez | 23:10 | 24:16 | 66 s | "Thanks for having me." | Despedida | nao_renderizavel: duração 66 s > 60 s; abertura_host_cta | ficha |

## Lacunas
- c07 "Conditioning & Fascia Work" (15:40-16:37): sem momento; chamada falhou (timeout). Rodar de novo: `clippia swarm run --campaign david-benavidez --episode benavidez`.
```
(Exemplo ilustrativo de formato.) Regras: todas as colunas preenchidas (`—` quando vazio); `mm:ss` do episódio (`h:mm:ss` a partir de 60 min); ordem por nota desc, `—` no fim, empate pela retenção.

### 7.4 Degradação graciosa

| Falha | Hoje | Depois |
|---|---|---|
| `episode_map` falha | run para | pool com heurístico + capítulos do YouTube; AVISO |
| Lacuna falha | `[]` silencioso | seção "Lacunas" |
| Lote de nota falha | fase cai | `nota —` + `sem_nota_ia` |
| Orçamento insuficiente | para no meio | para antes da rede, com a conta |
| Transcrição ruim | bloqueia o episódio | AVISO + anotação |
| Momento fora de 25–60 s | removido | listado com `nao_renderizavel` |
| Chamada `broll_plan` falha | — | pontos com busca do código + `sem_ia`; o plano sai igual |
| Falta arquivo de B-roll | — | ERRO `broll_pendente` no pré-voo, render não roda; `--ignore-broll` libera |

### 7.5 Render em `simple-plus`
`swarm make` monta o `clip.json` (partes, gancho, overlay do momento; `recipe: podcasts/simple/plus`) com o `cliplayout` vigente (`cortes/<NNN Título>/_fontes/<v>/`). `simple-plus` é LAB: "Lab não posta sem avaliação da Reach" continua valendo. Rascunhos antigos (`clip-ai-draft.json` em 14 clipes) não são tocados.

### 7.6 Plano de B-roll (`_fontes/<v>/broll.md`)

**Cadência na receita** (`simple/plus/recipe.json`, bloco `broll`, chaves novas e existentes):
`cada_s: 5.0` (maior trecho de fala sem B-roll: fim de um até o início do próximo; rev. 4), `max_s: 2.0`, `spacing_s: 3.0` (fim de um até o início do próximo), `density_cap_s: 5.0`. O pré-voo passa a ler `cada_s` e `spacing_s` da receita (padrões 15,0 e 4,0 para as outras receitas, sem mudar nada nelas). O efeito `video.broll.fullscreen@1` declara `max_per_min: 8` e `min_gap_s: 4.0` [V `effect.json:42`]; com ~12 por minuto, a densidade precisa vir da receita ou o efeito ser ajustado (F6; se o validador de conflitos usa esses valores é [H]).

**Formato** (tabela fixa; o código lê só a tabela; o cabeçalho é livre):

```markdown
# Plano de B-roll — 007 He Wants Fifty Million (versão a)
Clipe: m007 · receita podcasts/simple/plus · duração final 41,2 s · gancho até 2,6 s · cadência 5 s (máx. 2 s cada)
Gerado: 2026-12-09 21:40 por swarm make (nvidia/nemotron-3.5-super-vl) · não editar a coluna `início` sem rodar o pré-voo de novo
Preencher: `clippia download-asset --campaign david-benavidez --clip 007 --url <link> --start <s> --dur <s> --note "<o que aparece>"`, depois escrever o nome em `arquivo` e mudar `status` para `ok`.

| n | início | fim | palavra | o que mostrar | busca | arquivo | src_start | status |
|---|---|---|---|---|---|---|---|---|
| 1 | 3.10 | 5.10 | Canelo | Canelo Álvarez entrando no ringue | Canelo Alvarez ring walk | canelo-walk.mp4 | 12.0 | ok |
| 2 | 8.25 | 10.25 | money | maços de dólar numa mesa | boxing purse money cash | — | — | pendente |
| 3 | 13.40 | 15.40 | Bivol | Bivol levantando o cinturão | Dmitry Bivol belt | — | — | sem_material |
```

Regras do formato: `início`/`fim` em segundos do clipe final (2 casas); `status` ∈ `pendente | ok | sem_material`; `arquivo` relativo a `cortes/<NNN Título>/assets/` (padrão atual de `broll[].file`); `—` = vazio. O parser (`edit/broll_plan.py`) é puro e recusa linha fora do formato com a mensagem e o número da linha.

**Quem lê o quê**

| Leitor | Usa |
|---|---|
| Pré-voo (`helpers.preflight` → `preflight.broll_findings`) | `ok` + arquivo existente = cobertura; `pendente` = ERRO `broll_pendente`; `sem_material` não cobre; lacunas pela `cada_s` da receita; `broll_source_findings` (sidecar, IA, arquivo ausente) igual a hoje |
| Render (`render.py:606`) | os mesmos itens `ok`, montados em memória como `broll[]` quando o `clip.json` não tem `broll` |
| Usuário | lê, baixa, preenche `arquivo`/`status`; pode trocar `o que mostrar`/`busca` à vontade |
| `swarm make` (re-execução) | não sobrescreve linhas `ok` nem `sem_material`; regera só se a linha do tempo da versão mudou (versão nova `<v>` = plano novo) |

### 7.6.1 Reaproveitamento da biblioteca (rev. 4, Q8)
- Índice de reuso: varre `cortes/*/assets/_manifest/*.meta.json` e `assets/` da biblioteca da campanha (somente leitura) e monta, em memória, uma lista `{arquivo, dur_s, termos (note, visual.logos, palavras-chave), origem}`.
- Para cada ponto do `broll.md`, ranking por palavra-chave (termos do ponto × termos do arquivo); o melhor arquivo com `dur_s` suficiente vira candidato `ok` com `src_start` escolhido dentro do arquivo (janelas diferentes quando o mesmo arquivo serve a mais de um ponto).
- O mesmo arquivo pode servir a vários clipes e momentos. Repetição é penalizada **só dentro do mesmo clipe** (mesmo arquivo com `src_start` sobreposto); entre clipes não há penalidade.
- Sem acerto acima do limiar, a linha fica `pendente` com a busca sugerida, como antes. Reuso não baixa nada e respeita `broll_source_findings` (sidecar, IA, arquivo ausente).

## 8. Métricas de sucesso

| Métrica | Hoje [V] | Alvo | Gate |
|---|---|---|---|
| Momentos listados (Benavidez) | 2 | ≥ 20 | G2, G10 |
| Removidos | 318 janelas perdidas; 11/13 bloqueados | 0 | G1, G4 |
| Episódio bloqueado | sim | nunca | G4 |
| Capítulos com fala cobertos | 11/20 (run B) · 2 faixas (último run) | ≥ 17/20 | G2, G10 |
| `moments.md` | não existe | completo, ordenado | G5 |
| Chamadas lógicas no `swarm run` | ≈ 27 até o portão | ≤ 8 | G3, G10 |
| Parede do `swarm run` | ≈ 19–21 min | ≤ 10 min | G10 |
| Clipe do swarm com `broll.md` | 0 | 100 % dos `swarm make` | G7 |
| Pontos de B-roll por clipe de 40 s | — | ≥ 8 (⌈(40 − 2,6)/5⌉) | G6, G7 |
| Linhas em `agents/swarm/` | 7 361 | ≤ 5 800 | G8 |
| Capacidades órfãs | 12 | 0 | G8 |
| Contrato dos 5 comandos mantidos | — | mesma CLI (`--help`) e mesma saída no teste | G8 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Fichas + heurístico piores que o LLM por janela | 3 | 2 | 6 | Recall de prata e C01/C02 no G2; a nota ordena; o usuário decide | H |
| R2 | Lista longa demais | 2 | 4 | 8 | Ordenação, motivo curto, variantes fundidas | H |
| R3 | `nota_viral` ruidosa (tudo 7–8) | 3 | 3 | 9 | Âncoras por faixa no prompt; distribuição no `metrics`; calibrar com rótulos | H |
| R4 | B-roll a cada 5 s = ~8–12 downloads manuais por clipe | 4 | 5 | **20** | Busca sugerida por ponto; `sem_material` + troca de ponto; reaproveitar `assets/` entre versões e entre clipes (índice de reuso §7.6.1); medir o tempo real do usuário no 1º clipe | V |
| R5 | Tela vira "só B-roll" (2 s a cada 5 s = 40 % coberto) | 3 | 3 | 9 | Teto `max_s 2,0`; `broll_proximo` com `spacing_s 3,0`; revisão no 1º render; cadência é parâmetro da receita | H |
| R6 | Conflito com a densidade do efeito `broll.fullscreen` (8/min) | 2 | 4 | 8 | F6 ajusta a densidade pela receita e testa `effects` | H |
| R7 | Enxugar `creator`/`make` quebra `swarm post` ou `make --recipes` | 3 | 3 | 9 | Teste de contrato antes de mexer (F8.0); se não houver teste, não enxugar | — |
| R8 | Desligar o raciocínio do mapa estraga as fichas | 3 | 3 | 9 | Replay compara fichas; fallback `{"budget": 2048}` | H |
| R9 | `moments.md` sobrescreve arquivo do usuário | 3 | 1 | 3 | Só sobrescreve com o cabeçalho do swarm | — |
| R10 | Regra `split` removida no código antes dos docs, e agentes seguem a regra velha | 2 | 3 | 6 | F9 atualiza os docs no mesmo PR da F7 | — |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Fichas + heurístico são a base do pool | LLM por janela | Mesma cobertura a 0 requisição |
| D2 | LLM só em capítulo sem momento | Janelas de 60 s + 2ª passada | Cortam momentos de 40–60 s; 25 chamadas |
| D3 | Só nota, sem veredito (**usuário**) | Crítico + árbitro + portão | O usuário decide |
| D4 | Riscos calculados uma vez e só anotados | `compliance_check` + `rules_reviewer` | 3–4 cópias; bloqueios artificiais |
| D5 | Nada bloqueia episódio nem remove momento (**usuário**) | Override; `rejeitado` | Diretriz |
| D7 | Render só em `simple-plus`; regra `split` sai do projeto (**usuário**, Q1) | `split` como padrão | Decisão do usuário |
| D8 | Saída única em `documentos/moments.md` (**usuário**) | Arquivos em `.clippia/` | Um lugar para ler |
| D9 | B-roll mantém a trava; plano por clipe em `.md` na versão (**usuário**, Q2) | Variante sem trava; plano no `clip.json` | O usuário quer o B-roll e quer ler/preencher o plano |
| D10 | Pontos de B-roll: tempo pelo código, conteúdo pela IA | IA decide os tempos | Segundos são sempre do código (princípio do projeto) |
| D11 | Manter `post`, `visual-plan`, `visual`, `make --recipes` (**usuário**, Q4; rev. 5: `interludes` apagado, 2026-12-10) | Apagar | Decisão do usuário |
| D12 | Provedor NVIDIA direto (**usuário**, Q6) | OpenRouter `:free` como padrão | Decisão do usuário; doc muda |
| D13 | Um `moments.md` por campanha, sem teto; `--episode all` explícito | Um por episódio; padrão "todos" | **Padrão assumido, revisável** (Q3/Q5 sem resposta) |

## 11. Perguntas em aberto

| # | Pergunta | Padrão até responder |
|---|---|---|
| Q3 | Um `moments.md` por campanha (todos os episódios) ou um por episódio? Teto de linhas? | Um por campanha, sem teto |
| Q5 | `--episode all` pode existir? | Sim, explícito, nunca padrão |
| Q8 | ~~Cadência de 5 s: início a início ou fala entre B-rolls?~~ | **Respondida (rev. 4): 5 s de fala entre B-rolls** (início a início ≈ duração do B-roll + 5 s); reaproveitar a biblioteca (§7.6) |
| Q9 | ~~Regra `:free`?~~ | **Respondida (rev. 4): NVIDIA direto, qualquer modelo NVIDIA** |

## 12. Docs a ajustar (na F9; nada editado agora)

| Arquivo | Trecho | Mudança |
|---|---|---|
| `AGENTS.md:27` | "Padrão `split`; `standard` só se o pré-voo permitir." | remover (Q1) |
| `CLAUDE.md:6` | "Todo clipe sai em `split`; `standard` só se o pré-voo passar." | remover (Q1) |
| `.claude/skills/clippia/SKILL.md:83` | "Todo clipe sai em `split` por padrão; `standard` só se o pré-voo permitir." | remover a 1ª parte; manter "nunca sobrescreva uma versão entregue" |
| `app/ARCHITECTURE.md:275` | "**Padrão do usuário: todo clipe sai em `split`** (a `standard` só quando o pré-voo permite)." | remover a frase; o resto do parágrafo (fotos automáticas do split) fica |
| `app/ARCHITECTURE.md:95` | fecho do "passo 3" que justifica `standard` como "regra do projeto (standard só sem logo)" | reescrever junto com a seção do swarm |
| `AGENTS.md` §2 | "IA: só modelos `:free` (OpenRouter), chave no `.env`" | "IA: provedor padrão NVIDIA direto (modelos gratuitos do `routing.json`); OpenRouter só `:free`; chave no `.env`" (Q6) |
| `app/ARCHITECTURE.md:49-61` | "IA (OpenRouter, SÓ modelos gratuitos) — passo 1" | título e "ordem de cada chamada" com o provedor NVIDIA como padrão |
| `app/ARCHITECTURE.md:62-113` | "IA passo 2" a "seleção v3" | substituir por uma seção "Swarm v4" (grafo, `moments.md`, nota, `broll.md`) |
| `app/ARCHITECTURE.md:563-572` | "Regras de receita" | B-roll de `simple-plus`: cadência 5 s, `broll.md`, `broll_pendente`, `broll_plano_invalido` |
| `docs/planejamento/00_contexto/architecture.indice.md` | linhas das seções | regenerar (`indice_check.py`) |
| `docs/planejamento/06_swarm/CONTEXT.md` | arquivo inteiro (10 fases, qwen/llama/deepseek, `budget_usd`) | reescrever para o grafo v4 |
| `docs/planejamento/AGENTS.md:27` | "Rodar/entender swarm (10 fases)" | "Swarm v4: nota → `documentos/moments.md`" |
| `docs/prds/_template/README.md:27,29` | "`documentos/` só por comando explícito do usuário" e "A IA só usa modelos `:free`" | exceção para `documentos/moments.md` do `swarm run`; provedor (Q6) |
| `docs/prds/swarm-candidatos-v3/PRD.md` | cabeçalho | status "superado em parte por `swarm-simplificacao`" |
| `app/factories/edit/broll_slots.py:3` | docstring cita a fase `broll_planner` que não existe | apontar para `swarm make` / `broll_plan.py` |
| Memória do usuário `feedback-o-que-funcionou-edicao.md` / `project-recipes-and-naming.md` | se citarem `split` como padrão | conferir e ajustar (fora do repo; só com OK) |

**Estado em 2026-12-10 (F9):** FEITO: `AGENTS.md` §2 e `CLAUDE.md` (Q1/Q9, pelo usuário), skill `clippia`, `app/ARCHITECTURE.md` ("IA - passo 1" com NVIDIA direto, seção "Swarm v4" no lugar de passo 2 a seleção v3, trava de B-roll com cadência 5 s, `broll_pendente`/`broll_plano_invalido`, `swarm post`), `architecture.indice.md` (regenerado, `indice_check.py` exit 0), `06_swarm/CONTEXT.md` (reescrito), `docs/planejamento/AGENTS.md` (roteador), `00_contexto/`, `04_edicao/` e `05_interludios/CONTEXT.md` (sem "10 fases"), `docs/prds/_template/README.md` (exceção `documentos/moments.md`, provedor NVIDIA), `swarm-candidatos-v3/PRD.md` (status "superado em parte"), `app/prompts/README.md` (reescrito), docstring de `broll_slots.py` (já apontava para `swarm make`/`broll_plan.py` desde a F6), `prds.resumo.md`. PENDENTE (fora do repo, só com OK do usuário): memória `feedback-o-que-funcionou-edicao.md` e `project-recipes-and-naming.md`.

## Não verificado

- Parede real do pós-portão depois do plano de eficiência (o creator cai, P7): números [E].
- Qualidade das fichas com raciocínio desligado e distribuição da `nota_viral`: medidas no replay e na F10.
- Se o validador de conflitos de efeitos aplica `max_per_min`/`min_gap_s` do `broll.fullscreen` ao render de `simple-plus` (R6).
- Se `simple-plus` passa no pré-voo com um momento do swarm e B-roll completo (nada foi renderizado).
- Tempo real do usuário para preencher ~8 B-rolls por clipe (R4).
- Runs 033206/034338 com o mesmo `graph_sha1` e 0 vs 9 brutos (o código mudou entre eles).
- Circuit breaker persistido entre sessões (só lido); shannon-briggs hoje (logs de 12-06).

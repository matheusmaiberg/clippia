# PRD — Swarm enxuto que só dá nota: todos os momentos num `moments.md`, render em `simple-plus` com plano de B-roll

**Arquivo:** `docs/prds/swarm-simplificacao/prd.md`
**Status:** em execução: F0-F9 feitas (2026-12-10); F10 (medição real, autorizada na Q7) pendente (rev. 5: Q1-Q9 respondidas; Q4 revista: `interludes` removido; rev. 6: `episode_map` em dois estágios + dimensionamento central; rev. 7: medidas desacopladas (`loop`) + correções da G10 real; rev. 8: auditoria real da campanha `ryan-serhant` → RF16-RF22, G11-G12, F11.1-F11.4 — **F11.1-F11.4 implementadas**; rev. 9: banda de duração por campanha (dado do canal de cortes) → RF23-RF26, D18-D20, F11.5)
**Data:** 2026-12-09 · rev. 8 em 2026-12-12 · rev. 9 em 2026-12-12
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
| 8 | Auditoria real (`ryan-serhant`) | O swarm está **bem na seleção e mal na nota/janela**. Corrigir o que é determinístico (risco por momento, fusão por gancho, `dur`, calibração) **sem** virar veto | §1.3, RF16-RF22, G11-G12, D14-D17, §13 |
| 9 | Avaliação do canal (retensão por duração) | A banda de duração é **dado do canal**, não contrato global: 25–37 s (alvo 30 s) no canal de cortes; `inside-deal` (podcast) fica em 25–60 s até ter dado próprio. Nesta entrega entra **só o mecanismo** (config por campanha), sem valor gravado em campanha nenhuma | §1.3 (P23), RF23-RF26, D18-D20, §14 |

---

## Rev. 9 (2026-12-12): banda de duração por campanha — o dado do canal contradiz o contrato global

**Origem:** avaliação do canal de cortes/faceless (12.912 visualizações, 57,63 h de watchtime, 84,09 % de média assistida; Feed dos Shorts 12.334 views, média **0:28**). Retenção por faixa de duração no mesmo canal: cortes de **25–37 s** bateram **91 %–134 %** de média assistida (acima de 100 % = reassistiu); acima de **40 s** o canal caiu para **47,7 %–50,5 %**. O degrau entre 37 s e 40 s é o sinal.

**O conflito medido no código (tudo global, tudo premiando o pior intervalo):**

| Ponto | O que faz hoje | Conflito com o dado |
|---|---|---|
| `app/core/contracts.py:20` | `DUR_MIN, DUR_MAX = 25.0, 60.0` + comentário *"60 s tem PRIORIDADE (retenção alta perto de 1 min)"* | hipótese **falsificada**: >40 s cai para ~50 % de média assistida |
| `app/core/contracts.py:23` (`dur_pref`) | 0 em 25 s → **1 em 60 s** (monótono) | premia exatamente a faixa que derruba a curva |
| `app/factories/moments/heuristic.py:25` | `"dur_bonus": 1.5` | 5º maior peso da heurística: vale **mais** que a diferença entre gancho bom e medíocre (`hook` 3,0) |
| `app/core/prompt_store.py` (`DUR_MIN`, `DUR_MAX`, `DUR_RULE`) | a IA recebe 25–60 s | a instrução de duração é global |
| `app/factories/agents/swarm/agentes/pool.py:105,418,523` | valida e gera na faixa 25–60 | idem |

**Evidência no próprio repositório:** o projeto **já tem** o modelo certo em `app/factories/moments/mining.py:43-46,237-245` (pico em ~30 s, decaindo até o cap; `DUR_TARGET = 30`, `DUR_SWEET_MAX = 45`). São **dois modelos de duração contraditórios** convivendo no mesmo código — a correção é **unificá-los**, não inventar política nova.

**Decisão do usuário (2026-12-12):**
1. A banda é **por campanha**: o dado é do canal de cortes; o `inside-deal` é podcast e **não tem dado próprio** (na F11.4 o G11 do `ryan-serhant` passou no limite: 8/10, e as duas falhas foram de duração — `m842` 76 s e `m059` 93,7 s).
2. Nesta entrega entra **só o mecanismo**: todas as campanhas continuam em 25–60 s (comportamento **idêntico** ao de hoje) até o usuário escolher a campanha e escrever os valores.
3. O usuário **autorizou** a escrita das chaves de duração no `campanha.json` da campanha escolhida — isso **ainda não aconteceu** nesta revisão (nenhuma campanha foi escolhida).

**O que a avaliação hits no Clippia — e o que fica de fora (para ninguém achar que a banda resolve tudo):**

| Item da avaliação | Onde o sistema já responde | O que fica |
|---|---|---|
| **Duração ideal 24–35 s** | RF23-RF26: banda por campanha + `dur_pref` com pico no alvo (mecanismo pronto na F11.5) | o **valor** (25–37 s, alvo 30 s) depende de o usuário escrever as chaves na campanha de cortes |
| **Abrir no pico da tensão (0–2 s)** | `HOOK_MAX_S = 3,5 s` + o `fit` reposiciona o gancho: a auditoria mediu **51/52 ganchos literais** e **entrada em 0 s** no clipe montado | o gancho **falado** ainda pode durar até 3,5 s; não há dado do canal para apertar para 2 s → pergunta aberta (Q10) |
| **CTR de busca/navegação** (título + capa) | `creator`/`seo` do swarm geram título por campanha (`seo_foco`) | thumb e SEO são **fora** do swarm de seleção |
| **Separar teste de retenção de escala** | — | é processo de publicação |
| **Elegibilidade da campanha (Content Rewards)** | `documentos/REGRAS.md` entra na nota (`injetar_regras`), `exclusoes`/`fontes` bloqueiam trecho | a regra da campanha é do usuário |

**Teste vivo (run `20261212-093804_swarm`, 2026-12-12):** primeiro run com a série F11 no código, na campanha `ryan-serhant` (autorizado pelo usuário). **8 requisições** (o `episode_map` veio **100 % do cache**, 13 hits; só a nota foi ao modelo, porque o `nota_v2` invalidou o cache — R14 previsto), exit 0, 75 s de parede, 52 momentos, 0 removidos, 0 sem nota.

| O que a série F11 tinha que resolver | No run vivo |
|---|---|
| G11 (gate do top-10) | **FALHA: 6/10** → o cabeçalho do `moments.md` abre com `AVISO G11 ep1: 6/10 passaram nos 4 checks de sanidade (banda 25–60 s)` e lista os 4 ids: `m842` (76,0 s), `m899` (107,4 s), `m786` (108,5 s), `m059` (93,7 s) — **as 4 falhas são de duração**; gancho literal 10/10, fala perdida 10/10, sem crédito 10/10 |
| RF18 (`dur` sempre presente) | **52/52** com `dur` (run antigo: 20/52) |
| RF19 (`score` independente da nota) | **52/52**; **zero** momento com `score == nota/10` (run antigo: 52/52) |
| RF16 (riscos de transcrição) | no run: `credito_bumper` 5, `legenda_corrompida` 4 (2 momentos — incl. o `m699`, que levaria "Trenton Larkin"/"Michael Scott" para a tela), `fala_perdida` 1 |
| RF17 (`gancho_duplicado`) | 2 momentos anotados um ao outro (par `m864`×`m774`), **sem fusão** |
| RF20 (distribuição da nota) | reportada no `swarm metrics`: média 4,94 · mediana 4,8 · banda 6–8,5 = 30,8 % · 9–10 = 0 · 13 notas distintas · 39 empates |
| RF21 (calibração) | "sem rótulos" — a campanha não tem `rotulos.jsonl`; **nenhum erro** |
| RF23-RF26 (banda por campanha) | banda padrão 25–60/alvo 60 no run (a campanha não tem config) → comportamento idêntico ao de antes |

**Resultado negativo que fica registrado (não é da série, é do R3):** o `nota_v2` **não** Ampliou a escala neste episódio. Comparando os dois runs do **mesmo** material (52 momentos, mesmo pool):

| | run `20261211-003747` (`nota_v1`) | run `20261212-093804` (`nota_v2`) |
|---|---|---|
| média | 4,97 | **4,94** |
| mediana | 4,5 | 4,8 |
| banda 6–8,5 | 34,6 % | **30,8 %** |
| faixa 9–10 | 0 | **0** |
| notas distintas | 16 | **13** |
| empates | 36 | **39** |

Ou seja: a distribuição ficou **um pouco mais achatada**, e a faixa 9–10 continua vazia. O defeito de amplitude (R3) **não foi corrigido pelo prompt** — a via que falta é a **calibração com rótulos humanos** (RF21, que exige o arquivo do usuário), e é possível que este episódio simplesmente não tenha momento 9–10. O `nota_v2` fica em vigor (a instrução de usar a escala inteira é correta), mas **a hipótese "o prompt resolve a amplitude" está falsificada por enquanto**.

---

**Origem:** auditoria manual + subagentes-juízes (26 dos 52 momentos julgados contra a transcrição, palavra a palavra) do run `20261211-003747_swarm` (campanha `ryan-serhant`, episódio `ep1`: 52 momentos, 25 fichas + 27 heurísticos, 11/11 capítulos cobertos, 27 requisições). Só leitura: nada foi renderizado, nada da campanha foi alterado. Relatórios dos juízes em `C:\Users\mathe\AppData\Local\Temp\opencode\ryan-serhant-eval\audit-A*.md` (temp, fora do repo).

**O que a auditoria mediu (fato, não opinião):**

| # | Achado | Medida |
|---|---|---|
| 1 | **O gancho é o acerto do swarm** | 51 dos 52 hooks são falados **literalmente** dentro da janela do momento (word-level sobre as 8 771 palavras do `ep1.json`). A seleção de material funciona. |
| 2 | **A nota não discrimina** | Fichas de topo (ranks 1–13): o swarm **superestimou** em +1,38 (erro médio) — as notas do swarm nesses 13 ficaram entre 7,9 e 8,5, e os **juízes** avaliaram os mesmos 13 momentos entre 6,5 e 8,5. Cauda heurística (ranks 40–52): **subestimou** em −0,81, com piso artificial em 3,0. Medido depois (F11.3): a distribuição das **52** notas é média 4,97 · mediana 4,5 · **faixa 9–10 vazia (0 momentos)** · banda 6–8,5 = 34,6% · 16 notas distintas · 36 empates. O defeito é **falta de amplitude nas duas pontas** (topo comprimido e cauda com piso), não "tudo 7–8" (ver R3). |
| 3 | **O resto da janela vem junto** | O setup empacotado é longo e sem graça (o gancho entra em 0 s no clipe montado, mas o payoff vem 45 s depois em `m842`). Só 5 clipes montados passam de 60 s — e o swarm marcou **exatamente esses 5** com `duracao_fora`: o tratamento de duração já está correto. |
| 4 | **A transcrição contaminada é invisível** | O ASR insere **rótulo de apresentador** ("Trenton Larkin", "Michael Scott") e o **crédito do programa** ("Ryan Serhant,Sam Schneider,Inside Deal,SERHANT") como fala; a legenda queimada reproduz isso palavra a palavra. O rank 3 (`m699`) levaria "Trenton Larkin" e "Michael Scott" para a tela. Assinatura medida: as palavras do rótulo têm **duração 0 s** no alinhamento; o crédito **se repete** em 6 unidades do episódio. |
| 5 | **Fala perdida não vira risco por momento** | `m318` cobre 17,4 s de áudio perdido (52% do clipe) e nenhum risco foi anotado: `transcript_health` só é gravado no `run.json` e nenhum agente do swarm consome `gate.janelas`. |
| 6 | **Quase-duplicatas sobrevivem à fusão** | `m864` (nota 8) e `m774` (nota 5) têm o **mesmo gancho** ("I said, I'm the Mr."); a fusão é por ≥ 50% de unidades tocadas (`pool.py:34`), não por gancho. |
| 7 | **`m548` é órfã** | Único momento cujo hook **não está na sua janela**: o hook é o crédito do bumper em 589,8 s; a janela é 1536,9–1571,7 s — 947 s de distância. |
| 8 | **`dur` some em 32 dos 52** no `moments.json` (27 heurísticos + 5 fichas sem `parts`); e `score` é gravado como `nota/10` (`moments_md.py:147`) — campo redundante, sem sinal independente. |

**Decisão do usuário (2026-12-12):** editar este PRD **primeiro**; depois implementar as correções com subagentes **sequenciais** (um por vez).

**O que NÃO muda:** D3 (só nota, sem veredito) e D5 (nada bloqueia, nada é removido). Toda correção nova é **anotação**, **métrica** ou **documento** — nenhuma veta, remove ou reordena momento. O gate novo (G11) só **mede e avisa**.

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

### 1.3 Defeitos medidos na auditoria real (campanha `ryan-serhant`, 2026-12-12)

A rev. 8 fecha o ciclo: o PRD ganhou uma **medição de campo** (52 momentos de um episódio real, julgados contra a transcrição) e a lista de correções que ela mandou. O que segue é o resumo acionável; os números e o método estão no bloco "Rev. 8" e nos relatórios dos juízes no temp.

| # | Defeito medido | Onde | Correção |
|---|---|---|---|
| P15 | **Fala perdida não é risco de momento**: `m318` tem 17,4 s de áudio perdido (52% do clipe) e nenhum risco anotado. `transcript_health` só vai para o `run.json`; nenhum agente do swarm lê `gate.janelas`. | `runner.py` (health), `pool.py:objective_risks` | RF16 (`fala_perdida`) |
| P16 | **Transcrição contaminada vira legenda queimada**: rótulo de apresentador inserido pelo ASR ("Trenton Larkin", "Michael Scott") e crédito do programa ("Ryan Serhant,Sam Schneider,Inside Deal,SERHANT") entrados como fala. O rank 3 (`m699`) levaria os dois nomes para a tela. A assinatura medida do rótulo é a **duração 0 s** das palavras do rótulo; a do crédito é a **repetição em várias unidades** do episódio. | `ep1.json` (358,65 s e 366,29 s), `ep1.srt` | RF16 (`legenda_corrompida`, `credito_bumper`) |
| P17 | **Gancho órfão**: `m548` tem o hook fora da janela (crédito do bumper em 589,8 s; janela em 1536,9–1571,7 s). O check de hook literal (`contracts.validate_moment`) só roda no caso contíguo, não no montado. | `contracts.py:164-173` | RF16 (`gancho_fora_da_janela`) |
| P18 | **Gancho repetido não é anotado**: `m864` (nota 8) e `m774` (nota 5) têm o mesmo gancho ("I said, I'm the Mr."); a fusão só olha ≥ 50% de unidades tocadas e nada compara o texto do gancho. | `pool.py:34` (`OVERLAP_MIN`) | RF17 (`gancho_duplicado`, anotação nos dois) |
| P19 | **`dur` ausente em 32/52** no `moments.json` (27 heurísticos + 5 fichas sem `parts`); quem consome o JSON perde a duração. | `contracts.py:130-133` (`make_moment` só põe `dur` com `parts`) | RF18 |
| P20 | **`score` é eco da nota** (`score = nota/10`), sem sinal independente; a nota real está em `flags.nota`. | `moments_md.py:147` | RF19 |
| P21 | **Nota não discrimina** (superestima o topo em +1,38, subestima a cauda em −0,81, banda 6,5–8,5, piso 3,0). R3 era hipótese; agora é medição. | `nota.py` (prompt `nota_v1`), `swarm metrics` | RF20, RF21, RF22 (calibração mensurável) |
| P22 | **Não existe gate de qualidade do topo**: a G10 mede **volume** ("momentos ≥ 20"), não se os 3 primeiros são bons clipes. | `gates.md` | G11 (mede e avisa) |
| P23 | **A banda de duração é global e premia a pior faixa**: contrato 25–60 s com "60 s tem PRIORIDADE", `dur_pref` monótono até 60 s e `dur_bonus` 1,5 (5º maior peso da heurística). O canal de cortes mediu o oposto: 25–37 s = 91 %–134 % de média assistida, >40 s = 47,7 %–50,5 %. Dois modelos de duração convivem no código (`contracts.py` monótono × `mining.py` pico em 30 s). | `contracts.py:20-25`, `heuristic.py:25`, `prompt_store.py` (`DUR_RULE`), `pool.py:105,523` | RF23-RF26 (banda por campanha + uma só função de preferência) |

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

**RF16-RF22 — correções da rev. 8 (auditoria `ryan-serhant`; todas são anotação/métrica, nunca veto — D3, D5):**

| ID | Requisito |
|---|---|
| RF16 | **Risco de transcrição por momento.** O `pool` anota, por momento, riscos determinísticos lidos da transcrição e da saúde do episódio, sempre com `source: "codigo"` e detalhe com a faixa em segundos: (a) `fala_perdida` — segundos de fala perdida **dentro da janela tocada**, com o % do clipe; (b) `legenda_corrompida` — a unidade começa com um **rótulo de apresentador inserido pelo ASR**: ≥ 2 tokens iniciais com forma de nome próprio (capitalizados e fora de uma lista de palavras comuns) **com duração de palavra ≤ 0,10 s** no alinhamento — a assinatura do rótulo é não ocupar tempo. Exemplo medido no `ep1`: a unidade `u0066` começa com «Trenton Larkin» e as duas palavras têm duração 0,0 s; (c) `credito_bumper` — a janela toca **crédito/rodapé do programa**: uma sequência de ≥ 2 campos separados por vírgula, todos com forma de nome, que **se repete em ≥ 2 unidades do episódio** (assinatura do crédito que rola). Exemplo medido no `ep1`: «Ryan Serhant ,Sam Schneider ,Inside Deal ,SERHANT», que aparece em 6 unidades; (d) `gancho_fora_da_janela` — o hook **não é trecho literal das unidades tocadas**, inclusive no momento montado (hoje o check só cobre o caso contíguo). Nada é removido; o momento segue na lista. |
| RF17 | **Gancho repetido vira risco, não fusão.** Dois momentos cujo gancho normalizado (`core.contracts.norm`) é igual — ou em que o gancho menor aparece no maior como **subsequência ordenada** de tokens com **≥ 80%** dos tokens do menor — são **anotados um ao outro**: os dois ganham o risco `gancho_duplicado` com o **id do irmão**. **Nenhum é fundido, removido ou reordenado**: a lista promete *todos* os momentos e quem escolhe é o usuário (D3/D5). A fusão por sobreposição de unidades (`OVERLAP_MIN`) continua como está. *A ordem importa: sem ela, o crédito do programa ("Ryan Serhant ,Sam Schneider ,Inside Deal") casava com a assinatura de outro momento e criava par falso. **Piso de 3 tokens nos dois ramos** (rev. 9, B1): gancho de 1–2 tokens repetido ("Yes", "Right now") é ruído de transcrição, não duplicata.* |
| RF18 | **`dur` sempre presente.** Todo momento em `moments.json` tem `dur` = duração **tocada** (montada quando há `parts`, contígua quando não). O `moments.md` passa a mostrar a duração tocada, não `end - start`. |
| RF19 | **`score` deixa de ser eco da nota.** `moments.json` não grava mais `score = nota/10`; `score` volta a ser o score do código (retenção) e a nota fica só em `flags.nota`. |
| RF20 | **Distribuição da nota em `swarm metrics`.** `swarm metrics` passa a reportar a **distribuição** das notas: histograma 0–10 (faixas de 1), média, desvio-padrão, mediana, % na banda 6–8,5, nº de notas distintas e nº de empates. É a medição do R3 — sem ela, "a nota está ruim" não é verificável. |
| RF21 | **Rótulos humanos para calibrar.** `<campanha>/.clippia/avaliacao/rotulos.jsonl` (o caminho `Campaign.rotulos` já existe): uma linha JSON por momento com `id`, `nota` (0–10) e `motivo`. `swarm metrics` compara a nota da IA com os rótulos: erro absoluto médio, **acordo do top-10** (ids em comum com o top-10 da IA) e correlação de Spearman. Sem rótulos, a seção sai como "sem rótulos" (nunca erro). |
| RF22 | **Prompt da nota com âncora de uso da escala.** `nota_v2.md` (nova versão; sha1 novo, cache da nota invalidado): as âncoras por faixa ficam e entra a instrução de **usar a escala inteira** (não concentrar tudo em 7–8) e de dar nota **dura** a momento cujo gancho não é pago pelo clipe. |

**RF23-RF26 — rev. 9 (banda de duração por campanha; nenhuma correção muda o comportamento de quem não configurar nada — RF26):**

| ID | Requisito |
|---|---|
| RF23 | **Banda de duração por campanha (fonte única).** A banda vive na config da campanha (`<campanha>/campanha.json`, as chaves que já vivem lá: `dur_min`, `dur_max`, `dur_alvo`, em segundos). `core/campaign_cfg.banda_dur(c) -> (min, max, alvo)` é a **única** função que resolve a banda: sem config, devolve o contrato global (`core.contracts`: 25, 60, **alvo 60**); com config, devolve o que a campanha pediu, com `alvo` default = `max`. Valor inválido (`min ≥ max`, `alvo` fora de `[min, max]`, número não numérico) = **erro claro** na leitura da config (nunca valor silencioso). O código **não grava** a config: ela é do usuário. |
| RF24 | **Uma só função de preferência de duração, com pico no alvo.** `core.contracts.dur_pref(dur, lo, hi, alvo)`: sobe de 0 em `lo` até **1 em `alvo`** e desce até 0 em `hi`; fora da banda, 0. Com `alvo == hi` (default) ela é **idêntica** à função atual (monótona). `factories/moments/heuristic.py::find_moments` passa a usar a banda e o alvo da campanha no `dur_bonus` (peso 1,5 mantido: ele passa a premiar a proximidade do **alvo**, não de 60 s). A mineração por frase (`mining.py`) passa a usar a banda da campanha quando existir (`dur_min`/`dur_max`/`dur_alvo`), **preservando a forma atual** (pico, patamar e cauda negativa) para não mudar o ranking do fluxo `phrases`. |
| RF25 | **A banda vale em todo o funil (sem divergência).** Mesma banda em: validação (`duracao_fora`, `contracts.validate_moment`), heurística (`find_moments`), lacunas (`llm.ingest`), `moments find` (CLI), **prompt** (`DUR_MIN`, `DUR_MAX`, `DUR_RULE`), **G11** check (d) e `metrics`. `core/prompt_store.py` passa a conhecer a campanha (`global_vars(c=None)`, `Prompt.render(c=...)`, `globals_fingerprint(c)`); `common.ask` injeta a campanha. O texto do prompt continua **genérico** (número por placeholder, nada hardcode). O fingerprint das fases inclui a banda → **mudar a config invalida o cache das fases** que usam prompt. O cache do LLM **não** é envenenado: a chave inclui o *system renderizado* (`app/core/llm_client.py:289`), que muda com a banda → campanha com banda diferente não reusa resposta de outra. |
| RF26 | **Sem config, nada muda (garantia de comportamento).** Sem `dur_min`/`dur_max`/`dur_alvo`, **toda** a saída é igual à de hoje: banda 25–60 s, `alvo = 60` (monótono), `dur_bonus` com o mesmo peso e o mesmo valor, prompts com os mesmos números, G11 com a mesma faixa. Teste de regressão obrigatório: campanha sem config → `dur_pref`, `find_moments` e o prompt com os mesmos valores de antes. |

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

**Rev. 8:** a coluna `dur` passa a mostrar a **duração tocada** (RF18), não `end - start` (o cabeçalho do `moments.md` explica que "início–fim" é a janela da história e "dur" é o que o clipe toca); a coluna de riscos ganha os códigos novos (`fala_perdida`, `legenda_corrompida`, `credito_bumper`, `gancho_fora_da_janela`, `gancho_duplicado`); e o cabeçalho ganha a linha do **AVISO do G11** (quantos dos 10 primeiros passam no check de sanidade) e a **distribuição da nota** (RF20).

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

**Métricas novas da rev. 8 (calibração e sanidade — G11, G12).** A coluna "Hoje" abaixo já foi **medida** na campanha `ryan-serhant` (run `20261211-003747_swarm`, 52 momentos):

| Métrica | Hoje [V] | Alvo | Gate |
|---|---|---|---|
| Top-10 com gancho literal na janela tocada | 51/52 no total; entre os 10 primeiros, não medido | 10/10 | G11 |
| Top-10 sem fala perdida > 20% da duração tocada | não medido (`m318` = 52% e passou) | ≥ 9/10 | G11 |
| Top-10 sem crédito/rodapé na janela | não medido (rank 3 e 21 são bumper/contaminação) | ≥ 9/10 | G11 |
| Top-10 com duração tocada em 25–60 s | não medido | ≥ 8/10 | G11 |
| Distribuição da nota (histograma, média, desvio, % na banda 6–8,5, nº de notas distintas) | **não existia**; medido agora: média 4,97 · mediana 4,5 · banda 6–8,5 = 34,6% · 9–10 = 0% · 16 distintas · 36 empates | reportada em `swarm metrics` | G12 |
| Erro da nota contra rótulos humanos (MAE, top-10 em comum, Spearman) | **não existe** (a campanha não tem `rotulos.jsonl`) | reportada quando houver rótulos | G12 |
| Momentos com `dur` no `moments.json` | 20/52 | 52/52 | G12 |
| Momentos com `score` independente da nota | 0/52 (`score = nota/10`) | 52/52 | G12 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Fichas + heurístico piores que o LLM por janela | 3 | 2 | 6 | Recall de prata e C01/C02 no G2; a nota ordena; o usuário decide | H |
| R2 | Lista longa demais | 2 | 4 | 8 | Ordenação, motivo curto, variantes fundidas | H |
| R3 | `nota_viral` ruidosa (tudo 7–8) | 3 | 3 | 9 | Âncoras por faixa no prompt; distribuição no `metrics`; calibrar com rótulos | **Medido na F11.3: a hipótese "tudo 7–8" é FALSA** neste run (36/52 abaixo de 6, pico em 4–5, faixa 9–10 vazia). O defeito real é **amplitude**: topo comprimido (8,5 no lugar de 9–10) e cauda com piso 3,0. Mitigação: `nota_v2` (escala inteira) + distribuição em `metrics` + rótulos humanos | H |
| R4 | B-roll a cada 5 s = ~8–12 downloads manuais por clipe | 4 | 5 | **20** | Busca sugerida por ponto; `sem_material` + troca de ponto; reaproveitar `assets/` entre versões e entre clipes (índice de reuso §7.6.1); medir o tempo real do usuário no 1º clipe | V |
| R5 | Tela vira "só B-roll" (2 s a cada 5 s = 40 % coberto) | 3 | 3 | 9 | Teto `max_s 2,0`; `broll_proximo` com `spacing_s 3,0`; revisão no 1º render; cadência é parâmetro da receita | H |
| R6 | Conflito com a densidade do efeito `broll.fullscreen` (8/min) | 2 | 4 | 8 | F6 ajusta a densidade pela receita e testa `effects` | H |
| R7 | Enxugar `creator`/`make` quebra `swarm post` ou `make --recipes` | 3 | 3 | 9 | Teste de contrato antes de mexer (F8.0); se não houver teste, não enxugar | — |
| R8 | Desligar o raciocínio do mapa estraga as fichas | 3 | 3 | 9 | Replay compara fichas; fallback `{"budget": 2048}` | H |
| R9 | `moments.md` sobrescreve arquivo do usuário | 3 | 1 | 3 | Só sobrescreve com o cabeçalho do swarm | — |
| R10 | Regra `split` removida no código antes dos docs, e agentes seguem a regra velha | 2 | 3 | 6 | F9 atualiza os docs no mesmo PR da F7 | — |
| R11 | **Legenda queimada com erro de ASR** (rótulo de apresentador, crédito do programa) vai para a tela sem ninguém ver | 4 | 3 | 12 | RF16: risco `legenda_corrompida`/`credito_bumper` por momento + G11 + aviso de `--repair-gaps` no cabeçalho | H |
| R12 | **Fala perdida dentro do clipe** (o clipe fica com 50% de áudio faltando) | 4 | 3 | 12 | RF16: risco `fala_perdida` por momento (s e %) + G11 | H |
| R13 | **Anotar gancho repetido polui a lista** | 2 | 2 | 4 | O risco `gancho_duplicado` cita o id do irmão; nada é fundido nem removido; o usuário decide (D15) | H |
| R14 | **Mudança no prompt da nota invalida o cache e custa requisições** | 2 | 3 | 6 | `nota_v2.md` só na F11.3; o cache é por sha1 do prompt; rodar `--estimar` antes | H |
| R15 | **Banda errada na config trava o run** (ou, pior, distorce a seleção sem ninguém ver) | 3 | 2 | 6 | Valor inválido = erro claro na leitura (RF23); a banda aparece no `moments.md` e no `metrics.json` (fonte visível); o G11 mostra a faixa usada | H |
| R16 | **Mudar a banda invalida o cache das fases** (requisições de novo) | 2 | 3 | 6 | O fingerprint de fase inclui a banda (RF25); rodar `swarm run --estimar` antes de mudar a config | H |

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
| D14 | **Correção da auditoria = anotação, métrica e documento; nunca veto** (rev. 8) | Riscos novos que bloqueiam/removem | D3/D5 são mais fortes que o conforto da revisão; o usuário decide |
| D15 | **Gancho repetido vira risco, não fusão** (rev. 8) | Fundir momentos com o mesmo gancho | `m864` (nota 8) e `m774` (nota 5) abrem com a mesma frase mas o swarm os julgou momentos **diferentes** (3 pontos de nota); fundir esconderia um deles da lista, e a lista promete todos (D3/D5). Anotar e deixar o usuário decidir. A comparação exige **ordem** dos tokens, senão o crédito do programa casa com assinatura de outro momento |
| D16 | **Rótulos humanos em `.clippia/avaliacao/rotulos.jsonl`** (rev. 8) | Novo esquema/arquivo de campanha | `Campaign.rotulos` já aponta para esse caminho; é dado interno, não `documentos/` |
| D17 | **O gate de qualidade do topo só mede e avisa** (rev. 8) | Portão que reprova o run | A G10 mede volume e passa; falta medir se o topo é bom — mas reprovar o run seria veto (D3/D5). O gate escreve AVISO + `metrics.json`, e a decisão continua no usuário |
| D18 | **A banda de duração é por campanha, não global** (rev. 9, usuário) | Contrato global único (25–60 s) | O dado de retenção por faixa é **do canal** (25–37 s = 91 %–134 %; >40 s = ~50 %); o `inside-deal` é podcast e não tem dado próprio. Um contrato global premia a pior faixa em metade das campanhas |
| D19 | **O default não muda** (rev. 9, usuário) | Trocar a faixa global de uma vez | Sem config, a banda continua 25–60 s com `alvo = 60` (monótono) — **byte a byte igual** ao de hoje (RF26). Quem quiser 25–37/alvo 30 configura a campanha |
| D20 | **A config é do usuário** (rev. 9, usuário) | O swarm deduz a banda dos dados do canal | O código não mede retenção do canal; o usuário mede fora e escreve. O usuário **autorizou** a escrita das chaves na campanha escolhida, **quando** escolher |

## 11. Perguntas em aberto

| # | Pergunta | Padrão até responder |
|---|---|---|
| Q3 | Um `moments.md` por campanha (todos os episódios) ou um por episódio? Teto de linhas? | Um por campanha, sem teto |
| Q5 | `--episode all` pode existir? | Sim, explícito, nunca padrão |
| Q8 | ~~Cadência de 5 s: início a início ou fala entre B-rolls?~~ | **Respondida (rev. 4): 5 s de fala entre B-rolls** (início a início ≈ duração do B-roll + 5 s); reaproveitar a biblioteca (§7.6) |
| Q9 | ~~Regra `:free`?~~ | **Respondida (rev. 4): NVIDIA direto, qualquer modelo NVIDIA** |
| Q10 | O gancho **falado** pode ser apertado de 3,5 s para ~2 s (avaliação do canal: "abra no pico em 0–2 s")? | **Padrão: 3,5 s** (`HOOK_MAX_S`) — não há dado de retenção por duração do gancho falado, só por duração total. O `fit` já reposiciona o gancho no frame 0 (entrada em 0 s no clipe montado, 51/52 hooks literais) |
| Q11 | Qual campanha recebe a banda 25–37 s / alvo 30 s? | **Nenhuma por enquanto** (D19/D20): o mecanismo entra na F11.5 e o valor fica com o usuário. Medido: a banda 25–37 reprovaria o top-10 do `ryan-serhant` (2/10 passam o check de duração) — por isso ela **não** pode ser global |
| Q12 | O `dur_rule` do prompt ("o tamanho é NEUTRO") deve passar a falar do **alvo** da banda (`DUR_ALVO`) e do pico ("não estique para {DUR_MAX}")? | **Pendente do usuário.** Hoje o prompt diz que 30 s vale como 58 s, mas o código paga mais no alvo (no default: 60 s) — os dois modelos discordam. Corrigir exige reescrever o `dur_rule` → **muda o sha1 e invalida o cache das fases** (13 chamadas do `episode_map` na `ryan-serhant`). Se a campanha escolhida for a do canal (banda com alvo no meio), a discordância passa a ser **factual** (o texto cita 58 s, fora da banda) |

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

**Docs a ajustar na F11 (rev. 8):**

| Arquivo | Mudança |
|---|---|
| `docs/prds/swarm-simplificacao/gates.md` | G11 (qualidade do top-10: mede e avisa) e G12 (métricas de calibração/sanidade) |
| `app/ARCHITECTURE.md` (seção "Swarm v4") | riscos novos por momento (RF16), fusão por gancho (RF17), `dur`/`score` (RF18/RF19), métricas de calibração (RF20/RF21) |
| `docs/planejamento/06_swarm/CONTEXT.md` | os mesmos pontos, em linguagem de uso; `nota_v2` no prompt |
| `docs/planejamento/00_contexto/architecture.indice.md` | regenerar (`indice_check.py`) se as linhas da seção mudarem |

**Estado em 2026-12-10 (F9):** FEITO: `AGENTS.md` §2 e `CLAUDE.md` (Q1/Q9, pelo usuário), skill `clippia`, `app/ARCHITECTURE.md` ("IA - passo 1" com NVIDIA direto, seção "Swarm v4" no lugar de passo 2 a seleção v3, trava de B-roll com cadência 5 s, `broll_pendente`/`broll_plano_invalido`, `swarm post`), `architecture.indice.md` (regenerado, `indice_check.py` exit 0), `06_swarm/CONTEXT.md` (reescrito), `docs/planejamento/AGENTS.md` (roteador), `00_contexto/`, `04_edicao/` e `05_interludios/CONTEXT.md` (sem "10 fases"), `docs/prds/_template/README.md` (exceção `documentos/moments.md`, provedor NVIDIA), `swarm-candidatos-v3/PRD.md` (status "superado em parte"), `app/prompts/README.md` (reescrito), docstring de `broll_slots.py` (já apontava para `swarm make`/`broll_plan.py` desde a F6), `prds.resumo.md`. PENDENTE (fora do repo, só com OK do usuário): memória `feedback-o-que-funcionou-edicao.md` e `project-recipes-and-naming.md`.

## 13. F11 — correções da auditoria `ryan-serhant` (2026-12-12)

Quatro unidades de trabalho, implementadas **em sequência** (uma por vez, sem paralelismo: o provedor devolve 429 com chamadas concorrentes). Cada unidade é autonoma, com teste próprio, e **não toca** a campanha `ryan-serhant` (só o repositório do Clippia).

| # | Unidade | Entrega | Requisitos | Arquivos |
|---|---|---|---|---|
| F11.1 | **Risco de transcrição por momento** | Módulo determinístico novo + integração no `pool` | RF16 | `app/factories/agents/swarm/agentes/transcricao.py` (novo), `agentes/common.py` (`RISK_CODES`), `agentes/pool.py` (`objective_risks`), `app/tests/test_swarm_transcricao.py` (novo) |
| F11.2 | **Gancho repetido anotado, `dur` sempre presente, `score` independente** | `gancho_duplicado` nos dois lados (sem fusão); `moments.json` com `dur` e `score` reais | RF17, RF18, RF19 | `agentes/pool.py`, `agentes/moments_md.py`, `core/contracts.py`, `app/tests/test_swarm_pool_dedupe.py` (novo) |
| F11.3 | **Calibração mensurável da nota** | Distribuição da nota em `swarm metrics` + comparação com rótulos + prompt `nota_v2` | RF20, RF21, RF22 | `agentes/metrics.py`, `app/prompts/nota_v2.md` (novo), `app/tests/test_swarm_metrics_nota.py` (novo) |
| F11.4 | **Gate de qualidade do topo-10 (mede e avisa)** + docs | Check determinístico do top-10, AVISO no `moments.md`, `metrics.json`, docs atualizadas | G11, G12, D14-D17 | `agentes/topo.py` (novo), `agentes/moments_md.py`, `agentes/metrics.py`, `docs/prds/swarm-simplificacao/gates.md`, `app/ARCHITECTURE.md`, `docs/planejamento/06_swarm/CONTEXT.md` |

**Regras que valem para as quatro (D14):**

1. **Nada veta, nada remove, nada reordena.** As unidades só acrescentam risco (`source: "codigo"`), métrica, AVISO e documento.
2. **Risco novo = código novo em `RISK_CODES`** (`common.py`), com o nome em snake_case e sem acento: `fala_perdida`, `legenda_corrompida`, `credito_bumper`, `gancho_fora_da_janela`, `gancho_duplicado`.
3. **Determinístico primeiro**: toda regra nova é código puro (sem LLM). A IA continua só dando a nota.
4. **Teste próprio por unidade** (`app/tests/test_swarm_*.py`), sem rede; a suíte completa continua passando.
5. **Sem tocar em `bruto/`, `.clippia/` ou `documentos/` de campanha nenhuma.** Só o repositório.
6. **Fim de cada unidade**: rodar a suíte (`clippia test`), relatar o que mudou e o que ficou pendente.

**G11 — qualidade do top-10 (mede e avisa; nunca reprova).**
- Depois da fase `nota`, o código pega os **10 primeiros momentos do episódio** (ordem da nota) e roda neles 4 checks determinísticos: (a) o **gancho é trecho literal** das unidades tocadas; (b) **fala perdida ≤ 20%** da duração tocada; (c) **nenhum crédito/rodapé** na janela; (d) **duração tocada dentro da banda da campanha** (padrão 25–60 s; RF23 — a banda vira config, não constante de código).
- **Passa** se **≥ 8 dos 10** passaram os 4 checks. Não passa = **AVISO no cabeçalho do `documentos/moments.md`** (com os ids que falharam e em qual check) + bloco no `metrics.json`. **Nada é removido, nada é reordenado, o run não vira erro** (D3/D5/D17).
- Os checks reusam as mesmas funções de `agentes/transcricao.py` (fonte única: o check do gate e o risco por momento não podem divergir).
- A saúde da transcrição usada no check (b) vem de `core.transcript_health.load(c, episode)` — 0 requisição.

**G12 — métricas de calibração e sanidade.** `swarm metrics` tem de reportar: a **distribuição da nota** (RF20), a **calibração contra rótulos** quando existirem (RF21), o resultado do **G11**, e a contagem de momentos com `dur` e com `score` independente da nota (RF18/RF19). Critério de passa: as métricas aparecem no `metrics.json` e no `report_md`.

**Como medir se a F11 funcionou (G11 + G12):** rodar `clippia swarm metrics --campaign ryan-serhant` sobre o run `20261211-003747_swarm` (0 requisição) e ver (a) a distribuição da nota, (b) o top-10 do check de sanidade, (c) `dur` em 52/52 e `score` independente da nota. O run **não** é re-executado (custaria requisições e o usuário não pediu). *Nota: `swarm metrics` grava `metrics.json` dentro de `.clippia/runs/` — ou seja, escreve na campanha; até o usuário mandar, a leitura dos números é feita por script temporário só-leitura.*

**Medição real do G11 (F11.4, run `20261211-003747_swarm`, só leitura):** o gate **PASSA no limite exato — 8/10**. Gancho literal 10/10 · fala perdida 10/10 · sem crédito 10/10 · **duração 8/10** (falhas: `m842` 76,0 s e `m059` 93,7 s). São os dois clipes longos do top-10 — exatamente o que a banda por campanha (rev. 9) vai tratar quando o dado do canal entrar. O `run.json` do run real segue com `dur` em 20/52 e `score` = nota/10 (run anterior às correções).

## 14. F11.5 — banda de duração por campanha (2026-12-12)

Uma unidade, implementada **em sequência** depois da F11.4 (mesma regra: um subagente por vez). **Entrega o mecanismo, não o valor**: sem config, nada muda (RF26, D19).

| # | Unidade | Entrega | Requisitos | Arquivos |
|---|---|---|---|---|
| F11.5 | **Banda de duração por campanha** | `banda_dur(c)` como fonte única; `dur_pref` com pico no alvo; a banda vale em validação, heurística, prompt, G11 e `metrics` | RF23-RF26, D18-D20 | `app/core/contracts.py`, `app/core/campaign_cfg.py`, `app/core/prompt_store.py`, `app/factories/moments/heuristic.py`, `app/factories/moments/mining.py`, `app/factories/moments/cli.py`, `app/factories/agents/swarm/agentes/pool.py`, `app/factories/agents/swarm/agentes/topo.py`, `app/factories/agents/swarm/agentes/common.py`, `app/factories/agents/swarm/runner.py`, `app/factories/agents/swarm/cli.py`, `app/tests/test_swarm_dur_band.py` (novo), `app/ARCHITECTURE.md`, `docs/planejamento/06_swarm/CONTEXT.md` |

**Regras que valem para a F11.5 (D18-D20):**

1. **Fonte única:** ninguém hardcodeia 25/60 fora de `core/contracts.py` (fallback) e `core/campaign_cfg.py` (leitura da config).
2. **Default = comportamento de hoje:** banda 25–60 s, `alvo = 60` (monótono), `dur_bonus` 1,5 igual, prompts com os mesmos números, G11 com a mesma faixa.
3. **A banda vale em todo o funil** (RF25): validação, heurística, lacunas, `moments find`, prompt, G11 e `metrics` — o G11 mostra a faixa usada.
4. **Prompt continua genérico:** número por placeholder (`{DUR_MIN}`, `{DUR_MAX}`), sem hardcode no `.md`; a regra `dur_rule` continua sendo um parágrafo único.
5. **Cache do LLM não é envenenado:** a chave já inclui o *system renderizado* (`llm_client.py:289`) — campanha com banda diferente ≠ campanha com a banda padrão.
6. **Fingerprint:** a banda entra no fingerprint das fases (`runner.py`), para que mudar a config invalide o cache das fases (R16).
7. **Sem tocar em campanha nenhuma:** nenhuma `campanha.json` é lida para escrita nem alterada; o valor é do usuário (D20). O usuário autorizou a escrita das chaves na campanha escolhida, **quando** escolher.
8. **Fim da unidade:** `clippia test` com as mesmas 8 falhas pré-existentes, nenhuma a mais; relatar o que mudou e o que ficou pendente.

**Como medir se a F11.5 funcionou:** (a) campanha **sem** config → `banda_dur` devolve (25, 60, 60), `dur_pref` dá os mesmos valores de antes e o prompt sai idêntico; (b) campanha **com** config sintética (25–37, alvo 30) → o check (d) do G11 usa 25–37, a heurística prefere ~30 s e o prompt da nota diz 25–37; (c) `clippia swarm metrics --campaign ryan-serhant` mostra a banda usada (0 requisição) — *a campanha real não tem config: a banda continua 25–60 s.*

## 15. F11.6 — auditoria de bugs da série F11 (2026-12-12)

Um subagente caçou bugs no diff da F11 (F11.1–F11.5) **sem alterar nada**. Resultado: **nenhum CRÍTICO**, 1 ALTO, 4 MÉDIOS, 6 BAIXOS. O run vivo `20261212-093804_swarm` está **consistente** com o PRD (recalculado do zero pelo auditor: 6/10 no G11, mesmas 4 falhas).

| # | Sev. | Achado | Correção decidida |
|---|---|---|---|
| A1 | ALTO | **O check (b) do G11 ("fala perdida ≤ 20 %") passa sem medir** quando a saúde da transcrição não está disponível (campanha sem `transcricao/audio/<ep>.wav`, ou `except Exception → health=None` em `pool.py:527`). O gate reporta "10/10 passou" sem ter medido nada, e **sem aviso** — é o check que existe para pegar o R12 | **Terceiro estado: "não medido"**. `transcricao._fala_perdida_detalhes` devolve `None` (não 0,0) quando a saúde não está disponível ou não tem lacunas classificadas; `topo._check_fala` marca o check como `None` (não aprovado, `n/a` no `por_check`); o `moments.md` ganha **AVISO** "fala perdida não medida" e o `metrics.json` ganha `g11.fala_perdida_medido: false`. **O gate passa a falhar (ou a avisar) quando não mediu** |
| M1 | MÉDIO | `metrics.banda_duracao(run)` deriva a campanha por `run.parents[2]`, assumindo `<campanha>/.clippia/runs/<id>`: no layout legado (`<campanha>/runs/`) ele acha a campanha errada e o `metrics.json` se contradiz (`banda` de um lado, `g11.banda` de outro) | Derivar a campanha do próprio `Campaign` (`Campaign.runs`/`runner.find_run`) ou aceitar os dois layouts; melhor: `compute(run, c, ...)` com `campaign_cfg.banda_dur(c)` (fonte única, RF23) |
| M2 | MÉDIO | `nota_rotulos.top10_ia` reordena por `(-nota, id)`, **ignorando** o desempate da fase `nota` (retenção + calor). No run real com 39 empates, o "acordo do top-10" (RF21) é medido contra uma lista que o swarm não produziu — e o comentário no código afirma o contrário | Usar a **ordem da fase** (`nota.phase.json` já vem ordenada por `nota.ordenar`) ou replicar o desempate. O instrumento de calibração tem que medir a lista real |
| M3 | MÉDIO | `diversity.dur_bands` usa faixas **globais fixas** (25–35 / 35–50 / 50–60) enquanto a mesma métrica publica a banda da campanha → com banda 25–37, D perde 0,13 de peso em clipes **corretos** | Derivar as faixas da banda da campanha (ou rotular o bloco como "faixas globais (referência)" e **não somá-lo em D** quando a campanha tem banda) |
| M4 | MÉDIO | `moments llm-prepare` → `llm-ingest`: `llm.py:25` é o **único** `prompt_store.load(...).render(` **sem `c=`**, e `moments_v1.md` traz "25 a 45 s" hardcoded (o `README.md` dos prompts proíbe hardcode de duração). Com banda 25–37, o modelo é chamado a produzir 38–45 s e o ingest **descarta** | `moments_v2.md` (o v1 é congelado por sha1) com `{DUR_MIN}`/`{DUR_MAX}`; `llm.render_prompt(t_min, c)` renderiza com a campanha; `cmd_llm_prepare` passa a campanha. Caminho manual (não é o swarm), mas é o único `.render()` sem campanha |
| B1 | BAIXO | RF17 diz "gancho normalizado **igual** ou …" mas o piso de 3 tokens é aplicado **antes** da igualdade: ganchos idênticos de 1–2 tokens não viram risco (decisão intencional, com teste) | **Corrigir o texto da RF17** (o piso vale para os dois ramos) — desvio de spec, não bug |
| B2 | BAIXO | O fallback de `fala_perdida` (quando a saúde não traz `gaps` classificados) só conta lacunas do `gate.janelas`, que tem piso de **14 s**: no run real, `m318` tem 17,4 s (52,2 %) pela via `gaps` e **0,1 %** pela via `gate.janelas` | Preferir `health["gaps"]` (todos os tipos de lacuna acima do limite) antes do fallback |
| B3 | BAIXO | G11 **nunca** "PASSA" com menos de 10 momentos (avaliados < 10 ⇒ `passa: false`) e o AVISO não distingue "não havia 10 para avaliar" de "o topo é ruim" | O AVISO passa a dizer qual dos dois é |
| B4 | BAIXO | `fit` sobrescreve **silenciosamente** os alvos de duração do usuário (`params["fit"]`: `target_max`/`target_min`/`stretch_to`) pelos derivados da banda | A banda **manda** (é o limite duro), mas o valor do usuário fora da banda é **limitado (clamp)**, não descartado em silêncio; dentro da banda, o usuário manda |
| B5 | BAIXO | Com `dur_alvo == dur_min`, o alvo é inalcançável (`target_min = lo + 1,0` estica para 1 s acima do pico) | Sem folga quando `alvo - lo < 1` |
| B6 | BAIXO | `gates.md:147` ainda descreve o check (d) como "25 e 60 s" (não a banda); `dur_rule_v2.md` usa "30 s … 58 s" como exemplo numérico | `gates.md` corrigido (documento do PRD); o prompt fica **adiado**: mexer no `dur_rule` muda o sha1 e **invalida o cache de 13 chamadas** do `episode_map` — só vale quando o usuário configurar uma banda com alvo (aí entra `DUR_ALVO` como placeholder global) |

**Regras da F11.6:** nenhuma mudança de comportamento no caminho padrão (RF26 continua valendo); nenhuma escrita em campanha; a suíte fica nas **8 falhas pré-existentes**; cada achado corrigido ganha teste.

---

## Não verificado

- **O prompt e o código discordam sobre a duração (adiado, decisão do usuário pendente):** `app/prompts/dur_rule_v2.md` diz que, dentro da janela, "o tamanho é NEUTRO: um arco completo de 30 s vale tanto quanto um de 58 s" e manda **não** esticar para perto de `{DUR_MAX}`; mas o código (`contracts.dur_pref` com alvo = topo da banda + `heuristic.dur_bonus` 1,5) **premia** a proximidade do alvo — no default (alvo = 60 s) o código é **monótono** e paga mais no 58 s do que no 30 s. Com banda configurada e alvo no meio (ex.: 25–37/alvo 30), o texto do prompt fica **factualmente errado** (fala de 58 s, que está fora da banda). Corrigir exigiria um placeholder global novo (`DUR_ALVO`) e reescrever o `dur_rule` → **muda o sha1 e invalida o cache das fases** (13 chamadas do `episode_map` na `ryan-serhant`). **Fica para o usuário decidir** (Q12) — até lá, o texto do prompt é o da rev. 2 e o código manda.
- **A F11.5 foi implementada** (rev. 2): RF23-RF26 e D18-D20 viraram código (`banda_dur`, `dur_pref` com alvo, banda em validação/heurística/mineração/prompt/fit/pregate/G11/`metrics`/fingerprint). O defeito **P23** sai da lista **de código** — mas **não sai da lista de resultado**: nenhuma campanha tem banda configurada, então o comportamento real do Clippia continua 25–60 s e o **efeito no canal não foi medido** (é dado do usuário, de fora).
- **Nenhuma campanha tem banda configurada**: o mecanismo entra, mas o **valor** (25–37 s, alvo 30 s) só existe quando o usuário escrever as chaves na campanha escolhida (D20). O efeito no canal **não** foi medido pelo Clippia — é dado do usuário, de fora.
- **F11.1-F11.4 implementadas** (rev. 8) e com suíte verde (8 falhas pré-existentes, nenhuma nova), mas **o run real `20261211-003747_swarm` continua com o artefato antigo**: `dur` em 20/52, `score` = nota/10 e sem `metrics.json` (não foi regerado: escreveria na campanha). O G11 medido = 8/10 (passa no limite).
- **A auditoria cobre 26 dos 52 momentos** (fatias A1 e A4 julgadas; A2 cancelada e A3 derrubada por HTTP 429). Os números determinísticos (gancho dentro da janela, duração tocada, `dur` ausente) cobrem 52/52, mas o julgamento de qualidade por juiz não.
- **Nenhum clipe do swarm foi assistido**: emenda sonora, legenda queimada e marca d'água do C01 (`m761`) continuam sem verificação humana.
- Parede real do pós-portão depois do plano de eficiência (o creator cai, P7): números [E].
- Qualidade das fichas com raciocínio desligado e distribuição da `nota_viral`: medidas no replay e na F10.
- Se o validador de conflitos de efeitos aplica `max_per_min`/`min_gap_s` do `broll.fullscreen` ao render de `simple-plus` (R6).
- Se `simple-plus` passa no pré-voo com um momento do swarm e B-roll completo (nada foi renderizado).
- Tempo real do usuário para preencher ~8 B-rolls por clipe (R4).
- Runs 033206/034338 com o mesmo `graph_sha1` e 0 vs 9 brutos (o código mudou entre eles).
- Circuit breaker persistido entre sessões (só lido); shannon-briggs hoje (logs de 12-06).

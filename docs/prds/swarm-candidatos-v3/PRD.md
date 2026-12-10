# PRD — Swarm de candidatos v3: de "triagem conservadora" a fábrica de clipes entregáveis

**Status:** superado em parte por `swarm-simplificacao` (2026-12-10: o swarm só dá nota, sem árbitro/portão; pool por código + lacunas). Proposta original do revisor (Opus, adversarial, somente leitura — nenhum código de produção alterado, 0 requisição LLM, 0 render).
**Data:** 2026-12-07 · **Campanha de evidência:** Double Coverage × David Benavidez (episódio `benavidez`, 24,7 min).
**Documentos irmãos:** [EVIDENCIAS.md](EVIDENCIAS.md) (números, comandos, amostras; as referências `E#` abaixo apontam para lá) · [PLANO-IMPLEMENTACAO.md](PLANO-IMPLEMENTACAO.md) (tarefas T#, arquivos, aceite).
**Legenda:** **[F]** fato medido/lido · **[E]** estimativa (premissa dita) · **[H]** hipótese (como testar dito).

---

## 1. Resumo executivo e decisão recomendada

**A queixa "só 16 candidatos" é um sintoma e está parcialmente mal formulada.**
- **16 é o número da aprovação humana** (`critic.approved.json`), não a saída do gerador, que entregou **18** [F, E0]. O episódio tem 24,7 min; o teto físico de janelas de 25–60 s não sobrepostas é ≈ **28** [F, E4]. 18 = 64 % do teto. Aumentar `--top` sozinho levaria a ~25 candidatos do **mesmo funil** que hoje converte 18 → **0 entregáveis**.
- **O resultado real é 0 clipes entregáveis** (1 MP4, C10, com 5 avisos de pré-voo, buraco visual de 10,77 s, rosto/marca coberto, sem pacote de postagem) [F, E7].

**Funil real (run B):** 30 votos → 14 válidos (46,7 %) → 18 clusters (7 só-heurística, sem LLM) → 2 aprovados / 16 "ajustar" → 13 pacotes → 3 rascunhos (**teto do parâmetro `drafts: 3`**) → 11/13 bloqueados no `rules_reviewer` → 1 render → 0 aprovados.

**Três causas-raiz (detalhe em §4):**
1. **Entrada incompleta e cega à própria incompletude.** 191 s (13 %) de fala com energia normal **não foram transcritos** (RMS −22…−25 dBFS = fala), concentrados nos minutos 5–9; os 4 capítulos que só existem ali (incluindo o "Canelo $50 Million", o gancho do título "RIPS Canelo") **recebem 0 candidatos**. Nenhum gate detecta isso [F, E5].
2. **Gerador de uma passada, com teto embutido no prompt e votantes não independentes.** "Monte os 10 melhores" ×3 votantes da **mesma família** (NVIDIA Nemotron) com 85–95 % da saída em raciocínio oculto: 370–516 s por voto, 30 % de aproveitamento em 2 dos 3 votantes, sem cota por capítulo, sem métrica de recall [F, E2/E4/E6].
3. **Gates que desfazem a decisão de produto e deixam o funil morrer no fim.** A política "anotação, nunca veto" é respeitada no critic e **revertida** em `rules_reviewer.py:20/123` (todo risco do critic vira ERRO ⇒ 11/13 bloqueios, 100 % de código); o crítico rotula "ajustar" por viés de prompt (11 % de aprovação mede o prompt); o creator para em 3 rascunhos por parâmetro; riscos são calculados **antes** do fit e reaproveitados velhos [F, E7].
   Soma-se **observabilidade quebrada**: runs reaproveitados por 12 h, `req 0 / 0,9 s` mascarando 3 chamadas reais, deriva de replay sem baseline (mesmos 30 votos → 17 ou 18 clusters conforme o código) [F, E1/E2/E8].

**Decisão recomendada — Opção B (evolução de sistema, em 6 fases, medida primeiro):**
- **A (descartada): só subir `--top`/votantes.** Mais ruído no mesmo funil; ignora a entrada amputada; piora a latência (já 44 min de parede).
- **B (recomendada):** (0) harness de replay + métricas + correção dos 3 fixes; (1) integridade da transcrição + capítulos do YouTube como estrutura; (2) pool de candidatos por **janela de capítulo** com cota, semente determinística, fusão com variantes e diversidade; (3) crítico em lotes paralelos com rubrica binária e reparo em código; (4) creator por candidato e `rules_reviewer` consultivo sem herdar anotação como ERRO; (5) controle de raciocínio/orçamento/timeout; (6) gold + teste cego sobre o MP4.
- **C (descartada): reescrever tudo.** Sem baseline não há como provar ganho; o `pregate`, `fit`, `hook`, `retention`, o cache e o pré-voo funcionam e são ativos valiosos.

**Metas (§6):** ≥ 10 candidatos distintos por 10 min (≥ 25 neste episódio), ≥ 85 % dos capítulos com fala cobertos (hoje 55 %), recall@gold ≥ 0,80, ≥ 6 clipes **entregáveis** por episódio, ≤ 20 min de parede e ≤ 90 requisições por episódio de 25 min (hoje ≈ 44 min de parede e ≈ 15–21 requisições por passada completa: episode_map 2 + finder 5 + critic 4–6 + creator 2 + rules 2 — o recurso escasso é a parede, não a cota).

---

## 2. Arquitetura atual (mapa, fluxo, contratos, cache, idempotência, métricas)

### 2.1 Mapa de arquivos [F]

```
app/factories/agents/swarm/
  swarm.json              grafo swarm/1 + params (voters 3, per_voter_top 12, top_candidates 28, critic_batch 10, drafts 3, fit{...}, retention{...})
  runner.py   (335 l.)    run_graph/find_run/fingerprint/soft_gate/approval; escreve <fase>.json (swarm_phase/1)
  cli.py      (692 l.)    swarm run|status|approve|visual|benchmark|visual-plan|interludes|make|post|doctor
  make.py     (508 l.)    swarm make: fit->creator->visual_planner->render --preflight-only->render->clip-score
  postpack.py, benchmark.py
  agentes/
    episode_map.py (234)  1 chamada; capítulos (12), pessoas, fichas (stories, 18)         prompt episode_map_v3
    moment_finder.py (255) 3 votantes em paralelo -> prepare(hook por ID + fit) -> ingest -> pregate -> cluster -> retenção -> rank_eff    prompt moment_finder_v3
    hook.py, fit.py (286), retention.py, pregate.py (369), evidence.py, speakers.py, fewshot.py
    critic.py (251)       rodada 1 (crítico, lotes de 10) + rodada 2 (árbitro) SEQUENCIAIS; regra dura (aggravate/merge_risks)   prompts critic_v3/arbiter_v3
    assemble.py           moments.json (moments/1) com os aprovados
    fit.py (fase)         ajuste de duração + adjust_struct do árbitro
    compliance_check.py (340)  riscos de código sobre o momento pós-fit
    creator.py (749)      1 chamada para TODOS os candidatos; pacotes; rascunho clip-ai-draft.json + pré-voo; teto drafts=3   prompt creator_v3
    rules_reviewer.py (128) 1 chamada + merge com achados de código                                  prompt rules_reviewer_v1
    visual_check.py, visual_planner.py, interlude_designer.py   (opcionais / fora do escopo deste PRD)
app/core/  llm_client.py (433) llm_cache.py llm_budget.py llm_setup.py prompt_store.py contracts.py paths.py sources.py
app/factories/moments/  llm.py (build_input/ingest) heuristic.py features.py signals.py
app/factories/agents/models/  router.py routing.json (capacidades, modelos, max_tokens, temperature)
app/prompts/            moment_finder_v1..v3, critic_v1..v3, arbiter_v1..v3, creator_v1..v3, rules_reviewer_v1, episode_map_v1..v3, dur_rule_v1/v2, ...
```

### 2.2 Fluxo de fases (grafo `swarm.json`) [F]

```
episode_map ─► moment_finder ─► critic [GATE humano] ─► moments (assemble)
                    │               └─(soft_gate, roda provisório)─► fit ─► compliance_check ─► creator ─► rules_reviewer ─► (visual_check, interludes: opcionais)
                    └ heuristic/1 como 4º votante (0 req), pregate (código)
swarm make: fit → creator → [visual_planner] → render --preflight-only → render → clip-score → [visual_check]
```
Capacidade → modelos: `routing.json`; `moments_discover` (ensemble 3, `diverse_vendors: true`), `swarm_arbiter` (ultra-550b), `creator` (ultra-550b), `rules_review`, ... Provedor padrão do cliente: **NVIDIA direto** (`llm_setup.make_client(provider="nvidia")`).

### 2.3 Contratos JSON [F]
`swarm_phase/1` (toda fase: `input_sha1`, `data_sha1`, `models`, `calls[]` com `cache`, `requests`, `wall_s`, `prompt_sha1`, `gate`, `data`), `episode_map/3` (`chapters`, `people`, `brands`, `candidates`, `stories[]`), `finder/2` (`voters`, `n_voters_ok`, `n_raw`, `metrics`, `heuristic`, `pregate`, `clusters[]` com `moment` = `moments/1`), `critic/3` (`candidates[]` com `verdict`, `risks`, `adjust_struct`, `code_risks`, `critic_verdict`, `verdict_do_arbitro`, `regra_dura`), `assemble/1`, `fit/1`, `compliance_check/1`, `creator/1` (`packages[]`, `drafts[]`, `descartes`), `rules_review/1`, `swarm_make/1` (`resultado.json`), `moments/1` (parts hook/setup/tension/payoff).

### 2.4 Cache e idempotência [F]
1. **L1 — resposta LLM:** `<campanha>/.clippia/cache/llm/<sha1>.json`; chave = `sha1(modelo + prompt_id + prompt_sha1 + entrada normalizada + params)` (`llm_cache.key`). Hit = 0 requisição; a entrada **não** guarda latência/origem (só `usage`).
2. **L2 — fase:** `input_sha1 = sha1(fase, agente, VERSION, sha1 dos prompts, globais de prompt, params, units, data_sha1 das entradas, aprovações)` (`runner.fingerprint`). Igual ⇒ fase pulada. **Não** inclui o código dos helpers (`hook/fit/pregate/retention`) nem o episódio.
3. **L3 — run:** pasta `runs/<data>_swarm`; `find_run` sem `--run` devolve o último por nome.
4. Portão do critic preso ao `data_sha1` (`approval`); `creator_ids.json` fixa C## por hash do momento.

### 2.5 Onde cada métrica nasce [F]
| Métrica | Origem | Gap |
|---|---|---|
| votos recebidos/válidos, descartes, `dur_candidatos`, `n_entre_50_60` | `moment_finder.py` → `finder/2.metrics` | sem cobertura/diversidade/recall |
| `retention` (pace, pauses, fillers, hook_density, hook_size, payoff) | `retention.py` | faixas "são hipótese" (ARCHITECTURE) |
| pregate limpo/consertado/anotado | `pregate.py` | — |
| `regra_dura` (risco de código, rebaixados) | `critic.py` | não mede taxa de reparo |
| `descartes` do creator, `drafts` | `creator.py` | `drafts` é teto, não resultado |
| `n_codigo/n_ia`, `bloqueia_render` | `rules_reviewer.py` | `bloqueia_render` sem leitor |
| `requests`, `wall_s` | `runner.py:303-310` | só última execução; cache não distinguido |
| score do clipe | `clip-score` | não ligado ao funil |

---

## 3. Evidência reproduzível (resumo; tudo em EVIDENCIAS.md)

| # | Achado | Seção |
|---|---|---|
| 1 | Pedido × JSONs: 14 válidos (não 18), 17/18 clusters (não 19); "16" = aprovação humana | E0 |
| 2 | 191 s de fala não transcrita; 4 capítulos (297–570 s) sem candidato | E5 |
| 3 | Teto do prompt = 30 propostas; teto físico ≈ 28 janelas; heurístico top-25 cobre 17/20 capítulos em 1,4 s, 0 req | E4 |
| 4 | Mesmos 30 votos ⇒ 15 válidos reproduzíveis offline; 2 de 3 votantes só 3/10 | E2.1 |
| 5 | 85–95 % da saída é raciocínio oculto; 370–516 s por voto; critic/arbiter sequenciais | E6 |
| 6 | 7/18 candidatos só-heurística, sem título/overlay/partes de LLM | E2 |
| 7 | 11 % de aprovação = viés de prompt; 11/13 bloqueios = `rules_reviewer.py:20` | E7 |
| 8 | Run reaproveitado 12 h; `req 0 / 0,9 s` mascara custo real; deriva de replay | E1/E8 |
| 9 | Fix (c) introduz `fases_obrigatorias` falso; fix (b) incompleto; 0 testes | E9 |
| 10 | Recall de prata 17/25 (68 %); ouro n=2 coberto 2/2 (sem poder estatístico) | E10 |

Comandos: E11.

---

## 4. Diagnóstico de causa raiz (adversarial)

Tentei derrubar a hipótese do pedido ("16 é pouco"). Resultado: **o problema não é a cardinalidade do gerador**; é entrada, independência dos votantes, gates e observabilidade.

### (a) Geração / recall de candidatos
- **a1 [F] Entrada amputada.** 10 lacunas ≥ 6 s = 191 s com RMS de fala; 2 unidades alucinadas; `vad_filter=True`, `beam_size=1`, blocos de 300 s (`transcribe.py:122-136`). Causa provável [H]: VAD agressivo + `condition_on_previous_text` (loop). Teste: re-transcrever 291–557 s sem VAD (T1.2). Impacto: 4/20 capítulos (20 %) invisíveis para **todo** o pipeline, inclusive o do título.
- **a2 [F] Teto no prompt.** `moment_finder_v3.md`: "10 melhores" ×3 = 30 propostas; `per_voter_top 12`. Tamanho do episódio não entra. Não é bug de código; é desenho.
- **a3 [F] `t_min`, `top_candidates`, `critic_batch` não são o gargalo:** `t_min = 0.0` (episódio inteiro), `top_candidates 28` > 18 candidatos, faixas excluídas = 4 trechos (≈ 80 s, anúncios legítimos). **Refutadas** as hipóteses `t_min`/chunking/filtro de faixas. **Filtro de duração:** 6 descartes por duração no run B (3 por votante fraco): relevante, mas o `fit` já resgata parte (7 `fit_ajustado/dentro`); 5 votos não resgatados são cold open sem `drop` (formato do votante fraco), não limite de 25–60 s.
- **a4 [F] Só-heurística = 39 % dos candidatos** chegam ao crítico sem `parts/title/overlay` de LLM; o creator tem de inventar tudo.

### (b) Ranking / votação / clustering
- **b1 [F]** Os 3 votantes são da mesma família (super-vl, ultra-550b, lightning) apesar de `diverse_vendors: true`; "votes = nº de modelos" mede concordância de um mesmo viés, não evidência independente [H: testar com votante de outra família].
- **b2 [F]** Rendimento por votante: 9/10, 3/10, 3/10 (E2.1). O 2º e 3º votante gastam 590 s de parede (run A) e rendem 2–4 válidos cada, com ≤ 7 sobreposições ≥ 50 % entre pares. O ganho marginal de **candidatos novos** por votante extra é ~3, o de **independência** é duvidoso.
- **b3 [F]** `rank_eff = votos + bônus de duração + 0,4·heat`: `heat` é `null` neste episódio (heatmap vazio) e `dur_weight = 0`; logo o ranking = nº de votos (0–3) + desempate por retenção. Para 7 clusters com `votes = 0` o rank é só retenção/heurística.
- **b4 [F]** Cluster com sobreposição ≥ 50 % **funde** variantes (mantém 1). Perde alternativas de corte da mesma história (cold open diferente), que são exatamente o material de reparo.

### (c) Fits e janelas
- **c1 [F]** `fit_falhou` ×6 (ultra 3, lightning 3) e `fit_ajustado` ×4: o fit resgata apenas o que já tem partes válidas.
- **c2 [F]** Riscos do crítico são calculados **antes** do fit (`critic.py:161`) e reutilizados pelo `rules_reviewer` (k001 27→37 s, k008 26→54 s, k003 32→26 s mudaram de corte). **Risco "fantasma".**
- **c3 [H]** Pareto: nas 8 janelas de prata perdidas, 4 estão na região amputada (a1) e 4 são janelas em 717–747, 1074–1151 e 1418–1455 s (Fury–Joshua/Jake Paul/GGG) que o heurístico acha e o LLM não escolheu. Testar com o pool v3.

### (d) Geração de pacotes / roteiro
- **d1 [F]** 1 chamada para 16 candidatos (29,5 k tokens de saída, 768 s, 2 requisições por escalonamento de `max_tokens`).
- **d2 [F]** 56 itens descartados (cards 13, interlúdios 15, keywords 18...) por validação — o validador de código é correto, mas o modelo erra tanto porque é pedido muito de uma vez (≈ 3,5 itens descartados por candidato).
- **d3 [F]** `drafts: 3`: o laço **para** em 3; "3 rascunhos OK" é um parâmetro, não uma taxa. A taxa real dos tentados é 3/11 = 27 % (ERRO de pré-voo: `pronome_sem_referente` 6, `referente_ambiguo` 2…).

### (e) Validadores e gates
- **e1 [F] Reversão de política:** `rules_reviewer.py:20` ⇒ todo risco `source=="codigo"` do critic vira `"nivel": "ERRO"`; `:123` bloqueia. Contraria `critic.py:2-3` e a decisão do usuário (ARCHITECTURE "seleção v3"). k016 e k017 foram bloqueados **só** por anotações.
- **e2 [F]** Redundância: mesmo `pronome_sem_referente` até 3× (critic, pré-voo do rascunho, `compliance_check`) em 7 candidatos; só IA×código é deduplicado.
- **e3 [F]** Crítico: viés de prompt ("ENCONTRAR PROBLEMAS… não elogiar"; "ajustar = bom corte COM anotações"). 18/18 concordância crítico↔árbitro ⇒ o árbitro não adiciona sinal.
- **e4 [F]** Duas causas legítimas de ERRO existem de verdade: `referente_ambiguo`/`pronome_sem_referente` quebram compreensão de espectador frio (queixa histórica do usuário: "a crítica costuma ser de compreensão"). **O PRD não afrouxa isso**; muda **quando** e **como** é tratado: reparo em código antes de bloquear (§8.8).

### (f) Orquestração / cache / retomada
- **f1 [F]** `--new` no-op (corrigido, mas gera run vazio que vira o "último"); runs sobrescritos por ~12 h; custo real invisível; fingerprint sem código de helpers e sem episódio; `creator_ids` acumula; C## realocado a cada run novo.
- **f2 [F]** Sem `--fresh`; usuário move pastas de cache à mão.
- **f3 [F]** Resultado "sucesso" sem produzir: `moment_finder` do run B `req 0, 0,9 s, 18 clusters` — verdadeiro, mas oculta que o custo foi 517 s em outro run.

### (g) Custo / latência
- **g1 [F]** Parede sequencial ≈ 2 616 s (43,6 min) sem render; raciocínio oculto 85–95 % da saída; critic/arbiter sequenciais; timeout 300 s para tudo; `max_tokens` inicial baixo ⇒ requisição vazia + escalonamento (até 3×) em creator/critic/rules.
- **g2 [F]** Custo em requisições é baixo (8 na última execução com LLM); **o recurso escasso é tempo de parede e atenção do usuário**, não cota. Isso inverte a prioridade: paralelizar e reduzir raciocínio vale mais que economizar requisições.

---

## 5. Definição precisa dos termos

| Termo | Definição (única, para código e docs) | Onde vive |
|---|---|---|
| **Unidade** | Frase com id `uNNNN`, início/fim em s, índices de palavras `w0/w1`; 399 no Benavidez; mediana 2,2 s | `units` (estágio), `UnitIndex` |
| **Capítulo** | Trecho contínuo com título: YouTube (`chapters`, 20) → senão `episode_map.chapters` (12) → senão janelas fixas | `core/chapters.py` (novo, T1.3) |
| **Janela** | Capítulo (ou subdivisão ≤ 180 s) ± 15 s de sobreposição; unidade de pergunta ao LLM v3 | `candidate_pool` |
| **Semente** | Janela de 25–60 s produzida por código (heurístico+sinais), sem LLM | `seed/1` |
| **Proposta** | Resposta crua de um votante/janela (pode ser inválida) | cache LLM |
| **Candidato do finder** | Proposta **válida** após `prepare` (hook por ID + fit) e `ingest` + pregate; tem `moment` (moments/1) com partes | `finder/2.clusters[]`, `pool/1.candidates[]` |
| **Cluster / história** | Conjunto de candidatos do finder cuja sobreposição de unidades tocadas ≥ 0,5; **v3 mantém todas as variantes**; um representante é promovido | `pool/1.stories[]` |
| **Candidato do critic** | História promovida + veredito (`ok\|reparar\|rejeitar`), defeitos com código, `adjust_struct` | `critic/4.candidates[]` |
| **Momento** | Objeto `moments/1`: intervalo ou montagem com `parts`; unidade de entrada de `clip --moment` | `moments.json` |
| **Pacote** | Títulos, descrição, tags, cards, interlúdios, hook_text do creator para um candidato | `creator.packages[]` |
| **Rascunho** | `clip-ai-draft.json` gravado em `cortes/C##/_fontes/` que **passou** pré-voo sem ERRO (nada renderizado) | `creator.drafts[]` |
| **Clipe renderizado** | MP4 em `cortes/C##/<receita>.mp4` | `swarm make --render` |
| **Clipe entregável** | Renderizado **e** pré-voo 0 ERRO **e** `clip-score` dentro da meta (buraco visual ≤ 4,5 s, −14 LUFS ±1, wpm na faixa) **e** visão sem `cobre_rosto_ou_marca` **e** pacote de postagem gerado **e** aprovação explícita do usuário no teste cego | `swarm_make/1` + decisão humana |

Ambiguidades eliminadas: "16 candidatos" passa a significar **candidatos do critic** (18) e "aprovados pelo usuário" (16) são campos diferentes (`approved_ids`); "momentos 16" no `assemble` = aprovados, não gerados; "rascunhos OK" passa a ser `drafts_ok / drafts_tentados` (sem teto silencioso).

---

## 6. Metas e métricas

Episódio de referência: 24,7 min, 1 220 s de fala, 20 capítulos, 399 unidades. Todas as métricas saem de `swarm metrics` (T0.3) e são gravadas em `runs/<run>/metrics.json` (`swarm_metrics/1`).

### 6.1 Leading (medidas a 0 requisição / no replay)
| Métrica | Fórmula | Hoje | Meta v3 |
|---|---|---|---|
| Candidatos brutos distintos / 10 min de fala | histórias (cluster) com ≥ 1 candidato válido ÷ (fala_s / 600) | 18 / 2,03 = **8,9** | **≥ 12** (≥ 25 no episódio) |
| Candidatos brutos por capítulo | candidatos cujo início cai no capítulo | 0 em 9/20 | **≥ 1 em ≥ 85 %** dos capítulos com ≥ 25 s de fala (hoje 11/20 = 55 %; 11/16 = 69 % ignorando os 4 amputados) |
| Fala transcrita | 1 − (lacuna `fala_perdida` ÷ duração) | **87 %** (191 s) | **≥ 98 %** |
| % de votos válidos pós-rescue | válidos ÷ recebidos | 46,7 % | **≥ 70 %** |
| Candidatos só-heurística sem pacote LLM | clusters `votes=0` sem `title/overlay` ÷ total | 7/18 = 39 % | **0 %** (todo candidato completo ou marcado `sem_pacote_llm`) |
| Cobertura temporal | união dos candidatos ÷ fala útil | 51,6 % | **≥ 65 %** |
| Diversidade D (§6.3) | ver abaixo | n/d (calcular em T0.3) | **≥ 0,70** |
| Replay: determinismo | mesmo input ⇒ mesmos números | **falha** (17 vs 18 clusters) | **100 %** (golden) |
| Recall de prata | janelas heurísticas top-25 cobertas ≥ 50 % | 17/25 = 68 % | **≥ 90 %** |

### 6.2 Lagging (precisam de gold/juízo humano/render)
| Métrica | Hoje | Meta |
|---|---|---|
| Recall@gold (§7) | n/d (n=2 ouro: 2/2) | **≥ 0,80** com gold ≥ 40 janelas |
| Precisão@10 (candidatos "postaria" ÷ 10 melhores, gold) | n/d | **≥ 0,6** |
| Taxa `ok` do crítico **após reparo automático** | 2/18 = 11 % (e 16 "ajustar" sem reparo medido) | **≥ 40 %** |
| Taxa de rascunho OK (pré-voo 0 ERRO ÷ tentados, **sem teto**) | 3/11 = 27 % | **≥ 60 %** |
| Bloqueio no `rules_reviewer` | 11/13 = 85 % | **≤ 40 %**, 0 bloqueios sem ERRO de pré-voo |
| Taxa de render aprovado (entregável ÷ renderizado) | 0/1 | **≥ 60 %** |
| Clipes entregáveis por episódio de 25 min | **0** | **≥ 6** |
| Requisições (episode_map→rules) | ≈ 15–21 por passada completa (8 só no tramo critic→rules) | **≤ 90** (perfil `lean` ≤ 40); aceitar 4× mais requisições para cortar a parede, pois são paralelas e pequenas |
| Parede LLM (episode_map→rules), NVIDIA | ≈ 2 616 s | **≤ 20 min** (p50 por janela ≤ 45 s) |
| Custo por entregável | ∞ | **≤ 15 requisições / entregável** |

### 6.3 Índice de diversidade D (0–1)
`D = 0,4·H_cap + 0,2·min(1, pessoas/5) + 0,2·min(1, tipos_gancho/4) + 0,2·(faixas_dur/3)` onde `H_cap` = entropia normalizada dos candidatos por capítulo (0 = tudo num capítulo, 1 = uniforme), `pessoas` = nº de pessoas nomeadas distintas nos ganchos/overlays (via `episode_map.people`), `tipos_gancho` ∈ {número, confissão, conflito, pergunta, humor, reviravolta} (classificador do `retention.hook_*`/pré-voo `gancho_fraco`), `faixas_dur` = quantas de {25–35, 35–50, 50–60} têm ≥ 20 % dos candidatos. Hoje: 14/18 candidatos em 4 capítulos adjacentes — **[E]** D ≈ 0,5; **calcular na T0.3**.

---

## 7. Gold set (medir recall sem LLM pago)

**Princípio:** recall exige verdade humana; não há como medi-lo com LLM sem circularidade. Ordem de investimento: (1) o que existe hoje, (2) 30 min do usuário.

### 7.1 Já disponível (0 custo) — "ouro mínimo + prata"
- **Estrutura:** 20 capítulos (`yt_raw.json`) ⇒ recall por capítulo.
- **Positivos humanos:** C01 (169–204 s), C02 (115–164 s) [+ C10 como positivo do swarm mas reprovado em pré-voo].
- **Prata:** heurístico top-25 (1,4 s, 0 req) ⇒ recall de prata (hoje 17/25).
- **Limite honesto:** n = 2 não permite concluir; serve de *regressão* (nenhum deles pode sumir), não de meta.

### 7.2 Gold auditável de 40 janelas (~30 min do usuário) — `swarm gold`
`swarm gold build --campaign C --episode E` (0 requisição) monta `avaliacao/gold_form.md` com **40 janelas** de 25–60 s, texto das unidades + tempos + (opcional) quadro, sem dizer de onde vieram (cego):
- 20 do **pool unido** (candidatos de todos os métodos: heurístico, LLM de qualquer run) — evita viés de só avaliar o que o sistema já propôs;
- 10 **aleatórias** estratificadas por capítulo, dentro de fala útil (calibram falso-negativo);
- 10 dos **capítulos sem candidato** (risco de recall zero).
O usuário marca `postaria | talvez | nao` e, para `postaria`, opcionalmente o melhor gancho (id). Saída `avaliacao/gold.json` (`gold/1`):
```json
{"schema":"gold/1","campaign":"david-benavidez","episode":"benavidez","units_sha1":"46dd2d43…","labeler":"usuario","at":"2026-12-08T10:00:00",
 "windows":[{"id":"g001","start":169.05,"end":204.53,"u_start":"u0095","u_end":"u0108","label":"postaria","source_blind":"c01"}]}
```
**Métrica:** recall@gold = |janelas `postaria` tocadas ≥ 50 % por algum candidato| ÷ |`postaria`|; precisão@k = candidatos do top-k que tocam uma janela `postaria`; `talvez` conta 0,5. **Poder estatístico:** com ~15 `postaria`, IC 95 % ≈ ±20 pp — **comparar versões por pares sobre o mesmo gold** (McNemar/Δ), nunca por número absoluto.
### 7.3 O que falta e como medir
Falta: rotulagem humana (§7.2). Também falta fixar `rotulos.jsonl` em `avaliacao/` (path de `Campaign.rotulos`) e ligar `eval/metrics` ao MP4 (pendência declarada na ARCHITECTURE: "a avaliação ainda usa o intervalo da história").

---

## 8. Design alvo

Princípios: (1) **entrada íntegra antes de qualquer LLM**; (2) **recall barato por código, julgamento caro por LLM**; (3) **LLM pergunta pouco e pequeno** (janelas de ≤ 4 k tokens, saída ≤ 3 k), em paralelo; (4) **a IA devolve IDs**, o código decide segundos (invariante existente); (5) **reparo antes de bloqueio**; (6) tudo medido no replay.

### 8.1 Segmentação e janelas
```
def build_windows(units, chapters, speech_gaps):
    ch = chapters_clean(chapters)            # funde capítulos < 40 s com o vizinho; capítulo > 180 s é dividido na maior pausa (>= 1,2 s) mais próxima de cada 150 s
    for c in ch:
        w = Window(id, c.title, u_start = first_unit_at_or_after(c.start - 15), u_end = last_unit_at_or_before(c.end + 15))
        w.speech_s = soma(fala das unidades de c)          # ignora lacunas
        w.blocked  = unidades em faixa excluída / patrocínio         # viram "[faixa excluída]" como hoje
    return [w for w in windows if w.speech_s >= 25]       # < 25 s de fala não comporta clipe: registra `janela_sem_fala` em metrics
```
Capítulos vêm de §2/T1.3; o `episode_map` continua existindo (fichas de história/narrador/pronomes), mas passa a **receber** os capítulos externos em vez de inventá-los (menos saída, mais exato).

### 8.2 Cotas por capítulo e quantidade
```
q(w) = clamp( ceil(w.speech_s / 45), 1, 5 )          # ~1 história por 45 s de fala, mínimo 1, máximo 5
pedido(w) = q(w) + 1                                  # margem para descartes (~30 %)
meta_global = max(25, ceil(fala_total_s / 48))        # Benavidez: 1220/48 = 26
```
O prompt recebe `{COTA}`; **proibido** "N melhores" fixo. Janela pode devolver `"propostas": []` com `motivo` (`sem_historia_autocontida`) — honestidade vale mais que preencher.

### 8.3 Múltiplas passagens (substitui "3 votantes no episódio inteiro")
| Passagem | Quem | Custo | Papel |
|---|---|---|---|
| P0 Sementes | código: `heuristic.find_moments(top=meta_global)` + `signals` (quando ativado) + `pregate` | 0 req, ~2 s | piso de recall; **sempre** roda |
| P1 Janelas | 1 modelo (rápido/baixo raciocínio) por janela, paralelo (4 workers) | ~20–26 req | recall semântico por capítulo |
| P2 Segunda opinião | **outra família** de modelo, só nas janelas onde P1 deu ≤ 1 válido **ou** onde a semente de maior score não foi tocada | ≤ 8 req | independência real onde importa |
| P3 Resgate | janelas ainda com 0 candidatos e `speech_s ≥ 40`: prompt `moment_rescue` ("a melhor história possível, mesmo modesta") | ≤ 4 req | cobertura; marcado `confianca: baixa` |
| P4 Obrigatórios | `campanha.json.swarm.must_cover` (ex. nomes do título: Canelo, Fury–Joshua, Usyk, Jake Paul, GGG): janela cujo texto menciona e que não tem candidato | ≤ 5 req | compromisso da campanha |

### 8.4 Fusão, deduplicação e variantes
```
def merge(seeds, proposals):
    cands = [valid(p) for p in proposals] + [to_candidate(s) for s in seeds]     # valid = prepare+ingest+pregate (código existente)
    stories = union_find(cands, key=jaccard(played_units) >= 0.5)                 # mesmo critério de hoje, mas...
    for s in stories:
        s.variants = ordenar por (retenção, nº de fontes independentes)           # ...NÃO descarta variantes
        s.rep = s.variants[0]
        s.sources = {"llm_P1":.., "llm_P2":.., "seed":.., "signals":..}
    return stories
```
`consenso` = nº de **fontes independentes** (família de modelo distinta, semente, sinal acústico) — não nº de votantes da mesma família.

### 8.5 Ranking e diversidade
```
score(s) = 0.30*retencao + 0.25*norm(llm_rank_inv) + 0.20*seed_score_norm + 0.15*consenso_indep + 0.10*acustico   # pesos iniciais; calibrar no gold (T6.1)
selecionar(stories, k=top_candidates) via MMR:
    escolhe o próximo s maximizando  λ*score(s) − (1−λ)*max_sim(s, escolhidos),  λ=0.7
    sim = 0.5*mesmo_capitulo + 0.3*mesma_pessoa_gancho + 0.2*sobreposição_temporal
    garante: ≥ 1 por capítulo com fala (se existir candidato válido), must_cover satisfeito
```
`dur_weight` continua 0 (neutro) a menos que `campanha.json.peso_60s` ligue.

### 8.6 Fit e reparo
O `fit` e o `hook.fit_hook` permanecem. Novo `repair.py` (T3.2): para cada candidato `reparar` do crítico, aplica `adjust_struct` (já validado por `pregate.parse_adjust`), **recalcula** `pregate`+`compliance` sobre o momento **pós-fit** e promove se o conjunto de ERROs reduziu; ≤ 2 voltas; registra `antes/depois`. Heurística de reparo por código, 0 requisição, **antes** de qualquer pedido ao LLM:
- `pronome_sem_referente`/`referente_ambiguo` ⇒ (1) trocar gancho por opção da ficha cujo texto nomeia a pessoa, (2) pôr o nome no `overlay`, (3) cortar unidades iniciais com o pronome ofensor, (4) estender o setup para trás até a 1ª menção (se história ≤ 120 s e dur ≤ 60 s).
- `abertura_host_cta` ⇒ cortar unidades iniciais.
- `emenda_brusca` ⇒ `seams` do `edit`.

### 8.7 Geração de pacotes (creator por candidato)
```
for c in candidatos_ok (paralelo, 4 workers):
    pk = ask("creator_v4", dossie(c))          # saída ≤ 3 000 tokens: 3 títulos, descrição, tags, hook_text, ≤ 4 cards, ≤ 2 interlúdios
    erros = validar(pk)                        # código existente: compliance.text_findings, cards.validate_items, render.interlude_windows
    if erros: pk = ask("creator_v4", dossie(c) + erros)       # 1 reparo
    rascunho = gravar clip-ai-draft.json + render --preflight-only
    # sem teto de 3: o parâmetro vira `max_attempts` (teto de segurança = 2×meta de entregáveis), não "quantos queremos"
```
### 8.8 Taxonomia de validadores (onde cada coisa decide)
| Classe | Exemplos | Efeito |
|---|---|---|
| **OBJETIVO** (bloqueia candidato) | duração fora de 25–60 s após fit, ID inválido, faixa excluída, anúncio inteiro, patrocínio, hook > 3,5 s+tolerância **sem opção de troca** | descarta com motivo |
| **REPARÁVEL** (tenta código; bloqueia só se persistir) | `pronome_sem_referente`, `referente_ambiguo`, `abertura_host_cta`, `emenda_brusca`, `gancho_sem_sujeito` | reparo §8.6; se persistir ⇒ `anotado`, **segue** para o usuário |
| **ANOTAÇÃO** (nunca bloqueia) | `contexto_faltando`, `sem_payoff`, `imagem_negativa` (critério da campanha), `outro` | aparece no gate; usuário decide |
| **RENDER** (só ERRO do pré-voo do rascunho/`render`) | `fases_obrigatorias`, `broll_obrigatorio`, `logo_no_quadro`, `sem_janela_camera`... | bloqueia **render**, não a seleção |
Invariante: `bloqueia_render = any(ERRO do pré-voo do rascunho recalculado pós-fit)`. Achado herdado do critic **nunca** vira ERRO.

### 8.9 Fallback e degradação
- Janela falhou (HTTP/timeout/JSON inválido) ⇒ semente da janela + `exec: degradado`; metrics mostra quais janelas rodaram só com semente.
- Cota de requisições esgotada ⇒ perfil `lean` automático (P0+P1 só nas janelas de maior `speech_s`), `status: budget_exhausted`, retomável (nada perdido).
- Transcrição reprovada no gate ⇒ ERRO antes de qualquer requisição (§13).

---

## 9. Mudanças de prompt

Regra geral: **prompts genéricos** (nada de esporte/campanha no arquivo; vêm de `{PERFIL}`, `{REGRAS}`), sem exemplos de outro tema; few-shot só do `avaliacao/fewshot.json` da campanha e **estrutura, nunca tema**; todo prompt termina com "**responda apenas JSON**"; `prompt_sha1` muda ⇒ fase refaz. Cada prompt abaixo tem validador de código **já existente ou citado**.

| Prompt | Papel | Entradas | Saída | Validador (código) | Few-shots | **Nunca pode sair** | Erro dominante que ataca |
|---|---|---|---|---|---|---|---|
| `moment_finder_v4` (novo; substitui v3 no pool) | achar até `{COTA}` histórias autocontidas **nesta janela** | `{PERFIL}`, janela (≤ 4 k tokens, com marcas H/P/Q, `{faixa excluída}`), ficha(s) de história que cruzam a janela, `{COTA}`, `{DUR_RULE}`, 2 few-shots estruturais da campanha | `{"propostas":[{parts, hook_uid, hook_words, overlay, title, category}], "motivo_vazio": "..."}` | `moments.llm.ingest` + `prepare` (hook por ID, fit) + checagem de IDs dentro da janela | **2 pares ERRADO→CERTO tirados dos erros medidos:** (i) cold open sem `drop` (ultra: `unidade X em mais de uma parte` ×5); (ii) corte contíguo sem `parts` (lightning: ×4) | segundos; IDs fora da janela; hook com mais de `{HOOK_MAX}` s; texto do gancho copiado; overlay não-inglês; frase do host de abertura/CTA; "10 melhores" | 6/6 falhas de formato do votante fraco; teto fixo de 10 |
| `moment_rescue_v1` (novo) | em janela sem candidato, achar a **melhor** história possível, mesmo modesta | janela, motivos de descarte do P1 | igual ao acima, com `confianca: baixa` | igual | 1 exemplo | afirmar que "não há nada" sem 1 proposta ou `motivo_vazio` ∈ lista fechada | capítulos sem candidato |
| `episode_map_v4` | fichas (narrador, referents, context_missing, hook_options, payoff) | episódio + **capítulos externos fixos** | `episode_map/3` sem inventar capítulos | código existente (IDs, nome no `first_uid`, narrador×câmera) | — | segundos; capítulo novo | reduz saída (29 k tokens hoje) |
| `critic_v4` | veredito frio de **compreensão** por candidato | candidato (roteiro tocado com tempos, ficha), `{PERFIL}`, rubrica | por candidato: `{"verdict":"ok\|reparar\|rejeitar","defeitos":[{"codigo":"…","uid":"…"}],"adjust_struct":{…}}` | `pregate.parse_adjust` (IDs do clipe/ficha), códigos ∈ `RISK_CODES` | 2: um `ok` mesmo com anotação leve; um `reparar` com `adjust_struct` válido | elogiar; `rejeitar` por risco subjetivo (política: só falha OBJETIVA rejeita); inventar fala; segundos | viés "anotação ⇒ ajustar" (11 %) — **definição nova:** `ok` = espectador frio entende **e** a anotação não impede compreensão; `reparar` só com defeito **acionável** |
| `arbiter_v4` | **só** nos contestados: crítico `reparar/rejeitar` ≠ regra de código, ou 2 votos em desacordo | candidato + defeitos de ambos | `ok\|reparar` + `adjust_struct` | idem | 1 | rebaixar risco de código | custo (7 min/lote hoje); 18/18 de concordância mostra que o árbitro universal é desperdício |
| `creator_v4` | pacote por candidato | 1 dossiê (roteiro, ficha, `{REGRAS}`, vocabulário de cards/interlúdios) | pacote ≤ 3 000 tokens | `clean_package/clean_cards/clean_interludes` + `compliance.text_findings/cta_errors` + `render.interlude_windows` | 1 pacote aprovado da campanha (C01/C10) | marca bloqueada, japonês, "IA", segundos, hashtag fora de `CampaignPolicy`, texto de tela fora de inglês, imagem negativa | 56 descartes; 768 s |
| `rules_reviewer_v2` | **consultivo**: achados novos que o código não vê (ironia, imagem negativa, contexto) | roteiro **pós-fit** + achados de código **já deduplicados** (não repetir) | `{"achados":[{code,detail,uid}]}` | `rules_reviewer._clean_ia` (códigos fechados); IA = `REVISAR` | 1 | repetir achado de código; marcar ERRO; reavaliar o que o código já mediu | redundância (3×); duplicação de 25 `referente_ambiguo` |

**Few-shot de "ERRADO→CERTO" a partir dos erros medidos** (E2.1) é o ganho de prompt de maior retorno: ataca os 15 votos inválidos por formato, não por conteúdo.

---

## 10. Contratos de dados e versionamento

Regra: **leitores aceitam `/N-1`**, escritores gravam `/N`; campo novo é opcional com default documentado; mudança incompatível ⇒ novo `/N` + migrador. `core/schemas.py` / `jsonschema_lite.py` valida na escrita.

| Schema | Novo? | Campos obrigatórios (resumo) | Compatibilidade |
|---|---|---|---|
| `swarm_run/1` | novo | `run_id`, `created`, `code_rev` (hash dos módulos do grafo + helpers), `params_fp`, `parent_run?`, `cache_ns`, `episode`, `units_sha1`, `provider`, `session_limit` | ausente em runs antigos ⇒ `status` mostra `run sem manifesto` |
| `swarm_phase/2` | muda `/1` | + `exec` (`fresh\|cache_hit\|mixed\|skipped_fingerprint\|degradado`), `net_requests`, `cache_hits`, `wall_s_real`, `wall_s_origin`, `origin_run?` | leitor `/1` ⇒ `exec: "desconhecido"`; `assemble`, `make` leem ambos |
| `transcript_health/1` | novo | `speech_ratio`, `gaps[{start,end,rms_db,tipo}]`, `repeticoes[]`, `capitulos[{title,speech_ratio}]`, `status ok\|aviso\|erro` | gravado em `.clippia/` por episódio |
| `chapters/1` | novo | `source ∈ {youtube,episode_map,fixed}`, `items[{title,start,end}]` | fallback automático |
| `seed/1` | novo | `windows[{id,start,end,u_start,u_end,score,chapter,source}]` | — |
| `pool/1` | substitui `finder/2` na v3 | `windows[]` (com `pedido`, `recebido`, `validos`, `exec`), `stories[{id, rep, variants[], sources, chapter, pregate}]`, `metrics{…}`, `descartes{motivo:n}` | `critic` lê `finder/2` **ou** `pool/1` (adaptador `to_candidates`) |
| `critic/4` | muda `/3` | + `defeitos[{codigo,uid}]`, `verdict ∈ {ok,reparar,rejeitar}`, `reparo{antes,depois,voltas}`; **mantém** `adjust_struct`, `code_risks` | `assemble/make` aceitam `aprovado/ajustar` (mapa `ok→aprovado`, `reparar→ajustar`) |
| `creator/2` | muda `/1` | `drafts_tentados`, `drafts_ok`, `max_attempts`; caminhos **relativos** | `make.resolve_path` aceita absoluto antigo |
| `rules_review/2` | muda `/1` | achados com `nivel ∈ {ERRO,AVISO,ANOTACAO,REVISAR}`, `bloqueia_render` com **leitor no make** | `/1` lido como está |
| `swarm_metrics/1` | novo | funil por fase, cobertura, diversidade D, `exec`, recall se gold | — |
| `gold/1` | novo | §7.2 | — |
| `swarm_make/1` | mantém | caminhos relativos em novos runs | `resultado.json` antigo com caminho absoluto inexistente: `resolve_path` por sufixo |

**Migração:** `swarm migrate-paths --run R` (dry-run por padrão; `--apply` com OK do usuário) reescreve caminhos absolutos de runs antigos para relativos; runs antigos continuam legíveis sem migrar. `creator_ids.json` passa a ser **por campanha**, não por run (resolve C## realocado a cada run novo).

---

## 11. Semântica de cache e `--new`

**Problema:** hoje 3 conceitos distintos ("quero um run novo", "quero refazer de verdade", "quero reaproveitar") colapsam em `--new` e no cache invisível.

| Comando | Run | Cache LLM (L1) | Fases (L2) | Uso |
|---|---|---|---|---|
| `swarm run` (padrão) | último **com conteúdo** | compartilhado | pula se `input_sha1` igual | retomar |
| `swarm run --new` | **novo** dir (+ `swarm_run/1`, `parent_run` = anterior) | compartilhado | todas refeitas, mas chamadas iguais saem do L1 (mostrado como `cache_hit`) | testar código/params sem gastar cota |
| `swarm run --new --fresh` | novo | **namespace novo** (`cache/llm/ns-<run_id>/`); L1 antigo preservado | tudo `fresh` | medir custo/latência real; substitui o `mv cache` manual |
| `swarm run --run R` | R | idem | idem | retomar R específico; `--new` junto ⇒ **erro** (hoje ignorado em silêncio) |

Regras:
1. **O que invalida o quê.** L1: modelo/prompt/entrada/params (já). L2: acrescentar à chave `code_rev` do agente **e dos helpers que ele importa** (`hook`, `fit`, `pregate`, `retention`, `evidence`, `speakers`, `compliance`, `moments.llm`) + `episode`. Assim a deriva E2 (mesmos 30 votos ⇒ 17 vs 18 clusters) vira **refazimento explícito e rotulado**, não mudança silenciosa.
2. **"Sucesso em 2 s sem produzir nada" vira impossível:**
   - toda fase imprime `exec` e, se `cache_hit`, a origem e o custo original (`LLMResult.cache_origin`, `latency_s` gravados no L1 na escrita: T0.4);
   - o resumo final do run: `execução real: N req / T s · reaproveitado: M chamadas (≈ X s originais) · fases puladas: …`;
   - `swarm status` mostra `exec` por fase;
   - **guarda de produção:** fase que termina com `n_saida < min_esperado` (`pool` < 0,5×`meta_global`; `creator` 0 pacotes; `critic` 0 candidatos) sai com `status: degradado` e **exit code 3** (novo `EXIT_DEGRADED`), nunca `ok` silencioso.
3. **Run vazio não sequestra.** `find_run` sem `--run` devolve o mais recente com ≥ 1 fase gravada; `swarm status` lista os runs com contagem de fases.
4. **Colisão no mesmo segundo:** `new_run_dir` com sufixo (`-2`).
5. **Nenhuma flag muda diretório de saída** (invariante): `--fresh` muda o *namespace* de cache dentro do mesmo `.clippia/cache/llm/`, não a raiz.

---

## 12. Orçamento de performance e custo

Premissa [F]: o gargalo é tempo de parede por raciocínio oculto (§4g), não cota. Meta: **≤ 20 min de LLM** por episódio de 25 min.

| Fase | Req (alvo / teto) | Paralelismo | Timeout / retry | Parede alvo (NVIDIA free) | Saída máx. |
|---|---|---|---|---|---|
| episode_map | 1 / 3 | 1 | 240 s / 1 | ≤ 3 min | 8 k tok (capítulos vêm de fora) |
| candidate_pool P1 | 22 / 30 | 4 | 120 s / 1 | ≤ 5 min | 3 k tok/janela |
| P2+P3+P4 | 10 / 17 | 4 | 120 s / 1 | ≤ 3 min | 3 k |
| critic | 6 / 10 (lotes de 5) | 4 | 120 s / 1 | ≤ 4 min | 3 k/lote |
| arbiter (só contestados) | 2 / 4 | 2 | 180 s / 1 | ≤ 2 min | 4 k |
| creator | 16 / 24 | 4 | 150 s / 1 | ≤ 6 min | 3 k/candidato |
| rules_reviewer v2 | 4 / 6 | 2 | 120 s / 1 | ≤ 2 min | 2 k/lote |
| **Total** | **≈ 61 / 90** | — | — | **≈ 25 min seq., ≤ 15–20 min com paralelismo** | |

Regras:
- **`max_tokens` por capacidade realista** (some o escalonamento 1→2→4×: hoje 3 das 6 chamadas grandes gastam 2 requisições): pool 6 k, critic 6 k, creator 6 k, rules 4 k; escalonar **1 vez** e só quando `finish_reason=length`.
- **Controle de raciocínio** (T5.1): `routing.json` ganha `reasoning: off|low|default` por capacidade; o cliente traduz para o parâmetro do provedor **se existir**. **Não verificado:** se a API NVIDIA/OpenRouter aceita desligar/limitar raciocínio para esses modelos — 1 `llm-ping` autorizado pelo usuário resolve. Se não aceitar: usar modelo sem raciocínio para P1 (janela pequena não precisa).
- **Circuit breaker:** já existe (3 falhas = 5 min); acrescentar **por fase** (≥ 50 % das janelas falhando ⇒ para a fase com `degradado` e semente).
- **Rate limit:** NVIDIA: `budget.py` 20 req/min, 150/sessão, 1 000/dia; 4 workers ⇒ no máximo ~12 req/min efetivas, abaixo do teto.
- **OpenRouter `:free`** [F do plano multifase]: 50 req/dia (< US$ 10 comprados) ou 1 000/dia. Com 50/dia o **perfil `lean`** (P0 + P1 só nas ≥ 8 janelas de maior fala + critic em 2 lotes + creator só nos top-8 ≈ 30 req) cabe em 1 dia; o pipeline completo (≈ 61) cabe em **2 dias** com retomada. Não prometer 25 min nessa cota.
- **Metas realistas:** p50 por janela ≤ 45 s (hoje 72–516 s por chamada de episódio inteiro); `swarm metrics` publica p50/p95 por fase para provar.

---

## 13. Invariantes e compliance (não negociáveis)

1. **Regras da campanha** (`documentos/REGRAS.md` do Benavidez): clipes 25–60 s, hook ≤ 3,5 s, `#DoubleCoverage`, watermark visível, ≥ 1 clipe com Mystic Zach na leva (`must_cover` inclui `exige_apresentador` em ≥ 1), **só** do episódio, logos proibidos exceto Double Coverage, não retratar David/Zach/podcast de forma negativa, sem botting. O pool v3 **não** filtra por isso na seleção (política vigente: anotações, usuário decide), mas o render continua barrado pelo pré-voo.
2. Sem vídeo/imagem/voz gerados por IA (modelos só analisam; `router` bane saída de mídia); texto de tela em **inglês**, sem japonês; sem imagem negativa/enganosa do convidado.
3. `bruto/` e `.llc` somente leitura. **O PRD não escreve em `bruto/`.** `transcribe --repair-gaps` grava em `transcricao/` com backup e só com OK do usuário (§18 Q2); `.clippia/` é estado interno escrito pelo sistema.
4. **Nenhuma flag muda diretório de saída**; `--campaign` apelido/sufixo dentro das raízes; caminho absoluto/`..` ⇒ `SystemExit`; ambiguidade ⇒ erro (nunca escolha silenciosa). `--fresh` é namespace de cache, não diretório de saída.
5. Pré-voo obrigatório antes de render; `/clip-preflight` antes de entregar; ERRO bloqueia render; `--ignore-preflight` só por decisão explícita.
6. Só modelos `:free`; chave nunca impressa; prompts em `app/prompts/`; `swarm_post`/render só com avaliação (Lab/Reach).
7. **Gate de transcrição** (novo): entrada com `fala_perdida` ≥ 5 % ⇒ ERRO antes de gastar requisição.
8. **Política "anotação, nunca veto"** da seleção fica **restaurada ponta a ponta** (corrige `rules_reviewer.py:20`).
9. Processos longos em background, escrita atômica (`.tmp` + rename), progresso visível.
10. Famoso nomeado pela primeira vez ganha foto na tela; sem marca escrita (`marcas_bloqueadas.json`); `-14 LUFS`. (Receita/pré-voo já impõem; o creator v4 não pode contrariar.)

---

## 14. Plano de testes

### 14.1 Camadas
| Camada | O que | Onde |
|---|---|---|
| Unitário (puro) | `chapters.load`, `transcript_health`, `build_windows`, `quota`, `merge/variants`, `mmr`, `repair`, `diversity D`, taxonomia de validadores, `rules_reviewer` níveis, `find_run`, `resolve_path`, `_rel` | `app/tests/test_swarm_*.py` |
| Integração (sem rede) | `swarm run` com transporte de **replay** (`ReplayMiss` se faltar) sobre fixtures; `swarm metrics`; `swarm make` sobre run fixture | `test_swarm_replay.py` |
| Golden | funil do replay (15 válidos: 3/3/9), clusters, `metrics.json`, `rules_reviewer` sobre o `creator.json` atual | `app/tests/golden/swarm_benavidez/` |
| Contrato | `jsonschema_lite` de cada schema `/N` e `/N-1` lido pelo `assemble/make/postpack` | `test_schema.py` (estender) |
| Regressão de render | já existentes (`test_render_snapshots`, `test_arquitetura`) intocados | — |
| Avaliação cega | `clippia blind`/`score` **sobre o MP4** (não sobre intervalo); gold §7.2 | manual + `swarm gold score` |

### 14.2 Testes dos 3 fixes (resumo; completos em PLANO T0.1)
(a) `--new` cria dir distinto; mesmo segundo não estoura; run vazio não sequestra; `--run` + `--new` ⇒ erro. (b) episódio único resolve em **todos** os comandos (inclui `units`, `find`, `make --ids`); duas lives ⇒ `SystemExit` com ids. (c) caminhos relativos gravados e legíveis após `shutil.move` da campanha; absoluto antigo resolvido por sufixo; `rules_reviewer` lê spec relativo sem `fases_obrigatorias` falso.

### 14.3 Casos que **hoje passam e deveriam falhar** (testes que quebram o status quo)
1. `swarm run` sobre transcrição com 191 s de fala não transcrita **passa** → deve falhar no gate (`transcript_health`).
2. `rules_reviewer` com candidato cujo único achado é `abertura_host_cta` do critic → hoje `bloqueado` → deve ser `limpo/anotado`.
3. Fase `moment_finder` replay com código diferente e **mesmo `input_sha1`** (hoje: mesma chave) → deve invalidar (`code_rev`).
4. `creator` com 11 tentativas e `drafts: 3` reporta "3 OK" → deve reportar `drafts_ok/drafts_tentados` e **não parar** em `want`.
5. `routing.json` com `diverse_vendors: true` e 3 votantes da mesma família → teste de validação **falha** (vendor único).
6. Prompt do finder contendo número fixo de propostas (`"10 melhores"`) → teste de lint `test_prompt_sem_teto_fixo` falha.
7. Candidato `votes=0` chegando ao creator sem `title/overlay/parts` → deve vir como `sem_pacote_llm` ou completado antes.
8. Risco do critic listado para unidade que não está mais no momento pós-fit ("fantasma") → deve ser removido/recomputado.
9. `swarm status` sem `--run` devolvendo run vazio → deve devolver o último com conteúdo.
10. `clippia units --campaign <1 live>` sem `--episode` → hoje `FileNotFoundError`; deve resolver.
11. Fase com `cache_hit` imprimindo "concluída em 0,9 s" sem origem → deve incluir `cache_hit` e custo original.
12. `bloqueia_render` sem leitor → teste exige que `make` o consulte (ou o campo seja removido).

### 14.4 Avaliação cega e A/B
- Pareado sobre o mesmo gold: v2 (run B congelado) × v3 (run novo): recall@gold, precisão@10, D, tempo, requisições. Sucesso = **todas** as metas de §6 + nenhuma regressão no ouro mínimo (C01, C02 cobertos).
- Teste cego do próximo ciclo **sobre MP4 renderizado** (pendência da ARCHITECTURE).

---

## 15. Plano de implementação (resumo; arquivos e aceite no PLANO)
Fase 0 baseline/replay/métricas/fixes (T0.1–T0.4) → Fase 1 integridade da entrada (T1.1–T1.3) → Fase 2 pool v3 (T2.1–T2.4) → Fase 3 crítico+reparo (T3.1–T3.2) → Fase 4 creator/rules (T4.1–T4.2) → Fase 5 custo/latência (T5.1–T5.2) → Fase 6 gold e cego (T6.1–T6.2). **Ordem obrigatória:** F0 antes de tudo; F1 antes de F2 (senão mede-se recall em entrada amputada); F2 antes de F3/F4 (funil à frente depende do pool). F5 pode correr em paralelo a F3/F4. **Marcos de parada:** cada fase termina com `swarm metrics` publicado e decisão do usuário.

### 15.1 Revisão dos 3 fixes não commitados (veredito do revisor)
| Fix | Veredito | Falta |
|---|---|---|
| (a) `--new` | **Correto** | colisão no mesmo segundo; `--run`+`--new`; run vazio vira "último" (T0.1/T0.4); aviso de que `swarm-make --new` agora refaz `episode_map/finder` (custo) |
| (b) episódio padrão | **Incompleto** | `make.py:292`, `_validate_early`, e **todo comando fora do swarm** (`units`, `find`, `signals`, `clip`...) — resolver em `core` (T0.1); incluir episódio no fingerprint |
| (c) caminhos relativos | **Regressão** | `rules_reviewer.py:45-52` (ver acima); `resolve_path` cwd-first e sem fallback por sufixo; testes |
Nenhum dos 3 tinha teste (`grep` = 0). **Não commitar (c) sem T0.1.9.**
**Nota de 2026-12-07 (fim da auditoria):** o working tree passou a ter edições que eu não fiz (`rules_reviewer.py` já recebe `c` e resolve o spec relativo; `core/paths.py`, `edit/cli.py`, `edit/helpers.py`, `edit/resolve.py` modificados). O veredito acima vale para o diff que auditei; o implementador deve reler `git diff` e confirmar se a regressão (c) e a lacuna (b) já foram fechadas, e então só **acrescentar os testes** de T0.1.

### 15.2 Definição de pronto geral
Metas §6 atingidas no Benavidez com run `--fresh` autorizado; 0 regressões no ouro mínimo; suíte verde (exceto as 2 falhas antigas); `ARCHITECTURE.md` atualizado (seções "IA — seleção v3"/swarm) e `graphify update .`; usuário viu o gate e o relatório `metrics.json`.

---

## 16. Riscos, mitigação e rollback

| Risco | Prob. | Impacto | Mitigação | Rollback |
|---|---|---|---|---|
| Re-transcrição altera ids/tempos e quebra clipes C01/C02 existentes | média | alto | backup `benavidez.v1.json`; novo arquivo só com OK; ids de unidade novos só em janelas reparadas; `units_sha1` muda ⇒ fases refazem (esperado) | restaurar backup (1 comando) |
| Janelas por capítulo perdem histórias que cruzam capítulo | média | médio | sobreposição 15 s + P2/P4 + semente global; medir recall por capítulo **e** global | `candidate_pool` desligável por flag em `swarm.json` (volta ao `moment_finder` legado, mantido) |
| Mais candidatos de menor qualidade (ruído) | média | médio | MMR + score; **meta é entregáveis e precisão@10, não volume** | cortar `meta_global` |
| Desligar raciocínio piora qualidade | média | médio | medir no gold antes de adotar; adotar por capacidade | `reasoning: default` por capacidade |
| Cota/ToS do provedor (NVIDIA direto × OpenRouter) | baixa | alto | §18 Q7: confirmar com o usuário | `--provider openrouter` |
| Gold pequeno ⇒ falsa conclusão | alta | médio | comparar por pares, reportar IC, ouro mínimo como regressão | — |
| Reparo em código piora a fala (distorce sentido) | baixa | alto | reaproveita `pregate.apply_adjust` (já com guardas); `validate_moment`; usuário vê `antes/depois` no gate | `repair` desligável |
| Rebaixar `rules_reviewer` deixa passar problema real | média | médio | o **pré-voo do render** continua barrando; ERRO de compreensão (`pronome_sem_referente`) recalculado pós-fit continua bloqueando **render** | restaurar `nivel: ERRO` (1 linha) |
| Deriva do replay | alta (hoje) | médio | `code_rev` no fingerprint; golden | — |
| Paralelismo estoura 20 req/min | baixa | baixo | `Budget` thread-safe já existe; 4 workers | `max_workers=1` |

Rollback geral: cada fase é uma branch `refactor/…` com merge só após suas metas; o grafo antigo permanece em `swarm.json` como `swarm/1` até a Fase 6.

---

## 17. O que NÃO fazer
- **Não** "resolver" subindo `--top`, `per_voter_top` ou `voters` sem medir recall e precisão (mais ruído; +latência).
- **Não** afrouxar compliance: `pronome_sem_referente`, `referente_ambiguo`, marca, IA, japonês, imagem negativa seguem sendo tratados — o PRD só muda **quando/como** (reparo antes de bloqueio; anotação ≠ ERRO) e **não** remove erros do pré-voo do render.
- **Não** usar modelo pago, nem enviar chave/caminho/e-mail em prompt, nem gerar mídia por IA, nem renderizar/postar sem pré-voo + OK.
- **Não** tratar "16" como meta; **não** otimizar nº de candidatos como KPI final (KPI = clipes entregáveis, custo e tempo).
- **Não** reescrever `pregate/fit/hook/retention/pré-voo` sem replay golden; **não** trocar os 3 votantes por 3 votantes da mesma família e chamar de "diversidade".
- **Não** confiar em `req 0 / wall 0,9 s`: exigir `exec` e origem.
- **Não** mover/apagar cache à mão (usar `--fresh`); **não** apagar `.clippia/` nem runs antigos sem confirmação.
- **Não** commitar o fix (c) sem os testes e a correção do `rules_reviewer`.
- **Não** escrever em `bruto/`, `content/` ou aceitar `--out/--dir`.
- **Não** ignorar latência: sem orçamento de parede por fase o ganho de recall vira fila de 40 min.
- **Não** declarar sucesso por render do C10: ele **não** passa nos critérios (buraco visual 10,77 s vs ≤ 4,5; `cobre_rosto_ou_marca`; 5 avisos; sem post pack).

---

## 18. Perguntas abertas / decisões do usuário (com recomendação)

| # | Pergunta | Opções | Recomendação |
|---|---|---|---|
| Q1 | Definição de **entregável** e meta (≥ 6/episódio de 25 min) | (a) 6 · (b) 3 · (c) 10 | **(a) 6**; ajustar após o 1º gold |
| Q2 | Autoriza `transcribe --repair-gaps` (re-transcrever ~290–560 s, com backup `v1`)? Custo: CPU local (~4 min de áudio, ~1,6× tempo real ≈ 7 min), 0 requisição | sim / só preview / não | **Preview primeiro**, aplicar após ouvir 3 janelas |
| Q3 | Rotular 40 janelas do gold (~30 min do usuário) | sim / 20 janelas / não | **Sim, 40**; sem isso recall é opinião |
| Q4 | Teto de rascunhos: `max_attempts` | 2× meta (12) / sem teto / manter 3 | **2× meta** (segurança, não alvo) |
| Q5 | Candidatos só-heurística (sem LLM): permitir no critic? | sim com `sem_pacote_llm` + creator completa / não | **Sim**, marcados; creator completa (têm recall útil: C01/C02) |
| Q6 | Política do `rules_reviewer`: achado herdado do critic = ANOTAÇÃO (não ERRO) | sim / manter ERRO | **Sim** (restaura decisão já tomada pelo usuário em "seleção v3"); ERRO só do pré-voo pós-fit |
| Q7 | **Provedor:** código usa NVIDIA direto por padrão; AGENTS.md diz OpenRouter `:free`. Qual vale? | NVIDIA direto / OpenRouter / ambos (fallback) | **Ambos com fallback**, mas **decidir e atualizar AGENTS.md** — cota, ToS e `data_collection` diferem (E6) |
| Q8 | Autoriza **1 `llm-ping`** + 1 execução `--fresh` do pool (≤ 30 req) para medir raciocínio desligado e p50 | sim / não | **Sim**, depois da Fase 1 |
| Q9 | `must_cover` do Benavidez | (Canelo, Fury–Joshua, Usyk, Jake Paul, GGG, **Mystic Zach**) / só título | **Lista completa**; Zach vem das regras da campanha |
| Q10 | Árbitro universal → só contestados (economiza ~10 min) | sim / manter | **Sim**: 18/18 de concordância não justifica |
| Q11 | Portão humano do critic: manter G1 como está | sim | **Sim** (nunca automatizar G1/G2/G3) |

---

## Apêndice A — O que eu **não** consegui verificar (para o implementador confirmar antes de codar)
1. **Origem dos números do pedido** que divergem dos JSONs (18 válidos, 19 clusters, 1 candidato 50–60 s, 7/2/2/5): não existem nos arquivos em disco; podem vir de log de execução posterior ou de outro run. Conferir `clippia runs` e os logs de `.cache/clippia/*.jsonl`.
2. **Causa exata das lacunas de fala** (VAD vs. loop vs. conteúdo realmente não-fala, p.ex. áudio de luta com narração): só provado que o RMS é de fala; **não ouvi o áudio**. Teste: T1.2 + ouvir 3 janelas.
3. **Se o provedor aceita desligar/limitar raciocínio** para super-vl/ultra/lightning (T5.1) e qual parâmetro; o ~85–95 % de raciocínio é **estimativa** (`len(text)/4`).
4. **Variância de latência** do free tier (371–516 s por voto veio de 1 execução); p50/p95 reais exigem ≥ 1 execução `--fresh` nova.
5. **Independência entre famílias de modelo** (b1): hipótese; só testável com um votante de outra família na cota atual.
6. **Calibração dos pesos de ranking §8.5** e das faixas de retenção (ARCHITECTURE as chama de hipótese): dependem do gold.
7. **`commit 428fb15` e a cronologia** do bug `--new` vêm do relatório do subagente de auditoria; reconferir com `git log`.
8. **Cobertura de teste:** não rodei `unittest` completo nesta sessão (o subagente rodou: 319 testes, 2 falhas antigas); confirmar baseline antes de editar.
9. **Efeito de `top_candidates 28`/`critic_batch 10` com pool maior** (não exercitado: hoje só 18 candidatos chegam lá).
10. **Se o `rules_reviewer` bloquear só pelo critério `source=="codigo"` basta** para chegar a ≤ 40 %: simulável no replay (T4.2), não simulei.

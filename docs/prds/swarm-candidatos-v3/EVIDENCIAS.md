# Swarm candidatos v3 — evidências

Medido em **2026-12-07** por auditoria somente leitura (0 requisição LLM, 0 render, nada postado). Campanha **david-benavidez** (`C:\Users\mathe\Videos\Cortes\podcast\double-coverage\david-benavidez`), episódio `benavidez`.
Legenda: **[F]** fato medido/lido (arquivo, linha ou comando) · **[E]** estimativa (premissa dita) · **[H]** hipótese a testar (como testar dito).
Scripts: [scripts_evidencia/](scripts_evidencia/) (Python 3.12; os de `app/` rodam com `cd app` e `PYTHONIOENCODING=utf8`). Cada tabela diz de qual script/comando vem.

Siglas de pasta: `RUNS` = `<campanha>\.clippia\runs`; run A = `20261206-012041_swarm`, run B = `20261206-012102_swarm`, run C = `20261207-012833_swarm` (vazio); `CACHE_BAK` = `<campanha>\.clippia\cache\llm\_cache_bak_20261207-012825\` (28 respostas cruas de LLM + 4 pings; é o material do replay).

---

## E0. Confronto com os números que chegaram no pedido

| Afirmação do pedido | Veredito | Evidência |
|---|---|---|
| moment_finder: 19 clusters | **Refutado**: 17 (run A) e 18 (run B) | `e2_finder_por_run.py` |
| 30 votos | **Confirmado** (3 votantes × 10) | `metrics.votos_recebidos = 30` nos dois runs |
| 18 válidos (60 %) | **Refutado**: **14 válidos (46,7 %)** nos dois runs | `metrics.votos_validos = 14`, `pct_validos = 0.467` |
| `n_voters_ok = 3` | Confirmado, **mas é enganoso**: conta votantes com ≥ 1 válido (ultra 3, lightning 3, superVL 8) | `voters[].validos` |
| Descartes 7 inválidos / 2 duração / 2 overlay / 5 hook longo | **Mistura dos dois runs**: run A = invalidos 7, hook_longo 9, duração 4; run B = invalidos 10, duração 6, overlay 2, hook_longo 5, faixa_excluida 1 | `e2` |
| Só 1 candidato entre 50–60 s | **Refutado**: `n_entre_50_60` = 5 (run A) / 2 (run B); 3 clusters ≥ 50 s no run B (50, 54, 55 s) | `metrics` |
| `moments` com 16 | Confirmado (`assemble/1.n_moments = 16`) — **mas 16 é a aprovação humana** (`critic.approved.json` tem 16 ids: aprovou k001–k017 menos k012, k018). O gerador entregou **18**. | `moments.json`, `critic.approved.json` |
| Critic 18 → 2 aprovados, 16 ajustar (11 %) | Confirmado | `e3` |
| Creator 16 → 13 pacotes → 3 rascunhos OK | Confirmado, **mas "3" é o teto do parâmetro** `drafts: 3` (`swarm.json`; `creator.py:715-720` para ao atingir 3). k016 e k017 nem foram tentados. | auditoria downstream |
| Rules reviewer 13 → 11 bloqueados, 2 revisar (85 %) | Confirmado; **os 11 bloqueios saem 100 % de achados de código** (nenhum da IA) e de uma linha: `rules_reviewer.py:20` | ver E7 |
| C10: 32,3 s, 283 wpm, −14,8 LUFS, 5 avisos, buraco 10,77 s | Confirmado | `RESULTADO.md` |
| 8 requisições, ~30 min (critic 789,5 / creator 768,0 / rules 227,3) | Confirmado (4 + 2 + 2 = 8); soma 1 784,8 s = 29,7 min **nessas 3 fases** | `critic/creator/rules_reviewer.json.wall_s` |
| 8 runs antigos, só o último completou | Confirmado e **pior**: 9 diretórios; dos 8 antigos 5 só têm `episode_map` (cache), 1 vazio, e o run B foi **reaproveitado por ~12 h** (E8) | `e1_fases_por_run.py` |

**Conclusão da seção:** parte dos números do pedido vem de log/saída que não bate com os JSONs em disco (provável: execução posterior ou outro ponto da conta). O PRD usa **os JSONs**. O implementador deve conferir (§ "Não verificado" do PRD).

---

## E1. Fases por run (funil de execução real × cache)

`e1_fases_por_run.py` (lê `RUNS/*/*.json`). Colunas: `req` = requisições na última execução da fase; `wall` = parede da última execução; `cache` = a chamada veio do cache.

| run | fase | gravada em | req | wall (s) | cache | schema |
|---|---|---|---|---|---|---|
| 005050 | episode_map | 12-06 00:56 | 2 | 314,6 | não | episode_map/2 |
| 011641…011936 (4 runs) | episode_map | 12-06 01:16–01:19 | 0 | 0,1–0,2 | **sim** | episode_map/2 |
| 012041 | episode_map | 12-06 05:07 | 0 | 0,2 | sim | episode_map/3 |
| 012041 | moment_finder | 12-06 05:16 | **5** | **517,1** | não | finder/2 |
| 012041 | critic | 12-06 05:27 | 6 | 668,2 | não | critic/3 |
| 012102 | episode_map | 12-06 11:23 | 0 | 0,2 | sim | episode_map/3 |
| 012102 | moment_finder | 12-06 12:11 | **0** | **0,9** | **sim** | finder/2 |
| 012102 | critic | 12-06 12:31 | 4 | 789,5 | lote 1 sim, demais não | critic/3 |
| 012102 | fit / compliance_check / moments | 12-06 12:43 | 0 | 0,0–0,3 | — (código) | fit/1… |
| 012102 | creator | 12-06 12:56 | 2 | 768,0 | não | creator/1 |
| 012102 | rules_reviewer | 12-06 13:00 | 2 | 227,3 | não | rules_review/1 |
| 012833 (run C) | — | 12-07 01:28 | — | — | — | **diretório vazio** |

[F] O diretório `012102` foi criado às 01:21 e recebeu escritas até 13:10 (≈ 12 h). O custo real do `moment_finder` do run B (3 chamadas entre 11:25 e 11:31, saídas de 4,2 k / 21,8 k / 41,9 k tokens) está registrado como `req 0, wall 0,9 s`. O custo "real" está no run A (517,1 s, 5 req) e o `episode_map` real no run 005050 (314,6 s). **Nenhum artefato mostra o custo total de um run.**

Tempo de parede sequencial somado do grafo de IA (valores reais de cada fase, runs A/B/005050): episode_map 314,6 + finder 517,1 + critic 789,5 + creator 768,0 + rules 227,3 = **2 616,5 s ≈ 43,6 min**, sem render (C10 renderizou em 168,9 s).

---

## E2. Funil do moment_finder, por run e por votante

`e2_finder_por_run.py`.

| | run A (012041, execução real) | run B (012102, replay do cache com código mais novo) |
|---|---|---|
| votos recebidos | 30 | 30 |
| votos válidos | 14 (46,7 %) | 14 (46,7 %) |
| clusters | 17 (votes 0: 6 · 1: 8 · 2: 3) | 18 (votes 0: 7 · 1: 8 · 2: 3) |
| pregate | limpo 9 / consertado 0 / anotado 8 | limpo 11 / consertado 2 / anotado 5 |
| descartes | invalidos 7, hook_longo 9, duração 4 | invalidos 10, duração 6, overlay 2, hook_longo 5, faixa_excluida 1 |
| durações dos clusters (s) | 25,26,26,27,32,37,39,41,43,49,50,50,51,55,55,58,59 | 25,26,26,26,26,26,27,32,32,32,32,34,35,37,38,50,54,55 |

Votante a votante (run A, execução real; `wall_s` = tempo da chamada):

| votante | recebidos | válidos | wall (s) |
|---|---|---|---|
| nemotron-3.5-super-vl | 10 | 8 | 370,0 |
| nemotron-3-ultra-550b | 10 | 2 | 71,7 |
| nemotron-3.5-lightning | 10 | 4 | 516,4 |

[F] Os **mesmos 30 votos do cache** produzem 14/17 (run A) e 14/18 (run B) clusters conforme a versão do código de `hook`/`fit`/`pregate`. Isso é **deriva de replay**: mudar código muda o funil sem nova chamada e **sem baseline que o detecte**. Corolário: sem harness de replay (T0.2) qualquer "melhoria" é indistinguível de ruído.

**[F] 6–7 dos 17–18 clusters têm `votes = 0`**: vieram só do motor heurístico (`heuristic/1`, 10 janelas) e chegam ao crítico/creator **sem** `title`, `overlay`, `parts` montadas (títulos vazios na tabela E3: k012, k013, k014, k015, k016, k017, k018). Eles são 39 % dos "candidatos".

### E2.1 Replay offline com o código de hoje (0 requisição)

`e4b_replay_com_prepare.py` sobre `CACHE_BAK` (ids `1b86bb39` ultra, `d0f396a0` lightning, `20cc7a40` super-vl):

| votante | recebidos | pós-`prepare` (gancho por ID + fit) | **válidos** | principais erros do validador |
|---|---|---|---|---|
| ultra-550b | 10 | 8 | **3** | `unidade X aparece em mais de uma parte` ×5 (cold open sem `drop`); `duração tocada 10,7–15,5 s` |
| lightning | 10 | 8 | **3** | `parts: precisa de >= 2 fases, a primeira 'hook' e a última 'payoff'` ×4 (devolveu corte contíguo sem partes), `fases fora da ordem`, `duração 7,9 s` |
| super-vl | 10 | 9 | **9** | — (`overlay_invalido` 1) |
| **total** | 30 | 25 | **15** (14 após o filtro de faixa excluída) | |

[F] Sem `prepare` (script `e4a`), **0/30** passam o validador cru: o `prepare` (hook por ID + fit) é o que salva metade dos votos. [F] Dois dos três "votantes" entregam 3 válidos em 10 (30 %); o 3º entrega 9. O ganho marginal do 2º e do 3º votante em **candidatos novos** é baixo: pares de votantes com ≥ 50 % de sobreposição = 5, 7 e 4 (de 100 pares possíveis cada), união bruta dos 30 votos toca **730 s de 1 484 s (49 %)** do episódio (`e4a`).

---

## E3. Cobertura, veredito e diversidade do crítico (run B)

`e3_critic_cobertura_capitulos.py`. Capítulos = os 20 do YouTube (`.clippia/yt_raw.json`, UTF-16; `heatmap` vazio).

| Veredito final | n | Observação |
|---|---|---|
| aprovado | 2 (k005, k010) | |
| ajustar | 16 | 15 por árbitro (crítico e árbitro concordam em 18/18), 1 rebaixado pelo código (k016, `abertura_host_cta`) |
| rejeitado | 0 | `regra_dura`: falhas objetivas 0; rebaixados 1; árbitro omitiu risco de código 1 (k009) |

Riscos de código: `pronome_sem_referente` 8, `referente_ambiguo` 3, `abertura_host_cta` 1. Riscos do crítico/árbitro: `contexto_faltando` 11, `referente_ambiguo` 9 (6 no árbitro), `outro` 9, `pronome_sem_referente` 8, `emenda_brusca` 6, `sem_payoff` 6.
`adjust_struct` presente em 14/18.

Cobertura (início do candidato dentro do capítulo): **11 de 20** capítulos recebem candidato; **9 sem candidato**: Sparring Henry Cejudo at 11 (36 s), Why He Never Runs From Anybody (59 s), **Canelo's Stamina & the $50 Million Question (80 s)**, Michal Cieslak (33 s), **Zurdo Ramirez Fight & 10-Punch Combos (101 s)**, Beterbiev at Cruiserweight (31 s), Boxing's Big Year & Jake Paul (87 s), Conditioning & Fascia Work (57 s), Sparring His Brother Jose Jr. (53 s). União temporal dos candidatos: 766 s = **51,6 %**; soma das durações tocadas 613 s.

Candidatos por posição (s): 0–34, 40–72, 81–107, 109–164, 154–206, 206–247, 254–291, 576–609, 681–714, 771–797, 809–859, 904–984, 982–1008, 1006–1074, 1152–1210, 1237–1287, 1319–1373, 1375–1400. **Nenhum entre 291 s e 576 s (4 min 45 s)** — ver E5.

---

## E4. Teto estrutural: o pedido ao LLM é "10 melhores"

[F] `app/prompts/moment_finder_v3.md`: "Monte os **10 melhores clipes**"; "entregue os 10 melhores"; `swarm.json`: `voters 3`, `per_voter_top 12`. Logo o recall bruto do finder **tem teto de 30 propostas** por construção, independentemente do episódio. `critic_batch 10`, `top_candidates 28` não elevam o teto: só filtram.

[F] Teto físico do episódio (janelas não sobrepostas de 25–60 s; `e5_heuristica_teto.py`, `moments.heuristic.find_moments`, **0 requisição, 1,3–1,5 s**):

| `top` pedido | janelas devolvidas | capítulos YouTube cobertos (de 20) | mediana (s) |
|---|---|---|---|
| 10 | 10 | 7 | 37 |
| 25 | 25 | **17** | 37 |
| 40 | **28** (satura) | 18 | 37 |

Interpretação [F/E]: com janelas não sobrepostas o episódio comporta ≈ 28 histórias de ~37 s (≈ 1 036 s de 1 440 s úteis, 72 %). Os **16–18** atuais são **57–64 %** do teto de empacotamento denso; o heurístico sozinho cobre 17/20 capítulos com 25 janelas. **A queixa "só 16" é parcialmente cosmética:** o episódio tem 24,7 min (não é "longo"), então 16–18 já é ~0,7 candidato/min. O que está errado é (i) o que o episódio **não** deixa chegar ao finder (E5), (ii) a qualidade de cada candidato (E7) e (iii) **0 entregáveis**.

---

## E5. Fala perdida na transcrição (causa de entrada)

`e6_lacunas_transcricao.py` e leitura de `transcricao/benavidez.json`: 332 segmentos, 5 284 palavras, 399 unidades; fala total nas unidades = 1 220 s de 1 484 s.

[F] Lacunas ≥ 6 s entre unidades (início–fim, duração): 98–105 (6), 291–301 (11), 321–331 (11), **334–379 (45)**, **394–437 (43)**, 441–456 (15), 491–503 (12), 512–520 (8), **528–557 (29)**, 630–641 (11) → **191 s**. Fala por minuto (s): min 5 = 21, min 6 = **7**, min 7 = 28, min 8 = 22 (normal ≈ 55).
[F] **RMS do áudio nas lacunas = −22,1…−25,1 dBFS; fala normal = −23,4 / −22,6 dBFS.** Ou seja, as lacunas têm a mesma energia da fala: não é silêncio.
[F] Duas unidades alucinadas (loop do Whisper): `u0129` (379 s) e `u0133` (437 s) = "David Benavidez, Zurdo Ramirez, Opeta, David Benavidez, …"; `u0230` "Oh got it got it got it".
[F] Os 4 capítulos que **só** existem nessa região (Why He Never Runs 297–356, Canelo's Stamina 356–436, Cieslak 436–469, Zurdo Ramirez 469–570) **são exatamente os que ficam sem candidato**. Transcrição: `faster-whisper`, `vad_filter=True`, `beam_size=1`, blocos de 300 s (`transcribe.py:122-136`).
[H] Fala não transcrita por VAD agressivo + `condition_on_previous_text` (loop). **Como testar:** re-transcrever as janelas 291–557 s com `vad_filter=False`, `condition_on_previous_text=False`, `beam_size=5` e comparar palavras/s; ouvir 3 janelas no LosslessCut.
[F] O título do vídeo promete "RIPS Canelo": o capítulo do Canelo ("$50 Million Question", 356–436 s) é justamente o mais amputado (4 unidades, 2 delas alucinadas).

---

## E6. Latência: raciocínio oculto domina

Tokens de `usage` das respostas em `CACHE_BAK` (campo `usage`; "visível" = `len(text)/4`, **[E]** 4 caracteres/token):

| chamada | modelo | tokens de saída | visível (E) | raciocínio (E) | latência observada |
|---|---|---|---|---|---|
| moment_finder voto | super-vl | 41 897 | ~1 713 | **~95 %** | 370 s (run A) |
| moment_finder voto | lightning | 21 836 | ~1 607 | ~92 % | 516 s |
| moment_finder voto | ultra-550b | 4 198 | ~2 082 | ~50 % | 72 s |
| episode_map | super-vl | 29 237 | ~4 139 | ~85 % | 314,6 s |
| critic r1 (lote) | super-vl | 11 247 | ~1 305 | ~88 % | ~3 min |
| arbiter (lote) | ultra-550b | 15 523 | ~1 863 | ~87 % | ~7 min |
| creator | ultra-550b | 29 536 | ~11 186 | ~62 % | 768 s (2 req) |
| rules_reviewer | super-vl | 14 844 | ~1 114 | ~92 % | 227,3 s (2 req) |

[F] Entrada do finder = ~17,4 k tokens (episódio inteiro cabe numa chamada); o tempo **não** é de leitura, é de raciocínio. [F] Em chamadas com `req = 2`, a saída passa do `max_tokens` da capacidade (`routing.json`: creator 16 000, critic 12 000, rules 8 000) ⇒ houve escalonamento de `max_tokens` por resposta vazia (`llm_client.py:318-328`, até 3 vezes) e a 1ª requisição foi desperdiçada. [F] critic/arbiter rodam **sequencialmente** (`critic.py:167-184`). [F] Provedor: `make_client(provider="nvidia")` por padrão (API direta `integrate.api.nvidia.com`); AGENTS.md diz "só modelos `:free` (OpenRouter)". **Divergência a confirmar com o usuário** (PRD §18, Q7). [F] `routing.json` marca `diverse_vendors: True` em `moments_discover`, mas os 3 votantes são todos NVIDIA Nemotron (super-vl, ultra-550b, lightning): a diversidade de vendors **não é cumprida**; os "votos" não são independentes [H: erros correlacionados — testar com um votante de outra família quando houver cota].

---

## E7. Do crítico ao render (auditoria downstream)

| fase | entra | sai | notas [F] |
|---|---|---|---|
| critic | 18 | 2 aprovados / 16 ajustar | 11 % mede o **viés do prompt**: `arbiter_v3.md:19-20` "aprovado: sem anotação relevante; ajustar: bom corte COM anotações"; `critic_v3.md:12` "ENCONTRAR PROBLEMAS… não elogiar". Qualquer anotação ⇒ "ajustar". `aggravate` (`critic.py:73-77`) só rebaixou 1. O usuário aprovou 16/18 (`critic.approved.json`). Run A: árbitro 7/10 → final 1/16 (6 rebaixados pelo código). |
| fit | 16 | 16 | k001 27→37 s, k008 26→54 s, k003 32→26 s |
| compliance_check | 16 | 16 | 7 com ERRO, todos `referente_ambiguo` (25 ocorrências); **k005 (aprovado) tem 3 ERRO após o fit** |
| creator | 16 | 13 pacotes completos; 11 rascunhos tentados; **3 passaram no pré-voo** (k004, k006, k015) | `drafts: 3` é teto: o laço para ao atingir 3 (`creator.py:715-720`); k016/k017 não tentados. 56 itens descartados (keyword 18, card 13, interlude 15, hook_text 3, title 1, yt_desc 1). ERRO de pré-voo nos rascunhos: `pronome_sem_referente` 6, `referente_ambiguo` 2, `faixa_excluida` 1, `final_incompleto` 1, `emenda_em_fala` 1. |
| rules_reviewer | 13 | **11 bloqueado, 2 revisar** | **100 % dos bloqueios são código; 0 da IA.** `rules_reviewer.py:20` rotula **todo** risco `source=="codigo"` do critic como `nivel: "ERRO"`; `:123` `bloq = any(codigo e ERRO)`. Contradiz "anotação, nunca veto" (`critic.py:2-3`). k016 (só `abertura_host_cta`) e k017 (só `pronome_sem_referente` do roteiro) bloqueados **só** por anotação. Origem dos ERRO: `compliance_check/referente_ambiguo` 25, `roteiro/pronome_sem_referente` 7, `preflight/pronome_sem_referente` 6, outros 6. O mesmo `pronome_sem_referente` entra até 3× (critic, pré-voo, compliance) em 7 candidatos; `merge` só deduplica IA×código. **Riscos desatualizados:** calculados **antes** do fit (`critic.py:161`) e reaproveitados (k001, k002, k003, k008, k009). `bloqueia_render` **não tem leitor** (grep). |
| render | 1 (k006→C10) | 1 MP4 (32,3 s) | pré-voo 0 ERRO / 5 AVISO (`comeca_no_meio`, `card_duracao` ×2, `gancho_fraco`, `gancho_sem_sujeito`); `clip-score`: 283 wpm, −14,8 LUFS, buraco visual máx. 10,77 s (meta ≤ 4,5); visão: `cobre_rosto_ou_marca`; **sem pacote de postagem** (`post None`). Caminhos do `RESULTADO.md` apontam para `…\campanhas\david-benavidez\…` (pasta antiga). |

**Funil completo (run B):** 30 votos → 14 válidos → 18 clusters (inclui 7 só-heurística) → 2 aprovados + 16 ajustar → 16 → 13 pacotes → 3 rascunhos (teto) → 1 render → **0 entregáveis aprovados**.

Compliance de seleção: ARCHITECTURE "seleção v3" diz que a seleção **não filtra por risco** (usuário decide). O estágio `rules_reviewer` (pós-seleção) filtra o **render** pelo mesmo risco: a política "anotação" foi respeitada no critic e **desfeita** duas fases depois.

---

## E8. Semântica de run e cache (por que "sucesso em 2 s")

[F] `runner.find_run` sem `--run`: devolve o **último** `*_swarm` por nome (`runner.py:118-132`). Antes do commit `428fb15` (06/12 03:41), `--new` caía nessa mesma linha e devolvia o último; todos os runs 012041…012102 foram reaproveitados e **sobrescritos** nas fases em que o fingerprint mudou. [F] Cada fase grava `wall_s`/`requests` **da última execução** (`runner.py:303-310`); cache hit do cliente LLM faz a fase parecer "0 req, 0,9 s" (`calls[].cache = true`). [F] Fingerprint da fase = agente+versão+prompts+params+units+saídas das entradas; **não inclui o código dos helpers** (`hook.py`, `fit.py`, `pregate.py`, `retention.py`), então mudar o funil de código **não** invalida a fase `moment_finder` (por isso a deriva E2 só aparece quando outra coisa muda). [F] `creator_ids.json` acumula chaves de momentos antigos (k001 e k004 com 2 hashes) e **cada run novo realoca C##** (C17+): `cortes/` já tem C01–C16 para 3 rascunhos aprovados.
[F] O usuário contornou o cache **movendo pastas à mão** (`_cache_bak_20261207-012825`, 01:28) e criou o run C vazio: não existe `--fresh` oficial.

---

## E9. Revisão dos 3 fixes não commitados (resumo; detalhes no PRD §15)

| Fix | Veredito | Evidência |
|---|---|---|
| (a) `find_run --new` (`runner.py:121-123`) | **Correto**, com bordas: `new_run_dir` usa `mkdir(exist_ok=False)` (`paths.py:184`) ⇒ 2 `--new` no mesmo segundo = `FileExistsError`; `--run X --new` ignora `--new` sem avisar; **o run novo vazio vira o "mais recente"** e `swarm status/make/post` sem `--run` passam a apontar para ele. | leitura do diff + `ls RUNS` (run C vazio) |
| (b) episódio padrão (`cli.py::_episodio_efetivo`) | **Incompleto.** Ainda usam o literal `a.episode`: `make.py:292` (`run_graph`) e `_validate_early` (9 chamadas). **`clippia units --campaign david-benavidez` sem `--episode` ainda quebra** (`FileNotFoundError` em `core/hashing.sha1_file`, reproduzido hoje); o mesmo vale para `find`, `signals`, `clip`… O fingerprint não inclui o episódio. | comando acima + grep |
| (c) caminhos relativos (`creator._rel`, `make.resolve_path`) | **Tem regressão.** `rules_reviewer.py:45-52` lê `pk.draft.spec` (agora relativo) com `read_json` relativo ao **cwd**, falha, `except Exception: pass` ⇒ `has_phases=False` ⇒ ERRO `fases_obrigatorias` **falso** em todo corte ≥ 4 trechos e ≥ 40 s ⇒ mais bloqueios. `resolve_path` não recupera runs antigos (absoluto `…\campanhas\…` inexistente + `c.root / abs` = o próprio abs) e testa `Path(raw).exists()` no cwd antes da raiz. `make.py:175` ainda usa `Path(pl["spec"])` absoluto. | diff + leitura |
| Testes | `grep` em `app/tests`: **0** testes para `find_run`, `resolve_path`, `_rel`, `aggravate`, `merge_risks`, `code_findings`. Suíte: 319 testes, 2 falhas antigas (`test_arquitetura`: `prompt_moments_sha1`, `vendor_gsap`). | `clippia test` (agente de auditoria) |

---

## E10. Gold mínimo disponível hoje (sem LLM)

| Fonte | O que dá | Limite |
|---|---|---|
| 20 capítulos do YouTube (`yt_raw.json`) | estrutura humana: recall por capítulo | não diz quais histórias são boas |
| Clipes do usuário **C01** (169,05–204,53 s, "Henry Cejudo sparred Benavidez at 11") e **C02** (114,67–164,37 s, "Why train at 3 AM") | 2 positivos humanos | n = 2. O heurístico os acha (k005 154–206; k014 109–164); **nenhum com voto de LLM** (k014 `votes=0`, k005 `votes=1`) |
| C10 (k006, 206–247 s, "dad faked age") | positivo do swarm, **reprovado em pré-voo/score** | misto |
| Heurístico top-25 | prata (silver) barata | não é verdade humana |

**Não existe** `avaliacao/rotulos.jsonl` nem `gold.json` nesta campanha; **recall real não é mensurável hoje** (PRD §7 diz como montar em ~30 min do usuário).

### E10.1 Recall de prata e de ouro mínimo (medido hoje, 0 requisição; `e7_recall_prata.py`)

- **Recall de prata** = janelas do heurístico top-25 cobertas ≥ 50 % por algum candidato do crítico (run B): **17/25 = 68 %**. As 8 perdidas: 717–747, 1074–1099, 1099–1151, 1418–1455 e **4 dentro da região amputada** (331–391, 393–441, 469–512, 520–575).
- **Ouro mínimo (n = 2):** C01 (169–204 s) ⇒ coberto por k005 (154–206); C02 (115–164 s) ⇒ coberto por k014 (109–164, **sem voto de LLM**). Recall 2/2, mas com n = 2 **não distingue nada** (intervalo de confiança útil ≈ nenhum).
- Leitura: o gerador atual **não está cego** para o que o usuário já escolheu à mão, mas só recupera isso porque o heurístico (0 req) existe. Os candidatos que o usuário de fato fez (C01, C02) vêm de votos 0–1.

---

## E11. Como reproduzir

```
cd C:\Users\mathe\Videos\clipping\app
$env:PYTHONIOENCODING='utf8'
py -3.12 ..\docs\prds\swarm-candidatos-v3\scripts_evidencia\e1_fases_por_run.py   # rodar de dentro de <campanha>\.clippia\runs
py -3.12 ..\docs\prds\swarm-candidatos-v3\scripts_evidencia\e4b_replay_com_prepare.py
py -3.12 ..\docs\prds\swarm-candidatos-v3\scripts_evidencia\e5_heuristica_teto.py
clippia --json units --campaign david-benavidez --episode benavidez   # 399 unidades (ok)
clippia --json units --campaign david-benavidez                       # sem --episode: quebra (fix (b) incompleto)
```
(Os scripts `e1`–`e3` assumem `cwd = <campanha>\.clippia\runs\20261206-012102_swarm` ou `..\runs`; `e4`/`e5`/`e6` assumem `cwd = app/`. Caminhos da campanha estão fixos no topo de cada script.)

# Swarm candidatos v3 — plano de implementação

Documento irmão de [PRD.md](PRD.md) (decisões, metas, contratos) e [EVIDENCIAS.md](EVIDENCIAS.md) (números e comandos).
Regras de execução: o agente implementador **não** roda LLM/render até a Fase 0 estar pronta (o replay offline é o ambiente de teste);
`bruto/` e `content/` ficam intocados; nenhuma flag nova muda diretório de saída; cada tarefa fecha com `clippia test` verde (exceto as 2 falhas antigas
de `test_arquitetura`: `prompt_moments_sha1` e `vendor_gsap`) e `graphify update .`.

Convenção: **T<fase>.<n>**; "Aceite" = critério verificável; "Depende" = tarefas que precisam estar prontas.
Modelo de trabalho (AGENTS.md §7): Opus aprova o desenho de cada fase antes de codar; Sonnet executa; commit só quando o usuário pedir.

---

## Fase 0 — Baseline, medição e correção dos 3 fixes (sem mudar comportamento do funil)

Objetivo: transformar "achismo" em número reproduzível a 0 requisição, e fechar os bugs que mascaram execução. **Nada da Fase 1+ começa antes.**

### T0.1 — Consolidar e testar os 3 fixes pendentes
Arquivos: `app/factories/agents/swarm/runner.py`, `cli.py`, `make.py`, `agentes/creator.py`, `agentes/rules_reviewer.py`, `app/core/paths.py`, `app/core/cliargs.py`; testes novos em `app/tests/test_swarm_runs.py`.
- (a) `find_run(new=True)`: manter o fix; **acrescentar** (1) `Campaign.new_run_dir` tolerante a colisão no mesmo segundo (sufixo `-2`), hoje `mkdir(exist_ok=False)` estoura `FileExistsError`; (2) o "run mais recente" para comandos sem `--run` passa a ser o mais recente **que tem ao menos uma fase gravada** (um `--new` vazio não esconde o run útil; ver PRD §11).
- (b) Episódio padrão: mover a resolução para **um ponto único** (`core/cliargs` ou `Campaign.transcript` via `sources.escolher`), não só `swarm/cli.py`. Hoje `clippia units --campaign david-benavidez` (sem `--episode`) ainda quebra com `FileNotFoundError` em `core/hashing.sha1_file` (reproduzido em 2026-12-07). Trocar também os usos restantes de `a.episode` cru: `cli.py` linhas ~100/164/186/224/273/299/336/367/403 (`_validate_early`) e `make.py:292` (`runner.run_graph(c, a.episode, ...)` no ramo `swarm make --ids`).
- (c) Caminhos relativos: **corrigir regressão** em `agentes/rules_reviewer.py:45-52`: `read_json(dr_spec)` agora recebe caminho relativo à campanha, a leitura falha, o `except Exception: pass` engole e `has_phases=False` ⇒ `fases_obrigatorias` (ERRO, bloqueia render) falso para todo corte ≥4 trechos e ≥40 s. Usar `make.resolve_path(c, ...)` (promover para `core/paths.Campaign.resolve_rel`) e **proibir `except Exception: pass`** nesse trecho (logar `clog.warn`). Conferir os demais consumidores de `creator.json` (`draft.spec`, `drafts[].spec`, `preflight_md`): `make.py:302`, `postpack.py`, `visual_check.py`, `interlude_designer.py`.
- Aceite: testes abaixo passam; `clippia units --campaign david-benavidez` funciona sem `--episode` com 1 live e falha listando ids com 2 lives.

Testes (nome → arrange / act / assert), todos sem rede:
1. `test_find_run_new_creates_distinct_dir` — campanha tmp com 1 run existente → `find_run(c, None, new=True)` → dir novo ≠ existente e existente intacto. **Hoje passa só com o fix**; sem ele devolvia o existente.
2. `test_find_run_new_same_second_does_not_crash` — monkeypatch `datetime.now` fixo, duas chamadas `new=True` → dois dirs distintos (hoje: `FileExistsError`).
3. `test_find_run_default_skips_empty_new_run` — runs: A (com `episode_map.json`), B vazio e mais novo → sem `--run` devolve A. **Hoje falha** (devolve B e `swarm make/post` quebram).
4. `test_find_run_name_rejects_path` — `--run ..\x`, `C:\x`, `a/b` → `SystemExit` (já existe `validate_run`; congelar).
5. `test_episode_default_single_live` — campanha tmp com 1 fonte `benavidez` → `units/find/swarm` resolvem para `benavidez.json`; `test_episode_default_two_lives_lists_ids` — 2 fontes → `SystemExit` com os 2 ids (nunca escolha silenciosa).
6. `test_episode_explicit_unknown` — `--episode xyz` → `SystemExit` com opções.
7. `test_creator_writes_relative_paths` — rascunho gravado → `spec`/`preflight_md` em `drafts[]` e `packages[].draft` são relativos, `/`-separados, sem drive.
8. `test_make_resolves_relative_and_absolute` — `resolve_path` com relativo (campanha em tmp A), absoluto antigo existente, absoluto antigo **inexistente** (pasta movida) com mesmo sufixo `cortes/C##/_fontes/...` ⇒ resolve pelo sufixo (migração de runs antigos; ver T0.4).
9. `test_rules_reviewer_has_phases_with_relative_spec` — `pk.draft.spec` relativo apontando para spec com `phases` → **nenhum** `fases_obrigatorias`. **Hoje (com o fix de creator) falha.**
10. `test_rules_reviewer_unreadable_spec_is_loud` — spec ilegível → achado `spec_ilegivel` (AVISO), nunca silêncio.
11. `test_campaign_moved_folder_roundtrip` — gerar creator.json em tmp A, `shutil.move` para tmp B, `make.resolve_path` ainda acha os rascunhos.

### T0.2 — Replay offline do swarm (o harness que torna tudo mensurável)
Arquivos: novo `app/factories/agents/swarm/replay.py`; subcomando `clippia swarm replay` em `cli.py`; fixtures em `app/tests/golden/swarm_benavidez/` (units + episode_map + as 3 respostas cruas do finder + as 2 do critic; copiadas de `.clippia/cache/llm/_cache_bak_20261207-012825/`, ids `1b86bb39`, `d0f396a0`, `20cc7a40`, `58811236`, `d05d7fee`, `c87352b1`, `f7b04529`; texto da transcrição é de episódio público; manter só o necessário, < 400 KB).
- `replay`: `LLMClient` com transporte que **só lê** cache/fixture e levanta `ReplayMiss` se faltar (0 requisição por construção; orçamento nem é tocado).
- Executa `moment_finder.prepare+ingest+pregate+cluster` e `critic` (parte código) sobre respostas congeladas e imprime o funil por fase (T0.3).
- Aceite: com o código de hoje reproduz `15` votos válidos (ultra 3, lightning 3, superVL 9) — número medido em 2026-12-07 (EVIDENCIAS §E4); teste `test_replay_funnel_golden` trava esses números e quebra em qualquer mudança de código que os altere sem atualizar o golden de propósito.

### T0.3 — `clippia swarm metrics` (métricas do PRD §6, 0 requisição)
Arquivos: novo `agentes/metrics.py` (função pura `compute(run_dir, units, chapters, gold)`) + CLI; schema `swarm_metrics/1` em `core/schemas.py`; grava `runs/<run>/metrics.json`.
- Campos: funil por fase (entrada/saída/descartes por motivo), cobertura temporal e por capítulo (YouTube + `episode_map`), diversidade (tema/pessoa/gancho/duração; §6 do PRD), `exec` por fase (`fresh|cache_hit|mixed`, `net_requests`, `cache_hits`, `wall_s_real`, `wall_s_origin`), `recall` vs gold (se `avaliacao/gold.json` existir).
- Aceite: roda sobre o run `20261206-012102_swarm` e reproduz as tabelas de EVIDENCIAS §E2–E3 (teste golden com tolerância 0).

### T0.4 — Manifesto de run e semântica de execução (PRD §11)
Arquivos: `runner.py` (grava `run.json` `swarm_run/1`; `ph["exec"]`), `core/llm_client.py` + `core/llm_cache.py` (guardar `latency_s`/`origin_ts` no cache; devolver em `LLMResult`), `agentes/common.py` (`Ctx.calls[].cache_origin`), `cli.py` (`swarm run --fresh`, `swarm status` mostra `exec`/`cache_hit`).
- `--fresh`: namespace de cache novo para o run (`cache/llm/ns-<run_id>/`), em vez de mover pastas à mão (o `_cache_bak_20261207-012825` mostra que hoje o usuário faz isso manualmente). Nunca apaga cache.
- `swarm_phase/1` → `swarm_phase/2` com `exec`, `net_requests`, `cache_hits`, `wall_s_real`, `wall_s_origin`; leitor aceita `/1` (preenche `exec: "desconhecido"`).
- Migração: `swarm migrate-paths --run R --dry-run` (default dry-run) reescreve caminhos absolutos de runs antigos para relativos; precisa de `--apply` explícito do usuário.
- Aceite: um `swarm run` sobre run com 100% cache imprime `cache_hit (0 req, origem <run>@<data>, custo original 517 s)`, nunca "concluída em 0,9 s" sem contexto.

---

## Fase 1 — Integridade da entrada (barata, maior alavanca isolada)

### T1.1 — `transcript_health` (código puro, sem LLM)
Arquivos: novo `app/core/transcript_health.py`; chamado por `swarm run` (pré-voo do swarm), `clippia status` e `clippia doctor`; testes `test_transcript_health.py`.
- Calcula por minuto: segundos de fala, lacunas ≥ 6 s, repetições (razão de tokens únicos < 0,45), e — quando existe `transcricao/audio/<ep>.wav` — RMS das lacunas (reaproveitar `moments/signals.py`).
- Classifica lacuna como `silencio` (RMS ≥ 8 dB abaixo da fala) ou `fala_perdida` (RMS ≈ fala). Em `david-benavidez`: 191 s em 10 lacunas ≥ 6 s, todas com RMS entre −22,1 e −25,1 dBFS contra −23,4 dBFS da fala ⇒ `fala_perdida`; 2 unidades alucinadas (`u0129`, `u0133`: "David Benavidez, Zurdo Ramirez, Opeta" repetido).
- Gate: `ERRO` se `fala_perdida` ≥ 5 % da duração ou ≥ 1 capítulo (YouTube) com < 40 % de fala; `AVISO` acima de 2 %. ERRO bloqueia `swarm run` (override `--ignore-transcript-health` só com decisão explícita registrada no run).
- Aceite: teste com fixture sintética (wav 60 s: 20 s fala, 15 s fala não transcrita, 25 s silêncio) classifica certo; sobre Benavidez dá `ERRO` e lista as janelas 334–379, 394–437, 441–456, 528–557.

### T1.2 — `clippia transcribe --repair-gaps`
Arquivos: `app/factories/transcribe/transcribe.py`, `cli.py`.
- Re-transcreve **só** as janelas `fala_perdida` (±5 s) com `vad_filter=False`, `condition_on_previous_text=False`, `beam_size=5`, mesmo `initial_prompt`; mescla no JSON preservando ids; guarda `benavidez.v1.json` (backup) e grava atômico (`.tmp` + rename). Regera `units` (hash muda ⇒ fases do swarm refazem pelo `units_sha1`, comportamento já existente).
- Pedir OK do usuário antes de `--apply` (AGENTS.md: não sobrescrever artefato sem confirmação); sem `--apply` só escreve `transcricao/<ep>.repair.preview.json` e mostra diff de texto.
- Aceite: ≥ 80 % dos 191 s de lacunas recebem texto com ≥ 2,3 palavras/s (fala normal do episódio: 5284 palavras / 1220 s ≈ 4,3 palavras/s na parte falada); unidades alucinadas somem; revisão humana de 3 janelas no LosslessCut.

### T1.3 — Capítulos externos como estrutura (fonte barata de cobertura)
Arquivos: `app/factories/sources/` (ler `chapters` de `.clippia/yt_raw.json`, utf-16 hoje — tratar BOM), novo `core/chapters.py` com `load(c, ep) -> [{title,start,end}]` (YouTube → `episode_map` → janelas fixas de 120 s, nessa ordem).
- Aceite: `chapters.load` devolve os 20 capítulos do Benavidez; teste do fallback sem `yt_raw.json`.

---

## Fase 2 — Geração de candidatos v3 (o núcleo)

### T2.1 — Pool determinístico (`agentes/pool_seed.py`, 0 requisição)
- Reusa `moments/heuristic.find_moments` (top 25 em 1,4 s ⇒ 17/20 capítulos; sem teto de janela 25-60 s) + conserto do `pregate`. Entrega `seed/1`: janelas com `ch_id`, `score`, `heat`, `retention`.
- Aceite: ≥ 22 sementes não sobrepostas no Benavidez; cobertura ≥ 85 % dos capítulos com fala; tempo < 5 s.

### T2.2 — `candidate_pool` (LLM por capítulo/janela, paralelo)
Arquivos: novo `agentes/candidate_pool.py` (substitui `moment_finder` no grafo `swarm.json` v2; o antigo fica como `moment_finder` legado para replay), prompt `app/prompts/moment_finder_v4.md`, `swarm.json` (nova fase `candidate_pool`, `schema swarm/2`), `routing.json` (capacidade `moments_window`).
- Janelas por capítulo (YouTube/`episode_map`) com 15 s de sobreposição; ≤ 4 000 tokens de entrada cada; **quota por janela** (ver PRD §8.2); N votantes só para janelas de alto valor (segunda passada), não 3 em tudo.
- Paralelismo `ThreadPoolExecutor(max_workers=4)`, 1 requisição por janela; falha de janela não derruba as outras.
- Aceite (medido por `swarm metrics`, no replay e depois ao vivo): ≥ 22 candidatos brutos distintos (≥ 10/10 min), ≥ 85 % dos capítulos com fala cobertos, ≥ 4 temas/pessoas distintos por quartil, parede ≤ 8 min (NVIDIA) com `--session-limit` ≤ 30.

### T2.3 — Fusão, dedupe e seleção com diversidade (`agentes/pool_merge.py`, código puro)
- Cluster por história (Jaccard das unidades tocadas ≥ 0,5, como hoje) **mantendo variantes**; escolha por MMR (relevância − similaridade); piso por capítulo; reserva de ≥ 1 cold open "Canelo/Fury-Joshua/Usyk/Jake Paul/GGG" (nomes do título do vídeo) — configurável em `campanha.json.swarm.must_cover`.
- Aceite: 0 pares com sobreposição > 50 %; diversidade pelo índice do PRD §6.3 ≥ 0,7.

### T2.4 — Votação/ranking calibrados
- Voto deixa de ser "nº de modelos que concordam" entre 3 modelos da mesma família; passa a `consenso = #variantes independentes (modelo, janela, heurística)` + sinal acústico (`signals`) + retenção. Documentar que voto de 1 modelo NVIDIA ≠ voto independente.

---

## Fase 3 — Crítico, fit e reparo

### T3.1 — Crítico em lotes paralelos e rubrica binária
Arquivos: `agentes/critic.py`, `prompts/critic_v4.md`, `arbiter_v4.md`.
- Lotes de 5 em paralelo; veredito `ok|reparar|rejeitar` com **código do defeito** e `adjust_struct` obrigatório quando `reparar`; árbitro só nos contestados (crítico ≠ regra de código). Hoje: 16/18 `ajustar` (15 do crítico + 1 rebaixado pelo código), 2 aprovados, 14/18 com `adjust_struct`.
- Aceite: taxa `ok` após reparo automático ≥ 40 % dos candidatos; wall do crítico ≤ 4 min.

### T3.2 — Laço de reparo em código (`agentes/repair.py`)
- A fase `fit` já aplica `adjust_struct` (`pregate.apply_adjust`) e reverte se a duração quebra; o que **falta** é revalidar o resultado: os riscos do critic são calculados **antes** do fit (`critic.py:161`) e o `rules_reviewer` os reaproveita velhos (k001, k002, k003, k008, k009 mudaram de corte). Este módulo reaplica `adjust_struct`, **recalcula** `pregate`+`compliance` sobre o momento pós-fit, registra `antes/depois` e só então promove (máx. 2 voltas). Aceite: nenhum risco "fantasma" (risco listado que não existe mais no texto final) no replay.

---

## Fase 4 — Pacotes, revisão e gates

### T4.1 — Creator por candidato, paralelo, saída pequena
Arquivos: `agentes/creator.py` (hoje 749 linhas, 1 requisição de 29 536 tokens de saída e 768 s), `prompts/creator_v4.md`.
- 1 requisição por candidato (≤ 3 000 tokens de saída), `max_workers=4`, 1 retry com a lista de erros do validador; descartes com motivo estruturado. Aceite: ≥ 70 % dos candidatos que entram viram pacote completo; wall ≤ 6 min para 20 candidatos.

### T4.2 — `rules_reviewer` consultivo e sem duplicar o código
Arquivos: `agentes/rules_reviewer.py`, `compliance_check.py`, `pregate.py`.
- **Causa exata dos 11/13 bloqueios:** `rules_reviewer.py:20` grava **todo** risco do critic com `source=="codigo"` como `nivel: "ERRO"` e `rules_reviewer.py:123` faz `bloq = any(source=="codigo" and nivel=="ERRO")`. Isso contradiz a decisão do usuário "anotação, nunca veto" (`critic.py:2-3`, ARCHITECTURE "seleção v3"). Corrigir: risco herdado do critic entra como `ANOTACAO` (não ERRO); só ERRO do **pré-voo do rascunho** (`preflight`) ou do `compliance_check` recalculado pós-fit bloqueia.
- Deduplicar achados de código entre si por `(code, where, uid)` (hoje o mesmo `pronome_sem_referente` entra até 3× — critic, pré-voo, compliance — em 7 candidatos; o `merge` só deduplica IA×código). `bloqueia_render` hoje **não tem leitor** (grep): ligar ao `make` ou remover.
- Reparo antes de bloqueio: `pronome_sem_referente` → `overlay` com o nome (código) e **re-rodar** o pré-voo.
- Aceite: no replay do `creator.json` atual, bloqueio ≤ 40 %; nenhum bloqueio sem ERRO de pré-voo correspondente; teste `test_rules_nao_bloqueia_por_anotacao_do_critic`.

---

## Fase 5 — Custo, latência e robustez

### T5.1 — Controle de raciocínio por capacidade
Arquivos: `core/llm_client.py` (parâmetro de payload por provedor), `routing.json` (`reasoning: "off"|"low"|"default"` por capacidade; `max_tokens` realista).
- Medido: 85–95 % dos tokens de saída das chamadas são raciocínio oculto (estimativa ~4 caracteres/token; EVIDENCIAS §E6). Verificar com `clippia llm-ping` (1 chamada, autorizada pelo usuário) se o provedor aceita desligar/limitar raciocínio; se não aceitar, preferir modelos sem raciocínio para extração.
- Aceite: p50 por requisição de janela ≤ 45 s.

### T5.2 — Orçamento de requisições e circuit breaker por fase
- `--request-budget` por fase (`candidate_pool` ≤ 30, `critic` ≤ 8, `creator` ≤ 24, `rules` ≤ 6), parada limpa com `status: budget_exhausted` e retomada; timeout por requisição 120 s (hoje 300 s para tudo) com retry 1×.

---

## Fase 6 — Avaliação cega e gold

### T6.1 — `avaliacao/gold.json` + `swarm gold`
- Formato em PRD §7; `swarm gold build` (0 req) gera o questionário de 40 janelas estratificadas (texto + tempos) para o usuário marcar `postaria|talvez|nao`; `swarm gold score --run R` calcula recall/precisão.
- Aceite: usuário rotulou ≥ 40 janelas; relatório compara v2 (hoje) × v3.

### T6.2 — Teste cego sobre o MP4 (já previsto em ARCHITECTURE "Pensar como clipper")
- `clippia blind` sobre os MP4 renderizados, não sobre intervalos de história; meta de aprovação do PRD §6.

---

## Definição de pronto (por fase e geral)
- Fase 0: replay reproduz o funil de hoje; 11 testes novos verdes; `swarm metrics` roda; semântica de cache documentada em `app/ARCHITECTURE.md`.
- Fase 1: Benavidez reprocessado sem `fala_perdida` (após OK do usuário); 0 requisição gasta.
- Fase 2: no **replay + 1 execução ao vivo autorizada** (≤ 30 requisições), metas de candidatos/cobertura/diversidade do PRD §6 atendidas; `swarm metrics` publicado em `runs/<run>/metrics.json`.
- Fases 3–4: ≥ 6 clipes **entregáveis** (pré-voo 0 ERRO + renderizado + `clip-score` na meta + aval do usuário) no Benavidez; nada renderizado/postado sem `/clip-preflight` e OK do usuário.
- Geral: tempo de parede ponta a ponta (sem render) ≤ 25 min na NVIDIA free; custo ≤ 90 requisições por episódio de 25 min.

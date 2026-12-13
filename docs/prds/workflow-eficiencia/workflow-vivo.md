# Workflow vivo — caminho único até moments (plano operacional)

**Para que serve:** documento de trabalho durante testes de campanha real. O usuário e os subagentes registram aqui cada bug achado ao rodar `clippia workflow run`, a correção, o teste que cobre e o tempo gasto por fase. O plano estável fica em `plano-implementacao.md` (rev. 4); os critérios em `gates.md`; o porquê em `prd.md`.
**Prioridade 1:** `clippia workflow run --campaign <c>` vai de "fonte declarada" até `documentos/moments.md` num comando só, confiável e rápido. **Prioridade 2:** `clippia workflow make <ids>` (sem render) e `workflow status` com o próximo comando já preenchido.
**Criado:** 2026-12-13, com os bugs achados lendo o código e os logs (`.cache/clippia/`). Linhas citadas são do topo da pilha (`feat/edit-recipes-effects`, commit `6a85b3d`).

---

## 1. Como usar (protocolo de rodada)

Uma **rodada** = uma tentativa de levar um episódio até `moments.md` (ou, na prioridade 2, de `moments.md` até a prova).

1. **Antes:** `clippia workflow status --campaign <c> [--episode <e>]`. Anote no §6 (cronômetro) a hora de início e o estado.
2. **Rodar:** `clippia workflow run --campaign <c> [--episode <e>]` **em background** (transcrição leva 25–76 min; ferramenta de agente tem timeout de 10 min). Sem `--compact` enquanto o WV-07 estiver aberto, senão nada aparece até o fim. Acompanhe com `workflow status` e pelo `.cache/clippia/<comando>-<ts>.jsonl` do filho.
3. **Ao falhar:**
   1. Copie a última linha `FALHOU em '<fase>' (exit N); comando: ...` e o motivo (no `.jsonl` do comando filho; enquanto o WV-06 estiver aberto, o motivo só aparece na saída do terminal).
   2. Registre na tabela do §3: próximo id livre (`WV-NN`), fase, sintoma, comando que reproduz (o menor possível, de preferência o comando filho sozinho), quem pegou. Status `aberto`.
   3. Ache a causa raiz (`graphify query` antes de grep). Preencha causa e arquivo:linha.
   4. Se a correção cabe num item pequeno: crie o item na fila (§4) com arquivos exatos. Se colide com um item em andamento na mesma faixa, espere ou junte ao item existente.
   5. Corrigir **com teste** que reproduz o bug sem rede/ffmpeg/LLM (falha antes, passa depois). Status `em correção` -> `corrigido` quando o teste passa e `clippia test` está verde.
   6. **Rerodar** o mesmo `workflow run`. Ele deve retomar de onde parou (fases prontas são puladas). Passou da fase -> status `verificado` (com a data da rodada).
4. **Ao terminar a rodada:** preencha o §6 (minutos de máquina por fase, minutos humanos presentes, comandos digitados, comandos com erro) e uma linha no §8 (registro).
5. **Nunca, em rodada nenhuma:** rodar `clip-review`, `gatilhos-approve`, `post-send --confirm`, render sem OK; `swarm run --fresh` sem OK; escrever em `bruto/` fora do download pedido; editar `.clippia/` à mão; apagar arquivo; ler/imprimir `.env`.

Status possíveis: `aberto` · `em correção` · `corrigido` (teste verde) · `verificado` (passou numa rodada real) · `não reproduz` · `adiado` (com motivo).

---

## 2. Desenho × código hoje (lacunas)

| # | Desenho desejado | Hoje | Bugs | Fase do plano |
|---|---|---|---|---|
| L1 | `workflow run` começa no download | fase `download` manual com `<URL>` literal (`app/factories/workflow/fases.json:5`); `fontes.yaml` sem URL (`app/core/sources.py:39-59`) | WV-02 | F1.2 |
| L2 | transcrição roda sozinha a partir do vídeo | `transcribe` exige `transcricao/audio/<ep>.wav` e nada o cria (`app/factories/transcribe/cli.py:33,74-80`) | WV-01, WV-08 | F1.1 |
| L3 | caminho até `moments` sem fase fantasma e por episódio | `units` com `gera: []` (`fases.json:7`); `transcribe` depende de `bruto/*` (`fases.json:6`) | WV-03, WV-04 | F1.3 |
| L4 | um comando, rápido | swarm em até 5 subprocessos (`fases.json:8-12`) | WV-05 | F1.3 |
| L5 | dá para ver o que está acontecendo e quanto levou | sem `PYTHONUNBUFFERED` no filho (`app/factories/workflow/cli.py:54-59`); `--compact` captura até o fim (`app/cli/output.py:115-117`); `workflow-*.jsonl` só com `FIM`; `FIM` de erro sem motivo (`output.py:104-112,137`) | WV-06, WV-07 | F0.2, F1.4 |
| L6 | `workflow make <ids>` posicional, com prova e pacote, sem render | existe `workflow make --ids` (obrigatório), sem prova, sem pacote (`workflow/cli.py:129-131,146-147`); `swarm make` sem `--contact-sheet` (`app/factories/agents/swarm/cli.py:759-766`) | — | F2.1-F2.3 |
| L7 | `status` com próximo comando preenchido | apelido em vez do nome resolvido, `<URL>`/`<ids>`, `próximo` = `gatilhos-approve` sem `--run` ou `swarm make` cru (`workflow/cli.py:41,68-69,86-87`; `fases.json:13-14`); fases por clipe por glob da campanha (`fases.json:15-20`) | WV-10, WV-11 | F2.4 |
| L8 | `clip-score`/`clip-audit` dentro das fases; `gatilhos-draft` avulso 1×/campanha **fora** do `workflow run` (rev. 5) | `gatilhos-draft` não é fase; `clip-score` roda no `make` com render (`swarm/make.py:490`); `clip-audit` nunca | WV-14 | F3, F4.3 |
| L9 | só `clip-review` e `gatilhos-approve` com o humano | `BLOQUEADOS` correto (`workflow/cli.py:7`); `render` também bloqueado sem `--render` | — | manter |

O caminho até `moments` **nunca rodou inteiro pelo `workflow`**: maior `wall_s` de `workflow-*.jsonl` entre 10/12 e 13/12 = 58 s (nenhuma execução cobriu transcrição + swarm).

---

## 3. Bugs

Severidade: **crítica** = impede chegar a `moments.md` com 1 comando · **alta** = obriga comando extra ou esconde a causa · **média** = custo/confusão com contorno · **baixa** = qualidade. `[H]` = hipótese a confirmar na rodada real.

| id | sev. | fase do pipeline | sintoma | comando que reproduz | causa raiz | arquivo | status | teste que cobre | quem pegou |
|---|---|---|---|---|---|---|---|---|---|
| WV-01 | crítica | WAV / transcribe | campanha nova: fase `transcribe` sai com "wav não encontrado" (2 `transcribe` com erro em 0,008 s em 2026-12-11 15:02–15:03, sem motivo no log) | `clippia transcribe --campaign <c>` com só `bruto/raw.mp4` | nenhum código extrai `transcricao/audio/<ep>.wav` de `bruto/`; era passo manual | `app/factories/transcribe/cli.py:33,74-80` | aberto | (V-03) `test_transcribe_audio.py` | Opus, leitura de código, 2026-12-13 |
| WV-02 | crítica | download | `workflow run` para na 1ª fase com comando `--url <URL>` literal; depois do download, pede para colar YAML à mão | `clippia workflow run --campaign <c>` sem nada em `bruto/` | fase `download` manual; `fontes.yaml` não tem `url`; `download-episode --url` obrigatório | `fases.json:5`; `app/core/sources.py:18-23,39-59`; `app/factories/download/cli.py:11,31` | aberto (depende da Q9) | (V-04) `test_sources_url.py` | Opus, 2026-12-13 |
| WV-03 | alta | units | `workflow status` sugere `clippia units ...` com tudo pronto depois (medido em `sean-omalley`, 2026-12-13); `run` roda `units` toda vez | `clippia workflow status --campaign sean-omalley` | fase com `gera: []` = "não detectável"; a fase é redundante: o swarm chama `units_for` sozinho | `fases.json:7`; `workflow/cli.py:31-32`; `app/factories/agents/swarm/runner.py:268-269,290-295` | aberto | (V-07) `test_workflow.py` | Opus, 2026-12-13 |
| WV-04 | média | transcribe | arquivo novo em `bruto/` (2ª live, `.llc`) marca a transcrição de **todos** os episódios como desatualizada -> `run` retranscreve [H: blocos em cache por sha1 do WAV reduzem o custo] | `workflow status` depois de baixar a 2ª live | `precisa: ["bruto/*"]` não é por episódio | `fases.json:6`; `workflow/cli.py:36-38` | aberto | (V-07) `test_workflow.py` | Opus, 2026-12-13 |
| WV-05 | baixa | swarm | até 5 subprocessos `swarm run --until X`, cada um validando chave e montando cliente LLM [E: segundos cada] | `clippia workflow run` com transcrição pronta e sem run do swarm | uma fase do `fases.json` por fase do grafo do swarm | `fases.json:8-12`; `workflow/cli.py:94-106` | aberto | (V-07) `test_workflow.py` | Opus, 2026-12-13 |
| WV-06 | alta | todas | `FIM status=erro` sem motivo nem argv; `.log` de `workflow`/`transcribe`/`units` com erro tem 0 byte (5 `workflow` com erro em 10–12/12 sem causa) | qualquer comando que sai com `SystemExit("...")` | `executar` não grava `str(e)` nem `argv` no `FIM` | `app/cli/output.py:104-112,137` | aberto | (V-01) `test_log.py::TestFimComMotivo` | Opus, 2026-12-13 |
| WV-07 | alta | todas (orquestração) | durante `workflow run` não se vê progresso [H: saída do filho em blocos de 8 KB]; em `--compact`, nada até o fim; o `workflow-*.jsonl` só tem `FIM` (`"eventos": 0`), sem tempo por fase | `clippia --compact workflow run --campaign <c>` | `Popen` sem `PYTHONUNBUFFERED`; captura do modo compacto; `_roda` não grava `STEP` | `workflow/cli.py:54-67`; `app/cli/output.py:115-117` | aberto | (V-07) `test_workflow.py` | Opus, 2026-12-13 |
| WV-08 | média | transcribe | mensagem de WAV ausente manda criar `transcricao/audio/episodio.wav` quando o episódio efetivo é outro (ex.: `raw`) | `clippia transcribe --campaign <c>` sem WAV | usa `a.episode` (bruto do argparse) em vez do episódio efetivo | `app/factories/transcribe/cli.py:77-78` | aberto | (V-03) `test_transcribe_audio.py` | Opus, 2026-12-13 |
| WV-09 | média | todas (orquestração) | `workflow ... ` sem `--campaign` não falha no argparse; o comando sugerido perde `--campaign` [H: `Campaign.find("")` cai na busca por sufixo em todas as raízes] | `clippia workflow status` | `--campaign` com padrão `""`; `_argv` remove flag com valor vazio | `workflow/cli.py:141,48-49`; `app/core/paths.py:99-126` | aberto | (V-07) `test_workflow.py` | Opus, 2026-12-13 |
| WV-10 | média | status | `próximo` mostra apelido digitado, `<URL>`, `<ids>`; depois de `moments` aponta `gatilhos-approve` sem `--run` (4 erros na sessão do C003) e `swarm make` em vez de `workflow make` | `clippia workflow status --campaign <apelido>` | `_mostra` usa `a.campaign`; `fases.json:13` sem `--run`; `clip_json` com comando do swarm | `workflow/cli.py:41,68-69,86-87`; `fases.json:13-14` | aberto | (V-10) `test_workflow.py` | Opus, 2026-12-13 |
| WV-11 | média | status (por clipe) | `sean-omalley`: `clip_json` "pronta" e `broll`/`preflight` "manual" ao mesmo tempo; estado sem sentido por clipe | `clippia workflow status --campaign sean-omalley` | fases por clipe avaliadas por glob da campanha inteira (`cortes/**/...`) | `fases.json:15-20`; `workflow/cli.py:23-39` | aberto | (V-10) `test_workflow.py` | Opus, 2026-12-13 |
| WV-12 | alta (bloqueia implementação) | — (código) | qualquer mudança em `workflow/cli.py` quebra `test_g97` | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_workflow.py"` depois de +3 linhas | `cli.py` tem 148 linhas; teste limita a 150 | `app/tests/test_workflow.py:180-183` | aberto | (V-05) `test_workflow.py::test_g97` | Opus, 2026-12-13 |
| WV-13 | baixa | transcribe | `workflow` não passa nomes ao Whisper; nomes errados chegam ao swarm e à legenda | `fases.json:6` | comando da fase sem `--hotwords`; não há fonte de nomes declarada | `fases.json:6`; `transcribe/cli.py:96` | **fora de escopo** (PRD §3/D12, rev. 5; era Q12, encerrada sem RF/gate) | — (sem gate; bench da F7 usa `--hotwords` manual) | Opus, 2026-12-13 |
| WV-14 | baixa | make (depois do render) | `clip-audit` (pré-voo + score + spec em `errors/1`, alimenta o `find`) nunca roda dentro de fase | `clippia workflow make ... --render` | `make_ids` chama só `score_fn` | `app/factories/agents/swarm/make.py:490` | aberto | (V-12) `test_swarm_make_simple_plus.py` | Opus, 2026-12-13 |
| WV-15 | média | CI | CI do PR #1 vermelho: `ModuleNotFoundError: numpy` (ex.: `test_advanced`) e `KeyError: 'itens'` em `test_asset_resolve` | `gh pr checks 1` | runner do CI sem dependências; `test_asset_resolve` provavelmente depende de código do PR #2 [H] | `.github/workflows/*` (a confirmar); `app/tests/test_asset_resolve.py` | aberto | — | Opus, 2026-12-13 |
| WV-16 | média [H] | download (2 lives) | 2ª live baixada não tem nome livre: `tipo: download` exige `raw.mp4` e o download não sobrescreve | `download-episode` para a 2ª live | nome canônico único por tipo | `app/factories/download/episode.py:24`; `app/core/sources.py:52-58` | a verificar (depende da campanha) | — | Opus, 2026-12-13 |
| WV-17 | baixa [H] | download | `campaign-init` pode deixar algo em `bruto/` e a fase `download` (`gera: bruto/*`) se dá por pronta sem vídeo | `clippia campaign-init ...` + `workflow status` | `gera` genérico | `fases.json:5`; `app/factories/campaign/cli.py:84-118` | a verificar (se a campanha for nova) | — | Opus, 2026-12-13 |

---

## 4. Fila para subagentes Sonnet

Cada item: escopo pequeno, **só** os arquivos listados, teste focado, critério de aceite. O subagente lê `AGENTS.md`, o passo citado em `plano-implementacao.md` e a linha do bug no §3; roda `graphify query` antes de buscar; não faz commit; reporta feito/falhou/pulado/risco.

### 4.1 Faixas de arquivo (quem pode tocar o quê)

| Faixa | Arquivos (exclusivos da faixa) |
|---|---|
| L (log) | `app/cli/output.py`, `app/tests/test_log.py` |
| M (métrica) | `docs/planejamento/_tools/lead_time.py` (novo) |
| T (transcrição) | `app/factories/transcribe/cli.py`, `app/factories/transcribe/audio.py` (novo), `app/tests/test_transcribe_audio.py` (novo) |
| D (download/fontes) | `app/core/sources.py`, `app/factories/download/cli.py`, `app/factories/download/episode.py`, `app/tests/test_sources_url.py` (novo) |
| W (workflow) | `app/factories/workflow/cli.py`, `app/factories/workflow/fases.py` (novo), `app/factories/workflow/fases.json`, `app/tests/test_workflow.py`, seção "Orquestrador `clippia workflow`" de `app/ARCHITECTURE.md` |
| G (gatilhos) | `app/factories/effects/cli.py`, `app/tests/test_effects_gatilhos.py`, `app/core/gatilhos_runs.py` (novo: `ultimo_rascunho_gatilhos(c)`) |
| S (swarm make) | `app/factories/agents/swarm/make.py`, `app/factories/agents/swarm/cli.py`, `app/tests/test_swarm_make_simple_plus.py`, `app/tests/test_swarm_resultado.py` (novo) |
| A1 (índice B-roll) | `app/factories/edit/broll_reuse.py`, `app/tests/test_broll_reuse.py` |
| A2 (reúso de asset) | `app/factories/download/asset.py`, `app/tests/test_download_reuso.py` (novo) |

Arquivos de ninguém (só o coordenador): `graphify-out/*`, `docs/prds/workflow-eficiencia/progresso.md`, as seções §2, §5, §6, §7 e §8 deste arquivo, `docs/planejamento/AGENTS.md`, `docs/prds/prds.resumo.md`. Subagente altera **só a própria linha** nas tabelas do §3 e do §4.2 (status e teste).

### 4.2 Itens

| item | faixa | plano | fecha | depende de | pode começar já? | aceite | comando de teste |
|---|---|---|---|---|---|---|---|
| V-01 motivo no `FIM` | L | F0.2 | WV-06 | — (base: topo da pilha; PR #1 toca `output.py`) | **sim** | G0.2 | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_log.py"` |
| V-02 `lead_time.py` | M | F0.3 | — | — (`--fases` só depois de V-07) | **sim** | G0.3 | `py -3.12 -X utf8 docs/planejamento/_tools/lead_time.py --sessoes --desde 2026-12-12` |
| V-03 WAV automático + mensagem | T | F1.1 | WV-01, WV-08 | — | **sim** | G1.1 | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_transcribe_audio.py"` |
| V-04 URL em `fontes.yaml` | D | F1.2 | WV-02 | **Q9** | não (decisão) | G1.2 | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_sources_url.py"` |
| V-05 dividir `workflow/cli.py` | W | F1.0 | WV-12 | — | **sim** (é o único item W liberado) | G1.0 | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_workflow.py"` |
| V-06 `gatilhos-draft` robusto + `core/gatilhos_runs.py` | G | F3.1 (+ helper da F2.4) | P3/P4 do PRD | — (base: topo da pilha; PR #4 toca `effects/cli.py`) | **sim** | G3.1 | `cd app; py -3.12 -X utf8 -m unittest discover -s tests -p "test_effects_gatilhos.py"` |
| V-07 fases por episódio, sem `units`, swarm 1x, progresso/cronômetro, `--campaign` obrigatório | W | F1.3, F1.4, F1.5 | WV-03, 04, 05, 07, 09 | V-05 | não | G1.3-G1.5 | `... -p "test_workflow.py"` |
| V-08 teste "campanha do zero" | W | F1.6 | prova da F1 | V-07, V-03 (contrato), V-04 (ou Q9 = B) | não | G1.6 | `... -p "test_workflow.py"` |
| V-09 prova no `make_ids` + `swarm make --contact-sheet` | S | F2.1, F2.2 | P6 do PRD | — | **sim** | G2.1-G2.3 | `... -p "test_swarm_make_simple_plus.py"` |
| V-10 `make <ids>` posicional + status com comando pronto | W | F2.3, F2.4 | WV-10, WV-11 | V-07, V-06 (helper), V-09 (flag existe) | não | G2.4-G2.7 | `... -p "test_workflow.py"` |
| V-11 `gatilhos-draft` fora do run (sem fase; teste do "0 subprocesso") | W | F3.2 (rev. 5) | P5 do PRD | V-06, V-10 | não | G3.2 | `... -p "test_workflow.py"` |
| V-12 pacote de revisão + `clip-audit` no make | S | F4.1, F4.3 | P7, WV-14 | V-09, V-06 (helper) | não | G4.1-G4.4, G4.6 | `... -p "test_swarm_resultado.py"` e `... -p "test_swarm_make_simple_plus.py"` |
| V-13 status/make mostram o pacote | W | F4.2 | — | V-12, V-10 | não | G4.5 | `... -p "test_workflow.py"` |
| V-14 cache do `make_ids` | S | F5 | P9 | V-12 | não | G5 | `... -p "test_swarm_make_simple_plus.py"` |
| V-15 `build_index` lê `item.visual` | A1 | F6.1 | P11 | — (base: topo da pilha; PR #4 toca `broll_reuse.py`) | **sim** | G6.3, G6.4 | `... -p "test_broll_reuse.py"` |
| V-16 `download-asset` reusa do manifesto | A2 | F6.2 | P10 | — | **sim** | G6.1, G6.2 | `... -p "test_download_reuso.py"` |
| V-17 hotwords no workflow | — | — | WV-13 | — | **não — fora de escopo (rev. 5, PRD §3/D12)** | nenhum (sem RF/gate) | — |
| V-18 CI do PR #1 verde | (infra) | — | WV-15 | decisão do usuário sobre a pilha (Q11) | não (decisão) | `gh pr checks 1` verde | — |

**Liberados em paralelo agora, sem colisão de arquivo:** V-01 (L), V-02 (M), V-03 (T), V-05 (W), V-06 (G), V-09 (S), V-15 (A1), V-16 (A2) — oito faixas disjuntas. Depois, a faixa W vira fila única: V-07 -> V-08 -> V-10 -> V-11 -> V-13; a faixa S: V-09 -> V-12 -> V-14.

---

## 5. Regras de paralelismo

1. **Um subagente = um item = uma faixa.** Nunca dois itens da mesma faixa ao mesmo tempo, mesmo que pareçam tocar funções diferentes do arquivo.
2. **Isolamento:** cada subagente roda em worktree próprio (`isolation: "worktree"`) criado a partir do **topo da pilha** (`feat/edit-recipes-effects`) enquanto os PRs #1-#4 não forem mergeados; depois, a partir de `main`. **[Recomendação provisória — a base definitiva depende da Q11, pendente.]**
3. **Só os arquivos da faixa.** Precisou de outro arquivo -> pare e reporte; o coordenador cria item novo ou muda a faixa. Função compartilhada entre faixas vai para `app/core/` num arquivo novo, de dono único (ex.: `core/gatilhos_runs.py`, dono G).
4. **Sem `graphify update .` dentro do worktree** e sem tocar `graphify-out/`: o coordenador regenera o grafo depois de cada merge (evita conflito no `graph.json` inteiro).
5. **Rebase antes do merge:** `git rebase` sobre a base atual, `clippia test` verde no worktree rebaseado, só então o coordenador integra. Conflito -> o subagente da faixa resolve, nunca o de outra faixa.
6. **Ordem de integração:** quem destrava mais itens primeiro (V-05 e V-06 antes de V-09/V-03, porque V-07, V-10, V-12 dependem deles).
7. **Sem commit pelo subagente** (regra do projeto): entrega diff no worktree + relatório; commit só com OK do usuário.
8. **Teste antes de "corrigido":** o teste novo falha no código antigo e passa no novo; `clippia test` inteiro verde.

---

## 6. Cronômetro por fase (medir o ganho)

Preencher a cada rodada. **Máquina** = `wall_s` do `.jsonl` do comando (depois de V-07: `lead_time.py --fases`). **Humano** = minutos em que o usuário precisou estar presente (decidir, digitar, esperar olhando). **Comandos** = digitados pelo humano/agente, incluindo os com erro.

| Fase | Comando (desenho) | Baseline C003 (12/12) máquina / humano / comandos (erros) | Rodada 1 máquina | Rodada 1 humano | Rodada 1 comandos (erros) | Notas |
|---|---|---|---:|---:|---|---|
| Declarar fonte | editar `documentos/fontes.yaml` | — | 0 | | | 1x por live |
| Download | (dentro do `workflow run`) | não medido | | | | |
| WAV 16 kHz | (dentro do `transcribe`) | manual, não medido | | | | |
| Transcrição | (dentro do `workflow run`) | 25–35 min por 45 min de live; até 76 min em 2 h / 0 humano | | | | |
| Swarm até `moments.md` | (dentro do `workflow run`) | ~6 min | | | | |
| **Subtotal até `moments.md`** | `clippia workflow run --campaign <c>` | ≥ 5 comandos + passos manuais | | | | meta: 1 comando, humano ~0 |
| Escolha dos ids | ler `moments.md` | não medido | 0 | | | humano |
| Montagem sem render | `clippia workflow make --campaign <c> <ids>` | parte dos 33 + 21 min | | | | |
| Revisão das provas + edição de `clip.json` | humano | parte dos 33 min | 0 | | | |
| Render do lote | `clippia workflow make ... <ids> --render` | 8 renders, 9 com erro / ~23 min | | | | |
| Revisão do MP4 + `clip-review` | humano (comando pronto no pacote) | 4 + 4 min (repetida) | 0 | | | a IA nunca roda |
| Gatilhos | `clippia gatilhos-approve --campaign <c> --run <id>` | 25 min, 11 comandos com erro | | | | 1x por campanha; a IA nunca roda |
| Postagem | comandos do pacote | não medido | | | | |
| **Total por vídeo** | | **~109 min humano [E: soma de janelas] / ~9 min máquina / 88 comandos (42 erros)** | | | | meta: ≤ 25 min humano **[E] — referência informativa; o cronômetro é auto-reportado e não reprova fase (gates G8.1/G8.3)** |

---

## 7. PRs abertos e branches (avaliação de 2026-12-13)

Os quatro PRs formam uma **pilha**: #1 -> `main`, #2 -> #1, #3 -> #2, #4 -> #3 (esta branch). O CI completo só roda no #1 (base `main`); #2-#4 só têm GitGuardian. Não houve merge, push nem comentário nos PRs.
As mudanças antes não commitadas citadas pelo usuário (`app/factories/edit/graph.py`, `app/factories/effects/lib/video/broll/fullscreen/build.py`, `app/tests/test_download.py`) já estão no commit `6a85b3d` do PR #4; a árvore de trabalho hoje só tem alterações de docs (esta rev. 4 e o arquivamento do `PLANO-EFICIENCIA.md`).

| PR / branch | escopo | risco | recomendação | bloqueia / é bloqueado por |
|---|---|---|---|---|
| #1 `chore/core-campaign-settings` -> `main` (35 arq., +1896/-222) | core: campanha, layout, llm-cache, settings; `app/cli/output.py`, `app/core/paths.py`; docs `workflow-eficiencia` na versão rev. 3 | **alto**: CI vermelho em 5 checks (testes, graphify, preflight smoke, schemas, merge gate): `numpy` ausente no runner e `KeyError: 'itens'` em `test_asset_resolve` (WV-15) | **mexer antes**: consertar o CI (dependências do runner) e confirmar se o `KeyError` some com o código do #2; se só a pilha inteira fica verde, mergear a pilha de uma vez (retarget do #4 para `main`) em vez do #1 sozinho | bloqueia V-01 (mesmo `output.py`) e a base de **todos** os itens; bloqueado por V-18 |
| #2 `feat/assets-catalog` -> #1 (32 arq., +4204/-246) | catálogo de assets, schema, describe, download por episódio; `download/asset.py`, `download/cli.py`, `test_download.py` | médio: sem CI de testes (base ≠ `main`) | **mergear como está**, depois do #1, com `clippia test` local verde no topo da pilha | bloqueia V-04 (`download/cli.py`) e V-16 (`asset.py`) |
| #3 `feat/swarm-v2-moments` -> #2 (30 arq., +3846/-108) | swarm moments v2, topo, transcrição, métricas, dedupe; `swarm/cli.py`, `make.py`, `runner.py` | médio: sem CI de testes | **mergear como está**, em ordem | bloqueia V-09, V-12, V-14 (faixa S) e V-07 (premissa de `runner.py` calcular `units`) |
| #4 `feat/edit-recipes-effects` -> #3 (57 arq., +2885/-256; inclui `6a85b3d`) | preroll TTS, contact sheet, receitas, efeitos; `effects/cli.py`, `broll_reuse.py`, `edit/graph.py`, `fullscreen/build.py`, `test_download.py` | médio: sem CI de testes; é a base atual dos subagentes | **mergear como está**, por último na pilha. Os docs desta rev. 4 vão num commit/PR **separado** de docs em cima da pilha (o #1 carrega a rev. 3 dos mesmos arquivos) | bloqueia V-06 (`effects/cli.py`) e V-15 (`broll_reuse.py`) |
| `feat/campaign-context` (local, sem PR; worktree do opencode; 5 commits, 39 arq., +5684) | factory `context` nova: modelo `context/1`, leitores, `etapas.yaml` (avaliador de "próximo passo"), goldens `moments.md`/`clips.md` | médio: segundo "próximo passo" concorrente do `workflow status`; arquivos em comum com a pilha: `core/cliplayout.py`, `tests/test_arquitetura.py`, `tests/test_cli_registry.py` | **decidir em tempo real** (Q7): não mergear antes da F2 (status com comando pronto); depois, rebase sobre `main` e decidir se absorve o `status` ou fica só de leitura | conflita conceitualmente com V-10; nenhum item da fila depende dela |
| `salvo/kind-tiger-f796b24` (local, 1 commit de 08/12) | `assets-migrate` GP4.1-GP4.5 (`validate_migration`, confirmação SHA1, rollback) | baixo: os 5 arquivos também mudam na pilha e `validate_migration` já existe no topo | **decidir em tempo real**: diff contra o topo da pilha; se nada novo, descartar (só com OK do usuário) | nenhum |
| worktree `.claude/worktrees/agent-a8213e7…` (`worktree-agent-a8213e7eed2aead2f`) | commit `cebaecf` (medidas desacopladas, swarm) | nenhum: já é ancestral do topo da pilha | nada a mergear; remover o worktree só com OK | nenhum |
| worktrees `clipping-assetfix` (`fix/asset-pipeline`), `clipping-postjson` (`feat/post-json`) e 3 worktrees `detached` no scratchpad | — | nenhum: branches já contidas em `main` | limpeza só com OK do usuário | nenhum |

**Ordem de merge recomendada:** V-18 (CI do #1) -> #1 -> #2 -> #3 -> #4 (ou a pilha inteira de uma vez) -> PR de docs da rev. 4 -> `main` vira a base dos worktrees. Até lá, os itens liberados partem de `feat/edit-recipes-effects`.

---

## 8. Registro de rodadas

| data | campanha / episódio | comando | até onde chegou | bugs abertos / fechados | minutos máquina / humano | quem |
|---|---|---|---|---|---|---|
| 2026-12-13 | — (leitura de código e logs) | `clippia workflow status --campaign sean-omalley`; `test_workflow.py` (16 testes OK) | — | abertos WV-01 a WV-17 | — | Opus |
